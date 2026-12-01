"""Exercise the real completion / invoice adapter / FEFO transaction boundary.

The invoice core is replaced by a transaction-aware writer in this suite.
No production documents are issued. Real accounting posting needs a separate
integration suite; these tests prove that the outer transaction is retained.
"""
from datetime import date, datetime

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db.models.business import Business, BusinessType, BusinessField
from adapters.db.models.person import Person
from adapters.db.models.product import Product
from adapters.db.models.distribution import (
    DistributionBusinessSettings, DistributionFieldVisit, DistributionVan, DistributionVanLot,
)
from app.core.responses import ApiError
from app.services import distribution_service as svc
from app.services import distribution_documents as docs
from app.services import distribution_field_ops_service as fieldops
from app.services import invoice_service
from app.services.workflow import workflow_trigger_service as workflow

DAY = date(2026, 11, 23)


@pytest.fixture
def db(monkeypatch):
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as conn:
        for model in (Business, Person, Product, DistributionBusinessSettings,
                      DistributionFieldVisit, DistributionVan, DistributionVanLot):
            conn.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
        conn.execute(sa.text("CREATE TABLE staged_invoice (id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL)"))
    monkeypatch.setattr(svc, "_ensure_plugin", lambda *_a: None)
    monkeypatch.setattr(svc, "business_today", lambda *_a: DAY)
    monkeypatch.setattr(docs, "business_today", lambda *_a: DAY)
    monkeypatch.setattr(svc, "_create_visit_crm_activity", lambda *_a: None)
    monkeypatch.setattr(svc, "visit_to_dict", lambda v, *_a, **_kw: {"status": v.status, "document_id": v.document_id})
    events = []
    monkeypatch.setattr(workflow, "trigger_distribution_visit_completed", lambda *_a: events.append("visit"))
    def stage_invoice(session, business_id, actor, payload, *, commit=True):
        assert commit is False
        assert business_id == 10
        assert payload["extra_info"]["warehouse_id"] == 41
        assert payload["extra_info"]["distribution"]["van_id"] == 31
        assert payload["lines"][0]["extra_info"]["lot_allocations"][0]["lot_code"] == "EARLY"
        session.execute(sa.text("INSERT INTO staged_invoice VALUES (501, 601)"))
        return {"success": True, "data": {"id": 501}}
    monkeypatch.setattr(invoice_service, "create_invoice", stage_invoice)
    with Session(engine) as session:
        session.add_all([
            Business(id=10, name="Test", owner_id=1, default_currency_id=1,
                     business_type=BusinessType.SHOP, business_field=BusinessField.TRADING),
            Person(id=707, business_id=10, alias_name="Buyer", person_types="[]"),
            Product(id=1, business_id=10, code="P", name="Tracked", track_inventory=True, track_expiry=True),
            DistributionBusinessSettings(business_id=10, enable_van_sales=True, enable_promotions=False),
            DistributionFieldVisit(id=601, business_id=10, user_id=20, person_id=707,
                                   status="in_progress", started_at=datetime(2026, 11, 23, 9)),
            DistributionVan(id=31, business_id=10, user_id=20, warehouse_id=41, code="V1", name="Visitor van"),
            DistributionVan(id=32, business_id=10, user_id=1, warehouse_id=42, code="V2", name="Manager van"),
            DistributionVanLot(id=71, business_id=10, van_id=31, product_id=1,
                               lot_code="EARLY", expiry_date=date(2026, 12, 1), quantity=3),
            DistributionVanLot(id=72, business_id=10, van_id=31, product_id=1,
                               lot_code="LATE", expiry_date=date(2027, 1, 1), quantity=5),
            DistributionVanLot(id=73, business_id=10, van_id=32, product_id=1,
                               lot_code="MANAGER", expiry_date=date(2027, 1, 1), quantity=9),
        ])
        session.commit()
        yield session, events
    engine.dispose()


def _payload(qty=4):
    return {"outcome": "order", "van_sale_lines": [
        {"product_id": 1, "quantity": qty, "unit_price": 100},
    ]}


