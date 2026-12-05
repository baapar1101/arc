from fastapi import APIRouter, Depends, HTTPException, Query, Request, Body, Form
from fastapi import UploadFile, File
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from typing import Dict, Any, List, Optional
import logging

from adapters.db.session import get_db
from adapters.api.v1.schema_models.person import (
    PersonCreateRequest,
    PersonUpdateRequest,
    PersonResponse,
    PersonListResponse,
    PersonSummaryResponse,
    PersonBankAccountCreateRequest,
    PersonShareLinkCreateRequest,
)
from adapters.api.v1.schemas import QueryInfo, SuccessResponse
from adapters.api.v1.list_query_common import QueryInfoBody, query_info_to_service_dict
from app.core.responses import success_response, format_datetime_fields, ApiError
from app.core.cache import get_cache
from app.core.auth_dependency import get_current_user, AuthContext
from app.core.permissions import require_business_management_dep, require_business_access, require_business_permission_dep, require_business_permission_by_entity_dep, require_business_access_dep
from app.core.i18n import ARABIC_SCRIPT_LOCALES, apply_format, get_request_translator, negotiate_locale, get_translator
from app.services.person_excel_import import (
    ALLOWED_CONFLICT_POLICY,
    ALLOWED_MATCH_BY,
    MAX_PERSON_IMPORT_DATA_ROWS,
    MAX_PERSON_IMPORT_FILE_BYTES,
    build_person_update_request_for_import,
    match_key_for_row,
    prepare_person_import_item,
    validate_row_as_create_request,
    parse_positive_int_code,
)
from app.services.person_service import (
    invalidate_persons_cache,
    create_person,
    get_person_by_id,
    get_persons_by_business,
    calculate_person_balances_by_currency,
    update_person,
    delete_person,
    get_person_summary,
    get_debtors_report,
    get_creditors_report,
    get_people_transactions_report,
)

logger = logging.getLogger(__name__)


def _translate_import_errors(errors: List[dict], request: Request) -> List[dict]:
    tr = get_request_translator(request)

    def _one(raw: object) -> str:
        s = str(raw)
        if ": " in s:
            prefix, code = s.rsplit(": ", 1)
            if code.isidentifier() or code == code.upper():
                return f"{prefix}: {tr.t(code, default=code)}"
        return tr.t(s, default=s)

    out: List[dict] = []
    for err in errors:
        item = dict(err)
        msgs = item.get("errors") or []
        item["errors"] = [_one(x) for x in msgs]
        out.append(item)
    return out


from app.services.person_opening_balance_service import (
    create_person_with_opening_balance,
    get_person_opening_balance_eligibility,
    update_person_with_opening_balance,
)
from app.core.permissions import has_business_permission_for_business
from app.services.person_bulk_upsert_service import bulk_upsert_persons_integration
from app.services.person_share_link_service import (
    create_share_link as create_person_share_link_service,
    get_active_share_link_for_person,
    revoke_share_link as revoke_person_share_link_service,
    serialize_share_link,
)
from adapters.db.models.person import Person
from adapters.db.models.business import Business
from adapters.db.models.fiscal_year import FiscalYear

router = APIRouter(prefix="/persons", tags=["اشخاص و مشتریان"])


@router.post("/businesses/{business_id}/persons/bulk-delete",
    summary="حذف گروهی اشخاص",
    description="حذف چندین شخص بر اساس شناسه‌ها (`ids`) یا کدها (`codes`). ابزار MCP: `bulk_delete_persons` (نیازمند تأیید).",
)
async def bulk_delete_persons_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("people", "delete")),
):
    """حذف گروهی اشخاص برای یک کسب‌وکار مشخص

    ورودی:
      - ids: لیست شناسه‌های اشخاص
      - codes: لیست کدهای اشخاص در همان کسب‌وکار
    """
    from sqlalchemy import and_ as _and
    from adapters.db.models.person import Person
    from app.services.person_service import delete_person

    ids = body.get("ids")
    codes = body.get("codes")
    deleted = 0
    skipped = 0
    errors = []

    if not ids and not codes:
        return success_response({"deleted": 0, "skipped": 0, "errors": []}, request)

    # Normalize inputs
    if isinstance(ids, list):
        try:
            ids = [int(x) for x in ids if isinstance(x, (int, str)) and str(x).isdigit()]
        except Exception:
            ids = []
    else:
        ids = []

    if isinstance(codes, list):
        try:
            codes = [int(str(x).strip()) for x in codes if str(x).strip().isdigit()]
        except Exception:
            codes = []
    else:
        codes = []

    # Delete by IDs first
    if ids:
        for pid in ids:
            try:
                person = db.query(Person).filter(_and(Person.id == pid, Person.business_id == business_id)).first()
                if person is None:
                    skipped += 1
                    errors.append(f"شخص با شناسه {pid} یافت نشد")
                    continue
                
                success, error_message = delete_person(db, pid, business_id)
                if success:
                    deleted += 1
                else:
                    skipped += 1
                    if error_message:
                        errors.append(f"شخص {person.alias_name or person.code or pid}: {error_message}")
                    else:
                        errors.append(f"شخص {person.alias_name or person.code or pid}: امکان حذف وجود ندارد")
            except Exception as e:
                skipped += 1
                errors.append(f"خطا در حذف شخص با شناسه {pid}: {str(e)}")

    # Delete by codes
    if codes:
        try:
            items = db.query(Person).filter(_and(Person.business_id == business_id, Person.code.in_(codes))).all()
            for obj in items:
                try:
                    success, error_message = delete_person(db, obj.id, business_id)
                    if success:
                        deleted += 1
                    else:
                        skipped += 1
                        if error_message:
                            errors.append(f"شخص {obj.alias_name or obj.code or obj.id}: {error_message}")
                        else:
                            errors.append(f"شخص {obj.alias_name or obj.code or obj.id}: امکان حذف وجود ندارد")
                except Exception as e:
                    skipped += 1
                    errors.append(f"خطا در حذف شخص {obj.alias_name or obj.code or obj.id}: {str(e)}")
        except Exception as e:
            # In case of query issues, treat all as skipped
            skipped += len(codes)
            errors.append(f"خطا در جستجوی اشخاص: {str(e)}")

    # Invalidate کش لیست اشخاص یک بار در انتها (بهینه‌سازی برای bulk delete)
    # اگرچه delete_person خودش invalidate می‌کند، اما این کار برای اطمینان از حذف کامل کش انجام می‌شود
    if deleted > 0:
        invalidate_persons_cache(business_id, fiscal_year_id=None)

    return success_response({
        "deleted": deleted, 
        "skipped": skipped,
        "errors": errors
    }, request)


@router.post(
    "/businesses/{business_id}/persons/bulk-upsert",
    summary="ایجاد/ویرایش گروهی اشخاص (یکپارچه‌سازی)",
    description=(
        "بدنه شامل `items`: آرایه‌ای از {client_ref?, person_id?, payload}؛ payload همان فیلدهای ایجاد/ویرایش شخص "
        "(از جمله `opening_balance` در صورت نیاز)؛ "
        "می‌توانید `create_if_update_missing` برای ایجاد پس از نبودن شخص ارسال کنید (پیش‌فرض true). "
        "حداکثر ۱۰۰۰ آیتم در هر درخواست (ابزار MCP حداکثر ۵۰). خروجی: results[{index, client_ref?, status, person_id?, ...}] و summary. ابزار MCP: `bulk_upsert_persons` (نیازمند تأیید)."
    ),
)
@require_business_access("business_id")
async def bulk_upsert_persons_integration_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    data = bulk_upsert_persons_integration(db, business_id, ctx, body)
    return success_response(data=data, request=request, message="BULK_PERSON_UPSERT_COMPLETED")


@router.post("/businesses/{business_id}/persons/create",
    summary="ایجاد شخص جدید",
    description="ایجاد شخص. ابزار MCP: `create_person` (نیازمند تأیید).",
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "شخص با موفقیت ایجاد شد",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "شخص با موفقیت ایجاد شد",
                        "data": {
                            "id": 1,
                            "business_id": 1,
                            "alias_name": "علی احمدی",
                            "person_type": "مشتری",
                            "created_at": "2024-01-01T00:00:00Z"
                        }
                    }
                }
            }
        },
        400: {
            "description": "خطا در اعتبارسنجی داده‌ها"
        },
        401: {
            "description": "عدم احراز هویت"
        },
        403: {
            "description": "عدم دسترسی به کسب و کار"
        }
    }
)
async def create_person_endpoint(
    request: Request,
    business_id: int,
    person_data: PersonCreateRequest,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_access_dep),
):
    """ایجاد شخص جدید برای کسب و کار"""
    if person_data.opening_balance is not None:
        if not has_business_permission_for_business(
            auth_context, db, business_id, "opening_balance", "edit"
        ):
            raise ApiError("OPENING_BALANCE_PERMISSION_REQUIRED", "OPENING_BALANCE_PERMISSION_REQUIRED",
                http_status=403,
            )
        result = create_person_with_opening_balance(
            db,
            business_id,
            auth_context.get_user_id(),
            person_data,
            create_person_fn=create_person,
            delete_person_fn=delete_person,
        )
    else:
        result = create_person(db, business_id, person_data)
    return success_response(
        data=format_datetime_fields(result['data'], request),
        request=request,
        message=result['message'],
    )


@router.post("/businesses/{business_id}/persons",
    summary="لیست اشخاص کسب و کار",
    description="جستجوی اشخاص. ابزار MCP: `search_persons`. Excel/PDF در MCP نیست.",
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "PERSONS_LIST_OK",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "لیست اشخاص با موفقیت دریافت شد",
                        "data": {
                            "items": [],
                            "pagination": {
                                "total": 0,
                                "page": 1,
                                "per_page": 20,
                                "total_pages": 0,
                                "has_next": False,
                                "has_prev": False
                            },
                            "query_info": {}
                        }
                    }
                }
            }
        }
    }
)
async def get_persons_endpoint(
    request: Request,
    business_id: int,
    query_info: QueryInfoBody,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
):
    """دریافت لیست اشخاص کسب و کار"""
    # دریافت سال مالی از header
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی مشخص نشده، از سال مالی جاری business استفاده می‌کنیم
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    query_dict = query_info_to_service_dict(query_info)

    # کش نتایج لیست اشخاص بر اساس پارامترها (با بهینه‌سازی tag-based)
    cache = get_cache()
    cache_key = None

    if cache.enabled:
        import json, hashlib
        # تبدیل query_info به dict برای serialize کردن (تبدیل FilterItem objects به dict)
        # استفاده از jsonable_encoder برای تبدیل Pydantic models به dict قابل serialize
        query_dict_for_cache = jsonable_encoder(query_dict)
        key_payload = {
            "business_id": business_id,
            "fiscal_year_id": fiscal_year_id,
            "query": query_dict_for_cache,
        }
        key_str = json.dumps(key_payload, sort_keys=True, ensure_ascii=False)
        key_hash = hashlib.sha256(key_str.encode("utf-8")).hexdigest()[:16]
        cache_key = f"persons_list:{key_hash}"
        cached = cache.get(cache_key)
        if cached is not None:
            cached_pagination = cached.get("pagination") if isinstance(cached, dict) else {}
            logger.info(
                "ai_connector_persons_list diagnostic_id=%s business_id=%s source=cache item_count=%s total=%s",
                getattr(request.state, "diagnostic_request_id", None),
                business_id,
                len(cached.get("items", [])) if isinstance(cached, dict) else None,
                cached_pagination.get("total") if isinstance(cached_pagination, dict) else None,
            )
            return success_response(
                data=cached,
                request=request,
                message="PERSONS_LIST_OK",
            )

    result = get_persons_by_business(db, business_id, query_dict, fiscal_year_id)
    
    # فرمت کردن تاریخ‌ها
    result['items'] = [
        format_datetime_fields(item, request) for item in result['items']
    ]

    if cache.enabled and cache_key:
        # استفاده از set_with_business_tag برای مدیریت بهتر با set ردیس
        # این متد کلید را در set های مربوط به business_id و fiscal_year_id ذخیره می‌کند
        cache.set_with_business_tag(cache_key, result, business_id=business_id, fiscal_year_id=fiscal_year_id, ttl=60)

    pagination = result.get("pagination") if isinstance(result, dict) else {}
    logger.info(
        "ai_connector_persons_list diagnostic_id=%s business_id=%s source=database item_count=%s total=%s",
        getattr(request.state, "diagnostic_request_id", None),
        business_id,
        len(result.get("items", [])) if isinstance(result, dict) else None,
        pagination.get("total") if isinstance(pagination, dict) else None,
    )
    
    return success_response(
        data=result,
        request=request,
        message="PERSONS_LIST_OK",
    )


