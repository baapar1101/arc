"""خانه عملیاتی، زمان‌بندی‌ها، گزارش‌های سیستمی و انقضای لایسنس."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import json

from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from adapters.db.models.ai_eval_schedule import AIEvalSchedule
from adapters.db.models.auth_security_event import AuthSecurityEvent
from adapters.db.models.business import Business
from adapters.db.models.file_storage import FileStorage
from adapters.db.models.marketplace import BusinessPlugin, MarketplacePlugin
from adapters.db.models.workflow import Workflow, WorkflowStatus
from app.services.ai.ai_eval_schedule_service import schedule_to_dict
from app.services.auth_security_event_service import get_auth_security_report
from app.services.notification_outbox_monitoring_service import get_notification_outbox_summary
from app.services.support.support_billing_stats_service import get_support_billing_stats
from app.services.workflow.schedule_cron_resolution import resolve_schedule_config_to_cron

logger = logging.getLogger(__name__)

_FAIL_EVENTS = {
	"login_password_failed",
	"login_failed",
	"captcha_failed",
	"otp_failed",
}


def operations_home(db: Session) -> dict[str, Any]:
	def _safe(label: str, fn):
		try:
			return fn()
		except Exception:
			logger.exception("operations_home_%s_failed", label)
			db.rollback()
			return None

	outbox = _safe("outbox", lambda: get_notification_outbox_summary(db)) or {}
	auth = _safe("auth", lambda: get_auth_security_report(db, hours=24, limit=20)) or {}
	by_type = auth.get("by_type") or {}
	failed_logins = sum(int(by_type.get(key, 0) or 0) for key in _FAIL_EVENTS)
	if failed_logins == 0:
		failed_logins = sum(
			int(count or 0)
			for key, count in by_type.items()
			if "fail" in str(key).lower() or "invalid" in str(key).lower()
		)

	def _storage():
		storage_bytes = int(
			db.query(func.coalesce(func.sum(FileStorage.file_size), 0))
			.filter(FileStorage.deleted_at.is_(None), FileStorage.is_active.is_(True))
			.scalar()
			or 0
		)
		file_count = int(
			db.query(func.count(FileStorage.id))
			.filter(FileStorage.deleted_at.is_(None), FileStorage.is_active.is_(True))
			.scalar()
			or 0
		)
		return {"bytes": storage_bytes, "files": file_count}

	def _businesses():
		stale_before = datetime.utcnow() - timedelta(days=90)
		inactive_businesses = int(
			db.query(func.count(Business.id))
			.filter(Business.deleted_at.is_(None), Business.updated_at < stale_before)
			.scalar()
			or 0
		)
		deleted_businesses = int(
			db.query(func.count(Business.id)).filter(Business.deleted_at.isnot(None)).scalar() or 0
		)
		return {"inactive_90d": inactive_businesses, "deleted": deleted_businesses}

	storage = _safe("storage", _storage) or {"bytes": None, "files": None}
	businesses = _safe("businesses", _businesses) or {"inactive_90d": None, "deleted": None}
	support = _safe("support", lambda: get_support_billing_stats(db) or {}) or {}
	schedules = _safe("schedules", lambda: list_schedules(db)) or {"workflows": [], "ai_eval": {}}
	return {
		"outbox": {
			"retry_due_now": (outbox.get("retry_queue") or {}).get("failed_due_now"),
			"pending": (outbox.get("pending") or {}).get("all_channels"),
			"pending_sms": (outbox.get("pending") or {}).get("sms"),
			"warnings": outbox.get("warnings") or [],
			"abandon_confirm_phrase": outbox.get("abandon_confirm_phrase"),
		},
		"auth_24h": {
			"total": auth.get("total"),
			"failed_logins": failed_logins,
			"by_type": by_type,
		},
		"storage": storage,
		"businesses": businesses,
		"support_billing": support,
		"scheduled_jobs": {
			"workflow_cron": len(schedules.get("workflows") or []),
			"ai_eval_enabled": bool((schedules.get("ai_eval") or {}).get("enabled")),
		},
	}


def list_schedules(db: Session) -> dict[str, Any]:
	try:
		ai_row = db.query(AIEvalSchedule).filter(AIEvalSchedule.id == 1).first()
		ai_eval = schedule_to_dict(ai_row) if ai_row else {
			"enabled": False,
			"cron_expression": None,
			"timezone": "Asia/Tehran",
		}
	except Exception:
		logger.exception("list_schedules_ai_eval_failed")
		db.rollback()
		ai_eval = {"enabled": False, "cron_expression": None, "timezone": "Asia/Tehran"}
	try:
		workflows = (
			db.query(Workflow)
			.filter(Workflow.status == WorkflowStatus.ACTIVE)
			.order_by(Workflow.id.desc())
			.limit(300)
			.all()
		)
	except Exception:
		logger.exception("list_schedules_workflows_failed")
		db.rollback()
		workflows = []
	items: list[dict[str, Any]] = []
	for workflow in workflows:
		data = workflow.workflow_data or {}
		nodes = data.get("nodes") or []
		for node in nodes:
			if not isinstance(node, dict) or node.get("type") != "trigger":
				continue
			cfg = node.get("config") or {}
			if not isinstance(cfg, dict) or cfg.get("trigger_type") != "scheduled":
				continue
			cron = resolve_schedule_config_to_cron(cfg)
			items.append(
				{
					"kind": "workflow",
					"id": workflow.id,
					"business_id": workflow.business_id,
					"name": workflow.name,
					"cron": cron,
					"timezone": cfg.get("timezone") or "Asia/Tehran",
					"enabled": True,
				}
			)
			break
	return {"ai_eval": ai_eval, "workflows": items}


def _page_bounds(limit: int, skip: int, max_limit: int = 200) -> tuple[int, int]:
	return max(1, min(max_limit, int(limit))), max(0, int(skip))


def storage_usage_report(
	db: Session,
	limit: int = 30,
	skip: int = 0,
	search: str | None = None,
) -> dict[str, Any]:
	limit, skip = _page_bounds(limit, skip)
	filters = [FileStorage.deleted_at.is_(None), FileStorage.is_active.is_(True)]
	grouped = (
		db.query(
			FileStorage.business_id,
			func.count(FileStorage.id),
			func.coalesce(func.sum(FileStorage.file_size), 0),
		)
		.filter(*filters)
	)
	term = str(search or "").strip()
	if term:
		like = f"%{term}%"
		grouped = grouped.outerjoin(Business, Business.id == FileStorage.business_id).filter(
			or_(
				Business.name.ilike(like),
				cast(FileStorage.business_id, String).like(like),
			)
		)
	grouped = grouped.group_by(FileStorage.business_id)
	total = grouped.count()
	rows = (
		grouped.order_by(func.sum(FileStorage.file_size).desc())
		.offset(skip)
		.limit(limit)
		.all()
	)
	business_ids = [row[0] for row in rows if row[0] is not None]
	names = {}
	if business_ids:
		for business in db.query(Business).filter(Business.id.in_(business_ids)).all():
			names[business.id] = business.name
	total_bytes = int(
		db.query(func.coalesce(func.sum(FileStorage.file_size), 0))
		.filter(*filters)
		.scalar()
		or 0
	)
	total_files = int(
		db.query(func.count(FileStorage.id)).filter(*filters).scalar() or 0
	)
	return {
		"total_bytes": total_bytes,
		"total_files": total_files,
		"total": int(total),
		"skip": skip,
		"limit": limit,
		"has_more": skip + len(rows) < int(total),
		"items": [
			{
				"business_id": row[0],
				"business_name": names.get(row[0]) if row[0] is not None else None,
				"files": int(row[1] or 0),
				"bytes": int(row[2] or 0),
			}
			for row in rows
		],
	}


def inactive_businesses_report(
	db: Session,
	days: int = 90,
	limit: int = 50,
	skip: int = 0,
	search: str | None = None,
) -> dict[str, Any]:
	limit, skip = _page_bounds(limit, skip)
	cutoff = datetime.utcnow() - timedelta(days=days)
	query = db.query(Business).filter(
		Business.deleted_at.is_(None),
		Business.updated_at < cutoff,
	)
	term = str(search or "").strip()
	if term:
		like = f"%{term}%"
		clauses = [Business.name.ilike(like)]
		if term.isdigit():
			clauses.append(Business.id == int(term))
		query = query.filter(or_(*clauses))
	total = query.count()
	rows = query.order_by(Business.updated_at.asc()).offset(skip).limit(limit).all()
	return {
		"days": days,
		"total": int(total),
		"skip": skip,
		"limit": limit,
		"has_more": skip + len(rows) < int(total),
		"items": [
			{
				"id": row.id,
				"name": row.name,
				"owner_id": row.owner_id,
				"updated_at": row.updated_at.isoformat() if row.updated_at else None,
			}
			for row in rows
		],
	}


def _fail_event_clause():
	return or_(
		AuthSecurityEvent.event_type.in_(tuple(_FAIL_EVENTS)),
		AuthSecurityEvent.event_type.ilike("%fail%"),
	)


def failed_login_report(
	db: Session,
	hours: int = 24,
	limit: int = 80,
	skip: int = 0,
	search: str | None = None,
) -> dict[str, Any]:
	limit, skip = _page_bounds(limit, skip)
	hours = max(1, min(2160, int(hours)))
	since = datetime.utcnow() - timedelta(hours=hours)
	query = db.query(AuthSecurityEvent).filter(
		AuthSecurityEvent.created_at >= since,
		_fail_event_clause(),
	)
	term = str(search or "").strip()
	if term:
		like = f"%{term}%"
		query = query.filter(
			or_(
				AuthSecurityEvent.event_type.ilike(like),
				AuthSecurityEvent.client_ip.ilike(like),
				AuthSecurityEvent.account_key.ilike(like),
			)
		)
	by_type_rows = (
		db.query(AuthSecurityEvent.event_type, func.count(AuthSecurityEvent.id))
		.filter(
			AuthSecurityEvent.created_at >= since,
			_fail_event_clause(),
		)
		.group_by(AuthSecurityEvent.event_type)
		.all()
	)
	by_type = {str(key): int(count or 0) for key, count in by_type_rows}
	total = query.count()
	rows = (
		query.order_by(AuthSecurityEvent.created_at.desc(), AuthSecurityEvent.id.desc())
		.offset(skip)
		.limit(limit)
		.all()
	)
	recent = []
	for ev in rows:
		detail = None
		if ev.detail_json:
			try:
				detail = json.loads(ev.detail_json)
			except Exception:
				detail = ev.detail_json
		recent.append(
			{
				"id": ev.id,
				"created_at": ev.created_at.isoformat() if ev.created_at else None,
				"event_type": ev.event_type,
				"client_ip": ev.client_ip,
				"account_key": ev.account_key,
				"detail": detail,
			}
		)
	return {
		"period_hours": hours,
		"total": int(total),
		"failed_count": int(sum(by_type.values())),
		"skip": skip,
		"limit": limit,
		"has_more": skip + len(recent) < int(total),
		"by_type": by_type,
		"recent": recent,
	}


def expiring_licenses(db: Session, within_days: int = 30, limit: int = 100) -> dict[str, Any]:
	now = datetime.utcnow()
	horizon = now + timedelta(days=within_days)
	recent_floor = now - timedelta(days=within_days)
	rows = (
		db.query(BusinessPlugin, MarketplacePlugin, Business)
		.join(MarketplacePlugin, MarketplacePlugin.id == BusinessPlugin.plugin_id)
		.join(Business, Business.id == BusinessPlugin.business_id)
		.filter(
			BusinessPlugin.ends_at.isnot(None),
			BusinessPlugin.ends_at <= horizon,
			BusinessPlugin.status.in_(("active", "expired")),
			or_(
				BusinessPlugin.ends_at >= recent_floor,
				BusinessPlugin.status == "active",
			),
		)
		.order_by(BusinessPlugin.ends_at.asc())
		.limit(limit)
		.all()
	)
	return {
		"within_days": within_days,
		"items": [
			{
				"license_id": license_row.id,
				"business_id": business.id,
				"business_name": business.name,
				"plugin_code": plugin.code,
				"plugin_name": getattr(plugin, "name", None) or plugin.code,
				"status": license_row.status,
				"ends_at": license_row.ends_at.isoformat() if license_row.ends_at else None,
				"is_trial": license_row.is_trial,
				"expired": bool(license_row.ends_at and license_row.ends_at < now),
			}
			for license_row, plugin, business in rows
		],
	}
