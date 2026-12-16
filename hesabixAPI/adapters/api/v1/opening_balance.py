from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Body, Request, Query
from sqlalchemy.orm import Session

from adapters.db.session import get_db
from app.core.auth_dependency import get_current_user, AuthContext
from app.core.permissions import require_business_management_dep, require_business_permission_dep
from app.core.responses import success_response, format_datetime_fields
from app.services.opening_balance_service import (
    get_opening_balance,
    upsert_opening_balance,
    post_opening_balance,
    preview_opening_balance,
    unpost_opening_balance,
    preview_missing_opening_warehouse_receipts,
    apply_missing_opening_warehouse_receipts,
)
from app.services.person_opening_balance_service import get_person_opening_balance_eligibility
from app.services.product_opening_balance_service import get_product_opening_balance_eligibility
from app.core.permissions import has_business_permission_for_business


router = APIRouter(tags=["opening_balance"], prefix="")


@router.get(
    "/businesses/{business_id}/opening-balance",
    summary="دریافت تراز افتتاحیه",
    description="سند تراز افتتاحیه سال مالی مشخص یا جاری. ابزار MCP: `get_opening_balance`.",
)
async def get_opening_balance_endpoint(
    request: Request,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "view")),
):
    result = get_opening_balance(db, business_id, fiscal_year_id)
    return success_response(data=format_datetime_fields(result, request), request=request, message="OPENING_BALANCE_FETCHED")


@router.get(
    "/businesses/{business_id}/opening-balance/person-line-eligibility",
    summary="وضعیت ثبت مانده افتتاحیه شخص",
    description="بررسی امکان نمایش/ثبت مانده افتتاحیه در فرم افزودن یا ویرایش شخص. ابزار MCP: `get_person_opening_balance_eligibility`.",
)
async def get_person_opening_balance_eligibility_endpoint(
    request: Request,
    business_id: int,
    fiscal_year_id: Optional[int] = Query(None, description="شناسه سال مالی (در غیر این صورت سال جاری)"),
    person_id: Optional[int] = Query(None, description="شناسه شخص (برای فرم ویرایش)"),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "view")),
):
    can_edit = has_business_permission_for_business(ctx, db, business_id, "opening_balance", "edit")
    result = get_person_opening_balance_eligibility(
        db,
        business_id,
        fiscal_year_id,
        can_edit_opening_balance=can_edit,
        person_id=person_id,
    )
    return success_response(
        data=format_datetime_fields(result, request),
        request=request,
        message="PERSON_OPENING_BALANCE_ELIGIBILITY",
    )


@router.get(
    "/businesses/{business_id}/opening-balance/product-line-eligibility",
    summary="وضعیت ثبت تعداد اولیه کالا",
    description="بررسی امکان نمایش/ثبت تعداد اولیه در فرم افزودن یا ویرایش کالا. ابزار MCP: `get_product_opening_balance_eligibility`.",
)
async def get_product_opening_balance_eligibility_endpoint(
    request: Request,
    business_id: int,
    fiscal_year_id: Optional[int] = Query(None, description="شناسه سال مالی (در غیر این صورت سال جاری)"),
    product_id: Optional[int] = Query(None, description="شناسه کالا (برای فرم ویرایش)"),
    warehouse_id: Optional[int] = Query(None, description="شناسه انبار (برای یافتن خط موجود)"),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "view")),
):
    can_edit = has_business_permission_for_business(ctx, db, business_id, "opening_balance", "edit")
    result = get_product_opening_balance_eligibility(
        db,
        business_id,
        fiscal_year_id,
        can_edit_opening_balance=can_edit,
        product_id=product_id,
        warehouse_id=warehouse_id,
    )
    return success_response(
        data=format_datetime_fields(result, request),
        request=request,
        message="PRODUCT_OPENING_BALANCE_ELIGIBILITY",
    )


@router.put(
    "/businesses/{business_id}/opening-balance",
    summary="ذخیره/به‌روزرسانی تراز افتتاحیه",
    description="ایجاد یا بروزرسانی سند تراز افتتاحیه. با `sync_warehouse_documents` می‌توان رسید/حواله انبار کالاها را هم ساخت یا به‌روز کرد (`warehouse_documents_status`: draft یا posted). ابزار MCP: `upsert_opening_balance` (نیازمند تأیید).",
)
async def upsert_opening_balance_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "edit")),
):
    created = upsert_opening_balance(db, business_id, ctx.get_user_id(), body)
    return success_response(data=format_datetime_fields(created, request), request=request, message="OPENING_BALANCE_SAVED")