@router.post("/businesses/{business_id}/persons/export/excel",
    summary="خروجی Excel لیست اشخاص",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
async def export_persons_excel(
    business_id: int,
    request: Request,
    body: Dict[str, Any] = Body(...),
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import io
    import json
    import datetime
    import re
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from fastapi.responses import Response

    # دریافت سال مالی از header
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی مشخص نشده، از سال مالی جاری business استفاده می‌کنیم
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # Build query dict similar to list endpoint from flat body
    take_value = min(int(body.get("take", 1000) or 1000), 10000)
    skip_value = max(int(body.get("skip", 0) or 0), 0)
    query_dict = {
        "take": take_value,
        "skip": skip_value,
        "sort_by": body.get("sort_by"),
        "sort_desc": bool(body.get("sort_desc", False)),
        "sort": body.get("sort") if isinstance(body.get("sort"), list) else None,
        "search": body.get("search"),
        "search_fields": body.get("search_fields"),
        "filters": body.get("filters"),
    }

    result = get_persons_by_business(db, business_id, query_dict, fiscal_year_id)

    items = result.get('items', [])
    # Format date/time fields using existing helper
    items = [format_datetime_fields(item, request) for item in items]

    # Apply selected indices filter if requested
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
        # Fallback to item keys if no columns provided
        if items:
            keys = list(items[0].keys())
            headers = keys

    # Create workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Persons"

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
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = border
            if locale in ARABIC_SCRIPT_LOCALES:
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
    base = "persons"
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


@router.post("/businesses/{business_id}/persons/export/pdf",
    summary="خروجی PDF لیست اشخاص",
    description="خروجی باینری PDF است و در MCP ثبت نشده.",
)
async def export_persons_pdf(
    business_id: int,
    request: Request,
    body: Dict[str, Any] = Body(...),
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import json
    import datetime
    import re
    from fastapi.responses import Response
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration

    # دریافت سال مالی از header
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی مشخص نشده، از سال مالی جاری business استفاده می‌کنیم
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # Build query dict from flat body
    take_value = min(int(body.get("take", 1000) or 1000), 10000)
    skip_value = max(int(body.get("skip", 0) or 0), 0)
    query_dict = {
        "take": take_value,
        "skip": skip_value,
        "sort_by": body.get("sort_by"),
        "sort_desc": bool(body.get("sort_desc", False)),
        "sort": body.get("sort") if isinstance(body.get("sort"), list) else None,
        "search": body.get("search"),
        "search_fields": body.get("search_fields"),
        "filters": body.get("filters"),
    }

    result = get_persons_by_business(db, business_id, query_dict, fiscal_year_id)
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]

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
        if items:
            keys = list(items[0].keys())
            headers = keys

    # Load business info for header
    business_name = ""
    try:
        biz = db.query(Business).filter(Business.id == business_id).first()
        if biz is not None:
            business_name = biz.name
    except Exception:
        business_name = ""

    # Styled HTML with dynamic direction/locale
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    html_lang = (locale or "en").replace("_", "-")
    html_dir = "rtl" if locale in ARABIC_SCRIPT_LOCALES else "ltr"

    def escape(s: Any) -> str:
        try:
            return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        except Exception:
            return str(s)

    rows_html = []
    for item in items:
        tds = []
        for key in keys:
            value = item.get(key)
            if value is None:
                value = ""
            elif isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            tds.append(f"<td>{escape(value)}</td>")
        rows_html.append(f"<tr>{''.join(tds)}</tr>")

    headers_html = ''.join(f"<th>{escape(h)}</th>" for h in headers)
    # Format report datetime based on X-Calendar-Type header
    calendar_header = request.headers.get("X-Calendar-Type", "jalali").lower()
    try:
        from app.core.calendar import CalendarConverter
        formatted_now = CalendarConverter.format_datetime(datetime.datetime.now(),
            "jalali" if calendar_header in ["jalali", "persian", "shamsi"] else "gregorian")
        now = formatted_now.get('formatted', formatted_now.get('date_time', ''))
    except Exception:
        now = datetime.datetime.now().strftime('%Y/%m/%d %H:%M')
    
    title_text = tr.t("UI_PERSONS_LIST_REPORT", default="Persons List Report")
    label_biz = tr.t("UI_BUSINESS_NAME", default="Business Name")
    label_date = tr.t("UI_REPORT_DATE", default="Report Date")
    footer_text = tr.t("UI_GENERATED_BY_HESABIX", default="Generated by Hesabix")
    page_label_left = tr.t("UI_PAGE", default="Page ")
    page_label_of = tr.t("UI_OF", default=" of ")

    # تلاش برای رندر با قالب سفارشی (persons/list)
    resolved_html = None
    try:
        from app.services.report_template_service import ReportTemplateService
        explicit_template_id = None
        try:
            if body.get("template_id") is not None:
                explicit_template_id = int(body.get("template_id"))
        except Exception:
            explicit_template_id = None
        template_context = {
            "title_text": title_text,
            "business_name": business_name,
            "generated_at": now,
            "is_fa": is_fa,
            "headers": headers,
            "keys": keys,
            "items": items,
            "table_headers_html": headers_html,
            "table_rows_html": "".join(rows_html),
        }
        resolved_html = ReportTemplateService.try_render_resolved(
            db=db,
            business_id=business_id,
            module_key="persons",
            subtype="list",
            context=template_context,
            explicit_template_id=explicit_template_id,
        )
    except Exception:
        resolved_html = None

    # Inject Persian fonts (YekanBakhFaNum/Vazirmatn) for PDF rendering
    fa_font_url_regular = ""
    fa_font_url_bold = ""
    try:
        if locale in ARABIC_SCRIPT_LOCALES:
            from app.services.pdf.template_renderer import load_farsi_font_data_uris
            fa_reg, fa_bold = load_farsi_font_data_uris()
            fa_font_url_regular = fa_reg or ""
            fa_font_url_bold = fa_bold or ""
    except Exception:
        fa_font_url_regular = ""
        fa_font_url_bold = ""
    
    font_face_css = ""
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_regular:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_regular}') format('truetype'); font-weight: 400; font-style: normal; }}
        """
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_bold:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_bold}') format('truetype'); font-weight: 700; font-style: normal; }}
        """
    
    body_font_family = "YekanBakhFaNum, Vazirmatn, Tahoma, Arial, sans-serif" if locale in ARABIC_SCRIPT_LOCALES else "Arial, sans-serif"
    
    table_html = f"""
    <html lang=\"{html_lang}\" dir=\"{html_dir}\"> 
      <head>
        <meta charset='utf-8'>
        <style>
          {font_face_css}
          @page {{
            size: A4 landscape;
            margin: 12mm;
            @bottom-{ 'left' if locale in ARABIC_SCRIPT_LOCALES else 'right' } {{
              content: "{page_label_left}" counter(page) "{page_label_of}" counter(pages);
              font-size: 10px;
              color: #666;
              font-family: {body_font_family};
            }}
          }}
          body {{
            font-family: {body_font_family};
            font-size: 11px;
            color: #222;
          }}
          .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            border-bottom: 2px solid #444;
            padding-bottom: 6px;
          }}
          .title {{
            font-size: 16px;
            font-weight: 700;
          }}
          .meta {{
            font-size: 11px;
            color: #555;
          }}
          .table-wrapper {{
            width: 100%;
          }}
          table.report-table {{
            width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
          }}
          thead th {{
            background: #f0f3f7;
            border: 1px solid #c7cdd6;
            padding: 6px 4px;
            text-align: center;
            font-weight: 700;
            white-space: nowrap;
          }}
          tbody td {{
            border: 1px solid #d7dde6;
            padding: 5px 4px;
            vertical-align: top;
            overflow-wrap: anywhere;
            word-break: break-word;
            white-space: normal;
          }}
          .footer {{
            position: running(footer);
            font-size: 10px;
            color: #666;
            margin-top: 8px;
            text-align: {'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'};
          }}
        </style>
      </head>
      <body>
        <div class=\"header\">
          <div>
            <div class=\"title\">{title_text}</div>
            <div class=\"meta\">{label_biz}: {escape(business_name)}</div>
          </div>
          <div class=\"meta\">{label_date}: {escape(now)}</div>
        </div>
        <div class=\"table-wrapper\">
          <table class=\"report-table\">
            <thead>
              <tr>{headers_html}</tr>
            </thead>
            <tbody>
              {''.join(rows_html)}
            </tbody>
          </table>
        </div>
        <div class=\"footer\">{footer_text}</div>
      </body>
    </html>
    """

    final_html = resolved_html or table_html
    font_config = FontConfiguration()
    pdf_bytes = HTML(string=final_html).write_pdf(font_config=font_config)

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
    base = "persons"
    if biz_name:
        base += f"_{slugify(biz_name)}"
    if selected_only:
        base += "_selected"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.post("/businesses/{business_id}/persons/import/template",
    summary="دانلود تمپلیت ایمپورت اشخاص",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
async def download_persons_import_template(
    business_id: int,
    request: Request,
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("people", "add")),
):
    import io
    import datetime
    from fastapi.responses import Response
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "Template"

    headers = [
        'code','alias_name','first_name','last_name','person_type','person_types','company_name','name_prefix','legal_entity_type','payment_id',
        'national_id','registration_number','economic_id','country','province','city','address','postal_code',
        'phone','mobile','mobile_2','mobile_3','fax','email','website','share_count','commission_sale_percent','commission_sales_return_percent',
        'commission_sales_amount','commission_sales_return_amount'
    ]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")

    # Sample row
    sample = [
        '', 'نمونه نام مستعار', 'علی', 'احمدی', 'مشتری', 'مشتری, فروشنده', 'نمونه شرکت', 'آقای', 'natural', 'PID123',
        '0012345678', '12345', 'ECO-1', 'ایران', 'تهران', 'تهران', 'خیابان مثال ۱', '1234567890',
        '02112345678', '09120000000', '', '', '', 'test@example.com', 'example.com', '', '5', '0', '0', '0'
    ]
    for col, val in enumerate(sample, 1):
        ws.cell(row=2, column=col, value=val)

    # Auto width
    for column in ws.columns:
        try:
            letter = column[0].column_letter
            max_len = max(len(str(c.value)) if c.value is not None else 0 for c in column)
            ws.column_dimensions[letter].width = min(max_len + 2, 50)
        except Exception:
            pass

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = f"persons_import_template_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.get("/persons/{person_id}",
    summary="جزئیات شخص",
    description="جزئیات شخص. ابزار MCP: `get_customer_info`. مانده: `get_person_balance`.",
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "جزئیات شخص با موفقیت دریافت شد"
        },
        404: {
            "description": "شخص یافت نشد"
        }
    }
)
async def get_person_endpoint(
    request: Request,
    person_id: int,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "view", Person, "person_id")),
):
    """دریافت جزئیات شخص"""
    # ابتدا باید business_id را از person دریافت کنیم
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")

    fiscal_year_id = None
    fy_header = request.headers.get("X-Fiscal-Year-ID")
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(FiscalYear.business_id == person.business_id, FiscalYear.is_last == True)
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id

    result = get_person_by_id(db, person_id, person.business_id, fiscal_year_id=fiscal_year_id)
    if not result:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")
    
    return success_response(
        data=format_datetime_fields(result, request),
        request=request,
        message="PERSON_DETAILS_OK",
    )


@router.get(
    "/persons/{person_id}/balances-by-currency",
    summary="مانده شخص به تفکیک ارز",
    description=(
        "مانده شخص به تفکیک ارز. ابزار MCP: `get_person_balance`. "
        "برای کسب‌وکار تک‌ارزی معمولاً یک ردیف (ارز پایه) برمی‌گردد."
    ),
    response_model=SuccessResponse,
)
async def get_person_balances_by_currency_endpoint(
    request: Request,
    person_id: int,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "view", Person, "person_id")),
):
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")

    fiscal_year_id = None
    fy_header = request.headers.get("X-Fiscal-Year-ID")
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(FiscalYear.business_id == person.business_id, FiscalYear.is_last == True)
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id

    data = calculate_person_balances_by_currency(
        db, person_id, fiscal_year_id=fiscal_year_id
    )
    return success_response(
        data=data,
        request=request,
        message="PERSON_CURRENCY_BALANCES_OK",
    )


@router.put("/persons/{person_id}",
    summary="ویرایش شخص",
    description="ویرایش شخص. ابزار MCP: `update_person` (نیازمند تأیید).",
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "شخص با موفقیت ویرایش شد"
        },
        404: {
            "description": "شخص یافت نشد"
        }
    }
)
async def update_person_endpoint(
    request: Request,
    person_id: int,
    person_data: PersonUpdateRequest,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "edit", Person, "person_id")),
):
    """ویرایش شخص"""
    # ابتدا باید business_id را از person دریافت کنیم
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")

    if person_data.opening_balance is not None:
        if not has_business_permission_for_business(
            auth_context, db, person.business_id, "opening_balance", "edit"
        ):
            raise ApiError("OPENING_BALANCE_PERMISSION_REQUIRED", "OPENING_BALANCE_PERMISSION_REQUIRED",
                http_status=403,
            )
        result = update_person_with_opening_balance(
            db,
            person.business_id,
            auth_context.get_user_id(),
            person_id,
            person_data,
            update_person_fn=update_person,
        )
    else:
        result = update_person(db, person_id, person.business_id, person_data)
    if not result:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")
    
    return success_response(
        data=format_datetime_fields(result['data'], request),
        request=request,
        message=result['message'],
    )


