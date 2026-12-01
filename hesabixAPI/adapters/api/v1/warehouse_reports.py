"""
API endpoints for warehouse reports
"""
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, Request, Body, Response
from sqlalchemy.orm import Session
import io
import datetime
import re

from adapters.db.session import get_db
from app.core.auth_dependency import get_current_user, AuthContext
from app.core.permissions import require_business_access, require_business_permission_dep
from app.core.responses import success_response, format_datetime_fields, ApiError
from app.core.response_cache import cache_response
from app.core.i18n import negotiate_locale, get_translator, ARABIC_SCRIPT_LOCALES
from app.services.warehouse_reports_service import (
    get_warehouse_documents_summary_report,
    get_slow_moving_items_report,
    get_critical_stock_report,
    get_inter_warehouse_transfers_report,
    get_adjustment_documents_report,
    get_warehouse_performance_report,
    get_product_movement_history_report,
    get_inventory_valuation_report,
    get_pending_documents_report,
    get_inventory_turnover_report,
    get_expiry_stock_report,
)

router = APIRouter(prefix="/warehouse-reports", tags=["warehouse_reports"])


def _create_excel_export(items: List[Dict[str, Any]], headers: List[tuple], filename_base: str, request: Request, db: Session, business_id: int) -> Response:
    """تابع کمکی برای ساخت فایل Excel"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from adapters.db.models.business import Business
    
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    wb = Workbook()
    ws = wb.active
    ws.title = filename_base[:31]  # Excel sheet name limit
    
    # RTL for Persian
    if locale in ARABIC_SCRIPT_LOCALES:
        try:
            ws.sheet_view.rightToLeft = True
        except Exception:
            pass
    
    # Header style
    header_font = Font(bold=True)
    header_fill = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
    thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
    
    # Add headers
    header_labels = [h[1] for h in headers]
    ws.append(header_labels)
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = thin_border
    
    # Add data rows
    keys = [h[0] for h in headers]
    for it in items:
        row = []
        for k in keys:
            value = it.get(k)
            if value is None:
                row.append('')
            elif isinstance(value, (int, float)):
                row.append(float(value))
            elif isinstance(value, (dict, list)):
                row.append(str(value))
            else:
                row.append(str(value))
        ws.append(row)
        for cell in ws[ws.max_row]:
            cell.border = thin_border
            if locale in ARABIC_SCRIPT_LOCALES:
                cell.alignment = Alignment(horizontal="right")
    
    # Auto width columns
    try:
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if cell.value is not None and len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except Exception:
                    pass
            ws.column_dimensions[column_letter].width = min(max_length + 2, 50)
    except Exception:
        pass
    
    output = io.BytesIO()
    wb.save(output)
    data = output.getvalue()
    
    # Build filename
    biz_name = ""
    try:
        b = db.query(Business).filter(Business.id == business_id).first()
        if b is not None:
            biz_name = b.name or ""
    except Exception:
        biz_name = ""
    
    def slugify(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    
    base = filename_base
    if biz_name:
        base += f"_{slugify(biz_name)}"
    filename = f"{base}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(data)),
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.post("/businesses/{business_id}/documents-summary",
    summary="گزارش خلاصه حواله‌های انبار",
    description="ابزار MCP: `get_warehouse_documents_summary`.",
)
@require_business_access("business_id")
@cache_response(ttl=60, vary_by=["business_id"])
async def warehouse_documents_summary_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش خلاصه حواله‌های انبار"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    date_from = body.get("date_from")
    date_to = body.get("date_to")
    doc_types = body.get("doc_types")
    warehouse_ids = body.get("warehouse_ids")
    status = body.get("status")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_warehouse_documents_summary_report(
        db=db,
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        doc_types=doc_types,
        warehouse_ids=warehouse_ids,
        status=status,
        skip=skip,
        take=take,
    )
    
    result["items"] = [format_datetime_fields(item, request) for item in result["items"]]
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/documents-summary/export/excel",
    summary="خروجی Excel گزارش خلاصه حواله‌های انبار",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_warehouse_documents_summary_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش خلاصه حواله‌های انبار"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_warehouse_documents_summary_report(
        db=db,
        business_id=business_id,
        date_from=body.get("date_from"),
        date_to=body.get("date_to"),
        doc_types=body.get("doc_types"),
        warehouse_ids=body.get("warehouse_ids"),
        status=body.get("status"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
        ('document_date', tr.t("UI_DATE", default="Date")),
        ('doc_type', tr.t("UI_DOCUMENT_TYPE", default="Document Type")),
        ('items_count', tr.t("UI_ITEMS_COUNT", default="Items Count")),
        ('total_quantity', tr.t("UI_TOTAL_QUANTITY", default="Total Quantity")),
    ]
    
    return _create_excel_export(items, headers, "warehouse_documents_summary", request, db, business_id)


@router.post("/businesses/{business_id}/slow-moving-items",
    summary="گزارش کالاهای کم‌گردش",
    description="ابزار MCP: `get_slow_moving_warehouse_items`.",
)
@require_business_access("business_id")
@cache_response(ttl=120, vary_by=["business_id"])
async def slow_moving_items_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش کالاهای کم‌گردش"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    days_without_movement = int(body.get("days_without_movement", 90))
    warehouse_ids = body.get("warehouse_ids")
    category_ids = body.get("category_ids")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_slow_moving_items_report(
        db=db,
        business_id=business_id,
        days_without_movement=days_without_movement,
        warehouse_ids=warehouse_ids,
        category_ids=category_ids,
        skip=skip,
        take=take,
    )
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/slow-moving-items/export/excel",
    summary="خروجی Excel گزارش کالاهای کم‌گردش",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_slow_moving_items_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش کالاهای کم‌گردش"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_slow_moving_items_report(
        db=db,
        business_id=business_id,
        days_without_movement=int(body.get("days_without_movement", 90)),
        warehouse_ids=body.get("warehouse_ids"),
        category_ids=body.get("category_ids"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('product_code', tr.t("UI_PRODUCT_CODE", default="Product Code")),
        ('product_name', tr.t("UI_PRODUCT_NAME", default="Product Name")),
        ('current_stock', tr.t("UI_CURRENT_STOCK", default="Current Stock")),
        ('unit', tr.t("UI_UNIT", default="Unit")),
        ('days_without_movement', tr.t("UI_DAYS_WITHOUT_MOVEMENT", default="Days Without Movement")),
    ]
    
    return _create_excel_export(items, headers, "slow_moving_items", request, db, business_id)


@router.post("/businesses/{business_id}/critical-stock",
    summary="گزارش کالاهای با موجودی بحرانی",
    description="ابزار MCP: `get_critical_stock_report`.",
)
@require_business_access("business_id")
async def critical_stock_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش کالاهای با موجودی بحرانی"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    warehouse_ids = body.get("warehouse_ids")
    category_ids = body.get("category_ids")
    as_of_date = body.get("as_of_date")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_critical_stock_report(
        db=db,
        business_id=business_id,
        warehouse_ids=warehouse_ids,
        category_ids=category_ids,
        as_of_date=as_of_date,
        skip=skip,
        take=take,
    )
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/critical-stock/export/excel",
    summary="خروجی Excel گزارش کالاهای با موجودی بحرانی",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_critical_stock_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش کالاهای با موجودی بحرانی"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_critical_stock_report(
        db=db,
        business_id=business_id,
        warehouse_ids=body.get("warehouse_ids"),
        category_ids=body.get("category_ids"),
        as_of_date=body.get("as_of_date"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('product_code', tr.t("UI_PRODUCT_CODE", default="Product Code")),
        ('product_name', tr.t("UI_PRODUCT_NAME", default="Product Name")),
        ('warehouse_name', tr.t("UI_WAREHOUSE", default="Warehouse")),
        ('current_stock', tr.t("UI_CURRENT_STOCK", default="Current Stock")),
        ('min_stock', tr.t("UI_MIN_STOCK", default="Min Stock")),
        ('difference', tr.t("UI_DIFFERENCE", default="Difference")),
        ('unit', tr.t("UI_UNIT", default="Unit")),
    ]
    
    return _create_excel_export(items, headers, "critical_stock", request, db, business_id)


@router.post("/businesses/{business_id}/inter-warehouse-transfers",
    summary="گزارش انتقالات بین انبارها",
    description="ابزار MCP: `get_inter_warehouse_transfers_report`.",
)
@require_business_access("business_id")
async def inter_warehouse_transfers_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش انتقالات بین انبارها"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    date_from = body.get("date_from")
    date_to = body.get("date_to")
    warehouse_from_ids = body.get("warehouse_from_ids")
    warehouse_to_ids = body.get("warehouse_to_ids")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_inter_warehouse_transfers_report(
        db=db,
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        warehouse_from_ids=warehouse_from_ids,
        warehouse_to_ids=warehouse_to_ids,
        skip=skip,
        take=take,
    )
    
    result["items"] = [format_datetime_fields(item, request) for item in result["items"]]
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/inter-warehouse-transfers/export/excel",
    summary="خروجی Excel گزارش انتقالات بین انبارها",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_inter_warehouse_transfers_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش انتقالات بین انبارها"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_inter_warehouse_transfers_report(
        db=db,
        business_id=business_id,
        date_from=body.get("date_from"),
        date_to=body.get("date_to"),
        warehouse_from_ids=body.get("warehouse_from_ids"),
        warehouse_to_ids=body.get("warehouse_to_ids"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
        ('document_date', tr.t("UI_DATE", default="Date")),
        ('warehouse_from_name', tr.t("UI_FROM_WAREHOUSE", default="From Warehouse")),
        ('warehouse_to_name', tr.t("UI_TO_WAREHOUSE", default="To Warehouse")),
        ('items_count', tr.t("UI_ITEMS_COUNT", default="Items Count")),
        ('total_quantity', tr.t("UI_TOTAL_QUANTITY", default="Total Quantity")),
    ]
    
    return _create_excel_export(items, headers, "inter_warehouse_transfers", request, db, business_id)


@router.post("/businesses/{business_id}/adjustment-documents",
    summary="گزارش حواله‌های تعدیل",
    description="ابزار MCP: `get_warehouse_adjustment_report`.",
)
@require_business_access("business_id")
async def adjustment_documents_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش حواله‌های تعدیل"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    date_from = body.get("date_from")
    date_to = body.get("date_to")
    warehouse_ids = body.get("warehouse_ids")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_adjustment_documents_report(
        db=db,
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        warehouse_ids=warehouse_ids,
        skip=skip,
        take=take,
    )
    
    result["items"] = [format_datetime_fields(item, request) for item in result["items"]]
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/adjustment-documents/export/excel",
    summary="خروجی Excel گزارش حواله‌های تعدیل",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_adjustment_documents_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش حواله‌های تعدیل"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_adjustment_documents_report(
        db=db,
        business_id=business_id,
        date_from=body.get("date_from"),
        date_to=body.get("date_to"),
        warehouse_ids=body.get("warehouse_ids"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
        ('document_date', tr.t("UI_DATE", default="Date")),
        ('items_count', tr.t("UI_ITEMS_COUNT", default="Items Count")),
        ('quantity_increase', tr.t("UI_INCREASE", default="Increase")),
        ('quantity_decrease', tr.t("UI_DECREASE", default="Decrease")),
        ('net_adjustment', tr.t("UI_NET_ADJUSTMENT", default="Net Adjustment")),
    ]
    
    return _create_excel_export(items, headers, "adjustment_documents", request, db, business_id)


@router.post("/businesses/{business_id}/warehouse-performance",
    summary="گزارش عملکرد انبارها",
    description="ابزار MCP: `get_warehouse_performance_report`.",
)
@require_business_access("business_id")
async def warehouse_performance_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش عملکرد انبارها"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    date_from = body.get("date_from")
    date_to = body.get("date_to")
    warehouse_ids = body.get("warehouse_ids")
    
    result = get_warehouse_performance_report(
        db=db,
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        warehouse_ids=warehouse_ids,
    )
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/warehouse-performance/export/excel",
    summary="خروجی Excel گزارش عملکرد انبارها",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_warehouse_performance_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش عملکرد انبارها"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_warehouse_performance_report(
        db=db,
        business_id=business_id,
        date_from=body.get("date_from"),
        date_to=body.get("date_to"),
        warehouse_ids=body.get("warehouse_ids"),
    )
    
    items = result.get("items", [])
    headers = [
        ('warehouse_code', tr.t("UI_WAREHOUSE_CODE", default="Warehouse Code")),
        ('warehouse_name', tr.t("UI_WAREHOUSE_NAME", default="Warehouse Name")),
        ('total_documents', tr.t("UI_TOTAL_DOCUMENTS", default="Total Documents")),
        ('total_items', tr.t("UI_TOTAL_ITEMS", default="Total Items")),
        ('total_quantity_in', tr.t("UI_TOTAL_IN", default="Total In")),
        ('total_quantity_out', tr.t("UI_TOTAL_OUT", default="Total Out")),
        ('net_quantity', tr.t("UI_NET", default="Net")),
    ]
    
    return _create_excel_export(items, headers, "warehouse_performance", request, db, business_id)


@router.post("/businesses/{business_id}/product-movement-history",
    summary="گزارش تاریخچه حرکات یک کالا",
    description="ابزار MCP: `get_product_movement_history`.",
)
@require_business_access("business_id")
async def product_movement_history_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش تاریخچه حرکات یک کالا"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    product_id = body.get("product_id")
    if not product_id:
        from app.core.responses import ApiError
        raise ApiError("PRODUCT_ID_REQUIRED", "product_id is required", http_status=400)
    
    date_from = body.get("date_from")
    date_to = body.get("date_to")
    warehouse_ids = body.get("warehouse_ids")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_product_movement_history_report(
        db=db,
        business_id=business_id,
        product_id=int(product_id),
        date_from=date_from,
        date_to=date_to,
        warehouse_ids=warehouse_ids,
        skip=skip,
        take=take,
    )
    
    result["items"] = [format_datetime_fields(item, request) for item in result["items"]]
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/product-movement-history/export/excel",
    summary="خروجی Excel گزارش تاریخچه حرکات یک کالا",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_product_movement_history_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش تاریخچه حرکات یک کالا"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    product_id = body.get("product_id")
    if not product_id:
        from app.core.responses import ApiError
        raise ApiError("PRODUCT_ID_REQUIRED", "product_id is required", http_status=400)
    
    result = get_product_movement_history_report(
        db=db,
        business_id=business_id,
        product_id=int(product_id),
        date_from=body.get("date_from"),
        date_to=body.get("date_to"),
        warehouse_ids=body.get("warehouse_ids"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('document_code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
        ('document_date', tr.t("UI_DATE", default="Date")),
        ('doc_type', tr.t("UI_DOCUMENT_TYPE", default="Document Type")),
        ('warehouse_name', tr.t("UI_WAREHOUSE", default="Warehouse")),
        ('movement', tr.t("UI_MOVEMENT", default="Movement")),
        ('quantity', tr.t("UI_QUANTITY", default="Quantity")),
    ]
    
    return _create_excel_export(items, headers, "product_movement_history", request, db, business_id)


@router.post("/businesses/{business_id}/inventory-valuation",
    summary="گزارش ارزش موجودی انبار",
    description="ابزار MCP: `get_inventory_valuation_report`. همچنین `get_inventory_valuation` برای ارزش‌گذاری موجود است.",
)
@require_business_access("business_id")
async def inventory_valuation_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش ارزش موجودی انبار"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    as_of_date = body.get("as_of_date")
    warehouse_ids = body.get("warehouse_ids")
    category_ids = body.get("category_ids")
    currency_id = body.get("currency_id")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_inventory_valuation_report(
        db=db,
        business_id=business_id,
        as_of_date=as_of_date,
        warehouse_ids=warehouse_ids,
        category_ids=category_ids,
        currency_id=currency_id,
        skip=skip,
        take=take,
    )
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/inventory-valuation/export/excel",
    summary="خروجی Excel گزارش ارزش موجودی انبار",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_inventory_valuation_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش ارزش موجودی انبار"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_inventory_valuation_report(
        db=db,
        business_id=business_id,
        as_of_date=body.get("as_of_date"),
        warehouse_ids=body.get("warehouse_ids"),
        category_ids=body.get("category_ids"),
        currency_id=body.get("currency_id"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('product_code', tr.t("UI_PRODUCT_CODE", default="Product Code")),
        ('product_name', tr.t("UI_PRODUCT_NAME", default="Product Name")),
        ('warehouse_name', tr.t("UI_WAREHOUSE", default="Warehouse")),
        ('quantity', tr.t("UI_QUANTITY_2", default="Quantity")),
        ('unit', tr.t("UI_UNIT", default="Unit")),
        ('cost_price', tr.t("UI_COST_PRICE", default="Cost Price")),
        ('value', tr.t("UI_VALUE", default="Value")),
    ]
    
    return _create_excel_export(items, headers, "inventory_valuation", request, db, business_id)


@router.post("/businesses/{business_id}/pending-documents",
    summary="گزارش حواله‌های در انتظار تایید",
    description="ابزار MCP: `get_pending_warehouse_documents`.",
)
@require_business_access("business_id")
async def pending_documents_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش حواله‌های در انتظار تایید"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    warehouse_ids = body.get("warehouse_ids")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_pending_documents_report(
        db=db,
        business_id=business_id,
        warehouse_ids=warehouse_ids,
        skip=skip,
        take=take,
    )
    
    result["items"] = [format_datetime_fields(item, request) for item in result["items"]]
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/pending-documents/export/excel",
    summary="خروجی Excel گزارش حواله‌های در انتظار تایید",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_pending_documents_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش حواله‌های در انتظار تایید"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_pending_documents_report(
        db=db,
        business_id=business_id,
        warehouse_ids=body.get("warehouse_ids"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('code', tr.t("UI_DOCUMENT_CODE", default="Document Code")),
        ('document_date', tr.t("UI_DATE", default="Date")),
        ('doc_type', tr.t("UI_DOCUMENT_TYPE", default="Document Type")),
        ('items_count', tr.t("UI_ITEMS_COUNT", default="Items Count")),
        ('days_pending', tr.t("UI_DAYS_PENDING", default="Days Pending")),
    ]
    
    return _create_excel_export(items, headers, "pending_documents", request, db, business_id)


@router.post("/businesses/{business_id}/inventory-turnover",
    summary="گزارش گردش موجودی",
    description="ابزار MCP: `get_inventory_turnover_report`.",
)
@require_business_access("business_id")
async def inventory_turnover_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    """گزارش گردش موجودی"""
    if not ctx.can_read_section("reports"):
        from app.core.responses import ApiError
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    
    date_from = body.get("date_from")
    date_to = body.get("date_to")
    warehouse_ids = body.get("warehouse_ids")
    category_ids = body.get("category_ids")
    
    skip = int(body.get("skip", 0))
    take = int(body.get("take", 50))
    
    result = get_inventory_turnover_report(
        db=db,
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        warehouse_ids=warehouse_ids,
        category_ids=category_ids,
        skip=skip,
        take=take,
    )
    
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/inventory-turnover/export/excel",
    summary="خروجی Excel گزارش گردش موجودی",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_inventory_turnover_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    """خروجی Excel گزارش گردش موجودی"""
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == 'fa')
    tr = get_translator(locale)
    
    result = get_inventory_turnover_report(
        db=db,
        business_id=business_id,
        date_from=body.get("date_from"),
        date_to=body.get("date_to"),
        warehouse_ids=body.get("warehouse_ids"),
        category_ids=body.get("category_ids"),
        skip=0,
        take=10000,
    )
    
    items = result.get("items", [])
    headers = [
        ('product_code', tr.t("UI_PRODUCT_CODE", default="Product Code")),
        ('product_name', tr.t("UI_PRODUCT_NAME", default="Product Name")),
        ('average_stock', tr.t("UI_AVERAGE_STOCK", default="Average Stock")),
        ('total_out', tr.t("UI_TOTAL_OUT", default="Total Out")),
        ('turnover_rate', tr.t("UI_TURNOVER_RATE", default="Turnover Rate")),
        ('unit', tr.t("UI_UNIT", default="Unit")),
    ]
    
    return _create_excel_export(items, headers, "inventory_turnover", request, db, business_id)


@router.post("/businesses/{business_id}/expiry-stock",
    summary="گزارش لات‌های نزدیک به انقضا و منقضی",
    description="ابزار MCP: `get_expiry_stock_report`.",
)
@require_business_access("business_id")
async def expiry_stock_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "view")),
) -> Dict[str, Any]:
    if not ctx.can_read_section("reports"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    result = get_expiry_stock_report(
        db=db,
        business_id=business_id,
        warehouse_ids=body.get("warehouse_ids"),
        statuses=body.get("statuses"),
        as_of_date=body.get("as_of_date"),
        skip=int(body.get("skip", 0)),
        take=int(body.get("take", 50)),
    )
    return success_response(data=result, request=request)


@router.post("/businesses/{business_id}/expiry-stock/export/excel",
    summary="خروجی Excel گزارش انقضا",
    description="خروجی باینری Excel است و در MCP ثبت نشده.",
)
@require_business_access("business_id")
async def export_expiry_stock_excel(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default={}),
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_business_permission_dep("reports", "export")),
) -> Response:
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    is_fa = (locale == "fa")
    tr = get_translator(locale)
    result = get_expiry_stock_report(
        db=db,
        business_id=business_id,
        warehouse_ids=body.get("warehouse_ids"),
        statuses=body.get("statuses"),
        as_of_date=body.get("as_of_date"),
        skip=0,
        take=10000,
    )
    items = result.get("items", [])
    headers = [
        ("product_code", tr.t("UI_PRODUCT_CODE_2", default="Product Code")),
        ("product_name", tr.t("UI_PRODUCT_NAME_2", default="Product Name")),
        ("lot_code", tr.t("UI_LOT", default="Lot")),
        ("manufacturing_date", tr.t("UI_MANUFACTURING_DATE", default="Manufacturing Date")),
        ("expiry_date", tr.t("UI_EXPIRY_DATE", default="Expiry Date")),
        ("status", tr.t("UI_STATUS", default="Status")),
        ("quantity_main", tr.t("UI_QTY_MAIN", default="Qty Main")),
        ("quantity_secondary", tr.t("UI_QTY_SECONDARY", default="Qty Secondary")),
        ("remaining_days", tr.t("UI_REMAINING_DAYS", default="Remaining Days")),
        ("warehouse_name", tr.t("UI_WAREHOUSE", default="Warehouse")),
    ]
    return _create_excel_export(items, headers, "expiry_stock", request, db, business_id)

