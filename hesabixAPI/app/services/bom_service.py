from __future__ import annotations

from typing import Dict, Any, Optional, List, Set
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.core.responses import ApiError
from adapters.db.models.product import Product
from adapters.db.models.product_bom import ProductBOM, ProductBOMItem, ProductBOMOutput, ProductBOMOperation
from adapters.db.repositories.product_bom_repository import ProductBOMRepository
from adapters.api.v1.schema_models.product_bom import (
    ProductBOMCreateRequest,
    ProductBOMUpdateRequest,
    BOMExplosionRequest,
    ProductionDraftRequest,
    BomItem,
    BomOutput,
    BomOperation,
)


def _validate_product_belongs_to_business(db: Session, product_id: int, business_id: int, field_name: str = "product") -> Product:
    """بررسی می‌کند که محصول به business تعلق دارد"""
    if product_id <= 0:
        raise ApiError("INVALID_PRODUCT", "INVALID_PRODUCT", http_status=400)
    product = db.get(Product, product_id)
    if not product or product.business_id != business_id:
        raise ApiError("INVALID_PRODUCT", "INVALID_PRODUCT", http_status=400)
    from app.services.product_variant_service import is_variant_inventory_product

    if is_variant_inventory_product(product):
        raise ApiError("VARIANT_NOT_SUPPORTED_HERE", "VARIANT_NOT_SUPPORTED_HERE",
            http_status=422,
        )
    return product


def _validate_bom_items(db: Session, business_id: int, product_id: int, items: List[BomItem]) -> None:
    """اعتبارسنجی اقلام مواد اولیه BOM"""
    if not items:
        return
    
    component_ids: Set[int] = set()
    line_nos: Set[int] = set()
    
    for item in items:
        # بررسی component_product_id معتبر و تعلق به business
        if item.component_product_id <= 0:
            raise ApiError("INVALID_BOM_ITEM", "INVALID_BOM_ITEM", http_status=400)
        
        component_product = _validate_product_belongs_to_business(
            db, item.component_product_id, business_id, "کالای مواد اولیه"
        )
        
        # بررسی وابستگی چرخه‌ای - یک کالا نمی‌تواند برای خودش ماده اولیه باشد
        if item.component_product_id == product_id:
            raise ApiError("CIRCULAR_DEPENDENCY", "CIRCULAR_DEPENDENCY", http_status=400)
        
        # بررسی qty_per مثبت
        if item.qty_per <= 0:
            raise ApiError("INVALID_BOM_ITEM", "INVALID_BOM_ITEM", http_status=400)
        
        # بررسی wastage_percent در محدوده 0-100
        if item.wastage_percent is not None:
            if item.wastage_percent < 0 or item.wastage_percent > 100:
                raise ApiError("INVALID_BOM_ITEM", "INVALID_BOM_ITEM", http_status=400)
        
        # بررسی line_no تکراری
        if item.line_no in line_nos:
            raise ApiError("INVALID_BOM_ITEM", "INVALID_BOM_ITEM", http_status=400)
        line_nos.add(item.line_no)
        
        component_ids.add(item.component_product_id)


def _validate_bom_outputs(db: Session, business_id: int, outputs: List[BomOutput]) -> None:
    """اعتبارسنجی خروجی‌های BOM"""
    if not outputs:
        return
    
    line_nos: Set[int] = set()
    
    for output in outputs:
        # بررسی output_product_id معتبر و تعلق به business
        if output.output_product_id <= 0:
            raise ApiError("INVALID_BOM_OUTPUT", "INVALID_BOM_OUTPUT", http_status=400)
        
        _validate_product_belongs_to_business(
            db, output.output_product_id, business_id, "محصول خروجی"
        )
        
        # بررسی ratio مثبت
        if output.ratio <= 0:
            raise ApiError("INVALID_BOM_OUTPUT", "INVALID_BOM_OUTPUT", http_status=400)
        
        # بررسی line_no تکراری
        if output.line_no in line_nos:
            raise ApiError("INVALID_BOM_OUTPUT", "INVALID_BOM_OUTPUT", http_status=400)
        line_nos.add(output.line_no)