@router.delete("/persons/{person_id}",
    summary="حذف شخص",
    description="حذف شخص. ابزار MCP: `delete_person` (نیازمند تأیید).",
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "PERSON_DELETED"
        },
        404: {
            "description": "شخص یافت نشد"
        }
    }
)
async def delete_person_endpoint(
    request: Request,
    person_id: int,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "delete", Person, "person_id")),
):
    """حذف شخص"""
    # ابتدا باید business_id را از person دریافت کنیم
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")
    
    success, error_message = delete_person(db, person_id, person.business_id)
    if not success:
        if error_message:
            raise HTTPException(status_code=400, detail=error_message)
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")
    
    return success_response(data=None, message="PERSON_DELETED", request=request)


@router.get(
    "/persons/{person_id}/share-link",
    summary="وضعیت لینک اشتراک شخص",
    description="لینک عمومی کارت حساب شخص همین کسب‌وکار. ابزار MCP: get_person_share_link.",
    response_model=SuccessResponse,
)
async def get_person_share_link_endpoint(
    request: Request,
    person_id: int,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "view", Person, "person_id")),
):
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")
    link = get_active_share_link_for_person(db, person.business_id, person.id)
    return success_response(
        data={"link": serialize_share_link(
            link, request_base_url=str(request.base_url), db=db
        )},
        request=request,
        message="SHARE_LINK_STATUS",
    )


@router.post(
    "/persons/{person_id}/share-link",
    summary="ایجاد یا بروزرسانی لینک اشتراک",
    description="URL عمومی کارت حساب می‌سازد. ابزار MCP: create_person_share_link.",
    response_model=SuccessResponse,
)
async def create_person_share_link_endpoint(
    request: Request,
    person_id: int,
    payload: PersonShareLinkCreateRequest,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "edit", Person, "person_id")),
):
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")

    link = create_person_share_link_service(
        db,
        business_id=person.business_id,
        person_id=person.id,
        user_id=auth_context.get_user_id(),
        expires_in_hours=payload.expires_in_hours,
        max_view_count=payload.max_view_count,
        options=payload.options.model_dump(),
        replace_existing=payload.replace_existing,
    )
    return success_response(
        data=serialize_share_link(
            link, request_base_url=str(request.base_url), db=db
        ),
        request=request,
        message="SHARE_LINK_CREATED",
    )


@router.delete(
    "/persons/{person_id}/share-link",
    summary="لغو لینک اشتراک شخص",
    description="لینک فعال کارت حساب را باطل می‌کند. ابزار MCP: revoke_person_share_link.",
    response_model=SuccessResponse,
)
async def revoke_person_share_link_endpoint(
    request: Request,
    person_id: int,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_by_entity_dep("people", "edit", Person, "person_id")),
):
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="PERSON_NOT_FOUND")
    revoked = revoke_person_share_link_service(
        db,
        business_id=person.business_id,
        person_id=person.id,
        user_id=auth_context.get_user_id(),
    )
    if not revoked:
        raise HTTPException(status_code=404, detail="NO_ACTIVE_SHARE_LINK")
    return success_response(
        data=None,
        message="SHARE_LINK_REVOKED",
        request=request,
    )


@router.get("/businesses/{business_id}/persons/summary",
    summary="خلاصه اشخاص کسب و کار",
    description="دریافت خلاصه آماری اشخاص یک کسب و کار. ابزار MCP: `get_persons_summary`.",
    response_model=SuccessResponse,
    responses={
        200: {
            "description": "PERSONS_SUMMARY_OK"
        }
    }
)
async def get_persons_summary_endpoint(
    request: Request,
    business_id: int,
    db: Session = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("people", "view")),
):
    """دریافت خلاصه اشخاص کسب و کار"""
    result = get_person_summary(db, business_id)
    
    return success_response(
        data=result,
        request=request,
        message="PERSONS_SUMMARY_OK",
    )


@router.post("/businesses/{business_id}/persons/import/excel",
    summary="ایمپورت اشخاص از فایل Excel",
    description="آپلود باینری Excel است و در MCP ثبت نشده.",
)
async def import_persons_excel(
    business_id: int,
    request: Request,
    file: UploadFile = File(...),
    dry_run: str = Form(default="true"),
    match_by: str = Form(default="code"),
    conflict_policy: str = Form(default="upsert"),
    auth_context: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("people", "add")),
):
    import io
    import logging
    import zipfile

    from openpyxl import load_workbook
    from adapters.api.v1.schema_models.person import ALLOWED_PERSON_NAME_PREFIXES

    logger = logging.getLogger(__name__)

    def validate_excel_file(content: bytes) -> bool:
        try:
            if not content.startswith(b"PK"):
                return False
            with zipfile.ZipFile(io.BytesIO(content), "r") as zip_file:
                file_list = zip_file.namelist()
                return any(f.startswith("xl/") for f in file_list)
        except zipfile.BadZipFile:
            logger.error("File is not a valid zip file")
            return False
        except Exception as e:
            logger.error("Error validating Excel file: %s", str(e))
            return False

    def _api_error_message(exc: ApiError) -> str:
        det = getattr(exc, "detail", None)
        if isinstance(det, dict):
            err = det.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
        return str(exc)

    def find_existing_person(session: Session, data: dict) -> Optional[Person]:
        if match_by_n == "national_id":
            nid = data.get("national_id")
            nid = str(nid).strip() if nid is not None else ""
            if not nid:
                return None
            return (
                session.query(Person)
                .filter(and_(Person.business_id == business_id, Person.national_id == nid))
                .first()
            )
        if match_by_n == "email":
            em = data.get("email")
            if em is None or str(em).strip() == "":
                return None
            norm = str(em).strip().lower()
            return (
                session.query(Person)
                .filter(and_(Person.business_id == business_id, func.lower(Person.email) == norm))
                .first()
            )
        if match_by_n == "code":
            code_int = parse_positive_int_code(data.get("code"))
            if code_int is None:
                return None
            return (
                session.query(Person)
                .filter(and_(Person.business_id == business_id, Person.code == code_int))
                .first()
            )
        return None

    try:
        dry_run_bool = dry_run.lower() in ("true", "1", "yes", "on")
        match_by_n = str(match_by or "").strip().lower()
        conflict_n = str(conflict_policy or "").strip().lower()

        if match_by_n not in ALLOWED_MATCH_BY:
            raise HTTPException(status_code=400, detail="INVALID_PERSON_IMPORT_MATCH_BY")
        if conflict_n not in ALLOWED_CONFLICT_POLICY:
            raise HTTPException(status_code=400, detail="INVALID_PERSON_IMPORT_CONFLICT_POLICY")

        logger.info(
            "Person Excel import: business_id=%s dry_run=%s match_by=%s conflict_policy=%s",
            business_id,
            dry_run_bool,
            match_by_n,
            conflict_n,
        )

        if not file.filename or not file.filename.lower().endswith(".xlsx"):
            raise HTTPException(status_code=400, detail="INVALID_XLSX_FILE_FORMAT")

        content = await file.read()
        if len(content) > MAX_PERSON_IMPORT_FILE_BYTES:
            tr = get_request_translator(request)
            raise HTTPException(
                status_code=400,
                detail=apply_format(
                    tr.t("FILE_TOO_LARGE_MAX_MB", "File is too large (max {mb} MB)"),
                    mb=MAX_PERSON_IMPORT_FILE_BYTES // (1024 * 1024),
                ),
            )

        if len(content) < 100:
            raise HTTPException(status_code=400, detail="FILE_TOO_SMALL_OR_EMPTY")

        if not validate_excel_file(content):
            raise HTTPException(status_code=400, detail="INVALID_EXCEL_FILE")

        try:
            wb = load_workbook(filename=io.BytesIO(content), data_only=True)
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="CORRUPT_EXCEL_FILE")
        except HTTPException:
            raise
        except Exception as e:
            tr = get_request_translator(request)
            raise HTTPException(
                status_code=400,
                detail=apply_format(tr.t("FILE_READ_FAILED", "Cannot read file: {error}"), error=str(e)),
            ) from e

        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return success_response(data={"summary": {"total": 0}}, request=request, message="FILE_EMPTY")

        headers = [str(h).strip() if h is not None else "" for h in rows[0]]
        data_rows = rows[1:]
        if len(data_rows) > MAX_PERSON_IMPORT_DATA_ROWS:
            tr = get_request_translator(request)
            raise HTTPException(
                status_code=400,
                detail=apply_format(
                    tr.t("TOO_MANY_DATA_ROWS", "Data rows exceed the limit ({max})"),
                    max=MAX_PERSON_IMPORT_DATA_ROWS,
                ),
            )

        def normalize_person_type(value: str) -> Optional[str]:
            if not value:
                return None
            value = str(value).strip()
            mapping = {
                "customer": "مشتری",
                "marketer": "بازاریاب",
                "employee": "کارمند",
                "supplier": "تامین‌کننده",
                "partner": "همکار",
                "seller": "فروشنده",
                "shareholder": "سهامدار",
            }
            for en, fa in mapping.items():
                if value.lower() == en or value == fa:
                    return fa
            return value

        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        valid_rows: List[tuple[int, PersonCreateRequest]] = []
        seen_match: Dict[str, int] = {}

        for idx, row in enumerate(data_rows, start=2):
            item: Dict[str, Any] = {}
            for ci, key in enumerate(headers):
                if not key:
                    continue
                val = row[ci] if ci < len(row) else None
                if isinstance(val, str):
                    val = val.strip()
                item[key] = val

            if not any(v not in (None, "") for v in item.values()):
                continue

            if "person_type" in item and item["person_type"]:
                item["person_type"] = normalize_person_type(item["person_type"])  # type: ignore[arg-type]
            if "person_types" in item and item["person_types"]:
                parts = [
                    normalize_person_type(p.strip())
                    for p in str(item["person_types"]).split(",")
                    if str(p).strip()
                ]
                item["person_types"] = [p for p in parts if p is not None]

            raw_prefix = item.get("name_prefix")
            if raw_prefix is not None and str(raw_prefix).strip():
                ps = str(raw_prefix).strip()
                item["name_prefix"] = ps if ps in ALLOWED_PERSON_NAME_PREFIXES else None
            else:
                item.pop("name_prefix", None)

            if item.get("legal_entity_type") is not None and str(item.get("legal_entity_type")).strip() != "":
                v = str(item["legal_entity_type"]).strip().lower()
                if v in ("legal", "حقوقی", "حقوقي"):
                    item["legal_entity_type"] = "legal"
                else:
                    item["legal_entity_type"] = "natural"
            else:
                item.pop("legal_entity_type", None)

            prepped, prep_errs = prepare_person_import_item(item)
            row_errors: List[str] = list(prep_errs)
            create_req, pyd_errs = validate_row_as_create_request(prepped)
            row_errors.extend(pyd_errs)
            if row_errors:
                errors.append({"row": idx, "errors": row_errors})
                continue

            if create_req is None:
                errors.append({"row": idx, "errors": ["اعتبارسنجی ناموفق"]})
                continue
            mk = match_key_for_row(match_by_n, prepped)
            if mk is not None:
                if mk in seen_match:
                    warnings.append(
                        {
                            "row": idx,
                            "message": (
                                "همان کلید تطبیق در ردیف "
                                f"{seen_match[mk]} تکرار شده؛ در صورت اجرا آخرین ردیف اعمال می‌شود"
                            ),
                        }
                    )
                seen_match[mk] = idx

            valid_rows.append((idx, create_req))

        validation_error_count = len(errors)

        inserted = updated = skipped = skipped_apply = 0
        would_insert = would_update = would_skip_conflict = 0

        for row_idx, create_req in valid_rows:
            data_dump = create_req.model_dump(mode="python")
            existing = find_existing_person(db, data_dump)

            if existing is None:
                would_insert += 1
            elif conflict_n == "insert":
                would_skip_conflict += 1
            elif conflict_n in ("update", "upsert"):
                would_update += 1

        if dry_run_bool:
            summary = {
                "total": len(data_rows),
                "valid": len(valid_rows),
                "invalid": validation_error_count,
                "inserted": 0,
                "updated": 0,
                "skipped": 0,
                "skipped_apply": 0,
                "dry_run": True,
                "would_insert": would_insert,
                "would_update": would_update,
                "would_skip_conflict": would_skip_conflict,
            }
            return success_response(
                data={"summary": summary, "errors": _translate_import_errors(errors, request), "warnings": warnings},
                request=request,
                message="PERSON_IMPORT_PREVIEW",
            )

        for row_idx, create_req in valid_rows:
            data_dump = create_req.model_dump(mode="python")
            existing = find_existing_person(db, data_dump)

            if existing is None:
                try:
                    create_person(db, business_id, create_req)
                    inserted += 1
                except ApiError as e:
                    logger.warning("person import create failed business_id=%s row=%s: %s", business_id, row_idx, _api_error_message(e))
                    errors.append({"row": row_idx, "errors": [_api_error_message(e)]})
                    skipped_apply += 1
                except Exception:
                    logger.exception("person import create failed business_id=%s row=%s", business_id, row_idx)
                    errors.append({"row": row_idx, "errors": ["PERSON_CREATE_UNEXPECTED"]})
                    skipped_apply += 1
            elif conflict_n == "insert":
                skipped += 1
            elif conflict_n in ("update", "upsert"):
                try:
                    upd = build_person_update_request_for_import(headers, create_req)
                    update_person(db, existing.id, business_id, upd)
                    updated += 1
                except ApiError as e:
                    logger.warning("person import update failed business_id=%s row=%s: %s", business_id, row_idx, _api_error_message(e))
                    errors.append({"row": row_idx, "errors": [_api_error_message(e)]})
                    skipped_apply += 1
                except ValueError as e:
                    logger.warning("person import update validation business_id=%s row=%s: %s", business_id, row_idx, str(e))
                    errors.append({"row": row_idx, "errors": [str(e)]})
                    skipped_apply += 1
                except Exception:
                    logger.exception("person import update failed business_id=%s row=%s", business_id, row_idx)
                    errors.append({"row": row_idx, "errors": ["PERSON_UPDATE_UNEXPECTED"]})
                    skipped_apply += 1

        skipped += skipped_apply

        summary = {
            "total": len(data_rows),
            "valid": len(valid_rows),
            "invalid": validation_error_count,
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
            "skipped_apply": skipped_apply,
            "dry_run": False,
            "would_insert": would_insert,
            "would_update": would_update,
            "would_skip_conflict": would_skip_conflict,
        }

        if inserted > 0 or updated > 0:
            invalidate_persons_cache(business_id, fiscal_year_id=None)

        return success_response(
            data={"summary": summary, "errors": _translate_import_errors(errors, request), "warnings": warnings},
            request=request,
            message="PERSON_IMPORT_RESULT",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Import error: %s", str(e), exc_info=True)
        tr = get_request_translator(request)
        raise HTTPException(
            status_code=500,
            detail=apply_format(tr.t("FILE_PROCESS_ERROR", "Error processing file: {error}"), error=str(e)),
        ) from e


@router.post("/businesses/{business_id}/reports/debtors",
    summary="گزارش بدهکاران",
    description="گزارش بدهکاران. ابزار MCP: `get_debtors_report`.",
)
async def debtors_report_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """گزارش بدهکاران"""
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی در body مشخص شده، اولویت با body است
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی مشخص نشده، از سال مالی جاری business استفاده می‌کنیم
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    min_balance = body.get('min_balance')
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    search = body.get('search')
    skip = int(body.get('skip', 0))
    take = int(body.get('take', 50))
    
    # دریافت گزارش
    result = get_debtors_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        min_balance=min_balance,
        person_ids=person_ids,
        search=search,
        skip=skip,
        take=take,
    )
    
    # فرمت کردن تاریخ‌ها
    result['items'] = [
        format_datetime_fields(item, request) for item in result['items']
    ]
    
    return success_response(
        data=result,
        request=request,
        message="DEBTORS_REPORT_OK",
    )