def _assert_rolled_back(session, events):
    assert session.get(DistributionFieldVisit, 601).status == "in_progress"
    assert session.get(DistributionFieldVisit, 601).document_id is None
    assert session.execute(sa.text("SELECT count(*) FROM staged_invoice")).scalar_one() == 0
    assert [float(session.get(DistributionVanLot, i).quantity) for i in (71, 72, 73)] == [3, 5, 9]
    assert events == []


def test_success_commits_invoice_visit_and_fefo_once(db, monkeypatch):
    session, events = db
    original_commit = session.commit
    calls = []
    def tracked_commit():
        original_commit()
        calls.append("commit")
    monkeypatch.setattr(session, "commit", tracked_commit)
    result = svc.complete_visit(session, 10, 20, 601, _payload())
    assert result == {"status": "completed", "document_id": 501}
    assert calls == ["commit"]
    assert session.execute(sa.text("SELECT count(*) FROM staged_invoice")).scalar_one() == 1
    assert [float(session.get(DistributionVanLot, i).quantity) for i in (71, 72, 73)] == [0, 4, 9]
    assert events == ["visit"]


def test_failure_after_invoice_and_real_lot_consumption_rolls_back(db, monkeypatch):
    session, events = db
    consume = fieldops.consume_van_lots_fefo
    def fail_after_consume(*args, **kwargs):
        consume(*args, **kwargs)
        session.flush()
        assert session.execute(sa.text("SELECT count(*) FROM staged_invoice")).scalar_one() == 1
        assert float(session.get(DistributionVanLot, 71).quantity) == 0
        raise ApiError("CONFLICT", "Injected failure after invoice and lot changes", http_status=409)
    monkeypatch.setattr(fieldops, "consume_van_lots_fefo", fail_after_consume)
    with pytest.raises(ApiError, match="Injected failure"):
        svc.complete_visit(session, 10, 20, 601, _payload())
    _assert_rolled_back(session, events)


def test_invoice_failure_rolls_back_outer_visit(db, monkeypatch):
    session, events = db
    def fail_invoice(session, *_a, **_kw):
        session.execute(sa.text("INSERT INTO staged_invoice VALUES (501, 601)"))
        raise ApiError("CONFLICT", "Injected invoice failure", http_status=409)
    monkeypatch.setattr(invoice_service, "create_invoice", fail_invoice)
    with pytest.raises(ApiError, match="Injected invoice failure"):
        svc.complete_visit(session, 10, 20, 601, _payload())
    _assert_rolled_back(session, events)


def test_insufficient_fefo_rolls_back_before_invoice(db):
    session, events = db
    with pytest.raises(ApiError) as error:
        svc.complete_visit(session, 10, 20, 601, _payload(qty=10))
    assert error.value.code == "INSUFFICIENT_VAN_LOT"
    _assert_rolled_back(session, events)


