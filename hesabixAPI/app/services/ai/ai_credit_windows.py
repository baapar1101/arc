"""پنجره‌های کردیت بر اساس تاریخ تهران."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Tuple
from zoneinfo import ZoneInfo

import jdatetime

TEHRAN = ZoneInfo("Asia/Tehran")


def tehran_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(TEHRAN)
    if now.tzinfo is None:
        return now.replace(tzinfo=ZoneInfo("UTC")).astimezone(TEHRAN)
    return now.astimezone(TEHRAN)


def _start_of_day(local: datetime) -> datetime:
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def daily_window(now: datetime | None = None) -> Tuple[datetime, datetime, str]:
    local = tehran_now(now)
    start = _start_of_day(local)
    end = start + timedelta(days=1)
    return start, end, start.strftime("%Y-%m-%d")


def weekly_window(now: datetime | None = None) -> Tuple[datetime, datetime, str]:
    local = tehran_now(now)
    # Saturday = 5 in Python weekday()? Monday=0 ... Saturday=5
    days_since_saturday = (local.weekday() - 5) % 7
    start = _start_of_day(local) - timedelta(days=days_since_saturday)
    end = start + timedelta(days=7)
    return start, end, start.strftime("%Y-%m-%d")


def monthly_window(now: datetime | None = None) -> Tuple[datetime, datetime, str]:
    local = tehran_now(now)
    jalali = jdatetime.datetime.fromgregorian(datetime=local.replace(tzinfo=None))
    start_j = jdatetime.datetime(jalali.year, jalali.month, 1, 0, 0, 0)
    if jalali.month == 12:
        end_j = jdatetime.datetime(jalali.year + 1, 1, 1, 0, 0, 0)
    else:
        end_j = jdatetime.datetime(jalali.year, jalali.month + 1, 1, 0, 0, 0)
    start = start_j.togregorian().replace(tzinfo=TEHRAN)
    end = end_j.togregorian().replace(tzinfo=TEHRAN)
    return start, end, f"{jalali.year:04d}-{jalali.month:02d}"


def window_bounds_utc(now: datetime | None = None) -> Dict[str, Dict[str, datetime | str]]:
    daily_start, daily_end, daily_key = daily_window(now)
    weekly_start, weekly_end, weekly_key = weekly_window(now)
    monthly_start, monthly_end, monthly_key = monthly_window(now)

    def utc_naive(value: datetime) -> datetime:
        return value.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

    return {
        "daily": {"start": utc_naive(daily_start), "end": utc_naive(daily_end), "reset_at": daily_end.isoformat(), "key": daily_key},
        "weekly": {"start": utc_naive(weekly_start), "end": utc_naive(weekly_end), "reset_at": weekly_end.isoformat(), "key": weekly_key},
        "monthly": {"start": utc_naive(monthly_start), "end": utc_naive(monthly_end), "reset_at": monthly_end.isoformat(), "key": monthly_key},
    }
