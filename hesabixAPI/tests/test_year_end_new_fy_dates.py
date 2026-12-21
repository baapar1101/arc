from __future__ import annotations

from datetime import date

import pytest

from app.core.responses import ApiError
from app.services.year_end_closing_service import _resolve_new_fiscal_year_dates


def test_new_fy_dates_reject_start_on_or_before_closing_end():
    with pytest.raises(ApiError) as exc:
        _resolve_new_fiscal_year_dates(date(2026, 3, 20), date(2026, 3, 20), date(2027, 3, 20))
    assert exc.value.detail["error"]["code"] == "INVALID_START_DATE"


def test_new_fy_dates_reject_inverted_range():
    with pytest.raises(ApiError) as exc:
        _resolve_new_fiscal_year_dates(date(2026, 3, 20), date(2027, 3, 21), date(2027, 3, 20))
    assert exc.value.detail["error"]["code"] == "INVALID_DATE_RANGE"


def test_new_fy_dates_auto_starts_day_after_closing_end():
    start, end = _resolve_new_fiscal_year_dates(date(2026, 3, 20), None, None)
    assert start == date(2026, 3, 21)
    assert end > start