def _validate_bom_operations(operations: List[BomOperation]) -> None:
    """اعتبارسنجی عملیات BOM"""
    if not operations:
        return
    
    line_nos: Set[int] = set()
    
    for op in operations:
        # بررسی نام عملیات خالی نباشد
        if not op.operation_name or not op.operation_name.strip():
            raise ApiError("INVALID_BOM_OPERATION", "INVALID_BOM_OPERATION", http_status=400)
        
        # بررسی line_no تکراری
        if op.line_no in line_nos:
            raise ApiError("INVALID_BOM_OPERATION", "INVALID_BOM_OPERATION", http_status=400)
        line_nos.add(op.line_no)


def _validate_version_uniqueness(db: Session, business_id: int, product_id: int, version: str, exclude_bom_id: Optional[int] = None) -> None:
    """بررسی یکتایی نسخه برای محصول"""
    query = db.query(ProductBOM).filter(
        and_(
            ProductBOM.business_id == business_id,
            ProductBOM.product_id == product_id,
            ProductBOM.version == version.strip()
        )
    )
    if exclude_bom_id:
        query = query.filter(ProductBOM.id != exclude_bom_id)
    
    existing = query.first()
    if existing:
        raise ApiError("DUPLICATE_VERSION", "DUPLICATE_VERSION", http_status=400)


def _validate_effective_dates(effective_from: Optional[str], effective_to: Optional[str]) -> None:
    """بررسی اعتبار تاریخ‌های effective"""
    if effective_from and effective_to:
        try:
            from datetime import datetime
            from_date = datetime.fromisoformat(effective_from.replace('Z', '+00:00') if 'Z' in effective_from else effective_from)
            to_date = datetime.fromisoformat(effective_to.replace('Z', '+00:00') if 'Z' in effective_to else effective_to)
            if from_date.date() > to_date.date():
                raise ApiError("INVALID_DATE_RANGE", "INVALID_DATE_RANGE", http_status=400)
        except (ValueError, AttributeError):
            pass  # اگر فرمت تاریخ اشتباه باشد، validation در schema انجام می‌شود


def _validate_yield_wastage_percent(yield_percent: Optional[Decimal], wastage_percent: Optional[Decimal]) -> None:
    """اعتبارسنجی درصد بازده و پرت"""
    if yield_percent is not None:
        if yield_percent < 0 or yield_percent > 100:
            raise ApiError("INVALID_YIELD_PERCENT", "INVALID_YIELD_PERCENT", http_status=400)
    
    if wastage_percent is not None:
        if wastage_percent < 0 or wastage_percent > 100:
            raise ApiError("INVALID_WASTAGE_PERCENT", "INVALID_WASTAGE_PERCENT", http_status=400)