def test_commit_failure_rolls_back_invoice_and_lots(db, monkeypatch):
    session, events = db
    def fail_commit():
        session.flush()
        raise RuntimeError("Injected commit failure")
    monkeypatch.setattr(session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Injected commit failure"):
        svc.complete_visit(session, 10, 20, 601, _payload())
    _assert_rolled_back(session, events)


def test_manager_completion_uses_visitors_van_not_managers(db):
    session, events = db
    svc.complete_visit(session, 10, 1, 601, _payload(), allow_manage_override=True)
    assert [float(session.get(DistributionVanLot, i).quantity) for i in (71, 72, 73)] == [0, 4, 9]
    assert events == ["visit"]


@pytest.mark.parametrize("allocations", [
    [{"lot_code": "EARLY", "expiry_date": "2026-12-01", "quantity": 3}],
    [{"lot_code": "EARLY", "expiry_date": "2026-12-01", "quantity": 5}],
    [{"lot_code": "EARLY", "expiry_date": "not-a-date", "quantity": 4}],
    [{"lot_code": "EARLY", "expiry_date": None, "quantity": 4}],
    [{"lot_code": "EARLY", "expiry_date": "2026-12-01", "quantity": -1},
     {"lot_code": "LATE", "expiry_date": "2027-01-01", "quantity": 5}],
    [{"lot_code": "EARLY", "expiry_date": "2026-12-01", "quantity": "NaN"}],
    [],
    "invalid",
])
def test_explicit_lot_allocations_cannot_change_stock_on_rejection(db, allocations):
    session, events = db
    with pytest.raises(ApiError):
        fieldops.consume_van_lots_fefo(
            session, 31, 1, 4, allocations=allocations, business_id=10, as_of=DAY,
        )
    _assert_rolled_back(session, events)


def test_later_missing_lot_does_not_partially_consume_earlier_lot(db):
    session, events = db
    with pytest.raises(ApiError) as error:
        fieldops.consume_van_lots_fefo(
            session, 31, 1, 4, business_id=10, as_of=DAY,
            allocations=[
                {"lot_code": "EARLY", "expiry_date": "2026-12-01", "quantity": 3},
                {"lot_code": "UNKNOWN", "expiry_date": None, "quantity": 1},
            ],
        )
    assert error.value.code == "INSUFFICIENT_VAN_LOT"
    _assert_rolled_back(session, events)


def test_expired_explicit_lot_is_rejected_for_sale_but_allowed_for_unload(db):
    session, _ = db
    lot = session.get(DistributionVanLot, 71)
    lot.expiry_date = date(2026, 11, 22)
    session.commit()
    allocs = [{"lot_code": "EARLY", "expiry_date": "2026-11-22", "quantity": 2}]
    with pytest.raises(ApiError):
        fieldops.consume_van_lots_fefo(session, 31, 1, 2, allocations=allocs,
                                      business_id=10, as_of=DAY)
    assert float(lot.quantity) == 3
    consumed = fieldops.consume_van_lots_fefo(
        session, 31, 1, 2, allocations=allocs, business_id=10, as_of=DAY,
        skip_expired=False,
    )
    assert consumed[0]["quantity"] == 2
    assert float(lot.quantity) == 1


def test_foreign_business_lot_cannot_supply_local_sale(db):
    session, _ = db
    session.add(DistributionVanLot(
        id=74, business_id=11, van_id=31, product_id=1, lot_code="FOREIGN",
        expiry_date=date(2026, 11, 24), quantity=100,
    ))
    session.commit()
    with pytest.raises(ApiError):
        fieldops.plan_van_lots_fefo(session, 31, 1, 9, business_id=10, as_of=DAY)
    with pytest.raises(ApiError):
        fieldops.consume_van_lots_fefo(
            session, 31, 1, 4, business_id=10, as_of=DAY,
            allocations=[{"lot_code": "FOREIGN", "expiry_date": "2026-11-24", "quantity": 4}],
        )
    assert float(session.get(DistributionVanLot, 74).quantity) == 100
    assert float(session.get(DistributionVanLot, 71).quantity) == 3


def test_foc_line_consumes_lots_without_changing_invoice_price(db, monkeypatch):
    session, _ = db
    # Simulate a legitimate server-generated gift line, not a client flag.
    from app.services import distribution_commercial_service as commercial
    monkeypatch.setattr(commercial, "apply_promotions_to_lines",
        lambda *_a, **_kw: ([{"product_id": 1, "quantity": 1, "unit_price": 0, "is_foc": True}], 0, []))
    result = svc.complete_visit(session, 10, 20, 601, _payload())
    assert result["document_id"] == 501
    assert float(session.get(DistributionVanLot, 71).quantity) == 2


def test_paid_and_foc_lines_reserve_distinct_quantities_from_same_lots(db, monkeypatch):
    from app.services import distribution_commercial_service as commercial
    session, events = db
    monkeypatch.setattr(commercial, "apply_promotions_to_lines",
        lambda *_a, **_kw: ([
            {"product_id": 1, "quantity": 4, "unit_price": 100},
            {"product_id": 1, "quantity": 2, "unit_price": 0, "is_foc": True},
        ], 0, []))
    create = invoice_service.create_invoice
    def inspect_invoice(session, business_id, actor, payload, *, commit=True):
        assert payload["lines"][1]["extra_info"]["unit_price"] == 0
        assert payload["lines"][1]["extra_info"]["lot_allocations"] == [
            {"lot_code": "LATE", "manufacturing_date": None,
             "expiry_date": "2027-01-01", "quantity": 2.0},
        ]
        return create(session, business_id, actor, payload, commit=commit)
    monkeypatch.setattr(invoice_service, "create_invoice", inspect_invoice)
    svc.complete_visit(session, 10, 20, 601, _payload())
    assert [float(session.get(DistributionVanLot, i).quantity) for i in (71, 72, 73)] == [0, 2, 9]
    assert events == ["visit"]


def test_repeated_lines_cannot_overreserve_before_invoice(db, monkeypatch):
    session, events = db
    from app.services import distribution_commercial_service as commercial
    monkeypatch.setattr(commercial, "apply_promotions_to_lines",
        lambda *_a, **_kw: ([
            {"product_id": 1, "quantity": 5, "unit_price": 100},
            {"product_id": 1, "quantity": 4, "unit_price": 0, "is_foc": True},
        ], 0, []))
    monkeypatch.setattr(invoice_service, "create_invoice",
                        lambda *_a, **_kw: pytest.fail("Insufficient total stock must fail before invoice"))
    with pytest.raises(ApiError) as error:
        svc.complete_visit(session, 10, 20, 601, _payload())
    assert error.value.code == "INSUFFICIENT_VAN_LOT"
    _assert_rolled_back(session, events)


def test_van_capacity_is_read_only_and_excludes_foreign_lots(db, monkeypatch):
    session, _ = db
    session.add(DistributionVanLot(
        id=74, business_id=11, van_id=31, product_id=1, lot_code="FOREIGN",
        expiry_date=date(2026, 12, 1), quantity=100, unit_weight_kg=100,
    ))
    session.get(DistributionVanLot, 71).unit_weight_kg = 2
    session.commit()
    monkeypatch.setattr(fieldops, "business_today", lambda *_a: DAY)
    monkeypatch.setattr(svc, "get_or_create_distribution_settings",
                        lambda *_a, **_kw: pytest.fail("Capacity read must not create settings"))
    monkeypatch.setattr(session, "commit", lambda: pytest.fail("Capacity read must not commit"))
    result = fieldops.van_capacity_snapshot(session, 10, session.get(DistributionVan, 31))
    assert result["weight_kg"] == 6
    assert {row["id"] for row in result["lots"]} == {71, 72}
    with pytest.raises(ApiError):
        fieldops.van_capacity_snapshot(session, 11, session.get(DistributionVan, 31))


def test_legacy_stock_paths_fail_closed_for_native_lot_identity(db):
    session, events = db
    row = session.get(DistributionVanLot, 71)
    row.native_lot_id = 101
    row.variant_id = 51
    session.commit()
    operations = [
        lambda: fieldops.add_van_lot(session, 10, 31, 1, 1, lot_code="EARLY",
                                    expiry_date=date(2026, 12, 1)),
        lambda: fieldops.plan_van_lots_fefo(session, 31, 1, 2, business_id=10, as_of=DAY),
        lambda: fieldops.consume_van_lots_fefo(session, 31, 1, 2, business_id=10, as_of=DAY),
        lambda: svc.complete_visit(session, 10, 20, 601, _payload()),
    ]
    for operation in operations:
        with pytest.raises(ApiError) as error:
            operation()
        assert error.value.status_code == 409
        _assert_rolled_back(session, events)
    assert row.native_lot_id == 101 and row.variant_id == 51


@pytest.mark.parametrize("case,status", [
    ("existing_invoice", 409), ("disabled_sales", 403),
    ("invalid_lines", 400), ("no_order", 400),
])
def test_van_sale_cannot_bypass_invoice_creation(db, monkeypatch, case, status):
    session, events = db
    payload = _payload()
    if case == "existing_invoice":
        payload["document_id"] = 501
        monkeypatch.setattr(svc, "_validate_document_for_business", lambda *_a: None)
    elif case == "disabled_sales":
        session.get(DistributionBusinessSettings, 10).enable_van_sales = False
        session.commit()
    elif case == "invalid_lines":
        payload["van_sale_lines"] = {"product_id": 1, "quantity": 4}
    else:
        payload["outcome"] = "no_order"
        payload["no_order_reason"] = "Closed"
    monkeypatch.setattr(invoice_service, "create_invoice",
                        lambda *_a, **_kw: pytest.fail("Invalid sale must not issue invoice"))
    with pytest.raises(ApiError) as error:
        svc.complete_visit(session, 10, 20, 601, payload)
    assert error.value.status_code == status
    _assert_rolled_back(session, events)
