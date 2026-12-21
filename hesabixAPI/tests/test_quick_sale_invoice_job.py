from datetime import datetime
from types import SimpleNamespace

from app.services.quick_sale_invoice_job_service import serialize_quick_sale_job


def _job(**kwargs):
    defaults = {
        "id": 1,
        "request_id": "aaaaaaaaaaaaaaaa",
        "status": "failed",
        "invoice_id": None,
        "invoice_code": None,
        "error_code": "INSUFFICIENT_STOCK",
        "error_message": "موجودی کافی نیست",
        "error_details": {"code": "INSUFFICIENT_STOCK"},
        "attempt_count": 1,
        "created_at": datetime(2026, 12, 9, 15),
        "finished_at": datetime(2026, 12, 9, 15, 1),
        "payload": {"lines": [{"product_id": 8, "quantity": 1}]},
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_serialize_failed_job_includes_payload_for_cart_restore() -> None:
    data = serialize_quick_sale_job(_job())
    assert data["status"] == "failed"
    assert data["payload"]["lines"][0]["product_id"] == 8


def test_serialize_completed_job_omits_payload() -> None:
    data = serialize_quick_sale_job(_job(status="completed", payload={"lines": []}))
    assert "payload" not in data