def _to_bom_dict(bom: ProductBOM, db: Session) -> Dict[str, Any]:
    items = db.query(ProductBOMItem).filter(ProductBOMItem.bom_id == bom.id).order_by(ProductBOMItem.line_no).all()
    outputs = db.query(ProductBOMOutput).filter(ProductBOMOutput.bom_id == bom.id).order_by(ProductBOMOutput.line_no).all()
    operations = db.query(ProductBOMOperation).filter(ProductBOMOperation.bom_id == bom.id).order_by(ProductBOMOperation.line_no).all()
    
    # دریافت اطلاعات محصولات برای نمایش نام و کد
    product_ids: Set[int] = set()
    if items:
        product_ids.update([it.component_product_id for it in items])
    if outputs:
        product_ids.update([ot.output_product_id for ot in outputs])
    
    products_by_id: Dict[int, Product] = {}
    if product_ids:
        for p in db.query(Product).filter(Product.id.in_(product_ids)).all():
            products_by_id[p.id] = p
    
    return {
        "id": bom.id,
        "business_id": bom.business_id,
        "product_id": bom.product_id,
        "version": bom.version,
        "name": bom.name,
        "is_default": bom.is_default,
        "effective_from": bom.effective_from,
        "effective_to": bom.effective_to,
        "yield_percent": bom.yield_percent,
        "wastage_percent": bom.wastage_percent,
        "status": bom.status,
        "notes": bom.notes,
        "created_at": bom.created_at,
        "updated_at": bom.updated_at,
        "items": [
            {
                "line_no": it.line_no,
                "component_product_id": it.component_product_id,
                "component_product_name": (lambda p: p.name if p else None)(products_by_id.get(it.component_product_id)),
                "component_product_code": (lambda p: p.code if p else None)(products_by_id.get(it.component_product_id)),
                "component_product_main_unit": (lambda p: p.main_unit if p else None)(products_by_id.get(it.component_product_id)),
                "component_product_secondary_unit": (lambda p: p.secondary_unit if p else None)(products_by_id.get(it.component_product_id)),
                "qty_per": it.qty_per,
                "uom": it.uom,
                "wastage_percent": it.wastage_percent,
                "is_optional": it.is_optional,
                "substitute_group": it.substitute_group,
                "suggested_warehouse_id": it.suggested_warehouse_id,
            }
            for it in items
        ],
        "outputs": [
            {
                "line_no": ot.line_no,
                "output_product_id": ot.output_product_id,
                "output_product_name": (lambda p: p.name if p else None)(products_by_id.get(ot.output_product_id)),
                "output_product_code": (lambda p: p.code if p else None)(products_by_id.get(ot.output_product_id)),
                "output_product_main_unit": (lambda p: p.main_unit if p else None)(products_by_id.get(ot.output_product_id)),
                "output_product_secondary_unit": (lambda p: p.secondary_unit if p else None)(products_by_id.get(ot.output_product_id)),
                "ratio": ot.ratio,
                "uom": ot.uom,
            }
            for ot in outputs
        ],
        "operations": [
            {
                "line_no": op.line_no,
                "operation_name": op.operation_name,
                "cost_fixed": op.cost_fixed,
                "cost_per_unit": op.cost_per_unit,
                "cost_uom": op.cost_uom,
                "work_center": op.work_center,
            }
            for op in operations
        ],
    }


def create_bom(db: Session, business_id: int, payload: ProductBOMCreateRequest) -> Dict[str, Any]:
    # product must belong to business
    product = _validate_product_belongs_to_business(db, payload.product_id, business_id, "کالا")
    
    # اعتبارسنجی نسخه تکراری
    _validate_version_uniqueness(db, business_id, payload.product_id, payload.version)
    
    # اعتبارسنجی تاریخ‌های effective
    _validate_effective_dates(payload.effective_from, payload.effective_to)
    
    # اعتبارسنجی درصد بازده و پرت
    _validate_yield_wastage_percent(payload.yield_percent, payload.wastage_percent)
    
    # اعتبارسنجی اقلام مواد اولیه
    _validate_bom_items(db, business_id, payload.product_id, payload.items)
    
    # اعتبارسنجی خروجی‌ها
    _validate_bom_outputs(db, business_id, payload.outputs)
    
    # اعتبارسنجی عملیات
    _validate_bom_operations(payload.operations)

    try:
        repo = ProductBOMRepository(db)
        bom = repo.create_bom(
            business_id=business_id,
            product_id=payload.product_id,
            version=payload.version.strip(),
            name=payload.name.strip(),
            is_default=bool(payload.is_default),
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            yield_percent=payload.yield_percent,
            wastage_percent=payload.wastage_percent,
            status=payload.status,
            notes=payload.notes,
        )

        # Replace child rows - همه در یک transaction
        try:
            items = [it.model_dump() for it in payload.items]
            outputs = [ot.model_dump() for ot in payload.outputs]
            operations = [op.model_dump() for op in payload.operations]
            repo.replace_items(bom.id, items)
            repo.replace_outputs(bom.id, outputs)
            repo.replace_operations(bom.id, operations)

            # enforce single default per product
            if bom.is_default:
                db.query(ProductBOM).filter(
                    and_(ProductBOM.business_id == business_id, ProductBOM.product_id == payload.product_id, ProductBOM.id != bom.id)
                ).update({ProductBOM.is_default: False})
            
            db.commit()
        except Exception as e:
            db.rollback()
            # حذف BOM ایجاد شده در صورت خطا در child rows
            try:
                db.delete(bom)
                db.commit()
            except Exception:
                db.rollback()
            if isinstance(e, ApiError):
                raise
            raise ApiError("BOM_CREATE_FAILED", "BOM_CREATE_FAILED", http_status=500)

        return {"message": "BOM_CREATED", "data": _to_bom_dict(bom, db)}
    except Exception as e:
        db.rollback()
        if isinstance(e, ApiError):
            raise
        raise ApiError("BOM_CREATE_FAILED", "BOM_CREATE_FAILED", http_status=500)


