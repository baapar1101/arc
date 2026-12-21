"""موجودی پیش‌فرض باید سال مالی جاری آینده را هم ببیند."""
from datetime import date, timedelta
from decimal import Decimal

from adapters.db import models
from app.core.business_calendar import clamp_to_fiscal_year, effective_stock_as_of
from app.services.invoice_service import get_financial_stock_bulk
from app.services.warehouse_service import get_physical_stock
from tests.test_warehouse_transfer_currency import DAY
from tests.test_warehouse_transfer_currency import transfer_db as transfer_db


def test_clamp_to_fiscal_year_uses_bounds():
    start = date(2027, 3, 21)
    end = date(2028, 3, 20)
    assert clamp_to_fiscal_year(date(2026, 12, 12), start, end) == start
    assert clamp_to_fiscal_year(date(2027, 6, 1), start, end) == date(2027, 6, 1)
    assert clamp_to_fiscal_year(date(2028, 4, 1), start, end) == end


def test_future_fiscal_year_opening_receipt_counts_as_current_stock(transfer_db):
    db = transfer_db
    fy = db.get(models.FiscalYear, 1)
    fy.start_date = DAY + timedelta(days=120)
    fy.end_date = DAY + timedelta(days=485)
    product = db.get(models.Product, 1)
    product.track_inventory = True
    wh = models.WarehouseDocument(
        business_id=1,
        fiscal_year_id=1,
        code="WH-OB",
        document_date=fy.start_date,
        status="posted",
        doc_type="receipt",
        source_type="opening_balance",
        warehouse_id_to=11,
    )
    db.add(wh)
    db.flush()
    db.add(
        models.WarehouseDocumentLine(
            warehouse_document_id=wh.id,
            product_id=1,
            warehouse_id=11,
            movement="in",
            quantity=Decimal("3"),
        )
    )
    db.commit()

    assert effective_stock_as_of(db, 1) == fy.start_date
    assert get_physical_stock(db, 1, 1, 11) == Decimal("3")
    assert get_physical_stock(db, 1, 1, 11, DAY) == Decimal("0")


def test_future_fiscal_year_opening_document_counts_as_accounting_stock(transfer_db):
    db = transfer_db
    fy = db.get(models.FiscalYear, 1)
    fy.start_date = DAY + timedelta(days=120)
    fy.end_date = DAY + timedelta(days=485)
    product = db.get(models.Product, 1)
    product.track_inventory = True
    doc = models.Document(
        business_id=1,
        fiscal_year_id=1,
        currency_id=2,
        created_by_user_id=1,
        code="OB-1",
        document_type="opening_balance",
        document_date=fy.start_date,
        is_proforma=False,
    )
    db.add(doc)
    db.flush()
    db.add(
        models.DocumentLine(
            document_id=doc.id,
            product_id=1,
            quantity=Decimal("3"),
            debit=0,
            credit=0,
            extra_info={"movement": "in", "warehouse_id": 11},
        )
    )
    db.commit()

    stocks = get_financial_stock_bulk(db, 1, [1])
    assert stocks[1] == Decimal("3")
    assert get_financial_stock_bulk(db, 1, [1], as_of_date=DAY)[1] == Decimal("0")
