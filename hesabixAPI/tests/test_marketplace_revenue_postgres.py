"""Opt-in integration tests for the marketplace on a dedicated migrated PostgreSQL database."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from adapters.api.v1.admin.marketplace import router as admin_router
from adapters.api.v1.marketplace import router
from adapters.db.models.api_key import ApiKey
from adapters.db.models.business import Business, BusinessField, BusinessType
from adapters.db.models.currency import Currency
from adapters.db.models.marketplace import (
    BusinessPlugin,
    MarketplaceInvoice,
    MarketplaceOrder,
    MarketplacePlugin,
    MarketplacePluginPlan,
)
from adapters.db.models.user import User
from adapters.db.models.wallet import WalletAccount, WalletTransaction
from adapters.db.session import SessionLocal, engine
from app.core.security import hash_api_key
from app.core.settings import get_settings
from app.services import marketplace_service
from app.services.wallet_service import _get_wallet_account_for_update

pytestmark = pytest.mark.skipif(
    os.environ.get("HESABIX_MARKETPLACE_REVENUE_PG_TEST") != "1",
    reason="requires the isolated marketplace PostgreSQL fixture",
)
ADMIN = "/admin/marketplace"
REVISION = "20261128_000003_marketplace_revenue_wallet"


@pytest.fixture(scope="module")
def market():
    settings = get_settings()
    assert (settings.db_host, settings.db_port, settings.db_name) == (
        "127.0.0.1", 55487, "marketplace_revenue_validation",
    )
    with engine.connect() as conn:
        target = conn.execute(text("""
            SELECT current_database(), host(inet_server_addr()), inet_server_port(),
                   current_setting('server_version'), version_num FROM alembic_version
        """)).one()
        assert (target[0], target[1], target[2]) == (
            settings.db_name, settings.db_host, settings.db_port,
        )
        # Keep the dedicated host/port/database boundary exact, while allowing
        # later reviewed merge revisions that contain the required migration.
        config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
        config.set_main_option('script_location', str(Path(__file__).resolve().parents[1] / 'migrations'))
        scripts = ScriptDirectory.from_config(config)
        assert REVISION in {rev.revision for rev in scripts.walk_revisions(head=target[4])}
        print(f"PostgreSQL fixture {target}")
    app = FastAPI()
    app.include_router(router)
    app.include_router(admin_router)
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


def test_quick_sales_baseline_credit_renewal_clear_and_replay(market):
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


def test_no_credit_for_insufficient_free_trial_and_currency_mismatch(market):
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
    foreign_plugin, foreign_plan = another_plugin(market, recipient, 100, foreign=True)
    response = purchase(buyer, payer, foreign_plugin, foreign_plan)
    assert response.status_code == 400 and "WALLET_CURRENCY_MISMATCH" in response.text
    assert balances(payer, recipient) == (499, 100)


def test_rollback_after_debit_and_credit(market, monkeypatch):
    _, buyer, _, _, _, _, _ = market
    payer, _ = business(market, 2000)
    recipient, _ = business(market, 100)
    plugin, plan = another_plugin(market, recipient, 500)
    verify_paid(data(purchase(buyer, payer, plugin, plan)), recipient, 500)
    original = marketplace_service._credit_marketplace_revenue
    old_state = financial_state(payer, plugin, payer, recipient)

    def fail_after_credit(db, order_id, account):
        original(db, order_id, account)
        assert account.available_balance == 1100
        raise RuntimeError("synthetic failure after both wallet writes")

    monkeypatch.setattr(marketplace_service, "_credit_marketplace_revenue", fail_after_credit)
    response = purchase(buyer, payer, plugin, plan)
    assert response.status_code == 500
    assert response.json()["detail"]["error"]["code"] == "INTERNAL_ERROR"
    assert "synthetic failure" not in response.text
    assert balances(payer, recipient) == (1500, 600)
    assert financial_state(payer, plugin, payer, recipient) == old_state


def test_concurrent_buyers_opposite_transfers_and_same_business(market):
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
    verify_paid(data(purchase(buyer, first, *to_first)), first, 200)
    assert balances(first, second) == (1400, 1400)
