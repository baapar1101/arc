from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from adapters.db.models.wallet import WalletAccount, WalletTransaction
from app.core.responses import ApiError
from app.services.wallet_admin_service import (
	list_wallet_transactions_admin,
	list_wallets_admin,
)


@pytest.fixture()
def db() -> Session:
	engine = create_engine("sqlite:///:memory:")
	WalletAccount.__table__.create(engine)
	WalletTransaction.__table__.create(engine)
	with engine.begin() as connection:
		connection.execute(
			text(
				"CREATE TABLE businesses ("
				"id INTEGER PRIMARY KEY, "
				"name VARCHAR(255) NOT NULL"
				")"
			)
		)
		connection.execute(
			text(
				"INSERT INTO businesses (id, name) VALUES "
				"(1, 'Alpha Shop'), (2, 'Zero Cafe'), (3, 'Pending Studio'), (4, 'Held Market')"
			)
		)
	factory = sessionmaker(bind=engine)
	session = factory()
	now = datetime(2027, 1, 1, 12, 0, 0)
	session.add_all(
		[
			WalletAccount(
				id=11,
				business_id=1,
				available_balance=1500,
				pending_balance=0,
				status="active",
				created_at=now,
				updated_at=now,
			),
			WalletAccount(
				id=12,
				business_id=2,
				available_balance=0,
				pending_balance=0,
				status="active",
				created_at=now,
				updated_at=now,
			),
			WalletAccount(
				id=13,
				business_id=3,
				available_balance=0,
				pending_balance=250,
				status="active",
				created_at=now,
				updated_at=now,
			),
			WalletAccount(
				id=14,
				business_id=4,
				available_balance=80,
				pending_balance=0,
				status="suspended",
				created_at=now,
				updated_at=now,
			),
			WalletTransaction(
				id=101,
				business_id=1,
				type="top_up",
				status="succeeded",
				amount=1500,
				description="شارژ",
				created_at=now,
				updated_at=now,
			),
			WalletTransaction(
				id=102,
				business_id=1,
				type="refund",
				status="succeeded",
				amount=100,
				description="استرداد قبلی",
				created_at=now,
				updated_at=now,
			),
			WalletTransaction(
				id=103,
				business_id=1,
				type="customer_payment",
				status="pending",
				amount=40,
				created_at=now,
				updated_at=now,
			),
		]
	)
	session.commit()
	try:
		yield session
	finally:
		session.close()


def test_default_list_includes_zero_balances(db: Session) -> None:
	data = list_wallets_admin(db, limit=20, skip=0)
	assert data["total"] == 4
	assert {item["business_id"] for item in data["items"]} == {1, 2, 3, 4}
	assert data["summary"]["wallet_count"] == 4
	assert data["summary"]["funded_count"] == 3
	assert data["summary"]["zero_count"] == 1
	assert data["summary"]["available_balance"] == 1580
	assert data["summary"]["pending_balance"] == 250


def test_funded_filter_hides_zero_balances(db: Session) -> None:
	data = list_wallets_admin(db, balance="funded", sort="balance")
	assert data["total"] == 3
	assert [item["business_id"] for item in data["items"]] == [1, 4, 3]
	assert all(
		item["available_balance"] > 0 or item["pending_balance"] > 0
		for item in data["items"]
	)


def test_zero_filter_and_status_and_search(db: Session) -> None:
	zero = list_wallets_admin(db, balance="zero")
	assert [item["business_id"] for item in zero["items"]] == [2]

	suspended = list_wallets_admin(db, status="suspended", balance="all")
	assert [item["business_id"] for item in suspended["items"]] == [4]

	search = list_wallets_admin(db, search="Alpha", balance="all")
	assert [item["business_id"] for item in search["items"]] == [1]

	by_id = list_wallets_admin(db, search="3", balance="all")
	assert [item["business_id"] for item in by_id["items"]] == [3]


def test_pagination_reports_total_and_has_more(db: Session) -> None:
	first = list_wallets_admin(db, balance="funded", sort="newest", limit=2, skip=0)
	second = list_wallets_admin(db, balance="funded", sort="newest", limit=2, skip=2)
	assert first["total"] == 3
	assert first["has_more"] is True
	assert len(first["items"]) == 2
	assert second["has_more"] is False
	assert len(second["items"]) == 1
	assert {item["id"] for item in first["items"] + second["items"]} == {11, 13, 14}


def test_invalid_filters_are_rejected(db: Session) -> None:
	with pytest.raises(ApiError):
		list_wallets_admin(db, balance="empty")
	with pytest.raises(ApiError):
		list_wallets_admin(db, status="closed")
	with pytest.raises(ApiError):
		list_wallets_admin(db, sort="name")


def test_transactions_mark_refundable_rows(db: Session) -> None:
	data = list_wallet_transactions_admin(db, 1, limit=20)
	assert data["wallet"]["business_name"] == "Alpha Shop"
	assert data["total"] == 3
	refundable = [item["id"] for item in data["items"] if item["refundable"]]
	assert refundable == [101]

	only = list_wallet_transactions_admin(db, 1, refundable_only=True)
	assert [item["id"] for item in only["items"]] == [101]


def test_missing_wallet_transactions_raise(db: Session) -> None:
	with pytest.raises(ApiError):
		list_wallet_transactions_admin(db, 99)
