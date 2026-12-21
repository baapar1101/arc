from unittest.mock import MagicMock

from app.services.system_settings_service import is_unverified_contact_reminder_enabled


def test_unverified_contact_reminder_defaults_true():
	db = MagicMock()
	db.execute.return_value.scalars.return_value.first.return_value = None
	assert is_unverified_contact_reminder_enabled(db) is True


def test_unverified_contact_reminder_can_be_disabled():
	db = MagicMock()
	row = MagicMock()
	row.value_string = "false"
	db.execute.return_value.scalars.return_value.first.return_value = row
	assert is_unverified_contact_reminder_enabled(db) is False