@router.post(
    "/businesses/{business_id}/reports/ar-aging",
    summary="گزارش سن بدهی مشتریان (AR Aging)",
    description="ابزار MCP: `get_report` با report_type=ar_aging.",
)
@router.post(
    "/businesses/{business_id}/reports/ap-aging",
    summary="گزارش سن بستانکاری تامین‌کنندگان (AP Aging)",
    description="ابزار MCP: `get_report` با report_type=ap_aging.",
)
async def ar_ap_aging_report_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """گزارش سن بدهی/بستانکاری با قرارداد چندارزی (بدون فیلتر = معادل پایه)."""
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)

    from app.services.ar_ap_aging_service import get_ar_ap_aging_report

    path = request.url.path
    mode = "ap" if path.rstrip("/").endswith("ap-aging") else "ar"

    fiscal_year_id = None
    fy_header = request.headers.get("X-Fiscal-Year-ID")
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    if body.get("fiscal_year_id"):
        try:
            fiscal_year_id = int(body["fiscal_year_id"])
        except (ValueError, TypeError):
            pass

    currency_id = body.get("currency_id")
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None

    min_balance = body.get("min_balance")
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None

    person_ids = body.get("person_ids")
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None

    result = get_ar_ap_aging_report(
        db,
        business_id,
        mode=mode,  # type: ignore[arg-type]
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        as_of=body.get("as_of") or body.get("date_to"),
        person_ids=person_ids,
        search=body.get("search"),
        min_balance=min_balance,
        skip=int(body.get("skip", 0) or 0),
        take=int(body.get("take", 50) or 50),
    )
    result["items"] = [format_datetime_fields(item, request) for item in result["items"]]
    label = "سن بستانکاری" if mode == "ap" else "سن بدهی"
    return success_response(
        data=result,
        request=request,
        message=f"گزارش {label} با موفقیت دریافت شد",
    )


@router.post(
    "/businesses/{business_id}/reports/person-balances-by-currency",
    summary="مانده اشخاص به تفکیک ارز",
    description="ابزار MCP: `get_report` با report_type=person_balances_by_currency.",
)
async def person_balances_by_currency_report_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)

    from app.services.person_balances_by_currency_report_service import (
        get_person_balances_by_currency_report,
    )

    fiscal_year_id = body.get("fiscal_year_id")
    if fiscal_year_id is not None:
        try:
            fiscal_year_id = int(fiscal_year_id)
        except (ValueError, TypeError):
            fiscal_year_id = None

    person_ids = body.get("person_ids")
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None

    only_with_balance = body.get("only_with_balance", True)
    if isinstance(only_with_balance, str):
        only_with_balance = only_with_balance.lower() not in ("0", "false", "no")

    result = get_person_balances_by_currency_report(
        db,
        business_id,
        fiscal_year_id=fiscal_year_id,
        person_ids=person_ids,
        search=body.get("search"),
        only_with_balance=bool(only_with_balance),
        skip=int(body.get("skip", 0) or 0),
        take=int(body.get("take", 50) or 50),
    )
    return success_response(
        data=result,
        request=request,
        message="PERSON_FX_BALANCE_REPORT_OK",
    )


@router.post("/businesses/{business_id}/reports/creditors",
    summary="گزارش بستانکاران",
    description="گزارش بستانکاران. ابزار MCP: `get_creditors_report`.",
)
async def creditors_report_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """گزارش بستانکاران"""
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی در body مشخص شده، اولویت با body است
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    # اگر سال مالی مشخص نشده، از سال مالی جاری business استفاده می‌کنیم
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    min_balance = body.get('min_balance')
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    search = body.get('search')
    skip = int(body.get('skip', 0))
    take = int(body.get('take', 50))
    
    # دریافت گزارش
    result = get_creditors_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        min_balance=min_balance,
        person_ids=person_ids,
        search=search,
        skip=skip,
        take=take,
    )
    
    # فرمت کردن تاریخ‌ها
    result['items'] = [
        format_datetime_fields(item, request) for item in result['items']
    ]
    
    return success_response(
        data=result,
        request=request,
        message="CREDITORS_REPORT_OK",
    )


