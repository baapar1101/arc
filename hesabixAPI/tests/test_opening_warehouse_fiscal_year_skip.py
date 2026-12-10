"""محدود کردن گردش انبار غیرمرتبط به همان سال مالی تراز افتتاحیه."""
from adapters.db import models
from app.services.opening_balance_warehouse_sync_service import (
    classify_products_for_opening_warehouse_sync,
    find_products_with_unrelated_posted_warehouse_history,
)
from tests.test_warehouse_transfer_currency import DAY
from tests.test_warehouse_transfer_currency import transfer_db as transfer_db


def test_unrelated_history_in_another_fiscal_year_does_not_block(transfer_db):
    db = transfer_db
    product = db.get(models.Product, 1)
    product.track_inventory = True
    db.add(
        models.FiscalYear(
            id=10,
            business_id=1,
            title="FY-old",
            start_date=DAY,
            end_date=DAY,
            is_last=False,
        )
    )
    db.add(
        models.WarehouseDocument(
            business_id=1,
            fiscal_year_id=10,
            code="WH-OLD",
            document_date=DAY,
            status="posted",
            doc_type="issue",
            source_type="invoice",
            warehouse_id_from=11,
        )
    )
    db.flush()
    wh = db.query(models.WarehouseDocument).filter_by(code="WH-OLD").one()
    db.add(
        models.WarehouseDocumentLine(
            warehouse_document_id=wh.id,
            product_id=1,
            warehouse_id=11,
            movement="out",
            quantity=1,
        )
    )
    db.commit()

    assert find_products_with_unrelated_posted_warehouse_history(db, 1, [1]) == {1}
    assert find_products_with_unrelated_posted_warehouse_history(db, 1, [1], fiscal_year_id=1) == set()

    classified = classify_products_for_opening_warehouse_sync(db, 1, [1], fiscal_year_id=1)
    assert classified["eligible"] == [1]
    assert classified["skipped"] == []


def test_unrelated_history_in_same_fiscal_year_is_reported(transfer_db):
    db = transfer_db
    product = db.get(models.Product, 1)
    product.track_inventory = True
    db.add(
        models.WarehouseDocument(
            business_id=1,
            fiscal_year_id=1,
            code="WH-NOW",
            document_date=DAY,
            status="posted",
            doc_type="issue",
            source_type="invoice",
            warehouse_id_from=11,
        )
    )
    db.flush()
    wh = db.query(models.WarehouseDocument).filter_by(code="WH-NOW").one()
    db.add(
        models.WarehouseDocumentLine(
            warehouse_document_id=wh.id,
            product_id=1,
            warehouse_id=11,
            movement="out",
            quantity=1,
        )
    )
    db.commit()

    classified = classify_products_for_opening_warehouse_sync(db, 1, [1], fiscal_year_id=1)
    assert classified["eligible"] == []
    assert classified["skipped"] == [{"product_id": 1, "reason": "unrelated_posted_history"}]


def test_untracked_product_is_reported_as_skipped(transfer_db):
    classified = classify_products_for_opening_warehouse_sync(transfer_db, 1, [1], fiscal_year_id=1)
    assert classified["eligible"] == []
    assert classified["skipped"] == [{"product_id": 1, "reason": "no_track_inventory"}]
