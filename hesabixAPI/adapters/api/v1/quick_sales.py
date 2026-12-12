from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, datetime
from typing import Annotated, Any, Dict

from fastapi import APIRouter, Body, Depends, Query, Request, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from adapters.db.models.document import Document
from adapters.db.models.person import PersonType
from adapters.db.models.product_instance import ProductInstance
from adapters.db.models.quick_sales_settings import QuickSalesSetting
from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.permissions import (
    has_business_permission_for_business,
    require_business_access_dep,
    require_business_permission_dep,
    require_invoice_type_permission_from_payload_dep,
    user_can_change_invoice_unit_price,
)
from app.core.quick_sales_plugin_dependency import require_quick_sales_plugin_active
from app.core.responses import ApiError, success_response
from app.services.quick_sale_invoice_job_service import (
    dismiss_quick_sale_invoice_job,
    enqueue_quick_sale_invoice,
    find_quick_sale_invoice,
    get_quick_sale_invoice_job,
    list_quick_sale_invoice_jobs,
    serialize_quick_sale_job,
)
from app.services.quick_sales_service import (
    create_quick_sales_payment_button,
    delete_quick_sales_payment_button,
    get_configured_anonymous_customer,
    get_or_create_anonymous_customer,
    get_quick_sales_customer_balance,
    get_quick_sales_settings,
    list_quick_sales_payment_buttons,
    list_quick_sales_payment_default_shortcuts,
    list_quick_sales_pinned_products,
    lookup_quick_sale_variant_token,
    reorder_quick_sales_payment_buttons,
    set_quick_sales_payment_button_shortcut,
    set_quick_sales_payment_button_shortcuts,
    set_quick_sales_payment_default_shortcuts,
    set_quick_sales_pinned_products,
    update_quick_sales_payment_button,
    update_quick_sales_settings,
)

logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/businesses/{business_id}/quick-sales",
    tags=["quick-sales"],
    dependencies=[Depends(require_quick_sales_plugin_active)],
)