@router.post("/businesses/{business_id}/reports/debtors/export/excel",
    summary="خروجی Excel گزارش بدهکاران",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_debtors_report_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی Excel گزارش بدهکاران"""
    import io
    import json
    import datetime
    import re
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from fastapi.responses import Response
    
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    min_balance = body.get('min_balance')
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    search = body.get('search')
    
    # برای export، همه رکوردها را بدون pagination می‌گیریم
    max_export_records = 10000
    result = get_debtors_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        min_balance=min_balance,
        person_ids=person_ids,
        search=search,
        skip=0,
        take=max_export_records,
    )
    
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Get calendar type
    calendar_type = "gregorian"
    if hasattr(request.state, 'calendar_type'):
        calendar_type = request.state.calendar_type
    
    # Helper function to format date based on calendar type
    def format_date_for_export(item_dict: dict, date_key: str) -> str:
        """Format date based on calendar type (date only, no time)"""
        from app.core.calendar import CalendarConverter
        
        # First check if there's a _formatted field (from format_datetime_fields)
        formatted_key = f"{date_key}_formatted"
        if formatted_key in item_dict:
            formatted_value = item_dict.get(formatted_key)
            if isinstance(formatted_value, dict):
                date_only = formatted_value.get("date_only")
                if date_only:
                    return str(date_only)
                formatted = formatted_value.get("formatted", "")
                if formatted:
                    # Extract date part only (remove time)
                    date_part = str(formatted).split(' ')[0].split('T')[0]
                    return date_part
        
        # Get the main field value
        value = item_dict.get(date_key)
        if value is None:
            return ""
        
        # If it's a dict (from _formatted field), use date_only
        if isinstance(value, dict):
            date_only = value.get("date_only")
            if date_only:
                return str(date_only)
            formatted = value.get("formatted", "")
            if formatted:
                date_part = str(formatted).split(' ')[0].split('T')[0]
                return date_part
        
        # If it's a datetime object, format it based on calendar type
        if isinstance(value, datetime.datetime):
            try:
                formatted = CalendarConverter.format_datetime(value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a date object, format it based on calendar type
        if isinstance(value, datetime.date):
            try:
                dt_value = datetime.datetime.combine(value, datetime.datetime.min.time())
                formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a string, check if it's already formatted (contains / separator for Jalali)
        if isinstance(value, str):
            # Check if it looks like a Jalali date (contains / and has YYYY/MM/DD format)
            if '/' in value and (len(value.split('/')) == 3):
                # Might be already formatted, but check if it's ISO format (YYYY-MM-DD) or Jalali (YYYY/MM/DD)
                if '-' in value:
                    # ISO format (YYYY-MM-DD), parse and format
                    try:
                        if 'T' in value:
                            dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                        else:
                            date_value = datetime.date.fromisoformat(value)
                            dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                        formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                        return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                    except Exception:
                        pass
                else:
                    # Might be Jalali format (YYYY/MM/DD), return as is but remove time if exists
                    if ' ' in value:
                        return value.split(' ')[0]
                    return value
            else:
                # Try to parse as ISO format
                try:
                    if 'T' in value:
                        dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    else:
                        date_value = datetime.date.fromisoformat(value)
                        dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                    return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                except Exception:
                    # If parsing fails, return as is (might already be formatted)
                    if ' ' in value or 'T' in value:
                        date_part = value.split(' ')[0].split('T')[0]
                        return date_part
                    return value
        
        # Fallback
        return str(value) if value else ""
    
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
    
    # Check if we hit the limit
    if len(items) >= max_export_records:
        warning_item = {
            'code': '⚠️',
            'display_name': 'حداکثر ۱۰,۰۰۰ رکورد قابل export است',
            'balance': '',
            'total_debit': '',
            'total_credit': '',
            'last_transaction_date': '',
            'status': '',
        }
        items.append(warning_item)
    
    # Get locale
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    
    # Prepare headers based on export_columns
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
        # Default columns
        default_columns = [
            ('code', tr.t("UI_CODE", default="Code")),
            ('display_name', tr.t("UI_NAME", default="Name")),
            ('balance', tr.t("UI_BALANCE", default="Balance")),
            ('total_debit', tr.t("UI_DEBIT", default="Debit")),
            ('total_credit', tr.t("UI_CREDIT", default="Credit")),
            ('last_transaction_date', tr.t("UI_LAST_TRANSACTION_DATE", default="Last Transaction Date")),
            ('status', tr.t("UI_STATUS", default="Status")),
        ]
        for key, label in default_columns:
            if items and (key in items[0] or key == 'display_name'):
                keys.append(key)
                headers.append(label)
    
    # Create workbook
    wb = Workbook()
    ws = wb.active
    ws.title = tr.t("UI_DEBTORS_REPORT", default="Debtors Report")
    
    # RTL handling for Persian
    if locale in ARABIC_SCRIPT_LOCALES:
        try:
            ws.sheet_view.rightToLeft = True
        except Exception:
            pass
    
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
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
            
            # Handle display_name specially
            if key == 'display_name':
                value = (
                    item.get('display_name') or
                    item.get('alias_name') or
                    f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
            
            # Format numbers
            if key in ['balance', 'total_debit', 'total_credit'] and value:
                try:
                    num_value = float(value) if not isinstance(value, (int, float)) else value
                    value = num_value
                except (ValueError, TypeError):
                    pass
            
            # Format dates
            if key == 'last_transaction_date' and value:
                value = format_date_for_export(item, 'last_transaction_date')
            
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = border
            
            # RTL alignment for Persian text and numbers
            if locale in ARABIC_SCRIPT_LOCALES:
                if isinstance(value, (int, float)):
                    cell.alignment = Alignment(horizontal="right")
                elif isinstance(value, str) and any('\u0600' <= c <= '\u06FF' for c in value):
                    cell.alignment = Alignment(horizontal="right")
    
    # Auto-width columns
    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            try:
                if cell.value is not None:
                    cell_length = len(str(cell.value))
                    if cell_length > max_length:
                        max_length = cell_length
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
    
    base = "debtors_report"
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


@router.post("/businesses/{business_id}/reports/debtors/export/pdf",
    summary="خروجی PDF گزارش بدهکاران",
    description="خروجی باینری PDF است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_debtors_report_pdf(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی PDF گزارش بدهکاران"""
    import json
    import datetime
    import re
    from fastapi.responses import Response
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
    from html import escape
    
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    min_balance = body.get('min_balance')
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    search = body.get('search')
    
    # برای export، همه رکوردها را بدون pagination می‌گیریم
    max_export_records = 10000
    result = get_debtors_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        min_balance=min_balance,
        person_ids=person_ids,
        search=search,
        skip=0,
        take=max_export_records,
    )
    
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Get calendar type
    calendar_type = "gregorian"
    if hasattr(request.state, 'calendar_type'):
        calendar_type = request.state.calendar_type
    
    # Helper function to format date based on calendar type
    def format_date_for_export(item_dict: dict, date_key: str) -> str:
        """Format date based on calendar type (date only, no time)"""
        from app.core.calendar import CalendarConverter
        
        # First check if there's a _formatted field (from format_datetime_fields)
        formatted_key = f"{date_key}_formatted"
        if formatted_key in item_dict:
            formatted_value = item_dict.get(formatted_key)
            if isinstance(formatted_value, dict):
                date_only = formatted_value.get("date_only")
                if date_only:
                    return str(date_only)
                formatted = formatted_value.get("formatted", "")
                if formatted:
                    # Extract date part only (remove time)
                    date_part = str(formatted).split(' ')[0].split('T')[0]
                    return date_part
        
        # Get the main field value
        value = item_dict.get(date_key)
        if value is None:
            return ""
        
        # If it's a dict (from _formatted field), use date_only
        if isinstance(value, dict):
            date_only = value.get("date_only")
            if date_only:
                return str(date_only)
            formatted = value.get("formatted", "")
            if formatted:
                date_part = str(formatted).split(' ')[0].split('T')[0]
                return date_part
        
        # If it's a datetime object, format it based on calendar type
        if isinstance(value, datetime.datetime):
            try:
                formatted = CalendarConverter.format_datetime(value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a date object, format it based on calendar type
        if isinstance(value, datetime.date):
            try:
                dt_value = datetime.datetime.combine(value, datetime.datetime.min.time())
                formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a string, check if it's already formatted
        if isinstance(value, str):
            if '/' in value and (len(value.split('/')) == 3):
                if '-' in value:
                    try:
                        if 'T' in value:
                            dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                        else:
                            date_value = datetime.date.fromisoformat(value)
                            dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                        formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                        return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                    except Exception:
                        pass
                else:
                    if ' ' in value:
                        return value.split(' ')[0]
                    return value
            else:
                try:
                    if 'T' in value:
                        dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    else:
                        date_value = datetime.date.fromisoformat(value)
                        dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                    return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                except Exception:
                    if ' ' in value or 'T' in value:
                        date_part = value.split(' ')[0].split('T')[0]
                        return date_part
                    return value
        
        # Fallback
        return str(value) if value else ""
    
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
    
    # Check if we hit the limit
    if len(items) >= max_export_records:
        warning_item = {
            'code': '⚠️',
            'display_name': 'حداکثر ۱۰,۰۰۰ رکورد قابل export است',
            'balance': '',
            'total_debit': '',
            'total_credit': '',
            'last_transaction_date': '',
            'status': '',
        }
        items.append(warning_item)
    
    # Get locale
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    html_lang = (locale or "en").replace("_", "-")
    html_dir = "rtl" if locale in ARABIC_SCRIPT_LOCALES else "ltr"
    
    # Prepare headers based on export_columns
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
        # Default columns
        default_columns = [
            ('code', tr.t("UI_CODE", default="Code")),
            ('display_name', tr.t("UI_NAME", default="Name")),
            ('balance', tr.t("UI_BALANCE", default="Balance")),
            ('total_debit', tr.t("UI_DEBIT", default="Debit")),
            ('total_credit', tr.t("UI_CREDIT", default="Credit")),
            ('last_transaction_date', tr.t("UI_LAST_TRANSACTION_DATE", default="Last Transaction Date")),
            ('status', tr.t("UI_STATUS", default="Status")),
        ]
        for key, label in default_columns:
            if items and (key in items[0] or key == 'display_name'):
                keys.append(key)
                headers.append(label)
    
    # Load business info for header
    business_name = ""
    try:
        biz = db.query(Business).filter(Business.id == business_id).first()
        if biz is not None:
            business_name = biz.name
    except Exception:
        business_name = ""
    
    def esc(s: Any) -> str:
        try:
            return escape(str(s))
        except Exception:
            return str(s)
    
    # Build table rows
    rows_html = []
    for item in items:
        tds = []
        for key in keys:
            value = item.get(key, "")
            
            # Handle display_name specially
            if key == 'display_name':
                value = (
                    item.get('display_name') or
                    item.get('alias_name') or
                    f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
            
            # Format numbers
            if key in ['balance', 'total_debit', 'total_credit'] and value:
                try:
                    num_value = float(value) if not isinstance(value, (int, float)) else value
                    # Format with thousand separators
                    if locale in ARABIC_SCRIPT_LOCALES:
                        value = f"{num_value:,.0f}".replace(',', '٬')
                    else:
                        value = f"{num_value:,.2f}"
                except (ValueError, TypeError):
                    pass
            
            # Format dates
            if key == 'last_transaction_date' and value:
                value = format_date_for_export(item, 'last_transaction_date')
            
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            
            tds.append(f"<td>{esc(value)}</td>")
        rows_html.append(f"<tr>{''.join(tds)}</tr>")
    
    headers_html = ''.join(f"<th>{esc(h)}</th>" for h in headers)
    
    # Format report datetime based on X-Calendar-Type header
    calendar_header = request.headers.get("X-Calendar-Type", "jalali").lower()
    try:
        from app.core.calendar import CalendarConverter
        formatted_now = CalendarConverter.format_datetime(datetime.datetime.now(),
            "jalali" if calendar_header in ["jalali", "persian", "shamsi"] else "gregorian")
        now = formatted_now.get('formatted', formatted_now.get('date_time', ''))
    except Exception:
        now = datetime.datetime.now().strftime('%Y/%m/%d %H:%M')
    
    title_text = tr.t("UI_DEBTORS_REPORT", default="Debtors Report")
    label_biz = tr.t("UI_BUSINESS_NAME", default="Business Name")
    label_date = tr.t("UI_REPORT_DATE", default="Report Date")
    footer_text = tr.t("UI_GENERATED_BY_HESABIX", default="Generated by Hesabix")
    page_label_left = tr.t("UI_PAGE", default="Page ")
    page_label_of = tr.t("UI_OF", default=" of ")
    
    # تلاش برای رندر با قالب سفارشی (persons/reports/debtors)
    resolved_html = None
    try:
        from app.services.report_template_service import ReportTemplateService
        explicit_template_id = None
        try:
            if body.get("template_id") is not None:
                explicit_template_id = int(body.get("template_id"))
        except Exception:
            explicit_template_id = None
        template_context = {
            "title_text": title_text,
            "business_name": business_name,
            "generated_at": now,
            "is_fa": is_fa,
            "headers": headers,
            "keys": keys,
            "items": items,
            "table_headers_html": headers_html,
            "table_rows_html": "".join(rows_html),
        }
        resolved_html = ReportTemplateService.try_render_resolved(
            db=db,
            business_id=business_id,
            module_key="persons",
            subtype="reports/debtors",
            context=template_context,
            explicit_template_id=explicit_template_id,
        )
    except Exception:
        resolved_html = None
    
    # Inject Persian fonts (YekanBakhFaNum/Vazirmatn) for PDF rendering
    fa_font_url_regular = ""
    fa_font_url_bold = ""
    try:
        if locale in ARABIC_SCRIPT_LOCALES:
            from app.services.pdf.template_renderer import load_farsi_font_data_uris
            fa_reg, fa_bold = load_farsi_font_data_uris()
            fa_font_url_regular = fa_reg or ""
            fa_font_url_bold = fa_bold or ""
    except Exception:
        fa_font_url_regular = ""
        fa_font_url_bold = ""
    
    font_face_css = ""
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_regular:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_regular}') format('truetype'); font-weight: 400; font-style: normal; }}
        """
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_bold:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_bold}') format('truetype'); font-weight: 700; font-style: normal; }}
        """
    
    body_font_family = "YekanBakhFaNum, Vazirmatn, Tahoma, Arial, sans-serif" if locale in ARABIC_SCRIPT_LOCALES else "Arial, sans-serif"
    
    table_html = f"""
    <html lang="{html_lang}" dir="{html_dir}"> 
      <head>
        <meta charset='utf-8'>
        <style>
          {font_face_css}
          @page {{
            size: A4 landscape;
            margin: 12mm;
            @bottom-{'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'} {{
              content: "{page_label_left}" counter(page) "{page_label_of}" counter(pages);
              font-size: 10px;
              color: #666;
              font-family: {body_font_family};
            }}
          }}
          body {{
            font-family: {body_font_family};
            font-size: 11px;
            color: #222;
          }}
          .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            border-bottom: 2px solid #444;
            padding-bottom: 6px;
          }}
          .title {{
            font-size: 16px;
            font-weight: 700;
          }}
          .meta {{
            font-size: 11px;
            color: #555;
          }}
          .table-wrapper {{
            width: 100%;
          }}
          table.report-table {{
            width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
          }}
          thead th {{
            background: #f0f3f7;
            border: 1px solid #c7cdd6;
            padding: 6px 4px;
            text-align: center;
            font-weight: 700;
            white-space: nowrap;
          }}
          tbody td {{
            border: 1px solid #d7dde6;
            padding: 5px 4px;
            vertical-align: top;
            overflow-wrap: anywhere;
            word-break: break-word;
            white-space: normal;
            text-align: {'right' if locale in ARABIC_SCRIPT_LOCALES else 'left'};
          }}
          tbody td:has-text(number) {{
            text-align: right;
          }}
          .footer {{
            position: running(footer);
            font-size: 10px;
            color: #666;
            margin-top: 8px;
            text-align: {'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'};
          }}
        </style>
      </head>
      <body>
        <div class="header">
          <div>
            <div class="title">{title_text}</div>
            <div class="meta">{label_biz}: {esc(business_name)}</div>
          </div>
          <div class="meta">{label_date}: {esc(now)}</div>
        </div>
        <div class="table-wrapper">
          <table class="report-table">
            <thead>
              <tr>{headers_html}</tr>
            </thead>
            <tbody>
              {''.join(rows_html)}
            </tbody>
          </table>
        </div>
        <div class="footer">{footer_text}</div>
      </body>
    </html>
    """
    
    final_html = resolved_html or table_html
    font_config = FontConfiguration()
    pdf_bytes = HTML(string=final_html).write_pdf(font_config=font_config)
    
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
    
    base = "debtors_report"
    if biz_name:
        base += f"_{slugify(biz_name)}"
    if selected_only:
        base += "_selected"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.post("/businesses/{business_id}/reports/creditors/export/excel",
    summary="خروجی Excel گزارش بستانکاران",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_creditors_report_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی Excel گزارش بستانکاران"""
    import io
    import json
    import datetime
    import re
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from fastapi.responses import Response
    
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    min_balance = body.get('min_balance')
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    search = body.get('search')
    
    # برای export، همه رکوردها را بدون pagination می‌گیریم
    max_export_records = 10000
    result = get_creditors_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        min_balance=min_balance,
        person_ids=person_ids,
        search=search,
        skip=0,
        take=max_export_records,
    )
    
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Get calendar type
    calendar_type = "gregorian"
    if hasattr(request.state, 'calendar_type'):
        calendar_type = request.state.calendar_type
    
    # Helper function to format date based on calendar type
    def format_date_for_export(item_dict: dict, date_key: str) -> str:
        """Format date based on calendar type (date only, no time)"""
        from app.core.calendar import CalendarConverter
        
        # First check if there's a _formatted field (from format_datetime_fields)
        formatted_key = f"{date_key}_formatted"
        if formatted_key in item_dict:
            formatted_value = item_dict.get(formatted_key)
            if isinstance(formatted_value, dict):
                date_only = formatted_value.get("date_only")
                if date_only:
                    return str(date_only)
                formatted = formatted_value.get("formatted", "")
                if formatted:
                    # Extract date part only (remove time)
                    date_part = str(formatted).split(' ')[0].split('T')[0]
                    return date_part
        
        # Get the main field value
        value = item_dict.get(date_key)
        if value is None:
            return ""
        
        # If it's a dict (from _formatted field), use date_only
        if isinstance(value, dict):
            date_only = value.get("date_only")
            if date_only:
                return str(date_only)
            formatted = value.get("formatted", "")
            if formatted:
                date_part = str(formatted).split(' ')[0].split('T')[0]
                return date_part
        
        # If it's a datetime object, format it based on calendar type
        if isinstance(value, datetime.datetime):
            try:
                formatted = CalendarConverter.format_datetime(value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a date object, format it based on calendar type
        if isinstance(value, datetime.date):
            try:
                dt_value = datetime.datetime.combine(value, datetime.datetime.min.time())
                formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a string, check if it's already formatted (contains / separator for Jalali)
        if isinstance(value, str):
            # Check if it looks like a Jalali date (contains / and has YYYY/MM/DD format)
            if '/' in value and (len(value.split('/')) == 3):
                # Might be already formatted, but check if it's ISO format (YYYY-MM-DD) or Jalali (YYYY/MM/DD)
                if '-' in value:
                    # ISO format (YYYY-MM-DD), parse and format
                    try:
                        if 'T' in value:
                            dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                        else:
                            date_value = datetime.date.fromisoformat(value)
                            dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                        formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                        return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                    except Exception:
                        pass
                else:
                    # Might be Jalali format (YYYY/MM/DD), return as is but remove time if exists
                    if ' ' in value:
                        return value.split(' ')[0]
                    return value
            else:
                # Try to parse as ISO format
                try:
                    if 'T' in value:
                        dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    else:
                        date_value = datetime.date.fromisoformat(value)
                        dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                    return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                except Exception:
                    # If parsing fails, return as is (might already be formatted)
                    if ' ' in value or 'T' in value:
                        date_part = value.split(' ')[0].split('T')[0]
                        return date_part
                    return value
        
        # Fallback
        return str(value) if value else ""
    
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
    
    # Check if we hit the limit
    if len(items) >= max_export_records:
        warning_item = {
            'code': '⚠️',
            'display_name': 'حداکثر ۱۰,۰۰۰ رکورد قابل export است',
            'balance': '',
            'total_debit': '',
            'total_credit': '',
            'last_transaction_date': '',
            'status': '',
        }
        items.append(warning_item)
    
    # Get locale
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    
    # Prepare headers based on export_columns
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
        # Default columns
        default_columns = [
            ('code', tr.t("UI_CODE", default="Code")),
            ('display_name', tr.t("UI_NAME", default="Name")),
            ('balance', tr.t("UI_BALANCE", default="Balance")),
            ('total_debit', tr.t("UI_DEBIT", default="Debit")),
            ('total_credit', tr.t("UI_CREDIT", default="Credit")),
            ('last_transaction_date', tr.t("UI_LAST_TRANSACTION_DATE", default="Last Transaction Date")),
            ('status', tr.t("UI_STATUS", default="Status")),
        ]
        for key, label in default_columns:
            if items and (key in items[0] or key == 'display_name'):
                keys.append(key)
                headers.append(label)
    
    # Create workbook
    wb = Workbook()
    ws = wb.active
    ws.title = tr.t("UI_CREDITORS_REPORT", default="Creditors Report")
    
    # RTL handling for Persian
    if locale in ARABIC_SCRIPT_LOCALES:
        try:
            ws.sheet_view.rightToLeft = True
        except Exception:
            pass
    
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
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
            
            # Handle display_name specially
            if key == 'display_name':
                value = (
                    item.get('display_name') or
                    item.get('alias_name') or
                    f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
            
            # Format numbers
            if key in ['balance', 'total_debit', 'total_credit'] and value:
                try:
                    num_value = float(value) if not isinstance(value, (int, float)) else value
                    value = num_value
                except (ValueError, TypeError):
                    pass
            
            # Format dates
            if key == 'last_transaction_date' and value:
                value = format_date_for_export(item, 'last_transaction_date')
            
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = border
            
            # RTL alignment for Persian text and numbers
            if locale in ARABIC_SCRIPT_LOCALES:
                if isinstance(value, (int, float)):
                    cell.alignment = Alignment(horizontal="right")
                elif isinstance(value, str) and any('\u0600' <= c <= '\u06FF' for c in value):
                    cell.alignment = Alignment(horizontal="right")
    
    # Auto-width columns
    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            try:
                if cell.value is not None:
                    cell_length = len(str(cell.value))
                    if cell_length > max_length:
                        max_length = cell_length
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
    
    base = "creditors_report"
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


@router.post("/businesses/{business_id}/reports/creditors/export/pdf",
    summary="خروجی PDF گزارش بستانکاران",
    description="خروجی باینری PDF است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_creditors_report_pdf(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی PDF گزارش بستانکاران"""
    import json
    import datetime
    import re
    from fastapi.responses import Response
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
    from html import escape
    
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    min_balance = body.get('min_balance')
    if min_balance is not None:
        try:
            min_balance = float(min_balance)
        except (ValueError, TypeError):
            min_balance = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    search = body.get('search')
    
    # برای export، همه رکوردها را بدون pagination می‌گیریم
    max_export_records = 10000
    result = get_creditors_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        min_balance=min_balance,
        person_ids=person_ids,
        search=search,
        skip=0,
        take=max_export_records,
    )
    
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Get calendar type
    calendar_type = "gregorian"
    if hasattr(request.state, 'calendar_type'):
        calendar_type = request.state.calendar_type
    
    # Helper function to format date based on calendar type
    def format_date_for_export(item_dict: dict, date_key: str) -> str:
        """Format date based on calendar type (date only, no time)"""
        from app.core.calendar import CalendarConverter
        
        # First check if there's a _formatted field (from format_datetime_fields)
        formatted_key = f"{date_key}_formatted"
        if formatted_key in item_dict:
            formatted_value = item_dict.get(formatted_key)
            if isinstance(formatted_value, dict):
                date_only = formatted_value.get("date_only")
                if date_only:
                    return str(date_only)
                formatted = formatted_value.get("formatted", "")
                if formatted:
                    # Extract date part only (remove time)
                    date_part = str(formatted).split(' ')[0].split('T')[0]
                    return date_part
        
        # Get the main field value
        value = item_dict.get(date_key)
        if value is None:
            return ""
        
        # If it's a dict (from _formatted field), use date_only
        if isinstance(value, dict):
            date_only = value.get("date_only")
            if date_only:
                return str(date_only)
            formatted = value.get("formatted", "")
            if formatted:
                date_part = str(formatted).split(' ')[0].split('T')[0]
                return date_part
        
        # If it's a datetime object, format it based on calendar type
        if isinstance(value, datetime.datetime):
            try:
                formatted = CalendarConverter.format_datetime(value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a date object, format it based on calendar type
        if isinstance(value, datetime.date):
            try:
                dt_value = datetime.datetime.combine(value, datetime.datetime.min.time())
                formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a string, check if it's already formatted
        if isinstance(value, str):
            if '/' in value and (len(value.split('/')) == 3):
                if '-' in value:
                    try:
                        if 'T' in value:
                            dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                        else:
                            date_value = datetime.date.fromisoformat(value)
                            dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                        formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                        return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                    except Exception:
                        pass
                else:
                    if ' ' in value:
                        return value.split(' ')[0]
                    return value
            else:
                try:
                    if 'T' in value:
                        dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    else:
                        date_value = datetime.date.fromisoformat(value)
                        dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                    return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                except Exception:
                    if ' ' in value or 'T' in value:
                        date_part = value.split(' ')[0].split('T')[0]
                        return date_part
                    return value
        
        # Fallback
        return str(value) if value else ""
    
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
    
    # Check if we hit the limit
    if len(items) >= max_export_records:
        warning_item = {
            'code': '⚠️',
            'display_name': 'حداکثر ۱۰,۰۰۰ رکورد قابل export است',
            'balance': '',
            'total_debit': '',
            'total_credit': '',
            'last_transaction_date': '',
            'status': '',
        }
        items.append(warning_item)
    
    # Get locale
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    html_lang = (locale or "en").replace("_", "-")
    html_dir = "rtl" if locale in ARABIC_SCRIPT_LOCALES else "ltr"
    
    # Prepare headers based on export_columns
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
        # Default columns
        default_columns = [
            ('code', tr.t("UI_CODE", default="Code")),
            ('display_name', tr.t("UI_NAME", default="Name")),
            ('balance', tr.t("UI_BALANCE", default="Balance")),
            ('total_debit', tr.t("UI_DEBIT", default="Debit")),
            ('total_credit', tr.t("UI_CREDIT", default="Credit")),
            ('last_transaction_date', tr.t("UI_LAST_TRANSACTION_DATE", default="Last Transaction Date")),
            ('status', tr.t("UI_STATUS", default="Status")),
        ]
        for key, label in default_columns:
            if items and (key in items[0] or key == 'display_name'):
                keys.append(key)
                headers.append(label)
    
    # Load business info for header
    business_name = ""
    try:
        biz = db.query(Business).filter(Business.id == business_id).first()
        if biz is not None:
            business_name = biz.name
    except Exception:
        business_name = ""
    
    def esc(s: Any) -> str:
        try:
            return escape(str(s))
        except Exception:
            return str(s)
    
    # Build table rows
    rows_html = []
    for item in items:
        tds = []
        for key in keys:
            value = item.get(key, "")
            
            # Handle display_name specially
            if key == 'display_name':
                value = (
                    item.get('display_name') or
                    item.get('alias_name') or
                    f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
            
            # Format numbers
            if key in ['balance', 'total_debit', 'total_credit'] and value:
                try:
                    num_value = float(value) if not isinstance(value, (int, float)) else value
                    # Format with thousand separators
                    if locale in ARABIC_SCRIPT_LOCALES:
                        value = f"{num_value:,.0f}".replace(',', '٬')
                    else:
                        value = f"{num_value:,.2f}"
                except (ValueError, TypeError):
                    pass
            
            # Format dates
            if key == 'last_transaction_date' and value:
                value = format_date_for_export(item, 'last_transaction_date')
            
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            
            tds.append(f"<td>{esc(value)}</td>")
        rows_html.append(f"<tr>{''.join(tds)}</tr>")
    
    headers_html = ''.join(f"<th>{esc(h)}</th>" for h in headers)
    
    # Format report datetime based on X-Calendar-Type header
    calendar_header = request.headers.get("X-Calendar-Type", "jalali").lower()
    try:
        from app.core.calendar import CalendarConverter
        formatted_now = CalendarConverter.format_datetime(datetime.datetime.now(),
            "jalali" if calendar_header in ["jalali", "persian", "shamsi"] else "gregorian")
        now = formatted_now.get('formatted', formatted_now.get('date_time', ''))
    except Exception:
        now = datetime.datetime.now().strftime('%Y/%m/%d %H:%M')
    
    title_text = tr.t("UI_CREDITORS_REPORT", default="Creditors Report")
    label_biz = tr.t("UI_BUSINESS_NAME", default="Business Name")
    label_date = tr.t("UI_REPORT_DATE", default="Report Date")
    footer_text = tr.t("UI_GENERATED_BY_HESABIX", default="Generated by Hesabix")
    page_label_left = tr.t("UI_PAGE", default="Page ")
    page_label_of = tr.t("UI_OF", default=" of ")
    
    # تلاش برای رندر با قالب سفارشی (persons/reports/creditors)
    resolved_html = None
    try:
        from app.services.report_template_service import ReportTemplateService
        explicit_template_id = None
        try:
            if body.get("template_id") is not None:
                explicit_template_id = int(body.get("template_id"))
        except Exception:
            explicit_template_id = None
        template_context = {
            "title_text": title_text,
            "business_name": business_name,
            "generated_at": now,
            "is_fa": is_fa,
            "headers": headers,
            "keys": keys,
            "items": items,
            "table_headers_html": headers_html,
            "table_rows_html": "".join(rows_html),
        }
        resolved_html = ReportTemplateService.try_render_resolved(
            db=db,
            business_id=business_id,
            module_key="persons",
            subtype="reports/creditors",
            context=template_context,
            explicit_template_id=explicit_template_id,
        )
    except Exception:
        resolved_html = None
    
    # Inject Persian fonts (YekanBakhFaNum/Vazirmatn) for PDF rendering
    fa_font_url_regular = ""
    fa_font_url_bold = ""
    try:
        if locale in ARABIC_SCRIPT_LOCALES:
            from app.services.pdf.template_renderer import load_farsi_font_data_uris
            fa_reg, fa_bold = load_farsi_font_data_uris()
            fa_font_url_regular = fa_reg or ""
            fa_font_url_bold = fa_bold or ""
    except Exception:
        fa_font_url_regular = ""
        fa_font_url_bold = ""
    
    font_face_css = ""
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_regular:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_regular}') format('truetype'); font-weight: 400; font-style: normal; }}
        """
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_bold:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_bold}') format('truetype'); font-weight: 700; font-style: normal; }}
        """
    
    body_font_family = "YekanBakhFaNum, Vazirmatn, Tahoma, Arial, sans-serif" if locale in ARABIC_SCRIPT_LOCALES else "Arial, sans-serif"
    
    table_html = f"""
    <html lang="{html_lang}" dir="{html_dir}"> 
      <head>
        <meta charset='utf-8'>
        <style>
          {font_face_css}
          @page {{
            size: A4 landscape;
            margin: 12mm;
            @bottom-{'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'} {{
              content: "{page_label_left}" counter(page) "{page_label_of}" counter(pages);
              font-size: 10px;
              color: #666;
              font-family: {body_font_family};
            }}
          }}
          body {{
            font-family: {body_font_family};
            font-size: 11px;
            color: #222;
          }}
          .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            border-bottom: 2px solid #444;
            padding-bottom: 6px;
          }}
          .title {{
            font-size: 16px;
            font-weight: 700;
          }}
          .meta {{
            font-size: 11px;
            color: #555;
          }}
          .table-wrapper {{
            width: 100%;
          }}
          table.report-table {{
            width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
          }}
          thead th {{
            background: #f0f3f7;
            border: 1px solid #c7cdd6;
            padding: 6px 4px;
            text-align: center;
            font-weight: 700;
            white-space: nowrap;
          }}
          tbody td {{
            border: 1px solid #d7dde6;
            padding: 5px 4px;
            vertical-align: top;
            overflow-wrap: anywhere;
            word-break: break-word;
            white-space: normal;
            text-align: {'right' if locale in ARABIC_SCRIPT_LOCALES else 'left'};
          }}
          tbody td:has-text(number) {{
            text-align: right;
          }}
          .footer {{
            position: running(footer);
            font-size: 10px;
            color: #666;
            margin-top: 8px;
            text-align: {'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'};
          }}
        </style>
      </head>
      <body>
        <div class="header">
          <div>
            <div class="title">{title_text}</div>
            <div class="meta">{label_biz}: {esc(business_name)}</div>
          </div>
          <div class="meta">{label_date}: {esc(now)}</div>
        </div>
        <div class="table-wrapper">
          <table class="report-table">
            <thead>
              <tr>{headers_html}</tr>
            </thead>
            <tbody>
              {''.join(rows_html)}
            </tbody>
          </table>
        </div>
        <div class="footer">{footer_text}</div>
      </body>
    </html>
    """
    
    final_html = resolved_html or table_html
    font_config = FontConfiguration()
    pdf_bytes = HTML(string=final_html).write_pdf(font_config=font_config)
    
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
    
    base = "creditors_report"
    if biz_name:
        base += f"_{slugify(biz_name)}"
    if selected_only:
        base += "_selected"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


def _people_tx_detail_level_from_body(body: Dict[str, Any]) -> str:
    """خواندن detail_level از body؛ پیش‌فرض summary برای سازگاری عقب‌رو."""
    from app.services.person_service import _normalize_people_tx_detail_level

    raw = body.get("detail_level")
    if raw is None and body.get("include_invoice_lines") is True:
        raw = "comprehensive"
    return _normalize_people_tx_detail_level(raw if isinstance(raw, str) else None)


@router.post("/businesses/{business_id}/reports/people-transactions",
    summary="گزارش تراکنش‌های اشخاص / معین طرف‌حساب",
    description=(
        "ابزار MCP: `get_report` با report_type=people_transactions. "
        "گردش حساب اشخاص شامل فاکتور خرید/فروش و دریافت/پرداخت."
    ),
)
@require_business_access("business_id")
async def people_transactions_report_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """گزارش تراکنش‌های اشخاص"""
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    document_type = body.get('document_type')  # هر نوع سند یا None
    # پشتیبانی از همه انواع اسناد
    if document_type is not None and not isinstance(document_type, str):
        document_type = None
    
    search = body.get('search')
    detail_level = _people_tx_detail_level_from_body(body)
    
    # Pagination
    skip = body.get('skip', 0)
    take = body.get('take', 50)
    try:
        skip = int(skip)
        take = int(take)
        if take > 500:
            take = 500
        if take < 1:
            take = 50
        if skip < 0:
            skip = 0
    except (ValueError, TypeError):
        skip = 0
        take = 50
    
    result = get_people_transactions_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        person_ids=person_ids,
        document_type=document_type,
        search=search,
        skip=skip,
        take=take,
        detail_level=detail_level,
    )
    
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    result['items'] = items
    
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    return success_response(
        data=result,
        message=get_translator(locale).t("MSG_PEOPLE_TRANSACTIONS_REPORT_RETRIEVED_SUCCESSFULL_B9636E", default="People transactions report retrieved successfully")
    )


@router.post("/businesses/{business_id}/reports/people-transactions/export/excel",
    summary="خروجی Excel گزارش تراکنش‌های اشخاص",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_people_transactions_report_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی Excel گزارش تراکنش‌های اشخاص"""
    import io
    import json
    import datetime
    import re
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from fastapi.responses import Response
    from app.core.i18n import negotiate_locale
    from adapters.db.models.business import Business
    from adapters.db.models.fiscal_year import FiscalYear
    from sqlalchemy import and_

    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)

    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass

    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass

    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id

    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None

    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None

    document_type = body.get('document_type')
    # پشتیبانی از همه انواع اسناد
    if document_type is not None and not isinstance(document_type, str):
        document_type = None

    search = body.get('search')
    detail_level = _people_tx_detail_level_from_body(body)

    max_export_records = 10000
    result = get_people_transactions_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        person_ids=person_ids,
        document_type=document_type,
        search=search,
        skip=0,
        take=max_export_records,
        detail_level=detail_level,
    )

    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Get calendar type
    calendar_type = "gregorian"
    if hasattr(request.state, 'calendar_type'):
        calendar_type = request.state.calendar_type
    
    # Helper function to format date based on calendar type
    def format_date_for_export(item_dict: dict, date_key: str) -> str:
        """Format date based on calendar type (date only, no time)"""
        from app.core.calendar import CalendarConverter
        
        # First check if there's a _formatted field (from format_datetime_fields)
        formatted_key = f"{date_key}_formatted"
        if formatted_key in item_dict:
            formatted_value = item_dict.get(formatted_key)
            if isinstance(formatted_value, dict):
                date_only = formatted_value.get("date_only")
                if date_only:
                    return str(date_only)
                formatted = formatted_value.get("formatted", "")
                if formatted:
                    # Extract date part only (remove time)
                    date_part = str(formatted).split(' ')[0].split('T')[0]
                    return date_part
        
        # Get the main field value
        value = item_dict.get(date_key)
        if value is None:
            return ""
        
        # If it's a dict (from _formatted field), use date_only
        if isinstance(value, dict):
            date_only = value.get("date_only")
            if date_only:
                return str(date_only)
            formatted = value.get("formatted", "")
            if formatted:
                date_part = str(formatted).split(' ')[0].split('T')[0]
                return date_part
        
        # If it's a datetime object, format it based on calendar type
        if isinstance(value, datetime.datetime):
            try:
                formatted = CalendarConverter.format_datetime(value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a date object, format it based on calendar type
        if isinstance(value, datetime.date):
            try:
                dt_value = datetime.datetime.combine(value, datetime.datetime.min.time())
                formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a string, check if it's already formatted (contains / separator for Jalali)
        if isinstance(value, str):
            # Check if it looks like a Jalali date (contains / and has YYYY/MM/DD format)
            if '/' in value and (len(value.split('/')) == 3):
                # Might be already formatted, but check if it's ISO format (YYYY-MM-DD) or Jalali (YYYY/MM/DD)
                if '-' in value:
                    # ISO format (YYYY-MM-DD), parse and format
                    try:
                        if 'T' in value:
                            dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                        else:
                            date_value = datetime.date.fromisoformat(value)
                            dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                        formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                        return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                    except Exception:
                        pass
                else:
                    # Might be Jalali format (YYYY/MM/DD), return as is but remove time if exists
                    if ' ' in value:
                        return value.split(' ')[0]
                    return value
            else:
                # Try to parse as ISO format
                try:
                    if 'T' in value:
                        dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    else:
                        date_value = datetime.date.fromisoformat(value)
                        dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                    return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                except Exception:
                    # If parsing fails, return as is (might already be formatted)
                    if ' ' in value or 'T' in value:
                        date_part = value.split(' ')[0].split('T')[0]
                        return date_part
                    return value
        
        # Fallback
        return str(value) if value else ""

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

    if len(items) >= max_export_records:
        warning_item = {
            'document_code': '⚠️',
            'person_name': 'حداکثر ۱۰,۰۰۰ رکورد قابل export است',
            'document_type_name': '',
            'debit': '',
            'credit': '',
            'running_balance': '',
            'description': '',
        }
        items.append(warning_item)

    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)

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
        default_columns = [
            ('document_date', tr.t("UI_DATE", default="Date")),
            ('document_code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
            ('person_name', tr.t("UI_PERSON_NAME", default="Person Name")),
            ('document_type_name', tr.t("UI_DOCUMENT_TYPE", default="Document Type")),
            ('product_name', tr.t("UI_PRODUCT_SERVICE", default="Product/Service")),
            ('quantity', tr.t("UI_QUANTITY", default="Quantity")),
            ('unit_price', tr.t("UI_UNIT_PRICE", default="Unit Price")),
            ('debit', tr.t("UI_DEBIT", default="Debit")),
            ('credit', tr.t("UI_CREDIT", default="Credit")),
            ('running_balance', tr.t("UI_RUNNING_BALANCE", default="Running Balance")),
            ('description', tr.t("UI_DESCRIPTION", default="Description")),
        ]
        for key, label in default_columns:
            if detail_level != 'comprehensive' and key in ('product_name', 'quantity', 'unit_price'):
                continue
            if items and (key in items[0] or key == 'person_name'):
                keys.append(key)
                headers.append(label)

    wb = Workbook()
    ws = wb.active
    ws.title = get_translator(locale).t("MSG_PEOPLE_TRANSACTIONS_REPORT_E1C73D", default="People Transactions Report")

    if locale in ARABIC_SCRIPT_LOCALES:
        try:
            ws.sheet_view.rightToLeft = True
        except Exception:
            pass

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border

    for row_idx, item in enumerate(items, 2):
        for col_idx, key in enumerate(keys, 1):
            value = item.get(key, "")

            # Handle None values - convert to empty string
            if value is None:
                value = ""

            if key == 'person_name':
                value = (
                    item.get('person_name') or
                    item.get('display_name') or
                    item.get('alias_name') or
                    f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )

            if key in ['debit', 'credit', 'running_balance', 'quantity', 'unit_price', 'line_amount'] and value:
                try:
                    num_value = float(value) if not isinstance(value, (int, float)) else value
                    value = num_value
                except (ValueError, TypeError):
                    pass

            if key == 'document_date' and value:
                value = format_date_for_export(item, 'document_date')

            # Handle description - ensure None/empty values are displayed as empty
            if key == 'description':
                if value is None or value == "None" or str(value).strip() == "":
                    value = ""

            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)

            # Final check: if value is None or "None" string, convert to empty string
            if value is None or str(value) == "None":
                value = ""

            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = border

            if locale in ARABIC_SCRIPT_LOCALES:
                if isinstance(value, (int, float)):
                    cell.alignment = Alignment(horizontal="right")
                elif isinstance(value, str) and any('\u0600' <= c <= '\u06FF' for c in value):
                    cell.alignment = Alignment(horizontal="right")

    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            try:
                if cell.value is not None:
                    cell_length = len(str(cell.value))
                    if cell_length > max_length:
                        max_length = cell_length
            except Exception:
                pass
        ws.column_dimensions[column_letter].width = min(max_length + 2, 50)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    biz_name = ""
    try:
        b = db.query(Business).filter(Business.id == business_id).first()
        if b is not None:
            biz_name = b.name or ""
    except Exception:
        biz_name = ""

    def slugify(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")

    base = "people_transactions_report"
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


@router.post("/businesses/{business_id}/reports/people-transactions/export/pdf",
    summary="خروجی PDF گزارش تراکنش‌های اشخاص",
    description="خروجی باینری PDF است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_people_transactions_report_pdf(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """خروجی PDF گزارش تراکنش‌های اشخاص"""
    import json
    import datetime
    import re
    from fastapi.responses import Response
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
    from html import escape
    
    # بررسی دسترسی
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    # دریافت سال مالی از header یا body
    fiscal_year_id = None
    fy_header = request.headers.get('X-Fiscal-Year-ID')
    if fy_header:
        try:
            fiscal_year_id = int(fy_header)
        except (ValueError, TypeError):
            pass
    
    if body.get('fiscal_year_id'):
        try:
            fiscal_year_id = int(body['fiscal_year_id'])
        except (ValueError, TypeError):
            pass
    
    if not fiscal_year_id:
        fiscal_year = db.query(FiscalYear).filter(
            and_(
                FiscalYear.business_id == business_id,
                FiscalYear.is_last == True
            )
        ).first()
        if fiscal_year:
            fiscal_year_id = fiscal_year.id
    
    # استخراج پارامترها از body
    date_from = body.get('date_from')
    date_to = body.get('date_to')
    currency_id = body.get('currency_id')
    if currency_id is not None:
        try:
            currency_id = int(currency_id)
        except (ValueError, TypeError):
            currency_id = None
    
    person_ids = body.get('person_ids')
    if person_ids is not None and not isinstance(person_ids, list):
        person_ids = None
    
    document_type = body.get('document_type')
    if document_type is not None and not isinstance(document_type, str):
        document_type = None
    
    search = body.get('search')
    detail_level = _people_tx_detail_level_from_body(body)
    
    # برای export، همه رکوردها را بدون pagination می‌گیریم
    max_export_records = 10000
    result = get_people_transactions_report(
        db=db,
        business_id=business_id,
        fiscal_year_id=fiscal_year_id,
        currency_id=currency_id,
        date_from=date_from,
        date_to=date_to,
        person_ids=person_ids,
        document_type=document_type,
        search=search,
        skip=0,
        take=max_export_records,
        detail_level=detail_level,
    )
    
    items = result.get('items', [])
    items = [format_datetime_fields(item, request) for item in items]
    
    # Get calendar type
    calendar_type = "gregorian"
    if hasattr(request.state, 'calendar_type'):
        calendar_type = request.state.calendar_type
    
    # Helper function to format date based on calendar type
    def format_date_for_export(item_dict: dict, date_key: str) -> str:
        """Format date based on calendar type (date only, no time)"""
        from app.core.calendar import CalendarConverter
        
        # First check if there's a _formatted field (from format_datetime_fields)
        formatted_key = f"{date_key}_formatted"
        if formatted_key in item_dict:
            formatted_value = item_dict.get(formatted_key)
            if isinstance(formatted_value, dict):
                date_only = formatted_value.get("date_only")
                if date_only:
                    return str(date_only)
                formatted = formatted_value.get("formatted", "")
                if formatted:
                    # Extract date part only (remove time)
                    date_part = str(formatted).split(' ')[0].split('T')[0]
                    return date_part
        
        # Get the main field value
        value = item_dict.get(date_key)
        if value is None:
            return ""
        
        # If it's a dict (from _formatted field), use date_only
        if isinstance(value, dict):
            date_only = value.get("date_only")
            if date_only:
                return str(date_only)
            formatted = value.get("formatted", "")
            if formatted:
                date_part = str(formatted).split(' ')[0].split('T')[0]
                return date_part
        
        # If it's a datetime object, format it based on calendar type
        if isinstance(value, datetime.datetime):
            try:
                formatted = CalendarConverter.format_datetime(value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a date object, format it based on calendar type
        if isinstance(value, datetime.date):
            try:
                dt_value = datetime.datetime.combine(value, datetime.datetime.min.time())
                formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
            except Exception:
                pass
        
        # If it's a string, check if it's already formatted
        if isinstance(value, str):
            if '/' in value and (len(value.split('/')) == 3):
                if '-' in value:
                    try:
                        if 'T' in value:
                            dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                        else:
                            date_value = datetime.date.fromisoformat(value)
                            dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                        formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                        return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                    except Exception:
                        pass
                else:
                    if ' ' in value:
                        return value.split(' ')[0]
                    return value
            else:
                try:
                    if 'T' in value:
                        dt_value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    else:
                        date_value = datetime.date.fromisoformat(value)
                        dt_value = datetime.datetime.combine(date_value, datetime.datetime.min.time())
                    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
                    return formatted.get("date_only", "") or formatted.get("formatted", "").split(' ')[0]
                except Exception:
                    if ' ' in value or 'T' in value:
                        date_part = value.split(' ')[0].split('T')[0]
                        return date_part
                    return value
        
        # Fallback
        return str(value) if value else ""
    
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
    
    # Check if we hit the limit
    if len(items) >= max_export_records:
        warning_item = {
            'document_code': '⚠️',
            'person_name': 'حداکثر ۱۰,۰۰۰ رکورد قابل export است',
            'document_type_name': '',
            'debit': '',
            'credit': '',
            'running_balance': '',
            'description': '',
        }
        items.append(warning_item)
    
    # Get locale
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = locale == 'fa'
    tr = get_translator(locale)
    html_lang = (locale or "en").replace("_", "-")
    html_dir = "rtl" if locale in ARABIC_SCRIPT_LOCALES else "ltr"
    
    # Prepare headers based on export_columns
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
        # Default columns
        default_columns = [
            ('document_date', tr.t("UI_DATE", default="Date")),
            ('document_code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
            ('person_name', tr.t("UI_PERSON_NAME", default="Person Name")),
            ('document_type_name', tr.t("UI_DOCUMENT_TYPE", default="Document Type")),
            ('product_name', tr.t("UI_PRODUCT_SERVICE", default="Product/Service")),
            ('quantity', tr.t("UI_QUANTITY", default="Quantity")),
            ('unit_price', tr.t("UI_UNIT_PRICE", default="Unit Price")),
            ('debit', tr.t("UI_DEBIT", default="Debit")),
            ('credit', tr.t("UI_CREDIT", default="Credit")),
            ('running_balance', tr.t("UI_RUNNING_BALANCE", default="Running Balance")),
            ('description', tr.t("UI_DESCRIPTION", default="Description")),
        ]
        for key, label in default_columns:
            if detail_level != 'comprehensive' and key in ('product_name', 'quantity', 'unit_price'):
                continue
            if items and (key in items[0] or key == 'person_name'):
                keys.append(key)
                headers.append(label)
    
    # Load business info for header
    business_name = ""
    try:
        biz = db.query(Business).filter(Business.id == business_id).first()
        if biz is not None:
            business_name = biz.name
    except Exception:
        business_name = ""
    
    def esc(s: Any) -> str:
        try:
            return escape(str(s))
        except Exception:
            return str(s)
    
    # Build table rows
    rows_html = []
    for item in items:
        tds = []
        for key in keys:
            value = item.get(key, "")
            
            # Handle None values - convert to empty string
            if value is None:
                value = ""
            
            # Handle person_name specially
            if key == 'person_name':
                value = (
                    item.get('person_name') or
                    item.get('display_name') or
                    item.get('alias_name') or
                    f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
            
            # Format numbers
            if key in ['debit', 'credit', 'running_balance', 'quantity', 'unit_price', 'line_amount'] and value:
                try:
                    num_value = float(value) if not isinstance(value, (int, float)) else value
                    # Format with thousand separators
                    if locale in ARABIC_SCRIPT_LOCALES:
                        value = f"{num_value:,.0f}".replace(',', '٬')
                    else:
                        value = f"{num_value:,.2f}"
                except (ValueError, TypeError):
                    pass
            
            # Format dates
            if key == 'document_date' and value:
                value = format_date_for_export(item, 'document_date')
            
            # Handle description - ensure None/empty values are displayed as empty
            if key == 'description':
                if value is None or value == "None" or str(value).strip() == "":
                    value = ""
            
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = str(value)
            
            # Final check: if value is None or "None" string, convert to empty string
            if value is None or str(value) == "None":
                value = ""
            
            tds.append(f"<td>{esc(value)}</td>")
        rows_html.append(f"<tr>{''.join(tds)}</tr>")
    
    headers_html = ''.join(f"<th>{esc(h)}</th>" for h in headers)
    
    # Format report datetime based on X-Calendar-Type header
    calendar_header = request.headers.get("X-Calendar-Type", "jalali").lower()
    try:
        from app.core.calendar import CalendarConverter
        formatted_now = CalendarConverter.format_datetime(datetime.datetime.now(),
            "jalali" if calendar_header in ["jalali", "persian", "shamsi"] else "gregorian")
        now = formatted_now.get('formatted', formatted_now.get('date_time', ''))
    except Exception:
        now = datetime.datetime.now().strftime('%Y/%m/%d %H:%M')
    
    title_text = tr.t("UI_PEOPLE_TRANSACTIONS_REPORT", default="People Transactions Report")
    label_biz = tr.t("UI_BUSINESS_NAME", default="Business Name")
    label_date = tr.t("UI_REPORT_DATE", default="Report Date")
    footer_text = tr.t("UI_GENERATED_BY_HESABIX", default="Generated by Hesabix")
    page_label_left = tr.t("UI_PAGE", default="Page ")
    page_label_of = tr.t("UI_OF", default=" of ")
    
    # تلاش برای رندر با قالب سفارشی (persons/reports/people-transactions)
    resolved_html = None
    try:
        from app.services.report_template_service import ReportTemplateService
        explicit_template_id = None
        try:
            if body.get("template_id") is not None:
                explicit_template_id = int(body.get("template_id"))
        except Exception:
            explicit_template_id = None
        template_context = {
            "title_text": title_text,
            "business_name": business_name,
            "generated_at": now,
            "is_fa": is_fa,
            "headers": headers,
            "keys": keys,
            "items": items,
            "table_headers_html": headers_html,
            "table_rows_html": "".join(rows_html),
        }
        resolved_html = ReportTemplateService.try_render_resolved(
            db=db,
            business_id=business_id,
            module_key="persons",
            subtype="reports/people-transactions",
            context=template_context,
            explicit_template_id=explicit_template_id,
        )
    except Exception:
        resolved_html = None
    
    # Inject Persian fonts (YekanBakhFaNum/Vazirmatn) for PDF rendering
    fa_font_url_regular = ""
    fa_font_url_bold = ""
    try:
        if locale in ARABIC_SCRIPT_LOCALES:
            from app.services.pdf.template_renderer import load_farsi_font_data_uris
            fa_reg, fa_bold = load_farsi_font_data_uris()
            fa_font_url_regular = fa_reg or ""
            fa_font_url_bold = fa_bold or ""
    except Exception:
        fa_font_url_regular = ""
        fa_font_url_bold = ""
    
    font_face_css = ""
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_regular:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_regular}') format('truetype'); font-weight: 400; font-style: normal; }}
        """
    if locale in ARABIC_SCRIPT_LOCALES and fa_font_url_bold:
        font_face_css += f"""
          @font-face {{ font-family: 'YekanBakhFaNum'; src: url('{fa_font_url_bold}') format('truetype'); font-weight: 700; font-style: normal; }}
        """
    
    body_font_family = "YekanBakhFaNum, Vazirmatn, Tahoma, Arial, sans-serif" if locale in ARABIC_SCRIPT_LOCALES else "Arial, sans-serif"
    
    table_html = f"""
    <html lang="{html_lang}" dir="{html_dir}"> 
      <head>
        <meta charset='utf-8'>
        <style>
          {font_face_css}
          @page {{
            size: A4 landscape;
            margin: 12mm;
            @bottom-{'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'} {{
              content: "{page_label_left}" counter(page) "{page_label_of}" counter(pages);
              font-size: 10px;
              color: #666;
              font-family: {body_font_family};
            }}
          }}
          body {{
            font-family: {body_font_family};
            font-size: 11px;
            color: #222;
          }}
          .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            border-bottom: 2px solid #444;
            padding-bottom: 6px;
          }}
          .title {{
            font-size: 16px;
            font-weight: 700;
          }}
          .meta {{
            font-size: 11px;
            color: #555;
          }}
          .table-wrapper {{
            width: 100%;
          }}
          table.report-table {{
            width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
          }}
          thead th {{
            background: #f0f3f7;
            border: 1px solid #c7cdd6;
            padding: 6px 4px;
            text-align: center;
            font-weight: 700;
            white-space: nowrap;
          }}
          tbody td {{
            border: 1px solid #d7dde6;
            padding: 5px 4px;
            vertical-align: top;
            overflow-wrap: anywhere;
            word-break: break-word;
            white-space: normal;
            text-align: {'right' if locale in ARABIC_SCRIPT_LOCALES else 'left'};
          }}
          tbody td:has-text(number) {{
            text-align: right;
          }}
          .footer {{
            position: running(footer);
            font-size: 10px;
            color: #666;
            margin-top: 8px;
            text-align: {'left' if locale in ARABIC_SCRIPT_LOCALES else 'right'};
          }}
        </style>
      </head>
      <body>
        <div class="header">
          <div>
            <div class="title">{title_text}</div>
            <div class="meta">{label_biz}: {esc(business_name)}</div>
          </div>
          <div class="meta">{label_date}: {esc(now)}</div>
        </div>
        <div class="table-wrapper">
          <table class="report-table">
            <thead>
              <tr>{headers_html}</tr>
            </thead>
            <tbody>
              {''.join(rows_html)}
            </tbody>
          </table>
        </div>
        <div class="footer">{footer_text}</div>
      </body>
    </html>
    """
    
    final_html = resolved_html or table_html
    font_config = FontConfiguration()
    pdf_bytes = HTML(string=final_html).write_pdf(font_config=font_config)
    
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
    
    base = "people_transactions_report"
    if biz_name:
        base += f"_{slugify(biz_name)}"
    if selected_only:
        base += "_selected"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )
