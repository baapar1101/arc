from decimal import Decimal

from adapters.db import models
from adapters.db.models.product import ProductItemType
from app.services.invoice_service import create_invoice
from tests.test_invoice_line_total_h23 import line
from tests.test_invoice_net_contract_h30 import db as finalized_db  # noqa: F401


def _posted(db, document_id):
    return [
        (row.account.code, row.debit, row.credit, row.description)
        for row in db.query(models.DocumentLine)
        .filter_by(document_id=document_id)
        .order_by(models.DocumentLine.id)
    ]


def _add_service_product(db):
    db.add(
        models.Product(
            id=2,
            business_id=1,
            code="S",
            name="Service",
            item_type=ProductItemType.SERVICE,
            track_inventory=False,
        )
    )
    db.flush()


def test_create_sales_service_posts_60101(finalized_db):
    db = finalized_db
    _add_service_product(db)
    item = line(1, 2000000, 2000000, product=2)
    item["extra_info"].pop("unit", None)
    result = create_invoice(
        db,
        1,
        1,
        {
            "invoice_type": "invoice_sales",
            "document_date": "2026-11-11",
            "currency_id": 1,
            "code": "SVC-SALE",
            "extra_info": {"person_id": 1, "post_inventory": False},
            "lines": [item],
        },
        commit=False,
    )
    did = result["data"]["id"]
    by_code = {code: (debit, credit) for code, debit, credit, _ in _posted(db, did)}
    assert "50001" not in by_code
    assert by_code["60101"] == (Decimal("0"), Decimal("2000000"))
    assert by_code["10401"][0] == Decimal("2000000")


def test_create_mixed_sales_splits_50001_and_60101(finalized_db):
    db = finalized_db
    _add_service_product(db)
    goods = line(1, 500000, 500000, product=1)
    service = line(1, 2000000, 2000000, product=2)
    goods["extra_info"].pop("unit", None)
    service["extra_info"].pop("unit", None)
    result = create_invoice(
        db,
        1,
        1,
        {
            "invoice_type": "invoice_sales",
            "document_date": "2026-11-11",
            "currency_id": 1,
            "code": "MIX-SALE",
            "extra_info": {"person_id": 1, "post_inventory": False},
            "lines": [goods, service],
        },
        commit=False,
    )
    by_code = {code: (debit, credit) for code, debit, credit, _ in _posted(db, result["data"]["id"])}
    assert by_code["50001"] == (Decimal("0"), Decimal("500000"))
    assert by_code["60101"] == (Decimal("0"), Decimal("2000000"))
    assert by_code["10401"][0] == Decimal("2500000")


def test_sales_return_service_posts_70402(finalized_db):
    db = finalized_db
    _add_service_product(db)
    item = line(1, 2000000, 2000000, product=2)
    item["extra_info"].pop("unit", None)
    result = create_invoice(
        db,
        1,
        1,
        {
            "invoice_type": "invoice_sales_return",
            "document_date": "2026-11-11",
            "currency_id": 1,
            "code": "SVC-RET",
            "extra_info": {"person_id": 1, "post_inventory": False},
            "lines": [item],
        },
        commit=False,
    )
    by_code = {code: (debit, credit) for code, debit, credit, _ in _posted(db, result["data"]["id"])}
    assert "50002" not in by_code
    assert by_code["70402"] == (Decimal("2000000"), Decimal("0"))
    assert by_code["10401"][1] == Decimal("2000000")
