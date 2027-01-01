from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.database_backup_jobs import default_schedule, schedule_slot


TEHRAN = ZoneInfo("Asia/Tehran")


def test_schedule_slot_waits_until_hour():
	schedule = default_schedule()
	schedule["enabled"] = True
	schedule["hour"] = 3
	now = datetime(2027, 1, 1, 2, 30, tzinfo=TEHRAN)
	assert schedule_slot(schedule, now) is None


def test_schedule_slot_fires_once_per_day():
	schedule = default_schedule()
	schedule["enabled"] = True
	schedule["hour"] = 3
	now = datetime(2027, 1, 1, 3, 5, tzinfo=TEHRAN)
	slot = schedule_slot(schedule, now)
	assert slot == "2027-01-01T03"
	schedule["last_slot"] = slot
	assert schedule_slot(schedule, now) is None


def test_weekly_schedule_requires_weekday():
	schedule = default_schedule()
	schedule["enabled"] = True
	schedule["frequency"] = "weekly"
	schedule["weekday"] = 4
	schedule["hour"] = 3
	friday = datetime(2027, 1, 1, 4, 0, tzinfo=TEHRAN)  # Friday
	thursday = datetime(2026, 12, 31, 4, 0, tzinfo=TEHRAN)
	assert schedule_slot(schedule, friday) == "2027-01-01T03"
	assert schedule_slot(schedule, thursday) is None
