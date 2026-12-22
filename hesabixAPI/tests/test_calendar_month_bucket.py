"""Month buckets must follow the user's calendar, not Gregorian month numbers."""

from datetime import date

from app.core.date_input import (
    calendar_month_key,
    calendar_month_parts,
    format_calendar_month_key,
)
from app.services.product_commercial_insights_service import _bucket_key


def test_jalali_month_key_uses_shamsi_month_boundaries():
    assert calendar_month_key(date(2026, 12, 18), "jalali") == "1405-09"
    assert calendar_month_key(date(2026, 12, 21), "jalali") == "1405-09"
    assert calendar_month_key(date(2026, 12, 22), "jalali") == "1405-10"
    assert calendar_month_key(date(2026, 12, 18), "gregorian") == "2026-12"


def test_jalali_month_start_is_first_day_of_shamsi_month():
    year, month, key, start = calendar_month_parts(date(2026, 12, 18), "jalali")
    assert (year, month, key) == (1405, 9, "1405-09")
    assert start == date(2026, 11, 22)

    year, month, key, start = calendar_month_parts(date(2026, 12, 22), "jalali")
    assert (year, month, key) == (1405, 10, "1405-10")
    assert start == date(2026, 12, 22)


def test_commercial_insights_month_bucket_follows_calendar():
    assert _bucket_key("month", date(2026, 12, 18), "jalali") == ("1405-09", "1405-09")
    assert _bucket_key("month", date(2026, 12, 18), "gregorian") == ("2026-12", "2026-12")


def test_format_calendar_month_key_for_jalali_export():
    assert format_calendar_month_key("1405-09", "jalali", locale="fa") == "آذر 1405"
    assert format_calendar_month_key("2026-12", "jalali", locale="fa") == "آذر 1405"
