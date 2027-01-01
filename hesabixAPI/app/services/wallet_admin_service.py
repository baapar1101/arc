from __future__ import annotations

from typing import Any

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from adapters.db.models.business import Business
from adapters.db.models.wallet import WalletAccount, WalletTransaction
from app.core.responses import ApiError


BALANCE_FILTERS = ("funded", "zero", "all")
STATUS_FILTERS = ("active", "suspended")
SORT_OPTIONS = ("balance", "newest")


def _money(value: Any) -> float:
	return float(value or 0)


def _funded_clause():
	return or_(
		WalletAccount.available_balance > 0,
		WalletAccount.pending_balance > 0,
	)


def _zero_clause():
	return and_(
		WalletAccount.available_balance <= 0,
		WalletAccount.pending_balance <= 0,
	)


def _normalize_balance(value: str | None) -> str:
	balance = str(value or "all").strip().lower() or "all"
	if balance not in BALANCE_FILTERS:
		raise ApiError("INVALID_BALANCE_FILTER", "INVALID_BALANCE_FILTER", http_status=400)
	return balance


def _normalize_status(value: str | None) -> str | None:
	status = str(value or "").strip().lower()
	if not status or status == "all":
		return None
	if status not in STATUS_FILTERS:
		raise ApiError("INVALID_WALLET_STATUS", "INVALID_WALLET_STATUS", http_status=400)
	return status


def _normalize_sort(value: str | None) -> str:
	sort = str(value or "newest").strip().lower() or "newest"
	if sort not in SORT_OPTIONS:
		raise ApiError("INVALID_SORT", "INVALID_SORT", http_status=400)
	return sort


def _wallet_query(db: Session):
	return db.query(WalletAccount, Business.name).outerjoin(
		Business, Business.id == WalletAccount.business_id
	)


def _apply_wallet_filters(
	query,
	*,
	search: str | None,
	status: str | None,
	balance: str,
):
	if status:
		query = query.filter(WalletAccount.status == status)
	if balance == "funded":
		query = query.filter(_funded_clause())
	elif balance == "zero":
		query = query.filter(_zero_clause())
	term = str(search or "").strip()
	if term:
		like = f"%{term}%"
		clauses = [Business.name.ilike(like)]
		if term.isdigit():
			number = int(term)
			clauses.extend(
				[
					WalletAccount.business_id == number,
					WalletAccount.id == number,
				]
			)
		query = query.filter(or_(*clauses))
	return query


def _serialize_wallet(account: WalletAccount, business_name: str | None) -> dict[str, Any]:
	return {
		"id": account.id,
		"business_id": account.business_id,
		"business_name": business_name,
		"available_balance": _money(account.available_balance),
		"pending_balance": _money(account.pending_balance),
		"status": account.status,
		"created_at": account.created_at,
		"updated_at": account.updated_at,
	}


def wallet_admin_summary(db: Session) -> dict[str, Any]:
	row = db.query(
		func.count(WalletAccount.id),
		func.coalesce(func.sum(WalletAccount.available_balance), 0),
		func.coalesce(func.sum(WalletAccount.pending_balance), 0),
	).one()
	funded_count = (
		db.query(func.count(WalletAccount.id)).filter(_funded_clause()).scalar() or 0
	)
	zero_count = (
		db.query(func.count(WalletAccount.id)).filter(_zero_clause()).scalar() or 0
	)
	suspended_count = (
		db.query(func.count(WalletAccount.id))
		.filter(WalletAccount.status == "suspended")
		.scalar()
		or 0
	)
	return {
		"wallet_count": int(row[0] or 0),
		"available_balance": _money(row[1]),
		"pending_balance": _money(row[2]),
		"funded_count": int(funded_count),
		"zero_count": int(zero_count),
		"suspended_count": int(suspended_count),
	}


def list_wallets_admin(
	db: Session,
	*,
	limit: int = 50,
	skip: int = 0,
	search: str | None = None,
	status: str | None = None,
	balance: str | None = "all",
	sort: str | None = "newest",
) -> dict[str, Any]:
	limit = max(1, min(200, int(limit)))
	skip = max(0, int(skip))
	balance_filter = _normalize_balance(balance)
	status_filter = _normalize_status(status)
	sort_by = _normalize_sort(sort)

	query = _apply_wallet_filters(
		_wallet_query(db),
		search=search,
		status=status_filter,
		balance=balance_filter,
	)
	total = query.count()
	if sort_by == "balance":
		query = query.order_by(
			WalletAccount.available_balance.desc(),
			WalletAccount.pending_balance.desc(),
			WalletAccount.id.desc(),
		)
	else:
		query = query.order_by(WalletAccount.id.desc())

	rows = query.offset(skip).limit(limit).all()
	items = [_serialize_wallet(account, name) for account, name in rows]
	return {
		"items": items,
		"total": int(total),
		"skip": skip,
		"limit": limit,
		"has_more": skip + len(items) < int(total),
		"filters": {
			"search": str(search or "").strip(),
			"status": status_filter or "all",
			"balance": balance_filter,
			"sort": sort_by,
		},
		"summary": wallet_admin_summary(db),
	}


def _serialize_transaction(tx: WalletTransaction) -> dict[str, Any]:
	amount = _money(tx.amount)
	refundable = (
		tx.status == "succeeded"
		and amount > 0
		and str(tx.type or "") != "refund"
	)
	return {
		"id": tx.id,
		"business_id": tx.business_id,
		"type": tx.type,
		"status": tx.status,
		"amount": amount,
		"fee_amount": _money(tx.fee_amount) if tx.fee_amount is not None else None,
		"description": tx.description,
		"external_ref": tx.external_ref,
		"document_id": tx.document_id,
		"refundable": refundable,
		"created_at": tx.created_at,
		"updated_at": tx.updated_at,
	}


def list_wallet_transactions_admin(
	db: Session,
	business_id: int,
	*,
	limit: int = 50,
	skip: int = 0,
	refundable_only: bool = False,
) -> dict[str, Any]:
	account = (
		db.query(WalletAccount)
		.filter(WalletAccount.business_id == int(business_id))
		.first()
	)
	if account is None:
		raise ApiError("WALLET_NOT_FOUND", "WALLET_NOT_FOUND", http_status=404)

	limit = max(1, min(200, int(limit)))
	skip = max(0, int(skip))
	query = db.query(WalletTransaction).filter(
		WalletTransaction.business_id == int(business_id)
	)
	if refundable_only:
		query = query.filter(
			WalletTransaction.status == "succeeded",
			WalletTransaction.amount > 0,
			WalletTransaction.type != "refund",
		)
	total = query.count()
	items = (
		query.order_by(WalletTransaction.id.desc())
		.offset(skip)
		.limit(limit)
		.all()
	)
	name = (
		db.query(Business.name)
		.filter(Business.id == int(business_id))
		.scalar()
	)
	return {
		"wallet": _serialize_wallet(account, name),
		"items": [_serialize_transaction(tx) for tx in items],
		"total": int(total),
		"skip": skip,
		"limit": limit,
		"has_more": skip + len(items) < int(total),
	}
