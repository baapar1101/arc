from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from adapters.db.models.product import Product
from adapters.db.models.quick_sale_invoice_job import QuickSaleInvoiceJob
from app.core.responses import ApiError
from app.core.transaction_lock import acquire_transaction_lock
from app.services.inventory_discrepancy_service import (
    _find_quick_sales_correction_by_token,
    create_goods_income_correction,
)
from app.services.quick_sale_invoice_job_service import STOCK_SHORTAGE_CODES


def _invalid_lines() -> ApiError:
    return ApiError(
        "INVALID_STOCK_CORRECTION_LINES",
        "کالا، وارینت، انبار و مقدار شمارش باید با کسری همین فروش مطابقت داشته باشند.",
        http_status=400,
    )


def _line_identity(line: dict) -> tuple[int, int, int | None]:
    keys = (line.get("product_id"), line.get("warehouse_id"), line.get("variant_id"))
    if not all(str(value).isdecimal() for value in keys[:2]):
        raise _invalid_lines()
    product_id, warehouse_id = int(keys[0]), int(keys[1])
    raw_variant = keys[2]
    if raw_variant is not None and not str(raw_variant).isdecimal():
        raise _invalid_lines()
    variant_id = int(raw_variant) if raw_variant is not None else None
    if not product_id or not warehouse_id or variant_id == 0:
        raise _invalid_lines()
    return product_id, warehouse_id, variant_id


def _quantity(raw: Any, *, allow_negative: bool = False) -> Decimal:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise _invalid_lines() from error
    if (
        not value.is_finite()
        or abs(value) >= Decimal("1e12")
        or value != value.quantize(Decimal("0.000001"))
        or (not allow_negative and value < 0)
    ):
        raise _invalid_lines()
    return value


def _parse_correction_lines(lines: Any) -> list[dict]:
    if not isinstance(lines, list) or not lines:
        raise _invalid_lines()
    parsed = []
    identities = set()
    for line in lines:
        if not isinstance(line, dict) or line.keys() - {
            "product_id",
            "warehouse_id",
            "variant_id",
            "quantity",
            "physical_count",
        }:
            raise _invalid_lines()
        product, warehouse, variant = key = _line_identity(line)
        quantity = _quantity(line.get("quantity"))
        count = _quantity(line.get("physical_count"))
        if key in identities or not quantity:
            raise _invalid_lines()
        identities.add(key)
        parsed.append(
            {
                "product_id": product,
                "warehouse_id": warehouse,
                "variant_id": variant,
                "quantity": str(quantity),
                "physical_count": str(count),
                "extra_info": {
                    "unit": "main",
                    **(
                        {
                            "variant_id": variant,
                            "allocations": [{"variant_id": variant, "quantity": str(quantity)}],
                        }
                        if variant is not None
                        else {}
                    ),
                },
            }
        )
    return parsed


def _sale_for_user(
    db: Session, business_id: int, user_id: int, request_id: str
) -> QuickSaleInvoiceJob:
    acquire_transaction_lock(db, f"quick_sale_invoice:{business_id}:{request_id}")
    job = (
        db.query(QuickSaleInvoiceJob)
        .filter_by(
            business_id=business_id,
            user_id=user_id,
            request_id=request_id,
        )
        .populate_existing()
        .with_for_update()
        .first()
    )
    if job is None:
        raise ApiError("QUICK_SALE_JOB_NOT_FOUND", "درخواست فروش سریع یافت نشد", http_status=404)
    return job


