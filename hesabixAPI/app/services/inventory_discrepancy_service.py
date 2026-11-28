from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import flag_modified

from adapters.db.models.document import Document
from adapters.db.models.goods_expense_income import GoodsExpenseIncomeDocument
from adapters.db.models.inventory_discrepancy import (
    InventoryDiscrepancyCase,
    InventoryDiscrepancyLine,
)
from adapters.db.models.invoice_item_line import InvoiceItemLine
from app.core.responses import ApiError
from app.core.transaction_lock import acquire_transaction_lock
from app.services.invoice_unit_conversion_service import (
    inventory_quantity_to_main,
    price_main_to_line,
    quantity_main_to_line,
)

_QUICK_SALES_CORRECTION_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:-]{16,160}$")


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _correction_request_fingerprint(document_date: date, lines: list[dict[str, Any]]) -> str:
    try:
        normalized_lines = sorted(
            (
                int(line.get("product_id")),
                int(line.get("warehouse_id")),
                format(_decimal(line.get("quantity")).normalize(), "f"),
                *(
                    (int(line.get("variant_id") or 0), format(_decimal(line["physical_count"]).normalize(), "f"))
                    if "physical_count" in line else ()
                ),
            )
            for line in lines
        )
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ApiError(
            "INVALID_STOCK_CORRECTION_LINES",
            "اطلاعات ردیف‌های اصلاح موجودی نامعتبر است",
            http_status=400,
        ) from exc
    raw = json.dumps(
        {"document_date": document_date.isoformat(), "lines": normalized_lines},
        ensure_ascii=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _normalize_correction_request_token(value: Any) -> str | None:
    token = str(value or "").strip()
    if not token:
        return None
    if not _QUICK_SALES_CORRECTION_TOKEN_RE.fullmatch(token):
        raise ApiError(
            "INVALID_STOCK_CORRECTION_REQUEST_TOKEN",
            "شناسه درخواست اصلاح موجودی نامعتبر است",
            http_status=400,
        )
    return token


def _find_quick_sales_correction_by_token(
    db: Session,
    *,
    business_id: int,
    request_token: str,
) -> GoodsExpenseIncomeDocument | None:
    return db.query(GoodsExpenseIncomeDocument).filter(
        GoodsExpenseIncomeDocument.business_id == int(business_id),
        GoodsExpenseIncomeDocument.doc_kind == "goods_income",
        GoodsExpenseIncomeDocument.extra_info["source"].as_string()
        == "quick_sales_stock_correction",
        GoodsExpenseIncomeDocument.extra_info["request_token"].as_string()
        == request_token,
    ).first()


def _correction_lines_by_case_line(lines: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    indexed: dict[int, dict[str, Any]] = {}
    for line in lines:
        extra = line.get("extra_info")
        if not isinstance(extra, dict) or extra.get("inventory_discrepancy_line_id") is None:
            continue
        indexed[int(extra["inventory_discrepancy_line_id"])] = line
    return indexed


def _serialize(case: InventoryDiscrepancyCase) -> dict[str, Any]:
    return {
        "id": case.id,
        "business_id": case.business_id,
        "invoice_document_id": case.invoice_document_id,
        "invoice_code": case.invoice_document.code if case.invoice_document else None,
        "invoice_date": (
            case.invoice_document.document_date.isoformat()
            if case.invoice_document and case.invoice_document.document_date
            else None
        ),
        "warehouse_document_id": case.warehouse_document_id,
        "resolution_document_id": case.resolution_document_id,
        "status": case.status,
        "source_type": case.source_type,
        "reason_code": case.reason_code,
        "reason_note": case.reason_note,
        "created_by_user_id": case.created_by_user_id,
        "resolved_by_user_id": case.resolved_by_user_id,
        "resolution_type": case.resolution_type,
        "created_at": case.created_at.isoformat() if case.created_at else None,
        "resolved_at": case.resolved_at.isoformat() if case.resolved_at else None,
        "lines": [
            {
                "id": line.id,
                "product_id": line.product_id,
                "product_name": line.product.name if line.product else None,
                "product_code": line.product.code if line.product else None,
                "warehouse_id": line.warehouse_id,
                "warehouse_name": line.warehouse.name if line.warehouse else None,
                "invoice_item_line_id": line.invoice_item_line_id,
                "available_quantity": float(line.available_quantity or 0),
                "requested_quantity": float(line.requested_quantity or 0),
                "shortage_quantity": float(line.shortage_quantity or 0),
                "resolved_quantity": float(line.resolved_quantity or 0),
                "resolution_unit_cost": (
                    float(line.resolution_unit_cost) if line.resolution_unit_cost is not None else None
                ),
                "suggested_unit_cost": (
                    float(line.product.base_purchase_price or 0) if line.product else 0
                ),
            }
            for line in case.lines
        ],
    }


def create_case_for_invoice(
    db: Session,
    *,
    business_id: int,
    document: Document,
    user_id: int,
    warehouse_document_ids: list[int],
) -> InventoryDiscrepancyCase | None:
    override = (document.extra_info or {}).get("_stock_override")
    if not isinstance(override, dict) or override.get("authorized") is not True:
        return None
    shortages = override.get("shortages")
    if not isinstance(shortages, list) or not shortages:
        return None
    token = str(override.get("request_token") or "").strip()
    existing = db.query(InventoryDiscrepancyCase).filter(
        InventoryDiscrepancyCase.business_id == int(business_id),
        InventoryDiscrepancyCase.request_token == token,
    ).first()
    if existing:
        return existing

    wh_id = int(warehouse_document_ids[0]) if warehouse_document_ids else None
    case = InventoryDiscrepancyCase(
        business_id=int(business_id),
        invoice_document_id=int(document.id),
        warehouse_document_id=wh_id,
        status="open",
        source_type="quick_sale",
        request_token=token,
        reason_code=str(override.get("reason_code") or "other"),
        reason_note=override.get("reason_note"),
        created_by_user_id=int(user_id),
    )
    db.add(case)
    db.flush()

    invoice_lines = db.query(InvoiceItemLine).filter(
        InvoiceItemLine.document_id == int(document.id)
    ).all()
    for shortage in shortages:
        pid = int(shortage["product_id"])
        warehouse_id = shortage.get("warehouse_id")
        if warehouse_id is None:
            continue
        invoice_line = next((x for x in invoice_lines if int(x.product_id) == pid), None)
        db.add(
            InventoryDiscrepancyLine(
                case_id=case.id,
                product_id=pid,
                warehouse_id=int(warehouse_id),
                invoice_item_line_id=int(invoice_line.id) if invoice_line else None,
                available_quantity=_decimal(shortage.get("available_quantity")),
                requested_quantity=_decimal(shortage.get("requested_quantity")),
                shortage_quantity=_decimal(shortage.get("shortage_quantity")),
                resolved_quantity=Decimal("0"),
            )
        )
    db.flush()
    extra = dict(document.extra_info or {})
    override = dict(override)
    override["discrepancy_case_id"] = case.id
    extra["_stock_override"] = override
    document.extra_info = extra
    flag_modified(document, "extra_info")
    db.flush()
    return case


def list_cases(db: Session, business_id: int, status: str | None = None) -> dict[str, Any]:
    q = db.query(InventoryDiscrepancyCase).options(
        selectinload(InventoryDiscrepancyCase.invoice_document),
        selectinload(InventoryDiscrepancyCase.lines).selectinload(InventoryDiscrepancyLine.product),
        selectinload(InventoryDiscrepancyCase.lines).selectinload(InventoryDiscrepancyLine.warehouse),
    ).filter(InventoryDiscrepancyCase.business_id == int(business_id))
    if status:
        q = q.filter(InventoryDiscrepancyCase.status == str(status))
    total = q.order_by(None).count()
    rows = q.order_by(InventoryDiscrepancyCase.created_at.desc()).limit(200).all()
    return {"items": [_serialize(row) for row in rows], "total": total}


def get_case(db: Session, business_id: int, case_id: int) -> InventoryDiscrepancyCase:
    row = db.query(InventoryDiscrepancyCase).options(
        selectinload(InventoryDiscrepancyCase.invoice_document),
        selectinload(InventoryDiscrepancyCase.lines).selectinload(InventoryDiscrepancyLine.product),
        selectinload(InventoryDiscrepancyCase.lines).selectinload(InventoryDiscrepancyLine.warehouse),
    ).filter(
        InventoryDiscrepancyCase.id == int(case_id),
        InventoryDiscrepancyCase.business_id == int(business_id),
    ).first()
    if not row:
        raise ApiError("INVENTORY_DISCREPANCY_NOT_FOUND", "پرونده مغایرت یافت نشد", http_status=404)
    return row


def create_goods_income_correction(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    document_date: date,
    lines: list[dict[str, Any]],
    description: str,
    user_can_allocate: bool,
    user_can_post: bool,
    user_can_change_unit_cost: bool,
    case_id: int | None = None,
    request_token: str | None = None,
    quick_sale_job_id: int | None = None,
) -> dict[str, Any]:
    """کسری ناشی از موجودی فیزیکی ثبت‌نشده را با تاریخ واقعی کشف اصلاح می‌کند."""
    if not user_can_post:
        raise ApiError(
            "GOODS_INCOME_POST_PERMISSION_REQUIRED",
            "برای اصلاح فوری موجودی، مجوز قطعی‌کردن کالای درآمدشده لازم است",
            http_status=403,
        )
    from app.services.goods_expense_income_service import (
        _document_to_dict,
        create_document,
        post_document,
    )

    normalized_token = _normalize_correction_request_token(request_token)
    fingerprint = _correction_request_fingerprint(document_date, lines)
    if normalized_token:
        acquire_transaction_lock(
            db,
            f"quick_sales_stock_correction:{business_id}:{normalized_token}",
        )
        existing = _find_quick_sales_correction_by_token(
            db,
            business_id=business_id,
            request_token=normalized_token,
        )
        if existing is not None:
            existing_fingerprint = (existing.extra_info or {}).get("request_fingerprint")
            if existing_fingerprint != fingerprint:
                raise ApiError(
                    "STOCK_CORRECTION_REQUEST_TOKEN_REUSED",
                    "این شناسه درخواست قبلاً برای اصلاح دیگری استفاده شده است",
                    http_status=409,
                )
            result = _document_to_dict(existing, db)
            result["idempotent_replay"] = True
            return result

    payload = {
        "doc_kind": "goods_income",
        "document_date": document_date.isoformat(),
        "description": description,
        "auto_post": True,
        "extra_info": {
            "source": "quick_sales_stock_correction",
            "inventory_discrepancy_case_id": case_id,
            "request_token": normalized_token,
            "request_fingerprint": fingerprint,
            **({"quick_sale_job_id": quick_sale_job_id} if quick_sale_job_id is not None else {}),
        },
        "lines": lines,
    }
    result = create_document(
        db,
        business_id,
        user_id,
        payload,
        user_can_allocate=user_can_allocate,
        user_can_post=user_can_post,
        user_can_change_unit_cost=user_can_change_unit_cost,
        attach_correction_variants=quick_sale_job_id is not None,
        commit=False,
    )
    if result.get("status") != "posted":
        result = post_document(
            db, business_id, user_id, int(result["id"]), commit=False,
            attach_correction_variants=quick_sale_job_id is not None,
        )
    result["idempotent_replay"] = False
    return result


def resolve_case_with_goods_income(
    db: Session,
    *,
    business_id: int,
    case_id: int,
    user_id: int,
    lines: list[dict[str, Any]],
    document_date: date,
    user_can_allocate: bool,
    user_can_post: bool,
    user_can_change_unit_cost: bool,
) -> dict[str, Any]:
    acquire_transaction_lock(
        db,
        f"inventory_discrepancy_resolution:{business_id}:{case_id}",
    )
    case = get_case(db, business_id, case_id)
    if case.status != "open":
        raise ApiError("INVENTORY_DISCREPANCY_ALREADY_RESOLVED", "این پرونده قبلاً رسیدگی شده است", http_status=409)
    by_line_id = {int(x.get("case_line_id")): x for x in lines if x.get("case_line_id")}
    correction_lines: list[dict[str, Any]] = []
    for case_line in case.lines:
        requested = by_line_id.get(int(case_line.id), {})
        remaining = _decimal(case_line.shortage_quantity) - _decimal(case_line.resolved_quantity)
        qty = _decimal(requested.get("quantity", remaining))
        if qty <= 0 or qty != remaining:
            raise ApiError(
                "INVALID_RESOLUTION_QUANTITY",
                "برای بستن پرونده باید تمام مقدار باقیمانده اصلاح شود",
                http_status=400,
            )
        correction_lines.append(
            {
                "product_id": case_line.product_id,
                "warehouse_id": case_line.warehouse_id,
                "quantity": float(qty),
                **({"unit_cost": requested["unit_cost"]} if requested.get("unit_cost") is not None else {}),
                "description": f"رفع مغایرت فروش سریع، پرونده {case.id}",
                "extra_info": {"inventory_discrepancy_line_id": case_line.id},
            }
        )
    correction = create_goods_income_correction(
        db,
        business_id=business_id,
        user_id=user_id,
        document_date=document_date,
        lines=correction_lines,
        description=f"اصلاح موجودی واقعی بابت پرونده مغایرت فروش سریع {case.id}",
        user_can_allocate=user_can_allocate,
        user_can_post=user_can_post,
        user_can_change_unit_cost=user_can_change_unit_cost,
        case_id=case.id,
    )
    actual_lines = correction.get("lines") or []
    actual_by_case_line = _correction_lines_by_case_line(actual_lines)
    for case_line in case.lines:
        actual = actual_by_case_line.get(int(case_line.id))
        if not actual:
            raise ApiError(
                "INVENTORY_RESOLUTION_LINE_MISMATCH",
                "ردیف سند اصلاح با پرونده مغایرت تطبیق ندارد",
                http_status=500,
            )
        qty = _decimal(actual.get("quantity"))
        unit_cost = _decimal(actual.get("unit_cost"))
        case_line.resolved_quantity = _decimal(case_line.resolved_quantity) + qty
        case_line.resolution_unit_cost = unit_cost
        if case_line.invoice_item_line_id:
            sale_line = db.query(InvoiceItemLine).filter(
                InvoiceItemLine.id == int(case_line.invoice_item_line_id)
            ).first()
            if sale_line:
                extra = dict(sale_line.extra_info or {})
                allocations = list(extra.get("stock_shortage_resolutions") or [])
                allocations.append(
                    {
                        "case_line_id": case_line.id,
                        "quantity": float(qty),
                        "unit_cost": float(unit_cost),
                        "resolution_document_id": correction["id"],
                        "resolved_at": datetime.utcnow().isoformat(),
                    }
                )
                extra["stock_shortage_resolutions"] = allocations
                sale_line.extra_info = extra
                flag_modified(sale_line, "extra_info")
                sale_qty = _decimal(sale_line.quantity)
                if sale_qty > 0:
                    previous_unit = _decimal(sale_line.ledger_unit_cogs)
                    # اگر موجودی پیش از این فروش منفی بوده، مقدار اصلاح می‌تواند از
                    # تعداد همین فاکتور بیشتر باشد؛ فقط سهم همین ردیف به COGS آن تخصیص می‌یابد.
                    product = getattr(sale_line, "product", None) or getattr(case_line, "product", None)
                    invoice_unit = extra.get("unit")
                    sale_qty_main = inventory_quantity_to_main(
                        sale_qty,
                        product,
                        extra,
                        strict=False,
                    )
                    allocated_main = min(_decimal(case_line.shortage_quantity), sale_qty_main)
                    allocated_qty = quantity_main_to_line(
                        allocated_main,
                        product,
                        invoice_unit,
                        strict=False,
                    )
                    if allocated_qty > sale_qty:
                        allocated_qty = sale_qty
                    normal_qty = sale_qty - allocated_qty
                    unit_cost_line = price_main_to_line(unit_cost, product, invoice_unit, strict=False)
                    new_total = normal_qty * previous_unit + allocated_qty * unit_cost_line
                    sale_line.ledger_unit_cogs = new_total / sale_qty
                    sale_line.ledger_line_cogs = new_total
                    sale_amount = _decimal(extra.get("line_total"))
                    sale_line.ledger_line_gross_profit = sale_amount - new_total
                    sale_line.ledger_recognized_at = datetime.utcnow()
                    sale_line.ledger_recognition_event = "inventory_discrepancy_resolution"
    case.status = "resolved"
    case.resolution_document_id = int(correction["id"])
    case.resolution_type = "goods_income_unexplained_surplus"
    case.resolved_by_user_id = int(user_id)
    case.resolved_at = datetime.utcnow()
    db.flush()
    db.commit()
    return {"case": _serialize(get_case(db, business_id, case.id)), "correction_document": correction}
