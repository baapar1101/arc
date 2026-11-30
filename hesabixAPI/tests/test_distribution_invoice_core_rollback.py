"""Real invoice service rollback using the existing isolated accounting fixture.

Warehouse posting is deliberately disabled; this verifies the native invoice,
accounting lines and numbering path through the distribution adapter.
"""
from datetime import date

import pytest

from adapters.db import models
from app.services import distribution_documents as docs
from tests.test_invoice_shared_receipt_allocation import db


DAY = date(2026, 11, 11)


def test_distribution_adapter_native_invoice_and_accounting_lines_rollback(db, monkeypatch):
    monkeypatch.setattr(docs, "business_today", lambda *_a: DAY)
    # Ensure SQLite starts an outer write transaction before the nested
    # savepoint. The real completion flow has already staged visit changes.
    person = db.get(models.Person, 1)
    person.alias_name = "Uncommitted buyer edit"
    db.flush()
    monkeypatch.setattr(db, "commit", lambda: pytest.fail("Invoice adapter must not commit"))
    result = docs.create_distribution_invoice(
        db, 1, 1,
        invoice_type="invoice_sales",
        person_id=1,
        raw_lines=[{"product_id": 1, "quantity": 1, "unit_price": 500,
                    "tax_rate": 10, "tax_amount": 50}],
        warehouse_id=None,
        description="Isolated rollback test",
        post_inventory=False,
    )
    assert result["id"] > 0
    assert db.query(models.Document).count() == 1
    assert db.query(models.DocumentLine).count() > 0
    db.rollback()
    assert db.query(models.Document).count() == 0
    assert db.query(models.DocumentLine).count() == 0
    assert db.get(models.Person, 1).alias_name == "Buyer"
