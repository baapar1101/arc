"""API افزونه پخش مویرگی و ویزیتوری."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, Path, Query, Request

from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.distribution_plugin_dependency import check_distribution_plugin_active
from app.core.i18n import locale_dependency
from app.core.permissions import require_business_access_dep, require_business_permission_dep
from app.core.responses import ApiError, success_response
from adapters.api.v1.schema_models.distribution import (
	AssignmentCreatePayload,
	ReturnRequestCreatePayload,
	ReturnResolvePayload,
	RouteCreatePayload,
	RouteStopPayload,
	RouteUpdatePayload,
	TerritoryCreatePayload,
	TerritoryUpdatePayload,
	VisitCancelPayload,
	VisitCompletePayload,
	VisitHeartbeatPayload,
	VisitStartPayload,
	DistributionSettingsPayload,
	VanCreatePayload,
	VanLotApprovalPayload,
	VanLotRemediationPayload,
	VanLoadPayload,
	VanUnloadPayload,
	VanUpdatePayload,
	PersonLocationPayload,
	OfflineSyncPayload,
	SalesTargetPayload,
	SettlementUpsertPayload,
	SettlementConfirmPayload,
	CustomerProfilePayload,
	AssortmentPayload,
	SetupWizardPayload,
	NewOutletPayload,
	UserPreferencePayload,
	DailyPlanPublishPayload,
)
from app.core.business_calendar import business_today
from app.services import distribution_service as dist_svc
from app.services import distribution_phase3_service as dist_p3
from app.services import distribution_van_reconciliation as van_reconciliation
from app.services import distribution_phase4_service as dist_p4
from sqlalchemy.orm import Session

router = APIRouter(prefix="/distribution", tags=["distribution"])


def _parse_iso_date(value: Optional[str], field_name: str) -> Optional[date]:
	if value is None or str(value).strip() == "":
		return None
	try:
		return date.fromisoformat(str(value).strip()[:10])
	except ValueError:
		raise ApiError("VALIDATION_ERROR", f"Invalid {field_name}; use YYYY-MM-DD", http_status=400) from None


def _ensure_plugin(db: Session, business_id: int) -> None:
	if not check_distribution_plugin_active(db, business_id):
		raise ApiError(
			"DISTRIBUTION_PLUGIN_NOT_ACTIVE",
			"Distribution add-on is not active.",
			http_status=403,
			details={"plugin_code": "distribution"},
		)


def require_distribution_operate_dep(
	ctx: AuthContext = Depends(get_current_user),
) -> None:
	"""عملیات میدانی: operate یا manage."""
	if ctx.has_business_permission("distribution", "operate") or ctx.has_business_permission("distribution", "manage"):
		return
	raise ApiError("FORBIDDEN", "distribution.operate or distribution.manage required", http_status=403)


def require_distribution_settle_dep(
	ctx: AuthContext = Depends(get_current_user),
) -> None:
	"""تأیید تسویه: settle یا manage."""
	if (
		ctx.has_business_permission("distribution", "settle")
		or ctx.has_business_permission("distribution", "manage")
	):
		return
	raise ApiError("FORBIDDEN", "distribution.settle or distribution.manage required", http_status=403)


def require_distribution_approve_returns_dep(
	ctx: AuthContext = Depends(get_current_user),
) -> None:
	"""تأیید مرجوعی: approve_returns یا manage."""
	if (
		ctx.has_business_permission("distribution", "approve_returns")
		or ctx.has_business_permission("distribution", "manage")
	):
		return
	raise ApiError("FORBIDDEN", "distribution.approve_returns or distribution.manage required", http_status=403)


@router.get(
	"/business/{business_id}/summary",
	summary="خلاصه افزونه توزیع",
	description="ابزار MCP: `get_distribution_summary`.",
)
def get_summary(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.get_summary(db, business_id, ctx)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/territories",
	summary="فهرست قلمروهای توزیع",
	description="ابزار MCP: `list_distribution_territories`.",
)
def list_territories(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response({"items": dist_svc.list_territories(db, business_id, ctx)}, request)


@router.post(
	"/business/{business_id}/territories",
	summary="ایجاد قلمرو توزیع",
	description="ابزار MCP: `create_distribution_territory` (نیازمند تأیید).",
)
def create_territory(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: TerritoryCreatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.create_territory(db, business_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.put(
	"/business/{business_id}/territories/{territory_id}",
	summary="ویرایش قلمرو توزیع",
	description="ابزار MCP: `update_distribution_territory` (نیازمند تأیید).",
)
def update_territory(
	request: Request,
	business_id: int = Path(..., gt=0),
	territory_id: int = Path(..., gt=0),
	body: TerritoryUpdatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.update_territory(db, business_id, territory_id, body.model_dump(exclude_unset=True))
	return success_response(data, request)


@router.delete(
	"/business/{business_id}/territories/{territory_id}",
	summary="حذف قلمرو توزیع",
	description="ابزار MCP: `delete_distribution_territory` (نیازمند تأیید).",
)
def delete_territory(
	request: Request,
	business_id: int = Path(..., gt=0),
	territory_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.delete_territory(db, business_id, territory_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/routes",
	summary="فهرست مسیرهای توزیع",
	description="ابزار MCP: `list_distribution_routes`.",
)
def list_routes(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response({"items": dist_svc.list_routes(db, business_id, ctx)}, request)


@router.post(
	"/business/{business_id}/routes",
	summary="ایجاد مسیر توزیع",
	description="ابزار MCP: `create_distribution_route` (نیازمند تأیید).",
)
def create_route(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: RouteCreatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.create_route(db, business_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.put(
	"/business/{business_id}/routes/{route_id}",
	summary="ویرایش مسیر توزیع",
	description="ابزار MCP: `update_distribution_route` (نیازمند تأیید).",
)
def update_route(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: int = Path(..., gt=0),
	body: RouteUpdatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.update_route(db, business_id, route_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.delete(
	"/business/{business_id}/routes/{route_id}",
	summary="حذف مسیر توزیع",
	description="ابزار MCP: `delete_distribution_route` (نیازمند تأیید).",
)
def delete_route(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.delete_route(db, business_id, route_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/routes/{route_id}/stops",
	summary="توقف‌های مسیر توزیع",
	description="ابزار MCP: `list_distribution_route_stops`.",
)
def list_stops(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.list_route_stops(db, business_id, route_id, ctx)
	return success_response({"items": data}, request)


@router.post(
	"/business/{business_id}/routes/{route_id}/stops",
	summary="افزودن یا ویرایش توقف مسیر",
	description="ابزار MCP: `upsert_distribution_route_stop` (نیازمند تأیید).",
)
def upsert_stop(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: int = Path(..., gt=0),
	body: RouteStopPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.upsert_route_stop(db, business_id, route_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.delete(
	"/business/{business_id}/routes/{route_id}/stops/{stop_id}",
	summary="حذف توقف مسیر",
	description="ابزار MCP: `delete_distribution_route_stop` (نیازمند تأیید).",
)
def delete_stop(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: int = Path(..., gt=0),
	stop_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.delete_route_stop(db, business_id, route_id, stop_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/assignments",
	summary="تخصیص مسیر به کاربران",
	description="ابزار MCP: `list_distribution_assignments`.",
)
def list_assignments(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: Optional[int] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.list_assignments(db, business_id, route_id, ctx)
	return success_response({"items": data}, request)


@router.post(
	"/business/{business_id}/assignments",
	summary="تخصیص مسیر به کاربر",
	description="ابزار MCP: `create_distribution_assignment` (نیازمند تأیید).",
)
def create_assignment(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: AssignmentCreatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.create_assignment(db, business_id, body.model_dump())
	return success_response(data, request)


@router.delete(
	"/business/{business_id}/assignments/{assignment_id}",
	summary="حذف تخصیص مسیر",
	description="ابزار MCP: `delete_distribution_assignment` (نیازمند تأیید).",
)
def delete_assignment(
	request: Request,
	business_id: int = Path(..., gt=0),
	assignment_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.delete_assignment(db, business_id, assignment_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/daily-plan",
	summary="برنامه ویزیت روزانه",
	description="ابزار MCP: `get_distribution_daily_plan`.",
)
def daily_plan(
	request: Request,
	business_id: int = Path(..., gt=0),
	plan_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
	target_user_id: Optional[int] = Query(None, description="برای سرپرست — ویزیتور دیگر"),
	include_recovery_status: bool = Query(False, description="Return only safe recovery metadata for invalid locked snapshots"),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "No user id", http_status=401)
	can_team = dist_svc._can_see_team_distribution(ctx, business_id)
	can_field = ctx.has_business_permission("distribution", "operate") or ctx.has_business_permission(
		"distribution", "manage"
	)
	if target_user_id is not None:
		if not can_team:
			raise ApiError("FORBIDDEN", "Only managers can load another user's plan", http_status=403)
		dist_svc.assert_user_visible_for_ctx(db, business_id, ctx, int(target_user_id))
		uid = int(target_user_id)
	elif not can_field and not ctx.has_business_permission("distribution", "reports_team"):
		raise ApiError(
			"FORBIDDEN",
			"distribution.operate or distribution.manage or distribution.reports_team required for daily plan",
			http_status=403,
		)
	d = _parse_iso_date(plan_date, "plan_date") if plan_date else business_today(business_id)
	data = dist_svc.get_daily_plan(db, business_id, uid, d, include_recovery_status=include_recovery_status is True)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/team-members",
	summary="اعضای تیم توزیع قابل مشاهده",
	description="ویزیتورها و ناظران در محدوده دسترسی کاربر. ابزار MCP: `list_distribution_team_members`.",
)
def list_team_members(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response({"items": dist_svc.list_team_members(db, business_id, ctx)}, request)


@router.get(
	"/business/{business_id}/me/preferences",
	summary="ترجیح موقعیت کاربر توزیع",
	description="رضایت اشتراک موقعیت زنده کاربر جاری. ابزار MCP: `get_distribution_my_preferences`. برای ثبت از PUT همین مسیر یا ابزار `set_distribution_location_consent`.",
)
def get_my_preferences(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "No user id", http_status=401)
	row = dist_svc.get_user_preference(db, business_id, int(uid))
	if not row:
		return success_response({"user_id": int(uid), "location_consent": False, "location_consent_at": None}, request)
	return success_response(dist_svc.preference_to_dict(row), request)


@router.put(
	"/business/{business_id}/me/preferences",
	summary="رضایت اشتراک موقعیت زنده",
	description="ابزار MCP: `set_distribution_location_consent` (نیازمند تأیید).",
)
def update_my_preferences(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: UserPreferencePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "No user id", http_status=401)
	data = dist_svc.upsert_user_preference(db, business_id, int(uid), body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.post(
	"/business/{business_id}/daily-plan/publish",
	summary="نشر برنامه روزانه توزیع",
	description="ابزار MCP: `publish_distribution_daily_plan` (نیازمند تأیید).",
)
def publish_daily_plan(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: DailyPlanPublishPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	actor = ctx.get_user_id()
	if actor is None:
		raise ApiError("UNAUTHORIZED", "No user id", http_status=401)
	d = _parse_iso_date(body.plan_date, "plan_date") if body.plan_date else business_today(business_id)
	if body.all_assigned:
		data = dist_svc.publish_daily_plans_for_date(
			db, business_id, int(actor), d, locked=body.locked, notes=body.notes, ctx=ctx,
		)
		return success_response(data, request)
	target = int(body.target_user_id) if body.target_user_id else int(actor)
	data = dist_svc.publish_daily_plan(
		db, business_id, int(actor), target, d, locked=body.locked, notes=body.notes, ctx=ctx,
	)
	return success_response(data, request)


@router.delete(
	"/business/{business_id}/daily-plan/publish",
	summary="لغو نشر برنامه روزانه توزیع",
	description="حذف قفل/نشر برنامه روزانه یک ویزیتور. ابزار MCP: `unpublish_distribution_daily_plan` (نیازمند تأیید).",
)
def unpublish_daily_plan(
	request: Request,
	business_id: int = Path(..., gt=0),
	plan_date: Optional[str] = Query(None),
	target_user_id: Optional[int] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	actor = ctx.get_user_id()
	if actor is None:
		raise ApiError("UNAUTHORIZED", "No user id", http_status=401)
	target = int(target_user_id) if target_user_id else int(actor)
	d = _parse_iso_date(plan_date, "plan_date") if plan_date else business_today(business_id)
	dist_svc.unpublish_daily_plan(db, business_id, target, d, ctx=ctx)
	return success_response({"ok": True}, request)


@router.post(
	"/business/{business_id}/visits/start",
	summary="شروع بازدید میدانی",
	description="ابزار MCP: `start_distribution_visit` (نیازمند تأیید).",
)
def start_visit(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: VisitStartPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_svc.start_visit(db, business_id, uid, body.model_dump(exclude_none=True), ctx=ctx)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/visits/{visit_id}/complete",
	summary="تکمیل بازدید میدانی",
	description="ابزار MCP: `complete_distribution_visit` (نیازمند تأیید).",
)
def complete_visit(
	request: Request,
	business_id: int = Path(..., gt=0),
	visit_id: int = Path(..., gt=0),
	body: VisitCompletePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	override = ctx.has_business_permission("distribution", "manage")
	data = dist_svc.complete_visit(
		db, business_id, uid, visit_id, body.model_dump(exclude_none=True), allow_manage_override=override
	)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/visits/{visit_id}/cancel",
	summary="لغو بازدید",
	description="ابزار MCP: `cancel_distribution_visit` (نیازمند تأیید).",
)
def cancel_visit(
	request: Request,
	business_id: int = Path(..., gt=0),
	visit_id: int = Path(..., gt=0),
	body: VisitCancelPayload = Body(default_factory=VisitCancelPayload),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	override = ctx.has_business_permission("distribution", "manage")
	data = dist_svc.cancel_visit(
		db,
		business_id,
		uid,
		visit_id,
		body.reason,
		allow_manage_override=override,
	)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/visits/{visit_id}/heartbeat",
	summary="موقعیت لحظه‌ای بازدید",
	description="ابزار MCP: `update_distribution_visit_location` (نیازمند تأیید).",
)
def visit_heartbeat(
	request: Request,
	business_id: int = Path(..., gt=0),
	visit_id: int = Path(..., gt=0),
	body: VisitHeartbeatPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_svc.heartbeat_visit(db, business_id, uid, visit_id, body.latitude, body.longitude)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/live-location",
	summary="ارسال موقعیت زنده تیم",
	description="ابزار MCP: `report_distribution_live_location` (نیازمند تأیید).",
)
def report_live_location(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: VisitHeartbeatPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	from app.services import distribution_commercial_service as dist_c

	data = dist_c.report_live_location(
		db, business_id, uid, body.latitude, body.longitude, visit_id=body.visit_id,
	)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/visits",
	summary="فهرست بازدیدهای توزیع",
	description="ابزار MCP: `list_distribution_visits`.",
)
def list_visits(
	request: Request,
	business_id: int = Path(..., gt=0),
	from_date: Optional[str] = Query(None),
	to_date: Optional[str] = Query(None),
	limit: int = Query(50, ge=1, le=200),
	skip: int = Query(0, ge=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	fd = _parse_iso_date(from_date, "from_date") if from_date else None
	td = _parse_iso_date(to_date, "to_date") if to_date else None
	items, total = dist_svc.list_visits(db, business_id, ctx, fd, td, limit, skip)
	return success_response({"items": items, "total": total, "skip": skip, "limit": limit}, request)


@router.post(
	"/business/{business_id}/return-requests",
	summary="ثبت درخواست مرجوعی",
	description="ابزار MCP: `create_distribution_return_request` (نیازمند تأیید).",
)
def create_return(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: ReturnRequestCreatePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	payload = body.model_dump()
	payload["lines"] = [ln.model_dump(exclude_none=True) for ln in body.lines]
	data = dist_svc.create_return_request(db, business_id, uid, payload, ctx=ctx)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/return-requests",
	summary="فهرست درخواست‌های مرجوعی",
	description="ابزار MCP: `list_distribution_return_requests`.",
)
def list_returns(
	request: Request,
	business_id: int = Path(..., gt=0),
	status: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.list_return_requests(db, business_id, ctx, status)
	return success_response({"items": data}, request)


@router.post(
	"/business/{business_id}/return-requests/{request_id}/resolve",
	summary="تأیید یا رد مرجوعی",
	description="ابزار MCP: `resolve_distribution_return_request` (نیازمند تأیید).",
)
def resolve_return(
	request: Request,
	business_id: int = Path(..., gt=0),
	request_id: int = Path(..., gt=0),
	body: ReturnResolvePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_approve_returns_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_svc.resolve_return_request(db, business_id, uid, request_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.get(
	"/business/{business_id}/settings",
	summary="تنظیمات عملیات توزیع",
	description="ابزار MCP: `get_distribution_settings`.",
)
def get_distribution_settings(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.settings_for_client(db, business_id, ctx)
	return success_response(data, request)


@router.put(
	"/business/{business_id}/settings",
	summary="ویرایش تنظیمات توزیع",
	description="ابزار MCP: `update_distribution_settings` (نیازمند تأیید).",
)
def put_distribution_settings(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: DistributionSettingsPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_svc.update_distribution_settings(db, business_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.get(
	"/business/{business_id}/reports/dashboard",
	summary="داشبورد گزارش توزیع",
	description="ابزار MCP: `get_distribution_dashboard`.",
)
def distribution_reports_dashboard(
	request: Request,
	business_id: int = Path(..., gt=0),
	from_date: str = Query(..., description="YYYY-MM-DD"),
	to_date: str = Query(..., description="YYYY-MM-DD"),
	target_user_id: Optional[int] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	fd = _parse_iso_date(from_date, "from_date")
	td = _parse_iso_date(to_date, "to_date")
	if fd is None or td is None:
		raise ApiError("VALIDATION_ERROR", "from_date and to_date are required", http_status=400)
	data = dist_svc.get_distribution_reports_dashboard(db, business_id, ctx, fd, td, target_user_id)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/vans",
	summary="فهرست خودروهای توزیع",
	description="ابزار MCP: `list_distribution_vans`.",
)
def list_vans(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response({"items": dist_p3.list_vans(db, business_id, ctx)}, request)


@router.post(
	"/business/{business_id}/vans",
	summary="ثبت خودروی توزیع",
	description="ابزار MCP: `create_distribution_van` (نیازمند تأیید).",
)
def create_van(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: VanCreatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_p3.create_van(db, business_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.put(
	"/business/{business_id}/vans/{van_id}",
	summary="ویرایش خودروی توزیع",
	description="ابزار MCP: `update_distribution_van` (نیازمند تأیید).",
)
def update_van(
	request: Request,
	business_id: int = Path(..., gt=0),
	van_id: int = Path(..., gt=0),
	body: VanUpdatePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_p3.update_van(db, business_id, van_id, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.get(
	"/business/{business_id}/vans/{van_id}/stock",
	summary="موجودی خودرو",
	description="ابزار MCP: `get_distribution_van_stock`.",
)
def van_stock(
	request: Request,
	business_id: int = Path(..., gt=0),
	van_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_p3.get_van_stock(db, business_id, van_id, ctx=ctx), request)



@router.get(
    "/business/{business_id}/vans/{van_id}/legacy-lots",
    summary="فهرست لات‌های قدیمی نیازمند تطبیق",
)
def legacy_van_lots(
    request: Request,
    business_id: int = Path(..., gt=0),
    van_id: int = Path(..., gt=0),
    db: Session = Depends(get_db),
    _: None = Depends(locale_dependency),
    __: None = Depends(require_business_access_dep),
    ___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
    _ensure_plugin(db, business_id)
    return success_response(van_reconciliation.audit_legacy_van_lots(
        db, business_id, van_id, business_today(business_id),
    ), request)


@router.get(
    "/business/{business_id}/vans/{van_id}/legacy-lot-approvals",
    summary="سوابق تأیید مدیر برای لات‌های قدیمی خودرو",
)
def legacy_van_lot_approvals(
    request: Request,
    business_id: int = Path(..., gt=0),
    van_id: int = Path(..., gt=0),
    limit: int = Query(50, ge=1, le=100),
    before_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(locale_dependency),
    __: None = Depends(require_business_access_dep),
    ___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
    return success_response(van_reconciliation.list_legacy_van_lot_approvals(
        db, business_id, van_id, ctx=ctx, limit=limit, before_id=before_id,
    ), request)


@router.get(
    "/business/{business_id}/vans/{van_id}/legacy-lots/{legacy_row_id}/review",
    summary="بررسی مستندات لات قدیمی خودرو",
)
def legacy_van_lot_review(
    request: Request,
    business_id: int = Path(..., gt=0),
    van_id: int = Path(..., gt=0),
    legacy_row_id: int = Path(..., gt=0),
    db: Session = Depends(get_db),
    _: None = Depends(locale_dependency),
    __: None = Depends(require_business_access_dep),
    ___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
    _ensure_plugin(db, business_id)
    data = van_reconciliation.review_legacy_van_lot_evidence(
        db, business_id, van_id, legacy_row_id, business_today(business_id),
    )
    return success_response(data, request)



@router.get(
    "/business/{business_id}/vans/{van_id}/legacy-lot-remediations",
    summary="سوابق اصلاح شناسه لات‌های قدیمی خودرو",
)
def legacy_van_lot_remediations(
    request: Request,
    business_id: int = Path(..., gt=0),
    van_id: int = Path(..., gt=0),
    limit: int = Query(50, ge=1, le=100),
    before_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(locale_dependency),
    __: None = Depends(require_business_access_dep),
    ___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
    return success_response(van_reconciliation.list_legacy_van_lot_remediations(
        db, business_id, van_id, ctx=ctx, limit=limit, before_id=before_id,
    ), request)


@router.post(
    "/business/{business_id}/vans/{van_id}/legacy-lots/{legacy_row_id}/remediate",
    summary="اصلاح اتمیک شناسه لات با تأیید مدیر",
)
def remediate_legacy_van_lot(
    request: Request,
    business_id: int = Path(..., gt=0),
    van_id: int = Path(..., gt=0),
    legacy_row_id: int = Path(..., gt=0),
    body: VanLotRemediationPayload = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(locale_dependency),
    __: None = Depends(require_business_access_dep),
    ___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
    data = van_reconciliation.remediate_legacy_van_lot(
        db, business_id, van_id, legacy_row_id, ctx=ctx, **body.model_dump(),
    )
    return success_response(data, request)


@router.post(
    "/business/{business_id}/vans/{van_id}/legacy-lots/{legacy_row_id}/approve",
    summary="ثبت تأیید مدیر برای بررسی لات قدیمی (بدون تغییر موجودی)",
)
def approve_legacy_van_lot(
    request: Request,
    business_id: int = Path(..., gt=0),
    van_id: int = Path(..., gt=0),
    legacy_row_id: int = Path(..., gt=0),
    body: VanLotApprovalPayload = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    _: None = Depends(locale_dependency),
    __: None = Depends(require_business_access_dep),
    ___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
    data = van_reconciliation.record_legacy_van_lot_approval(
        db, business_id, van_id, legacy_row_id, ctx=ctx, **body.model_dump(),
    )
    return success_response(data, request)


@router.post(
	"/business/{business_id}/vans/{van_id}/load",
	summary="بارگیری خودرو",
	description="ابزار MCP: `load_distribution_van` (نیازمند تأیید).",
)
def load_van(
	request: Request,
	business_id: int = Path(..., gt=0),
	van_id: int = Path(..., gt=0),
	body: VanLoadPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	lines = [ln.model_dump(exclude_none=True) for ln in body.lines]
	data = dist_p3.load_van(db, business_id, uid, van_id, lines, body.source_warehouse_id, ctx=ctx)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/vans/{van_id}/unload",
	summary="تخلیه خودرو",
	description="ابزار MCP: `unload_distribution_van` (نیازمند تأیید).",
)
def unload_van(
	request: Request,
	business_id: int = Path(..., gt=0),
	van_id: int = Path(..., gt=0),
	body: VanUnloadPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	lines = [ln.model_dump(exclude_none=True) for ln in body.lines]
	data = dist_p3.unload_van(db, business_id, uid, van_id, lines, body.dest_warehouse_id, ctx=ctx)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/vans/my-stock",
	summary="موجودی خودروی کاربر جاری",
	description="ابزار MCP: `get_my_distribution_van_stock`.",
)
def my_van_stock(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	van = dist_p3.get_van_for_user(db, business_id, uid)
	if not van:
		return success_response({"van_id": None, "items": []}, request)
	return success_response(dist_p3.get_van_stock(db, business_id, van.id, ctx=ctx), request)


@router.put(
	"/business/{business_id}/persons/{person_id}/location",
	summary="مختصات فروشگاه مشتری",
	description="ابزار MCP: `set_distribution_customer_location` (نیازمند تأیید).",
)
def set_person_location(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: int = Path(..., gt=0),
	body: PersonLocationPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	data = dist_p3.update_person_location(db, business_id, person_id, body.latitude, body.longitude)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/routes/{route_id}/optimize",
	summary="پیش‌نمایش بهینه‌سازی مسیر",
	description="ابزار MCP: `preview_distribution_route_optimization`. ذخیره با `apply_distribution_route_optimization`.",
)
def optimize_route(
	request: Request,
	business_id: int = Path(..., gt=0),
	route_id: int = Path(..., gt=0),
	plan_date: Optional[str] = Query(None),
	start_latitude: Optional[float] = Query(None),
	start_longitude: Optional[float] = Query(None),
	persist: bool = Query(False),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	d = _parse_iso_date(plan_date, "plan_date") if plan_date else business_today(business_id)
	if persist:
		if not dist_svc._can_manage_distribution(ctx, business_id):
			raise ApiError("FORBIDDEN", "ذخیرهٔ بهینه‌سازی مسیر نیاز به distribution.manage دارد.", http_status=403)
		data = dist_p3.apply_route_optimize(db, business_id, route_id, d, start_latitude, start_longitude)
	else:
		data = dist_p3.optimize_route_plan(db, business_id, route_id, d, start_latitude, start_longitude)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/reports/team-map",
	summary="نقشه زنده تیم توزیع",
	description="ابزار MCP: `get_distribution_team_map`.",
)
def team_map(
	request: Request,
	business_id: int = Path(..., gt=0),
	plan_date: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	d = _parse_iso_date(plan_date, "plan_date") if plan_date else None
	data = dist_p3.get_team_map(db, business_id, ctx, d)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/sync-offline",
	summary="همگام‌سازی دسته آفلاین توزیع",
	description="اعمال حداکثر حدود ۵۰ اقدام آفلاین ویزیتور با `client_batch_id`. ابزار MCP: `sync_distribution_offline` (نیازمند تأیید).",
)
def sync_offline(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: OfflineSyncPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_p3.process_offline_sync(
		db,
		business_id,
		uid,
		body.client_batch_id or "",
		body.actions,
		ctx,
	)
	return success_response(data, request)


# ─── فاز ۴: هدف فروش، تسویه، چاپ ─────────────────────────────────────────────


@router.get(
	"/business/{business_id}/targets",
	summary="اهداف فروش توزیع",
	description="ابزار MCP: `list_distribution_targets`.",
)
def list_targets(
	request: Request,
	business_id: int = Path(..., gt=0),
	user_id: Optional[int] = Query(None),
	period_type: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	items = dist_p4.list_sales_targets(db, business_id, ctx, user_id=user_id, period_type=period_type)
	return success_response({"items": items}, request)


@router.post(
	"/business/{business_id}/targets",
	summary="ثبت هدف فروش توزیع",
	description="ابزار MCP: `upsert_distribution_target` (نیازمند تأیید).",
)
def upsert_target(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: SalesTargetPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_p4.upsert_sales_target(db, business_id, uid, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.delete(
	"/business/{business_id}/targets/{target_id}",
	summary="حذف هدف فروش توزیع",
	description="ابزار MCP: `delete_distribution_target` (نیازمند تأیید).",
)
def delete_target(
	request: Request,
	business_id: int = Path(..., gt=0),
	target_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_p4.delete_sales_target(db, business_id, target_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/settlements/preview",
	summary="پیش‌نمایش تسویه توزیع",
	description="ابزار MCP: `preview_distribution_settlement`.",
)
def settlement_preview(
	request: Request,
	business_id: int = Path(..., gt=0),
	settlement_date: Optional[str] = Query(None),
	target_user_id: Optional[int] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = target_user_id or ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	d = _parse_iso_date(settlement_date, "settlement_date") if settlement_date else business_today(business_id)
	data = dist_p4.preview_settlement(db, business_id, ctx, int(uid), d)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/settlements",
	summary="فهرست تسویه‌های توزیع",
	description="ابزار MCP: `list_distribution_settlements`.",
)
def list_settlements(
	request: Request,
	business_id: int = Path(..., gt=0),
	from_date: Optional[str] = Query(None),
	to_date: Optional[str] = Query(None),
	target_user_id: Optional[int] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	fd = _parse_iso_date(from_date, "from_date") if from_date else None
	td = _parse_iso_date(to_date, "to_date") if to_date else None
	items = dist_p4.list_settlements(db, business_id, ctx, from_date=fd, to_date=td, user_id=target_user_id)
	return success_response({"items": items}, request)


@router.post(
	"/business/{business_id}/settlements",
	summary="ثبت تسویه توزیع",
	description="ابزار MCP: `upsert_distribution_settlement` (نیازمند تأیید).",
)
def upsert_settlement(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: SettlementUpsertPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_p4.upsert_settlement(db, business_id, uid, ctx, body.model_dump(exclude_none=True))
	return success_response(data, request)


@router.post(
	"/business/{business_id}/settlements/{settlement_id}/confirm",
	summary="تأیید تسویه توزیع",
	description="ابزار MCP: `confirm_distribution_settlement` (نیازمند تأیید).",
)
def confirm_settlement(
	request: Request,
	business_id: int = Path(..., gt=0),
	settlement_id: int = Path(..., gt=0),
	body: Optional[SettlementConfirmPayload] = Body(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_settle_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	payload = body.model_dump(exclude_none=True) if body else {}
	data = dist_p4.confirm_settlement(db, business_id, uid, ctx, settlement_id, payload)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/persons/{person_id}/invoices",
	summary="فاکتورهای باز مشتری در توزیع",
	description="ابزار MCP: `list_distribution_person_open_invoices`.",
)
def list_person_distribution_invoices(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: int = Path(..., gt=0),
	limit: int = Query(20, ge=1, le=50),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.assert_person_visible_for_ctx(db, business_id, ctx, person_id)
	from app.services.distribution_documents import list_person_open_invoices

	items = list_person_open_invoices(db, business_id, person_id, limit=limit)
	return success_response({"items": items}, request)


@router.get(
	"/business/{business_id}/persons/{person_id}/credit-summary",
	summary="خلاصه اعتبار مشتری توزیع",
	description="ابزار MCP: `get_distribution_person_credit_summary`.",
)
def person_credit_summary(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.assert_person_visible_for_ctx(db, business_id, ctx, person_id)
	data = dist_svc.get_person_credit_summary(db, business_id, person_id)
	return success_response(data, request)


@router.get(
	"/business/{business_id}/daily-plan/pdf",
	summary="PDF برنامه روزانه توزیع",
	description="باینری است؛ در MCP نیست. JSON: `get_distribution_daily_plan`.",
)
def daily_plan_pdf(
	request: Request,
	business_id: int = Path(..., gt=0),
	plan_date: Optional[str] = Query(None),
	target_user_id: Optional[int] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
):
	_ensure_plugin(db, business_id)
	uid = target_user_id or ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	dist_svc.assert_user_visible_for_ctx(db, business_id, ctx, int(uid))
	d = _parse_iso_date(plan_date, "plan_date") if plan_date else business_today(business_id)
	return dist_p4.export_daily_plan_pdf(db, request, business_id, int(uid), d)


@router.get(
	"/business/{business_id}/vans/{van_id}/loading-list/pdf",
	summary="PDF لیست بارگیری خودرو",
	description="باینری است و در MCP ثبت نشده. JSON: `get_distribution_van_stock`.",
)
def van_loading_list_pdf(
	request: Request,
	business_id: int = Path(..., gt=0),
	van_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
):
	_ensure_plugin(db, business_id)
	return dist_p4.export_van_loading_list_pdf(db, request, business_id, van_id, ctx=ctx)


@router.get(
	"/business/{business_id}/settlements/{settlement_id}/pdf",
	summary="PDF تسویه توزیع",
	description="باینری است و در MCP ثبت نشده. JSON: `list_distribution_settlements`.",
)
def settlement_pdf(
	request: Request,
	business_id: int = Path(..., gt=0),
	settlement_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
):
	_ensure_plugin(db, business_id)
	return dist_p4.export_settlement_pdf(db, request, business_id, settlement_id, ctx=ctx)


# ---------------------------------------------------------------------------
# Commercial ops (pre-sell, promo, delivery, load, commission, KPI, assets)
# ---------------------------------------------------------------------------

from adapters.api.v1.schema_models.distribution import (  # noqa: E402
	VisitOrderCreatePayload,
	VisitOrderStatusPayload,
	PromotionUpsertPayload,
	DeliveryTripCreatePayload,
	DeliveryStopCompletePayload,
	LoadPlanCreatePayload,
	LoadPlanConfirmPayload,
	CommissionRulePayload,
	CommissionRunPayload,
	ShelfAuditPayload,
	CustomerAssetPayload,
)
from app.services import distribution_commercial_service as dist_c  # noqa: E402


@router.get(
	"/business/{business_id}/orders",
	summary="سفارش‌های میدانی توزیع",
	description="ابزار MCP: `list_distribution_orders`.",
)
def list_orders(
	request: Request,
	business_id: int = Path(..., gt=0),
	status: Optional[str] = Query(None),
	person_id: Optional[int] = Query(None, gt=0),
	from_date: Optional[str] = Query(None),
	to_date: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	fd = _parse_iso_date(from_date, "from_date") if from_date else None
	td = _parse_iso_date(to_date, "to_date") if to_date else None
	data = dist_c.list_visit_orders(db, business_id, ctx, status=status, from_date=fd, to_date=td, person_id=person_id)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/orders",
	summary="ایجاد سفارش توزیع",
	description="ابزار MCP: `create_distribution_order` (نیازمند تأیید).",
)
def create_order(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: VisitOrderCreatePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	data = dist_c.create_visit_order(db, business_id, int(uid), body.model_dump(exclude_none=True), ctx=ctx)
	return success_response(data, request)


@router.post(
	"/business/{business_id}/orders/{order_id}/confirm",
	summary="تأیید سفارش توزیع",
	description="ابزار MCP: `confirm_distribution_order` (نیازمند تأیید).",
)
def confirm_order(
	request: Request,
	business_id: int = Path(..., gt=0),
	order_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	return success_response(dist_c.confirm_visit_order(db, business_id, int(uid), order_id, ctx=ctx), request)


@router.post(
	"/business/{business_id}/orders/{order_id}/status",
	summary="تغییر وضعیت سفارش توزیع",
	description="ابزار MCP: `update_distribution_order_status` (نیازمند تأیید).",
)
def set_order_status(
	request: Request,
	business_id: int = Path(..., gt=0),
	order_id: int = Path(..., gt=0),
	body: VisitOrderStatusPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	return success_response(
		dist_c.update_order_status(db, business_id, order_id, body.status, actor_user_id=int(uid)),
		request,
	)


@router.get(
	"/business/{business_id}/persons/{person_id}/suggested-order",
	summary="پیشنهاد سفارش مشتری",
	description="ابزار MCP: `get_suggested_distribution_order`.",
)
def suggested_order(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_svc.assert_person_visible_for_ctx(db, business_id, ctx, person_id)
	return success_response(dist_c.suggested_order_for_person(db, business_id, person_id), request)


@router.get(
	"/business/{business_id}/promotions",
	summary="پروموشن‌های توزیع",
	description="ابزار MCP: `list_distribution_promotions`.",
)
def list_promos(
	request: Request,
	business_id: int = Path(..., gt=0),
	all: bool = Query(False),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.list_promotions(db, business_id, active_only=not all), request)


@router.post(
	"/business/{business_id}/promotions",
	summary="ایجاد پروموشن توزیع",
	description="ابزار MCP: `create_distribution_promotion` (نیازمند تأیید).",
)
def create_promo(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: PromotionUpsertPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.upsert_promotion(db, business_id, body.model_dump(exclude_none=True)), request)


@router.put(
	"/business/{business_id}/promotions/{promo_id}",
	summary="ویرایش پروموشن توزیع",
	description="ابزار MCP: `update_distribution_promotion` (نیازمند تأیید).",
)
def update_promo(
	request: Request,
	business_id: int = Path(..., gt=0),
	promo_id: int = Path(..., gt=0),
	body: PromotionUpsertPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(
		dist_c.upsert_promotion(db, business_id, body.model_dump(exclude_none=True), promo_id=promo_id),
		request,
	)


@router.delete(
	"/business/{business_id}/promotions/{promo_id}",
	summary="حذف پروموشن توزیع",
	description="ابزار MCP: `delete_distribution_promotion` (نیازمند تأیید).",
)
def delete_promo(
	request: Request,
	business_id: int = Path(..., gt=0),
	promo_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	dist_c.delete_promotion(db, business_id, promo_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/delivery-trips",
	summary="سفرهای تحویل",
	description="ابزار MCP: `list_distribution_delivery_trips`.",
)
def list_trips(
	request: Request,
	business_id: int = Path(..., gt=0),
	trip_date: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	d = _parse_iso_date(trip_date, "trip_date") if trip_date else None
	return success_response(dist_c.list_delivery_trips(db, business_id, ctx, trip_date=d), request)


@router.post(
	"/business/{business_id}/delivery-trips",
	summary="ایجاد سفر تحویل",
	description="ابزار MCP: `create_distribution_delivery_trip` (نیازمند تأیید).",
)
def create_trip(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: DeliveryTripCreatePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id()
	if uid is None:
		raise ApiError("UNAUTHORIZED", "", http_status=401)
	return success_response(
		dist_c.create_delivery_trip(db, business_id, int(uid), body.model_dump(exclude_none=True), ctx=ctx),
		request,
	)


@router.post(
	"/business/{business_id}/delivery-trips/{trip_id}/start",
	summary="شروع سفر تحویل",
	description="ابزار MCP: `start_distribution_delivery_trip` (نیازمند تأیید).",
)
def start_trip(
	request: Request,
	business_id: int = Path(..., gt=0),
	trip_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	allow_manage = ctx.has_business_permission("distribution", "manage")
	return success_response(
		dist_c.start_delivery_trip(db, business_id, trip_id, int(uid), allow_manage=allow_manage),
		request,
	)


@router.post(
	"/business/{business_id}/delivery-stops/{stop_id}/complete",
	summary="تکمیل توقف تحویل",
	description="ابزار MCP: `complete_distribution_delivery_stop` (نیازمند تأیید).",
)
def complete_stop(
	request: Request,
	business_id: int = Path(..., gt=0),
	stop_id: int = Path(..., gt=0),
	body: DeliveryStopCompletePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	return success_response(
		dist_c.complete_delivery_stop(
			db, business_id, stop_id, int(uid), body.model_dump(exclude_none=True), ctx=ctx
		),
		request,
	)


@router.get(
	"/business/{business_id}/load-plans",
	summary="برنامه‌های بارگیری",
	description="ابزار MCP: `list_distribution_load_plans`.",
)
def list_load_plans(
	request: Request,
	business_id: int = Path(..., gt=0),
	plan_date: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	d = _parse_iso_date(plan_date, "plan_date") if plan_date else None
	return success_response(dist_c.list_load_plans(db, business_id, plan_date=d), request)


@router.post(
	"/business/{business_id}/load-plans",
	summary="ایجاد برنامه بارگیری",
	description="ابزار MCP: `create_distribution_load_plan` (نیازمند تأیید).",
)
def create_load_plan(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: LoadPlanCreatePayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	return success_response(
		dist_c.build_load_plan_from_orders(db, business_id, int(uid), body.model_dump(exclude_none=True)),
		request,
	)


@router.post(
	"/business/{business_id}/load-plans/{plan_id}/confirm",
	summary="تأیید برنامه بارگیری",
	description="ابزار MCP: `confirm_distribution_load_plan` (نیازمند تأیید).",
)
def confirm_load_plan(
	request: Request,
	business_id: int = Path(..., gt=0),
	plan_id: int = Path(..., gt=0),
	body: LoadPlanConfirmPayload | None = Body(default=None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	payload = body.model_dump(exclude_none=True) if body is not None else {}
	return success_response(dist_c.confirm_load_plan(db, business_id, plan_id, int(uid), payload), request)


@router.get(
	"/business/{business_id}/visits/{visit_id}/trail",
	summary="مسیر ثبت‌شده بازدید",
	description="ابزار MCP: `get_distribution_visit_trail`.",
)
def visit_trail(
	request: Request,
	business_id: int = Path(..., gt=0),
	visit_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.get_visit_trail(db, business_id, visit_id, ctx=ctx), request)


@router.get(
	"/business/{business_id}/users/{user_id}/day-trail",
	summary="مسیر روزانه ویزیتور",
	description="ابزار MCP: `get_distribution_user_day_trail`.",
)
def user_day_trail(
	request: Request,
	business_id: int = Path(..., gt=0),
	user_id: int = Path(..., gt=0),
	day: Optional[str] = Query(None),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	if not dist_svc._can_see_team_distribution(ctx, business_id):
		raise ApiError("FORBIDDEN", "Day trail requires manage or reports_team", http_status=403)
	dist_svc.assert_user_visible_for_ctx(db, business_id, ctx, int(user_id))
	d = _parse_iso_date(day, "day") if day else business_today(business_id)
	return success_response(dist_c.get_user_day_trail(db, business_id, user_id, d), request)


@router.get(
	"/business/{business_id}/commission-rules",
	summary="قواعد کمیسیون توزیع",
	description="ابزار MCP: `list_distribution_commission_rules`.",
)
def list_comm_rules(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.list_commission_rules(db, business_id), request)


@router.post(
	"/business/{business_id}/commission-rules",
	summary="تعریف قاعده کمیسیون",
	description="ابزار MCP: `create_distribution_commission_rule` (نیازمند تأیید).",
)
def create_comm_rule(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: CommissionRulePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.upsert_commission_rule(db, business_id, body.model_dump(exclude_none=True)), request)


@router.post(
	"/business/{business_id}/commission-runs",
	summary="محاسبه کمیسیون",
	description="ابزار MCP: `create_distribution_commission_run` (نیازمند تأیید).",
)
def create_comm_run(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: CommissionRunPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	return success_response(
		dist_c.compute_commission_run(db, business_id, int(uid), body.model_dump(exclude_none=True)),
		request,
	)


@router.get(
	"/business/{business_id}/commission-runs",
	summary="اجراهای کمیسیون",
	description="ابزار MCP: `list_distribution_commission_runs`.",
)
def list_comm_runs(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.list_commission_runs(db, business_id), request)


@router.post(
	"/business/{business_id}/shelf-audits",
	summary="ثبت بازرسی قفسه",
	description="ابزار MCP: `create_distribution_shelf_audit` (نیازمند تأیید).",
)
def create_shelf_audit(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: ShelfAuditPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	uid = ctx.get_user_id() or 0
	return success_response(
		dist_c.create_shelf_audit(db, business_id, int(uid), body.model_dump(exclude_none=True), ctx=ctx),
		request,
	)


@router.get(
	"/business/{business_id}/shelf-audits",
	summary="فهرست بازرسی قفسه",
	description="ابزار MCP: `list_distribution_shelf_audits`.",
)
def list_shelf_audits(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: Optional[int] = Query(None, gt=0),
	visit_id: Optional[int] = Query(None, gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(
		dist_c.list_shelf_audits(db, business_id, person_id=person_id, visit_id=visit_id, ctx=ctx),
		request,
	)


@router.get(
	"/business/{business_id}/customer-assets",
	summary="تجهیزات نزد مشتری",
	description="ابزار MCP: `list_distribution_customer_assets`.",
)
def list_assets(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: Optional[int] = Query(None, gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.list_customer_assets(db, business_id, person_id, ctx=ctx), request)


@router.post(
	"/business/{business_id}/customer-assets",
	summary="ثبت تجهیز مشتری",
	description="ابزار MCP: `create_distribution_customer_asset` (نیازمند تأیید).",
)
def create_asset(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: CustomerAssetPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(dist_c.upsert_customer_asset(db, business_id, body.model_dump(exclude_none=True)), request)


@router.put(
	"/business/{business_id}/customer-assets/{asset_id}",
	summary="ویرایش تجهیز مشتری",
	description="ابزار MCP: `update_distribution_customer_asset` (نیازمند تأیید).",
)
def update_asset(
	request: Request,
	business_id: int = Path(..., gt=0),
	asset_id: int = Path(..., gt=0),
	body: CustomerAssetPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	return success_response(
		dist_c.upsert_customer_asset(db, business_id, body.model_dump(exclude_none=True), asset_id=asset_id),
		request,
	)


@router.get(
	"/business/{business_id}/reports/commercial-kpi",
	summary="KPI تجاری توزیع",
	description="در MCP جدا نیست؛ از `get_distribution_scorecard` استفاده شود.",
)
def commercial_kpi(
	request: Request,
	business_id: int = Path(..., gt=0),
	from_date: str = Query(...),
	to_date: str = Query(...),
	target_user_id: Optional[int] = Query(None, gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	fd = _parse_iso_date(from_date, "from_date")
	td = _parse_iso_date(to_date, "to_date")
	assert fd and td
	from app.services.distribution_field_ops_service import visitor_scorecard

	return success_response(visitor_scorecard(db, business_id, ctx, fd, td, target_user_id), request)


@router.get(
	"/business/{business_id}/catalog/reasons",
	summary="کدهای علت ویزیت/مرجوعی",
	description="ابزار MCP: `list_distribution_reason_codes`.",
)
def list_reason_codes(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import reason_catalog

	return success_response(reason_catalog(), request)


@router.get(
	"/business/{business_id}/persons/{person_id}/360",
	summary="نمای ۳۶۰ مشتری توزیع",
	description="ابزار MCP: `get_distribution_customer_360`.",
)
def get_customer_360(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import customer_360

	return success_response(customer_360(db, business_id, person_id, user_id=ctx.get_user_id(), ctx=ctx), request)


@router.get(
	"/business/{business_id}/products/by-barcode",
	summary="جستجوی کالا با بارکد در توزیع",
	description="ابزار MCP: `get_distribution_product_by_barcode`.",
)
def product_by_barcode(
	request: Request,
	business_id: int = Path(..., gt=0),
	barcode: str = Query(..., min_length=1),
	person_id: Optional[int] = Query(None, gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import lookup_product_by_barcode

	return success_response(lookup_product_by_barcode(db, business_id, barcode, person_id=person_id), request)


@router.get(
	"/business/{business_id}/offline-pack",
	summary="بسته داده آفلاین توزیع",
	description="ابزار MCP: `get_distribution_offline_pack`.",
)
def get_offline_pack(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "operate")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import build_offline_pack

	return success_response(build_offline_pack(db, business_id, ctx), request)


@router.post(
	"/business/{business_id}/setup-wizard",
	summary="راه‌اندازی افزونه توزیع",
	description="ابزار MCP: `run_distribution_setup_wizard` (نیازمند تأیید).",
)
def run_setup_wizard_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: SetupWizardPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import run_setup_wizard

	uid = ctx.get_user_id() or 0
	return success_response(run_setup_wizard(db, business_id, int(uid), body.model_dump(exclude_none=True)), request)


@router.post(
	"/business/{business_id}/outlets",
	summary="ثبت مشتری جدید در مسیر توزیع",
	description="ابزار MCP: `onboard_distribution_outlet` (نیازمند تأیید).",
)
def onboard_outlet_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: NewOutletPayload = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_distribution_operate_dep),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import onboard_new_outlet

	uid = ctx.get_user_id() or 0
	return success_response(onboard_new_outlet(db, business_id, int(uid), body.model_dump(exclude_none=True)), request)


@router.get(
	"/business/{business_id}/customer-profiles",
	summary="پروفایل‌های مشتری توزیع",
	description="ابزار MCP: `list_distribution_customer_profiles`.",
)
def list_profiles_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: Optional[int] = Query(None, gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import list_customer_profiles

	return success_response({"items": list_customer_profiles(db, business_id, person_id=person_id, ctx=ctx)}, request)


@router.put(
	"/business/{business_id}/persons/{person_id}/profile",
	summary="ویرایش پروفایل مشتری توزیع",
	description="ابزار MCP: `upsert_distribution_customer_profile` (نیازمند تأیید).",
)
def upsert_profile_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	person_id: int = Path(..., gt=0),
	body: CustomerProfilePayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import upsert_customer_profile

	return success_response(upsert_customer_profile(db, business_id, person_id, body.model_dump(exclude_none=True)), request)


@router.get(
	"/business/{business_id}/assortments",
	summary="ترکیب کالای فروشگاه",
	description="ابزار MCP: `list_distribution_assortments`.",
)
def list_assortments_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import list_assortments

	return success_response({"items": list_assortments(db, business_id)}, request)


@router.post(
	"/business/{business_id}/assortments",
	summary="ایجاد ترکیب کالا",
	description="ابزار MCP: `create_distribution_assortment` (نیازمند تأیید).",
)
def create_assortment_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	body: AssortmentPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import upsert_assortment

	return success_response(upsert_assortment(db, business_id, body.model_dump(exclude_none=True)), request)


@router.put(
	"/business/{business_id}/assortments/{assortment_id}",
	summary="ویرایش ترکیب کالا",
	description="ابزار MCP: `update_distribution_assortment` (نیازمند تأیید).",
)
def update_assortment_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	assortment_id: int = Path(..., gt=0),
	body: AssortmentPayload = Body(...),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import upsert_assortment

	return success_response(upsert_assortment(db, business_id, body.model_dump(exclude_none=True), assortment_id), request)


@router.delete(
	"/business/{business_id}/assortments/{assortment_id}",
	summary="حذف ترکیب کالا",
	description="ابزار MCP: `delete_distribution_assortment` (نیازمند تأیید).",
)
def delete_assortment_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	assortment_id: int = Path(..., gt=0),
	db: Session = Depends(get_db),
	_ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "manage")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	from app.services.distribution_field_ops_service import delete_assortment

	delete_assortment(db, business_id, assortment_id)
	return success_response({"ok": True}, request)


@router.get(
	"/business/{business_id}/reports/scorecard",
	summary="امتیاز عملکرد ویزیتور",
	description="ابزار MCP: `get_distribution_scorecard`.",
)
def scorecard_api(
	request: Request,
	business_id: int = Path(..., gt=0),
	from_date: str = Query(...),
	to_date: str = Query(...),
	target_user_id: Optional[int] = Query(None, gt=0),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
	_: None = Depends(locale_dependency),
	__: None = Depends(require_business_access_dep),
	___: None = Depends(require_business_permission_dep("distribution", "view")),
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	fd = _parse_iso_date(from_date, "from_date")
	td = _parse_iso_date(to_date, "to_date")
	assert fd and td
	from app.services.distribution_field_ops_service import visitor_scorecard

	return success_response(visitor_scorecard(db, business_id, ctx, fd, td, target_user_id), request)
