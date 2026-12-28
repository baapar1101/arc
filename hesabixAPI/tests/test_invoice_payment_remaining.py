"""تست‌های کمکی برای محاسبه پرداخت فاکتور و خطوط سند دریافت/پرداخت."""

import os
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import ForeignKeyConstraint, MetaData, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from adapters.db import models
from adapters.db.models.business import BusinessField, BusinessType
from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from adapters.db.models.document_monetization import DocumentUsagePolicy
from adapters.db.models.document_numbering import (
    BusinessDocumentNumberingSetting,
    DocumentNumberCounter,
)
from adapters.db.models.marketplace import BusinessPlugin, MarketplacePlugin
from app.core import cache
from app.services.invoice_service import (
    _is_account_payment_line,
    _sum_receipt_doc_account_payments,
    _sum_receipt_doc_payments_for_invoice,
    batch_calculate_invoices_remaining,
    calculate_invoice_remaining,
    create_invoice,
)


def _line(**kwargs) -> DocumentLine:
    line = DocumentLine()
    for key, value in kwargs.items():
        setattr(line, key, value)
    return line


def test_is_account_payment_line_excludes_check_auxiliary_and_commission():
    bank_line = _line(
        person_id=None,
        bank_account_id=1,
        debit=Decimal("100"),
        credit=Decimal(0),
        extra_info={"transaction_type": "bank"},
    )
    assert _is_account_payment_line(bank_line) is True

    check_target = _line(
        person_id=None,
        bank_account_id=1,
        debit=Decimal("100"),
        credit=Decimal(0),
        extra_info={"transaction_type": "bank", "is_check_target_account": True},
    )
    assert _is_account_payment_line(check_target) is False

    commission = _line(
        person_id=None,
        bank_account_id=1,
        debit=Decimal("5"),
        credit=Decimal(0),
        extra_info={"transaction_type": "bank", "is_commission_line": True},
    )
    assert _is_account_payment_line(commission) is False


def test_sum_receipt_doc_account_payments_counts_check_once():
    doc = Document()
    doc.lines = [
        _line(
            person_id=None,
            check_id=10,
            debit=Decimal(0),
            credit=Decimal("100"),
            extra_info={"transaction_type": "check"},
        ),
        _line(
            person_id=None,
            bank_account_id=1,
            debit=Decimal("100"),
            credit=Decimal(0),
            extra_info={"transaction_type": "bank", "is_check_target_account": True},
        ),
    ]
    assert _sum_receipt_doc_account_payments(doc) == Decimal("100")


def test_sum_receipt_doc_payments_for_invoice_via_person_line():
    doc = Document()
    doc.lines = [
        _line(
            person_id=5,
            debit=Decimal(0),
            credit=Decimal("300"),
            extra_info={"invoice_id": 42},
        ),
        _line(
            person_id=6,
            debit=Decimal(0),
            credit=Decimal("200"),
            extra_info={"invoice_id": 99},
        ),
        _line(
            person_id=None,
            bank_account_id=1,
            debit=Decimal("500"),
            credit=Decimal(0),
            extra_info={"transaction_type": "bank"},
        ),
    ]
    assert _sum_receipt_doc_payments_for_invoice(doc, 42, via_person_line=True) == Decimal("300")
    assert _sum_receipt_doc_payments_for_invoice(doc, 42, via_person_line=False) == Decimal("500")


def test_person_settlement_line_counts_as_invoice_payment():
    supplier_line = _line(
        person_id=152103,
        debit=Decimal("29144600"),
        credit=Decimal(0),
        extra_info={"person_id": 152103, "person_name": None},
    )
    person_settlement = _line(
        person_id=152236,
        debit=Decimal(0),
        credit=Decimal("29144600"),
        extra_info={"transaction_type": "person", "transaction_date": "2026-12-08T00:00:00.000"},
    )
    commission = _line(
        person_id=152236,
        debit=Decimal("1000"),
        credit=Decimal(0),
        extra_info={"transaction_type": "person", "is_commission_line": True},
    )

    assert _is_account_payment_line(supplier_line) is False
    assert _is_account_payment_line(person_settlement) is True
    assert _is_account_payment_line(commission) is False

    doc = Document()
    doc.extra_info = {"invoice_id": 266048, "source": "invoice"}
    doc.lines = [supplier_line, person_settlement]
    assert _sum_receipt_doc_account_payments(doc) == Decimal("29144600")
    assert _sum_receipt_doc_payments_for_invoice(doc, 266048, via_person_line=False) == Decimal("29144600")
    assert _sum_receipt_doc_payments_for_invoice(doc, 266048, via_person_line=True) == Decimal("29144600")


DAY = date(2026, 12, 8)
PURCHASE_ACCOUNTS = (
    "10401", "10405", "10102", "10104", "10106", "10107",
    "20101", "20201", "40001", "40003", "50001", "50002", "50003",
    "60101", "60205", "70401", "70402", "70406", "70407", "70408",
)


