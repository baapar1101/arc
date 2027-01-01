from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from adapters.db.models.auth_security_event import AuthSecurityEvent
from adapters.db.models.business import Business, BusinessField, BusinessType
from adapters.db.models.file_storage import FileStorage
from adapters.db.repositories.user_repo import fill_signup_buckets
from app.services.admin_operations_service import (
	failed_login_report,
	inactive_businesses_report,
	storage_usage_report,
)


def test_fill_signup_buckets_includes_empty_days() -> None:
	start = datetime(2027, 1, 1)
	end = datetime(2027, 1, 4)
	counted = {datetime(2027, 1, 2): 3}
	rows = fill_signup_buckets(counted, start, end, "day")
	assert rows == [
		(datetime(2027, 1, 1), 0),
		(datetime(2027, 1, 2), 3),
		(datetime(2027, 1, 3), 0),
	]


@pytest.fixture()
def db() -> Session:
	engine = create_engine("sqlite:///:memory:")
	Business.__table__.create(engine)
	FileStorage.__table__.create(engine)
	AuthSecurityEvent.__table__.create(engine)
	factory = sessionmaker(bind=engine)
	session = factory()
	now = datetime(2027, 1, 1, 12, 0, 0)
	session.add_all(
		[
			Business(
				id=1,
				name="Alpha Shop",
				business_type=BusinessType.SHOP,
				business_field=BusinessField.TRADING,
				owner_id=1,
				created_at=now,
				updated_at=now,
			),
			Business(
				id=2,
				name="Quiet Cafe",
				business_type=BusinessType.SHOP,
				business_field=BusinessField.SERVICE,
				owner_id=1,
				created_at=now - timedelta(days=120),
				updated_at=now - timedelta(days=120),
			),
			Business(
				id=3,
				name="Busy Studio",
				business_type=BusinessType.COMPANY,
				business_field=BusinessField.SERVICE,
				owner_id=1,
				created_at=now,
				updated_at=now,
			),
		]
	)
	session.add_all(
		[
			FileStorage(
				id="f1",
				original_name="a.bin",
				stored_name="a.bin",
				file_path="/a.bin",
				file_size=1000,
				mime_type="application/octet-stream",
				storage_type="local",
				uploaded_by=1,
				business_id=1,
				module_context="accounting",
				is_active=True,
				is_temporary=False,
				is_verified=False,
				is_marked_for_deletion=False,
			),
			FileStorage(
				id="f2",
				original_name="b.bin",
				stored_name="b.bin",
				file_path="/b.bin",
				file_size=4000,
				mime_type="application/octet-stream",
				storage_type="local",
				uploaded_by=1,
				business_id=3,
				module_context="accounting",
				is_active=True,
				is_temporary=False,
				is_verified=False,
				is_marked_for_deletion=False,
			),
			AuthSecurityEvent(
				id=1,
				created_at=datetime.utcnow() - timedelta(hours=1),
				event_type="login_success",
				client_ip="1.1.1.1",
			),
			AuthSecurityEvent(
				id=2,
				created_at=datetime.utcnow() - timedelta(hours=2),
				event_type="login_password_failed",
				client_ip="8.8.8.8",
			),
			AuthSecurityEvent(
				id=3,
				created_at=datetime.utcnow() - timedelta(hours=3),
				event_type="captcha_failed",
				client_ip="9.9.9.9",
			),
		]
	)
	session.commit()
	try:
		yield session
	finally:
		session.close()


def test_storage_report_pages_and_totals(db: Session) -> None:
	data = storage_usage_report(db, limit=1, skip=0)
	assert data["total"] == 2
	assert data["total_files"] == 2
	assert data["total_bytes"] == 5000
	assert data["has_more"] is True
	assert data["items"][0]["business_id"] == 3

	search = storage_usage_report(db, search="Alpha")
	assert [item["business_id"] for item in search["items"]] == [1]


def test_inactive_businesses_report_counts_all_matches(db: Session) -> None:
	data = inactive_businesses_report(db, days=90, limit=10)
	assert data["total"] == 1
	assert data["items"][0]["name"] == "Quiet Cafe"


def test_failed_login_report_ignores_success_events(db: Session) -> None:
	data = failed_login_report(db, hours=24, limit=1, skip=0)
	assert data["failed_count"] == 2
	assert data["total"] == 2
	assert data["has_more"] is True
	assert data["recent"][0]["event_type"] == "login_password_failed"
	assert "login_success" not in data["by_type"]