def get_bom(db: Session, business_id: int, bom_id: int) -> Optional[Dict[str, Any]]:
    repo = ProductBOMRepository(db)
    bom = repo.get_bom(bom_id, business_id)
    if not bom:
        return None
    return _to_bom_dict(bom, db)


def list_boms(db: Session, business_id: int, product_id: Optional[int] = None) -> Dict[str, Any]:
    repo = ProductBOMRepository(db)
    rows = repo.list_boms(business_id, product_id)
    return {"items": [_to_bom_dict(b, db) for b in rows]}


def update_bom(db: Session, business_id: int, bom_id: int, payload: ProductBOMUpdateRequest) -> Optional[Dict[str, Any]]:
    repo = ProductBOMRepository(db)
    bom = repo.get_bom(bom_id, business_id)
    if not bom:
        return None

    # اعتبارسنجی نسخه تکراری در صورت تغییر
    if payload.version is not None:
        # پردازش version: strip کردن و بررسی خالی نبودن
        if isinstance(payload.version, str):
            version_stripped = payload.version.strip()
            if not version_stripped:
                raise ApiError("INVALID_VERSION", "INVALID_VERSION", http_status=400)
            version_to_check = version_stripped
        else:
            version_to_check = payload.version
        
        # بررسی یکتایی فقط در صورت تغییر
        if version_to_check != bom.version:
            _validate_version_uniqueness(db, business_id, bom.product_id, version_to_check, exclude_bom_id=bom_id)
    
    # اعتبارسنجی تاریخ‌های effective
    effective_from = payload.effective_from if payload.effective_from is not None else bom.effective_from
    effective_to = payload.effective_to if payload.effective_to is not None else bom.effective_to
    if effective_from or effective_to:
        _validate_effective_dates(
            effective_from.isoformat() if effective_from else None,
            effective_to.isoformat() if effective_to else None
        )
    
    # اعتبارسنجی درصد بازده و پرت
    yield_percent = payload.yield_percent if payload.yield_percent is not None else bom.yield_percent
    wastage_percent = payload.wastage_percent if payload.wastage_percent is not None else bom.wastage_percent
    _validate_yield_wastage_percent(yield_percent, wastage_percent)
    
    # اعتبارسنجی اقلام مواد اولیه در صورت تغییر
    if payload.items is not None:
        _validate_bom_items(db, business_id, bom.product_id, payload.items)
    
    # اعتبارسنجی خروجی‌ها در صورت تغییر
    if payload.outputs is not None:
        _validate_bom_outputs(db, business_id, payload.outputs)
    
    # اعتبارسنجی عملیات در صورت تغییر
    if payload.operations is not None:
        _validate_bom_operations(payload.operations)

    try:
        # ذخیره وضعیت قبلی برای rollback در صورت خطا
        old_items = list(db.query(ProductBOMItem).filter(ProductBOMItem.bom_id == bom_id).all())
        old_outputs = list(db.query(ProductBOMOutput).filter(ProductBOMOutput.bom_id == bom_id).all())
        old_operations = list(db.query(ProductBOMOperation).filter(ProductBOMOperation.bom_id == bom_id).all())
        
        # پردازش version و name با بررسی رشته خالی
        version_value = None
        if payload.version is not None:
            if isinstance(payload.version, str):
                version_stripped = payload.version.strip()
                if not version_stripped:
                    raise ApiError("INVALID_VERSION", "INVALID_VERSION", http_status=400)
                version_value = version_stripped
            else:
                version_value = payload.version
        
        name_value = None
        if payload.name is not None:
            if isinstance(payload.name, str):
                name_stripped = payload.name.strip()
                if not name_stripped:
                    raise ApiError("INVALID_NAME", "INVALID_NAME", http_status=400)
                name_value = name_stripped
            else:
                name_value = payload.name
        
        updated = repo.update_bom(
            bom_id,
            version=version_value,
            name=name_value,
            is_default=payload.is_default if payload.is_default is not None else None,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            yield_percent=payload.yield_percent,
            wastage_percent=payload.wastage_percent,
            status=payload.status,
            notes=payload.notes,
        )
        if not updated:
            return None

        # Update child rows - همه در یک transaction
        try:
            if payload.items is not None:
                repo.replace_items(bom_id, [it.model_dump() for it in payload.items])
            if payload.outputs is not None:
                repo.replace_outputs(bom_id, [ot.model_dump() for ot in payload.outputs])
            if payload.operations is not None:
                repo.replace_operations(bom_id, [op.model_dump() for op in payload.operations])

            if updated.is_default:
                db.query(ProductBOM).filter(
                    and_(ProductBOM.business_id == business_id, ProductBOM.product_id == updated.product_id, ProductBOM.id != updated.id)
                ).update({ProductBOM.is_default: False})
            
            db.commit()
        except Exception as e:
            db.rollback()
            # بازگرداندن وضعیت قبلی child rows
            try:
                # حذف همه child rows فعلی که ممکن است اضافه شده باشند
                db.query(ProductBOMItem).filter(ProductBOMItem.bom_id == bom_id).delete(synchronize_session=False)
                db.query(ProductBOMOutput).filter(ProductBOMOutput.bom_id == bom_id).delete(synchronize_session=False)
                db.query(ProductBOMOperation).filter(ProductBOMOperation.bom_id == bom_id).delete(synchronize_session=False)
                
                # بازگرداندن child rows قبلی
                for item in old_items:
                    db.merge(item)  # استفاده از merge به جای add برای جلوگیری از خطای duplicate
                for output in old_outputs:
                    db.merge(output)
                for op in old_operations:
                    db.merge(op)
                
                db.commit()
            except Exception as rollback_error:
                db.rollback()
                # در صورت خطا در rollback، session را expire کنیم تا وضعیت قبلی بازگردد
                db.expire_all()
                # لاگ کردن خطا برای debugging
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"خطا در بازگرداندن وضعیت قبلی BOM {bom_id}: {str(rollback_error)}")
            
            if isinstance(e, ApiError):
                raise
            raise ApiError("BOM_UPDATE_FAILED", "BOM_UPDATE_FAILED", http_status=500)

        return {"message": "BOM_UPDATED", "data": _to_bom_dict(updated, db)}
    except Exception as e:
        db.rollback()
        if isinstance(e, ApiError):
            raise
        raise ApiError("BOM_UPDATE_FAILED", "BOM_UPDATE_FAILED", http_status=500)