@router.get("/variant-lookup", summary="تطبیق دقیق کد یا بارکد در فروش سریع")
def quick_sale_variant_lookup(
    request: Request,
    business_id: int,
    token: Annotated[str, Query(min_length=1, max_length=128)],
    _: Annotated[None, Depends(require_business_permission_dep("products", "view"))],
    ctx: Annotated[AuthContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    include_products: bool = False,
) -> dict:
    matches = lookup_quick_sale_variant_token(
        db, business_id, token, include_products=include_products
    )
    if (matches or include_products) and ctx.has_business_permission("inventory", "read"):
        from adapters.api.v1.product_instances import _instance_search_payload

        code = token.strip()
        serials = (
            db.query(ProductInstance)
            .filter(
                ProductInstance.business_id == business_id,
                or_(ProductInstance.barcode == code, ProductInstance.serial_number == code),
            )
            .order_by(ProductInstance.id)
            .all()
        )
        for serial in serials:
            data = _instance_search_payload(serial)
            matches.append(
                {
                    "id": data["product_id"],
                    "name": data["product_name"],
                    "serial": data["serial_number"],
                    "instance_id": data["id"],
                    "instance_warehouse_id": data["warehouse_id"],
                    "instance_expired": data["is_expired"],
                }
            )
    return success_response(matches, request)


def _anonymous_customer_data(customer) -> dict:
    person_types = []
    if customer.person_types:
        try:
            parsed_types = json.loads(customer.person_types)
            person_types = parsed_types if isinstance(parsed_types, list) else []
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning(
                "Failed to parse person_types for customer %s: %s",
                customer.id,
                exc,
            )
    return {
        "id": customer.id,
        "name": customer.alias_name,
        "is_customer": PersonType.CUSTOMER.value in person_types,
    }


def _can(ctx: AuthContext, db: Session, business_id: int, section: str, action: str) -> bool:
    return has_business_permission_for_business(ctx, db, business_id, section, action)


def _body_date(value: Any) -> date:
    try:
        return datetime.fromisoformat(str(value)).date()
    except Exception as exc:
        raise ApiError("INVALID_DATE", "INVALID_DATE", http_status=400) from exc


@router.post(
    "/invoices",
    summary="ثبت async فاکتور فروش سریع",
    description="ابزار MCP: `enqueue_quick_sale` (نیازمند تأیید).",
)
def enqueue_quick_sale_invoice_endpoint(
	request: Request,
	response: Response,
	business_id: int,
	payload: Dict[str, Any] = Body(...),
	_: None = Depends(require_business_permission_dep("invoices", "add")),
	__: None = Depends(require_invoice_type_permission_from_payload_dep("add")),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> dict:
	if os.getenv("HESABIX_BACKGROUND_JOBS_ENABLED", "true").strip().lower() in {"0", "false", "no", "off"}:
		raise ApiError("QUICK_SALE_ASYNC_WORKER_DISABLED", "QUICK_SALE_ASYNC_WORKER_DISABLED",
			http_status=503,
		)
	job_payload = dict(payload)
	extra = dict(job_payload.get("extra_info") or {})
	extra.pop("_stock_override", None)
	if extra.get("quick_sale") is not True or job_payload.get("invoice_type") != "invoice_sales":
		raise ApiError("QUICK_SALE_ASYNC_ONLY", "QUICK_SALE_ASYNC_ONLY", http_status=400)
	request_id = str(extra.get("quick_sale_request_id") or "").strip()
	if not re.fullmatch(r"[A-Za-z0-9._:-]{16,160}", request_id):
		raise ApiError("QUICK_SALE_REQUEST_ID_REQUIRED", "QUICK_SALE_REQUEST_ID_REQUIRED", http_status=400)
	job_payload["extra_info"] = extra

	correction_token = job_payload.get("_quick_sale_stock_correction_token")
	if correction_token:
		from app.services.quick_sale_stock_correction_service import retry_corrected_quick_sale

		job = retry_corrected_quick_sale(
			db, business_id=business_id, user_id=ctx.get_user_id(),
			token=str(correction_token), payload=job_payload,
		)
		response.status_code = 202 if job.status in {"queued", "processing"} else 200
		return success_response(serialize_quick_sale_job(job), request, message="QUICK_SALE_INVOICE_QUEUED")

	requested_override = job_payload.pop("stock_override", None)
	if requested_override is not None:
		settings_row = (
			db.query(QuickSalesSetting)
			.filter(QuickSalesSetting.business_id == int(business_id))
			.first()
		)
		if not bool(settings_row and getattr(settings_row, "enable_stock_shortage_override", False)):
			raise ApiError("STOCK_OVERRIDE_DISABLED", "STOCK_OVERRIDE_DISABLED", http_status=403)
		if not _can(ctx, db, business_id, "inventory", "negative_stock_override"):
			raise ApiError("STOCK_OVERRIDE_FORBIDDEN", "STOCK_OVERRIDE_FORBIDDEN", http_status=403)
		override = requested_override if isinstance(requested_override, dict) else {}
		reason_code = str(override.get("reason_code") or "").strip()
		reason_note = str(override.get("reason_note") or "").strip()
		request_token = str(override.get("request_token") or "").strip()
		if reason_code not in {"physical_stock_exists", "urgent_sale", "other"}:
			raise ApiError("STOCK_OVERRIDE_REASON_REQUIRED", "STOCK_OVERRIDE_REASON_REQUIRED", http_status=400)
		if reason_code == "other" and not reason_note:
			raise ApiError("STOCK_OVERRIDE_NOTE_REQUIRED", "STOCK_OVERRIDE_NOTE_REQUIRED", http_status=400)
		if not request_token or len(request_token) > 80:
			raise ApiError("STOCK_OVERRIDE_TOKEN_REQUIRED", "STOCK_OVERRIDE_TOKEN_REQUIRED", http_status=400)
		extra["_stock_override"] = {
			"authorized": True,
			"authorized_by_user_id": ctx.get_user_id(),
			"reason_code": reason_code,
			"reason_note": reason_note or None,
			"request_token": request_token,
			"authorized_at": datetime.utcnow().isoformat(),
		}
	job_payload["extra_info"] = extra

	from adapters.api.v1.invoices import _user_can_select_fx_rate_for_business

	job = enqueue_quick_sale_invoice(
		db,
		business_id=business_id,
		user_id=ctx.get_user_id(),
		request_id=request_id,
		payload=job_payload,
		user_can_select_fx_rate=_user_can_select_fx_rate_for_business(db, ctx, business_id),
		user_can_change_invoice_unit_price=user_can_change_invoice_unit_price(ctx, db, business_id),
	)
	response.status_code = 202 if job.status in {"queued", "processing"} else 200
	return success_response(serialize_quick_sale_job(job), request, message="QUICK_SALE_INVOICE_QUEUED")


@router.get(
	"/invoices/jobs/{request_id}",
	summary="وضعیت ثبت async فروش سریع",
	description="ابزار MCP: `get_quick_sale_job`.",
)
def get_quick_sale_invoice_job_endpoint(
	request: Request,
	business_id: int,
	request_id: str,
	_: None = Depends(require_business_permission_dep("invoices", "add")),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> dict:
	job = get_quick_sale_invoice_job(
		db,
		business_id=business_id,
		user_id=ctx.get_user_id(),
		request_id=request_id,
	)
	if job is None:
		invoice = find_quick_sale_invoice(db, business_id, request_id)
		if invoice is not None and int(invoice.created_by_user_id or 0) == ctx.get_user_id():
			return success_response({
				"request_id": request_id,
				"status": "completed",
				"invoice_id": int(invoice.id),
				"invoice_code": invoice.code,
			}, request, message="QUICK_SALE_INVOICE_STATUS")
		raise ApiError("QUICK_SALE_JOB_NOT_FOUND", "QUICK_SALE_JOB_NOT_FOUND", http_status=404)
	return success_response(serialize_quick_sale_job(job), request, message="QUICK_SALE_INVOICE_STATUS")


@router.get(
	"/invoices/jobs",
	summary="فهرست فروش‌های سریع async جاری کاربر",
	description="صف فروش سریع ناهمزمان کاربر جاری. ابزار MCP: `list_quick_sale_jobs`.",
)
def list_quick_sale_invoice_jobs_endpoint(
	request: Request,
	business_id: int,
	_: None = Depends(require_business_permission_dep("invoices", "add")),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> dict:
	jobs = list_quick_sale_invoice_jobs(
		db,
		business_id=business_id,
		user_id=ctx.get_user_id(),
		limit=20,
	)
	return success_response(
		[serialize_quick_sale_job(job) for job in jobs],
		request,
		message="QUICK_SALE_INVOICE_JOBS",
	)


@router.post(
	"/invoices/jobs/{request_id}/dismiss",
	summary="نادیده گرفتن فروش سریع ناموفق",
	description="جاب ناموفق را از اعلان هنگام باز شدن صندوق حذف می‌کند. سبد در payload همان جاب قابل بازیابی است.",
)
def dismiss_quick_sale_invoice_job_endpoint(
	request: Request,
	business_id: int,
	request_id: str,
	_: None = Depends(require_business_permission_dep("invoices", "add")),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> dict:
	job = dismiss_quick_sale_invoice_job(
		db,
		business_id=business_id,
		user_id=ctx.get_user_id(),
		request_id=request_id,
	)
	return success_response(serialize_quick_sale_job(job), request, message="QUICK_SALE_INVOICE_DISMISSED")


@router.get(
    "/customer-balance",
    summary="مانده مشتری در فروش سریع",
    description="مانده مشتری به ارز انتخابی. ابزار MCP: `get_quick_sales_customer_balance`.",
)
def get_customer_balance_endpoint(
    request: Request,
    business_id: int,
    person_id: int,
    currency_id: int,
    as_of_date: date,
    _: None = Depends(
        require_business_permission_dep("quick_sales", "view_customer_balance")
    ),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    data = get_quick_sales_customer_balance(
        db,
        business_id=business_id,
        person_id=person_id,
        currency_id=currency_id,
        as_of_date=as_of_date,
    )
    return success_response(data, request)


@router.get(
    "/settings",
    summary="دریافت تنظیمات فروش سریع",
    description="ابزار MCP: `get_quick_sales_settings`.",
)
def get_quick_sales_settings_endpoint(
    request: Request,
    business_id: int,
    _: None = Depends(require_business_access_dep),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """دریافت تنظیمات فروش سریع"""
    data = get_quick_sales_settings(db, business_id)
    return success_response(data, request)


@router.put(
    "/settings",
    summary="ویرایش تنظیمات فروش سریع",
    description="ابزار MCP: `update_quick_sales_settings` (نیازمند تأیید).",
)
def update_quick_sales_settings_endpoint(
    request: Request,
    business_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_permission_dep("settings", "business")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """به‌روزرسانی تنظیمات فروش سریع"""
    data = update_quick_sales_settings(db, business_id, payload, ctx.get_user_id())
    return success_response(data, request, message="QUICK_SALES_SETTINGS_UPDATED")


@router.get(
    "/anonymous-customer",
    summary="دریافت مشتری ناشناس تنظیم‌شده",
    description="مشتری ناشناس از پیش تنظیم‌شده بدون ایجاد. ابزار MCP: `get_quick_sales_anonymous_customer`.",
)
def read_anonymous_customer_endpoint(
    request: Request,
    business_id: int,
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    customer = get_configured_anonymous_customer(db, business_id)
    return success_response(_anonymous_customer_data(customer), request)


@router.post(
    "/anonymous-customer",
    summary="دریافت یا ایجاد مشتری ناشناس",
    description="دریافت مشتری ناشناس پیش‌فرض یا ایجاد آن در صورت عدم وجود. ابزار MCP: `ensure_quick_sales_anonymous_customer` (نیازمند تأیید).",
)
def get_anonymous_customer_endpoint(
    request: Request,
    business_id: int,
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """دریافت یا ایجاد مشتری ناشناس"""
    try:
        customer = get_or_create_anonymous_customer(db, business_id)
        return success_response(_anonymous_customer_data(customer), request)
    except Exception as e:
        logger.error(f"Error in get_anonymous_customer_endpoint for business {business_id}: {type(e).__name__}: {str(e)}", exc_info=True)
        raise


@router.get(
    "/pinned-products",
    summary="کالاهای ثابت شخصی فروش سریع",
    description="فهرست مرتب کالاهایی که کاربر جاری برای خودش در فروش سریع ثابت کرده است.",
)
def list_pinned_products_endpoint(
    request: Request,
    business_id: int,
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    from adapters.api.v1.products import _apply_pricing_visibility_for_user

    data = list_quick_sales_pinned_products(
        db,
        business_id=business_id,
        user_id=ctx.get_user_id(),
    )
    data["items"] = [
        _apply_pricing_visibility_for_user(ctx, db, business_id, item)
        for item in (data.get("items") or [])
    ]
    return success_response(data, request)


@router.put(
    "/pinned-products",
    summary="ذخیره کالاهای ثابت شخصی فروش سریع",
    description="جایگزینی کامل فهرست مرتب کالاهای ثابت کاربر جاری در این کسب‌وکار.",
)
def update_pinned_products_endpoint(
    request: Request,
    business_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    from adapters.api.v1.products import _apply_pricing_visibility_for_user

    if "product_ids" not in payload:
        raise ApiError("INVALID_PINNED_PRODUCTS", "INVALID_PINNED_PRODUCTS",
            http_status=400,
        )
    data = set_quick_sales_pinned_products(
        db,
        business_id=business_id,
        user_id=ctx.get_user_id(),
        product_ids=payload.get("product_ids"),
    )
    data["items"] = [
        _apply_pricing_visibility_for_user(ctx, db, business_id, item)
        for item in (data.get("items") or [])
    ]
    return success_response(data, request, message="QUICK_SALES_PINNED_PRODUCTS_UPDATED")


@router.get("/payment-buttons", summary="دکمه‌های پرداخت فروش سریع", description="ابزار MCP: `list_quick_sales_payment_buttons`.")
def list_payment_buttons_endpoint(
    request: Request,
    business_id: int,
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    data = list_quick_sales_payment_buttons(db, business_id, ctx.get_user_id())
    return success_response(data, request)


@router.post("/payment-buttons", summary="ایجاد دکمه پرداخت فروش سریع", description="ابزار MCP: `create_quick_sales_payment_button` (نیازمند تأیید).")
def create_payment_button_endpoint(
    request: Request,
    business_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    data = create_quick_sales_payment_button(
        db,
        business_id=business_id,
        user_id=ctx.get_user_id(),
        payload=payload,
        can_manage_business=_can(ctx, db, business_id, "settings", "business"),
    )
    return success_response(data, request, message="QUICK_SALES_PAYMENT_BUTTON_CREATED")


@router.put("/payment-buttons/reorder", summary="تغییر ترتیب دکمه‌های پرداخت فروش سریع", description="ابزار MCP: `reorder_quick_sales_payment_buttons` (نیازمند تأیید).")
def reorder_payment_buttons_endpoint(
    request: Request,
    business_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    data = reorder_quick_sales_payment_buttons(
        db,
        business_id=business_id,
        user_id=ctx.get_user_id(),
        button_ids=list(payload.get("button_ids") or []),
        can_manage_business=_can(ctx, db, business_id, "settings", "business"),
    )
    return success_response(data, request, message="QUICK_SALES_PAYMENT_BUTTONS_REORDERED")


@router.put(
    "/payment-buttons/{button_key}/shortcut",
    summary="تنظیم میانبر دکمه پرداخت برای کاربر جاری",
    description="ترجیح میانبر کاربر جاری است و در MCP کسب‌وکار ثبت نشده. پیش‌فرض کسب‌وکار: `update_quick_sales_default_shortcuts`.",
)
def update_payment_button_shortcut_endpoint(
    request: Request,
    business_id: int,
    button_key: str,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    if "platforms" in payload:
        data = set_quick_sales_payment_button_shortcuts(
            db,
            business_id=business_id,
            user_id=ctx.get_user_id(),
            button_key=button_key,
            platforms=payload.get("platforms"),
        )
    else:
        data = set_quick_sales_payment_button_shortcut(
            db,
            business_id=business_id,
            user_id=ctx.get_user_id(),
            button_key=button_key,
            shortcut=payload.get("shortcut"),
            mode=payload.get("mode"),
            platform=str(payload.get("platform") or "windows").strip().lower(),
        )
    return success_response(data, request, message="QUICK_SALES_PAYMENT_SHORTCUT_UPDATED")


@router.get(
    "/payment-buttons/default-shortcuts",
    summary="فهرست میانبرهای پیش‌فرض دکمه‌های مشترک فروش سریع",
    description="میانبرهای پیش‌فرض دکمه‌های پرداخت کسب‌وکار. ابزار MCP: `list_quick_sales_default_shortcuts`.",
)
def list_payment_button_default_shortcuts_endpoint(
    request: Request,
    business_id: int,
    _: None = Depends(
        require_business_permission_dep(
            "quick_sales", "manage_default_payment_shortcuts"
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    data = list_quick_sales_payment_default_shortcuts(db, business_id)
    return success_response(data, request)


@router.put(
    "/payment-buttons/default-shortcuts",
    summary="ذخیره یکجای میانبرهای پیش‌فرض دکمه‌های مشترک فروش سریع",
    description="ذخیره میانبرهای پیش‌فرض. ابزار MCP: `update_quick_sales_default_shortcuts` (نیازمند تأیید).",
)
def update_payment_button_default_shortcuts_endpoint(
    request: Request,
    business_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(
        require_business_permission_dep(
            "quick_sales", "manage_default_payment_shortcuts"
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    data = set_quick_sales_payment_default_shortcuts(
        db,
        business_id=business_id,
        items=payload.get("shortcuts"),
    )
    return success_response(
        data,
        request,
        message="QUICK_SALES_DEFAULT_PAYMENT_SHORTCUTS_UPDATED",
    )


@router.put("/payment-buttons/{button_id}", summary="ویرایش دکمه پرداخت فروش سریع", description="ابزار MCP: `update_quick_sales_payment_button` (نیازمند تأیید).")
def update_payment_button_endpoint(
    request: Request,
    business_id: int,
    button_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    data = update_quick_sales_payment_button(
        db,
        business_id=business_id,
        button_id=button_id,
        user_id=ctx.get_user_id(),
        payload=payload,
        can_manage_business=_can(ctx, db, business_id, "settings", "business"),
    )
    return success_response(data, request, message="QUICK_SALES_PAYMENT_BUTTON_UPDATED")


@router.delete("/payment-buttons/{button_id}", summary="حذف دکمه پرداخت فروش سریع", description="ابزار MCP: `delete_quick_sales_payment_button` (نیازمند تأیید).")
def delete_payment_button_endpoint(
    request: Request,
    business_id: int,
    button_id: int,
    _: None = Depends(require_business_permission_dep("invoices", "add")),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    delete_quick_sales_payment_button(
        db,
        business_id=business_id,
        button_id=button_id,
        user_id=ctx.get_user_id(),
        can_manage_business=_can(ctx, db, business_id, "settings", "business"),
    )
    return success_response({"id": button_id}, request, message="QUICK_SALES_PAYMENT_BUTTON_DELETED")


@router.get("/stock-discrepancies", summary="فهرست مغایرت‌های موجودی فروش سریع", description="ابزار MCP: `list_quick_sales_stock_discrepancies`.")
def list_stock_discrepancies_endpoint(
    request: Request,
    business_id: int,
    status: str | None = None,
    _: None = Depends(require_business_access_dep),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    if not _can(ctx, db, business_id, "inventory", "view"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    from app.services.inventory_discrepancy_service import list_cases

    return success_response(list_cases(db, business_id, status), request)


@router.post("/stock-corrections", summary="اصلاح کسری پیش از ثبت فروش سریع", description="ابزار MCP: `create_quick_sales_stock_correction` (نیازمند تأیید).")
def create_stock_correction_endpoint(
    request: Request,
    business_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_access_dep),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    failed_request_id = str(payload.get("failed_request_id") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{16,160}", failed_request_id):
        raise ApiError(
            "STOCK_CORRECTION_REQUEST_TOKEN_REQUIRED",
            "STOCK_CORRECTION_REQUEST_TOKEN_REQUIRED",
            http_status=400,
        )
    if payload.get("confirm_unexplained_physical_surplus") is not True:
        raise ApiError("PHYSICAL_SURPLUS_CONFIRMATION_REQUIRED", "PHYSICAL_SURPLUS_CONFIRMATION_REQUIRED",
            http_status=400,
        )
    if not _can(ctx, db, business_id, "goods_expense_income", "add"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    from app.services.quick_sale_stock_correction_service import correct_failed_quick_sale

    result = correct_failed_quick_sale(
        db,
        business_id=business_id,
        user_id=ctx.get_user_id(),
        failed_request_id=failed_request_id,
        document_date=_body_date(payload.get("document_date")),
        lines=payload.get("lines"),
        user_can_allocate=_can(ctx, db, business_id, "goods_expense_income", "allocate"),
        user_can_post=_can(ctx, db, business_id, "goods_expense_income", "post"),
        user_can_change_unit_cost=_can(ctx, db, business_id, "goods_expense_income", "change_unit_cost"),
    )
    db.commit()
    return success_response(result, request, message="QUICK_SALES_STOCK_CORRECTED")


@router.post(
    "/stock-discrepancies/{case_id}/resolve",
    summary="رفع مغایرت با کالای درآمدشده",
    description="رفع پرونده مغایرت موجودی با کالای درآمدشده. ابزار MCP: `resolve_quick_sales_stock_discrepancy` (نیازمند تأیید).",
)
def resolve_stock_discrepancy_endpoint(
    request: Request,
    business_id: int,
    case_id: int,
    payload: Dict[str, Any] = Body(...),
    _: None = Depends(require_business_access_dep),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    if not _can(ctx, db, business_id, "goods_expense_income", "add"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    from app.services.inventory_discrepancy_service import resolve_case_with_goods_income

    result = resolve_case_with_goods_income(
        db,
        business_id=business_id,
        case_id=case_id,
        user_id=ctx.get_user_id(),
        lines=list(payload.get("lines") or []),
        document_date=_body_date(payload.get("document_date")),
        user_can_allocate=_can(ctx, db, business_id, "goods_expense_income", "allocate"),
        user_can_post=_can(ctx, db, business_id, "goods_expense_income", "post"),
        user_can_change_unit_cost=_can(ctx, db, business_id, "goods_expense_income", "change_unit_cost"),
    )
    return success_response(result, request, message="INVENTORY_DISCREPANCY_RESOLVED")
