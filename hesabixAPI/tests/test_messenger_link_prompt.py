from __future__ import annotations

from types import SimpleNamespace

from app.services.messenger_link_prompt import build_messenger_link_prompt


def _user(**kwargs):
	defaults = {
		"telegram_chat_id": None,
		"bale_chat_id": None,
		"messenger_link_prompt_dismissed": False,
	}
	defaults.update(kwargs)
	return SimpleNamespace(**defaults)


def test_should_prompt_when_neither_linked_and_bot_configured(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"telegram_bot_token": "tg", "bale_bot_token": "bale"},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: True,
	)
	data = build_messenger_link_prompt(None, _user())
	assert data["should_prompt"] is True
	assert data["telegram_configured"] is True
	assert data["bale_configured"] is True


def test_no_prompt_when_telegram_linked(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"telegram_bot_token": "tg", "bale_bot_token": "bale"},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: True,
	)
	data = build_messenger_link_prompt(None, _user(telegram_chat_id=11))
	assert data["should_prompt"] is False
	assert data["telegram_linked"] is True


def test_no_prompt_when_bale_linked(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"telegram_bot_token": "tg", "bale_bot_token": "bale"},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: True,
	)
	data = build_messenger_link_prompt(None, _user(bale_chat_id=22))
	assert data["should_prompt"] is False
	assert data["bale_linked"] is True


def test_no_prompt_when_dismissed(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"telegram_bot_token": "tg"},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: True,
	)
	data = build_messenger_link_prompt(None, _user(messenger_link_prompt_dismissed=True))
	assert data["should_prompt"] is False
	assert data["dismissed"] is True


def test_no_prompt_when_admin_disabled(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"telegram_bot_token": "tg"},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: False,
	)
	data = build_messenger_link_prompt(None, _user())
	assert data["should_prompt"] is False
	assert data["prompt_enabled"] is False


def test_no_prompt_when_no_bot_configured(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"telegram_bot_token": "", "bale_bot_token": None},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: True,
	)
	data = build_messenger_link_prompt(None, _user())
	assert data["should_prompt"] is False
	assert data["telegram_configured"] is False
	assert data["bale_configured"] is False


def test_prompt_when_only_bale_configured(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.get_effective_notifications_settings",
		lambda db: {"bale_bot_token": "bale"},
	)
	monkeypatch.setattr(
		"app.services.messenger_link_prompt.is_messenger_link_prompt_enabled",
		lambda db: True,
	)
	data = build_messenger_link_prompt(None, _user())
	assert data["should_prompt"] is True
	assert data["telegram_configured"] is False
	assert data["bale_configured"] is True