def _validate_current_shortages(
    db: Session,
    job: QuickSaleInvoiceJob,
    document_date: date,
    lines: list[dict],
) -> None:
    from app.services.inventory_lot_service import is_expiry_tracked_product
    from app.services.invoice_service import (
        _acquire_inventory_stock_locks,
        _compute_available_stock,
    )
    from app.services.variant_inventory_service import (
        acquire_variant_stock_locks,
        compute_available_variant_stock,
    )
    from app.services.warehouse_service import _get_stock_count_variant_quantity, get_physical_stock

    shortages = (job.error_details or {}).get("shortages")
    if job.status != "failed" or job.error_code not in STOCK_SHORTAGE_CODES or not shortages:
        raise ApiError(
            "STOCK_CORRECTION_JOB_NOT_ELIGIBLE", "فروش دارای کسری قابل اصلاح نیست.", http_status=409
        )
    expected = {_line_identity(row): row for row in shortages}
    if len(expected) != len(shortages) or expected.keys() != {
        _line_identity(line) for line in lines
    }:
        raise _invalid_lines()

    business_id = job.business_id
    _acquire_inventory_stock_locks(
        db,
        business_id,
        [
            {"product_id": product, "extra_info": {"warehouse_id": warehouse}}
            for product, warehouse, _ in expected
        ],
    )
    acquire_variant_stock_locks(
        db,
        business_id,
        [
            (warehouse, product, variant)
            for product, warehouse, variant in expected
            if variant is not None
        ],
    )
    for line in lines:
        product_id, warehouse_id, variant_id = key = _line_identity(line)
        shortage = expected[key]
        product = db.query(Product).filter_by(id=product_id, business_id=business_id).first()
        if (
            product is None
            or (product.variant_mode == "inventory") != (variant_id is not None)
            or is_expiry_tracked_product(product)
            or product.inventory_mode == "unique"
        ):
            raise _invalid_lines()
        quantity = _quantity(line["quantity"])
        if quantity != _quantity(shortage["shortage_quantity"]):
            raise _invalid_lines()
        if variant_id is not None:
            available = compute_available_variant_stock(
                db,
                business_id,
                product_id,
                warehouse_id,
                variant_id,
                document_date,
            )
            physical = _get_stock_count_variant_quantity(
                db,
                business_id,
                product_id,
                warehouse_id,
                variant_id,
                document_date,
            )
        else:
            available = _compute_available_stock(
                db, business_id, product_id, warehouse_id, document_date
            )
            physical = get_physical_stock(db, business_id, product_id, warehouse_id, document_date)
        if available != _quantity(shortage["available_quantity"], allow_negative=True):
            raise ApiError(
                "STOCK_CORRECTION_SHORTAGE_CHANGED",
                "موجودی پس از بررسی فروش تغییر کرده است. کسری را دوباره بررسی کنید.",
                http_status=409,
            )
        if _quantity(line["physical_count"]) - physical != quantity:
            raise _invalid_lines()


def correct_failed_quick_sale(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    failed_request_id: str,
    document_date: date,
    lines: Any,
    user_can_allocate: bool,
    user_can_post: bool,
    user_can_change_unit_cost: bool,
) -> dict:
    job = _sale_for_user(db, business_id, user_id, failed_request_id)
    if document_date.isoformat() != job.payload.get("document_date"):
        raise _invalid_lines()
    parsed = _parse_correction_lines(lines)
    token = f"qs-sale-correction:{job.id}"
    existing = _find_quick_sales_correction_by_token(
        db, business_id=business_id, request_token=token
    )
    if existing is None:
        _validate_current_shortages(db, job, document_date, parsed)
    elif (existing.extra_info or {}).get("quick_sale_job_id") != job.id:
        raise _invalid_lines()

    result = create_goods_income_correction(
        db,
        business_id=business_id,
        user_id=user_id,
        document_date=document_date,
        lines=parsed,
        description="اصلاح کسری کشف‌شده در فروش سریع",
        user_can_allocate=user_can_allocate,
        user_can_post=user_can_post,
        user_can_change_unit_cost=user_can_change_unit_cost,
        request_token=token,
        quick_sale_job_id=job.id,
    )
    return {**result, "request_token": token}


def _sale_body(payload: dict) -> dict:
    body = dict(payload)
    body.pop("_quick_sale_stock_correction_token", None)
    extra = dict(body.get("extra_info") or {})
    extra.pop("quick_sale_request_id", None)
    body["extra_info"] = extra
    return body


def retry_corrected_quick_sale(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    token: str,
    payload: dict,
) -> QuickSaleInvoiceJob:
    correction = _find_quick_sales_correction_by_token(
        db, business_id=business_id, request_token=token
    )
    job_id = (correction.extra_info or {}).get("quick_sale_job_id") if correction else None
    if job_id is None or correction.status != "posted":
        raise ApiError(
            "STOCK_CORRECTION_NOT_FOUND", "اصلاح قطعی این فروش یافت نشد.", http_status=404
        )
    request_id = (
        db.query(QuickSaleInvoiceJob.request_id)
        .filter_by(
            id=job_id,
            business_id=business_id,
            user_id=user_id,
        )
        .scalar()
    )
    job = _sale_for_user(db, business_id, user_id, request_id) if request_id else None
    if job is None:
        raise ApiError("QUICK_SALE_JOB_NOT_FOUND", "درخواست فروش سریع یافت نشد", http_status=404)
    if _sale_body(payload) != _sale_body(job.payload):
        raise ApiError(
            "STOCK_CORRECTION_SALE_CHANGED",
            "محتوای فروش پس از اصلاح موجودی تغییر کرده است.",
            http_status=409,
        )
    if job.payload.get("_quick_sale_stock_correction_token") == token:
        return job
    if job.status != "failed" or job.error_code not in STOCK_SHORTAGE_CODES:
        raise ApiError(
            "STOCK_CORRECTION_JOB_NOT_ELIGIBLE", "فروش قابل ارسال دوباره نیست.", http_status=409
        )
    job.payload = {**job.payload, "_quick_sale_stock_correction_token": token}
    job.status = "queued"
    job.available_at = datetime.utcnow()
    job.finished_at = None
    job.error_code = job.error_message = job.error_details = None
    db.flush()
    return job