def delete_bom(db: Session, business_id: int, bom_id: int) -> bool:
    repo = ProductBOMRepository(db)
    bom = repo.get_bom(bom_id, business_id)
    if not bom:
        return False
    return repo.delete_bom(bom_id)


def explode_bom(db: Session, business_id: int, req: BOMExplosionRequest) -> Dict[str, Any]:
    # BOM explosion is planning-only: it never reserves or posts stock.
    if not req.bom_id and not req.product_id:
        raise ApiError("INVALID_REQUEST", "INVALID_REQUEST", http_status=400)

    from datetime import date as date_type

    try:
        as_of_date = date_type.fromisoformat(str(req.date)[:10]) if req.date else date_type.today()
    except (TypeError, ValueError) as exc:
        raise ApiError("INVALID_BOM_DATE", "INVALID_BOM_DATE", http_status=400) from exc

    bom: Optional[ProductBOM] = None
    if req.bom_id:
        bom = db.get(ProductBOM, req.bom_id)
        if not bom or bom.business_id != business_id:
            raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
    else:
        query = db.query(ProductBOM).filter(
            ProductBOM.business_id == business_id,
            ProductBOM.product_id == req.product_id,
            ProductBOM.is_default.is_(True),
        )
        if req.recursive:
            query = query.filter(
                ProductBOM.status == "approved",
                or_(ProductBOM.effective_from.is_(None), ProductBOM.effective_from <= as_of_date),
                or_(ProductBOM.effective_to.is_(None), ProductBOM.effective_to >= as_of_date),
            )
        bom = query.order_by(ProductBOM.effective_from.desc().nullslast(), ProductBOM.id.desc()).first()
        if not bom:
            raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)

    if req.recursive:
        if (bom.status or "").strip().lower() != "approved":
            raise ApiError("BOM_NOT_APPROVED", "BOM_NOT_APPROVED", http_status=409)
        if bom.effective_from and bom.effective_from > as_of_date:
            raise ApiError("BOM_NOT_EFFECTIVE", "BOM_NOT_EFFECTIVE", http_status=409)
        if bom.effective_to and bom.effective_to < as_of_date:
            raise ApiError("BOM_EXPIRED", "BOM_EXPIRED", http_status=409)

    outputs = db.query(ProductBOMOutput).filter(ProductBOMOutput.bom_id == bom.id).order_by(ProductBOMOutput.line_no).all()
    qty = Decimal(str(req.quantity))
    explosion_items: List[Dict[str, Any]] = []
    ops_scaled: List[Dict[str, Any]] = []
    ops_total = Decimal("0")
    bom_cache: Dict[int, ProductBOM] = {int(bom.id): bom}
    product_cache: Dict[int, Product] = {}

    def _product(product_id: int) -> Optional[Product]:
        if product_id not in product_cache:
            product_cache[product_id] = db.query(Product).filter(
                Product.id == product_id, Product.business_id == business_id
            ).first()
        return product_cache[product_id]

    def _input_factor(current: ProductBOM) -> Decimal:
        factor = Decimal("1")
        if current.wastage_percent:
            factor *= Decimal("1") + Decimal(str(current.wastage_percent)) / Decimal("100")
        if current.yield_percent:
            yield_percent = Decimal(str(current.yield_percent))
            if yield_percent <= 0 or yield_percent > 100:
                raise ApiError("INVALID_BOM_YIELD", "INVALID_BOM_YIELD", http_status=409)
            factor *= Decimal("100") / yield_percent
        return factor

    def _approved_child_bom(product_id: int) -> Optional[ProductBOM]:
        child = db.query(ProductBOM).filter(
            ProductBOM.business_id == business_id,
            ProductBOM.product_id == product_id,
            ProductBOM.is_default.is_(True),
            ProductBOM.status == "approved",
            or_(ProductBOM.effective_from.is_(None), ProductBOM.effective_from <= as_of_date),
            or_(ProductBOM.effective_to.is_(None), ProductBOM.effective_to >= as_of_date),
        ).order_by(ProductBOM.effective_from.desc().nullslast(), ProductBOM.id.desc()).first()
        if child:
            bom_cache[int(child.id)] = child
        return child

    def _walk(current: ProductBOM, order_qty: Decimal, ancestors: tuple[int, ...], path: str, inherited_optional: bool, depth: int) -> None:
        nonlocal ops_total
        if int(current.id) in ancestors:
            cycle = " → ".join(str(value) for value in (*ancestors, int(current.id)))
            raise ApiError("CIRCULAR_BOM", "CIRCULAR_BOM", http_status=409)
        if depth > req.max_depth:
            raise ApiError("BOM_MAX_DEPTH", "BOM_MAX_DEPTH", http_status=409)
        operations = db.query(ProductBOMOperation).filter(
            ProductBOMOperation.bom_id == current.id
        ).order_by(ProductBOMOperation.line_no).all()
        for op in operations:
            fixed = Decimal(str(op.cost_fixed or 0))
            per_unit = Decimal(str(op.cost_per_unit or 0))
            total = fixed + (per_unit * order_qty)
            ops_total += total
            ops_scaled.append({
                "line_no": len(ops_scaled) + 1,
                "operation_name": op.operation_name,
                "work_center": op.work_center,
                "cost_uom": op.cost_uom,
                "cost_fixed": fixed,
                "cost_per_unit": per_unit,
                "total_cost": total,
                "source_bom_id": int(current.id),
            })
        lines = db.query(ProductBOMItem).filter(ProductBOMItem.bom_id == current.id).order_by(ProductBOMItem.line_no).all()
        factor = _input_factor(current)
        next_ancestors = (*ancestors, int(current.id))
        for item in lines:
            component_qty = Decimal(str(item.qty_per)) * order_qty
            if item.wastage_percent:
                wastage = Decimal(str(item.wastage_percent))
                if wastage < 0 or wastage > 100:
                    raise ApiError("INVALID_BOM_WASTAGE", "INVALID_BOM_WASTAGE", http_status=409)
                component_qty *= Decimal("1") + wastage / Decimal("100")
            component_qty *= factor
            component_product = _product(int(item.component_product_id))
            if not component_product:
                raise ApiError("BOM_PRODUCT_NOT_FOUND", "BOM_PRODUCT_NOT_FOUND", http_status=409)
            main_unit = getattr(component_product, "main_unit", None)
            secondary_unit = getattr(component_product, "secondary_unit", None)
            unit_factor = getattr(component_product, "unit_conversion_factor", None)
            required_qty_main_unit = None
            if item.uom and secondary_unit and main_unit and unit_factor is not None:
                if str(item.uom) == str(secondary_unit):
                    conversion = Decimal(str(unit_factor))
                    if conversion <= 0:
                        raise ApiError("INVALID_UNIT_CONVERSION", "INVALID_UNIT_CONVERSION", http_status=409)
                    # Product.unit_conversion_factor is secondary units per main unit.
                    required_qty_main_unit = component_qty / conversion
                elif str(item.uom) == str(main_unit):
                    required_qty_main_unit = component_qty
            elif not item.uom or str(item.uom) == str(main_unit):
                required_qty_main_unit = component_qty
            elif req.recursive:
                raise ApiError("BOM_UOM_NOT_CONVERTIBLE", "BOM_UOM_NOT_CONVERTIBLE",
                    http_status=409,
                )
            item_path = f"{path}/{current.id}:{item.line_no}:{item.component_product_id}"
            optional = inherited_optional or bool(item.is_optional)
            child = _approved_child_bom(int(item.component_product_id)) if req.recursive and not optional else None
            if child:
                if int(child.id) in next_ancestors:
                    cycle = " → ".join(str(value) for value in (*next_ancestors, int(child.id)))
                    raise ApiError("CIRCULAR_BOM", "CIRCULAR_BOM", http_status=409)
                _walk(child, required_qty_main_unit, next_ancestors, item_path, optional, depth + 1)
                continue
            explosion_items.append({
                "component_product_id": int(item.component_product_id),
                "required_qty": component_qty,
                "uom": item.uom,
                "suggested_warehouse_id": item.suggested_warehouse_id,
                "is_optional": optional,
                "substitute_group": item.substitute_group,
                "component_product_name": component_product.name,
                "component_product_code": component_product.code,
                "component_product_main_unit": main_unit,
                "required_qty_main_unit": required_qty_main_unit,
                "inventory_required_qty": required_qty_main_unit,
                "main_unit": main_unit,
                "source_bom_id": int(current.id),
                "bom_path": item_path,
            })

    _walk(bom, qty, tuple(), str(bom.id), False, 1)

    from app.services.invoice_remittance_stock import (
        effective_purchase_unit_cost,
        last_purchase_unit_costs,
    )

    last_costs = last_purchase_unit_costs(
        db,
        business_id,
        [int(item["component_product_id"]) for item in explosion_items],
        as_of_date=as_of_date,
    )
    for item in explosion_items:
        component_product = _product(int(item["component_product_id"]))
        if component_product is None:
            item["unit_cost"] = 0.0
            item["unit_cost_source"] = "missing"
            continue
        unit_cost, unit_cost_source = effective_purchase_unit_cost(
            component_product,
            last_costs.get(int(item["component_product_id"])),
        )
        item["unit_cost"] = float(unit_cost)
        item["unit_cost_source"] = unit_cost_source

    # outputs scaling
    out_scaled = []
    for ot in outputs:
        prod = _product(int(ot.output_product_id))
        # Convert output to main unit if needed
        ratio_val = Decimal(str(ot.ratio)) * qty
        ratio_main_unit = None
        main_unit = getattr(prod, "main_unit", None) if prod else None
        secondary_unit = getattr(prod, "secondary_unit", None) if prod else None
        unit_factor = getattr(prod, "unit_conversion_factor", None) if prod else None
        if ot.uom and prod and secondary_unit and main_unit and unit_factor is not None:
            if str(ot.uom) == str(secondary_unit):
                factor = Decimal(str(unit_factor))
                if factor <= 0:
                    raise ApiError("INVALID_UNIT_CONVERSION", "INVALID_UNIT_CONVERSION", http_status=409)
                ratio_main_unit = ratio_val / factor
            elif str(ot.uom) == str(main_unit):
                ratio_main_unit = ratio_val
        elif not ot.uom or str(ot.uom) == str(main_unit):
            ratio_main_unit = ratio_val
        elif req.recursive:
            raise ApiError("BOM_OUTPUT_UOM_NOT_CONVERTIBLE", "BOM_OUTPUT_UOM_NOT_CONVERTIBLE",
                http_status=409,
            )
        out_scaled.append({
            "line_no": ot.line_no,
            "output_product_id": ot.output_product_id,
            "ratio": ratio_val,
            "uom": ot.uom,
            # enriched optional fields
            "output_product_name": getattr(prod, "name", None) if prod else None,
            "output_product_code": getattr(prod, "code", None) if prod else None,
            "ratio_main_unit": ratio_main_unit,
            "inventory_ratio": ratio_main_unit,
            "main_unit": getattr(prod, "main_unit", None) if prod else None,
        })

    return {
        "bom_id": int(bom.id),
        "bom_version": bom.version,
        "effective_date": as_of_date.isoformat(),
        "items": explosion_items,
        "outputs": out_scaled,
        "operations": ops_scaled,
        "operations_total": ops_total,
    }


