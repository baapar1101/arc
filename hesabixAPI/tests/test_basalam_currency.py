"""تبدیل واحد پول باسلام ↔ ریال داخلی و آمادگی ارز سینک."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from adapters.db.models.business import Business
from adapters.db.models.currency import Currency
from app.core.responses import ApiError
from app.services import basalam_integration_service as bas


def test_incoming_toman_multiplies_by_ten() -> None:
    s = {"basalam_monetary_unit": "toman"}
    assert bas._incoming_basalam_amount_to_rial_amount(15000, s) == 150000.0


def test_incoming_rial_no_change() -> None:
    s = {"basalam_monetary_unit": "rial"}
    assert bas._incoming_basalam_amount_to_rial_amount(150000, s) == 150000.0


def test_outbound_toman_divides_by_ten() -> None:
    s = {"basalam_monetary_unit": "toman"}
    assert bas._internal_rial_amount_to_basalam_wire(150000, s) == 15000.0


def test_normalize_monetary_unit_typo_defaults_to_rial() -> None:
    prev = bas._default_settings()
    out = bas._normalize_settings({"basalam_monetary_unit": "unknown"}, prev)
    assert out["basalam_monetary_unit"] == "rial"


def test_normalize_monetary_unit_persian_label() -> None:
    prev = bas._default_settings()
    out = bas._normalize_settings({"basalam_monetary_unit": "تومان"}, prev)
    assert out["basalam_monetary_unit"] == "toman"


class _Query:
    def __init__(self, result):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._result


def _currency_db(*, business, currency):
    db = MagicMock()

    def query(model, *rest):
        if model is Business:
            return _Query(business)
        if model is Currency:
            return _Query(currency)
        raise AssertionError(f"unexpected query model: {model!r}")

    db.query.side_effect = query
    return db


def test_currency_validation_allows_secondary_aed_when_default_is_irr() -> None:
    db = _currency_db(
        business=SimpleNamespace(id=7, default_currency_id=1),
        currency=SimpleNamespace(id=1, code="IRR"),
    )
    result = bas._basalam_currency_validation(db, 7)
    assert result["issues"] == []
    assert result["default_currency_code"] == "IRR"
    assert result["invalid_secondary_currency_codes"] == []
    bas._ensure_business_irr_only_for_basalam(db, 7)


def test_currency_validation_rejects_non_irr_default() -> None:
    db = _currency_db(
        business=SimpleNamespace(id=7, default_currency_id=2),
        currency=SimpleNamespace(id=2, code="AED"),
    )
    result = bas._basalam_currency_validation(db, 7)
    assert result["default_currency_code"] == "AED"
    assert result["issues"][0]["code"] == "BASALAM_REQUIRES_IRR_DEFAULT_CURRENCY"
    with pytest.raises(ApiError) as exc:
        bas._ensure_business_irr_only_for_basalam(db, 7)
    assert exc.value.code == "BASALAM_REQUIRES_IRR_DEFAULT_CURRENCY"


def test_currency_validation_requires_default_currency() -> None:
    db = _currency_db(
        business=SimpleNamespace(id=7, default_currency_id=None),
        currency=None,
    )
    result = bas._basalam_currency_validation(db, 7)
    assert result["issues"][0]["code"] == "BASALAM_CURRENCY_NOT_SET"
