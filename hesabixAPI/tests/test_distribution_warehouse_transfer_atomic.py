"""Exercise real warehouse posting and van mirror under a single transaction."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import BigInteger, Integer, MetaData
from sqlalchemy.schema import CreateTable

from adapters.db import models
from adapters.db.models.distribution import (
    DistributionBusinessSettings, DistributionVan, DistributionVanLot,
)
from app.core.responses import ApiError
from app.services import distribution_service as svc
from app.services import distribution_phase3_service as phase3
from app.services import distribution_field_ops_service as fieldops
from app.services import warehouse_service as warehouse
from app.services.product_variant_service import list_variant_balances
from tests.test_warehouse_transfer_currency import DAY, transfer_db
from tests.test_variant_transfer_posting import native_db, line


@pytest.fixture
def van_db(native_db, monkeypatch):
    db = native_db
    for name in ("inventory_lots", "invoice_item_line_lot_allocations", "distribution_business_settings", "distribution_vans", "distribution_van_lots"):
        table = models.Base.metadata.tables[name].to_metadata(MetaData())
        for column in table.primary_key:
            if isinstance(column.type, BigInteger):
                column.type = Integer()
        db.execute(CreateTable(table, include_foreign_key_constraints=[]))
    db.add(DistributionVan(id=31, business_id=1, user_id=1, warehouse_id=12, code="V", name="Test van"))
    db.commit()
    monkeypatch.setattr(svc, "_ensure_plugin", lambda *_a: None)
    monkeypatch.setattr(phase3, "business_today", lambda *_a: DAY)
    monkeypatch.setattr(fieldops, "business_today", lambda *_a: DAY)
    return db


def _balances(db, wid):
    return {r["variant_id"]: Decimal(r["quantity"]) for r in list_variant_balances(db, 1, 1, wid)}


def _mirror(db):
    return sum(Decimal(str(row.quantity)) for row in db.query(DistributionVanLot).filter_by(business_id=1, van_id=31))


def _load(db, qty=20, **kwargs):
    return phase3.load_van(db, 1, 1, 31, [line(1, qty, "each", **kwargs)], source_warehouse_id=11)


def _unload(db, qty=10):
    return phase3.unload_van(db, 1, 1, 31, [line(1, qty, "each")], dest_warehouse_id=11)


def test_native_load_unload_uses_main_units_and_balanced_accounting(van_db, monkeypatch):
    db = van_db
    events = []
    monkeypatch.setattr(warehouse, "fire_warehouse_inventory_workflows",
                        lambda *_a, **_kw: events.append("workflow"))
    actual_commit = db.commit
    def tracked_commit():
        actual_commit()
        events.append("commit")
    monkeypatch.setattr(db, "commit", tracked_commit)
    loaded = _load(db)
    assert loaded["status"] == "posted"
    assert _mirror(db) == 2
    assert _balances(db, 11) == {1: 8, 2: 12}
    assert _balances(db, 12) == {1: 2}
    assert db.query(models.Document).filter_by(document_type="inventory_transfer").count() == 1
    unloaded = _unload(db)
    assert unloaded["status"] == "posted"
    assert _mirror(db) == 1
    assert _balances(db, 11) == {1: 9, 2: 12}
    assert _balances(db, 12) == {1: 1}
    assert db.query(models.Document).filter_by(document_type="inventory_transfer").count() == 2
    assert events == ["commit", "workflow", "commit", "workflow"]


def test_capacity_failure_after_native_post_rolls_back_all_rows(van_db, monkeypatch):
    db = van_db
    db.get(DistributionVan, 31).max_weight_kg = 1
    db.commit()
    before = db.query(models.WarehouseDocument).count()
    events = []
    monkeypatch.setattr(warehouse, "fire_warehouse_inventory_workflows", lambda *_a, **_kw: events.append("workflow"))
    with pytest.raises(ApiError) as error:
        _load(db, unit_weight_kg=2)
    assert error.value.code == "VAN_OVER_CAPACITY"
    db.expire_all()
    assert _mirror(db) == 0
    assert _balances(db, 11) == {1: 10, 2: 12}
    assert _balances(db, 12) == {}
    assert db.query(models.WarehouseDocument).count() == before
    assert db.query(models.Document).count() == db.query(models.DocumentLine).count() == 0
    assert events == []


def test_unload_mirror_failure_rolls_back_native_warehouse_and_ledger(van_db, monkeypatch):
    db = van_db
    _load(db)
    before = db.query(models.WarehouseDocument).count()
    events = []
    monkeypatch.setattr(warehouse, "fire_warehouse_inventory_workflows", lambda *_a, **_kw: events.append("workflow"))
    consume = fieldops.consume_van_lots_fefo
    def fail_after_consume(*args, **kwargs):
        consume(*args, **kwargs)
        db.flush()
        assert _mirror(db) == 1
        raise ApiError("CONFLICT", "Injected van mirror failure", http_status=409)
    monkeypatch.setattr(fieldops, "consume_van_lots_fefo", fail_after_consume)
    with pytest.raises(ApiError, match="Injected van mirror failure"):
        _unload(db)
    db.expire_all()
    assert _mirror(db) == 2
    assert _balances(db, 11) == {1: 8, 2: 12}
    assert _balances(db, 12) == {1: 2}
    assert db.query(models.WarehouseDocument).count() == before
    assert db.query(models.Document).filter_by(document_type="inventory_transfer").count() == 1
    assert events == []


def test_repeated_transfer_lines_cannot_exceed_source_stock(van_db):
    db = van_db
    before = db.query(models.WarehouseDocument).count()
    with pytest.raises(ApiError):
        phase3.load_van(db, 1, 1, 31, [line(1, 10), line(2, 13)], source_warehouse_id=11)
    assert _mirror(db) == 0
    assert db.query(models.WarehouseDocument).count() == before
    assert _balances(db, 11) == {1: 10, 2: 12}


def test_native_expiry_lot_allocations_drive_van_mirror(van_db):
    from adapters.db.models.inventory_lot import InventoryLot, WarehouseLineLotAllocation
    from app.services.inventory_lot_service import compute_available_lot_stock

    db = van_db
    product = db.get(models.Product, 4)
    product.variant_mode = "none"
    product.track_inventory = True
    product.track_expiry = True
    product.inventory_mode = "bulk"
    product.main_unit = "each"
    db.commit()
    receipt = warehouse.create_manual_warehouse_document(db, 1, 1, {
        "doc_type": "receipt", "document_date": DAY.isoformat(), "warehouse_id_to": 11,
        "lines": [{
            "product_id": 4, "quantity": 5,
            "lot_allocations": [{"lot_code": "BATCH-A", "manufacturing_date": "2026-11-01",
                                 "expiry_date": "2027-01-01", "quantity": 5}],
            "extra_info": {"unit": "main", "unit_cost": 100},
        }],
    })
    warehouse.post_warehouse_document(db, receipt.id)
    db.commit()
    lot = db.query(InventoryLot).filter_by(business_id=1, product_id=4, lot_code="BATCH-A", expiry_date=date(2027, 1, 1)).one()
    result = phase3.load_van(db, 1, 1, 31, [{
        "product_id": 4, "quantity": 3,
        "lot_allocations": [{"lot_id": lot.id, "quantity": 3}],
        "extra_info": {"unit": "main"},
    }], source_warehouse_id=11)
    mirror = db.query(DistributionVanLot).filter_by(van_id=31, product_id=4).one()
    assert (mirror.lot_code, mirror.expiry_date, mirror.manufacturing_date, mirror.quantity) == (
        "BATCH-A", date(2027, 1, 1), date(2026, 11, 1), Decimal(3),
    )
    assert mirror.native_lot_id == lot.id and mirror.variant_id is None
    allocs = db.query(WarehouseLineLotAllocation).join(
        models.WarehouseDocumentLine,
        WarehouseLineLotAllocation.warehouse_document_line_id == models.WarehouseDocumentLine.id,
    ).filter(models.WarehouseDocumentLine.warehouse_document_id == result["warehouse_document_id"]).all()
    assert len(allocs) == 2 and all(a.lot_id == lot.id and a.quantity == 3 for a in allocs)
    assert compute_available_lot_stock(db, 1, 4, 11, lot.id, DAY) == 2
    assert compute_available_lot_stock(db, 1, 4, 12, lot.id, DAY) == 3
    phase3.unload_van(db, 1, 1, 31, [{
        "product_id": 4, "quantity": 1,
        "lot_allocations": [{"lot_id": lot.id, "quantity": 1}],
        "extra_info": {"unit": "main"},
    }], dest_warehouse_id=11)
    db.expire_all()
    assert mirror.quantity == 2
    assert compute_available_lot_stock(db, 1, 4, 11, lot.id, DAY) == 3
    assert compute_available_lot_stock(db, 1, 4, 12, lot.id, DAY) == 2


def test_variant_expiry_lots_with_same_label_remain_independent(van_db):
    from adapters.db.models.inventory_lot import InventoryLot
    from app.services.inventory_lot_service import compute_available_lot_stock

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
    lots = {lot.variant_id: lot for lot in db.query(InventoryLot).filter_by(
        business_id=1, product_id=1, lot_code="SHARED", expiry_date=date(2027, 1, 1),
    ).all()}
    assert set(lots) == {1, 2}
    phase3.load_van(db, 1, 1, 31, [
        line(vid, 2, lot_allocations=[{"lot_id": lots[vid].id, "quantity": 2}])
        for vid in (1, 2)
    ], source_warehouse_id=11)
    rows = {r.variant_id: r for r in db.query(DistributionVanLot).filter_by(van_id=31, product_id=1)}
    assert set(rows) == {1, 2}
    assert all(rows[vid].native_lot_id == lots[vid].id and rows[vid].quantity == 2 for vid in (1, 2))
    phase3.unload_van(db, 1, 1, 31, [
        line(2, 1, lot_allocations=[{"lot_id": lots[2].id, "quantity": 1}])
    ], dest_warehouse_id=11)
    db.expire_all()
    assert rows[1].quantity == 2 and rows[2].quantity == 1
    assert compute_available_lot_stock(db, 1, 1, 12, lots[1].id, DAY) == 2
    assert compute_available_lot_stock(db, 1, 1, 12, lots[2].id, DAY) == 1
    assert _balances(db, 12) == {1: 2, 2: 1}


def test_native_lot_mismatch_or_unresolved_legacy_rejects_without_consumption(van_db):
    from adapters.db.models.inventory_lot import InventoryLot
    db = van_db
    db.add_all([
        InventoryLot(id=501, business_id=1, product_id=1, variant_id=1,
                     lot_code="A", identity_key="native-a", expiry_date=date(2027, 1, 1)),
        InventoryLot(id=502, business_id=1, product_id=1, variant_id=2,
                     lot_code="A", identity_key="native-b", expiry_date=date(2027, 1, 1)),
        InventoryLot(id=503, business_id=2, product_id=2, variant_id=4,
                     lot_code="A", identity_key="foreign", expiry_date=date(2027, 1, 1)),
    ])
    db.commit()
    fieldops.add_native_van_lot(db, 1, 31, 1, 501, 3)
    fieldops.add_native_van_lot(db, 1, 31, 1, 502, 4)
    db.commit()
    with pytest.raises(ApiError):
        fieldops.consume_native_van_lots(db, 1, 31, 1, 5, [
            {"native_lot_id": 501, "quantity": 2},
            {"native_lot_id": 503, "quantity": 3},
        ])
    assert _mirror(db) == 7
    with pytest.raises(ApiError):
        fieldops.consume_native_van_lots(db, 1, 31, 1, 4, [
            {"native_lot_id": 501, "quantity": 2},
            {"native_lot_id": 501, "quantity": 2},
        ])
    assert _mirror(db) == 7
    db.add(DistributionVanLot(business_id=1, van_id=31, product_id=1, lot_code="A",
                              expiry_date=date(2027, 1, 1), quantity=1))
    db.commit()
    with pytest.raises(ApiError) as error:
        fieldops.add_native_van_lot(db, 1, 31, 1, 501, 1)
    assert error.value.status_code == 409
    assert _mirror(db) == 8
