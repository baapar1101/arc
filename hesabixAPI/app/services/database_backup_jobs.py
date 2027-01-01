"""Background platform database backups, retention, and schedule."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from adapters.db.models.file_storage import StorageConfig
from adapters.db.models.platform_database_backup import PlatformDatabaseBackup
from adapters.db.session import get_db_session
from app.services.database_backup_service import DatabaseBackupError, DatabaseBackupService
from app.services.job_manager import JobManager
from app.services.system_settings_service import _get_setting_json, _upsert_setting_json

logger = logging.getLogger(__name__)

SCHEDULE_KEY = "platform_database_backup_schedule"
TEHRAN = ZoneInfo("Asia/Tehran")


def default_schedule() -> dict[str, Any]:
	return {
		"enabled": False,
		"frequency": "daily",
		"hour": 3,
		"weekday": 4,
		"retention_count": 7,
		"storage_config_id": None,
		"last_slot": None,
	}


def load_schedule(db: Session) -> dict[str, Any]:
	raw = _get_setting_json(db, SCHEDULE_KEY) or {}
	schedule = default_schedule()
	if isinstance(raw, dict):
		schedule.update({key: raw.get(key, schedule[key]) for key in schedule})
	schedule["enabled"] = bool(schedule.get("enabled"))
	schedule["frequency"] = "weekly" if schedule.get("frequency") == "weekly" else "daily"
	schedule["hour"] = max(0, min(23, int(schedule.get("hour") or 0)))
	schedule["weekday"] = max(0, min(6, int(schedule.get("weekday") or 0)))
	schedule["retention_count"] = max(1, min(60, int(schedule.get("retention_count") or 7)))
	config_id = schedule.get("storage_config_id")
	schedule["storage_config_id"] = str(config_id).strip() if config_id else None
	return schedule


def save_schedule(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
	current = load_schedule(db)
	incoming = dict(payload or {})
	current.update({key: incoming[key] for key in default_schedule() if key in incoming and key != "last_slot"})
	saved = load_schedule_values(current)
	saved["last_slot"] = current.get("last_slot")
	if saved.get("storage_config_id"):
		resolve_destination(db, saved["storage_config_id"])
	_upsert_setting_json(db, SCHEDULE_KEY, saved)
	db.commit()
	return saved


def load_schedule_values(raw: dict[str, Any]) -> dict[str, Any]:
	schedule = default_schedule()
	schedule.update({key: raw.get(key, schedule[key]) for key in schedule})
	schedule["enabled"] = bool(schedule.get("enabled"))
	schedule["frequency"] = "weekly" if schedule.get("frequency") == "weekly" else "daily"
	schedule["hour"] = max(0, min(23, int(schedule.get("hour") or 0)))
	schedule["weekday"] = max(0, min(6, int(schedule.get("weekday") or 0)))
	schedule["retention_count"] = max(1, min(60, int(schedule.get("retention_count") or 7)))
	config_id = schedule.get("storage_config_id")
	schedule["storage_config_id"] = str(config_id).strip() if config_id else None
	return schedule


def next_run_at(schedule: dict[str, Any], now: datetime | None = None) -> str | None:
	if not schedule.get("enabled"):
		return None
	local = (now or datetime.now(TEHRAN)).astimezone(TEHRAN)
	hour = int(schedule["hour"])
	candidate = local.replace(hour=hour, minute=0, second=0, microsecond=0)
	if schedule["frequency"] == "weekly":
		days = (int(schedule["weekday"]) - local.weekday()) % 7
		candidate = candidate + timedelta(days=days)
		if candidate <= local:
			candidate = candidate + timedelta(days=7)
	elif candidate <= local:
		candidate = candidate + timedelta(days=1)
	return candidate.isoformat()


def schedule_slot(schedule: dict[str, Any], now: datetime | None = None) -> str | None:
	"""Return the slot key when a scheduled backup should start, otherwise None."""
	if not schedule.get("enabled"):
		return None
	local = (now or datetime.now(TEHRAN)).astimezone(TEHRAN)
	if local.hour < int(schedule["hour"]):
		return None
	if schedule["frequency"] == "weekly" and local.weekday() != int(schedule["weekday"]):
		return None
	slot = f"{local.date().isoformat()}T{int(schedule['hour']):02d}"
	if schedule.get("last_slot") == slot:
		return None
	return slot


def backup_to_dict(row: PlatformDatabaseBackup) -> dict[str, Any]:
	return {
		"id": row.id,
		"status": row.status,
		"trigger": row.trigger,
		"destination_type": row.destination_type,
		"storage_config_id": row.storage_config_id,
		"filename": row.filename,
		"size_bytes": row.size_bytes,
		"error_message": row.error_message,
		"job_id": row.job_id,
		"downloadable": bool(row.local_path and os.path.isfile(row.local_path) and row.status in {"succeeded", "failed"}),
		"created_at": row.created_at.isoformat() if row.created_at else None,
		"finished_at": row.finished_at.isoformat() if row.finished_at else None,
	}


def resolve_destination(db: Session, storage_config_id: str | None) -> tuple[str, str | None, dict[str, Any]]:
	if not storage_config_id:
		return "local", None, {}
	config = db.query(StorageConfig).filter(StorageConfig.id == storage_config_id, StorageConfig.is_active == True).first()
	if not config:
		raise DatabaseBackupError("مقصد ذخیره‌سازی یافت نشد یا غیرفعال است")
	storage_type = (config.storage_type or "").lower()
	if storage_type not in {"local", "ftp", "s3"}:
		raise DatabaseBackupError("این نوع ذخیره‌سازی برای بکاپ پشتیبانی نمی‌شود")
	data = config.config_data if isinstance(config.config_data, dict) else {}
	return storage_type, config.id, data


def mark_backup_failed(db: Session, row: PlatformDatabaseBackup, message: str) -> None:
	if row.status in {"succeeded", "failed"}:
		return
	row.status = "failed"
	row.error_message = (message or "بکاپ ناموفق بود")[:1000]
	row.finished_at = datetime.utcnow()
	db.commit()
	if row.job_id:
		try:
			JobManager.instance().fail(row.job_id, row.error_message)
		except Exception:
			logger.warning("could not mark backup job failed job_id=%s", row.job_id)


def mark_backup_rq_failure(job, connection, *exc_info) -> None:
	backup_id = None
	if getattr(job, "args", None):
		backup_id = job.args[0]
	if not backup_id:
		return
	message = "بکاپ در worker ناموفق شد"
	if len(exc_info) >= 2 and exc_info[1] is not None:
		message = str(exc_info[1])
	with get_db_session() as db:
		row = db.query(PlatformDatabaseBackup).filter(PlatformDatabaseBackup.id == str(backup_id)).first()
		if row is not None:
			mark_backup_failed(db, row, message)


def reconcile_stale_backups(db: Session) -> None:
	"""بکاپی که worker قبل از اجرا رد کرده یا بیش از حد مانده را failed می‌کند."""
	rows = (
		db.query(PlatformDatabaseBackup)
		.filter(PlatformDatabaseBackup.status.in_(["queued", "running"]))
		.all()
	)
	if not rows:
		return
	from app.core.queue import get_queue_service

	queue = get_queue_service()
	now = datetime.utcnow()
	for row in rows:
		age_seconds = (now - (row.started_at or row.created_at or now)).total_seconds()
		rq_state = None
		if queue and queue.enabled and row.job_id:
			status = queue.get_job_status(row.job_id)
			if status:
				rq_state = status.get("state")
		if rq_state == "failed":
			mark_backup_failed(db, row, (status or {}).get("error") or "کار صف ناموفق شد")
			continue
		if row.status == "queued" and age_seconds > 300 and rq_state not in {"queued", "started", "deferred", "scheduled"}:
			mark_backup_failed(db, row, "بکاپ در صف اجرا نشد")
			continue
		if row.status == "running" and age_seconds > 10800:
			mark_backup_failed(db, row, "زمان اجرای بکاپ به پایان رسید")


def enqueue_backup(
	db: Session,
	*,
	storage_config_id: str | None,
	trigger: str,
	created_by: int | None,
) -> PlatformDatabaseBackup:
	reconcile_stale_backups(db)
	running = (
		db.query(PlatformDatabaseBackup)
		.filter(PlatformDatabaseBackup.status.in_(["queued", "running"]))
		.first()
	)
	if running:
		raise DatabaseBackupError("یک بکاپ دیگر در حال اجراست")
	destination_type, config_id, _ = resolve_destination(db, storage_config_id)
	service = DatabaseBackupService(db)
	filename = service.get_backup_filename(compress=True)
	job_id = JobManager.instance().create("بکاپ دیتابیس در صف")
	row = PlatformDatabaseBackup(
		status="queued",
		trigger=trigger,
		destination_type=destination_type,
		storage_config_id=config_id,
		filename=filename,
		job_id=job_id,
		created_by=created_by,
		created_at=datetime.utcnow(),
	)
	db.add(row)
	db.commit()
	db.refresh(row)

	from app.core.queue import QUEUE_BACKUP, get_queue_service

	queue = get_queue_service()
	queued = None
	if queue and queue.enabled:
		queued = queue.enqueue(
			run_platform_database_backup,
			row.id,
			queue_name=QUEUE_BACKUP,
			timeout=10800,
			result_ttl=86400,
			job_id=job_id,
			on_failure=mark_backup_rq_failure,
		)
		if queued is None:
			mark_backup_failed(db, row, "ثبت بکاپ در صف انجام نشد")
			raise DatabaseBackupError("ثبت بکاپ در صف انجام نشد")
	if queued is None:
		import threading

		threading.Thread(target=run_platform_database_backup, args=(row.id,), daemon=True).start()
	return row


def run_platform_database_backup(backup_id: str) -> None:
	jm = JobManager.instance()
	with get_db_session() as db:
		row = db.query(PlatformDatabaseBackup).filter(PlatformDatabaseBackup.id == backup_id).first()
		if row is None:
			return
		job_id = row.job_id or ""
		row.status = "running"
		row.started_at = datetime.utcnow()
		db.commit()
		if job_id:
			jm.start(job_id, "در حال تهیه بکاپ دیتابیس")
			jm.update(job_id, 10, "در حال تهیه بکاپ دیتابیس")
		try:
			service = DatabaseBackupService(db)
			path = service.dump_database_to_file(row.filename)
			row.local_path = path
			row.size_bytes = os.path.getsize(path)
			if job_id:
				jm.update(job_id, 70, "بکاپ ساخته شد")
			if row.destination_type in {"ftp", "s3"} and row.storage_config_id:
				_, _, config_data = resolve_destination(db, row.storage_config_id)
				remote_name = f"database-backups/{row.filename}"
				if row.destination_type == "s3":
					from app.services.s3_storage_service import s3_object_key, upload_s3_file

					key = s3_object_key(config_data, remote_name)
					upload_s3_file(config_data, key, path)
					row.remote_key = key
				else:
					from app.services.ftp_storage_service import ftp_remote_file_path, upload_ftp_file

					remote_path = ftp_remote_file_path(config_data, row.filename)
					upload_ftp_file(config_data, remote_path, path)
					row.remote_key = remote_path
				if job_id:
					jm.update(job_id, 90, "بکاپ به مقصد منتقل شد")
			row.status = "succeeded"
			row.finished_at = datetime.utcnow()
			row.error_message = None
			db.commit()
			apply_retention(db, load_schedule(db)["retention_count"])
			if job_id:
				jm.succeed(job_id, {"backup_id": row.id, "filename": row.filename, "size_bytes": row.size_bytes})
		except Exception as exc:
			logger.exception("platform_database_backup_failed backup_id=%s", backup_id)
			row.status = "failed"
			row.error_message = str(exc)[:1000]
			row.finished_at = datetime.utcnow()
			db.commit()
			if job_id:
				jm.fail(job_id, str(exc))


def apply_retention(db: Session, keep: int) -> None:
	rows = (
		db.query(PlatformDatabaseBackup)
		.filter(PlatformDatabaseBackup.status == "succeeded")
		.order_by(PlatformDatabaseBackup.created_at.desc())
		.all()
	)
	for row in rows[keep:]:
		delete_backup_files(db, row)
		db.delete(row)
	db.commit()


def delete_backup_files(db: Session, row: PlatformDatabaseBackup) -> None:
	if row.local_path and os.path.isfile(row.local_path):
		try:
			os.remove(row.local_path)
		except OSError:
			logger.warning("could not delete backup file %s", row.local_path)
	if row.remote_key and row.storage_config_id and row.destination_type in {"ftp", "s3"}:
		config = db.query(StorageConfig).filter(StorageConfig.id == row.storage_config_id).first()
		data = config.config_data if config and isinstance(config.config_data, dict) else {}
		try:
			if row.destination_type == "s3":
				from app.services.s3_storage_service import delete_s3_object

				delete_s3_object(data, row.remote_key)
			else:
				from app.services.ftp_storage_service import delete_ftp_object

				delete_ftp_object(data, row.remote_key)
		except Exception:
			logger.warning("could not delete remote backup %s", row.remote_key)


def maybe_enqueue_scheduled_backup() -> None:
	with get_db_session() as db:
		schedule = load_schedule(db)
		slot = schedule_slot(schedule)
		if not slot:
			return
		reconcile_stale_backups(db)
		running = (
			db.query(PlatformDatabaseBackup)
			.filter(PlatformDatabaseBackup.status.in_(["queued", "running"]))
			.first()
		)
		if running:
			return
		enqueue_backup(
			db,
			storage_config_id=schedule.get("storage_config_id"),
			trigger="schedule",
			created_by=None,
		)
		schedule["last_slot"] = slot
		_upsert_setting_json(db, SCHEDULE_KEY, schedule)
		db.commit()


async def database_backup_schedule_loop(interval_seconds: int = 60) -> None:
	while True:
		try:
			await asyncio.to_thread(maybe_enqueue_scheduled_backup)
		except Exception:
			logger.exception("database_backup_schedule_loop_failed")
		await asyncio.sleep(interval_seconds)