def produce_draft(db: Session, business_id: int, req: ProductionDraftRequest) -> Dict[str, Any]:
    """Create a draft payload for a production document based on BOM explosion (no persistence)."""
    exp = explode_bom(db, business_id, BOMExplosionRequest(product_id=req.product_id, bom_id=req.bom_id, quantity=req.quantity))

    # Build draft lines: for UI to prefill later; debit/credit left 0 to be set by user
    lines: list[dict[str, Any]] = []
    for it in exp["items"]:
        lines.append({
            "product_id": it["component_product_id"],
            "quantity": it["required_qty"],
            "debit": 0,
            "credit": 0,
            "description": f"مصرف مواد برای تولید",
            "extra_info": {
                "uom": it.get("uom"),
                "suggested_warehouse_id": it.get("suggested_warehouse_id"),
                "is_optional": it.get("is_optional"),
                "substitute_group": it.get("substitute_group"),
                "unit_price": it.get("unit_cost") or 0,
                "cost_price": it.get("unit_cost") or 0,
            },
        })

    for ot in exp["outputs"]:
        lines.append({
            "product_id": ot["output_product_id"],
            "quantity": ot["ratio"],
            "debit": 0,
            "credit": 0,
            "description": "خروجی تولید",
            "extra_info": {"uom": ot.get("uom")},
        })

    desc = "پیش‌نویس سند تولید بر اساس BOM"
    return {
        "document_type": "production",
        "description": desc,
        "lines": lines,
        "extra_info": {"source": "bom", "bom_id": int(req.bom_id) if req.bom_id else None, "product_id": int(req.product_id) if req.product_id else None, "quantity": str(req.quantity)},
    }


