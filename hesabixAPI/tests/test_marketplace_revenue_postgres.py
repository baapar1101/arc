"""Opt-in integration tests for the marketplace on a dedicated migrated PostgreSQL database."""

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier, Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from adapters.api.v1.admin.marketplace import router as admin_router
from adapters.api.v1.marketplace import router
from adapters.api.v1.wallet import router as wallet_router
from adapters.db.models.account import Account
from adapters.db.models.api_key import ApiKey
from adapters.db.models.business import Business, BusinessField, BusinessType
from adapters.db.models.business_currency_rate import BusinessCurrencyRate
from adapters.db.models.currency import BusinessCurrency, Currency
from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from adapters.db.models.fiscal_year import FiscalYear
from adapters.db.models.marketplace import (
    BusinessPlugin,
    MarketplaceInvoice,
    MarketplaceOrder,
    MarketplacePlugin,
    MarketplacePluginPlan,
)
from adapters.db.models.marketplace_revenue_posting import MarketplaceRevenuePosting
from adapters.db.models.user import User
from adapters.db.models.wallet import WalletAccount, WalletTransaction
from adapters.db.session import SessionLocal, engine
from app.core.i18n import get_translator
from app.core.responses import ApiError
from app.core.security import hash_api_key
from app.core.settings import Settings, get_settings
from app.services import fiscal_year_rollback_service, marketplace_service, year_end_closing_service
from app.services import marketplace_revenue_posting_service as posting
from app.services.business_service import get_business_delete_info
from app.services.receipt_payment_service import delete_receipt_payment, update_receipt_payment
from app.services.wallet_service import (
    _get_wallet_account_for_update,
    raise_if_protected_wallet_document,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("HESABIX_MARKETPLACE_REVENUE_PG_TEST") != "1",
    reason="requires the isolated marketplace PostgreSQL fixture",
)
ADMIN = "/admin/marketplace"
API_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def market():
    settings = get_settings()
    assert (settings.db_host, settings.db_port, settings.db_name) == (
        "127.0.0.1", 55487, "marketplace_revenue_validation",
    )
    alembic_config = Config(str(API_ROOT / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(API_ROOT / "migrations"))
    heads = set(ScriptDirectory.from_config(alembic_config).get_heads())
    with engine.connect() as conn:
        target = conn.execute(text("""
            SELECT current_database(), host(inet_server_addr()), inet_server_port(),
                   current_setting('server_version')
        """)).one()
        assert target[:3] == (settings.db_name, settings.db_host, settings.db_port)
        revisions = set(conn.scalars(text("SELECT version_num FROM alembic_version")))
        assert revisions == heads
        print(f"PostgreSQL fixture {target}, revisions={sorted(revisions)}")
    app = FastAPI()
    app.include_router(router)
    app.include_router(admin_router)
    app.include_router(wallet_router)
    tag = uuid4().hex[:10]
    token = {role: f"{tag}-{role}-{uuid4().hex}" for role in ("admin", "buyer")}
    with SessionLocal.begin() as db:
        irr = db.scalar(select(Currency).where(Currency.code == "IRR"))
        usd = db.scalar(select(Currency).where(Currency.code == "USD"))
        plugin = db.scalar(select(MarketplacePlugin).where(MarketplacePlugin.code == "quick_sales"))
        plan = db.scalar(select(MarketplacePluginPlan).filter_by(plugin_id=plugin.id, period="monthly"))
        assert plan.price == 2_000_000 and plan.currency_id == irr.id
        original_recipient = plugin.revenue_business_id
        for role, key in token.items():
            user = User(
                email=f"{tag}-{role}@example.test", password_hash="synthetic",
                referral_code=uuid4().hex[:10], app_permissions={"superadmin": role == "admin"},
            )
            db.add(user)
            db.flush()
            db.add(ApiKey(user_id=user.id, key_type="session", key_hash=hash_api_key(key)))
            if role == "buyer":
                buyer_user_id = user.id
        quick, monthly, currency, other_currency = plugin.id, plan.id, irr.id, usd.id
    with TestClient(app, headers={"Authorization": f"ApiKey {token['admin']}"}) as admin, TestClient(
        app, headers={"Authorization": f"ApiKey {token['buyer']}"}
    ) as buyer:
        yield admin, buyer, buyer_user_id, quick, monthly, currency, other_currency
    with SessionLocal.begin() as db:
        db.get(MarketplacePlugin, quick).revenue_business_id = original_recipient


def business(market, balance):
    _, _, owner_id, _, _, currency_id, _ = market
    with SessionLocal.begin() as db:
        row = Business(
            name="Revenue test " + uuid4().hex[:8], owner_id=owner_id,
            business_type=BusinessType.SHOP, business_field=BusinessField.TRADING,
            default_currency_id=currency_id,
        )
        db.add(row)
        db.flush()
        if balance is not None:
            db.add(WalletAccount(business_id=row.id, available_balance=balance))
        return row.id, row.name


def data(response):
    return response.raise_for_status().json()["data"]


def configure(admin, plugin, code):
    return data(admin.put(f"{ADMIN}/plugins/{plugin}", json={"revenue_business_code": code}))


def another_plugin(market, recipient, amount, *, foreign=False, trial=False):
    admin, _, _, _, _, currency_id, other_currency_id = market
    plugin = data(admin.post(f"{ADMIN}/plugins", json={
        "code": "revenue-" + uuid4().hex[:10], "name": "Revenue test plugin",
        "revenue_business_code": recipient, "trial_allowed": trial, "trial_days": 14 if trial else None,
    }))
    plan = data(admin.post(f"{ADMIN}/plugins/{plugin['id']}/plans", json={
        "period": "monthly", "price": amount, "currency_id": other_currency_id if foreign else currency_id,
    }))
    return plugin["id"], plan["id"]


def purchase(client, payer, plugin, plan, **extra):
    return client.post(
        f"/marketplace/business/{payer}/purchase", json={"plugin_id": plugin, "plan_id": plan, **extra},
    )


def balances(*ids):
    with SessionLocal() as db:
        accounts = db.scalars(select(WalletAccount).where(WalletAccount.business_id.in_(ids))).all()
        found = {account.business_id: account.available_balance for account in accounts}
        return tuple(found.get(id_) for id_ in ids)


def financial_state(payer, plugin, *wallets):
    with SessionLocal() as db:
        credits = db.scalars(select(WalletTransaction).where(WalletTransaction.business_id.in_(wallets))).all()
        orders = db.scalars(select(MarketplaceOrder).filter_by(business_id=payer, plugin_id=plugin)).all()
        invoices = db.scalars(select(MarketplaceInvoice).where(
            MarketplaceInvoice.order_id.in_([order.id for order in orders])
        )).all()
        license_ = db.scalar(select(BusinessPlugin).filter_by(business_id=payer, plugin_id=plugin))
        return (
            sorted((tx.id, tx.type, tx.amount, tx.status) for tx in credits),
            sorted((order.id, order.status, order.revenue_wallet_transaction_id) for order in orders),
            sorted((invoice.id, invoice.status) for invoice in invoices),
            None if license_ is None else (license_.id, license_.status, license_.ends_at, license_.is_trial),
        )


def verify_paid(result, recipient, amount):
    with SessionLocal() as db:
        order = db.get(MarketplaceOrder, result["order_id"])
        invoice = db.get(MarketplaceInvoice, order.invoice_id)
        debit = db.get(WalletTransaction, order.wallet_transaction_id)
        license_ = db.scalar(select(BusinessPlugin).filter_by(business_id=order.business_id, plugin_id=order.plugin_id))
        assert order.status == invoice.status == "paid"
        assert db.get(Currency, order.currency_id).code == db.get(Currency, invoice.currency_id).code == "IRR"
        assert (debit.id, debit.business_id, debit.type, debit.status) == (
            result["wallet_transaction_id"], order.business_id, "plugin_purchase", "succeeded",
        )
        assert debit.amount == order.total_price == invoice.total == amount
        assert license_.status == "active" and not license_.is_trial
        assert order.revenue_business_id == recipient
        assert (order.revenue_wallet_transaction_id is None) == (recipient is None)
        if recipient is not None:
            credit = db.get(WalletTransaction, order.revenue_wallet_transaction_id)
            assert (credit.business_id, credit.type, credit.status, credit.amount, credit.external_ref) == (
                recipient, "marketplace_plugin_revenue", "succeeded", debit.amount, str(order.id),
            )
            assert json.loads(credit.extra_info) == {"marketplace_order_id": order.id, "debit_transaction_id": debit.id}
        print(f"order={order.id} invoice={invoice.id} debit={debit.id} "
              f"credit={order.revenue_wallet_transaction_id} destination={recipient} "
              f"amount={debit.amount} order={order.status} license={license_.id}/{license_.status}")
        return license_.id, order.revenue_wallet_transaction_id


@pytest.fixture
def capture_postings(monkeypatch, market):
    monkeypatch.delenv("MARKETPLACE_REVENUE_ACCOUNTING_ENABLED", raising=False)
    monkeypatch.delenv("MARKETPLACE_REVENUE_ACCOUNTING_RECIPIENT_IDS", raising=False)
    defaults = Settings(_env_file=None)
    settings = get_settings()
    monkeypatch.setattr(settings, "marketplace_revenue_accounting_enabled", defaults.marketplace_revenue_accounting_enabled)
    monkeypatch.setattr(settings, "marketplace_revenue_accounting_recipient_ids", defaults.marketplace_revenue_accounting_recipient_ids)
    with SessionLocal.begin() as db:
        for code, account_type in (
            ("10205", "asset"), ("50001", "revenue"),
            ("30101", "equity"), ("30106", "equity"), ("80301", "equity"),
        ):
            ids = db.scalars(select(Account.id).where(Account.business_id.is_(None), Account.code == code)).all()
            assert len(ids) <= 1
            if not ids:
                db.add(Account(name=f"Test account {code}", code=code, account_type=account_type))


@pytest.fixture
def wallet_transfers_only(monkeypatch):
    monkeypatch.setattr(get_settings(), "marketplace_revenue_accounting_enabled", False)


def add_fiscal_year(recipient, start, end, *, current=True):
    with SessionLocal.begin() as db:
        row = FiscalYear(business_id=recipient, title="Posting test", start_date=start, end_date=end, is_last=current)
        db.add(row)
        db.flush()
        return row.id


def assert_posted_document(recipient, credit_id, fiscal_id, amount, description, base_amount=None):
    with SessionLocal() as db:
        job = db.get(MarketplaceRevenuePosting, credit_id)
        credit = db.get(WalletTransaction, credit_id)
        assert job.status == "posted" and job.error_code is None
        doc = db.get(Document, credit.document_id)
        assert (doc.business_id, doc.fiscal_year_id, doc.currency_id, doc.document_type) == (
            recipient, fiscal_id, job.currency_id, "receipt",
        )
        assert doc.document_date == job.paid_at.date()
        assert description in doc.description and str(job.order_id) in doc.description
        assert doc.extra_info["locked"] is True and doc.extra_info["wallet_transaction_id"] == credit_id
        assert not db.get(User, doc.created_by_user_id).is_active
        lines = db.execute(select(
            Account.code, DocumentLine.debit, DocumentLine.credit, DocumentLine.debit_base, DocumentLine.credit_base,
        ).join(DocumentLine, DocumentLine.account_id == Account.id).where(DocumentLine.document_id == doc.id)).all()
        assert sorted(lines) == [
            ("10205", amount, 0, amount if base_amount is None else base_amount, 0),
            ("50001", 0, amount, 0, amount if base_amount is None else base_amount),
        ]
        assert db.query(Document).filter_by(business_id=recipient, document_type="receipt").count() == 1
        return doc.id


def test_revenue_posting_is_durable_and_uses_purchase_snapshot(market, capture_postings, monkeypatch):
    admin, buyer, owner, plugin, plan, _, _ = market
    baseline_payer, _ = business(market, 8_000_000)
    baseline_recipient, _ = business(market, 100_000)
    configure(admin, plugin, baseline_recipient)
    with monkeypatch.context() as patch:
        patch.setattr(get_settings(), "marketplace_revenue_accounting_enabled", False)
        baseline = data(purchase(buyer, baseline_payer, plugin, plan))
    _, baseline_credit_id = verify_paid(baseline, baseline_recipient, 2_000_000)
    with SessionLocal() as db:
        assert db.get(MarketplaceRevenuePosting, baseline_credit_id) is None
        assert db.get(WalletTransaction, baseline_credit_id).document_id is None
    assert balances(baseline_payer, baseline_recipient) == (6_000_000, 2_100_000)
    print(f"baseline credit={baseline_credit_id} document=None wallets={balances(baseline_payer, baseline_recipient)}")
    payer, _ = business(market, 8_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today, today + timedelta(days=365))
    configure(admin, plugin, recipient)
    result = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(result, recipient, 2_000_000)
    with SessionLocal() as db:
        job = db.get(MarketplaceRevenuePosting, credit_id)
        assert job is not None and job.status == "pending"
        assert db.get(WalletTransaction, credit_id).document_id is None
        name = db.get(MarketplacePlugin, plugin).name
        assert get_business_delete_info(db, recipient, owner)["restrictions"]["can_delete"]
    configure(admin, plugin, None)

    workers = Barrier(2)
    def run_worker():
        workers.wait(timeout=10)
        return posting.process_marketplace_revenue_once()
    with ThreadPoolExecutor(max_workers=2) as pool:
        runs = [pool.submit(run_worker), pool.submit(run_worker)]
        assert sum(run.result() for run in runs) >= 1
    doc_id = assert_posted_document(recipient, credit_id, fiscal_id, 2_000_000, name)
    with SessionLocal() as db:
        assert db.get(MarketplaceRevenuePosting, credit_id).attempts == 1
        restrictions = get_business_delete_info(db, recipient, owner)["restrictions"]
        assert restrictions["can_delete"] and restrictions["locked_documents_count"] == 0
        with pytest.raises(ApiError) as edit_error:
            update_receipt_payment(db, doc_id, owner, {"description": "changed"})
        with pytest.raises(ApiError) as delete_error:
            delete_receipt_payment(db, doc_id)
        with pytest.raises(ApiError) as wallet_error:
            raise_if_protected_wallet_document(db, doc_id)
        assert edit_error.value.code == "DOCUMENT_LOCKED"
        assert delete_error.value.code == "DOCUMENT_LOCKED"
        assert wallet_error.value.code == "DOCUMENT_HAS_WALLET_TRANSACTIONS"
    with SessionLocal.begin() as db:
        db.add(Document(
            business_id=recipient, fiscal_year_id=fiscal_id, code="manual-lock-test",
            currency_id=market[5], created_by_user_id=owner, document_date=today,
            document_type="manual", extra_info={"locked": True},
        ))
    with SessionLocal() as db:
        restrictions = get_business_delete_info(db, recipient, owner)["restrictions"]
        assert not restrictions["can_delete"] and restrictions["locked_documents_count"] == 1
    with SessionLocal.begin() as db:
        assert marketplace_service._credit_marketplace_revenue(
            db, result["order_id"], _get_wallet_account_for_update(db, recipient),
        ) == credit_id
    wallet = data(buyer.get(f"/businesses/{recipient}/wallet/transactions"))
    assert wallet[0]["document_id"] == doc_id and wallet[0]["accounting_posting"]["status"] == "posted"
    assert balances(payer, recipient) == (6_000_000, 2_100_000)
    print(f"posting={credit_id} document={doc_id} amounts=2000000 wallets={balances(payer, recipient)}")


def test_ended_fiscal_year_buy_succeeds_and_same_credit_posts_after_new_year(market, capture_postings):
    admin, buyer, _, _, _, _, _ = market
    payer, _ = business(market, 8_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    old_year_id = add_fiscal_year(recipient, today - timedelta(days=365), today - timedelta(days=1))
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    data(admin.put(f"{ADMIN}/plugins/{plugin}", json={"name": "حسابداری پیشرفته"}))
    result = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(result, recipient, 2_000_000)
    data(admin.put(f"{ADMIN}/plugins/{plugin}", json={"name": "نام تازه"}))
    assert posting.process_marketplace_revenue_once()
    path = f"/businesses/{recipient}/wallet/marketplace-revenue/postings"
    pending = data(buyer.get(path))
    assert pending["summary"][0]["amount"] == "2000000.00"
    assert pending["items"][0]["reason_code"] == "MARKETPLACE_YEAR_UNAVAILABLE"
    assert pending["items"][0]["order_id"] == result["order_id"]
    assert buyer.post(f"/businesses/{payer}/wallet/marketplace-revenue/postings/{credit_id}/retry").status_code == 404
    with SessionLocal.begin() as db:
        db.get(FiscalYear, old_year_id).is_last = False
    new_year_id = add_fiscal_year(recipient, today, today + timedelta(days=364))
    assert data(buyer.post(f"{path}/{credit_id}/retry")) == {"queued": True}
    assert posting.process_marketplace_revenue_once()
    assert_posted_document(recipient, credit_id, new_year_id, 2_000_000, "حسابداری پیشرفته")
    assert data(buyer.get(path)) == {"items": [], "summary": []}
    assert balances(payer, recipient) == (6_000_000, 2_100_000)


def test_posting_failure_rolls_back_document_then_retries_with_same_credit(market, capture_postings, monkeypatch):
    _, buyer, _, _, _, _, _ = market
    payer, _ = business(market, 4_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today, today + timedelta(days=365))
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    result = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(result, recipient, 2_000_000)
    with monkeypatch.context() as patch:
        patch.setattr(posting, "stamp_document_lines_fx_base", lambda *args, **kwargs: 0)
        assert posting.process_marketplace_revenue_once()
    with SessionLocal() as db:
        assert db.get(MarketplaceRevenuePosting, credit_id).error_code == "MARKETPLACE_POSTING_FAILED"
        assert db.get(WalletTransaction, credit_id).document_id is None
        assert db.query(Document).filter_by(business_id=recipient).count() == 0
    assert balances(payer, recipient) == (2_000_000, 2_100_000)
    assert posting.process_marketplace_revenue_once() is False
    with SessionLocal.begin() as db:
        assert posting.retry_marketplace_revenue(db, recipient, credit_id)
    assert posting.process_marketplace_revenue_once()
    assert_posted_document(recipient, credit_id, fiscal_id, 2_000_000, "Revenue test plugin")


def test_closed_period_stays_for_review_and_posting_respects_closing_lock(market, capture_postings):
    _, buyer, owner, _, _, irr, _ = market
    payer, _ = business(market, 4_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today, today + timedelta(days=365))
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    result = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(result, recipient, 2_000_000)
    with SessionLocal.begin() as db:
        with pytest.raises(ApiError) as failure:
            posting.assert_marketplace_revenue_ready_to_close(db, recipient, today, today)
        assert failure.value.code == "MARKETPLACE_REVENUE_PENDING_AT_CLOSE"
        assert failure.value.details["marketplace_revenue_pending"][0]["amount"] == "2000000.00"
        assert posting.process_marketplace_revenue_once()
        assert db.get(WalletTransaction, credit_id).document_id is None
        db.get(FiscalYear, fiscal_id).is_last = False
        db.add(Document(
            business_id=recipient, fiscal_year_id=fiscal_id, code="test-closed", currency_id=irr,
            created_by_user_id=owner, document_date=today, document_type="year_end_closing",
        ))
        db.get(MarketplaceRevenuePosting, credit_id).available_at = datetime.now(UTC)
    assert posting.process_marketplace_revenue_once()
    with SessionLocal.begin() as db:
        job = db.get(MarketplaceRevenuePosting, credit_id)
        assert (job.status, job.error_code) == ("review", "MARKETPLACE_PERIOD_CLOSED")
        assert not posting.retry_marketplace_revenue(db, recipient, credit_id)
        assert db.get(WalletTransaction, credit_id).document_id is None
    assert balances(payer, recipient) == (2_000_000, 2_100_000)


def test_year_end_closing_includes_revenue_and_respects_payment_date(market, capture_postings, monkeypatch):
    _, buyer, owner, _, _, _, _ = market
    payer, _ = business(market, 4_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today - timedelta(days=350), today)
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    result = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(result, recipient, 2_000_000)

    async def backup_stub(*args, **kwargs):
        return {"success": True}

    monkeypatch.setattr(year_end_closing_service, "_create_backup_before_closing", backup_stub)
    closing_options = {"auto_create_opening_balance": False, "document_relocation_basis": "registered_at"}
    with SessionLocal() as db:
        with pytest.raises(ApiError) as invalid_dates:
            asyncio.run(year_end_closing_service.close_fiscal_year(
                db, recipient, fiscal_id, owner, "Invalid successor",
                new_fiscal_year_start_date=today,
                new_fiscal_year_end_date=today + timedelta(days=364),
                **closing_options,
            ))
        assert invalid_dates.value.code == "INVALID_START_DATE"
        assert not db.scalar(select(Document.id).where(
            Document.fiscal_year_id == fiscal_id, Document.document_type == "year_end_closing",
        ))
    with SessionLocal() as db:
        with pytest.raises(ApiError) as failure:
            asyncio.run(year_end_closing_service.close_fiscal_year(
                db, recipient, fiscal_id, owner, "Next period", **closing_options,
            ))
        assert failure.value.code == "MARKETPLACE_REVENUE_PENDING_AT_CLOSE"
    assert posting.process_marketplace_revenue_once()
    document_id = assert_posted_document(recipient, credit_id, fiscal_id, 2_000_000, "Revenue test plugin")
    with SessionLocal.begin() as db:
        # A document for the closing day can be processed after that day.
        db.get(Document, document_id).registered_at = datetime.now(UTC) + timedelta(days=1)
    with SessionLocal() as db:
        preview = year_end_closing_service.preview_year_end_closing(
            db, recipient, fiscal_id, document_relocation_basis="registered_at",
        )
        assert preview["summary"]["total_revenue"] == 2_000_000
        assert preview["closing_options"]["post_cutoff_documents_to_relocate"] == 0
        closed = asyncio.run(year_end_closing_service.close_fiscal_year(
            db, recipient, fiscal_id, owner, "Next period", **closing_options,
        ))
        assert closed["new_fiscal_year"]["start_date"] == (today + timedelta(days=1)).isoformat()
    with SessionLocal() as db:
        receipt = db.get(Document, document_id)
        closing = db.query(Document).filter_by(fiscal_year_id=fiscal_id, document_type="year_end_closing").one()
        assert receipt.fiscal_year_id == fiscal_id and not db.get(FiscalYear, fiscal_id).is_last
        assert any(line.account.code == "50001" and line.debit == 2_000_000 for line in closing.lines)


def test_final_close_waits_for_in_flight_paid_order(market, capture_postings, monkeypatch):
    _, buyer, owner, _, _, _, _ = market
    payer, _ = business(market, 8_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today - timedelta(days=364), today)
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    seed = data(purchase(buyer, payer, plugin, plan))
    _, seed_credit = verify_paid(seed, recipient, 2_000_000)
    assert posting.process_marketplace_revenue_once()
    assert_posted_document(recipient, seed_credit, fiscal_id, 2_000_000, "Revenue test plugin")

    admission_held = Event()
    allow_checkout_commit = Event()
    close_is_checking = Event()
    closing_pid = None
    original_enqueue = marketplace_service.enqueue_marketplace_revenue
    original_check = year_end_closing_service.assert_marketplace_revenue_ready_to_close

    def enqueue_then_wait(db, order, credit_id, name):
        paid_at = original_enqueue(db, order, credit_id, name)
        db.flush()
        admission_held.set()
        assert allow_checkout_commit.wait(timeout=15)
        return paid_at

    def observe_check(db, business_id, start, end, *, final=False):
        nonlocal closing_pid
        if final:
            closing_pid = db.scalar(text("SELECT pg_backend_pid()"))
            close_is_checking.set()
        return original_check(db, business_id, start, end, final=final)

    async def backup_stub(*args, **kwargs):
        return {"success": True}

    def close_year():
        with SessionLocal() as db:
            return asyncio.run(year_end_closing_service.close_fiscal_year(
                db, recipient, fiscal_id, owner, "Next period", auto_create_opening_balance=False,
            ))

    monkeypatch.setattr(marketplace_service, "enqueue_marketplace_revenue", enqueue_then_wait)
    monkeypatch.setattr(year_end_closing_service, "assert_marketplace_revenue_ready_to_close", observe_check)
    monkeypatch.setattr(year_end_closing_service, "_create_backup_before_closing", backup_stub)
    with ThreadPoolExecutor(max_workers=2) as pool:
        checkout = pool.submit(purchase, buyer, payer, plugin, plan)
        try:
            assert admission_held.wait(timeout=10)
            close = pool.submit(close_year)
            assert close_is_checking.wait(timeout=10)
            with SessionLocal() as db:
                deadline = monotonic() + 5
                while not db.scalar(text("SELECT pg_blocking_pids(:pid)"), {"pid": closing_pid}):
                    assert not close.done(), "Closing passed the final check before checkout committed"
                    assert monotonic() < deadline, "Closing did not wait for the in-flight checkout"
                    sleep(0.02)
        finally:
            allow_checkout_commit.set()
        paid = data(checkout.result(timeout=15))
        with pytest.raises(ApiError) as error:
            close.result(timeout=15)

    assert error.value.code == "MARKETPLACE_REVENUE_PENDING_AT_CLOSE"
    assert error.value.details["marketplace_revenue_pending"][0]["amount"] == "2000000.00"
    _, credit_id = verify_paid(paid, recipient, 2_000_000)
    with SessionLocal() as db:
        assert db.get(FiscalYear, fiscal_id).is_last
        assert db.query(Document).filter_by(fiscal_year_id=fiscal_id, document_type="year_end_closing").count() == 0
    assert posting.process_marketplace_revenue_once()
    with SessionLocal() as db:
        assert db.get(MarketplaceRevenuePosting, credit_id).status == "posted"
    assert balances(payer, recipient) == (4_000_000, 4_100_000)


def test_rollback_requeues_closed_period_receipt_and_allows_reclose(market, capture_postings, monkeypatch):
    _, buyer, owner, _, _, _, _ = market
    payer, _ = business(market, 8_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today - timedelta(days=364), today)
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    first = data(purchase(buyer, payer, plugin, plan))
    _, first_credit = verify_paid(first, recipient, 2_000_000)
    assert posting.process_marketplace_revenue_once()
    assert_posted_document(recipient, first_credit, fiscal_id, 2_000_000, "Revenue test plugin")

    async def backup_stub(*args, **kwargs):
        return {"success": True}

    monkeypatch.setattr(year_end_closing_service, "_create_backup_before_closing", backup_stub)
    with SessionLocal() as db:
        asyncio.run(year_end_closing_service.close_fiscal_year(
            db, recipient, fiscal_id, owner, "Next period", auto_create_opening_balance=False,
        ))
    late = data(purchase(buyer, payer, plugin, plan))
    _, late_credit = verify_paid(late, recipient, 2_000_000)
    assert posting.process_marketplace_revenue_once()
    with SessionLocal() as db:
        job = db.get(MarketplaceRevenuePosting, late_credit)
        assert (job.status, job.error_code) == ("review", "MARKETPLACE_PERIOD_CLOSED")
        assert db.get(WalletTransaction, late_credit).document_id is None

    translator = get_translator("en")
    with SessionLocal() as db:
        preview = fiscal_year_rollback_service.preview_current_fiscal_year_rollback(db, recipient, owner, translator)
        assert preview["can_execute"], preview["block_reasons"]
        fiscal_year_rollback_service.execute_current_fiscal_year_rollback(
            db, recipient, owner, preview["confirmation_token"], translator,
        )
    with SessionLocal() as db:
        job = db.get(MarketplaceRevenuePosting, late_credit)
        assert (job.status, job.error_code) == ("pending", None)
        assert db.get(MarketplaceRevenuePosting, first_credit).attempts == 1
    assert posting.process_marketplace_revenue_once()
    with SessionLocal() as db:
        job = db.get(MarketplaceRevenuePosting, late_credit)
        assert (job.status, job.attempts) == ("posted", 2)
        recovery_document_id = db.get(WalletTransaction, late_credit).document_id
        assert db.get(Document, recovery_document_id).fiscal_year_id == fiscal_id
        preview = year_end_closing_service.preview_year_end_closing(db, recipient, fiscal_id)
        assert preview["summary"]["total_revenue"] == 4_000_000
        asyncio.run(year_end_closing_service.close_fiscal_year(
            db, recipient, fiscal_id, owner, "Next period after rollback", auto_create_opening_balance=False,
        ))
    assert balances(payer, recipient) == (4_000_000, 4_100_000)


def test_authorized_retry_recovers_a_receipt_left_in_review_before_upgrade(market, capture_postings):
    _, buyer, owner, _, _, irr, _ = market
    payer, _ = business(market, 4_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today, today + timedelta(days=364))
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    paid = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(paid, recipient, 2_000_000)
    with SessionLocal.begin() as db:
        db.get(FiscalYear, fiscal_id).is_last = False
        closing = Document(
            business_id=recipient, fiscal_year_id=fiscal_id, code="legacy-closing",
            currency_id=irr, created_by_user_id=owner, document_date=today,
            document_type="year_end_closing",
        )
        db.add(closing)
        db.flush()
        closing_id = closing.id
    assert posting.process_marketplace_revenue_once()
    path = f"/businesses/{recipient}/wallet/marketplace-revenue/postings/{credit_id}/retry"
    assert buyer.post(path).status_code == 404

    # Simulate a fiscal year already reopened with the previous implementation.
    with SessionLocal.begin() as db:
        db.delete(db.get(Document, closing_id))
        db.get(FiscalYear, fiscal_id).is_last = True
        assert db.get(MarketplaceRevenuePosting, credit_id).status == "review"
    assert data(buyer.post(path)) == {"queued": True}
    assert posting.process_marketplace_revenue_once()
    assert_posted_document(recipient, credit_id, fiscal_id, 2_000_000, "Revenue test plugin")
    assert balances(payer, recipient) == (2_000_000, 2_100_000)


def test_revenue_fx_missing_rate_preserves_checkout_then_stamps_real_base_amount(market, capture_postings):
    _, buyer, owner, _, _, irr, usd = market
    payer, _ = business(market, 4_000_000)
    recipient, _ = business(market, 100_000)
    today = datetime.now(UTC).date()
    fiscal_id = add_fiscal_year(recipient, today, today + timedelta(days=365))
    with SessionLocal.begin() as db:
        db.get(Business, recipient).default_currency_id = usd
        db.add(BusinessCurrency(business_id=recipient, currency_id=irr))
    plugin, plan = another_plugin(market, recipient, 2_000_000)
    result = data(purchase(buyer, payer, plugin, plan))
    _, credit_id = verify_paid(result, recipient, 2_000_000)
    assert posting.process_marketplace_revenue_once()
    with SessionLocal.begin() as db:
        assert db.get(MarketplaceRevenuePosting, credit_id).error_code == "MARKETPLACE_FX_REQUIRED"
        now = datetime.now(UTC)
        db.add(BusinessCurrencyRate(
            business_id=recipient, currency_id=irr, effective_at=now - timedelta(days=1),
            rate=Decimal("0.00002"), created_by_user_id=owner, created_at=now, updated_at=now,
        ))
        assert posting.retry_marketplace_revenue(db, recipient, credit_id)
    assert posting.process_marketplace_revenue_once()
    assert_posted_document(recipient, credit_id, fiscal_id, 2_000_000, "Revenue test plugin", base_amount=40)


def test_quick_sales_baseline_credit_renewal_clear_and_replay(market, wallet_transfers_only):
    admin, buyer, _, plugin, plan, _, _ = market
    payer, _ = business(market, 8_000_000)
    baseline_buyer, _ = business(market, 8_000_000)
    recipient, name = business(market, 100_000)
    assert configure(admin, plugin, None)["revenue_business_code"] is None
    assert balances(baseline_buyer, recipient) == (8_000_000, 100_000)
    baseline = data(purchase(buyer, baseline_buyer, plugin, plan, revenue_business_code=recipient))
    verify_paid(baseline, None, 2_000_000)
    assert balances(baseline_buyer, recipient) == (6_000_000, 100_000)

    assert data(admin.get(f"{ADMIN}/revenue-recipient", params={"code": recipient})) == {
        "code": recipient, "name": name,
    }
    assert configure(admin, plugin, str(recipient))["revenue_business_name"] == name
    catalog = data(buyer.get("/marketplace/plugins"))
    assert all("revenue_business_code" not in row for row in catalog)
    assert balances(payer, recipient) == (8_000_000, 100_000)
    first = data(purchase(buyer, payer, plugin, plan, revenue_business_id=baseline_buyer))
    first_license, first_credit = verify_paid(first, recipient, 2_000_000)
    assert balances(payer, recipient) == (6_000_000, 2_100_000)

    with SessionLocal.begin() as db:
        db.get(BusinessPlugin, first_license).ends_at = datetime.now(UTC) - timedelta(days=2)
    renewal = data(purchase(buyer, payer, plugin, plan))
    assert verify_paid(renewal, recipient, 2_000_000)[0] == first_license
    assert balances(payer, recipient) == (4_000_000, 4_100_000)

    assert configure(admin, plugin, "")["revenue_business_code"] is None
    before_replay = financial_state(payer, plugin, payer, recipient)
    with SessionLocal.begin() as db:
        account = _get_wallet_account_for_update(db, recipient)
        assert marketplace_service._credit_marketplace_revenue(db, first["order_id"], account) == first_credit
        assert marketplace_service._credit_marketplace_revenue(db, baseline["order_id"], account) is None
    assert financial_state(payer, plugin, payer, recipient) == before_replay
    assert balances(payer, recipient) == (4_000_000, 4_100_000)
    verify_paid(data(purchase(buyer, payer, plugin, plan)), None, 2_000_000)
    assert balances(payer, recipient) == (2_000_000, 4_100_000)


def test_admin_permissions_invalid_and_unavailable_recipient(market):
    admin, buyer, _, _, _, _, _ = market
    payer, _ = business(market, 1000)
    recipient, _ = business(market, 100)
    plugin, plan = another_plugin(market, recipient, 500)
    for response in (
        buyer.get(f"{ADMIN}/revenue-recipient", params={"code": recipient}),
        buyer.put(f"{ADMIN}/plugins/{plugin}", json={"revenue_business_code": None}),
        buyer.post(f"{ADMIN}/plugins", json={"code": "forbidden", "name": "Forbidden", "revenue_business_code": recipient}),
    ):
        assert response.status_code == 403
    assert admin.get(f"{ADMIN}/revenue-recipient", params={"code": "bad"}).status_code == 400
    bad = admin.put(f"{ADMIN}/plugins/{plugin}", json={"revenue_business_code": "2147483647"})
    assert bad.status_code == 404 and "INVALID_BUSINESS_CODE" in bad.text
    for unavailable in ("suspended", "deleted"):
        with SessionLocal.begin() as db:
            if unavailable == "suspended":
                db.scalar(select(WalletAccount).filter_by(business_id=recipient)).status = "suspended"
            else:
                db.scalar(select(WalletAccount).filter_by(business_id=recipient)).status = "active"
                db.get(Business, recipient).deleted_at = datetime.now(UTC)
        response = purchase(buyer, payer, plugin, plan)
        assert response.status_code == 409 and "MARKETPLACE_RECIPIENT_UNAVAILABLE" in response.text
        assert balances(payer, recipient) == (1000, 100)
        assert financial_state(payer, plugin, payer, recipient) == ([], [], [], None)


def test_no_credit_for_insufficient_free_trial_and_currency_mismatch(market, capture_postings):
    _, buyer, _, _, _, _, _ = market
    payer, _ = business(market, 499)
    recipient, _ = business(market, 100)
    plugin, plan = another_plugin(market, recipient, 500, trial=True)
    result = data(purchase(buyer, payer, plugin, plan))
    assert result["status"] == "insufficient_funds" and result["shortfall"] == 1
    txs, orders, invoices, license_ = financial_state(payer, plugin, payer, recipient)
    assert (txs, orders, invoices, license_) == (
        [], [(result["order_id"], "pending", None)], [(result["invoice_id"], "issued")], None,
    )
    trial = data(buyer.post(f"/marketplace/business/{payer}/plugins/{plugin}/start-trial"))
    assert trial["is_trial"]
    other_plugin, free = another_plugin(market, recipient, 0)
    verify_paid(data(purchase(buyer, payer, other_plugin, free)), None, 0)
    with SessionLocal() as db:
        assert db.scalar(select(WalletTransaction).filter_by(business_id=recipient)) is None
        assert db.scalar(select(MarketplaceRevenuePosting).filter_by(business_id=recipient)) is None
    foreign_plugin, foreign_plan = another_plugin(market, recipient, 100, foreign=True)
    response = purchase(buyer, payer, foreign_plugin, foreign_plan)
    assert response.status_code == 400 and "WALLET_CURRENCY_MISMATCH" in response.text
    assert balances(payer, recipient) == (499, 100)


def test_rollback_after_debit_and_credit(market, wallet_transfers_only, monkeypatch):
    _, buyer, _, _, _, _, _ = market
    payer, _ = business(market, 2000)
    recipient, _ = business(market, 100)
    plugin, plan = another_plugin(market, recipient, 500)
    verify_paid(data(purchase(buyer, payer, plugin, plan)), recipient, 500)
    original = marketplace_service.enqueue_marketplace_revenue
    old_state = financial_state(payer, plugin, payer, recipient)

    observed = {}

    def fail_after_queue(db, order, credit_id, name):
        original(db, order, credit_id, name)
        db.flush()
        observed["queued_for_order"] = db.get(MarketplaceRevenuePosting, credit_id).order_id == order.id
        observed["recipient_balance"] = db.scalar(
            select(WalletAccount).filter_by(business_id=recipient)
        ).available_balance
        raise RuntimeError("synthetic failure after wallet writes and queued posting")

    monkeypatch.setattr(get_settings(), "marketplace_revenue_accounting_enabled", True)
    monkeypatch.setattr(marketplace_service, "enqueue_marketplace_revenue", fail_after_queue)
    response = purchase(buyer, payer, plugin, plan)
    assert response.status_code == 500
    assert response.json()["detail"]["error"]["code"] == "INTERNAL_ERROR"
    assert observed == {"queued_for_order": True, "recipient_balance": 1100}
    assert balances(payer, recipient) == (1500, 600)
    assert financial_state(payer, plugin, payer, recipient) == old_state
    with SessionLocal() as db:
        assert db.scalar(select(MarketplaceRevenuePosting).filter_by(business_id=recipient)) is None


def test_concurrent_buyers_opposite_transfers_and_same_business(market, wallet_transfers_only, monkeypatch):
    _, buyer, _, _, _, _, _ = market
    first, _ = business(market, 2000)
    second, _ = business(market, 2000)
    recipient, _ = business(market, None)
    first_plugin = another_plugin(market, recipient, 500)
    second_plugin = another_plugin(market, recipient, 700)

    def parallel(left, right):
        barrier = Barrier(2)

        def execute(order):
            barrier.wait(timeout=5)
            return data(purchase(buyer, *order))

        with ThreadPoolExecutor(max_workers=2) as executor:
            jobs = [executor.submit(execute, order) for order in (left, right)]
            return [job.result(timeout=15) for job in jobs]

    left, right = parallel((first, *first_plugin), (second, *second_plugin))
    verify_paid(left, recipient, 500)
    verify_paid(right, recipient, 700)
    assert balances(first, second, recipient) == (1500, 1300, 1200)
    to_second = another_plugin(market, second, 300)
    to_first = another_plugin(market, first, 200)
    left, right = parallel((first, *to_second), (second, *to_first))
    verify_paid(left, second, 300)
    verify_paid(right, first, 200)
    assert balances(first, second, recipient) == (1400, 1400, 1200)
    monkeypatch.setattr(get_settings(), "marketplace_revenue_accounting_enabled", True)
    _, same_wallet_credit = verify_paid(data(purchase(buyer, first, *to_first)), first, 200)
    with SessionLocal() as db:
        assert db.get(MarketplaceRevenuePosting, same_wallet_credit) is None
    assert balances(first, second) == (1400, 1400)
