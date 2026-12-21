"""ثبت رسید جامانده انبار برای تراز افتتاحیهٔ نهایی‌شده."""
from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlalchemy.schema import CreateTable

from adapters.db import models
from adapters.db.models.activity_log import ActivityLog
from app.core.responses import ApiError
from app.services.opening_balance_service import (
    apply_missing_opening_warehouse_receipts,
    post_opening_balance,
    preview_missing_opening_warehouse_receipts,
    upsert_opening_balance,
)
from app.services.warehouse_service import get_physical_stock
from tests.test_warehouse_transfer_currency import DAY
from tests.test_warehouse_transfer_currency import transfer_db as transfer_db


@pytest.fixture
def repair_db(transfer_db):
    db = transfer_db
    event.listen(db.bind, "begin", lambda connection: connection.exec_driver_sql("BEGIN"))
    with db.bind.begin() as connection:
        for model in (models.Account, models.User, ActivityLog):
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    product = db.get(models.Product, 1)
    product.track_inventory = True
    db.add_all([
        models.User(id=1, first_name="Test", password_hash="fixture", referral_code="OBREPAIR"),
        models.Account(id=1, business_id=1, code="INV", name="Inventory", account_type="asset"),
        models.Account(id=2, business_id=1, code="EQUITY", name="Equity", account_type="equity"),
    ])
    db.commit()
    return db


def _payload(quantity=2, product_id=1, warehouse_id=11, cost=100):
    return {
        "fiscal_year_id": 1,
        "currency_id": 2,
        "inventory_account_id": 1,
        "equity_account_id": 2,
        "auto_balance_to_equity": True,
        "inventory_lines": [{
            "product_id": product_id,
            "quantity": quantity,
            "extra_info": {"movement": "in", "warehouse_id": warehouse_id, "cost_price": cost},
        }],
    }


def _save_and_post(db):
    upsert_opening_balance(db, 1, 1, _payload(), auto_commit=False)
    db.flush()
    post_opening_balance(db, 1, 1, 1)
    db.commit()


def _add_posted_issue(db, *, source_type="invoice", quantity=1, warehouse_id=11):
    wh = models.WarehouseDocument(
        business_id=1,
        fiscal_year_id=1,
        code=f"WH-{source_type}-{quantity}",
        document_date=DAY,
        status="posted",
        doc_type="issue",
        source_type=source_type,
        warehouse_id_from=warehouse_id,
    )
    db.add(wh)
    db.flush()
    db.add(
        models.WarehouseDocumentLine(
            warehouse_document_id=wh.id,
            product_id=1,
            warehouse_id=warehouse_id,
            movement="out",
            quantity=Decimal(quantity),
        )
    )
    db.commit()
    return wh


def _add_posted_manual_receipt(db, quantity=2, warehouse_id=11):
    wh = models.WarehouseDocument(
        business_id=1,
        fiscal_year_id=1,
        code="WH-MANUAL-IN",
        document_date=DAY,
        status="posted",
        doc_type="receipt",
        source_type="manual",
        warehouse_id_to=warehouse_id,
    )
    db.add(wh)
    db.flush()
    db.add(
        models.WarehouseDocumentLine(
            warehouse_document_id=wh.id,
            product_id=1,
            warehouse_id=warehouse_id,
            movement="in",
            quantity=Decimal(quantity),
        )
    )
    db.commit()
    return wh


def test_preview_lists_missing_receipt_even_with_sales_issue(repair_db):
    db = repair_db
    _save_and_post(db)
    _add_posted_issue(db)
    preview = preview_missing_opening_warehouse_receipts(db, 1, 1)
    assert preview["posted"] is True
    assert preview["counts"]["will_create"] == 1
    item = preview["items"][0]
    assert item["status"] == "will_create"
    assert item["missing_quantity"] == 2.0
    assert item["has_unrelated_posted_history"] is True
    assert item["selected_by_default"] is True
    assert get_physical_stock(db, 1, 1, 11) == Decimal("-1")


def test_apply_posts_opening_receipt_and_does_not_change_gl(repair_db):
    db = repair_db
    _save_and_post(db)
    _add_posted_issue(db)
    before_debit = sum(row.debit for row in db.query(models.DocumentLine))
    result = apply_missing_opening_warehouse_receipts(db, 1, 1, 1, auto_commit=False)
    db.commit()
    assert result["warehouse_sync"]["receipts_created"] == 1
    assert result["warehouse_sync"]["issues_created"] == 0
    assert result["warehouse_sync"]["applied_product_ids"] == [1]
    opening_docs = [
        row for row in db.query(models.WarehouseDocument)
        if str(row.source_type or "").lower() == "opening_balance"
    ]
    assert len(opening_docs) == 1
    assert opening_docs[0].status == "posted"
    assert get_physical_stock(db, 1, 1, 11) == Decimal("1")
    assert sum(row.debit for row in db.query(models.DocumentLine)) == before_debit


def test_apply_is_idempotent(repair_db):
    db = repair_db
    _save_and_post(db)
    apply_missing_opening_warehouse_receipts(db, 1, 1, 1, auto_commit=False)
    db.commit()
    again = apply_missing_opening_warehouse_receipts(db, 1, 1, 1, auto_commit=False)
    db.commit()
    assert again["warehouse_sync"]["document_ids"] == []
    assert again["warehouse_sync"]["applied_product_ids"] == []
    preview = preview_missing_opening_warehouse_receipts(db, 1, 1)
    assert preview["counts"]["already_synced"] == 1
    assert preview["counts"]["will_create"] == 0


def test_manual_inbound_is_warning_and_excluded_by_default(repair_db):
    db = repair_db
    _save_and_post(db)
    _add_posted_manual_receipt(db)
    preview = preview_missing_opening_warehouse_receipts(db, 1, 1)
    item = preview["items"][0]
    assert item["status"] == "manual_overlap"
    assert item["selected_by_default"] is False
    skipped = apply_missing_opening_warehouse_receipts(db, 1, 1, 1, auto_commit=False)
    db.commit()
    assert skipped["warehouse_sync"]["applied_product_ids"] == []
    included = apply_missing_opening_warehouse_receipts(
        db, 1, 1, 1, [1], auto_commit=False
    )
    db.commit()
    assert included["warehouse_sync"]["applied_product_ids"] == [1]
    assert get_physical_stock(db, 1, 1, 11) == Decimal("4")


def test_apply_requires_posted_opening_balance(repair_db):
    db = repair_db
    upsert_opening_balance(db, 1, 1, _payload(), auto_commit=False)
    db.commit()
    with pytest.raises(ApiError) as error:
        apply_missing_opening_warehouse_receipts(db, 1, 1, 1, auto_commit=False)
    assert error.value.code == "OPENING_BALANCE_NOT_POSTED"
    db.rollback()
    assert db.query(models.WarehouseDocument).count() == 0
