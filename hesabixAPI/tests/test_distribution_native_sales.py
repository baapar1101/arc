"""Native van sale reservations and actual warehouse issue reconciliation.

The full invoice orchestration is tested separately from these warehouse
fixtures; the posted issue is created by the real warehouse service and
linked to a test invoice ID without invoking the invoice core.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from adapters.db import models
from adapters.db.models.distribution import DistributionVan, DistributionVanLot
from adapters.db.models.inventory_lot import InventoryLot
from app.core.responses import ApiError
from app.services import distribution_documents as docs
from app.services import distribution_native_sales as sales
from app.services import distribution_phase3_service as phase3
from app.services import warehouse_service as warehouse
from tests.test_warehouse_transfer_currency import DAY, transfer_db
from tests.test_variant_transfer_posting import native_db, line
from tests.test_distribution_warehouse_transfer_atomic import van_db


@pytest.fixture
def stock(van_db):
    db = van_db
    product = db.get(models.Product, 1)
    product.track_expiry = True
    db.commit()
    receipt = warehouse.create_manual_warehouse_document(db, 1, 1, {
        "doc_type": "receipt", "document_date": DAY.isoformat(), "warehouse_id_to": 11,
        "lines": [line(vid, 4, lot_allocations=[{
            "lot_code": "SHARED", "manufacturing_date": "2026-11-01",
            "expiry_date": "2027-01-01", "quantity": 4,
        }]) for vid in (1, 2)],
    })
    warehouse.post_warehouse_document(db, receipt.id)
    db.commit()
    native = {lot.variant_id: lot for lot in db.query(InventoryLot).filter_by(
        business_id=1, product_id=1, lot_code="SHARED", expiry_date=date(2027, 1, 1),
    ).all()}
    phase3.load_van(db, 1, 1, 31, [
        line(vid, 2, lot_allocations=[{"lot_id": native[vid].id, "quantity": 2}])
        for vid in (1, 2)
    ], source_warehouse_id=11)
    return db, product, db.get(DistributionVan, 31), native


def _mirror(db):
    return {r.variant_id: Decimal(str(r.quantity)) for r in db.query(DistributionVanLot).filter_by(van_id=31)}


def _sale_line(variant=1, quantity=15, **fields):
    return {"product_id": 1, "quantity": quantity, "unit_price": 10,
            "unit": "each", "variant_id": variant, **fields}


def test_native_reservation_converts_units_preserves_invoice_price_and_variants(stock):
    db, product, van, native = stock
    reservations = {}
    canonical, expected = sales.prepare_native_sale_line(
        db, 1, van, product, _sale_line(), DAY, reservations,
    )
    assert expected == [{"native_lot_id": native[1].id, "quantity": Decimal("1.5"), "variant_id": 1}]
    assert canonical["lot_allocations"][0]["lot_id"] == native[1].id
    assert Decimal(canonical["lot_allocations"][0]["quantity"]) == 15
    invoice = docs.build_invoice_lines(db, 1, [canonical], 12)[0]
    assert invoice["quantity"] == 15
    assert invoice["extra_info"]["unit"] == "each"
    assert invoice["extra_info"]["unit_price"] == 10
    assert invoice["extra_info"]["variant_id"] == 1
    assert invoice["extra_info"]["lot_allocations"] == canonical["lot_allocations"]
    assert _mirror(db) == {1: 2, 2: 2}
    with pytest.raises(ApiError):
        sales.prepare_native_sale_line(db, 1, van, product, _sale_line(quantity=6), DAY, reservations)
    other, _ = sales.prepare_native_sale_line(db, 1, van, product, _sale_line(variant=2), DAY, reservations)
    assert other["lot_allocations"][0]["lot_id"] == native[2].id


@pytest.mark.parametrize("case", ["wrong_variant", "missing_variant", "wrong_total", "expired", "duplicate"])
def test_native_sales_reject_invalid_reservations_without_mirror_changes(stock, case):
    db, product, van, native = stock
    payload = _sale_line()
    if case == "wrong_variant":
        payload["lot_allocations"] = [{"lot_id": native[2].id, "quantity": 15}]
    elif case == "missing_variant":
        del payload["variant_id"]
    elif case == "wrong_total":
        payload["lot_allocations"] = [{"lot_id": native[1].id, "quantity": 14}]
    elif case == "expired":
        product.min_remaining_shelf_life_days = 100
        db.flush()
    elif case == "duplicate":
        payload["quantity"] = 30
        payload["lot_allocations"] = [{"lot_id": native[1].id, "quantity": 15}] * 2
    reservations = {}
    with pytest.raises(ApiError):
        sales.prepare_native_sale_line(db, 1, van, product, payload, DAY, reservations)
    assert reservations == {}
    assert _mirror(db) == {1: 2, 2: 2}


def _posted_issue(db, native_id, qty):
    doc = warehouse.create_manual_warehouse_document(db, 1, 1, {
        "doc_type": "issue", "document_date": DAY.isoformat(), "warehouse_id_from": 12,
        "lines": [line(1, qty, lot_allocations=[{"lot_id": native_id, "quantity": qty}])],
    })
    warehouse.post_warehouse_document(db, doc.id, defer_inventory_workflows=True)
    # Associate the real warehouse allocation rows with a simulated invoice.
    doc.source_type = "invoice"
    doc.source_document_id = 501
    db.flush()
    return doc


def test_exact_posted_native_issue_consumes_only_matching_lot(stock):
    db, product, van, native = stock
    _, expected = sales.prepare_native_sale_line(db, 1, van, product, _sale_line(), DAY, {})
    _posted_issue(db, native[1].id, Decimal("1.5"))
    consumed = sales.verify_and_consume_native_sale(db, 1, van, 501, {1: expected})
    assert consumed[0]["native_lot_id"] == native[1].id
    db.flush()
    assert _mirror(db) == {1: Decimal("0.5"), 2: 2}
    db.rollback()
    db.expire_all()
    assert _mirror(db) == {1: 2, 2: 2}


def test_mismatched_posted_issue_never_consumes_mirror(stock):
    db, product, van, native = stock
    _, expected = sales.prepare_native_sale_line(db, 1, van, product, _sale_line(), DAY, {})
    _posted_issue(db, native[1].id, 1)
    with pytest.raises(ApiError) as error:
        sales.verify_and_consume_native_sale(db, 1, van, 501, {1: expected})
    assert error.value.status_code == 409
    assert _mirror(db) == {1: 2, 2: 2}


@pytest.mark.parametrize("scenario,expected", [
    ("ambiguous", "ambiguous_identity"),
    ("no_match", "no_identity_match"),
    ("unique", "candidate_requires_review"),
    ("mismatch", "quantity_mismatch"),
    ("existing", "existing_native_mirror"),
])
def test_legacy_reconciliation_audit_is_read_only(stock, monkeypatch, scenario, expected):
    from app.services.distribution_van_reconciliation import audit_legacy_van_lots
    db, product, van, native = stock
    row = db.query(DistributionVanLot).filter_by(van_id=31, native_lot_id=native[1].id).one()
    row.native_lot_id = None
    row.variant_id = None
    if scenario == "no_match":
        row.lot_code = "UNKNOWN"
    elif scenario != "ambiguous":
        # A distinct manufacturing date resolves the label ambiguity.
        native[2].manufacturing_date = date(2026, 11, 2)
        other = db.query(DistributionVanLot).filter_by(van_id=31, native_lot_id=native[2].id).one()
        other.manufacturing_date = native[2].manufacturing_date
        if scenario == "mismatch":
            row.quantity = Decimal("1.5")
        if scenario == "existing":
            db.add(DistributionVanLot(business_id=1, van_id=31, product_id=1,
                     native_lot_id=native[1].id, variant_id=1, lot_code=row.lot_code,
                     manufacturing_date=row.manufacturing_date, expiry_date=row.expiry_date, quantity=0))
    db.commit()
    before = (row.native_lot_id, row.variant_id, row.quantity, row.lot_code)
    monkeypatch.setattr(db, "commit", lambda: pytest.fail("Audit must not commit"))
    result = audit_legacy_van_lots(db, 1, 31, DAY)
    assert result["read_only"] is True
    assert len(result["rows"]) == 1
    assert result["rows"][0]["status"] == expected
    assert (row.native_lot_id, row.variant_id, row.quantity, row.lot_code) == before
    assert not db.dirty
    with pytest.raises(ApiError) as error:
        audit_legacy_van_lots(db, 2, 31, DAY)
    assert error.value.status_code == 404


def test_legacy_review_lists_only_posted_scoped_warehouse_evidence(stock, monkeypatch):
    from app.services.distribution_van_reconciliation import review_legacy_van_lot_evidence
    db, product, van, native = stock
    row = db.query(DistributionVanLot).filter_by(van_id=31, native_lot_id=native[1].id).one()
    row.native_lot_id = None
    row.variant_id = None
    db.commit()
    row_id = row.id
    monkeypatch.setattr(db, "commit", lambda: pytest.fail("Review must not commit"))
    result = review_legacy_van_lot_evidence(db, 1, 31, row_id, DAY)
    assert result["read_only"] is True
    assert result["approval_granted"] is False
    assert result["historical_identity_proven"] is False
    assert result["candidate"]["status"] == "ambiguous_identity"
    assert result["warehouse_id"] == van.warehouse_id
    evidence = result["posted_warehouse_evidence"]
    assert evidence
    assert {item["native_lot_id"] for item in evidence} == {native[1].id, native[2].id}
    assert all(item["document_date"] <= DAY.isoformat() for item in evidence)
    assert all(item["movement"] == "in" for item in evidence)
    assert row.native_lot_id is None and row.variant_id is None
    assert not db.dirty
    for business_id, van_id, legacy_id in ((2, 31, row_id), (1, 31, -1), (1, -1, row_id)):
        with pytest.raises(ApiError) as error:
            review_legacy_van_lot_evidence(db, business_id, van_id, legacy_id, DAY)
        assert error.value.status_code == 404

@pytest.fixture
def legacy_review(stock, monkeypatch):
    from unittest.mock import Mock
    from sqlalchemy import MetaData
    from sqlalchemy.schema import CreateTable
    from adapters.db.models.distribution import DistributionVanLotApproval, DistributionVanLotRemediation
    from app.services import distribution_van_reconciliation as reconciliation

    db, product, van, native = stock
    table = DistributionVanLotApproval.__table__.to_metadata(MetaData())
    db.execute(CreateTable(table, include_foreign_key_constraints=[]))
    remediation_table = DistributionVanLotRemediation.__table__.to_metadata(MetaData())
    db.execute(CreateTable(remediation_table, include_foreign_key_constraints=[]))
    row = db.query(DistributionVanLot).filter_by(van_id=31, native_lot_id=native[1].id).one()
    row.native_lot_id = None
    row.variant_id = None
    native[2].manufacturing_date = date(2026, 11, 2)
    db.commit()
    monkeypatch.setattr(reconciliation, "business_today", lambda *_: DAY)
    monkeypatch.setattr(reconciliation, "has_business_permission_for_business", lambda *_: True)
    ctx = Mock()
    ctx.get_user_id.return_value = 1
    ctx.can_access_business.side_effect = lambda business_id: business_id == 1
    review = reconciliation.review_legacy_van_lot_evidence(db, 1, 31, row.id, DAY)
    assert review["candidate"]["status"] == "candidate_requires_review"
    payload = dict(ctx=ctx, native_lot_id=native[1].id,
                   review_hash=review["review_hash"],
                   evidence_allocation_ids=[item["allocation_id"] for item in review["posted_warehouse_evidence"]
                                            if item["movement"] == "in"],
                   reason="Reviewed original signed loading manifest")
    assert payload["evidence_allocation_ids"]
    return db, row.id, review, payload


def test_manager_approval_records_snapshot_without_remediation(legacy_review):
    from adapters.db.models.distribution import DistributionVanLotApproval
    from app.services.distribution_van_reconciliation import record_legacy_van_lot_approval

    db, row_id, review, payload = legacy_review
    result = record_legacy_van_lot_approval(db, 1, 31, row_id, **payload)
    assert result["inventory_changed"] is False
    assert result["remediation_applied"] is False
    approval = db.query(DistributionVanLotApproval).one()
    assert approval.review_snapshot == review
    assert approval.approved_by_user_id == 1
    assert approval.reason == payload["reason"]
    row = db.get(DistributionVanLot, row_id)
    assert row.native_lot_id is None and row.variant_id is None and row.quantity == 2
    with pytest.raises(ApiError) as error:
        record_legacy_van_lot_approval(db, 1, 31, row_id, **payload)
    assert error.value.status_code == 409
    assert db.query(DistributionVanLotApproval).count() == 1


@pytest.mark.parametrize("case,status", [
    ("forbidden", 403), ("foreign", 403), ("stale", 409),
    ("bad_evidence", 400), ("wrong_candidate", 409), ("missing_reason", 400),
])
def test_legacy_approval_rejects_invalid_decisions(legacy_review, monkeypatch, case, status):
    from adapters.db.models.distribution import DistributionVanLotApproval
    from app.services import distribution_van_reconciliation as reconciliation

    db, row_id, review, payload = legacy_review
    business_id = 1
    if case == "forbidden":
        monkeypatch.setattr(reconciliation, "has_business_permission_for_business", lambda *_: False)
    elif case == "foreign":
        business_id = 2
    elif case == "stale":
        db.get(DistributionVanLot, row_id).quantity = Decimal("1.5")
        db.commit()
    elif case == "bad_evidence":
        payload["evidence_allocation_ids"] = [999999]
    elif case == "wrong_candidate":
        payload["native_lot_id"] = 999999
    elif case == "missing_reason":
        payload["reason"] = " "
    with pytest.raises(ApiError) as error:
        reconciliation.record_legacy_van_lot_approval(db, business_id, 31, row_id, **payload)
    assert error.value.status_code == status
    assert db.query(DistributionVanLotApproval).count() == 0
    assert db.get(DistributionVanLot, row_id).native_lot_id is None


def test_legacy_approval_commit_failure_rolls_back_audit(legacy_review, monkeypatch):
    from adapters.db.models.distribution import DistributionVanLotApproval
    from app.services.distribution_van_reconciliation import record_legacy_van_lot_approval

    db, row_id, _, payload = legacy_review
    def fail_commit():
        raise RuntimeError("Injected approval commit failure")
    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Injected approval"):
        record_legacy_van_lot_approval(db, 1, 31, row_id, **payload)
    assert db.query(DistributionVanLotApproval).count() == 0
    assert db.get(DistributionVanLot, row_id).native_lot_id is None

def test_approved_identity_remediation_survives_day_change_without_new_evidence(legacy_review, monkeypatch):
    from adapters.db.models.distribution import DistributionVanLot, DistributionVanLotRemediation
    from app.services import distribution_van_reconciliation as reconciliation

    db, row_id, _, payload = legacy_review
    approval = reconciliation.record_legacy_van_lot_approval(
        db, 1, 31, row_id, **payload,
    )
    monkeypatch.setattr(
        reconciliation, "business_today",
        lambda *_: DAY + timedelta(days=1),
    )
    result = reconciliation.remediate_legacy_van_lot(
        db, 1, 31, row_id, ctx=payload["ctx"],
        approval_id=approval["approval_id"],
    )
    row = db.get(DistributionVanLot, row_id)
    event = db.query(DistributionVanLotRemediation).one()
    assert result["status"] == "remediated"
    assert result["quantity_preserved"] is True
    assert result["inventory_movement_created"] is False
    assert row.native_lot_id == payload["native_lot_id"]
    assert Decimal(str(row.quantity)) == Decimal("2")
    assert event.before_snapshot["native_lot_id"] is None
    assert event.after_snapshot["native_lot_id"] == payload["native_lot_id"]


def test_legacy_approval_history_is_scoped_paginated_and_read_only(legacy_review, monkeypatch):
    from app.services import distribution_van_reconciliation as reconciliation

    db, row_id, review, payload = legacy_review
    result = reconciliation.record_legacy_van_lot_approval(db, 1, 31, row_id, **payload)
    monkeypatch.setattr(db, "commit", lambda: pytest.fail("History must not commit"))
    ctx = payload["ctx"]
    history = reconciliation.list_legacy_van_lot_approvals(db, 1, 31, ctx=ctx, limit=1)
    assert history["read_only"] is True
    assert history["next_before_id"] is None
    assert history["items"][0]["approval_id"] == result["approval_id"]
    assert history["items"][0]["review_snapshot"] == review
    assert reconciliation.list_legacy_van_lot_approvals(
        db, 1, 31, ctx=ctx, before_id=result["approval_id"],
    )["items"] == []
    assert reconciliation.list_legacy_van_lot_approvals(db, 1, 99, ctx=ctx)["items"] == []
    with pytest.raises(ApiError) as error:
        reconciliation.list_legacy_van_lot_approvals(db, 2, 31, ctx=ctx)
    assert error.value.status_code == 403
    monkeypatch.setattr(reconciliation, "has_business_permission_for_business", lambda *_: False)
    with pytest.raises(ApiError) as error:
        reconciliation.list_legacy_van_lot_approvals(db, 1, 31, ctx=ctx)
    assert error.value.status_code == 403

def _create_legacy_approval(db, row_id, payload):
    from app.services.distribution_van_reconciliation import record_legacy_van_lot_approval
    result = record_legacy_van_lot_approval(db, 1, 31, row_id, **payload)
    return result["approval_id"]


def test_atomic_legacy_lot_remediation_updates_identity_only(legacy_review):
    from adapters.db.models.distribution import DistributionVanLotRemediation
    from app.services.distribution_van_reconciliation import remediate_legacy_van_lot

    db, row_id, review, payload = legacy_review
    approval_id = _create_legacy_approval(db, row_id, payload)
    row = db.get(DistributionVanLot, row_id)
    quantity_before = Decimal(str(row.quantity))
    documents_before = db.query(models.WarehouseDocument).count()
    allocations_before = db.query(models.WarehouseLineLotAllocation).count()

    result = remediate_legacy_van_lot(
        db, 1, 31, row_id, ctx=payload["ctx"], approval_id=approval_id,
    )
    db.expire_all()
    row = db.get(DistributionVanLot, row_id)
    event = db.query(DistributionVanLotRemediation).one()

    assert result["status"] == "remediated"
    assert result["quantity_preserved"] is True
    assert result["inventory_movement_created"] is False
    assert row.native_lot_id == payload["native_lot_id"]
    assert row.variant_id == 1
    assert Decimal(str(row.quantity)) == quantity_before
    assert event.approval_id == approval_id
    assert event.applied_by_user_id == 1
    assert event.before_snapshot["native_lot_id"] is None
    assert event.after_snapshot["native_lot_id"] == payload["native_lot_id"]
    assert event.before_snapshot["quantity"] == event.after_snapshot["quantity"]
    assert db.query(models.WarehouseDocument).count() == documents_before
    assert db.query(models.WarehouseLineLotAllocation).count() == allocations_before

    with pytest.raises(ApiError) as error:
        remediate_legacy_van_lot(db, 1, 31, row_id, ctx=payload["ctx"], approval_id=approval_id)
    assert error.value.status_code == 409
    assert db.query(DistributionVanLotRemediation).count() == 1


def test_legacy_lot_remediation_rejects_stale_approval_and_preserves_identity(legacy_review):
    from adapters.db.models.distribution import DistributionVanLotRemediation
    from app.services.distribution_van_reconciliation import remediate_legacy_van_lot

    db, row_id, review, payload = legacy_review
    approval_id = _create_legacy_approval(db, row_id, payload)
    row = db.get(DistributionVanLot, row_id)
    row.quantity = Decimal("1.500")
    db.commit()

    with pytest.raises(ApiError) as error:
        remediate_legacy_van_lot(db, 1, 31, row_id, ctx=payload["ctx"], approval_id=approval_id)
    assert error.value.status_code == 409
    db.expire_all()
    row = db.get(DistributionVanLot, row_id)
    assert row.native_lot_id is None and row.variant_id is None
    assert Decimal(str(row.quantity)) == Decimal("1.500")
    assert db.query(DistributionVanLotRemediation).count() == 0


def test_legacy_lot_remediation_rejects_foreign_or_missing_approval(legacy_review):
    from adapters.db.models.distribution import DistributionVanLotRemediation
    from app.services.distribution_van_reconciliation import remediate_legacy_van_lot

    db, row_id, review, payload = legacy_review
    with pytest.raises(ApiError) as error:
        remediate_legacy_van_lot(db, 2, 31, row_id, ctx=payload["ctx"], approval_id=999)
    assert error.value.status_code == 403
    with pytest.raises(ApiError) as error:
        remediate_legacy_van_lot(db, 1, 31, row_id, ctx=payload["ctx"], approval_id=999)
    assert error.value.status_code == 404
    assert db.query(DistributionVanLotRemediation).count() == 0
    assert db.get(DistributionVanLot, row_id).native_lot_id is None


def test_legacy_lot_remediation_rolls_back_identity_and_audit_on_commit_failure(legacy_review, monkeypatch):
    from adapters.db.models.distribution import DistributionVanLotRemediation
    from app.services.distribution_van_reconciliation import remediate_legacy_van_lot

    db, row_id, review, payload = legacy_review
    approval_id = _create_legacy_approval(db, row_id, payload)
    def fail_commit():
        raise RuntimeError("Injected remediation commit failure")
    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Injected remediation"):
        remediate_legacy_van_lot(db, 1, 31, row_id, ctx=payload["ctx"], approval_id=approval_id)
    db.expire_all()
    row = db.get(DistributionVanLot, row_id)
    assert row.native_lot_id is None and row.variant_id is None
    assert db.query(DistributionVanLotRemediation).count() == 0


def test_legacy_lot_remediation_history_is_scoped_and_read_only(legacy_review, monkeypatch):
    from app.services import distribution_van_reconciliation as reconciliation

    db, row_id, review, payload = legacy_review
    approval_id = _create_legacy_approval(db, row_id, payload)
    result = reconciliation.remediate_legacy_van_lot(
        db, 1, 31, row_id, ctx=payload["ctx"], approval_id=approval_id,
    )
    monkeypatch.setattr(db, "commit", lambda: pytest.fail("History must not commit"))
    history = reconciliation.list_legacy_van_lot_remediations(db, 1, 31, ctx=payload["ctx"], limit=1)
    assert history["read_only"] is True
    assert history["next_before_id"] is None
    assert history["items"][0]["remediation_id"] == result["remediation_id"]
    assert history["items"][0]["before_snapshot"]["native_lot_id"] is None
    assert reconciliation.list_legacy_van_lot_remediations(
        db, 1, 31, ctx=payload["ctx"], before_id=result["remediation_id"],
    )["items"] == []
    assert reconciliation.list_legacy_van_lot_remediations(db, 1, 99, ctx=payload["ctx"])["items"] == []
    with pytest.raises(ApiError) as error:
        reconciliation.list_legacy_van_lot_remediations(db, 2, 31, ctx=payload["ctx"])
    assert error.value.status_code == 403
