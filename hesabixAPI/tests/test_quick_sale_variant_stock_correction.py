from datetime import date

import pytest

from app.core.responses import ApiError
from app.services.inventory_discrepancy_service import _correction_request_fingerprint
from app.services.quick_sale_invoice_job_service import _error_data


@pytest.mark.parametrize("error_code", ["INSUFFICIENT_STOCK", "VARIANT_INSUFFICIENT_STOCK"])
def test_queue_keeps_each_variant_identity_when_persisting_stock_failure(error_code):
    rows = [
        {
            "product_id": 2,
            "warehouse_id": 5,
            "variant_id": 10,
            "variant_title": "آبی",
            "shortage_quantity": 1,
        },
        {
            "product_id": 2,
            "warehouse_id": 5,
            "variant_id": 11,
            "variant_title": "قرمز",
            "shortage_quantity": 1,
        },
    ]
    error = ApiError(
        error_code,
        "stock shortage",
        http_status=409,
        details={"shortages": [{**row, "internal": "drop"} for row in rows]},
    )
    code, _, retryable, details = _error_data(error)
    assert code == error_code
    assert not retryable
    assert details == {"shortages": rows}


def test_replay_fingerprint_distinguishes_variant_and_confirmed_count():
    day = date(2026, 11, 28)
    row = {"product_id": 2, "warehouse_id": 5, "variant_id": 10, "quantity": 1, "physical_count": 5}
    first = _correction_request_fingerprint(day, [row])
    assert first == _correction_request_fingerprint(day, [row | {"physical_count": "5.000000"}])
    assert first != _correction_request_fingerprint(day, [row | {"variant_id": 11}])
    assert first != _correction_request_fingerprint(day, [row | {"physical_count": 6}])
