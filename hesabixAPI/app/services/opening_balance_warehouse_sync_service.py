"""همگام‌سازی موجودی فیزیکی انبار با خطوط کالای سند افتتاحیه."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Mapping, Optional
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from adapters.db.models.inventory_lot import WarehouseLineLotAllocation
from adapters.db.models.product import Product
from adapters.db.models.product_variant_allocation import WarehouseLineVariantAllocation
from adapters.db.models.warehouse_document import WarehouseDocument
from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
from app.core.responses import ApiError
from app.services.invoice_unit_conversion_service import (
    inventory_price_to_main,
    inventory_quantity_to_main,
)
from app.services.product_variant_service import is_variant_inventory_product
from app.services.variant_allocation_service import (
    opening_allocations_in_main_units,
    validate_payload_for_product,
)

InventoryKey = tuple[int, int] | tuple[int, int, int]


def _record_cost(costs: dict, key: InventoryKey, cost: Decimal) -> None:
    if len(key) == 3 and key in costs and costs[key] != cost:
        raise ApiError("OPENING_VARIANT_COST_AMBIGUOUS", "OPENING_VARIANT_COST_AMBIGUOUS", http_status=409)
    costs[key] = cost


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except Exception:
        return Decimal(0)


def build_opening_balance_warehouse_deltas(
    desired: Mapping[InventoryKey, Decimal],
    linked_physical: Mapping[InventoryKey, Decimal],
) -> Dict[InventoryKey, Decimal]:
    """اختلاف موردنیاز را بدون وابستگی به دیتابیس محاسبه می‌کند."""
    result: Dict[InventoryKey, Decimal] = {}
    for key in set(desired) | set(linked_physical):
        delta = _decimal(desired.get(key)) - _decimal(linked_physical.get(key))
        if delta:
            result[key] = delta
    return result


def _desired_opening_inventory(
    db: Session,
    business_id: int,
    document_id: int,
    product_ids: List[int],
) -> tuple[Dict[InventoryKey, Decimal], Dict[InventoryKey, Decimal], Dict[InventoryKey, Dict[str, Any]]]:
    desired: Dict[InventoryKey, Decimal] = defaultdict(Decimal)
    costs: Dict[InventoryKey, Decimal] = {}
    lots: Dict[InventoryKey, Dict[str, Any]] = {}
    rows = db.query(DocumentLine).filter(
        DocumentLine.document_id == int(document_id),
        DocumentLine.product_id.in_(product_ids),
    ).all()
    products_by_id: Dict[int, Any] = {}
    if product_ids:
        products_by_id = {
            int(product.id): product
            for product in db.query(Product).filter(Product.id.in_(product_ids), Product.business_id == business_id).all()
        }
    for row in rows:
        info = dict(row.extra_info or {})
        if str(info.get("movement") or "in").strip().lower() != "in":
            continue
        warehouse_id = info.get("warehouse_id")
        quantity = inventory_quantity_to_main(
            row.quantity,
            products_by_id.get(int(row.product_id)),
            info,
            strict=False,
        )
        if warehouse_id is None or quantity <= 0:
            continue
        product = products_by_id[int(row.product_id)]
        native = is_variant_inventory_product(product)
        if native:
            quantities = [((int(row.product_id), int(warehouse_id), vid), qty)
                          for vid, qty, _price in opening_allocations_in_main_units(
                              db, business_id, product, row.quantity, info, require_active=True)]
            cost = inventory_price_to_main(info.get("cost_price"), product, info, strict=True)
        else:
            quantities = [((int(row.product_id), int(warehouse_id)), quantity)]
            cost = _decimal(info.get("cost_price"))
        for key, qty in quantities:
            desired[key] += qty
            _record_cost(costs, key, cost)
        lot_payload: Dict[str, Any] = {}
        if info.get("lot_allocations"):
            lot_payload["lot_allocations"] = info.get("lot_allocations")
        elif info.get("lot_code") or info.get("manufacturing_date") or info.get("expiry_date"):
            lot_payload = {
                "lot_code": info.get("lot_code"),
                "manufacturing_date": info.get("manufacturing_date"),
                "expiry_date": info.get("expiry_date"),
                "lot_allocations": [
                    {
                        "lot_code": info.get("lot_code"),
                        "manufacturing_date": info.get("manufacturing_date"),
                        "expiry_date": info.get("expiry_date"),
                        "quantity": float(quantity),
                    }
                ],
            }
        if lot_payload:
            for key, _qty in quantities:
                lots[key] = lot_payload
    return dict(desired), costs, lots


def _linked_opening_inventory(
    db: Session,
    business_id: int,
    document_id: int,
    product_ids: List[int],
) -> tuple[dict[InventoryKey, Decimal], dict[InventoryKey, Decimal]]:
    linked: Dict[InventoryKey, Decimal] = defaultdict(Decimal)
    costs: Dict[InventoryKey, Decimal] = {}
    rows = (
        db.query(WarehouseDocumentLine)
        .join(
            WarehouseDocument,
            WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id,
        )
        .filter(
            WarehouseDocument.business_id == int(business_id),
            WarehouseDocument.status == "posted",
            func.lower(func.coalesce(WarehouseDocument.source_type, "")) == "opening_balance",
            WarehouseDocument.source_document_id == int(document_id),
            WarehouseDocumentLine.product_id.in_(product_ids),
        )
        .all()
    )
    products_by_id: Dict[int, Any] = {}
    if product_ids:
        products_by_id = {
            int(product.id): product
            for product in db.query(Product).filter(Product.id.in_(product_ids), Product.business_id == business_id).all()
        }
    allocations_by_line = defaultdict(list)
    if rows:
        for allocation in db.query(WarehouseLineVariantAllocation).filter(
            WarehouseLineVariantAllocation.warehouse_document_line_id.in_([row.id for row in rows])
        ):
            allocations_by_line[allocation.warehouse_document_line_id].append(allocation)
    for row in rows:
        if row.warehouse_id is None:
            continue
        quantity = inventory_quantity_to_main(
            row.quantity,
            products_by_id.get(int(row.product_id)),
            getattr(row, "extra_info", None),
            strict=False,
        )
        product = products_by_id[int(row.product_id)]
        if is_variant_inventory_product(product):
            allocations = allocations_by_line[row.id]
            if any(a.business_id != business_id or a.product_id != row.product_id for a in allocations):
                raise ApiError("OPENING_VARIANT_LINK_INVALID", "OPENING_VARIANT_LINK_INVALID", http_status=409)
            items = validate_payload_for_product(db, business_id, product, {"allocations": [
                {"variant_id": a.variant_id, "quantity": a.quantity} for a in allocations
            ]}, quantity, require_active=False)
            quantities = [((int(row.product_id), int(row.warehouse_id), vid), qty) for vid, qty, _price in items]
            if "cost_price" not in (row.extra_info or {}):
                raise ApiError("OPENING_VARIANT_COST_AMBIGUOUS", "OPENING_VARIANT_COST_AMBIGUOUS", http_status=409)
            cost = inventory_price_to_main(row.extra_info["cost_price"], product, row.extra_info, strict=True)
            for key, _qty in quantities:
                _record_cost(costs, key, cost)
        else:
            quantities = [((int(row.product_id), int(row.warehouse_id)), quantity)]
        for key, qty in quantities:
            if str(row.movement or "").lower() == "in":
                linked[key] += qty
            elif str(row.movement or "").lower() == "out":
                linked[key] -= qty
    return dict(linked), costs


def _assert_products_can_sync(
    db: Session,
    business_id: int,
    product_ids: List[int],
) -> None:
    products = db.query(
        Product.id,
        Product.name,
        Product.track_inventory,
        Product.inventory_mode,
    ).filter(
        Product.business_id == int(business_id),
        Product.id.in_(product_ids),
    ).all()
    by_id = {int(row.id): row for row in products}
    for product_id in product_ids:
        product = by_id.get(int(product_id))
        if product is None:
            raise ApiError("PRODUCT_NOT_FOUND", "PRODUCT_NOT_FOUND", http_status=404)
        if not bool(product.track_inventory):
            raise ApiError("OPENING_BALANCE_REQUIRES_TRACK_INVENTORY", "OPENING_BALANCE_REQUIRES_TRACK_INVENTORY",
                http_status=400,
            )
        if str(product.inventory_mode or "bulk").strip().lower() == "unique":
            raise ApiError("UNIQUE_OPENING_BALANCE_REQUIRES_INSTANCES", "UNIQUE_OPENING_BALANCE_REQUIRES_INSTANCES",
                http_status=400,
            )


def find_products_with_unrelated_posted_warehouse_history(
    db: Session,
    business_id: int,
    product_ids: List[int],
    *,
    fiscal_year_id: Optional[int] = None,
) -> set[int]:
    if not product_ids:
        return set()
    filters = [
        WarehouseDocument.business_id == int(business_id),
        WarehouseDocument.status == "posted",
        func.lower(func.coalesce(WarehouseDocument.source_type, "")) != "opening_balance",
        WarehouseDocumentLine.product_id.in_(product_ids),
    ]
    if fiscal_year_id is not None:
        filters.append(WarehouseDocument.fiscal_year_id == int(fiscal_year_id))
    rows = (
        db.query(WarehouseDocumentLine.product_id)
        .join(
            WarehouseDocument,
            WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id,
        )
        .filter(*filters)
        .distinct()
        .all()
    )
    return {int(row.product_id) for row in rows}


def _assert_no_unrelated_posted_history(
    db: Session,
    business_id: int,
    product_ids: List[int],
    *,
    fiscal_year_id: Optional[int] = None,
) -> None:
    conflicts = find_products_with_unrelated_posted_warehouse_history(
        db, business_id, product_ids, fiscal_year_id=fiscal_year_id
    )
    if conflicts:
        raise ApiError(
            "OPENING_BALANCE_WAREHOUSE_HISTORY_EXISTS",
            "تعداد افتتاحیه را تغییر ندهید و اختلاف را با رسید/حواله یا تعدیل انبار ثبت کنید",
            http_status=409,
            details={"product_ids": sorted(conflicts)},
        )


def list_linked_opening_warehouse_documents(
    db: Session,
    business_id: int,
    document_id: int,
) -> List[Dict[str, Any]]:
    rows = (
        db.query(WarehouseDocument)
        .filter(
            WarehouseDocument.business_id == int(business_id),
            func.lower(func.coalesce(WarehouseDocument.source_type, "")) == "opening_balance",
            WarehouseDocument.source_document_id == int(document_id),
            WarehouseDocument.status.in_(("draft", "posted")),
        )
        .order_by(WarehouseDocument.id.asc())
        .all()
    )
    return [
        {
            "id": int(row.id),
            "code": row.code,
            "status": row.status,
            "doc_type": row.doc_type,
            "document_date": row.document_date.isoformat() if row.document_date else None,
            "warehouse_id_from": int(row.warehouse_id_from) if row.warehouse_id_from is not None else None,
            "warehouse_id_to": int(row.warehouse_id_to) if row.warehouse_id_to is not None else None,
        }
        for row in rows
    ]


def classify_products_for_opening_warehouse_sync(
    db: Session,
    business_id: int,
    product_ids: Iterable[int],
    *,
    fiscal_year_id: Optional[int] = None,
    skip_unrelated_history: bool = True,
) -> Dict[str, Any]:
    """کالاهای قابل همگام‌سازی و دلیل کنارگذاشتن بقیه را برمی‌گرداند."""
    ids = sorted({int(product_id) for product_id in product_ids if product_id})
    skipped: List[Dict[str, Any]] = []
    eligible: List[int] = []
    if not ids:
        return {"eligible": [], "skipped": []}
    products = db.query(
        Product.id,
        Product.track_inventory,
        Product.inventory_mode,
    ).filter(
        Product.business_id == int(business_id),
        Product.id.in_(ids),
    ).all()
    by_id = {int(row.id): row for row in products}
    for product_id in ids:
        product = by_id.get(int(product_id))
        if product is None:
            skipped.append({"product_id": product_id, "reason": "not_found"})
            continue
        if not bool(product.track_inventory):
            skipped.append({"product_id": product_id, "reason": "no_track_inventory"})
            continue
        if str(product.inventory_mode or "bulk").strip().lower() == "unique":
            skipped.append({"product_id": product_id, "reason": "unique_inventory"})
            continue
        eligible.append(int(product_id))
    if skip_unrelated_history and eligible:
        conflicts = find_products_with_unrelated_posted_warehouse_history(
            db, business_id, eligible, fiscal_year_id=fiscal_year_id
        )
        eligible = [product_id for product_id in eligible if product_id not in conflicts]
        skipped.extend(
            {"product_id": product_id, "reason": "unrelated_posted_history"}
            for product_id in sorted(conflicts)
        )
    return {"eligible": eligible, "skipped": skipped}


def eligible_product_ids_for_opening_warehouse_sync(
    db: Session,
    business_id: int,
    product_ids: Iterable[int],
    *,
    fiscal_year_id: Optional[int] = None,
    skip_unrelated_history: bool = True,
) -> List[int]:
    """کالاهای قابل همگام‌سازی انبار؛ یونیک و بدون ردیابی موجودی کنار گذاشته می‌شوند."""
    return classify_products_for_opening_warehouse_sync(
        db,
        business_id,
        product_ids,
        fiscal_year_id=fiscal_year_id,
        skip_unrelated_history=skip_unrelated_history,
    )["eligible"]


def _drop_draft_opening_lines_for_products(
    db: Session,
    business_id: int,
    document_id: int,
    product_ids: List[int],
) -> int:
    """خطوط پیش‌نویس متصل به افتتاحیه را برای کالاهای متأثر برمی‌دارد تا سند جدید جایگزین شود."""
    if not product_ids:
        return 0
    docs = (
        db.query(WarehouseDocument)
        .filter(
            WarehouseDocument.business_id == int(business_id),
            func.lower(func.coalesce(WarehouseDocument.source_type, "")) == "opening_balance",
            WarehouseDocument.source_document_id == int(document_id),
            WarehouseDocument.status == "draft",
        )
        .all()
    )
    if not docs:
        return 0

    from app.services.warehouse_service import invalidate_warehouse_docs_cache

    removed_docs = 0
    for wh in docs:
        lines = (
            db.query(WarehouseDocumentLine)
            .filter(
                WarehouseDocumentLine.warehouse_document_id == int(wh.id),
                WarehouseDocumentLine.product_id.in_(product_ids),
            )
            .all()
        )
        line_ids = [int(line.id) for line in lines]
        if line_ids:
            db.query(WarehouseLineVariantAllocation).filter(
                WarehouseLineVariantAllocation.warehouse_document_line_id.in_(line_ids)
            ).delete(synchronize_session=False)
            db.query(WarehouseLineLotAllocation).filter(
                WarehouseLineLotAllocation.warehouse_document_line_id.in_(line_ids)
            ).delete(synchronize_session=False)
            for line in lines:
                db.delete(line)
            db.flush()
        remaining = (
            db.query(WarehouseDocumentLine.id)
            .filter(WarehouseDocumentLine.warehouse_document_id == int(wh.id))
            .first()
        )
        if remaining is None:
            fiscal_year_id = wh.fiscal_year_id
            doc_type = wh.doc_type
            warehouse_id_from = wh.warehouse_id_from
            warehouse_id_to = wh.warehouse_id_to
            db.delete(wh)
            removed_docs += 1
            invalidate_warehouse_docs_cache(
                business_id=int(business_id),
                fiscal_year_id=fiscal_year_id,
                doc_type=doc_type,
                warehouse_id=warehouse_id_from or warehouse_id_to,
                status="draft",
                document_id=int(wh.id),
            )
    db.flush()
    return removed_docs


def _group_delta_lines(
    deltas: Mapping[InventoryKey, Decimal],
    costs: Mapping[InventoryKey, Decimal],
    lots: Optional[Mapping[InventoryKey, Dict[str, Any]]] = None,
) -> tuple[Dict[int, List[Dict[str, Any]]], Dict[int, List[Dict[str, Any]]]]:
    receipts: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    issues: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    lot_map = lots or {}
    for key, delta in sorted(deltas.items()):
        product_id, warehouse_id = key[:2]
        if not delta:
            continue
        extra: Dict[str, Any] = {
            "opening_balance_sync": True,
            "cost_price": float(costs.get(key, Decimal(0))),
        }
        if delta > 0:
            lot_extra = dict(lot_map.get(key) or {})
            allocs = [
                dict(item)
                for item in (lot_extra.get("lot_allocations") or [])
                if isinstance(item, dict)
            ]
            if allocs:
                first = allocs[0]
                first["quantity"] = float(delta)
                lot_extra["lot_allocations"] = [first]
            extra.update(lot_extra)
        line = {
            "product_id": int(product_id),
            "quantity": abs(delta),
            "extra_info": extra,
            "lot_allocations": extra.get("lot_allocations"),
        }
        if len(key) == 3:
            extra["unit"] = "main"
            extra["allocations"] = [{"variant_id": key[2], "quantity": str(abs(delta))}]
        (receipts if delta > 0 else issues)[int(warehouse_id)].append(line)
    return dict(receipts), dict(issues)


def _aggregate_product_warehouse(mapping: Mapping[InventoryKey, Decimal]) -> Dict[tuple[int, int], Decimal]:
    totals: Dict[tuple[int, int], Decimal] = defaultdict(Decimal)
    for key, qty in mapping.items():
        totals[(int(key[0]), int(key[1]))] += _decimal(qty)
    return dict(totals)


def _opening_document_product_ids(db: Session, document_id: int) -> List[int]:
    rows = (
        db.query(DocumentLine.product_id)
        .filter(
            DocumentLine.document_id == int(document_id),
            DocumentLine.product_id.isnot(None),
        )
        .distinct()
        .all()
    )
    return sorted({int(row.product_id) for row in rows if row.product_id is not None})


def find_products_with_posted_manual_inbound(
    db: Session,
    business_id: int,
    product_ids: List[int],
) -> set[int]:
    """ورود پست‌شدهٔ دستی یا تعدیل؛ ممکن است قبلاً جایگزین رسید افتتاحیه شده باشد."""
    if not product_ids:
        return set()
    source_type = func.lower(func.coalesce(WarehouseDocument.source_type, ""))
    doc_type = func.lower(func.coalesce(WarehouseDocument.doc_type, ""))
    rows = (
        db.query(WarehouseDocumentLine.product_id)
        .join(
            WarehouseDocument,
            WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id,
        )
        .filter(
            WarehouseDocument.business_id == int(business_id),
            WarehouseDocument.status == "posted",
            func.lower(func.coalesce(WarehouseDocumentLine.movement, "")) == "in",
            WarehouseDocumentLine.product_id.in_(product_ids),
            (source_type == "manual") | (doc_type == "adjustment"),
        )
        .distinct()
        .all()
    )
    return {int(row.product_id) for row in rows}


def preview_missing_opening_warehouse_receipts(
    db: Session,
    business_id: int,
    opening_balance_document_id: int,
) -> Dict[str, Any]:
    """اختلاف تعداد تراز با رسید انبار متصل به همان تراز؛ فروش را کنار نمی‌گذارد."""
    opening_document = db.query(Document).filter(
        Document.id == int(opening_balance_document_id),
        Document.business_id == int(business_id),
        Document.document_type == "opening_balance",
    ).first()
    if opening_document is None:
        raise ApiError("OPENING_BALANCE_NOT_FOUND", "OPENING_BALANCE_NOT_FOUND", http_status=404)

    product_ids = _opening_document_product_ids(db, int(opening_document.id))
    classified = classify_products_for_opening_warehouse_sync(
        db,
        business_id,
        product_ids,
        fiscal_year_id=opening_document.fiscal_year_id,
        skip_unrelated_history=False,
    )
    skipped_by_id = {int(item["product_id"]): str(item.get("reason") or "") for item in classified["skipped"]}
    eligible = list(classified["eligible"])
    desired, _costs, _lots = _desired_opening_inventory(db, business_id, int(opening_document.id), product_ids)
    linked, _linked_costs = _linked_opening_inventory(db, business_id, int(opening_document.id), product_ids)
    desired_pw = _aggregate_product_warehouse(desired)
    linked_pw = _aggregate_product_warehouse(linked)
    keys = set(desired_pw) | set(linked_pw)

    history_conflicts = find_products_with_unrelated_posted_warehouse_history(
        db, business_id, eligible, fiscal_year_id=opening_document.fiscal_year_id
    ) if eligible else set()
    manual_inbound = find_products_with_posted_manual_inbound(db, business_id, product_ids)

    from adapters.db.models.warehouse import Warehouse

    products = {
        int(row.id): row
        for row in db.query(Product).filter(Product.business_id == int(business_id), Product.id.in_(product_ids)).all()
    } if product_ids else {}
    warehouse_ids = {wid for _pid, wid in keys}
    warehouses = {
        int(row.id): row
        for row in db.query(Warehouse).filter(Warehouse.business_id == int(business_id), Warehouse.id.in_(warehouse_ids)).all()
    } if warehouse_ids else {}

    items: List[Dict[str, Any]] = []
    for product_id in product_ids:
        reason = skipped_by_id.get(int(product_id))
        product = products.get(int(product_id))
        product_keys = [(pid, wid) for pid, wid in keys if pid == int(product_id)] or []
        if not product_keys and reason:
            items.append({
                "product_id": int(product_id),
                "product_code": getattr(product, "code", None),
                "product_name": getattr(product, "name", None),
                "warehouse_id": None,
                "warehouse_name": None,
                "opening_quantity": 0.0,
                "linked_opening_quantity": 0.0,
                "missing_quantity": 0.0,
                "status": "skipped",
                "reason": reason,
                "has_unrelated_posted_history": False,
                "has_manual_inbound": int(product_id) in manual_inbound,
                "selected_by_default": False,
            })
            continue
        for pid, warehouse_id in sorted(product_keys or [(int(product_id), 0)]):
            if warehouse_id == 0 and not product_keys:
                continue
            opening_qty = _decimal(desired_pw.get((pid, warehouse_id)))
            linked_qty = _decimal(linked_pw.get((pid, warehouse_id)))
            missing = opening_qty - linked_qty
            warehouse = warehouses.get(int(warehouse_id))
            if reason:
                status, item_reason, selected = "skipped", reason, False
            elif missing > 0 and pid in manual_inbound:
                status, item_reason, selected = "manual_overlap", "manual_or_adjustment_inbound", False
            elif missing > 0:
                status, item_reason, selected = "will_create", None, True
            elif missing < 0:
                status, item_reason, selected = "skipped", "opening_warehouse_exceeds_balance", False
            else:
                status, item_reason, selected = "already_synced", None, False
            items.append({
                "product_id": int(pid),
                "product_code": getattr(product, "code", None),
                "product_name": getattr(product, "name", None),
                "warehouse_id": int(warehouse_id),
                "warehouse_name": getattr(warehouse, "name", None),
                "opening_quantity": float(opening_qty),
                "linked_opening_quantity": float(linked_qty),
                "missing_quantity": float(missing if missing > 0 else 0),
                "status": status,
                "reason": item_reason,
                "has_unrelated_posted_history": pid in history_conflicts,
                "has_manual_inbound": pid in manual_inbound,
                "selected_by_default": selected,
            })

    def _count(status: str) -> int:
        return sum(1 for item in items if item["status"] == status)

    return {
        "opening_balance_document_id": int(opening_document.id),
        "document_date": opening_document.document_date.isoformat() if opening_document.document_date else None,
        "posted": bool((opening_document.extra_info or {}).get("posted") is True),
        "items": items,
        "counts": {
            "will_create": _count("will_create"),
            "manual_overlap": _count("manual_overlap"),
            "already_synced": _count("already_synced"),
            "skipped": _count("skipped"),
            "total": len(items),
        },
        "default_product_ids": sorted({
            int(item["product_id"]) for item in items if item.get("selected_by_default")
        }),
    }


def apply_missing_opening_warehouse_receipts(
    db: Session,
    business_id: int,
    user_id: int,
    opening_balance_document_id: int,
    product_ids: Optional[Iterable[int]] = None,
) -> Dict[str, Any]:
    """رسید ورود قطعی برای تعداد جاماندهٔ تراز می‌سازد؛ حواله خروج نمی‌سازد."""
    preview = preview_missing_opening_warehouse_receipts(
        db, business_id, opening_balance_document_id
    )
    missing_by_product: Dict[int, Decimal] = defaultdict(Decimal)
    for item in preview["items"]:
        if _decimal(item.get("missing_quantity")) > 0 and item.get("status") in {"will_create", "manual_overlap"}:
            missing_by_product[int(item["product_id"])] += _decimal(item.get("missing_quantity"))

    if product_ids is None:
        selected = [int(pid) for pid in preview.get("default_product_ids") or []]
    else:
        selected = sorted({int(pid) for pid in product_ids if int(pid) in missing_by_product})

    if not selected:
        return {
            "receipts_created": 0,
            "issues_created": 0,
            "lines_created": 0,
            "unchanged_lines": 0,
            "posted": True,
            "document_ids": [],
            "drafts_replaced": 0,
            "applied_product_ids": [],
            "preview_counts": preview["counts"],
        }

    summary = sync_opening_balance_warehouse_documents(
        db,
        business_id,
        user_id,
        opening_balance_document_id,
        selected,
        post_documents=True,
        require_no_unrelated_history=False,
    )
    summary["applied_product_ids"] = selected
    summary["preview_counts"] = preview["counts"]
    return summary


def sync_opening_balance_warehouse_documents(
    db: Session,
    business_id: int,
    user_id: int,
    opening_balance_document_id: int,
    affected_product_ids: Iterable[int],
    *,
    post_documents: bool = True,
    require_no_unrelated_history: bool = True,
) -> Dict[str, Any]:
    """رسید/حواله اختلافی ایجاد می‌کند؛ پیش‌نویس‌های قبلی همان کالاها جایگزین می‌شوند.

    اگر ``post_documents`` درست باشد اسناد جدید قطعی می‌شوند. commit بر عهده caller است.
    """
    product_ids = sorted({int(product_id) for product_id in affected_product_ids})
    empty_summary: Dict[str, Any] = {
        "receipts_created": 0,
        "issues_created": 0,
        "lines_created": 0,
        "unchanged_lines": 0,
        "posted": bool(post_documents),
        "document_ids": [],
        "drafts_replaced": 0,
    }
    if not product_ids:
        return empty_summary

    opening_document = db.query(Document).filter(
        Document.id == int(opening_balance_document_id),
        Document.business_id == int(business_id),
        Document.document_type == "opening_balance",
    ).with_for_update().first()
    if opening_document is None:
        raise ApiError("OPENING_BALANCE_NOT_FOUND", "OPENING_BALANCE_NOT_FOUND", http_status=404)

    _assert_products_can_sync(db, business_id, product_ids)
    if require_no_unrelated_history:
        _assert_no_unrelated_posted_history(
            db,
            business_id,
            product_ids,
            fiscal_year_id=opening_document.fiscal_year_id,
        )

    drafts_replaced = _drop_draft_opening_lines_for_products(
        db, business_id, int(opening_document.id), product_ids
    )

    desired, costs, lots = _desired_opening_inventory(db, business_id, int(opening_document.id), product_ids)
    linked, linked_costs = _linked_opening_inventory(db, business_id, int(opening_document.id), product_ids)
    for key, cost in linked_costs.items():
        _record_cost(costs, key, cost)
    deltas = build_opening_balance_warehouse_deltas(desired, linked)
    receipts, issues = _group_delta_lines(deltas, costs, lots)

    unchanged = sum(1 for key in set(desired) | set(linked) if key not in deltas)
    summary = {**empty_summary, "unchanged_lines": unchanged, "drafts_replaced": drafts_replaced}
    if not deltas:
        return summary

    from app.services.warehouse_service import (
        create_linked_warehouse_document_bulk,
        post_warehouse_document,
    )

    batch_id = str(uuid4())
    created_ids: List[int] = []
    common_extra = {
        "origin": "opening_balance",
        "opening_balance_sync": True,
        "import_batch_id": batch_id,
        "opening_balance_document_id": int(opening_document.id),
    }

    # خروج اختلاف ابتدا ثبت می‌شود تا جابه‌جایی انبار با موجودی فیزیکی قبلی کنترل شود.
    for warehouse_id, lines in sorted(issues.items()):
        wh = create_linked_warehouse_document_bulk(
            db,
            business_id,
            user_id,
            doc_type="issue",
            document_date=opening_document.document_date,
            warehouse_id=warehouse_id,
            lines=lines,
            source_type="opening_balance",
            source_document_id=int(opening_document.id),
            extra_info={**common_extra, "description": "اصلاح خودکار موجودی افتتاحیه"},
        )
        if post_documents:
            post_warehouse_document(db, int(wh.id))
        created_ids.append(int(wh.id))

    for warehouse_id, lines in sorted(receipts.items()):
        wh = create_linked_warehouse_document_bulk(
            db,
            business_id,
            user_id,
            doc_type="receipt",
            document_date=opening_document.document_date,
            warehouse_id=warehouse_id,
            lines=lines,
            source_type="opening_balance",
            source_document_id=int(opening_document.id),
            extra_info={**common_extra, "description": "رسید خودکار موجودی افتتاحیه"},
        )
        if post_documents:
            post_warehouse_document(db, int(wh.id))
        created_ids.append(int(wh.id))

    summary.update({
        "receipts_created": len(receipts),
        "issues_created": len(issues),
        "lines_created": len(deltas),
        "document_ids": created_ids,
        "import_batch_id": batch_id,
        "posted": bool(post_documents),
    })
    return summary
