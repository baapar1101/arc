"""Isolated native invoice -> warehouse issue -> van mirror integration.

Only external notifications and CRM activity are stubbed. The invoice,
accounting, warehouse, lot and variant services are real.
"""
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import BigInteger, Integer, MetaData, inspect
from sqlalchemy.schema import CreateTable

from adapters.db import models
from adapters.db.models.distribution import DistributionBusinessSettings, DistributionFieldVisit
from adapters.db.models.invoice_item_line import InvoiceItemLine
from adapters.db.models.inventory_lot import InvoiceItemLineLotAllocation, WarehouseLineLotAllocation
from app.core import cache
from app.core.responses import ApiError
from app.services import distribution_service as svc
from app.services import distribution_documents as docs
from app.services import distribution_native_sales as sales
from app.services import distribution_field_ops_service as fieldops
from app.services import warehouse_service as warehouse
from app.services.inventory_lot_service import compute_available_lot_stock
from app.services.workflow import workflow_trigger_service as workflow
from tests.test_warehouse_transfer_currency import DAY, transfer_db
from tests.test_variant_transfer_posting import native_db
from tests.test_distribution_warehouse_transfer_atomic import van_db
from tests.test_distribution_native_sales import stock, _mirror, _sale_line
from tests.test_invoice_shared_receipt_allocation import ACCOUNTS


@pytest.fixture
def invoice_stock(stock, monkeypatch):
    db, product, van, native = stock
    existing = set(inspect(db.connection()).get_table_names())
    # Extend the real warehouse fixture with the accounting fixture's tables.
    names = (
        "users", "accounts", "persons", "fa_assets", "cash_registers",
        "document_invoice_tags", "wallet_transactions", "business_plugins",
        "marketplace_plugins", "distribution_field_visits", "product_variant_values",
        "product_attributes", "product_attribute_options", "product_variant_dimensions",
    )
    for name in names:
        if name not in existing:
            table = models.Base.metadata.tables[name].to_metadata(MetaData())
            for column in table.primary_key:
                if isinstance(column.type, BigInteger):
                    column.type = Integer()
            db.execute(CreateTable(table, include_foreign_key_constraints=[]))
    db.add(models.Person(id=1, business_id=1, alias_name="Buyer", person_types="[]"))
    db.add_all([models.Account(code=code, name=code, account_type="system") for code in ACCOUNTS])
    db.add(DistributionBusinessSettings(business_id=1, enable_van_sales=True, enable_promotions=False))
    db.add(DistributionFieldVisit(id=601, business_id=1, user_id=1, person_id=1,
                                  status="in_progress", started_at=datetime.combine(DAY, datetime.min.time())))
    db.commit()
    monkeypatch.setattr(cache, "_redis_config", {"enabled": False})
    monkeypatch.setattr(cache, "_redis_config_expires_at", float("inf"))
    monkeypatch.setattr(cache, "_redis_client", None)
    monkeypatch.setattr(docs, "business_today", lambda *_a: DAY)
    monkeypatch.setattr(svc, "business_today", lambda *_a: DAY)
    monkeypatch.setattr(svc, "_create_visit_crm_activity", lambda *_a: None)
    monkeypatch.setattr(svc, "visit_to_dict", lambda v, *_a, **_kw: {"status": v.status, "document_id": v.document_id})
    events = []
    monkeypatch.setattr(warehouse, "fire_warehouse_inventory_workflows", lambda *_a, **_kw: events.append("warehouse"))
    monkeypatch.setattr(workflow, "trigger_distribution_visit_completed", lambda *_a: events.append("visit"))
    return db, product, van, native, events


def _snapshot(db, native):
    return {
        "documents": db.query(models.Document).count(),
        "gl": db.query(models.DocumentLine).count(),
        "invoice_lines": db.query(InvoiceItemLine).count(),
        "invoice_lots": db.query(InvoiceItemLineLotAllocation).count(),
        "warehouses": db.query(models.WarehouseDocument).count(),
        "warehouse_lines": db.query(models.WarehouseDocumentLine).count(),
        "warehouse_lots": db.query(WarehouseLineLotAllocation).count(),
        "mirror": _mirror(db),
        "physical": {vid: compute_available_lot_stock(db, 1, 1, 12, lot.id, DAY)
                     for vid, lot in native.items()},
    }