@router.post(
    "/businesses/{business_id}/opening-balance/preview",
    summary="پیش‌نمایش تراز افتتاحیه",
    description="پیش‌نمایش بدون ذخیره. ابزار MCP: `preview_opening_balance`.",
)
async def preview_opening_balance_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "edit")),
):
    preview = preview_opening_balance(db, business_id, body)
    return success_response(data=format_datetime_fields(preview, request), request=request, message="OPENING_BALANCE_PREVIEWED")


@router.post(
    "/businesses/{business_id}/opening-balance/post",
    summary="نهایی‌سازی تراز افتتاحیه",
    description="قفل و نهایی‌سازی سند. ابزار MCP: `post_opening_balance` (نیازمند تأیید).",
)
async def post_opening_balance_endpoint(
    request: Request,
    business_id: int,
    fiscal_year_id: Optional[int] = Query(None, description="شناسه سال مالی (در غیر این صورت سال جاری)"),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "edit")),
):
    posted = post_opening_balance(db, business_id, ctx.get_user_id(), fiscal_year_id)
    return success_response(data=format_datetime_fields(posted, request), request=request, message="OPENING_BALANCE_POSTED")


@router.post(
    "/businesses/{business_id}/opening-balance/unpost",
    summary="لغو نهایی‌سازی تراز افتتاحیه",
    description="فقط اگر در همان سال مالی سند عملیاتی (فاکتور، دریافت، پرداخت، سند دستی و مشابه) نباشد. شارژ کیف‌پول و خرید افزونه مانع نیست. ابزار MCP: `unpost_opening_balance` (نیازمند تأیید).",
)
async def unpost_opening_balance_endpoint(
    request: Request,
    business_id: int,
    fiscal_year_id: Optional[int] = Query(None, description="شناسه سال مالی (در غیر این صورت سال جاری)"),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "edit")),
):
    data = unpost_opening_balance(db, business_id, ctx.get_user_id(), fiscal_year_id, request=request)
    return success_response(data=format_datetime_fields(data, request), request=request, message="OPENING_BALANCE_UNPOSTED")


@router.get(
    "/businesses/{business_id}/opening-balance/missing-warehouse-receipts",
    summary="پیش‌نمایش رسیدهای جامانده انبار افتتاحیه",
    description=(
        "کالاهایی که در تراز افتتاحیه تعداد دارند ولی رسید انبار متصل به همان تراز ندارند. "
        "حواله فروش مانع پیش‌نمایش نیست. ابزار MCP: `preview_missing_opening_warehouse_receipts`."
    ),
)
async def preview_missing_opening_warehouse_receipts_endpoint(
    request: Request,
    business_id: int,
    fiscal_year_id: Optional[int] = Query(None, description="شناسه سال مالی (در غیر این صورت سال جاری)"),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "view")),
):
    data = preview_missing_opening_warehouse_receipts(db, business_id, fiscal_year_id)
    return success_response(
        data=format_datetime_fields(data, request),
        request=request,
        message="OPENING_BALANCE_MISSING_WAREHOUSE_RECEIPTS",
    )


@router.post(
    "/businesses/{business_id}/opening-balance/missing-warehouse-receipts",
    summary="ثبت رسیدهای جامانده انبار افتتاحیه",
    description=(
        "برای تراز نهایی‌شده، رسید ورود قطعی به تعداد جاماندهٔ هر کالا می‌سازد و پست می‌کند. "
        "تراز و فاکتورها تغییر نمی‌کنند. اگر `product_ids` خالی باشد فقط کالاهای بدون رسید دستی انتخاب می‌شوند. "
        "ابزار MCP: `apply_missing_opening_warehouse_receipts` (نیازمند تأیید)."
    ),
)
async def apply_missing_opening_warehouse_receipts_endpoint(
    request: Request,
    business_id: int,
    body: Dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(require_business_permission_dep("opening_balance", "edit")),
):
    raw_ids = body.get("product_ids") if isinstance(body, dict) else None
    product_ids = None
    if raw_ids is not None:
        product_ids = [int(pid) for pid in raw_ids]
    fiscal_year_id = body.get("fiscal_year_id") if isinstance(body, dict) else None
    data = apply_missing_opening_warehouse_receipts(
        db,
        business_id,
        ctx.get_user_id(),
        fiscal_year_id,
        product_ids,
        request=request,
    )
    return success_response(
        data=format_datetime_fields(data, request),
        request=request,
        message="OPENING_BALANCE_MISSING_WAREHOUSE_RECEIPTS_APPLIED",
    )


