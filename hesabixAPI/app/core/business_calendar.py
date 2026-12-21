"""تاریخ و زمان مؤثر کسب‌وکار (پیش‌فرض منطقهٔ ایران)."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Optional
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
	from sqlalchemy.orm import Session

DEFAULT_BUSINESS_TIMEZONE = "Asia/Tehran"


def business_timezone_name(business_id: Optional[int] = None) -> str:
	"""نام منطقهٔ زمانی کسب‌وکار (یا پیش‌فرض سیستم)."""
	if business_id is not None:
		from app.services.business_timezone_service import get_business_display_timezone_cached

		return get_business_display_timezone_cached(int(business_id))
	from app.services.system_settings_service import get_system_display_timezone_cached

	return get_system_display_timezone_cached()


def business_today(business_id: Optional[int] = None) -> date:
	return datetime.now(ZoneInfo(business_timezone_name(business_id))).date()


def clamp_to_fiscal_year(day: date, start: Optional[date], end: Optional[date]) -> date:
	"""اگر امروز بیرون از سال مالی جاری باشد، موجودی را روی مرز همان سال بخوان."""
	if start is not None and day < start:
		return start
	if end is not None and day > end:
		return end
	return day


def effective_stock_as_of(
	db: Optional["Session"],
	business_id: Optional[int],
	explicit: Optional[date] = None,
) -> date:
	"""تاریخ مؤثر موجودی: تاریخ صریح، وگرنه امروز محدود به سال مالی جاری کسب‌وکار."""
	if explicit is not None:
		return explicit
	today = business_today(business_id)
	if db is None or business_id is None:
		return today
	from adapters.db.repositories.fiscal_year_repo import FiscalYearRepository

	fy = FiscalYearRepository(db).get_current_for_business(int(business_id))
	if fy is None:
		return today
	return clamp_to_fiscal_year(today, fy.start_date, fy.end_date)


def business_now(business_id: Optional[int] = None) -> datetime:
	return datetime.now(ZoneInfo(business_timezone_name(business_id)))


def business_day_utc_bounds(business_id: Optional[int], day: date) -> tuple[datetime, datetime]:
	"""شروع و پایان روز تقویم کسب‌وکار، به‌صورت datetime ناآگاه UTC (مطابق ذخیره‌سازی utcnow)."""
	tz = ZoneInfo(business_timezone_name(business_id))
	start_local = datetime.combine(day, datetime.min.time(), tzinfo=tz)
	end_local = datetime.combine(day, datetime.max.time(), tzinfo=tz)
	return (
		start_local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None),
		end_local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None),
	)