@pytest.fixture
def purchase_db(monkeypatch):
    monkeypatch.setattr(cache, "_redis_config", {"enabled": False})
    monkeypatch.setattr(cache, "_redis_config_expires_at", float("inf"))
    monkeypatch.setattr(cache, "_redis_client", None)
    monkeypatch.setattr(cache, "_cache_service", None)
    dsn = os.environ.get("SEPIDAR_TEST_DSN")
    if not dsn:
        pytest.skip("SEPIDAR_TEST_DSN is required for PostgreSQL JSONB invoice queries")
    url = make_url(dsn)
    assert url.database.endswith("_sepidar_test")
    schema = "invoice_balance_" + uuid4().hex
    admin = create_engine(url)
    engine = create_engine(url, connect_args={"options": f"-c search_path={schema}"})
    tables = models.Base.metadata.tables
    names = (
        "businesses", "currencies", "fiscal_years", "products", "documents", "document_lines",
        "invoice_item_lines", "document_usage_policies", "invoice_item_line_variant_allocations",
        "invoice_item_line_lot_allocations", "users", "accounts", "persons", "fa_assets",
        "business_currencies", "document_invoice_tags", "warehouse_documents",
    )
    metadata = MetaData()
    for table in (
        *(tables[name] for name in names),
        BusinessDocumentNumberingSetting.__table__, DocumentNumberCounter.__table__,
        BusinessPlugin.__table__, MarketplacePlugin.__table__,
    ):
        table.to_metadata(metadata)
    for table in metadata.tables.values():
        for constraint in tuple(table.constraints):
            if isinstance(constraint, ForeignKeyConstraint) and any(
                key.target_fullname.split(".")[0] not in metadata.tables
                for key in constraint.elements
            ):
                # Optional modules outside this fixture are irrelevant to invoice payment lookup.
                for key in constraint.elements:
                    table.foreign_keys.discard(key)
                    key.parent.foreign_keys.discard(key)
                table.constraints.remove(constraint)
        index_names = set()
        for index in tuple(table.indexes):
            if index.name in index_names:
                table.indexes.remove(index)
            index_names.add(index.name)
    try:
        with admin.begin() as conn:
            conn.execute(CreateSchema(schema))
        metadata.create_all(engine)
        with Session(engine, autoflush=False) as session:
            session.add_all([
                models.User(id=1, email="invoice@example.test", password_hash="synthetic", referral_code="invoice-test"),
                models.Currency(id=1, name="IRR", title="IRR", symbol="R", code="IRR", decimal_places=0),
            ])
            session.flush()
            session.add(models.Business(
                id=1, name="Test", owner_id=1, default_currency_id=1,
                business_type=BusinessType.SHOP, business_field=BusinessField.TRADING,
            ))
            session.flush()
            session.add_all([
                models.FiscalYear(id=1, business_id=1, title="Test", start_date=DAY, end_date=DAY, is_last=True),
                models.Product(id=1, business_id=1, code="P", name="P", track_inventory=False),
                models.Person(id=1, business_id=1, alias_name="Digikala", person_types="[]"),
                models.Person(id=2, business_id=1, alias_name="Digipay", person_types="[]"),
                DocumentUsagePolicy(business_id=1, policy_type="free", title="Test", is_active=True),
                *(models.Account(business_id=None, code=code, name=code,
                                 account_type="person" if code in {"10401", "20201"} else "system")
                  for code in PURCHASE_ACCOUNTS),
            ])
            session.commit()
            yield session
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True, if_exists=True))
        admin.dispose()



def test_purchase_invoice_person_settlement_clears_remaining(purchase_db, monkeypatch):
    monkeypatch.setattr(
        "app.services.fixed_asset_service.sync_capital_assets_from_purchase_invoice",
        lambda *args, **kwargs: None,
    )
    result = create_invoice(purchase_db, 1, 1, {
        "invoice_type": "invoice_purchase",
        "document_date": DAY.isoformat(),
        "currency_id": 1,
        "code": "INV-PUR-PERSON",
        "extra_info": {"person_id": 1, "post_inventory": False},
        "lines": [{"product_id": 1, "quantity": 1, "extra_info": {
            "unit_price": 1000, "line_total": 1000,
        }}],
        "payments": [{
            "transaction_type": "person",
            "person_id": 2,
            "amount": 1000,
            "transaction_date": DAY.isoformat(),
        }],
    }, commit=False)
    purchase_db.commit()
    invoice = purchase_db.get(models.Document, result["data"]["id"])
    payment_ids = invoice.extra_info["links"]["receipt_payment_document_ids"]
    payment = purchase_db.get(models.Document, payment_ids[0])
    settlement_lines = [
        line for line in payment.lines
        if (line.extra_info or {}).get("transaction_type") == "person"
    ]
    assert len(settlement_lines) == 1
    assert settlement_lines[0].person_id == 2

    single = calculate_invoice_remaining(purchase_db, 1, invoice.id)
    batch = batch_calculate_invoices_remaining(purchase_db, 1, [invoice])[invoice.id]
    assert single["paid_amount"] == 1000
    assert single["remaining"] == 0
    assert single["is_settled"] is True
    assert batch["paid_amount"] == single["paid_amount"]
    assert batch["remaining"] == single["remaining"]