def _payload():
    return {"outcome": "order", "van_sale_lines": [_sale_line()]}


def test_real_invoice_issue_and_native_mirror_commit_once(invoice_stock, monkeypatch):
    db, _, van, native, events = invoice_stock
    actual_commit = db.commit
    def tracked_commit():
        actual_commit()
        events.append("commit")
    monkeypatch.setattr(db, "commit", tracked_commit)
    result = svc.complete_visit(db, 1, 1, 601, _payload())
    invoice = db.get(models.Document, result["document_id"])
    assert result["status"] == "completed" and invoice.document_type == "invoice_sales"
    assert invoice.business_id == 1 and invoice.currency_id == 2
    gl = db.query(models.DocumentLine).filter_by(document_id=invoice.id).all()
    assert gl and sum(r.debit for r in gl) == sum(r.credit for r in gl)
    item = db.query(InvoiceItemLine).filter_by(document_id=invoice.id).one()
    assert item.quantity == 15
    assert item.extra_info["unit"] == "each"
    allocation = db.query(InvoiceItemLineLotAllocation).filter_by(invoice_item_line_id=item.id).one()
    assert allocation.lot_id == native[1].id and allocation.quantity == 15
    issue = db.query(models.WarehouseDocument).filter_by(
        business_id=1, source_type="invoice", source_document_id=invoice.id,
    ).one()
    assert issue.status == "posted" and issue.doc_type == "issue"
    movement = db.query(models.WarehouseDocumentLine).filter_by(warehouse_document_id=issue.id).one()
    assert movement.quantity == Decimal("1.5") and movement.warehouse_id == van.warehouse_id
    posted = db.query(WarehouseLineLotAllocation).filter_by(warehouse_document_line_id=movement.id).one()
    assert posted.lot_id == native[1].id and posted.quantity == Decimal("1.5")
    assert _mirror(db) == {1: Decimal("0.5"), 2: 2}
    assert compute_available_lot_stock(db, 1, 1, 12, native[1].id, DAY) == Decimal("0.5")
    assert compute_available_lot_stock(db, 1, 1, 12, native[2].id, DAY) == 2
    assert events == ["commit", "warehouse", "visit"]


@pytest.mark.parametrize("failure", ["after_issue", "after_mirror", "commit"])
def test_native_invoice_and_issue_rollback_together(invoice_stock, monkeypatch, failure):
    db, _, _, native, events = invoice_stock
    before = _snapshot(db, native)
    if failure == "after_issue":
        def fail(*args, **kwargs):
            assert db.query(models.Document).count() > before["documents"]
            assert db.query(models.WarehouseDocument).count() > before["warehouses"]
            raise ApiError("CONFLICT", "Injected after issue", http_status=409)
        monkeypatch.setattr(sales, "verify_and_consume_native_sale", fail)
    elif failure == "after_mirror":
        consume = fieldops.consume_native_van_lots
        def fail(*args, **kwargs):
            consume(*args, **kwargs)
            db.flush()
            assert _mirror(db)[1] == Decimal("0.5")
            raise ApiError("CONFLICT", "Injected after mirror", http_status=409)
        monkeypatch.setattr(fieldops, "consume_native_van_lots", fail)
    else:
        def fail():
            db.flush()
            raise RuntimeError("Injected commit failure")
        monkeypatch.setattr(db, "commit", fail)
    with pytest.raises((ApiError, RuntimeError), match="Injected"):
        svc.complete_visit(db, 1, 1, 601, _payload())
    db.expire_all()
    assert _snapshot(db, native) == before
    visit = db.get(DistributionFieldVisit, 601)
    assert visit.status == "in_progress" and visit.document_id is None
    assert events == []
