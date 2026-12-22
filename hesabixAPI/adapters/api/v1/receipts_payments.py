"""
API endpoints برای دریافت و پرداخت (Receipt & Payment)

این ماژول شامل endpoint های مربوط به مدیریت اسناد دریافت و پرداخت است.
اسناد دریافت برای ثبت دریافتی از مشتریان و اسناد پرداخت برای ثبت پرداخت به تامین‌کنندگان استفاده می‌شوند.

### روش‌های پرداخت پشتیبانی شده:
- نقدی (Cash)
- چک (Check)
- کارت بانکی (Card)
- انتقال آنلاین (Online)
- سایر (Other)
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Request, Body, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
import io
import json
import datetime
import re
import base64

from adapters.db.session import get_db
from adapters.db.models.document import Document
from app.core.auth_dependency import get_current_user, AuthContext
from app.core.responses import success_response, format_datetime_fields, ApiError
from app.core.cache import get_cache
from app.core.permissions import require_business_management_dep, require_business_access, require_business_permission_dep, require_business_permission_by_entity_dep
from app.services.receipt_payment_service import DOCUMENT_TYPE_RECEIPT, DOCUMENT_TYPE_PAYMENT
from adapters.api.v1.schemas import QueryInfo, SuccessResponse
from adapters.api.v1.list_query_common import DocumentListQueryBody, document_list_query_to_dict
from adapters.api.v1.schema_models.receipt_payment import (
    ReceiptPaymentCreateRequest,
    ReceiptPaymentResponse,
    ReceiptPaymentListResponse
)
from app.services.receipt_payment_service import (
    create_receipt_payment,
    get_receipt_payment,
    list_receipts_payments,
    delete_receipt_payment,
    update_receipt_payment,
)
from adapters.db.models.business import Business
from adapters.db.models.user import User
from adapters.db.models.business_print_settings import BusinessPrintSettings
from app.services.file_storage_service import FileStorageService
from app.services.pdf.template_renderer import render_template


router = APIRouter(tags=["دریافت و پرداخت", "مدیریت مالی"])


@router.post(
    "/businesses/{business_id}/receipts-payments",
    summary="لیست اسناد دریافت و پرداخت",
    description="جستجو و فیلتر. ابزار MCP: `search_receipts_payments`.",
)
@require_business_access("business_id")
async def list_receipts_payments_endpoint(
    request: Request,
    business_id: int,
    body: DocumentListQueryBody,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    """لیست اسناد دریافت و پرداخت با QueryInfo و فیلترهای تخت."""
    query_dict = document_list_query_to_dict(body, request=request)

    # کش نتایج لیست دریافت/پرداخت
    cache = get_cache()
    cache_key = None
    fiscal_year_id = query_dict.get("fiscal_year_id")
    document_type = query_dict.get("document_type")  # "receipt" یا "payment"

    if cache.enabled:
        import json, hashlib
        key_payload = {
            "business_id": business_id,
            "query": query_dict,
        }
        key_str = json.dumps(key_payload, sort_keys=True, ensure_ascii=False)
        key_hash = hashlib.sha256(key_str.encode("utf-8")).hexdigest()[:16]
        cache_key = f"receipts_payments_list:{key_hash}"
        cached = cache.get(cache_key)
        if cached is not None:
            return success_response(
                data=cached,
                request=request,
                message="RECEIPTS_PAYMENTS_LIST_FETCHED"
            )

    result = list_receipts_payments(db, business_id, query_dict)
    result["items"] = [format_datetime_fields(item, request) for item in result.get("items", [])]

    # ذخیره در cache با tag-based caching
    if cache.enabled and cache_key:
        cache.set_with_documents_tag(
            key=cache_key,
            value=result,
            business_id=business_id,
            fiscal_year_id=fiscal_year_id,
            document_type=document_type,
            ttl=60
        )
    
    return success_response(
        data=result,
        request=request,
        message="RECEIPTS_PAYMENTS_LIST_FETCHED"
    )


@router.post(
    "/businesses/{business_id}/receipts-payments/create",
    summary="ایجاد سند دریافت یا پرداخت",
    description="""
    ایجاد سند دریافت یا پرداخت جدید. ابزار MCP: `create_receipt_payment` (نیازمند تأیید).
    
    ### انواع سند:
    - **receipt**: دریافت وجه از مشتریان
    - **payment**: پرداخت به تامین‌کنندگان
    
    ### روش‌های پرداخت:
    - `cash` - نقدی
    - `check` - چکی (نیاز به اطلاعات چک)
    - `card` - کارتی
    - `online` - آنلاین
    
    ### نکات:
    - برای چک، اطلاعات چک الزامی است
    - می‌توان به فاکتور مرتبط کرد
    - خودکار در دفتر کل ثبت می‌شود
    """,
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "سند ایجاد شد",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "سند دریافت ایجاد شد",
                        "data": {"id": 123, "code": "REC-1001"}
                    }
                }
            }
        }
    }
)
@require_business_access("business_id")
async def create_receipt_payment_endpoint(
    request: Request,
    business_id: int = Path(..., description="شناسه کسب‌وکار", examples={"example": {"value": 1}}, gt=0),
    body: Dict[str, Any] = Body(..., description="اطلاعات سند"),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("people_transactions", "add")),
):
    """
    ایجاد سند دریافت یا پرداخت
    
    Body باید شامل موارد زیر باشد:
    {
        "document_type": "receipt" | "payment",
        "document_date": "2025-01-15T10:30:00",
        "currency_id": 1,
        "description": "توضیحات کلی سند (اختیاری)",
        "person_lines": [
            {
                "person_id": 123,
                "person_name": "علی احمدی",
                "amount": 1000000,
                "description": "توضیحات (اختیاری)"
            }
        ],
        "account_lines": [
            {
                "account_id": 456,
                "amount": 1000000,
                "transaction_type": "bank" | "cash_register" | "petty_cash" | "check",
                "transaction_date": "2025-01-15T10:30:00",
                "commission": 5000,  // اختیاری
                "description": "توضیحات (اختیاری)",
                // اطلاعات اضافی بر اساس نوع تراکنش:
                "bank_id": "123",  // برای نوع bank
                "bank_name": "بانک ملی",
                "cash_register_id": "456",  // برای نوع cash_register
                "cash_register_name": "صندوق اصلی",
                "petty_cash_id": "789",  // برای نوع petty_cash
                "petty_cash_name": "تنخواهگردان فروش",
                "check_id": "101",  // برای نوع check
                "check_number": "123456"
            }
        ],
        "extra_info": {}  // اختیاری
    }
    """
    created = create_receipt_payment(db, business_id, ctx.get_user_id(), body)
    
    return success_response(
        data=format_datetime_fields(created, request),
        request=request,
        message="RECEIPT_PAYMENT_CREATED"
    )


@router.post(
    "/businesses/{business_id}/receipts-payments/bulk-upsert",
    summary="ایجاد/ویرایش گروهی دریافت و پرداخت",
    description=(
        "بدنه: `{ items:[{client_ref?, document_id?, payload}], migration_mode? }`؛ "
        "حداکثر ۲۰۰ آیتم؛ payload همان بدنه ایجاد تکی است. ابزار MCP تکی: `create_receipt_payment` / `update_receipt_payment`."
    ),
)
@require_business_access("business_id")
async def bulk_upsert_receipts_payments_endpoint(
    request: Request,
    business_id: int = Path(..., gt=0),
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    from app.services.receipt_payment_bulk_upsert_service import (
        bulk_upsert_receipts_payments_integration,
    )

    data = bulk_upsert_receipts_payments_integration(db, business_id, ctx, body)
    return success_response(
        data=data,
        request=request,
        message="BULK_RECEIPT_PAYMENT_UPSERT_COMPLETED",
    )


@router.get(
    "/receipts-payments/{document_id}",
    summary="جزئیات سند دریافت/پرداخت",
    description="ابزار MCP: `get_receipt_payment`. extra_info در MCP برنمی‌گردد.",
)
async def get_receipt_payment_endpoint(
    request: Request,
    document_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    """دریافت جزئیات سند"""
    result = get_receipt_payment(db, document_id)
    
    if not result:
        raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND",
            http_status=404
        )
    
    # بررسی دسترسی
    business_id = result.get("business_id")
    if business_id and not ctx.can_access_business(business_id):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    return success_response(
        data=format_datetime_fields(result, request),
        request=request,
        message="RECEIPT_PAYMENT_DETAILS"
    )


def _validate_receipt_payment_document(document: Document) -> bool:
    """Validator برای بررسی اینکه سند از نوع receipt یا payment باشد"""
    return document.document_type in (DOCUMENT_TYPE_RECEIPT, DOCUMENT_TYPE_PAYMENT)


@router.delete(
    "/receipts-payments/{document_id}",
    summary="حذف سند دریافت/پرداخت",
    description="ابزار MCP: `delete_receipt_payment` (نیازمند تأیید).",
)
async def delete_receipt_payment_endpoint(
    request: Request,
    document_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people_transactions", "delete", Document, "document_id", entity_validator=_validate_receipt_payment_document)),
):
    """حذف سند"""
    # دریافت سند برای بررسی دسترسی
    result = get_receipt_payment(db, document_id)
    
    if result:
        business_id = result.get("business_id")
        if business_id and not ctx.can_access_business(business_id):
            raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    ok = delete_receipt_payment(db, document_id)
    
    if not ok:
        raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND",
            http_status=404
        )
    
    return success_response(
        data=None,
        request=request,
        message="RECEIPT_PAYMENT_DELETED"
    )


@router.put(
    "/receipts-payments/{document_id}",
    summary="ویرایش سند دریافت/پرداخت",
    description="ابزار MCP: `update_receipt_payment` (نیازمند تأیید).",
)
async def update_receipt_payment_endpoint(
    request: Request,
    document_id: int,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people_transactions", "edit", Document, "document_id", entity_validator=_validate_receipt_payment_document)),
):
    """ویرایش سند"""
    # دریافت سند برای بررسی دسترسی
    result = get_receipt_payment(db, document_id)
    if not result:
        raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND", http_status=404)

    business_id = result.get("business_id")
    if business_id and not ctx.can_access_business(business_id):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)

    updated = update_receipt_payment(db, document_id, ctx.get_user_id(), body)
    return success_response(
        data=format_datetime_fields(updated, request),
        request=request,
        message="RECEIPT_PAYMENT_UPDATED",
    )


@router.post(
    "/businesses/{business_id}/receipts-payments/export/excel",
    summary="خروجی Excel لیست اسناد دریافت و پرداخت",
    description="خروجی باینری Excel است و در MCP ثبت نشده. JSON: `search_receipts_payments`.",
)
@require_business_access("business_id")
async def export_receipts_payments_excel(
    business_id: int,
    request: Request,
    body: Dict[str, Any] = Body(...),
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی Excel لیست اسناد دریافت و پرداخت"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from app.core.i18n import negotiate_locale, get_translator, apply_format, ARABIC_SCRIPT_LOCALES
    
    # Build query dict from flat body
    # For export, we limit to reasonable number to prevent memory issues
    max_export_records = 10000
    take_value = min(int(body.get("take", 1000)), max_export_records)
    
    query_dict = {
        "take": take_value,
        "skip": int(body.get("skip", 0)),
        "sort_by": body.get("sort_by"),
        "sort_desc": bool(body.get("sort_desc", False)),
        "sort": body.get("sort") if isinstance(body.get("sort"), list) else None,
        "search": body.get("search"),
        "search_fields": body.get("search_fields"),
        "filters": body.get("filters"),
        "document_type": body.get("document_type"),
        "from_date": body.get("from_date"),
        "to_date": body.get("to_date"),
        "fiscal_year_id": body.get("fiscal_year_id"),
        "project_id": body.get("project_id"),
        "person_id": body.get("person_id"),
    }

    result = list_receipts_payments(db, business_id, query_dict)
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Check if we hit the limit
    if len(items) >= max_export_records:
        # Add a warning row to indicate data was truncated
        warning_item = {
            "code": "⚠️ هشدار",
            "document_type": "حداکثر ۱۰,۰۰۰ رکورد قابل export است",
            "document_date": "",
            "total_amount": "",
            "person_lines_count": "",
            "account_lines_count": "",
            "created_by_name": "",
            "registered_at": "",
        }
        items.append(warning_item)

    # Handle selected rows
    selected_only = bool(body.get('selected_only', False))
    selected_indices = body.get('selected_indices')
    if selected_only and selected_indices is not None:
        indices = None
        if isinstance(selected_indices, str):
            try:
                indices = json.loads(selected_indices)
            except (json.JSONDecodeError, TypeError):
                indices = None
        elif isinstance(selected_indices, list):
            indices = selected_indices
        if isinstance(indices, list):
            items = [items[i] for i in indices if isinstance(i, int) and 0 <= i < len(items)]

    # Prepare headers based on export_columns (order + visibility)
    headers: List[str] = []
    keys: List[str] = []
    export_columns = body.get('export_columns')
    if export_columns:
        for col in export_columns:
            key = col.get('key')
            label = col.get('label', key)
            if key:
                keys.append(str(key))
                headers.append(str(label))
    else:
        # Default columns for receipts/payments
        default_columns = [
            ('code', 'کد سند'),
            ('document_type_name', 'نوع سند'),
            ('document_date', 'تاریخ سند'),
            ('total_amount', 'مبلغ کل'),
            ('person_names', 'اشخاص'),
            ('account_lines_count', 'تعداد حساب‌ها'),
            ('created_by_name', 'ایجادکننده'),
            ('registered_at', 'تاریخ ثبت'),
        ]
        for key, label in default_columns:
            if items and key in items[0]:
                keys.append(key)
                headers.append(label)

    # Create workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Receipts & Payments"

    # Locale and RTL/LTR handling
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    if locale in ARABIC_SCRIPT_LOCALES:
        try:
            ws.sheet_view.rightToLeft = True
        except Exception:
            pass

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))

    # Write header row
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border

    # Write data rows
    for row_idx, item in enumerate(items, 2):
        for col_idx, key in enumerate(keys, 1):
            value = item.get(key, "")
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = border
            
            # RTL alignment for Persian text
            if isinstance(value, str) and any('\u0600' <= c <= '\u06FF' for c in value):
                cell.alignment = Alignment(horizontal="right")

    # Auto-width columns
    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        ws.column_dimensions[column_letter].width = min(max_length + 2, 50)

    # Save to bytes
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    # Build meaningful filename
    biz_name = ""
    try:
        b = db.query(Business).filter(Business.id == business_id).first()
        if b is not None:
            biz_name = b.name or ""
    except Exception:
        biz_name = ""
    
    def slugify(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    
    base = "receipts_payments"
    if biz_name:
        base += f"_{slugify(biz_name)}"
    if selected_only:
        base += "_selected"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    content = buffer.getvalue()
    
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(content)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.get(
    "/receipts-payments/{document_id}/pdf",
    summary="خروجی PDF تک سند دریافت/پرداخت",
    description="خروجی باینری PDF است و در MCP ثبت نشده. JSON: `get_receipt_payment`.",
)
async def export_single_receipt_payment_pdf(
    document_id: int,
    request: Request,
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    template_id: int | None = None,
):
    """خروجی PDF تک سند دریافت/پرداخت"""
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
    from app.core.i18n import negotiate_locale, get_translator, apply_format
    from html import escape
    
    # دریافت سند
    result = get_receipt_payment(db, document_id)
    if not result:
        raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND",
            http_status=404
        )
    
    # بررسی دسترسی
    business_id = result.get("business_id")
    if business_id and not auth_context.can_access_business(business_id):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت اطلاعات کسب‌وکار + فایل‌های گرافیکی (لوگو/مهر/امضا)
    business_name = ""
    business_logo_data_uri: Optional[str] = None
    business_stamp_data_uri: Optional[str] = None
    owner_signature_data_uri: Optional[str] = None
    receipt_print_cfg: Dict[str, Any] = {
        "stamp_scale_percent": 100,
        "signature_scale_percent": 100,
    }
    storage = FileStorageService(db)

    async def _load_image_data_uri(file_id_str: Optional[str]) -> Optional[str]:
        if not file_id_str:
            return None
        try:
            from uuid import UUID
            try:
                file_data = await storage.download_file(UUID(str(file_id_str)))
            except Exception:
                return None
            content: bytes = file_data.get("content") or b""
            if not content:
                return None
            mime = file_data.get("mime_type") or "image/png"
            b64 = base64.b64encode(content).decode("ascii")
            return f"data:{mime};base64,{b64}"
        except Exception:
            return None

    try:
        b = db.query(Business).filter(Business.id == business_id).first()
        if b is not None:
            business_name = b.name or ""
            # تنظیمات چاپ (all یا بر اساس نوع سند receipt/payment)
            try:
                rows = (
                    db.query(BusinessPrintSettings)
                    .filter(BusinessPrintSettings.business_id == business_id)
                    .all()
                )
            except Exception:
                rows = []

            def _pick_cfg() -> dict:
                from app.services.print_stamp_scale import (
                    STAMP_SCALE_DEFAULT,
                    clamp_scale_percent,
                )

                cfg = {
                    "show_logo": True,
                    "show_stamp": True,
                    "footer_note": None,
                    "stamp_scale_percent": STAMP_SCALE_DEFAULT,
                    "signature_scale_percent": STAMP_SCALE_DEFAULT,
                }
                per_type = None

                def _row_cfg(r) -> dict:
                    return {
                        "show_logo": bool(getattr(r, "show_logo", True)),
                        "show_stamp": bool(getattr(r, "show_stamp", True)),
                        "footer_note": getattr(r, "footer_note", None),
                        "stamp_scale_percent": clamp_scale_percent(
                            getattr(r, "stamp_scale_percent", STAMP_SCALE_DEFAULT)
                        ),
                        "signature_scale_percent": clamp_scale_percent(
                            getattr(r, "signature_scale_percent", STAMP_SCALE_DEFAULT)
                        ),
                    }

                for r in rows:
                    if r.document_type == "all":
                        cfg = _row_cfg(r)
                    elif r.document_type in ("receipt", "payment"):
                        per_type = _row_cfg(r)
                if per_type:
                    merged = dict(cfg)
                    merged.update({k: v for k, v in per_type.items() if v is not None})
                    return merged
                return cfg

            cfg = _pick_cfg()
            if cfg.get("show_logo", True):
                business_logo_data_uri = await _load_image_data_uri(getattr(b, "logo_file_id", None))
            if cfg.get("show_stamp", True):
                business_stamp_data_uri = await _load_image_data_uri(getattr(b, "stamp_file_id", None))
                try:
                    owner_user = db.query(User).filter(User.id == b.owner_id).first()
                except Exception:
                    owner_user = None
                if owner_user is not None:
                    owner_signature_data_uri = await _load_image_data_uri(getattr(owner_user, "signature_file_id", None))
            receipt_print_cfg = cfg
    except Exception:
        business_name = business_name or ""

    # Locale handling
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    
    # آماده‌سازی داده‌ها
    doc_type_name = result.get("document_type_name", "")
    doc_code = result.get("code", "")
    doc_date = result.get("document_date", "")
    total_amount = result.get("total_amount", 0)
    description = result.get("description", "")
    person_lines = result.get("person_lines", [])
    account_lines = result.get("account_lines", [])
    
    # تاریخ تولید
    now = datetime.datetime.now().strftime('%Y/%m/%d %H:%M')
    title_text = apply_format(tr.t("UI_DOC_TYPE_NAME_DOCUMENT", default="{doc_type_name} Document"), doc_type_name=doc_type_name)
    label_biz = tr.t("UI_BUSINESS", default="Business")
    label_date = tr.t("UI_GENERATED_DATE", default="Generated Date")
    try:
        from app.services.print_footer_settings import build_generated_at_pdf_footer

        pn = ""
        try:
            pn = auth_context.get_user_name() or ""
        except Exception:
            pn = ""
        footer_text = build_generated_at_pdf_footer(
            db,
            business_id,
            formatted_generated_at=now,
            preparer_name=(result.get("created_by_name") or pn or None),
            is_fa=is_fa,
            locale=locale,
        )
    except Exception:
        footer_text = apply_format(tr.t("UI_GENERATED_AT_NOW", default="Generated at {now}"), now=now)

    # تلاش برای رندر با قالب سفارشی (receipts_payments/detail)
    resolved_html = None
    try:
        from app.services.report_template_service import ReportTemplateService
        explicit_template_id = None
        try:
            if template_id is not None:
                explicit_template_id = int(template_id)
        except Exception:
            explicit_template_id = None
        template_context = {
            "business_id": business_id,
            "business_name": business_name,
            "document": result,
            "person_lines": person_lines,
            "account_lines": account_lines,
            "code": doc_code,
            "document_date": doc_date,
            "total_amount": total_amount,
            "description": description,
            "title_text": title_text,
            "generated_at": now,
            "is_fa": is_fa,
            "tr": tr,
            "business_logo_data_uri": business_logo_data_uri,
            "business_stamp_data_uri": business_stamp_data_uri,
            "owner_signature_data_uri": owner_signature_data_uri,
        }
        from app.services.print_stamp_scale import receipt_stamp_signature_sizes

        template_context.update(
            receipt_stamp_signature_sizes(
                receipt_print_cfg.get("stamp_scale_percent", 100),
                receipt_print_cfg.get("signature_scale_percent", 100),
            )
        )
        resolved_html = ReportTemplateService.try_render_resolved(
            db=db,
            business_id=business_id,
            module_key="receipts_payments",
            subtype="detail",
            context=template_context,
            explicit_template_id=explicit_template_id,
        )
    except Exception:
        resolved_html = None

    # HTML پیش‌فرض در نبود قالب: فایل قالب + پارامترها
    try:
        qp = request.query_params
        paper_size = qp.get("paper_size")
        orientation = qp.get("orientation")
        disposition = qp.get("disposition") or "attachment"
    except Exception:
        paper_size = None
        orientation = None
        disposition = "attachment"
    from app.services.print_stamp_scale import receipt_stamp_signature_sizes

    _rp_sizes = receipt_stamp_signature_sizes(
        receipt_print_cfg.get("stamp_scale_percent", 100),
        receipt_print_cfg.get("signature_scale_percent", 100),
    )
    html_content = resolved_html or render_template(
        "pdf/receipts_payments/detail.html",
        {
            "business_id": business_id,
            "business_name": business_name,
            "document": result,
            "person_lines": person_lines,
            "account_lines": account_lines,
            "code": doc_code,
            "document_date": doc_date,
            "total_amount": total_amount,
            "description": description,
            "title_text": title_text,
            "generated_at": now,
            "is_fa": is_fa,
            "tr": tr,
            "paper_size": paper_size,
            "orientation": orientation,
            "footer_text": footer_text,
            "business_logo_data_uri": business_logo_data_uri,
            "business_stamp_data_uri": business_stamp_data_uri,
            "owner_signature_data_uri": owner_signature_data_uri,
            **_rp_sizes,
        },
    )

    font_config = FontConfiguration()
    pdf_bytes = HTML(string=html_content).write_pdf(font_config=font_config)

    # Build filename
    def slugify(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    
    filename = f"receipt_payment_{slugify(doc_code)}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.post(
    "/businesses/{business_id}/receipts-payments/export/pdf",
    summary="خروجی PDF لیست اسناد دریافت و پرداخت",
    description="خروجی باینری PDF است و در MCP ثبت نشده. JSON: `search_receipts_payments`.",
)
@require_business_access("business_id")
async def export_receipts_payments_pdf(
    business_id: int,
    request: Request,
    body: Dict[str, Any] = Body(...),
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی PDF لیست اسناد دریافت و پرداخت"""
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
    from app.core.i18n import negotiate_locale, get_translator, apply_format
    from html import escape
    
    # Build query dict from flat body
    # For export, we limit to reasonable number to prevent memory issues
    max_export_records = 10000
    take_value = min(int(body.get("take", 1000)), max_export_records)
    
    query_dict = {
        "take": take_value,
        "skip": int(body.get("skip", 0)),
        "sort_by": body.get("sort_by"),
        "sort_desc": bool(body.get("sort_desc", False)),
        "sort": body.get("sort") if isinstance(body.get("sort"), list) else None,
        "search": body.get("search"),
        "search_fields": body.get("search_fields"),
        "filters": body.get("filters"),
        "document_type": body.get("document_type"),
        "from_date": body.get("from_date"),
        "to_date": body.get("to_date"),
        "fiscal_year_id": body.get("fiscal_year_id"),
        "project_id": body.get("project_id"),
        "person_id": body.get("person_id"),
    }

    result = list_receipts_payments(db, business_id, query_dict)
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]

    # Handle selected rows
    selected_only = bool(body.get('selected_only', False))
    selected_indices = body.get('selected_indices')
    if selected_only and selected_indices is not None:
        indices = None
        if isinstance(selected_indices, str):
            try:
                indices = json.loads(selected_indices)
            except (json.JSONDecodeError, TypeError):
                indices = None
        elif isinstance(selected_indices, list):
            indices = selected_indices
        if isinstance(indices, list):
            items = [items[i] for i in indices if isinstance(i, int) and 0 <= i < len(items)]

    # Prepare headers and data
    headers: List[str] = []
    keys: List[str] = []
    export_columns = body.get('export_columns')
    if export_columns:
        for col in export_columns:
            key = col.get('key')
            label = col.get('label', key)
            if key:
                keys.append(str(key))
                headers.append(str(label))
    else:
        # Default columns for receipts/payments
        default_columns = [
            ('code', 'کد سند'),
            ('document_type_name', 'نوع سند'),
            ('document_date', 'تاریخ سند'),
            ('total_amount', 'مبلغ کل'),
            ('person_names', 'اشخاص'),
            ('account_lines_count', 'تعداد حساب‌ها'),
            ('created_by_name', 'ایجادکننده'),
            ('registered_at', 'تاریخ ثبت'),
        ]
        for key, label in default_columns:
            if items and key in items[0]:
                keys.append(key)
                headers.append(label)

    # Get business name
    business_name = ""
    try:
        b = db.query(Business).filter(Business.id == business_id).first()
        if b is not None:
            business_name = b.name or ""
    except Exception:
        business_name = ""

    # Locale handling
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    
    # Prepare data for HTML
    now = datetime.datetime.now().strftime('%Y/%m/%d %H:%M')
    title_text = tr.t("UI_RECEIPTS_PAYMENTS_LIST", default="Receipts & Payments List")
    label_biz = tr.t("UI_BUSINESS", default="Business")
    label_date = tr.t("UI_GENERATED_DATE", default="Generated Date")
    try:
        from app.services.print_footer_settings import build_generated_at_pdf_footer

        pn = ""
        try:
            pn = auth_context.get_user_name() or ""
        except Exception:
            pn = ""
        footer_text = build_generated_at_pdf_footer(
            db,
            business_id,
            formatted_generated_at=now,
            preparer_name=pn or None,
            is_fa=is_fa,
            locale=locale,
        )
    except Exception:
        footer_text = apply_format(tr.t("UI_GENERATED_AT_NOW", default="Generated at {now}"), now=now)

    # Create headers HTML
    headers_html = ''.join(f'<th>{escape(header)}</th>' for header in headers)
    
    # Create rows HTML
    rows_html = []
    for item in items:
        row_cells = []
        for key in keys:
            value = item.get(key, "")
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            row_cells.append(f'<td>{escape(str(value))}</td>')
        rows_html.append(f'<tr>{"".join(row_cells)}</tr>')

    # کانتکست برای قالب سفارشی لیست
    template_context: Dict[str, Any] = {
        "title_text": title_text,
        "business_name": business_name,
        "generated_at": now,
        "is_fa": is_fa,
        "tr": tr,
        "headers": headers,
        "keys": keys,
        "items": items,
        "table_headers_html": headers_html,
        "table_rows_html": "".join(rows_html),
    }

    # تلاش برای رندر با قالب سفارشی (receipts_payments/list)
    resolved_html = None
    try:
        from app.services.report_template_service import ReportTemplateService
        explicit_template_id = None
        try:
            if body.get("template_id") is not None:
                explicit_template_id = int(body.get("template_id"))
        except Exception:
            explicit_template_id = None
        resolved_html = ReportTemplateService.try_render_resolved(
            db=db,
            business_id=business_id,
            module_key="receipts_payments",
            subtype="list",
            context=template_context,
            explicit_template_id=explicit_template_id,
        )
    except Exception:
        resolved_html = None

    # HTML پیش‌فرض جدول با قالب فایل
    disposition = "attachment"
    try:
        disposition = str(body.get("disposition") or "attachment")
    except Exception:
        disposition = "attachment"
    paper_size = None
    orientation = None
    try:
        paper_size = body.get("paper_size")
        orientation = body.get("orientation")
    except Exception:
        pass
    final_html = resolved_html or render_template(
        "pdf/receipts_payments/list.html",
        {
            **template_context,
            "title_text": title_text,
            "paper_size": paper_size,
            "orientation": orientation,
            "footer_text": footer_text,
        },
    )

    font_config = FontConfiguration()
    pdf_bytes = HTML(string=final_html).write_pdf(font_config=font_config)

    # Build meaningful filename
    def slugify(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    
    base = "receipts_payments"
    if business_name:
        base += f"_{slugify(business_name)}"
    if selected_only:
        base += "_selected"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )

