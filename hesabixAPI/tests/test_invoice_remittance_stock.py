from datetime import date
from decimal import Decimal

from adapters.db import models
from adapters.db.models.invoice_item_line import InvoiceItemLine
from app.services.invoice_remittance_stock import (
    effective_purchase_unit_cost,
    fill_warehouse_document_header_from_lines,
    last_purchase_unit_costs,
    stamp_invoice_lines_from_posted_remittance,
)
from app.services.invoice_service import _compute_available_stock
from app.services.warehouse_service import warehouse_documents_filtered_query
from tests.test_warehouse_transfer_currency import DAY
from tests.test_warehouse_transfer_currency import transfer_db as transfer_db


def _purchase_invoice(db, *, tracked: bool, warehouse_id, quantity=10, unit_price=100):
    product = db.get(models.Product, 1)
    product.track_inventory = True
    product.base_purchase_price = Decimal("0")
    invoice = models.Document(
        business_id=1,
        fiscal_year_id=1,
        currency_id=2,
        created_by_user_id=1,
        document_type="invoice_purchase",
        code="PUR-1",
        document_date=DAY,
        is_proforma=False,
    )
    db.add(invoice)
    db.flush()
    extra = {
        "unit": "main",
        "movement": "in",
        "inventory_tracked": tracked,
        "unit_price": unit_price,
    }
    if warehouse_id is not None:
        extra["warehouse_id"] = warehouse_id
    line = InvoiceItemLine(
        document_id=invoice.id,
        product_id=1,
        quantity=Decimal(str(quantity)),
        extra_info=extra,
    )
    db.add(line)
    db.flush()
    return invoice, line


def _posted_invoice_receipt(db, invoice, line, *, warehouse_id=11, header=False):
    doc = models.WarehouseDocument(
        business_id=1,
        fiscal_year_id=1,
        code="WH-INV-1",
        document_date=DAY,
        status="posted",
        doc_type="receipt",
        source_type="invoice",
        source_document_id=invoice.id,
        warehouse_id_to=warehouse_id if header else None,
    )
    db.add(doc)
    db.flush()
    db.add(
        models.WarehouseDocumentLine(
            warehouse_document_id=doc.id,
            product_id=1,
            warehouse_id=warehouse_id,
            movement="in",
            quantity=line.quantity,
            extra_info={"invoice_item_line_id": line.id, "unit": "main"},
        )
    )
    db.flush()
    return doc


def test_untracked_invoice_without_posted_remittance_stays_out_of_stock(transfer_db):
    db = transfer_db
    _purchase_invoice(db, tracked=False, warehouse_id=None)
    db.commit()
    assert _compute_available_stock(db, 1, 1, 11, DAY) == Decimal("0")
    assert _compute_available_stock(db, 1, 1, None, DAY) == Decimal("0")


def test_posted_invoice_remittance_counts_stale_untracked_line(transfer_db):
    db = transfer_db
    invoice, line = _purchase_invoice(db, tracked=False, warehouse_id=None)
    _posted_invoice_receipt(db, invoice, line)
    db.commit()
    assert _compute_available_stock(db, 1, 1, 11, DAY) == Decimal("10")
    assert _compute_available_stock(db, 1, 1, None, DAY) == Decimal("10")


def test_invoice_sourced_remittance_is_not_counted_twice(transfer_db):
    db = transfer_db
    invoice, line = _purchase_invoice(db, tracked=True, warehouse_id=11)
    _posted_invoice_receipt(db, invoice, line, header=True)
    db.commit()
    assert _compute_available_stock(db, 1, 1, 11, DAY) == Decimal("10")


def test_warehouse_filter_matches_line_warehouse_when_header_is_empty(transfer_db):
    db = transfer_db
    invoice, line = _purchase_invoice(db, tracked=False, warehouse_id=None)
    doc = _posted_invoice_receipt(db, invoice, line, header=False)
    db.commit()
    found = warehouse_documents_filtered_query(db, 1, {"warehouse_id": 11}).all()
    assert [row.id for row in found] == [doc.id]


def test_stamp_and_header_fill_on_posted_invoice_remittance(transfer_db):
    db = transfer_db
    invoice, line = _purchase_invoice(db, tracked=False, warehouse_id=None)
    doc = _posted_invoice_receipt(db, invoice, line, header=False)
    lines = db.query(models.WarehouseDocumentLine).filter_by(warehouse_document_id=doc.id).all()
    assert fill_warehouse_document_header_from_lines(doc, lines) is True
    assert doc.warehouse_id_to == 11
    assert stamp_invoice_lines_from_posted_remittance(db, doc, lines) == 1
    db.commit()
    db.refresh(line)
    assert line.extra_info["inventory_tracked"] is True
    assert line.extra_info["warehouse_id"] == 11


def test_last_purchase_cost_used_when_catalog_price_is_zero(transfer_db):
    db = transfer_db
    _purchase_invoice(db, tracked=True, warehouse_id=11, unit_price=250)
    db.commit()
    product = db.get(models.Product, 1)
    costs = last_purchase_unit_costs(db, 1, [1], as_of_date=DAY)
    assert costs[1] == Decimal("250")
    cost, source = effective_purchase_unit_cost(product, costs[1])
    assert cost == Decimal("250")
    assert source == "last_purchase_invoice"
