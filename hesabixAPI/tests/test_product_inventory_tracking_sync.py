from pathlib import Path
from unittest.mock import MagicMock

from app.services.product_inventory_tracking_sync import (
    _set_line_inventory_tracked,
    product_has_stale_inventory_tracking_lines,
    sync_product_inventory_tracking_change,
)


def test_set_line_inventory_tracked_updates_when_different() -> None:
    line = MagicMock()
    line.extra_info = {"inventory_tracked": False, "movement": "in"}
    changed = _set_line_inventory_tracked(line, True)
    assert changed is True
    assert line.extra_info["inventory_tracked"] is True


def test_set_line_inventory_tracked_skips_when_same() -> None:
    line = MagicMock()
    line.extra_info = {"inventory_tracked": True}
    changed = _set_line_inventory_tracked(line, True)
    assert changed is False


def test_product_has_stale_inventory_tracking_lines_detects_mismatch() -> None:
    line = MagicMock()
    line.extra_info = {"inventory_tracked": False}
    document = MagicMock()
    db = MagicMock()
    db.query.return_value.join.return_value.filter.return_value.order_by.return_value.all.return_value = [
        (line, document)
    ]
    assert product_has_stale_inventory_tracking_lines(
        db,
        business_id=1,
        product_id=10,
        expected_tracked=True,
    )


def test_sync_does_not_rewrite_posted_documents_when_tracking_unchanged() -> None:
    db = MagicMock()
    result = sync_product_inventory_tracking_change(
        db,
        business_id=1,
        product_id=10,
        old_track_inventory=True,
        new_track_inventory=True,
    )
    assert result["changed"] is False
    assert result["lines_updated"] == 0
    assert result["documents_synced"] == 0
    db.query.assert_not_called()


def test_sync_does_not_rewrite_posted_documents_when_tracking_toggled() -> None:
    db = MagicMock()
    result = sync_product_inventory_tracking_change(
        db,
        business_id=1,
        product_id=10,
        old_track_inventory=False,
        new_track_inventory=True,
        user_id=7,
    )
    assert result["changed"] is False
    assert result["lines_updated"] == 0
    assert result["documents_synced"] == 0
    assert result.get("rewrote_history") is False
    db.query.assert_not_called()
    db.add.assert_not_called()
    db.delete.assert_not_called()


def test_sync_module_has_no_warehouse_rebuild_helpers() -> None:
    src = Path(__file__).resolve().parents[1] / "app" / "services" / "product_inventory_tracking_sync.py"
    text = src.read_text(encoding="utf-8")
    assert "_create_warehouse_documents_for_invoice" not in text
    assert "_remove_old_invoice_warehouse_documents" not in text
    assert "_stamp_missing_invoice_warehouses" not in text
    assert "_sync_invoice_warehouse_documents" not in text


def test_update_product_does_not_call_inventory_history_sync() -> None:
    path = Path(__file__).resolve().parents[1] / "app" / "services" / "product_service.py"
    text = path.read_text(encoding="utf-8")
    start = text.find("def update_product(")
    assert start >= 0
    end = text.find("\ndef ", start + 1)
    body = text[start:end] if end >= 0 else text[start:]
    assert "sync_product_inventory_tracking_change" not in body
    assert "product_has_stale_inventory_tracking_lines" not in body
    assert "from app.services.product_inventory_tracking_sync import" not in text
