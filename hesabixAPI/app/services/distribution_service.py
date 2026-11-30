"""منطق افزونه پخش مویرگی و ویزیتوری."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import false as sql_false
from sqlalchemy import and_, func, or_, text, true
from sqlalchemy.orm import Session, joinedload

from adapters.db.models.distribution import (
	DistributionBusinessSettings,
	DistributionCustomerProfile,
	DistributionDailyPlanLock,
	DistributionFieldVisit,
	DistributionReturnRequest,
	DistributionRoute,
	DistributionRouteAssignment,
	DistributionRouteStop,
	DistributionTerritory,
	DistributionUserPreference,
)
from adapters.db.models.document import Document
from adapters.db.models.person import Person
from adapters.db.models.product import Product
from app.core.auth_dependency import AuthContext
from app.core.business_calendar import business_day_utc_bounds, business_today
from app.core.distribution_plugin_dependency import check_distribution_plugin_active
from app.core.responses import ApiError
from app.services.distribution_geo import person_coords


def _ensure_plugin(db: Session, business_id: int) -> None:
	if not check_distribution_plugin_active(db, business_id):
		raise ApiError(
			"DISTRIBUTION_PLUGIN_NOT_ACTIVE",
			"Distribution field sales add-on is not active for this business.",
			http_status=403,
			details={"plugin_code": "distribution", "required_action": "activate_plugin", "marketplace_url": "/marketplace"},
		)


def _can_see_full_distribution_catalog(ctx: AuthContext, business_id: int) -> bool:
	"""کاتالوگ کامل کسب‌وکار: سوپرادمین، مالک، یا distribution.manage — نه ناظر منطقه‌ای."""
	if ctx.is_superadmin():
		return True
	if ctx.db and ctx.is_business_owner(business_id):
		return True
	return bool(ctx.has_business_permission("distribution", "manage"))


def _can_see_team_distribution(ctx: AuthContext, business_id: int) -> bool:
	"""نقشه/گزارش تیم: مدیر یا ناظر منطقه‌ای."""
	if _can_see_full_distribution_catalog(ctx, business_id):
		return True
	return bool(ctx.has_business_permission("distribution", "reports_team"))


def workspace_for_ctx(ctx: AuthContext, business_id: int) -> str:
	if _can_manage_distribution(ctx, business_id):
		return "office"
	if ctx.has_business_permission("distribution", "reports_team"):
		return "supervisor"
	return "field"


def _scope_visit_user_id(ctx: AuthContext, business_id: int) -> Optional[int]:
	"""فیلتر تک‌کاربرهٔ قدیمی. None = بدون محدودیت تک‌آیدی (مدیر). ناظر را محدود به خود می‌کند مگر
	برای تیم ناظر از scoped_user_ids_for_ctx / apply_user_id_scope استفاده کنید."""
	if _can_see_full_distribution_catalog(ctx, business_id):
		return None
	return ctx.get_user_id()


def get_distribution_settings_row(db: Session, business_id: int) -> Optional[DistributionBusinessSettings]:
	return (
		db.query(DistributionBusinessSettings)
		.filter(DistributionBusinessSettings.business_id == business_id)
		.first()
	)


def get_or_create_distribution_settings(db: Session, business_id: int, *, commit: bool = True) -> DistributionBusinessSettings:
	row = get_distribution_settings_row(db, business_id)
	if row:
		return row
	row = DistributionBusinessSettings(
		business_id=business_id,
		shared_routing_catalog=False,
		require_visit_in_daily_plan=False,
		share_live_location=False,
		exclusive_assignments=True,
		exclusive_territories=False,
		exclusive_customer_ownership=True,
		require_location_consent=True,
		lock_published_plans=False,
		require_published_plan=False,
		created_at=datetime.utcnow(),
		updated_at=datetime.utcnow(),
	)
	db.add(row)
	if commit:
		db.commit()
	else:
		db.flush()
	db.refresh(row)
	return row


def settings_for_read(db: Session, business_id: int) -> Dict[str, Any]:
	"""خواندن تنظیمات بدون ایجاد رکورد در دیتابیس. کلید نقشه حذف می‌شود."""
	row = get_distribution_settings_row(db, business_id)
	if not row:
		from app.services.distribution_phase3_service import extend_settings_dict

		d = extend_settings_dict(None)
		return _redact_settings_secrets(d, include_secrets=False)
	return settings_to_dict(row, include_secrets=False)


def settings_to_dict(s: DistributionBusinessSettings, *, include_secrets: bool = False) -> Dict[str, Any]:
	from app.services.distribution_phase3_service import extend_settings_dict

	return _redact_settings_secrets(extend_settings_dict(s), include_secrets=include_secrets)


def _redact_settings_secrets(data: Dict[str, Any], *, include_secrets: bool) -> Dict[str, Any]:
	out = dict(data)
	key = out.get("memaps_api_key")
	out["has_memaps_api_key"] = bool(str(key).strip()) if key else False
	if not include_secrets:
		out["memaps_api_key"] = None
	return out


def settings_for_client(db: Session, business_id: int, ctx: AuthContext) -> Dict[str, Any]:
	"""تنظیمات برای API؛ کلید نقشه فقط برای مدیر برمی‌گردد."""
	row = get_distribution_settings_row(db, business_id)
	include = _can_manage_distribution(ctx, business_id)
	if not row:
		from app.services.distribution_phase3_service import extend_settings_dict

		return _redact_settings_secrets(extend_settings_dict(None), include_secrets=include)
	return settings_to_dict(row, include_secrets=include)


def _use_strict_catalog_for_field_user(db: Session, business_id: int, ctx: AuthContext) -> bool:
	if _can_see_full_distribution_catalog(ctx, business_id):
		return False
	if ctx.has_business_permission("distribution", "reports_team"):
		return False
	s = get_distribution_settings_row(db, business_id)
	return not bool(getattr(s, "shared_routing_catalog", False))


def _can_manage_distribution(ctx: AuthContext, business_id: int) -> bool:
	"""تغییر منابع دیگران: سوپرادمین، مالک کسب‌وکار، یا distribution.manage."""
	if ctx.is_superadmin():
		return True
	if ctx.db and ctx.is_business_owner(business_id):
		return True
	return bool(ctx.has_business_permission("distribution", "manage"))


def _assert_owner_or_access(
	ctx: AuthContext,
	business_id: int,
	owner_user_id: Optional[int],
	*,
	write: bool = False,
	message: str = "Forbidden",
	db: Optional[Session] = None,
) -> None:
	"""مالک منبع، یا برای خواندن کاتالوگ کامل/تیم ناظر، یا برای نوشتن فقط manage."""
	uid = ctx.get_user_id()
	if owner_user_id is not None and uid is not None and int(owner_user_id) == int(uid):
		return
	if write:
		if _can_manage_distribution(ctx, business_id):
			return
		raise ApiError("FORBIDDEN", message, http_status=403)
	if _can_see_full_distribution_catalog(ctx, business_id):
		return
	if ctx.has_business_permission("distribution", "reports_team") and owner_user_id is not None:
		session = db if db is not None else getattr(ctx, "db", None)
		if session is not None and hasattr(session, "query"):
			allowed = scoped_user_ids_for_ctx(session, business_id, ctx)
			if allowed is None or int(owner_user_id) in allowed:
				return
		elif session is None:
			# بدون سشن نمی‌توان قلمرو ناظر را سنجید؛ دسترسی همتا رد می‌شود.
			pass
	raise ApiError("FORBIDDEN", message, http_status=403)


def allowed_person_ids_for_ctx(db: Session, business_id: int, ctx: AuthContext) -> Optional[set]:
	"""None = بدون محدودیت. مجموعه خالی یعنی هیچ مشتری‌ای."""
	user_ids = scoped_user_ids_for_ctx(db, business_id, ctx)
	if user_ids is None:
		return None
	if not user_ids:
		return set()
	ids: set = set()
	assigned = _assigned_route_ids_for_users(db, business_id, user_ids)
	if assigned:
		rows = (
			db.query(DistributionRouteStop.person_id)
			.filter(DistributionRouteStop.route_id.in_(assigned))
			.distinct()
			.all()
		)
		ids.update(int(r[0]) for r in rows if r[0])
	own_visits = (
		db.query(DistributionFieldVisit.person_id)
		.filter(
			DistributionFieldVisit.business_id == business_id,
			DistributionFieldVisit.user_id.in_(user_ids),
		)
		.distinct()
		.all()
	)
	ids.update(int(r[0]) for r in own_visits if r[0])
	return ids


def assert_person_visible_for_ctx(db: Session, business_id: int, ctx: AuthContext, person_id: int) -> None:
	allowed = allowed_person_ids_for_ctx(db, business_id, ctx)
	if allowed is None:
		return
	if int(person_id) not in allowed:
		raise ApiError(
			"FORBIDDEN",
			"این مشتری در مسیر یا برنامهٔ تخصیص‌یافتهٔ شما نیست.",
			http_status=403,
		)


def _assigned_route_ids_for_user(
	db: Session,
	business_id: int,
	user_id: int,
	on_date: Optional[date] = None,
) -> List[int]:
	q = db.query(DistributionRouteAssignment.route_id).filter(
		DistributionRouteAssignment.business_id == business_id,
		DistributionRouteAssignment.user_id == user_id,
	)
	if on_date is not None:
		q = q.filter(
			DistributionRouteAssignment.valid_from <= on_date,
			or_(DistributionRouteAssignment.valid_to.is_(None), DistributionRouteAssignment.valid_to >= on_date),
		)
	rows = q.distinct().all()
	return [int(r[0]) for r in rows]


def _assigned_route_ids_for_users(db: Session, business_id: int, user_ids: set, on_date: Optional[date] = None) -> List[int]:
	if not user_ids:
		return []
	q = db.query(DistributionRouteAssignment.route_id).filter(
		DistributionRouteAssignment.business_id == business_id,
		DistributionRouteAssignment.user_id.in_(user_ids),
	)
	if on_date is not None:
		q = q.filter(
			DistributionRouteAssignment.valid_from <= on_date,
			or_(DistributionRouteAssignment.valid_to.is_(None), DistributionRouteAssignment.valid_to >= on_date),
		)
	rows = q.distinct().all()
	return [int(r[0]) for r in rows]


def date_ranges_overlap(a_from: date, a_to: Optional[date], b_from: date, b_to: Optional[date]) -> bool:
	a_end = a_to or date.max
	b_end = b_to or date.max
	return a_from <= b_end and b_from <= a_end


def merge_date_ranges(
	a_from: date, a_to: Optional[date], b_from: date, b_to: Optional[date]
) -> tuple:
	start = a_from if a_from <= b_from else b_from
	if a_to is None or b_to is None:
		return start, None
	end = a_to if a_to >= b_to else b_to
	return start, end


def _business_has_territory_supervisors(db: Session, business_id: int) -> bool:
	row = (
		db.query(DistributionTerritory.id)
		.filter(
			DistributionTerritory.business_id == business_id,
			DistributionTerritory.supervisor_user_id.isnot(None),
		)
		.first()
	)
	return row is not None


def supervised_territory_ids(db: Session, business_id: int, user_id: int) -> set:
	direct = (
		db.query(DistributionTerritory.id)
		.filter(
			DistributionTerritory.business_id == business_id,
			DistributionTerritory.supervisor_user_id == int(user_id),
		)
		.all()
	)
	ids = {int(r[0]) for r in direct if r[0]}
	if not ids:
		return set()
	for _ in range(20):
		children = (
			db.query(DistributionTerritory.id)
			.filter(
				DistributionTerritory.business_id == business_id,
				DistributionTerritory.parent_id.in_(ids),
			)
			.all()
		)
		added = False
		for (cid,) in children:
			if cid is None:
				continue
			cid_i = int(cid)
			if cid_i not in ids:
				ids.add(cid_i)
				added = True
		if not added:
			break
	return ids


def _supervised_user_ids(db: Session, business_id: int, supervisor_user_id: int) -> set:
	uids = {int(supervisor_user_id)}
	tids = supervised_territory_ids(db, business_id, supervisor_user_id)
	if not tids:
		return uids
	route_ids = (
		db.query(DistributionRoute.id)
		.filter(
			DistributionRoute.business_id == business_id,
			DistributionRoute.territory_id.in_(tids),
		)
		.all()
	)
	rids = [int(r[0]) for r in route_ids if r[0]]
	if not rids:
		return uids
	rows = (
		db.query(DistributionRouteAssignment.user_id)
		.filter(
			DistributionRouteAssignment.business_id == business_id,
			DistributionRouteAssignment.route_id.in_(rids),
		)
		.distinct()
		.all()
	)
	uids.update(int(r[0]) for r in rows if r[0])
	return uids


def scoped_user_ids_for_ctx(db: Session, business_id: int, ctx: AuthContext) -> Optional[set]:
	"""None = بدون محدودیت. مجموعه = فقط همین کاربران (شامل خود کاربر)."""
	if _can_see_full_distribution_catalog(ctx, business_id):
		return None
	uid = ctx.get_user_id()
	if uid is None:
		return set()
	if ctx.has_business_permission("distribution", "reports_team"):
		if not _business_has_territory_supervisors(db, business_id):
			return None
		return _supervised_user_ids(db, business_id, int(uid))
	return {int(uid)}


def apply_user_id_scope(q, user_id_column, db: Session, business_id: int, ctx: AuthContext):
	ids = scoped_user_ids_for_ctx(db, business_id, ctx)
	if ids is None:
		return q
	if not ids:
		return q.filter(sql_false())
	return q.filter(user_id_column.in_(ids))


def assert_user_visible_for_ctx(
	db: Session,
	business_id: int,
	ctx: AuthContext,
	target_user_id: int,
	*,
	write: bool = False,
	message: str = "این ویزیتور در قلمرو نظارتی شما نیست.",
) -> None:
	if write:
		uid = ctx.get_user_id()
		if uid is not None and int(target_user_id) == int(uid):
			return
		if _can_manage_distribution(ctx, business_id):
			return
		raise ApiError("FORBIDDEN", message, http_status=403)
	ids = scoped_user_ids_for_ctx(db, business_id, ctx)
	if ids is None:
		return
	if int(target_user_id) in ids:
		return
	raise ApiError("FORBIDDEN", message, http_status=403)


def allowed_territory_ids_for_ctx(db: Session, business_id: int, ctx: AuthContext) -> Optional[set]:
	if _can_see_full_distribution_catalog(ctx, business_id):
		return None
	uid = ctx.get_user_id()
	if uid is None:
		return set()
	if ctx.has_business_permission("distribution", "reports_team"):
		if not _business_has_territory_supervisors(db, business_id):
			return None
		return supervised_territory_ids(db, business_id, int(uid))
	route_ids = _assigned_route_ids_for_user(db, business_id, int(uid), on_date=business_today(business_id))
	if not route_ids:
		return set()
	tids = (
		db.query(DistributionRoute.territory_id)
		.filter(DistributionRoute.business_id == business_id, DistributionRoute.id.in_(route_ids))
		.distinct()
		.all()
	)
	return {int(x[0]) for x in tids if x[0] is not None}


def get_user_preference(db: Session, business_id: int, user_id: int) -> Optional[DistributionUserPreference]:
	return (
		db.query(DistributionUserPreference)
		.filter(
			DistributionUserPreference.business_id == business_id,
			DistributionUserPreference.user_id == int(user_id),
		)
		.first()
	)


def user_has_location_consent(db: Session, business_id: int, user_id: int) -> bool:
	row = get_user_preference(db, business_id, user_id)
	return bool(row and row.location_consent)


def live_tracking_allowed(db: Session, business_id: int, user_id: int) -> bool:
	settings = get_or_create_distribution_settings(db, business_id)
	if not bool(getattr(settings, "share_live_location", False)):
		return False
	if bool(getattr(settings, "require_location_consent", True)):
		return user_has_location_consent(db, business_id, user_id)
	return True


def upsert_user_preference(
	db: Session,
	business_id: int,
	user_id: int,
	payload: Dict[str, Any],
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	row = get_user_preference(db, business_id, user_id)
	if not row:
		row = DistributionUserPreference(business_id=business_id, user_id=int(user_id))
		db.add(row)
	if "location_consent" in payload:
		consent = bool(payload["location_consent"])
		row.location_consent = consent
		row.location_consent_at = datetime.utcnow() if consent else None
		if not consent:
			from app.services.distribution_commercial_service import clear_live_location_for_user

			clear_live_location_for_user(db, business_id, user_id, commit=False)
	row.updated_at = datetime.utcnow()
	if not row.created_at:
		row.created_at = datetime.utcnow()
	db.commit()
	db.refresh(row)
	return preference_to_dict(row)


def preference_to_dict(row: DistributionUserPreference) -> Dict[str, Any]:
	return {
		"user_id": row.user_id,
		"location_consent": bool(row.location_consent),
		"location_consent_at": row.location_consent_at.isoformat() + "Z" if row.location_consent_at else None,
	}


def get_plan_lock(
	db: Session, business_id: int, user_id: int, plan_date: date
) -> Optional[DistributionDailyPlanLock]:
	return (
		db.query(DistributionDailyPlanLock)
		.filter(
			DistributionDailyPlanLock.business_id == business_id,
			DistributionDailyPlanLock.user_id == int(user_id),
			DistributionDailyPlanLock.plan_date == plan_date,
		)
		.first()
	)


def plan_lock_to_dict(row: Optional[DistributionDailyPlanLock]) -> Dict[str, Any]:
	if not row:
		return {"published": False, "locked": False, "published_at": None, "published_by_user_id": None, "plan_snapshot_status": "not_locked", "requires_republication": False}
	return {
		"published": True,
		"locked": bool(row.is_locked),
		"published_at": row.published_at.isoformat() + "Z" if row.published_at else None,
		"published_by_user_id": row.published_by_user_id,
		"notes": row.notes,
		"plan_snapshot_status": (
			"available" if row.is_locked and isinstance(row.plan_snapshot, dict)
			else "missing" if row.is_locked else "not_locked"
		),
		"requires_republication": bool(row.is_locked and not isinstance(row.plan_snapshot, dict)),
	}


_PLAN_PUBLICATION_ADVISORY_LOCK_NAMESPACE = 174021


def _serialize_distribution_plan_mutation(db: Session, business_id: int) -> None:
	"""Serialize publication and related edits per business until commit/rollback.

	PostgreSQL uses an advisory transaction lock; SQL Server uses an exclusive
	transaction-owned application lock in the current database. Both protect the
	read/check/write sequence from concurrent writes using this helper. SQLite
	is used only for isolated unit tests and has no cross-session lock here.
	"""
	dialect = db.get_bind().dialect.name
	if dialect == "sqlite":
		return
	if dialect == "postgresql":
		db.execute(
			text("SELECT pg_advisory_xact_lock(:namespace, :business_id)"),
			{
				"namespace": _PLAN_PUBLICATION_ADVISORY_LOCK_NAMESPACE,
				"business_id": int(business_id),
			},
		).scalar()
		return
	if dialect == "mssql":
		# SET NOCOUNT keeps the stored-procedure batch to one result set,
		# compatible with the pymssql/pyodbc SQLAlchemy mssql dialects.
		result = db.execute(
			text("""
				SET NOCOUNT ON;
				DECLARE @distribution_lock_result int;
				BEGIN TRY
					EXEC @distribution_lock_result = sys.sp_getapplock
						@Resource = :resource,
						@LockMode = 'Exclusive',
						@LockOwner = 'Transaction',
						@LockTimeout = 10000;
				END TRY
				BEGIN CATCH
					SET NOCOUNT OFF;
					THROW;
				END CATCH;
				-- NOCOUNT is connection-scoped. Leaving it ON makes pymssql
				-- report rowcount=-1 for subsequent ORM UPDATE statements,
				-- causing SQLAlchemy to raise StaleDataError on valid writes.
				SET NOCOUNT OFF;
				SELECT @distribution_lock_result;
			"""),
			{
				"resource": (
					f"hesabix:distribution:plan-mutation:"
					f"{_PLAN_PUBLICATION_ADVISORY_LOCK_NAMESPACE}:{int(business_id)}"
				),
			},
		).scalar_one()
		if result is None or int(result) < 0:
			raise ApiError(
				"CONFLICT",
				"Unable to obtain the distribution plan transaction lock; retry safely",
				http_status=409,
			)
		return
	# Never silently bypass coordination on an untested production dialect.
	raise ApiError(
		"SERVICE_UNAVAILABLE",
		"Distribution plan transaction lock is unavailable for this database",
		http_status=503,
	)



def _capture_plan_snapshot(
	db: Session, business_id: int, target_user_id: int, plan_date: date,
) -> Dict[str, Any]:
	"""Capture only schedule data, not visit progress or publication metadata."""
	current = get_daily_plan(db, business_id, target_user_id, plan_date)
	if current.get("locked"):
		raise ApiError("CONFLICT", "Existing locked plan must be explicitly unpublished before republishing", http_status=409)
	snapshot = deepcopy({key: current[key] for key in (
		"plan_date", "user_id", "items", "scheduled_count", "carried_over_count",
	)})
	snapshot["business_id"] = int(business_id)
	_validate_locked_plan_snapshot(db, business_id, target_user_id, plan_date, snapshot)
	return snapshot


def _validate_locked_plan_snapshot(
	db: Session, business_id: int, target_user_id: int, plan_date: date, snapshot: Any,
) -> None:
	if not isinstance(snapshot, dict):
		raise ApiError("CONFLICT", "Locked daily plan has no valid immutable snapshot", http_status=409)
	items = snapshot.get("items")
	if (
		type(snapshot.get("business_id")) is not int or snapshot["business_id"] != business_id
		or type(snapshot.get("user_id")) is not int or snapshot["user_id"] != target_user_id
		or snapshot.get("plan_date") != plan_date.isoformat()
		or not isinstance(items, list)
		or any(not isinstance(item, dict) for item in items)
		or any(type(snapshot.get(key)) is not int or snapshot[key] < 0 for key in ("scheduled_count", "carried_over_count"))
		or snapshot["scheduled_count"] + snapshot["carried_over_count"] != len(items)
	):
		raise ApiError("CONFLICT", "Locked daily plan snapshot does not match the requested business, visitor or date", http_status=409)
	_validate_locked_plan_snapshot_tenant_scope(db, business_id, target_user_id, plan_date, items)


def _validate_locked_plan_snapshot_tenant_scope(
	db: Session,
	business_id: int,
	target_user_id: int,
	plan_date: date,
	items: List[Dict[str, Any]],
) -> None:
	"""Fail closed if a persisted day plan references an unscoped customer/stop.

	Only validate stable ownership and assignment IDs. Do not recalculate
	route ordering, customer names, coordinates or carry-over status: a valid
	immutable publication must remain the originally published snapshot.
	"""
	if not items:
		return

	def _positive_id(item: Dict[str, Any], field: str) -> int:
		value = item.get(field)
		# JSON snapshot IDs are integers; disallow bool/str/float coercion.
		if type(value) is not int or value <= 0:
			raise ApiError(
				"CONFLICT",
				"Locked daily plan contains an invalid customer, route or stop identifier",
				http_status=409,
			)
		return value

	by_stop: Dict[int, Tuple[int, int]] = {}
	route_ids = set()
	for item in items:
		if not isinstance(item, dict):
			raise ApiError("CONFLICT", "Invalid locked daily plan item", http_status=409)
		person_id = _positive_id(item, "person_id")
		route_id = _positive_id(item, "route_id")
		stop_id = _positive_id(item, "stop_id")
		# Duplicate stop entries are not valid itinerary items.
		if stop_id in by_stop:
			raise ApiError("CONFLICT", "Locked daily plan contains duplicate stops", http_status=409)
		by_stop[stop_id] = (route_id, person_id)
		route_ids.add(route_id)

	assigned_routes = {
		int(row[0])
		for row in db.query(DistributionRouteAssignment.route_id).filter(
			DistributionRouteAssignment.business_id == business_id,
			DistributionRouteAssignment.user_id == target_user_id,
			DistributionRouteAssignment.valid_from <= plan_date,
			or_(
				DistributionRouteAssignment.valid_to.is_(None),
				DistributionRouteAssignment.valid_to >= plan_date,
			),
		).all()
	}
	if not route_ids.issubset(assigned_routes):
		raise ApiError(
			"CONFLICT", "Locked daily plan contains a route not assigned to this visitor",
			http_status=409,
		)

	# Include business-scoped joins for the route *and* customer. Chunk
	# stop IDs to stay below SQL Server's 2100 query-parameter limit.
	verified: Dict[int, Tuple[int, int]] = {}
	stop_ids = list(by_stop)
	for pos in range(0, len(stop_ids), 750):
		rows = (
			db.query(
				DistributionRouteStop.id,
				DistributionRouteStop.route_id,
				DistributionRouteStop.person_id,
			)
			.join(DistributionRoute, DistributionRoute.id == DistributionRouteStop.route_id)
			.join(Person, Person.id == DistributionRouteStop.person_id)
			.filter(
				DistributionRouteStop.id.in_(stop_ids[pos:pos + 750]),
				DistributionRoute.business_id == business_id,
				Person.business_id == business_id,
			)
			.all()
		)
		verified.update({
			int(stop_id): (int(route_id), int(person_id))
			for stop_id, route_id, person_id in rows
		})
	if verified != by_stop:
		raise ApiError(
			"CONFLICT", "Locked daily plan has a missing or foreign-business customer, route or stop",
			http_status=409,
	)



def _upsert_plan_lock_row(
	db: Session,
	business_id: int,
	actor_user_id: int,
	target_user_id: int,
	plan_date: date,
	*,
	locked: bool = True,
	notes: Optional[str] = None,
) -> DistributionDailyPlanLock:
	row = get_plan_lock(db, business_id, target_user_id, plan_date)
	if row is not None and row.is_locked:
		raise ApiError("CONFLICT", "Existing locked plan must be explicitly unpublished before republishing", http_status=409)
	plan_snapshot = _capture_plan_snapshot(db, business_id, target_user_id, plan_date) if locked else None
	now = datetime.utcnow()
	if not row:
		row = DistributionDailyPlanLock(
			business_id=business_id,
			user_id=int(target_user_id),
			plan_date=plan_date,
			is_locked=bool(locked),
			published_by_user_id=int(actor_user_id),
			published_at=now,
			notes=notes,
			plan_snapshot=plan_snapshot,
			created_at=now,
			updated_at=now,
		)
		db.add(row)
	else:
		row.is_locked = bool(locked)
		row.plan_snapshot = plan_snapshot
		row.published_by_user_id = int(actor_user_id)
		row.published_at = now
		if notes is not None:
			row.notes = notes
		row.updated_at = now
	return row


def publish_daily_plan(
	db: Session,
	business_id: int,
	actor_user_id: int,
	target_user_id: int,
	plan_date: date,
	*,
	locked: bool = False,
	notes: Optional[str] = None,
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	try:
		if ctx is not None:
			assert_user_visible_for_ctx(
				db,
				business_id,
				ctx,
				int(target_user_id),
				write=True,
				message="نشر برنامه این ویزیتور برای شما مجاز نیست.",
			)
		if int(target_user_id) not in assigned_user_ids_for_date(db, business_id, plan_date):
			raise ApiError("VALIDATION_ERROR", "Visitor has no active route assignment for this business/date", http_status=400)
		row = _upsert_plan_lock_row(
			db, business_id, actor_user_id, target_user_id, plan_date, locked=locked, notes=notes,
		)
		db.commit()
	except Exception:
		db.rollback()
		raise
	db.refresh(row)
	return plan_lock_to_dict(row)


def assigned_user_ids_for_date(db: Session, business_id: int, on_date: date) -> set:
	rows = (
		db.query(DistributionRouteAssignment.user_id)
		.join(DistributionRoute, DistributionRoute.id == DistributionRouteAssignment.route_id)
		.filter(
			DistributionRouteAssignment.business_id == business_id,
			DistributionRoute.business_id == business_id,
			DistributionRoute.is_active == true(),  # SQL Server BIT requires equality.
			DistributionRouteAssignment.valid_from <= on_date,
			or_(
				DistributionRouteAssignment.valid_to.is_(None),
				DistributionRouteAssignment.valid_to >= on_date,
			),
		)
		.distinct()
		.all()
	)
	return {int(r[0]) for r in rows if r[0]}


def publish_daily_plans_for_date(
	db: Session,
	business_id: int,
	actor_user_id: int,
	plan_date: date,
	*,
	locked: bool = False,
	notes: Optional[str] = None,
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	"""نشر برنامه برای همهٔ ویزیتورهای تخصیص‌یافته در آن روز (محدود به قلمرو ناظر)."""
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	items: List[Dict[str, Any]] = []
	rows: List[DistributionDailyPlanLock] = []
	try:
		ids = assigned_user_ids_for_date(db, business_id, plan_date)
		if ctx is not None:
			scoped = scoped_user_ids_for_ctx(db, business_id, ctx)
			if scoped is not None:
				ids = {uid for uid in ids if uid in scoped}
		for uid in sorted(ids):
			rows.append(
				_upsert_plan_lock_row(
					db, business_id, actor_user_id, uid, plan_date, locked=locked, notes=notes,
				)
			)
		db.commit()
	except Exception:
		db.rollback()
		raise
	for row in rows:
		db.refresh(row)
		item = plan_lock_to_dict(row)
		item["user_id"] = row.user_id
		items.append(item)
	return {
		"plan_date": plan_date.isoformat(),
		"published_count": len(items),
		"items": items,
	}


def unpublish_daily_plan(
	db: Session,
	business_id: int,
	target_user_id: int,
	plan_date: date,
	ctx: Optional[AuthContext] = None,
) -> None:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	if ctx is not None:
		assert_user_visible_for_ctx(
			db,
			business_id,
			ctx,
			int(target_user_id),
			write=True,
			message="لغو نشر برنامه این ویزیتور برای شما مجاز نیست.",
		)
	row = get_plan_lock(db, business_id, target_user_id, plan_date)
	if not row:
		return
	db.delete(row)
	db.commit()


def assert_route_has_no_locked_plans(
	db: Session,
	business_id: int,
	route_id: int,
	*,
	plan_date: Optional[date] = None,
) -> None:
	"""Block shared-catalog edits affecting any locked visitor plan.

	Locked day views use immutable snapshots. Source route edits remain blocked
	while a publication is locked so the catalog and the published audit trail
	stay aligned until an explicit unpublish.
	"""
	_serialize_distribution_plan_mutation(db, business_id)
	q = (
		db.query(DistributionDailyPlanLock.id)
		.join(
			DistributionRouteAssignment,
			and_(
				DistributionRouteAssignment.business_id == DistributionDailyPlanLock.business_id,
				DistributionRouteAssignment.user_id == DistributionDailyPlanLock.user_id,
				DistributionRouteAssignment.valid_from <= DistributionDailyPlanLock.plan_date,
				or_(
					DistributionRouteAssignment.valid_to.is_(None),
					DistributionRouteAssignment.valid_to >= DistributionDailyPlanLock.plan_date,
				),
			),
		)
		.filter(
			DistributionDailyPlanLock.business_id == business_id,
			DistributionRouteAssignment.route_id == route_id,
			DistributionDailyPlanLock.is_locked == true(),
		)
	)
	if plan_date is not None:
		q = q.filter(DistributionDailyPlanLock.plan_date == plan_date)
	if q.first() is not None:
		raise ApiError(
			"CONFLICT",
			"Route is used by a locked daily plan; unpublish before editing",
			http_status=409,
		)



def assert_assignment_has_no_locked_plans(
	db: Session,
	business_id: int,
	user_id: int,
	valid_from: date,
	valid_to: Optional[date],
) -> None:
	"""Protect an already-published visitor plan from assignment changes."""
	if valid_to is not None and valid_to < valid_from:
		raise ApiError("VALIDATION_ERROR", "valid_to must not precede valid_from", http_status=400)
	_serialize_distribution_plan_mutation(db, business_id)
	q = db.query(DistributionDailyPlanLock.id).filter(
		DistributionDailyPlanLock.business_id == business_id,
		DistributionDailyPlanLock.user_id == user_id,
		DistributionDailyPlanLock.is_locked == true(),
		DistributionDailyPlanLock.plan_date >= valid_from,
	)
	if valid_to is not None:
		q = q.filter(DistributionDailyPlanLock.plan_date <= valid_to)
	if q.first() is not None:
		raise ApiError(
			"CONFLICT",
			"Visitor has a locked daily plan in this assignment period; unpublish first",
			http_status=409,
		)



def assert_customer_schedule_unlocked(db: Session, business_id: int, person_id: int) -> None:
	"""Block schedule/profile edits for customers on a locked visitor plan.

	A visitor's due dates can be derived from the customer profile even
	without editing a route stop, so this guard follows active assignments.
	"""
	_serialize_distribution_plan_mutation(db, business_id)
	q = (
		db.query(DistributionDailyPlanLock.id)
		.join(
			DistributionRouteAssignment,
			and_(
				DistributionRouteAssignment.business_id == DistributionDailyPlanLock.business_id,
				DistributionRouteAssignment.user_id == DistributionDailyPlanLock.user_id,
				DistributionRouteAssignment.valid_from <= DistributionDailyPlanLock.plan_date,
				or_(
					DistributionRouteAssignment.valid_to.is_(None),
					DistributionRouteAssignment.valid_to >= DistributionDailyPlanLock.plan_date,
				),
			),
		)
		.join(DistributionRouteStop, DistributionRouteStop.route_id == DistributionRouteAssignment.route_id)
		.filter(
			DistributionDailyPlanLock.business_id == business_id,
			DistributionDailyPlanLock.is_locked == true(),
			DistributionRouteStop.person_id == person_id,
		)
	)
	if q.first() is not None:
		raise ApiError(
			"CONFLICT",
			"Customer is scheduled on a locked daily plan; unpublish before changing plan inputs",
			http_status=409,
		)



def assert_daily_plan_inputs_unlocked(db: Session, business_id: int) -> None:
	"""Protect business-wide scheduling inputs for existing locked daily plans.

	The carry-over policy and lookback interval control the scheduled/missed
	stops copied into immutable snapshots. Serialize the check with the same
	business-scoped transaction lock used by publishing and route edits.
	"""
	_serialize_distribution_plan_mutation(db, business_id)
	if (
		db.query(DistributionDailyPlanLock.id)
		.filter(
			DistributionDailyPlanLock.business_id == business_id,
			DistributionDailyPlanLock.is_locked == true(),
		)
		.first()
		is not None
	):
		raise ApiError(
			"CONFLICT",
			"Locked daily plans exist; unpublish before changing shared planning inputs",
			http_status=409,
		)



def assert_plan_unlocked_for_route(db: Session, business_id: int, route_id: int, plan_date: date) -> None:
	# Existing lock rows are authoritative even if the setting is later changed.
	assert_route_has_no_locked_plans(db, business_id, route_id, plan_date=plan_date)


def _validate_document_for_business(db: Session, business_id: int, document_id: int, person_id: Optional[int] = None) -> None:
	doc = db.query(Document).filter(Document.id == document_id, Document.business_id == business_id).first()
	if not doc:
		raise ApiError("VALIDATION_ERROR", "document_id not found in this business", http_status=400)
	if person_id is not None:
		ex = doc.extra_info or {}
		doc_person = ex.get("person_id")
		if doc_person is not None and int(doc_person) != int(person_id):
			raise ApiError("VALIDATION_ERROR", "document does not belong to this person", http_status=400)


def _validate_return_lines(db: Session, business_id: int, lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	out: List[Dict[str, Any]] = []
	for i, ln in enumerate(lines):
		if not isinstance(ln, dict):
			raise ApiError("VALIDATION_ERROR", f"lines[{i}] must be object", http_status=400)
		pid = int(ln.get("product_id") or 0)
		if pid <= 0:
			raise ApiError("VALIDATION_ERROR", f"lines[{i}].product_id required", http_status=400)
		product = db.query(Product).filter(Product.id == pid, Product.business_id == business_id).first()
		if not product:
			raise ApiError("NOT_FOUND", f"Product {pid} not found", http_status=404)
		try:
			qty = float(ln.get("quantity") or 0)
		except (TypeError, ValueError):
			raise ApiError("VALIDATION_ERROR", f"lines[{i}].quantity invalid", http_status=400) from None
		if qty <= 0:
			raise ApiError("VALIDATION_ERROR", f"lines[{i}].quantity must be positive", http_status=400)
		out.append(
			{
				"product_id": pid,
				"product_name": getattr(product, "name", None) or getattr(product, "title", None),
				"quantity": qty,
				"reason": (str(ln.get("reason")).strip() if ln.get("reason") else None),
				"reason_code": (str(ln.get("reason_code")).strip().lower() if ln.get("reason_code") else None),
				"unit": (str(ln.get("unit")).strip() if ln.get("unit") else None),
			}
		)
	return out


def _cap_return_lines_against_source(
	db: Session,
	business_id: int,
	source_document_id: int,
	lines: List[Dict[str, Any]],
) -> None:
	"""اگر خط مرجوعی از مقدار فروخته‌شده در فاکتور منبع بیشتر باشد، خطا بده."""
	from adapters.db.models.document_line import DocumentLine

	sold: Dict[int, float] = {}
	for dl in (
		db.query(DocumentLine)
		.filter(DocumentLine.document_id == source_document_id, DocumentLine.product_id.isnot(None))
		.all()
	):
		pid = int(dl.product_id)
		sold[pid] = sold.get(pid, 0.0) + float(dl.quantity or 0)
	if not sold:
		return
	for i, ln in enumerate(lines):
		pid = int(ln["product_id"])
		qty = float(ln["quantity"])
		max_qty = sold.get(pid)
		if max_qty is None:
			raise ApiError(
				"VALIDATION_ERROR",
				f"lines[{i}]: product {pid} not on source invoice",
				http_status=400,
			)
		if qty > max_qty + 1e-9:
			raise ApiError(
				"VALIDATION_ERROR",
				f"lines[{i}]: quantity {qty} exceeds sold {max_qty} on source invoice",
				http_status=400,
			)


def _ensure_route_allowed_for_strict(db: Session, business_id: int, ctx: AuthContext, route_id: int) -> None:
	if not _use_strict_catalog_for_field_user(db, business_id, ctx):
		return
	uid = ctx.get_user_id()
	if uid is None:
		return
	if route_id not in _assigned_route_ids_for_user(db, business_id, uid, on_date=business_today(business_id)):
		raise ApiError("FORBIDDEN", "مسیر به شما تخصیص داده نشده است.", http_status=403)



def territory_to_dict(t: DistributionTerritory, db: Optional[Session] = None) -> Dict[str, Any]:
	supervisor_name = None
	if db is not None and getattr(t, "supervisor_user_id", None):
		from app.services.distribution_documents import user_label

		supervisor_name = user_label(db, t.supervisor_user_id)
	return {
		"id": t.id,
		"code": t.code,
		"name": t.name,
		"description": t.description,
		"is_active": t.is_active,
		"parent_id": getattr(t, "parent_id", None),
		"supervisor_user_id": getattr(t, "supervisor_user_id", None),
		"supervisor_name": supervisor_name,
		"created_at": t.created_at.isoformat() if t.created_at else None,
		"updated_at": t.updated_at.isoformat() if t.updated_at else None,
	}


def _coerce_optional_int(value: Any) -> Optional[int]:
	if value is None or value == "":
		return None
	try:
		n = int(value)
	except (TypeError, ValueError):
		return None
	return n if n > 0 else None


def _assert_territory_parent_ok(db: Session, business_id: int, territory_id: Optional[int], parent_id: int) -> None:
	if territory_id is not None and int(parent_id) == int(territory_id):
		raise ApiError("VALIDATION_ERROR", "قلمرو نمی‌تواند والد خودش باشد.", http_status=400)
	parent = (
		db.query(DistributionTerritory)
		.filter(DistributionTerritory.id == int(parent_id), DistributionTerritory.business_id == business_id)
		.first()
	)
	if not parent:
		raise ApiError("VALIDATION_ERROR", "قلمرو والد نامعتبر است.", http_status=400)
	walk = parent
	seen = {int(parent_id)}
	for _ in range(20):
		pid = getattr(walk, "parent_id", None)
		if pid is None:
			return
		if territory_id is not None and int(pid) == int(territory_id):
			raise ApiError("VALIDATION_ERROR", "سلسله‌مراتب قلمرو حلقه تشکیل می‌دهد.", http_status=400)
		if int(pid) in seen:
			raise ApiError("VALIDATION_ERROR", "سلسله‌مراتب قلمرو حلقه تشکیل می‌دهد.", http_status=400)
		seen.add(int(pid))
		walk = (
			db.query(DistributionTerritory)
			.filter(DistributionTerritory.id == int(pid), DistributionTerritory.business_id == business_id)
			.first()
		)
		if not walk:
			return


def route_to_dict(r: DistributionRoute, territory_name: Optional[str] = None) -> Dict[str, Any]:
	return {
		"id": r.id,
		"code": r.code,
		"name": r.name,
		"description": r.description,
		"is_active": r.is_active,
		"territory_id": r.territory_id,
		"territory_name": territory_name,
		"created_at": r.created_at.isoformat() if r.created_at else None,
		"updated_at": r.updated_at.isoformat() if r.updated_at else None,
	}


def _visible_deal_id(db: Session, business_id: int, user_id: int, deal_id: Optional[int]) -> Optional[int]:
	"""شناسه فرصت را فقط وقتی برگردان که بیننده همان رکورد را ببیند."""
	if not deal_id:
		return None
	from adapters.db.models.crm import Deal
	from app.services.crm_enterprise_service import acl_actor, assert_can_view_record

	deal = db.query(Deal).filter(Deal.id == int(deal_id), Deal.business_id == business_id).first()
	if deal is None:
		return None
	try:
		assert_can_view_record(db, business_id, acl_actor(db, int(user_id)), "deal", deal, write=False)
	except ApiError:
		return None
	return int(deal.id)


def visit_to_dict(
	v: DistributionFieldVisit,
	person_name: Optional[str] = None,
	*,
	db: Optional[Session] = None,
	viewer_user_id: Optional[int] = None,
) -> Dict[str, Any]:
	def _num(val: Any) -> Any:
		if val is None:
			return None
		try:
			return float(val)
		except Exception:
			return val

	return {
		"id": v.id,
		"person_id": v.person_id,
		"person_name": person_name,
		"user_id": v.user_id,
		"route_id": v.route_id,
		"route_stop_id": v.route_stop_id,
		"status": v.status,
		"started_at": v.started_at.isoformat() if v.started_at else None,
		"ended_at": v.ended_at.isoformat() if v.ended_at else None,
		"outcome": v.outcome,
		"no_order_reason": v.no_order_reason,
		"document_id": v.document_id,
		"deal_id": (
			_visible_deal_id(db, int(v.business_id), int(viewer_user_id), v.deal_id)
			if db is not None and viewer_user_id is not None
			else v.deal_id
		),
		"crm_activity_id": v.crm_activity_id,
		"notes": v.notes,
		"extra_info": v.extra_info,
		"start_latitude": _num(getattr(v, "start_latitude", None)),
		"start_longitude": _num(getattr(v, "start_longitude", None)),
		"end_latitude": _num(getattr(v, "end_latitude", None)),
		"end_longitude": _num(getattr(v, "end_longitude", None)),
		"checklist_answers": getattr(v, "checklist_answers", None),
		"shelf_photo_file_id": getattr(v, "shelf_photo_file_id", None),
		"supervisor_user_id": getattr(v, "supervisor_user_id", None),
		"no_order_reason_code": getattr(v, "no_order_reason_code", None),
		"is_carried_over": bool(getattr(v, "is_carried_over", False)),
		"pod_signature_file_id": getattr(v, "pod_signature_file_id", None),
		"time_in_store_seconds": (
			int((v.ended_at - v.started_at).total_seconds())
			if v.started_at and v.ended_at
			else None
		),
	}


def get_summary(db: Session, business_id: int, ctx: AuthContext) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)

	vq = db.query(DistributionFieldVisit).filter(DistributionFieldVisit.business_id == business_id)
	vq = apply_user_id_scope(vq, DistributionFieldVisit.user_id, db, business_id, ctx)

	today = business_today(business_id)
	start_today = datetime.combine(today, datetime.min.time())
	end_today = datetime.combine(today, datetime.max.time())
	visits_today = vq.filter(
		DistributionFieldVisit.started_at >= start_today,
		DistributionFieldVisit.started_at <= end_today,
	).count()

	completed_today = vq.filter(
		DistributionFieldVisit.started_at >= start_today,
		DistributionFieldVisit.started_at <= end_today,
		DistributionFieldVisit.status == "completed",
	).count()

	prq = db.query(func.count(DistributionReturnRequest.id)).filter(
		DistributionReturnRequest.business_id == business_id,
		DistributionReturnRequest.status == "pending",
	)
	prq = apply_user_id_scope(prq, DistributionReturnRequest.created_by_user_id, db, business_id, ctx)
	pending_returns = prq.scalar()

	strict_cat = _use_strict_catalog_for_field_user(db, business_id, ctx)
	uid_summary = ctx.get_user_id()
	if strict_cat and uid_summary is not None:
		assigned = _assigned_route_ids_for_user(db, business_id, uid_summary, on_date=business_today(business_id))
		if assigned:
			routes_active = (
				db.query(func.count(DistributionRoute.id))
				.filter(
					DistributionRoute.business_id == business_id,
					DistributionRoute.is_active == True,  # noqa: E712
					DistributionRoute.id.in_(assigned),
				)
				.scalar()
			)
		else:
			routes_active = 0
	else:
		routes_active = (
			db.query(func.count(DistributionRoute.id))
			.filter(DistributionRoute.business_id == business_id, DistributionRoute.is_active == True)  # noqa: E712
			.scalar()
		)

	settings_out = settings_for_client(db, business_id, ctx)
	uid_pref = ctx.get_user_id()
	location_consent = False
	if uid_pref is not None:
		location_consent = user_has_location_consent(db, business_id, int(uid_pref))
	return {
		"visits_today": visits_today,
		"completed_visits_today": completed_today,
		"pending_return_requests": int(pending_returns or 0),
		"active_routes": int(routes_active or 0),
		"distribution_settings": settings_out,
		"workspace": workspace_for_ctx(ctx, business_id),
		"location_consent": location_consent,
		"team_scope_restricted": bool(
			ctx.has_business_permission("distribution", "reports_team")
			and not _can_see_full_distribution_catalog(ctx, business_id)
			and _business_has_territory_supervisors(db, business_id)
		),
	}


def list_team_members(db: Session, business_id: int, ctx: AuthContext) -> List[Dict[str, Any]]:
	"""ویزیتورهای قابل مشاهده برای انتخابگر ناظر/مدیر."""
	_ensure_plugin(db, business_id)
	from app.services.distribution_documents import user_label

	ids = scoped_user_ids_for_ctx(db, business_id, ctx)
	if ids is None:
		today = business_today(business_id)
		rows = (
			db.query(DistributionRouteAssignment.user_id)
			.filter(
				DistributionRouteAssignment.business_id == business_id,
				DistributionRouteAssignment.valid_from <= today,
				or_(
					DistributionRouteAssignment.valid_to.is_(None),
					DistributionRouteAssignment.valid_to >= today,
				),
			)
			.distinct()
			.all()
		)
		ids = {int(r[0]) for r in rows if r[0]}
		sup = (
			db.query(DistributionTerritory.supervisor_user_id)
			.filter(
				DistributionTerritory.business_id == business_id,
				DistributionTerritory.supervisor_user_id.isnot(None),
			)
			.distinct()
			.all()
		)
		ids.update(int(r[0]) for r in sup if r[0])
	return [
		{"user_id": uid, "user_name": user_label(db, uid)}
		for uid in sorted(ids)
	]


def list_territories(db: Session, business_id: int, ctx: AuthContext) -> List[Dict[str, Any]]:
	_ensure_plugin(db, business_id)
	q = db.query(DistributionTerritory).filter(DistributionTerritory.business_id == business_id)
	allowed_tids = allowed_territory_ids_for_ctx(db, business_id, ctx)
	if allowed_tids is not None:
		if not allowed_tids:
			return []
		q = q.filter(DistributionTerritory.id.in_(allowed_tids))
	return [territory_to_dict(t, db) for t in q.order_by(DistributionTerritory.code.asc()).all()]


def create_territory(db: Session, business_id: int, payload: Dict[str, Any], *, commit: bool = True) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	code = str(payload.get("code") or "").strip()
	name = str(payload.get("name") or "").strip()
	if not code or not name:
		raise ApiError("VALIDATION_ERROR", "code and name are required", http_status=400)
	exists = (
		db.query(DistributionTerritory)
		.filter(DistributionTerritory.business_id == business_id, DistributionTerritory.code == code)
		.first()
	)
	if exists:
		raise ApiError("DUPLICATE", "Territory code already exists", http_status=400)
	parent_id = _coerce_optional_int(payload.get("parent_id"))
	supervisor_user_id = _coerce_optional_int(payload.get("supervisor_user_id"))
	if parent_id is not None:
		_assert_territory_parent_ok(db, business_id, None, parent_id)
	row = DistributionTerritory(
		business_id=business_id,
		code=code[:50],
		name=name[:255],
		description=(payload.get("description") or None),
		is_active=bool(payload.get("is_active", True)),
		parent_id=parent_id,
		supervisor_user_id=supervisor_user_id,
	)
	db.add(row)
	if commit:
		db.commit()
	else:
		db.flush()
	db.refresh(row)
	return territory_to_dict(row, db)


def update_territory(db: Session, business_id: int, territory_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
	from app.services.sepidar_plugin_service import assert_plugin_entity_editable
	assert_plugin_entity_editable(db,business_id,'distribution_territories',territory_id)
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	row = (
		db.query(DistributionTerritory)
		.filter(DistributionTerritory.id == territory_id, DistributionTerritory.business_id == business_id)
		.first()
	)
	if not row:
		raise ApiError("NOT_FOUND", "Territory not found", http_status=404)
	# Hierarchy changes can alter inherited supervisor and route visibility.
	assert_daily_plan_inputs_unlocked(db, business_id)
	if "name" in payload:
		row.name = str(payload["name"])[:255]
	if "description" in payload:
		row.description = payload.get("description")
	if "is_active" in payload:
		row.is_active = bool(payload["is_active"])
	if "parent_id" in payload:
		parent_id = _coerce_optional_int(payload.get("parent_id"))
		if parent_id is not None:
			_assert_territory_parent_ok(db, business_id, row.id, parent_id)
		row.parent_id = parent_id
	if "supervisor_user_id" in payload:
		row.supervisor_user_id = _coerce_optional_int(payload.get("supervisor_user_id"))
	row.updated_at = datetime.utcnow()
	db.commit()
	db.refresh(row)
	return territory_to_dict(row, db)


def delete_territory(db: Session, business_id: int, territory_id: int) -> None:
	from app.services.sepidar_plugin_service import assert_plugin_entity_editable
	assert_plugin_entity_editable(db,business_id,'distribution_territories',territory_id)
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	row = (
		db.query(DistributionTerritory)
		.filter(DistributionTerritory.id == territory_id, DistributionTerritory.business_id == business_id)
		.first()
	)
	if not row:
		raise ApiError("NOT_FOUND", "Territory not found", http_status=404)
	# Hierarchy changes can alter inherited supervisor and route visibility.
	assert_daily_plan_inputs_unlocked(db, business_id)
	db.query(DistributionRoute).filter(DistributionRoute.business_id == business_id, DistributionRoute.territory_id == territory_id).update({"territory_id": None})
	db.delete(row)
	db.commit()


def list_routes(db: Session, business_id: int, ctx: AuthContext) -> List[Dict[str, Any]]:
	_ensure_plugin(db, business_id)
	q = (
		db.query(DistributionRoute)
		.filter(DistributionRoute.business_id == business_id)
	)
	if _use_strict_catalog_for_field_user(db, business_id, ctx):
		uid = ctx.get_user_id()
		if uid is None:
			return []
		route_ids = _assigned_route_ids_for_user(db, business_id, uid, on_date=business_today(business_id))
		if not route_ids:
			return []
		q = q.filter(DistributionRoute.id.in_(route_ids))
	elif ctx.has_business_permission("distribution", "reports_team"):
		allowed_tids = allowed_territory_ids_for_ctx(db, business_id, ctx)
		if allowed_tids is not None:
			if not allowed_tids:
				return []
			q = q.filter(DistributionRoute.territory_id.in_(allowed_tids))
	rows = q.order_by(DistributionRoute.code.asc()).all()
	# Territory references are single-column foreign keys, and historical
	# rows may point to a territory in another business. Never serialize a
	# foreign territory's name or ID into a local route list.
	territory_ids = {r.territory_id for r in rows if r.territory_id is not None}
	territory_names = dict(
		db.query(DistributionTerritory.id, DistributionTerritory.name)
		.filter(
			DistributionTerritory.business_id == business_id,
			DistributionTerritory.id.in_(territory_ids),
		).all()
	) if territory_ids else {}
	out = []
	for r in rows:
		territory_name = territory_names.get(r.territory_id)
		result = route_to_dict(r, territory_name)
		if r.territory_id is not None and r.territory_id not in territory_names:
			result["territory_id"] = None
		out.append(result)
	return out


def create_route(db: Session, business_id: int, payload: Dict[str, Any], *, commit: bool = True) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	code = str(payload.get("code") or "").strip()
	name = str(payload.get("name") or "").strip()
	if not code or not name:
		raise ApiError("VALIDATION_ERROR", "code and name are required", http_status=400)
	if (
		db.query(DistributionRoute)
		.filter(DistributionRoute.business_id == business_id, DistributionRoute.code == code)
		.first()
	):
		raise ApiError("DUPLICATE", "Route code already exists", http_status=400)
	tid = payload.get("territory_id")
	if tid is not None:
		tid = int(tid)
		check = db.query(DistributionTerritory).filter(DistributionTerritory.id == tid, DistributionTerritory.business_id == business_id).first()
		if not check:
			raise ApiError("VALIDATION_ERROR", "Invalid territory_id", http_status=400)
	row = DistributionRoute(
		business_id=business_id,
		territory_id=tid,
		code=code[:50],
		name=name[:255],
		description=(payload.get("description") or None),
		is_active=bool(payload.get("is_active", True)),
	)
	db.add(row)
	if commit:
		db.commit()
	else:
		db.flush()
	db.refresh(row)
	tname = None
	if row.territory_id:
		tr = db.query(DistributionTerritory).filter(DistributionTerritory.id == row.territory_id).first()
		tname = tr.name if tr else None
	return route_to_dict(row, tname)


def delete_route(db: Session, business_id: int, route_id: int) -> None:
	from app.services.sepidar_plugin_service import assert_plugin_entity_editable
	assert_plugin_entity_editable(db,business_id,'distribution_routes',route_id)
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	row = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not row:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	assert_route_has_no_locked_plans(db, business_id, route_id)
	in_progress = (
		db.query(DistributionFieldVisit.id)
		.filter(
			DistributionFieldVisit.business_id == business_id,
			DistributionFieldVisit.route_id == route_id,
			DistributionFieldVisit.status == "in_progress",
		)
		.first()
	)
	if in_progress:
		raise ApiError("CONFLICT", "Cannot delete route with visits in progress", http_status=409)
	db.delete(row)
	db.commit()


def update_route(db: Session, business_id: int, route_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
	from app.services.sepidar_plugin_service import assert_plugin_entity_editable
	assert_plugin_entity_editable(db,business_id,'distribution_routes',route_id)
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	row = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not row:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	assert_route_has_no_locked_plans(db, business_id, route_id)
	if "name" in payload:
		row.name = str(payload["name"])[:255]
	if "description" in payload:
		row.description = payload.get("description")
	if "is_active" in payload:
		row.is_active = bool(payload["is_active"])
	if "territory_id" in payload:
		tid = payload.get("territory_id")
		if tid is None:
			row.territory_id = None
		else:
			check = db.query(DistributionTerritory).filter(DistributionTerritory.id == int(tid), DistributionTerritory.business_id == business_id).first()
			if not check:
				raise ApiError("VALIDATION_ERROR", "Invalid territory_id", http_status=400)
			row.territory_id = int(tid)
	row.updated_at = datetime.utcnow()
	db.commit()
	db.refresh(row)
	territory = None
	if row.territory_id:
		territory = db.query(DistributionTerritory).filter(
			DistributionTerritory.id == row.territory_id,
			DistributionTerritory.business_id == business_id,
		).first()
	result = route_to_dict(row, territory.name if territory else None)
	if row.territory_id is not None and territory is None:
		# A legacy cross-tenant FK must not appear in the API response.
		# Explicit territory_id=null remains available to repair that FK.
		result["territory_id"] = None
	return result


def list_route_stops(db: Session, business_id: int, route_id: int, ctx: AuthContext) -> List[Dict[str, Any]]:
	_ensure_plugin(db, business_id)
	rt = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not rt:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	_ensure_route_allowed_for_strict(db, business_id, ctx, route_id)
	stops = (
		db.query(DistributionRouteStop)
		.filter(DistributionRouteStop.route_id == route_id)
		.order_by(DistributionRouteStop.sort_order.asc(), DistributionRouteStop.id.asc())
		.all()
	)
	person_ids = [s.person_id for s in stops]
	persons = {}
	if person_ids:
		for p in db.query(Person).filter(Person.id.in_(person_ids), Person.business_id == business_id).all():
			persons[p.id] = (p.alias_name or "").strip() or str(p.id)
	out = []
	for s in stops:
		out.append(
			{
				"id": s.id,
				"person_id": s.person_id,
				"person_name": persons.get(s.person_id),
				"sort_order": s.sort_order,
				"weekday": s.weekday,
				"frequency": getattr(s, "frequency", None) or "weekly",
				"cycle_offset": int(getattr(s, "cycle_offset", 0) or 0),
				"customer_class": getattr(s, "customer_class", None),
				"notes": s.notes,
			}
		)
	return out


def upsert_route_stop(db: Session, business_id: int, route_id: int, payload: Dict[str, Any], *, commit: bool = True) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	rt = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not rt:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	assert_route_has_no_locked_plans(db, business_id, route_id)
	person_id = int(payload.get("person_id") or 0)
	if person_id <= 0:
		raise ApiError("VALIDATION_ERROR", "person_id required", http_status=400)
	person = db.query(Person).filter(Person.id == person_id, Person.business_id == business_id).first()
	if not person:
		raise ApiError("NOT_FOUND", "Person not found in this business", http_status=404)
	stop_id = payload.get("id")
	weekday = payload.get("weekday")
	if weekday is not None and weekday != "":
		weekday = int(weekday)
		if weekday < 0 or weekday > 6:
			raise ApiError("VALIDATION_ERROR", "weekday must be 0-6 or null", http_status=400)
	else:
		weekday = None
	sort_order = int(payload.get("sort_order") or 0)
	frequency = str(payload.get("frequency") or "weekly").strip().lower()
	if frequency not in ("weekly", "biweekly", "monthly"):
		frequency = "weekly"
	cycle_offset = max(0, int(payload.get("cycle_offset") or 0))
	customer_class = str(payload.get("customer_class") or "").strip().upper() or None
	if customer_class and customer_class not in ("A", "B", "C"):
		raise ApiError("VALIDATION_ERROR", "customer_class must be A|B|C", http_status=400)
	if stop_id:
		row = db.query(DistributionRouteStop).filter(DistributionRouteStop.id == int(stop_id), DistributionRouteStop.route_id == route_id).first()
		if not row:
			raise ApiError("NOT_FOUND", "Stop not found", http_status=404)
		row.person_id = person_id
		row.sort_order = sort_order
		row.weekday = weekday
		row.notes = payload.get("notes")
		row.frequency = frequency
		row.cycle_offset = cycle_offset
		row.customer_class = customer_class
		row.updated_at = datetime.utcnow()
	else:
		row = DistributionRouteStop(
			route_id=route_id,
			person_id=person_id,
			sort_order=sort_order,
			weekday=weekday,
			notes=payload.get("notes"),
			frequency=frequency,
			cycle_offset=cycle_offset,
			customer_class=customer_class,
		)
		db.add(row)
	if commit:
		db.commit()
	else:
		db.flush()
	db.refresh(row)
	pname = (person.alias_name or "").strip() or str(person.id)
	return {
		"id": row.id,
		"person_id": row.person_id,
		"person_name": pname,
		"sort_order": row.sort_order,
		"weekday": row.weekday,
		"frequency": getattr(row, "frequency", None) or "weekly",
		"cycle_offset": int(getattr(row, "cycle_offset", 0) or 0),
		"customer_class": getattr(row, "customer_class", None),
		"notes": row.notes,
	}


def delete_route_stop(db: Session, business_id: int, route_id: int, stop_id: int) -> None:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	rt = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not rt:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	assert_route_has_no_locked_plans(db, business_id, route_id)
	row = db.query(DistributionRouteStop).filter(DistributionRouteStop.id == stop_id, DistributionRouteStop.route_id == route_id).first()
	if not row:
		raise ApiError("NOT_FOUND", "Stop not found", http_status=404)
	db.delete(row)
	db.commit()


def list_assignments(db: Session, business_id: int, route_id: Optional[int], ctx: AuthContext) -> List[Dict[str, Any]]:
	_ensure_plugin(db, business_id)
	q = db.query(DistributionRouteAssignment).filter(DistributionRouteAssignment.business_id == business_id)
	if route_id:
		q = q.filter(DistributionRouteAssignment.route_id == route_id)
	if _use_strict_catalog_for_field_user(db, business_id, ctx):
		uid = ctx.get_user_id()
		if uid is None:
			return []
		q = q.filter(DistributionRouteAssignment.user_id == uid)
	else:
		q = apply_user_id_scope(q, DistributionRouteAssignment.user_id, db, business_id, ctx)
	rows = q.order_by(DistributionRouteAssignment.valid_from.desc()).all()
	from app.services.distribution_documents import user_label

	out = []
	for a in rows:
		out.append(
			{
				"id": a.id,
				"route_id": a.route_id,
				"user_id": a.user_id,
				"user_name": user_label(db, a.user_id),
				"valid_from": a.valid_from.isoformat() if a.valid_from else None,
				"valid_to": a.valid_to.isoformat() if a.valid_to else None,
				"created_at": a.created_at.isoformat() if a.created_at else None,
			}
		)
	return out


def _person_ids_on_route(db: Session, route_id: int, *, business_id: Optional[int] = None) -> List[int]:
	q = db.query(DistributionRouteStop.person_id).filter(DistributionRouteStop.route_id == int(route_id))
	if business_id is not None:
		q = q.join(Person, Person.id == DistributionRouteStop.person_id).filter(Person.business_id == business_id)
	rows = q.all()
	return [int(r[0]) for r in rows if r[0]]


def _claim_customer_owner(
	db: Session,
	business_id: int,
	person_id: int,
	user_id: int,
	*,
	transfer: bool = False,
) -> Optional[int]:
	"""مالک را اگر خالی باشد می‌گذارد. با transfer مالک قبلی را هم عوض می‌کند. مالک قبلی یا None برمی‌گردد."""
	row = (
		db.query(DistributionCustomerProfile)
		.filter(
			DistributionCustomerProfile.business_id == business_id,
			DistributionCustomerProfile.person_id == int(person_id),
		)
		.first()
	)
	if not row:
		row = DistributionCustomerProfile(business_id=business_id, person_id=int(person_id), owner_user_id=int(user_id))
		db.add(row)
		return None
	prev = getattr(row, "owner_user_id", None)
	if prev is None or (transfer and int(prev) != int(user_id)):
		row.owner_user_id = int(user_id)
		row.updated_at = datetime.utcnow()
		return int(prev) if prev is not None else None
	return int(prev) if prev is not None else None


def assert_assignment_exclusive(
	db: Session,
	business_id: int,
	route: DistributionRoute,
	user_id: int,
	valid_from: date,
	valid_to: Optional[date],
	*,
	ignore_id: Optional[int] = None,
) -> None:
	settings = get_distribution_settings_row(db, business_id)
	q = db.query(DistributionRouteAssignment).filter(
		DistributionRouteAssignment.business_id == business_id,
		DistributionRouteAssignment.route_id == int(route.id),
	)
	if ignore_id is not None:
		q = q.filter(DistributionRouteAssignment.id != int(ignore_id))
	if bool(getattr(settings, "exclusive_assignments", True)):
		for other in q.all():
			if int(other.user_id) == int(user_id):
				continue
			if date_ranges_overlap(valid_from, valid_to, other.valid_from, other.valid_to):
				raise ApiError(
					"CONFLICT",
					"این مسیر در این بازه به ویزیتور دیگری تخصیص داده شده است.",
					http_status=409,
					details={"assignment_id": other.id, "user_id": other.user_id},
				)
	if bool(getattr(settings, "exclusive_territories", False)) and route.territory_id:
		route_ids = (
			db.query(DistributionRoute.id)
			.filter(
				DistributionRoute.business_id == business_id,
				DistributionRoute.territory_id == int(route.territory_id),
			)
			.all()
		)
		rids = [int(r[0]) for r in route_ids if r[0]]
		others = (
			db.query(DistributionRouteAssignment)
			.filter(
				DistributionRouteAssignment.business_id == business_id,
				DistributionRouteAssignment.route_id.in_(rids),
				DistributionRouteAssignment.user_id != int(user_id),
			)
			.all()
		)
		for other in others:
			if date_ranges_overlap(valid_from, valid_to, other.valid_from, other.valid_to):
				raise ApiError(
					"CONFLICT",
					"این قلمرو در این بازه به ویزیتور دیگری اختصاص دارد.",
					http_status=409,
					details={"assignment_id": other.id, "user_id": other.user_id, "route_id": other.route_id},
				)


def assert_customer_owner_allows_visit(
	db: Session,
	business_id: int,
	user_id: int,
	person_id: int,
	ctx: Optional[AuthContext] = None,
) -> None:
	settings = get_distribution_settings_row(db, business_id)
	if not bool(getattr(settings, "exclusive_customer_ownership", True)):
		return
	prof = (
		db.query(DistributionCustomerProfile)
		.filter(
			DistributionCustomerProfile.business_id == business_id,
			DistributionCustomerProfile.person_id == int(person_id),
		)
		.first()
	)
	owner = getattr(prof, "owner_user_id", None) if prof else None
	if owner is None:
		return
	if int(owner) == int(user_id):
		return
	if ctx is not None and _can_manage_distribution(ctx, business_id):
		return
	if ctx is not None and ctx.has_business_permission("distribution", "reports_team"):
		allowed = scoped_user_ids_for_ctx(db, business_id, ctx)
		if allowed is None or int(owner) in allowed:
			return
	raise ApiError(
		"FORBIDDEN",
		"این مشتری در مالکیت ویزیتور دیگری است.",
		http_status=403,
		details={"owner_user_id": int(owner)},
	)


def create_assignment(db: Session, business_id: int, payload: Dict[str, Any], *, commit: bool = True) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	route_id = int(payload.get("route_id") or 0)
	user_id = int(payload.get("user_id") or 0)
	if route_id <= 0 or user_id <= 0:
		raise ApiError("VALIDATION_ERROR", "route_id and user_id required", http_status=400)
	rt = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not rt:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	vf = payload.get("valid_from")
	if not vf:
		raise ApiError("VALIDATION_ERROR", "valid_from required (YYYY-MM-DD)", http_status=400)
	valid_from = date.fromisoformat(str(vf)[:10])
	valid_to = None
	if payload.get("valid_to"):
		valid_to = date.fromisoformat(str(payload["valid_to"])[:10])
	assert_assignment_has_no_locked_plans(db, business_id, user_id, valid_from, valid_to)
	existing_same = (
		db.query(DistributionRouteAssignment)
		.filter(
			DistributionRouteAssignment.business_id == business_id,
			DistributionRouteAssignment.route_id == route_id,
			DistributionRouteAssignment.user_id == user_id,
		)
		.all()
	)
	merged_row = None
	for other in existing_same:
		if date_ranges_overlap(valid_from, valid_to, other.valid_from, other.valid_to):
			merged_row = other
			break
	if merged_row is not None:
		valid_from, valid_to = merge_date_ranges(
			merged_row.valid_from, merged_row.valid_to, valid_from, valid_to,
		)
		assert_assignment_has_no_locked_plans(db, business_id, user_id, valid_from, valid_to)
		assert_assignment_exclusive(
			db, business_id, rt, user_id, valid_from, valid_to, ignore_id=int(merged_row.id),
		)
		merged_row.valid_from = valid_from
		merged_row.valid_to = valid_to
		row = merged_row
	else:
		assert_assignment_exclusive(db, business_id, rt, user_id, valid_from, valid_to)
		row = DistributionRouteAssignment(
			business_id=business_id,
			route_id=route_id,
			user_id=user_id,
			valid_from=valid_from,
			valid_to=valid_to,
		)
		db.add(row)
	transferred: List[int] = []
	settings = get_distribution_settings_row(db, business_id)
	if bool(getattr(settings, "exclusive_customer_ownership", True)) and bool(
		getattr(settings, "exclusive_assignments", True)
	):
		for pid in _person_ids_on_route(db, route_id, business_id=business_id):
			prev = _claim_customer_owner(db, business_id, pid, user_id, transfer=True)
			if prev is not None and int(prev) != int(user_id):
				transferred.append(int(pid))
	if commit:
		db.commit()
	else:
		db.flush()
	db.refresh(row)
	return {
		"id": row.id,
		"route_id": row.route_id,
		"user_id": row.user_id,
		"valid_from": row.valid_from.isoformat(),
		"valid_to": row.valid_to.isoformat() if row.valid_to else None,
		"merged": merged_row is not None,
		"ownership_transferred_person_ids": transferred,
	}


def delete_assignment(db: Session, business_id: int, assignment_id: int) -> None:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	row = (
		db.query(DistributionRouteAssignment)
		.filter(DistributionRouteAssignment.id == assignment_id, DistributionRouteAssignment.business_id == business_id)
		.first()
	)
	if not row:
		raise ApiError("NOT_FOUND", "Assignment not found", http_status=404)
	assert_assignment_has_no_locked_plans(db, business_id, row.user_id, row.valid_from, row.valid_to)
	db.delete(row)
	db.commit()


def _weekday_matches(plan_date: date, weekday: Optional[int]) -> bool:
	if weekday is None:
		return True
	return int(weekday) == int(plan_date.weekday())


def _summarize_visit_progress(rows: List[Any], items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
	"""Return live statuses for only the customers present in a day plan.

	Rows must be newest-first. Visits never mutate immutable published rows;
	instead, their current execution state is returned in a separate field.
	"""
	allowed: set[int] = set()
	for item in items:
		if not isinstance(item, dict):
			continue
		try:
			allowed.add(int(item["person_id"]))
		except (KeyError, TypeError, ValueError, OverflowError):
			continue
	progress: Dict[str, Dict[str, Any]] = {}
	for row in rows:
		person_id = int(row.person_id)
		if person_id not in allowed:
			continue
		status = str(row.status or "").lower()
		if status not in ("completed", "in_progress"):
			continue
		key = str(person_id)
		if key in progress:
			continue
		progress[key] = {
			"kind": "done" if status == "completed" else "current",
			"visit_id": int(row.id),
		}
	return progress



def _get_plan_visit_progress(
	db: Session,
	business_id: int,
	target_user_id: int,
	plan_date: date,
	items: List[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
	if not items:
		return {}
	start_utc, end_utc = business_day_utc_bounds(business_id, plan_date)
	visits = (
		db.query(DistributionFieldVisit)
		.filter(
			DistributionFieldVisit.business_id == business_id,
			DistributionFieldVisit.user_id == target_user_id,
			DistributionFieldVisit.started_at >= start_utc,
			DistributionFieldVisit.started_at <= end_utc,
			DistributionFieldVisit.status.in_(("completed", "in_progress")),
		)
		.order_by(DistributionFieldVisit.started_at.desc(), DistributionFieldVisit.id.desc())
		.all()
	)
	return _summarize_visit_progress(visits, items)



def get_daily_plan(db: Session, business_id: int, target_user_id: int, plan_date: date, *,
	include_recovery_status: bool = False,
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	publication = get_plan_lock(db, business_id, target_user_id, plan_date)
	if publication is not None and publication.is_locked:
		try:
			_validate_locked_plan_snapshot(db, business_id, target_user_id, plan_date, publication.plan_snapshot)
		except ApiError as exc:
			# Operational callers must fail closed. Only an explicit read-only
			# recovery request may receive a sanitized, non-actionable status.
			if not include_recovery_status or exc.code != "CONFLICT" or exc.status_code != 409:
				raise
			result = {
				"business_id": business_id,
				"user_id": int(target_user_id),
				"plan_date": plan_date.isoformat(),
				"items": [],
				"scheduled_count": 0,
				"carried_over_count": 0,
				"visit_progress": {},
			}
			result.update(plan_lock_to_dict(publication))
			result.pop("notes", None)
			result["plan_snapshot_status"] = (
				"missing" if not isinstance(publication.plan_snapshot, dict) else "invalid"
			)
			result["requires_republication"] = True
			return result
		result = deepcopy(publication.plan_snapshot)
		result.update(plan_lock_to_dict(publication))
		result["plan_snapshot_status"] = "valid"
		result["requires_republication"] = False
		result["visit_progress"] = _get_plan_visit_progress(db, business_id, target_user_id, plan_date, result["items"])
		return result
	assignments = (
		db.query(DistributionRouteAssignment)
		.options(joinedload(DistributionRouteAssignment.route))
		.filter(
			DistributionRouteAssignment.business_id == business_id,
			DistributionRouteAssignment.user_id == target_user_id,
			DistributionRouteAssignment.valid_from <= plan_date,
			or_(DistributionRouteAssignment.valid_to.is_(None), DistributionRouteAssignment.valid_to >= plan_date),
		)
		.all()
	)
	items: List[Dict[str, Any]] = []
	for asn in assignments:
		route = asn.route
		if not route or route.business_id != business_id or not route.is_active:
			continue
		stops = (
			db.query(DistributionRouteStop)
			.filter(DistributionRouteStop.route_id == route.id)
			.order_by(DistributionRouteStop.sort_order.asc())
			.all()
		)
		for s in stops:
			if not _weekday_matches(plan_date, s.weekday):
				continue
			person = db.query(Person).filter(Person.id == s.person_id, Person.business_id == business_id).first()
			# Corrupt cross-business stops cannot become actionable plan entries.
			if person is None:
				continue
			pname = (person.alias_name or "").strip()
			plats = person_coords(person)
			# ترتیب روزمحور از override مسیر (در صورت وجود)
			day_sort = s.sort_order
			overrides = getattr(route, "plan_sort_overrides", None) or {}
			day_map = overrides.get(plan_date.isoformat()) if isinstance(overrides, dict) else None
			if isinstance(day_map, dict) and str(s.id) in day_map:
				try:
					day_sort = int(day_map[str(s.id)])
				except (TypeError, ValueError):
					day_sort = s.sort_order
			mobile = None
			if person is not None:
				for cand in (getattr(person, "mobile", None), getattr(person, "phone", None), getattr(person, "mobile_2", None)):
					if cand and str(cand).strip():
						mobile = str(cand).strip()
						break
			items.append(
				{
					"route_id": route.id,
					"route_code": route.code,
					"route_name": route.name,
					"stop_id": s.id,
					"sort_order": day_sort,
					"catalog_sort_order": s.sort_order,
					"person_id": s.person_id,
					"person_name": pname or str(s.person_id),
					"person_mobile": mobile,
					"weekday": s.weekday,
					"latitude": plats[0],
					"longitude": plats[1],
					"day_optimized": isinstance(day_map, dict) and str(s.id) in day_map,
				}
			)
	items.sort(key=lambda x: (x["route_code"], x["sort_order"], x["person_id"]))
	from app.services.distribution_field_ops_service import enrich_daily_plan

	result = enrich_daily_plan(db, business_id, target_user_id, plan_date, items)
	result.update(plan_lock_to_dict(publication))
	result["plan_snapshot_status"] = "not_locked"
	result["requires_republication"] = False
	result["visit_progress"] = _get_plan_visit_progress(db, business_id, target_user_id, plan_date, result["items"])
	return result


def _active_visit(db: Session, business_id: int, user_id: int) -> Optional[DistributionFieldVisit]:
	return (
		db.query(DistributionFieldVisit)
		.filter(
			DistributionFieldVisit.business_id == business_id,
			DistributionFieldVisit.user_id == user_id,
			DistributionFieldVisit.status == "in_progress",
		)
		.order_by(DistributionFieldVisit.started_at.desc())
		.first()
	)


def assert_visit_matches_daily_plan(
	plan: Dict[str, Any],
	person_id: int,
	*,
	route_id: Optional[int] = None,
	route_stop_id: Optional[int] = None,
) -> None:
	"""Validate the supplied visit attribution against the visitor's day plan.

	For published/required plans, a client must not attach a visit to a route
	or stop belonging to another customer, route or business.
	"""
	items = plan.get("items")
	if not isinstance(items, list):
		raise ApiError("VALIDATION_ERROR", "Daily plan items are invalid", http_status=400)
	def _item_id(item: Dict[str, Any], key: str) -> Optional[int]:
		try:
			value = item.get(key)
			return int(value) if value is not None else None
		except (TypeError, ValueError, OverflowError):
			return None

	matching = [
		item for item in items
		if isinstance(item, dict) and _item_id(item, "person_id") == person_id
	]
	if route_id is not None:
		matching = [item for item in matching if _item_id(item, "route_id") == route_id]
	if route_stop_id is not None:
		matching = [item for item in matching if _item_id(item, "stop_id") == route_stop_id]
	if not matching:
		raise ApiError(
			"VALIDATION_ERROR",
			"Visit person, route and stop must match a single entry in today's plan",
			http_status=400,
		)



def validate_visit_route_attribution(
	db: Session,
	business_id: int,
	person_id: int,
	route_id: Optional[int],
	route_stop_id: Optional[int],
) -> Tuple[Optional[int], Optional[int]]:
	"""Resolve submitted route/stop IDs inside one business and one customer.

	Free-form visits remain possible when neither ID is provided. A stop
	without an explicit route resolves to its owning route; forged references
	to another business or customer never reach the visit record.
	"""
	resolved_route = int(route_id) if route_id is not None else None
	resolved_stop = int(route_stop_id) if route_stop_id is not None else None
	if resolved_route is not None and resolved_route <= 0:
		raise ApiError("VALIDATION_ERROR", "route_id must be positive", http_status=400)
	if resolved_stop is not None and resolved_stop <= 0:
		raise ApiError("VALIDATION_ERROR", "route_stop_id must be positive", http_status=400)
	if resolved_stop is not None:
		stop = db.query(DistributionRouteStop).filter(DistributionRouteStop.id == resolved_stop).first()
		if stop is None or int(stop.person_id) != int(person_id):
			raise ApiError("VALIDATION_ERROR", "Stop does not belong to the supplied customer", http_status=400)
		if resolved_route is not None and int(stop.route_id) != resolved_route:
			raise ApiError("VALIDATION_ERROR", "Route stop does not belong to the supplied route", http_status=400)
		resolved_route = int(stop.route_id)
	if resolved_route is not None:
		route = (
			db.query(DistributionRoute)
			.filter(DistributionRoute.id == resolved_route, DistributionRoute.business_id == business_id, DistributionRoute.is_active == true())
			.first()
		)
		if route is None:
			raise ApiError("VALIDATION_ERROR", "Route does not belong to this business", http_status=400)
	if resolved_route is not None and resolved_stop is None:
		if db.query(DistributionRouteStop.id).filter(
			DistributionRouteStop.route_id == resolved_route,
			DistributionRouteStop.person_id == person_id,
		).first() is None:
			raise ApiError("VALIDATION_ERROR", "Customer is not on the supplied route", http_status=400)
	return resolved_route, resolved_stop



def validate_visit_supervisor_assignment(db: Session, candidate_id: Optional[int], ctx: Optional[AuthContext], business_id: int) -> Optional[int]:
	if candidate_id is None:
		return None
	if ctx is None or not _can_manage_distribution(ctx, business_id):
		raise ApiError("FORBIDDEN", "Setting supervisor_user_id requires distribution.manage", http_status=403)
	candidate = int(candidate_id)
	if candidate <= 0 or db.query(DistributionTerritory.id).filter(
		DistributionTerritory.business_id == business_id,
		DistributionTerritory.supervisor_user_id == candidate,
		DistributionTerritory.is_active == true(),
	).first() is None:
		raise ApiError("VALIDATION_ERROR", "Supervisor must be assigned to an active territory in this business", http_status=400)
	return candidate


def start_visit(
	db: Session,
	business_id: int,
	user_id: int,
	payload: Dict[str, Any],
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	if _active_visit(db, business_id, user_id):
		raise ApiError("CONFLICT", "یک ویزیت باز دارید؛ ابتدا آن را تکمیل کنید.", http_status=409)
	person_id = int(payload.get("person_id") or 0)
	if person_id <= 0:
		raise ApiError("VALIDATION_ERROR", "person_id required", http_status=400)
	person = db.query(Person).filter(Person.id == person_id, Person.business_id == business_id).first()
	if not person:
		raise ApiError("NOT_FOUND", "Person not found", http_status=404)
	if ctx is not None:
		assert_person_visible_for_ctx(db, business_id, ctx, person_id)
	assert_customer_owner_allows_visit(db, business_id, user_id, person_id, ctx=ctx)
	today = business_today(business_id)
	settings_sv = get_distribution_settings_row(db, business_id)
	publication = get_plan_lock(db, business_id, user_id, today)
	supervisor_id = validate_visit_supervisor_assignment(db, payload.get("supervisor_user_id"), ctx, business_id)
	if bool(getattr(settings_sv, "require_published_plan", False)):
		lock = get_plan_lock(db, business_id, user_id, today)
		if not lock:
			raise ApiError(
				"VALIDATION_ERROR",
				"برنامهٔ امروز هنوز به‌صورت رسمی منتشر نشده است.",
				http_status=400,
			)
	route_id, route_stop_id = validate_visit_route_attribution(
		db, business_id, person_id, payload.get("route_id"), payload.get("route_stop_id"),
	)
	validated_plan = None
	if bool(getattr(settings_sv, "require_visit_in_daily_plan", False)) or (
		publication is not None and publication.is_locked
	):
		validated_plan = get_daily_plan(db, business_id, user_id, today)
		assert_visit_matches_daily_plan(validated_plan, person_id, route_id=route_id, route_stop_id=route_stop_id)
	if ctx is not None and route_id:
		_ensure_route_allowed_for_strict(db, business_id, ctx, int(route_id))
	if ctx is not None and _use_strict_catalog_for_field_user(db, business_id, ctx):
		allowed_routes = _assigned_route_ids_for_user(db, business_id, user_id, on_date=today)
		if not allowed_routes:
			raise ApiError("FORBIDDEN", "هیچ مسیری به شما تخصیص داده نشده است.", http_status=403)
		if route_id and int(route_id) not in allowed_routes:
			raise ApiError("FORBIDDEN", "مسیر به شما تخصیص داده نشده است.", http_status=403)
		if not route_id:
			_plan = validated_plan if validated_plan is not None else get_daily_plan(db, business_id, user_id, today)
			plan_person_routes = {int(it["person_id"]): int(it["route_id"]) for it in _plan["items"]}
			if person_id not in plan_person_routes:
				raise ApiError(
					"FORBIDDEN",
					"این مشتری در مسیرهای تخصیص‌یافتهٔ شما برای امروز نیست.",
					http_status=403,
				)
	_lat = payload.get("start_latitude")
	_lng = payload.get("start_longitude")
	_slat = float(_lat) if _lat is not None and str(_lat).strip() != "" else None
	_slng = float(_lng) if _lng is not None and str(_lng).strip() != "" else None
	from app.services.distribution_phase3_service import validate_geofence_on_start

	want_override = bool(payload.get("geofence_override"))
	if want_override:
		can_override = False
		if ctx is not None:
			can_override = _can_see_full_distribution_catalog(ctx, business_id) or ctx.has_business_permission(
				"distribution", "manage"
			)
		if not can_override:
			raise ApiError(
				"FORBIDDEN",
				"geofence_override requires distribution.manage",
				http_status=403,
			)
		override_reason = str(payload.get("geofence_override_reason") or "").strip()
		if len(override_reason) < 3:
			raise ApiError(
				"VALIDATION_ERROR",
				"geofence_override_reason required (min 3 chars)",
				http_status=400,
			)
	geo = validate_geofence_on_start(
		db,
		business_id,
		person_id,
		_slat,
		_slng,
		allow_override=want_override,
	)
	_extra = payload.get("extra_info")
	if _extra is not None and not isinstance(_extra, dict):
		raise ApiError("VALIDATION_ERROR", "extra_info must be an object", http_status=400)
	_extra = dict(_extra) if isinstance(_extra, dict) else {}
	if geo.get("geofence_warning"):
		_extra["geofence_warning"] = geo["geofence_warning"]
	if geo.get("distance_meters") is not None:
		_extra["geofence_distance_meters"] = geo["distance_meters"]
	if want_override:
		_extra["geofence_override"] = True
		_extra["geofence_override_reason"] = str(payload.get("geofence_override_reason") or "").strip()
		_extra["geofence_override_by"] = user_id
	v = DistributionFieldVisit(
		business_id=business_id,
		person_id=person_id,
		user_id=user_id,
		route_id=int(route_id) if route_id else None,
		route_stop_id=int(route_stop_id) if route_stop_id else None,
		status="in_progress",
		started_at=datetime.utcnow(),
		notes=payload.get("notes"),
		start_latitude=_slat,
		start_longitude=_slng,
		extra_info=_extra or None,
		supervisor_user_id=supervisor_id,
		is_carried_over=bool(payload.get("is_carried_over")),
	)
	if v.supervisor_user_id is None and v.route_id:
		rt_sup = db.query(DistributionRoute).filter(DistributionRoute.id == int(v.route_id), DistributionRoute.business_id == business_id).first()
		if rt_sup and rt_sup.territory_id:
			terr = db.query(DistributionTerritory).filter(DistributionTerritory.id == rt_sup.territory_id, DistributionTerritory.business_id == business_id, DistributionTerritory.is_active == true()).first()
			if terr and getattr(terr, "supervisor_user_id", None):
				v.supervisor_user_id = int(terr.supervisor_user_id)
	db.add(v)
	if bool(getattr(settings_sv, "exclusive_customer_ownership", True)) and v.route_id:
		assigned_today = _assigned_route_ids_for_user(db, business_id, user_id, on_date=today)
		if int(v.route_id) in assigned_today:
			_claim_customer_owner(db, business_id, person_id, user_id)
	db.commit()
	db.refresh(v)
	pname = (person.alias_name or "").strip()
	return visit_to_dict(v, pname, db=db, viewer_user_id=user_id)


def heartbeat_visit(
	db: Session,
	business_id: int,
	user_id: int,
	visit_id: int,
	latitude: float,
	longitude: float,
) -> Dict[str, Any]:
	"""به‌روزرسانی موقعیت زندهٔ ویزیت در حال انجام برای نقشه تیم."""
	_ensure_plugin(db, business_id)
	v = (
		db.query(DistributionFieldVisit)
		.filter(
			DistributionFieldVisit.id == visit_id,
			DistributionFieldVisit.business_id == business_id,
		)
		.first()
	)
	if not v:
		raise ApiError("NOT_FOUND", "Visit not found", http_status=404)
	if int(v.user_id) != int(user_id):
		raise ApiError("FORBIDDEN", "Only the assigned visitor can update location", http_status=403)
	if v.status != "in_progress":
		raise ApiError("VALIDATION_ERROR", "Visit is not in progress", http_status=400)
	if not live_tracking_allowed(db, business_id, user_id):
		return {
			"visit_id": v.id,
			"skipped": True,
			"reason": "consent_or_share_disabled",
		}
	_base = dict(v.extra_info or {})
	_base["live_location"] = {
		"latitude": float(latitude),
		"longitude": float(longitude),
		"updated_at": datetime.utcnow().isoformat() + "Z",
	}
	v.extra_info = _base
	v.updated_at = datetime.utcnow()
	try:
		from app.services.distribution_commercial_service import upsert_live_location

		upsert_live_location(db, business_id, user_id, latitude, longitude, visit_id=visit_id, commit=False)
	except Exception:
		pass
	db.commit()
	db.refresh(v)
	return {
		"visit_id": v.id,
		"latitude": float(latitude),
		"longitude": float(longitude),
		"skipped": False,
		"updated_at": _base["live_location"]["updated_at"],
	}


def get_person_credit_summary(db: Session, business_id: int, person_id: int) -> Dict[str, Any]:
	"""خلاصه اعتبار مشتری برای UI میدانی."""
	_ensure_plugin(db, business_id)
	from app.services.credit_service import get_person_credit, get_business_credit_settings
	from app.services.person_service import calculate_person_balance

	person = db.query(Person).filter(Person.id == person_id, Person.business_id == business_id).first()
	if not person:
		raise ApiError("NOT_FOUND", "Person not found", http_status=404)
	credit = get_person_credit(db, business_id, person_id)
	biz_settings = get_business_credit_settings(db, business_id)
	check_enabled = credit.get("credit_check_enabled")
	if check_enabled is None:
		check_enabled = bool(biz_settings.get("is_enabled"))
	balance = None
	debt = None
	try:
		bal, _st = calculate_person_balance(db, person_id)
		if bal is not None:
			balance = float(bal)
			debt = float(-bal) if bal < 0 else 0.0
	except Exception:
		pass
	limit = credit.get("effective_credit_limit")
	available = None
	if check_enabled and limit is not None and debt is not None:
		available = float(limit) - float(debt)
	return {
		"person_id": person_id,
		"person_name": (person.alias_name or "").strip() or str(person_id),
		"credit_check_enabled": bool(check_enabled),
		"credit_limit": limit,
		"balance": balance,
		"current_debt": debt,
		"available_credit": available,
		"blocked": bool(check_enabled and available is not None and available < 0),
	}


def complete_visit(
	db: Session,
	business_id: int,
	user_id: int,
	visit_id: int,
	payload: Dict[str, Any],
	allow_manage_override: bool = False,
) -> Dict[str, Any]:
	# This public service owns its transaction. Roll back staged invoice,
	# inventory and visit changes immediately if any pre-commit step fails.
	try:
		v, crm_activity_id, deferred_warehouse_ids = _stage_complete_visit(
			db, business_id, user_id, visit_id, payload, allow_manage_override,
		)
		db.commit()
	except Exception:
		db.rollback()
		raise
	db.refresh(v)
	if deferred_warehouse_ids:
		from app.services.distribution_phase3_service import _notify_van_transfer_after_commit
		for wh_id in deferred_warehouse_ids:
			_notify_van_transfer_after_commit(db, wh_id)

	try:
		from app.services.workflow.workflow_trigger_service import trigger_distribution_visit_completed, trigger_crm_activity_created

		if crm_activity_id:
			trigger_crm_activity_created(db, business_id, crm_activity_id, user_id)
		trigger_distribution_visit_completed(db, business_id, v.id, user_id)
	except Exception:
		import logging

		logging.getLogger(__name__).warning("distribution workflow trigger failed", exc_info=True)

	person = db.query(Person).filter(Person.id == v.person_id, Person.business_id == business_id).first()
	pname = (person.alias_name or "").strip() if person else None
	return visit_to_dict(v, pname, db=db, viewer_user_id=user_id)


def _stage_complete_visit(
	db: Session,
	business_id: int,
	user_id: int,
	visit_id: int,
	payload: Dict[str, Any],
	allow_manage_override: bool = False,
) -> Tuple[DistributionFieldVisit, Optional[int], List[int]]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	v = db.query(DistributionFieldVisit).filter(DistributionFieldVisit.id == visit_id, DistributionFieldVisit.business_id == business_id).first()
	if not v:
		raise ApiError("NOT_FOUND", "Visit not found", http_status=404)
	if v.user_id != user_id and not allow_manage_override:
		raise ApiError("FORBIDDEN", "Only the assigned visitor can complete this visit", http_status=403)
	if db.query(Person.id).filter(Person.id == v.person_id, Person.business_id == business_id).first() is None:
		raise ApiError("CONFLICT", "Visit has an invalid customer reference", http_status=409)
	if v.status != "in_progress":
		raise ApiError("VALIDATION_ERROR", "Visit is not in progress", http_status=400)
	outcome = str(payload.get("outcome") or "").strip()
	if outcome not in ("order", "no_order"):
		raise ApiError("VALIDATION_ERROR", "outcome must be order | no_order", http_status=400)
	reason_code = str(payload.get("no_order_reason_code") or "").strip().lower() or None
	if outcome == "no_order":
		from app.services.distribution_field_ops_service import NO_ORDER_REASONS

		allowed = {r["code"] for r in NO_ORDER_REASONS}
		if reason_code and reason_code not in allowed:
			raise ApiError("VALIDATION_ERROR", "invalid no_order_reason_code", http_status=400)
		if not reason_code and not str(payload.get("no_order_reason") or "").strip():
			raise ApiError("VALIDATION_ERROR", "دلیل عدم سفارش را انتخاب کنید", http_status=400)
	v.status = "completed"
	v.ended_at = datetime.utcnow()
	v.outcome = outcome
	v.no_order_reason = (payload.get("no_order_reason") or None)
	if reason_code:
		v.no_order_reason_code = reason_code
	if payload.get("document_id"):
		doc_id = int(payload["document_id"])
		_validate_document_for_business(db, business_id, doc_id, v.person_id)
		v.document_id = doc_id
	if payload.get("deal_id"):
		from adapters.db.models.crm import Deal

		deal_id = int(payload["deal_id"])
		deal = db.query(Deal).filter(Deal.id == deal_id, Deal.business_id == business_id).first()
		if not deal:
			raise ApiError("VALIDATION_ERROR", "deal_id not found in this business", http_status=400)
		from app.services.crm_enterprise_service import acl_actor, assert_can_view_record

		assert_can_view_record(db, business_id, acl_actor(db, int(user_id)), "deal", deal, write=True)
		v.deal_id = deal_id
	if payload.get("notes"):
		v.notes = str(payload["notes"])
	if "extra_info" in payload:
		_ex = payload.get("extra_info")
		if _ex is not None and not isinstance(_ex, dict):
			raise ApiError("VALIDATION_ERROR", "extra_info must be an object", http_status=400)
		_base = dict(v.extra_info or {})
		_base.update(_ex or {})
		v.extra_info = _base
	# POD — تأیید تحویل/امضا
	if outcome == "order":
		pod_confirmed = payload.get("pod_confirmed")
		pod_name = str(payload.get("pod_signer_name") or "").strip()
		if pod_confirmed is True:
			if len(pod_name) < 2:
				raise ApiError(
					"VALIDATION_ERROR",
					"pod_signer_name required when pod_confirmed",
					http_status=400,
				)
			settings_pod = get_distribution_settings_row(db, business_id)
			sig = str(payload.get("pod_signature_png") or "").strip()
			if getattr(settings_pod, "require_pod_signature", False) and len(sig) < 40 and not payload.get("pod_signature_file_id"):
				raise ApiError("VALIDATION_ERROR", "امضای تحویل الزامی است", http_status=400)
			if getattr(settings_pod, "require_pod_photo", False) and not payload.get("pod_photo_file_id") and not payload.get("shelf_photo_file_id"):
				raise ApiError("VALIDATION_ERROR", "عکس تحویل الزامی است", http_status=400)
			_base = dict(v.extra_info or {})
			_base["pod"] = {
				"confirmed": True,
				"signer_name": pod_name[:255],
				"note": (str(payload.get("pod_note") or "").strip()[:500] or None),
				"confirmed_at": datetime.utcnow().isoformat() + "Z",
				"confirmed_by_user_id": user_id,
				"signature_png": sig[:250000] if sig else None,
				"photo_file_id": payload.get("pod_photo_file_id") or payload.get("shelf_photo_file_id"),
			}
			v.extra_info = _base
			if payload.get("pod_signature_file_id"):
				v.pod_signature_file_id = int(payload["pod_signature_file_id"])
	_elat = payload.get("end_latitude")
	_elng = payload.get("end_longitude")
	if _elat is not None and str(_elat).strip() != "":
		v.end_latitude = float(_elat)
	if _elng is not None and str(_elng).strip() != "":
		v.end_longitude = float(_elng)
	if "checklist_answers" in payload:
		_ans = payload.get("checklist_answers")
		if _ans is not None and not isinstance(_ans, (dict, list)):
			raise ApiError("VALIDATION_ERROR", "checklist_answers must be object or list", http_status=400)
		v.checklist_answers = _ans
	if payload.get("shelf_photo_file_id"):
		v.shelf_photo_file_id = int(payload["shelf_photo_file_id"])
	deferred_warehouse_ids = []
	van_lines = payload.get("van_sale_lines")
	if van_lines:
		if not isinstance(van_lines, list) or outcome != "order":
			raise ApiError("VALIDATION_ERROR", "Van sale lines require an order outcome", http_status=400)
		if v.document_id:
			raise ApiError("CONFLICT", "Van sale cannot be combined with an existing invoice reference", http_status=409)
		if not getattr(get_distribution_settings_row(db, business_id), "enable_van_sales", False):
			raise ApiError("FORBIDDEN", "Van sales are not enabled", http_status=403)
	if van_lines and outcome == "order":
		settings_v = get_distribution_settings_row(db, business_id)
		if getattr(settings_v, "enable_van_sales", False) and isinstance(van_lines, list) and van_lines:
			from app.services.distribution_phase3_service import get_van_for_user
			from app.services.distribution_documents import create_distribution_invoice
			from app.services.invoice_service import INVOICE_SALES
			from app.services.distribution_commercial_service import apply_promotions_to_lines
			from app.services.distribution_field_ops_service import (
				apply_auto_promotions_if_needed,
				consume_van_lots_fefo,
				reserve_van_sale_lots,
			)
			from app.services.inventory_lot_service import is_expiry_tracked_product
			from app.services.distribution_native_sales import (
				has_native_stock, prepare_native_sale_line, verify_and_consume_native_sale,
			)
			from decimal import Decimal
			from app.services.invoice_unit_conversion_service import payload_line_unit, quantity_line_to_main

			promo_ids = None
			ex = payload.get("extra_info") if isinstance(payload.get("extra_info"), dict) else {}
			if isinstance(ex.get("promotion_ids"), list):
				promo_ids = [int(x) for x in ex["promotion_ids"]]
			promo_ids = apply_auto_promotions_if_needed(db, business_id, promo_ids)
			van_lines, _disc, applied = apply_promotions_to_lines(
				db, business_id, list(van_lines), promotion_ids=promo_ids, person_id=int(v.person_id),
			)
			if applied:
				_base = dict(v.extra_info or {})
				_base["promotion_ids"] = applied
				v.extra_info = _base

			van = get_van_for_user(db, business_id, int(v.user_id))
			if not van:
				raise ApiError("VALIDATION_ERROR", "No van assigned for van sale", http_status=400)
			if not v.document_id:
				# Fail-closed: بدون فاکتور موفق، ویزیت کامل نمی‌شود (بدون حوالهٔ خام انبار)
				today = business_today(business_id)
				tracked_ids = set()
				reservations = {}
				native_expected = {}
				for index, ln in enumerate(van_lines):
					if not isinstance(ln, dict):
						raise ApiError("VALIDATION_ERROR", "Invalid van sale line", http_status=400)
					pid = int(ln.get("product_id") or 0)
					product = db.query(Product).filter(Product.id == pid, Product.business_id == business_id).first()
					if product is None:
						raise ApiError("NOT_FOUND", "Van sale product not found in this business", http_status=404)
					if not is_expiry_tracked_product(product):
						continue
					if str(product.inventory_mode or "bulk") == "unique":
						continue
					if has_native_stock(db, business_id, int(van.id), pid):
						canonical, expected = prepare_native_sale_line(db, business_id, van, product, ln, today, reservations)
						van_lines[index] = canonical
						native_expected.setdefault(pid, []).extend(expected)
						continue
					if quantity_line_to_main(ln.get("quantity"), product, payload_line_unit(ln)) != Decimal(str(ln.get("quantity"))):
						raise ApiError("CONFLICT", "Legacy tracked van stock requires main-unit sales until reconciliation", http_status=409)
					tracked_ids.add(pid)
					extra = dict(ln.get("extra_info") or {})
					if "lot_allocations" in ln and "lot_allocations" in extra and ln["lot_allocations"] != extra["lot_allocations"]:
						raise ApiError("VALIDATION_ERROR", "Conflicting van lot allocation payloads", http_status=400)
					allocations = ln.get("lot_allocations", extra.get("lot_allocations"))
					planned = reserve_van_sale_lots(
						db, business_id, int(van.id), pid, ln.get("quantity"), today,
						reservations, allocations=allocations,
					)
					extra["lot_allocations"] = planned
					ln["extra_info"] = extra
					ln["lot_allocations"] = planned
				inv = create_distribution_invoice(
					db,
					business_id,
					user_id,
					invoice_type=INVOICE_SALES,
					person_id=int(v.person_id),
					raw_lines=van_lines,
					warehouse_id=int(van.warehouse_id),
					description=f"فروش ون — ویزیت #{v.id}",
					meta={"distribution_visit_id": v.id, "van_id": van.id},
					**({"defer_inventory_workflows": True} if native_expected else {}),
				)
				v.document_id = int(inv["id"])
				_base = dict(v.extra_info or {})
				_base["van_sale_invoice_id"] = int(inv["id"])
				_base["lines_count"] = len([ln for ln in van_lines if float(ln.get("quantity") or 0) > 0])
				lots_used = []
				if native_expected:
					lots_used = verify_and_consume_native_sale(db, business_id, van, int(inv["id"]), native_expected)
					from adapters.db.models.warehouse_document import WarehouseDocument
					deferred_warehouse_ids = [int(row.id) for row in db.query(WarehouseDocument.id).filter(
						WarehouseDocument.business_id == business_id,
						WarehouseDocument.source_document_id == int(inv["id"]),
						WarehouseDocument.source_type == "invoice",
						WarehouseDocument.status == "posted",
					).all()]
				for ln in van_lines:
					if int(ln["product_id"]) in native_expected:
						continue
					product = db.query(Product).filter(Product.id == int(ln["product_id"]), Product.business_id == business_id).first()
					extra = ln.get("extra_info") if isinstance(ln.get("extra_info"), dict) else {}
					allocs = ln.get("lot_allocations", extra.get("lot_allocations"))
					lots_used.extend(
						consume_van_lots_fefo(
							db,
							int(van.id),
							int(ln["product_id"]),
							quantity_line_to_main(ln["quantity"], product, payload_line_unit(ln)),
							skip_expired=True,
							as_of=today,
							allocations=allocs,
							business_id=business_id,
							require_lots=int(ln["product_id"]) in tracked_ids,
						)
					)
				if lots_used:
					_base["van_lots_consumed"] = lots_used
				v.extra_info = _base
	v.updated_at = datetime.utcnow()

	summary_parts = [f"ویزیت میدانی — نتیجه: {outcome}"]
	if v.notes:
		summary_parts.append(str(v.notes))
	summary = "\n".join(summary_parts)

	crm_activity_id = _create_visit_crm_activity(db, business_id, v, user_id, summary)
	if crm_activity_id:
		v.crm_activity_id = crm_activity_id

	return v, crm_activity_id, deferred_warehouse_ids


def _create_visit_crm_activity(db: Session, business_id: int, visit: DistributionFieldVisit, user_id: int, summary: str) -> Optional[int]:
	import logging

	logger = logging.getLogger(__name__)
	try:
		from adapters.db.models.crm import CrmActivity
		from app.services.document_numbering_service import generate_document_code

		with db.begin_nested():
			code = generate_document_code(db, business_id, "crm_activity", date.today())
			act = CrmActivity(
				business_id=business_id,
				person_id=visit.person_id,
				lead_id=None,
				code=code,
				activity_type="note",
				subject="ویزیت میدانی / پخش مویرگی",
				description=summary[:8000] if summary else None,
				activity_date=datetime.utcnow(),
				deal_id=visit.deal_id,
				created_by_user_id=user_id,
				extra_info={"distribution_visit_id": visit.id},
			)
			db.add(act)
			db.flush()
			return int(act.id)
	except Exception as e:
		logger.warning("CRM activity for distribution visit skipped: %s", e)
		return None


def cancel_visit(
	db: Session,
	business_id: int,
	user_id: int,
	visit_id: int,
	reason: Optional[str],
	allow_manage_override: bool = False,
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	v = db.query(DistributionFieldVisit).filter(DistributionFieldVisit.id == visit_id, DistributionFieldVisit.business_id == business_id).first()
	if not v:
		raise ApiError("NOT_FOUND", "Visit not found", http_status=404)
	if v.user_id != user_id and not allow_manage_override:
		raise ApiError("FORBIDDEN", "Only the visitor can cancel", http_status=403)
	if v.status != "in_progress":
		raise ApiError("VALIDATION_ERROR", "Visit is not in progress", http_status=400)
	v.status = "cancelled"
	v.ended_at = datetime.utcnow()
	v.outcome = "cancelled"
	v.no_order_reason = reason
	v.updated_at = datetime.utcnow()
	db.commit()
	db.refresh(v)
	person = db.query(Person).filter(Person.id == v.person_id, Person.business_id == business_id).first()
	pname = (person.alias_name or "").strip() if person else None
	result = visit_to_dict(v, pname, db=db, viewer_user_id=user_id)
	if person is None:
		result["person_id"] = None
	return result


def list_visits(
	db: Session,
	business_id: int,
	ctx: AuthContext,
	from_date: Optional[date],
	to_date: Optional[date],
	limit: int,
	skip: int,
) -> Tuple[List[Dict[str, Any]], int]:
	_ensure_plugin(db, business_id)
	q = db.query(DistributionFieldVisit).filter(DistributionFieldVisit.business_id == business_id)
	q = apply_user_id_scope(q, DistributionFieldVisit.user_id, db, business_id, ctx)
	if from_date:
		q = q.filter(func.date(DistributionFieldVisit.started_at) >= from_date)
	if to_date:
		q = q.filter(func.date(DistributionFieldVisit.started_at) <= to_date)
	total = q.count()
	rows = q.order_by(DistributionFieldVisit.started_at.desc()).offset(skip).limit(limit).all()
	pids = [r.person_id for r in rows]
	pmap = {}
	if pids:
		for p in db.query(Person).filter(Person.id.in_(pids), Person.business_id == business_id).all():
			pmap[p.id] = (p.alias_name or "").strip()
	viewer_id = int(ctx.get_user_id())
	out = []
	for r in rows:
		item = visit_to_dict(r, pmap.get(r.person_id), db=db, viewer_user_id=viewer_id)
		if r.person_id not in pmap:
			item["person_id"] = None
		out.append(item)
	return out, total


def create_return_request(
	db: Session,
	business_id: int,
	user_id: int,
	payload: Dict[str, Any],
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	person_id = int(payload.get("person_id") or 0)
	if person_id <= 0:
		raise ApiError("VALIDATION_ERROR", "person_id required", http_status=400)
	person = db.query(Person).filter(Person.id == person_id, Person.business_id == business_id).first()
	if not person:
		raise ApiError("NOT_FOUND", "Person not found", http_status=404)
	if ctx is not None:
		assert_person_visible_for_ctx(db, business_id, ctx, person_id)
	assert_customer_owner_allows_visit(db, business_id, user_id, person_id, ctx=ctx)
	raw_lines = payload.get("lines") or []
	if not isinstance(raw_lines, list) or not raw_lines:
		raise ApiError("VALIDATION_ERROR", "lines must be a non-empty list", http_status=400)
	lines = _validate_return_lines(db, business_id, raw_lines)
	vid = payload.get("visit_id")
	visit_id = None
	if vid is not None and vid != "":
		try:
			visit_id = int(vid)
		except (TypeError, ValueError, OverflowError):
			raise ApiError("VALIDATION_ERROR", "Invalid visit_id", http_status=400)
		if visit_id <= 0:
			raise ApiError("VALIDATION_ERROR", "Invalid visit_id", http_status=400)
		# Never attach a return request to another business's visit or to a
		# different customer of the same business.
		valid_visit = db.query(DistributionFieldVisit.id).filter(
			DistributionFieldVisit.id == visit_id,
			DistributionFieldVisit.business_id == business_id,
			DistributionFieldVisit.person_id == person_id,
		).first()
		if valid_visit is None:
			raise ApiError("NOT_FOUND", "Visit not found for this customer", http_status=404)
	source_document_id = payload.get("source_document_id")
	if source_document_id:
		_validate_document_for_business(db, business_id, int(source_document_id), person_id)
		# سقف مقدار نسبت به خطوط فاکتور منبع (در صورت وجود)
		_cap_return_lines_against_source(db, business_id, int(source_document_id), lines)
	# source_document_id را در meta خطوط نگه می‌داریم تا بدون مایگریشن ستون جدید حفظ شود
	meta_lines = list(lines)
	if source_document_id:
		meta_lines = [{**ln, "source_document_id": int(source_document_id)} for ln in lines]
	row = DistributionReturnRequest(
		business_id=business_id,
		person_id=person_id,
		visit_id=visit_id,
		status="pending",
		lines=meta_lines,
		notes=payload.get("notes"),
		created_by_user_id=user_id,
	)
	db.add(row)
	db.commit()
	db.refresh(row)
	return {
		"id": row.id,
		"person_id": row.person_id,
		"visit_id": row.visit_id,
		"status": row.status,
		"lines": row.lines,
		"source_document_id": int(source_document_id) if source_document_id else None,
		"notes": row.notes,
		"created_at": row.created_at.isoformat() if row.created_at else None,
	}


def list_return_requests(db: Session, business_id: int, ctx: AuthContext, status: Optional[str]) -> List[Dict[str, Any]]:
	_ensure_plugin(db, business_id)
	q = db.query(DistributionReturnRequest).filter(DistributionReturnRequest.business_id == business_id)
	q = apply_user_id_scope(q, DistributionReturnRequest.created_by_user_id, db, business_id, ctx)
	if status:
		q = q.filter(DistributionReturnRequest.status == status)
	rows = q.order_by(DistributionReturnRequest.created_at.desc()).limit(500).all()
	from app.services.distribution_documents import user_label

	person_ids = {r.person_id for r in rows}
	persons = {
		p.id: (p.alias_name or "").strip()
		for p in db.query(Person).filter(
			Person.business_id == business_id,
			Person.id.in_(person_ids),
		).all()
	} if person_ids else {}
	out = []
	for r in rows:
		out.append(
			{
				"id": r.id,
				"person_id": r.person_id if r.person_id in persons else None,
				"person_name": persons.get(r.person_id),
				"visit_id": r.visit_id,
				"status": r.status,
				"lines": r.lines,
				"notes": r.notes,
				"resolved_document_id": r.resolved_document_id,
				"created_by_user_id": r.created_by_user_id,
				"created_by_user_name": user_label(db, r.created_by_user_id),
				"created_at": r.created_at.isoformat() if r.created_at else None,
			}
		)
	return out


def resolve_return_request(
	db: Session,
	business_id: int,
	resolver_user_id: int,
	request_id: int,
	payload: Dict[str, Any],
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	row = (
		db.query(DistributionReturnRequest)
		.filter(DistributionReturnRequest.id == request_id, DistributionReturnRequest.business_id == business_id)
		.first()
	)
	if not row:
		raise ApiError("NOT_FOUND", "Return request not found", http_status=404)
	if row.status != "pending":
		raise ApiError("VALIDATION_ERROR", "Return request already resolved", http_status=400)
	new_status = str(payload.get("status") or "").strip()
	if new_status not in ("approved", "rejected"):
		raise ApiError("VALIDATION_ERROR", "status must be approved or rejected", http_status=400)
	row.status = new_status
	row.resolved_by_user_id = resolver_user_id
	row.resolved_at = datetime.utcnow()
	warehouse_document_id: Optional[int] = None
	auto_invoice_id: Optional[int] = None
	if payload.get("resolved_document_id"):
		doc_id = int(payload["resolved_document_id"])
		_validate_document_for_business(db, business_id, doc_id, row.person_id)
		row.resolved_document_id = doc_id
	elif new_status == "approved":
		from app.services.distribution_documents import create_distribution_invoice
		from app.services.invoice_service import INVOICE_SALES_RETURN

		settings = get_or_create_distribution_settings(db, business_id)
		wh_id = getattr(settings, "default_source_warehouse_id", None)
		restock_to_van = bool(payload.get("restock_to_van"))
		if restock_to_van or (not wh_id and row.visit_id):
			from app.services.distribution_phase3_service import get_van_for_user

			visit = None
			if row.visit_id:
				visit = (
					db.query(DistributionFieldVisit)
					.filter(DistributionFieldVisit.id == row.visit_id, DistributionFieldVisit.business_id == business_id)
					.first()
				)
			if visit:
				van = get_van_for_user(db, business_id, int(visit.user_id))
				if van:
					wh_id = van.warehouse_id
		if not wh_id:
			from adapters.db.models.warehouse import Warehouse

			wh = (
				db.query(Warehouse)
				.filter(Warehouse.business_id == business_id)
				.order_by(Warehouse.is_default.desc(), Warehouse.id.asc())
				.first()
			)
			wh_id = wh.id if wh else None
		lines = row.lines if isinstance(row.lines, list) else []
		source_document_id = payload.get("source_document_id")
		if not source_document_id and lines:
			for ln in lines:
				if isinstance(ln, dict) and ln.get("source_document_id"):
					source_document_id = int(ln["source_document_id"])
					break
		if not wh_id:
			raise ApiError("VALIDATION_ERROR", "No warehouse available for return", http_status=400)
		if not lines:
			raise ApiError("VALIDATION_ERROR", "Return lines empty", http_status=400)
		# Fail-closed: تأیید مرجوعی بدون فاکتور برگشت مجاز نیست
		inv = create_distribution_invoice(
			db,
			business_id,
			resolver_user_id,
			invoice_type=INVOICE_SALES_RETURN,
			person_id=int(row.person_id),
			raw_lines=lines,
			warehouse_id=int(wh_id),
			description=f"برگشت از فروش — مرجوعی پخش #{row.id}",
			meta={
				"distribution_return_request_id": row.id,
				"source_document_id": int(source_document_id) if source_document_id else None,
			},
			source_document_id=int(source_document_id) if source_document_id else None,
		)
		auto_invoice_id = int(inv["id"])
		row.resolved_document_id = auto_invoice_id
		note_bits = []
		if row.notes:
			note_bits.append(str(row.notes))
		note_bits.append(f"[inv:{auto_invoice_id}]")
		if source_document_id:
			note_bits.append(f"[src:{int(source_document_id)}]")
		row.notes = "\n".join(note_bits) if note_bits else row.notes
	row.updated_at = datetime.utcnow()
	db.commit()
	db.refresh(row)
	return {
		"id": row.id,
		"status": row.status,
		"resolved_document_id": row.resolved_document_id,
		"warehouse_document_id": warehouse_document_id,
		"auto_invoice_id": auto_invoice_id,
		"resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
	}


def update_distribution_settings(db: Session, business_id: int, payload: Dict[str, Any], *, commit: bool = True) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	_serialize_distribution_plan_mutation(db, business_id)
	if {"carry_over_missed_visits", "carry_over_days", "lock_published_plans", "require_published_plan", "require_visit_in_daily_plan", "shared_routing_catalog", "exclusive_assignments", "exclusive_territories", "exclusive_customer_ownership"}.intersection(payload):
		assert_daily_plan_inputs_unlocked(db, business_id)
	# Never commit settings initialization before the enclosing mutation.
	row = get_or_create_distribution_settings(db, business_id, commit=False)
	if "shared_routing_catalog" in payload:
		row.shared_routing_catalog = bool(payload["shared_routing_catalog"])
	if "require_visit_in_daily_plan" in payload:
		row.require_visit_in_daily_plan = bool(payload["require_visit_in_daily_plan"])
	if "geofence_radius_meters" in payload:
		row.geofence_radius_meters = max(0, int(payload["geofence_radius_meters"] or 0))
	if "require_geofence" in payload:
		row.require_geofence = bool(payload["require_geofence"])
	if "visit_checklist_template" in payload:
		tpl = payload["visit_checklist_template"]
		row.visit_checklist_template = tpl if isinstance(tpl, list) else []
	if "enable_van_sales" in payload:
		row.enable_van_sales = bool(payload["enable_van_sales"])
	if "default_source_warehouse_id" in payload:
		v = payload.get("default_source_warehouse_id")
		row.default_source_warehouse_id = int(v) if v else None
	if "enable_presell" in payload:
		row.enable_presell = bool(payload["enable_presell"])
	if "enable_promotions" in payload:
		row.enable_promotions = bool(payload["enable_promotions"])
	if "visitor_max_discount_percent" in payload:
		row.visitor_max_discount_percent = max(0.0, min(100.0, float(payload.get("visitor_max_discount_percent") or 0)))
	if "enable_suggested_order" in payload:
		row.enable_suggested_order = bool(payload["enable_suggested_order"])
	if "map_tile_source" in payload:
		from app.services.distribution_phase3_service import normalize_map_tile_source

		row.map_tile_source = normalize_map_tile_source(payload.get("map_tile_source"))
	if "memaps_api_key" in payload:
		raw_key = payload.get("memaps_api_key")
		key = str(raw_key).strip() if raw_key is not None else ""
		row.memaps_api_key = key[:255] if key else None
	if "share_live_location" in payload:
		row.share_live_location = bool(payload["share_live_location"])
	if "carry_over_missed_visits" in payload:
		row.carry_over_missed_visits = bool(payload["carry_over_missed_visits"])
	if "carry_over_days" in payload:
		row.carry_over_days = max(1, min(31, int(payload.get("carry_over_days") or 7)))
	if "require_pod_signature" in payload:
		row.require_pod_signature = bool(payload["require_pod_signature"])
	if "require_pod_photo" in payload:
		row.require_pod_photo = bool(payload["require_pod_photo"])
	if "nav_provider" in payload:
		nav = str(payload.get("nav_provider") or "neshan").strip().lower()
		row.nav_provider = nav if nav in ("neshan", "google", "waze") else "neshan"
	if "setup_completed" in payload:
		row.setup_completed = bool(payload["setup_completed"])
	if "auto_apply_promotions" in payload:
		row.auto_apply_promotions = bool(payload["auto_apply_promotions"])
	if "enable_perfect_store" in payload:
		row.enable_perfect_store = bool(payload["enable_perfect_store"])
	if "near_expiry_days" in payload:
		row.near_expiry_days = max(1, min(90, int(payload.get("near_expiry_days") or 14)))
	if "exclusive_assignments" in payload:
		row.exclusive_assignments = bool(payload["exclusive_assignments"])
	if "exclusive_territories" in payload:
		row.exclusive_territories = bool(payload["exclusive_territories"])
	if "exclusive_customer_ownership" in payload:
		row.exclusive_customer_ownership = bool(payload["exclusive_customer_ownership"])
	if "require_location_consent" in payload:
		row.require_location_consent = bool(payload["require_location_consent"])
	if "lock_published_plans" in payload:
		row.lock_published_plans = bool(payload["lock_published_plans"])
	if "require_published_plan" in payload:
		row.require_published_plan = bool(payload["require_published_plan"])
	row.updated_at = datetime.utcnow()
	if commit:
		db.commit()
	else:
		db.flush()
	db.refresh(row)
	return settings_to_dict(row, include_secrets=True)


def get_distribution_reports_dashboard(
	db: Session,
	business_id: int,
	ctx: AuthContext,
	from_date: date,
	to_date: date,
	target_user_id: Optional[int],
) -> Dict[str, Any]:
	_ensure_plugin(db, business_id)
	if target_user_id is not None:
		assert_user_visible_for_ctx(db, business_id, ctx, int(target_user_id))
	vq = db.query(DistributionFieldVisit).filter(DistributionFieldVisit.business_id == business_id)
	vq = vq.filter(func.date(DistributionFieldVisit.started_at) >= from_date)
	vq = vq.filter(func.date(DistributionFieldVisit.started_at) <= to_date)
	if target_user_id is not None:
		vq = vq.filter(DistributionFieldVisit.user_id == int(target_user_id))
	else:
		vq = apply_user_id_scope(vq, DistributionFieldVisit.user_id, db, business_id, ctx)

	total_visits = vq.count()
	completed = vq.filter(DistributionFieldVisit.status == "completed").count()
	cancelled_vis = vq.filter(DistributionFieldVisit.status == "cancelled").count()
	inprog = vq.filter(DistributionFieldVisit.status == "in_progress").count()

	out_rows = (
		db.query(DistributionFieldVisit.outcome, func.count(DistributionFieldVisit.id))
		.filter(DistributionFieldVisit.business_id == business_id)
		.filter(func.date(DistributionFieldVisit.started_at) >= from_date)
		.filter(func.date(DistributionFieldVisit.started_at) <= to_date)
	)
	if target_user_id is not None:
		out_rows = out_rows.filter(DistributionFieldVisit.user_id == int(target_user_id))
	else:
		out_rows = apply_user_id_scope(out_rows, DistributionFieldVisit.user_id, db, business_id, ctx)
	out_rows = out_rows.group_by(DistributionFieldVisit.outcome).all()
	by_outcome: Dict[str, int] = {}
	for oc, cnt in out_rows:
		key = oc if oc else "unset"
		by_outcome[str(key)] = int(cnt)

	by_user: Optional[List[Dict[str, Any]]] = None
	from app.services.distribution_documents import document_net_amount, user_label

	sales_linked_total = 0.0
	sales_linked_count = 0
	completed_q = (
		db.query(DistributionFieldVisit)
		.filter(DistributionFieldVisit.business_id == business_id)
		.filter(func.date(DistributionFieldVisit.started_at) >= from_date)
		.filter(func.date(DistributionFieldVisit.started_at) <= to_date)
		.filter(DistributionFieldVisit.status == "completed")
	)
	if target_user_id is not None:
		completed_q = completed_q.filter(DistributionFieldVisit.user_id == int(target_user_id))
	else:
		completed_q = apply_user_id_scope(completed_q, DistributionFieldVisit.user_id, db, business_id, ctx)
	completed_list = completed_q.all()
	for visit in completed_list:
		if visit.document_id:
			amt = document_net_amount(db, int(visit.document_id))
			if amt is not None:
				sales_linked_total += float(amt)
				sales_linked_count += 1

	plan_stops = 0
	visited_persons: set[int] = {int(v.person_id) for v in completed_list}
	scope_ids = scoped_user_ids_for_ctx(db, business_id, ctx)
	if target_user_id is not None:
		cover_users = [int(target_user_id)]
	elif scope_ids is not None:
		cover_users = [int(u) for u in scope_ids]
	else:
		cover_users = []
	if len(cover_users) == 1:
		from datetime import timedelta

		span_days = (to_date - from_date).days
		if span_days <= 62:
			d = from_date
			while d <= to_date:
				plan = get_daily_plan(db, business_id, cover_users[0], d)
				plan_stops += len(plan.get("items") or [])
				d = d + timedelta(days=1)
	coverage_pct = None
	if plan_stops > 0:
		coverage_pct = round(100.0 * min(len(visited_persons), plan_stops) / float(plan_stops), 1)

	if _can_see_team_distribution(ctx, business_id):
		uq = (
			db.query(DistributionFieldVisit.user_id, func.count(DistributionFieldVisit.id))
			.filter(DistributionFieldVisit.business_id == business_id)
			.filter(func.date(DistributionFieldVisit.started_at) >= from_date)
			.filter(func.date(DistributionFieldVisit.started_at) <= to_date)
		)
		if target_user_id is not None:
			uq = uq.filter(DistributionFieldVisit.user_id == int(target_user_id))
		else:
			uq = apply_user_id_scope(uq, DistributionFieldVisit.user_id, db, business_id, ctx)
		uq = uq.group_by(DistributionFieldVisit.user_id).all()
		by_user = [
			{"user_id": int(uid), "user_name": user_label(db, int(uid)), "visit_count": int(c)}
			for uid, c in uq
		]

	rq = db.query(DistributionReturnRequest).filter(DistributionReturnRequest.business_id == business_id)
	rq = rq.filter(func.date(DistributionReturnRequest.created_at) >= from_date)
	rq = rq.filter(func.date(DistributionReturnRequest.created_at) <= to_date)
	if target_user_id is not None:
		rq = rq.filter(DistributionReturnRequest.created_by_user_id == int(target_user_id))
	else:
		rq = apply_user_id_scope(rq, DistributionReturnRequest.created_by_user_id, db, business_id, ctx)

	def _cnt(st: str) -> int:
		return int(rq.filter(DistributionReturnRequest.status == st).count())

	# تسویه‌های بازه
	from adapters.db.models.distribution import DistributionDailySettlement

	sq = db.query(DistributionDailySettlement).filter(DistributionDailySettlement.business_id == business_id)
	sq = sq.filter(DistributionDailySettlement.settlement_date >= from_date)
	sq = sq.filter(DistributionDailySettlement.settlement_date <= to_date)
	if target_user_id is not None:
		sq = sq.filter(DistributionDailySettlement.user_id == int(target_user_id))
	else:
		sq = apply_user_id_scope(sq, DistributionDailySettlement.user_id, db, business_id, ctx)
	settlements = sq.all()
	sett_confirmed = [s for s in settlements if s.status == "confirmed"]
	sett_draft = [s for s in settlements if s.status == "draft"]
	variance_abs = sum(abs(float(s.variance or 0)) for s in sett_confirmed)
	collected_total = sum(
		float(s.cash_collected or 0)
		+ float(s.cheque_collected or 0)
		+ float(s.card_collected or 0)
		+ float(s.other_collected or 0)
		for s in sett_confirmed
	)

	# sell-through تقریبی: فروش لینک‌شده / (فروش لینک‌شده + موجودی نمونه نه) — فقط نسبت سفارش به تکمیل
	orders = int(by_outcome.get("order") or 0)
	sell_through_pct = round(100.0 * orders / completed, 1) if completed > 0 else None

	return {
		"from_date": from_date.isoformat(),
		"to_date": to_date.isoformat(),
		"target_user_id": target_user_id,
		"visits": {
			"total_records": total_visits,
			"completed": completed,
			"cancelled": cancelled_vis,
			"in_progress": inprog,
			"by_outcome": by_outcome,
			"sales_linked_count": sales_linked_count,
			"sales_linked_net_total": sales_linked_total,
			"plan_stops_in_range": plan_stops,
			"unique_persons_visited": len(visited_persons),
			"coverage_percent": coverage_pct,
			"order_rate_percent": sell_through_pct,
		},
		"by_user": by_user,
		"returns": {
			"pending": _cnt("pending"),
			"approved": _cnt("approved"),
			"rejected": _cnt("rejected"),
		},
		"settlements": {
			"draft_count": len(sett_draft),
			"confirmed_count": len(sett_confirmed),
			"confirmed_collected_total": collected_total,
			"confirmed_variance_abs_total": variance_abs,
		},
	}
