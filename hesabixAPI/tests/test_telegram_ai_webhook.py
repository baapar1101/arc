"""مسیریابی وب‌هوک تلگرام — همان قرارداد فاز ۲ با بله."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from adapters.api.v1.integrations import telegram as tg_mod


class _FakeProvider:
	def __init__(self, **kwargs):
		self.sent: list[dict] = []

	def send_text(self, chat_id, text, parse_mode=None, reply_markup=None):
		self.sent.append({"chat_id": chat_id, "text": text, "reply_markup": reply_markup})
		return True

	def answer_callback_query(self, *args, **kwargs):
		return True

	def send_chat_action(self, *args, **kwargs):
		return True


def _settings(_db=None):
	return {"telegram_webhook_secret": "secret", "telegram_bot_token": "tok"}


def _patch_webhook(monkeypatch, *, crm=False):
	prov = _FakeProvider()
	monkeypatch.setattr(tg_mod, "get_effective_notifications_settings", _settings)
	monkeypatch.setattr(tg_mod, "TelegramProvider", lambda **kw: prov)
	monkeypatch.setattr(tg_mod, "dispatch_operator_messenger_message", lambda *a, **k: crm)
	captured = {"message": [], "callback": []}

	async def _msg(message, db, provider):
		captured["message"].append(message)
		return True

	async def _cb(cq, db, provider):
		captured["callback"].append(cq)
		return True

	monkeypatch.setattr(tg_mod, "handle_telegram_message", _msg)
	monkeypatch.setattr(tg_mod, "handle_telegram_callback_query", _cb)
	return prov, captured


def test_telegram_webhook_rejects_bad_secret(monkeypatch):
	monkeypatch.setattr(tg_mod, "get_effective_notifications_settings", _settings)
	with pytest.raises(HTTPException) as exc:
		tg_mod.telegram_webhook("wrong", payload={}, db=MagicMock())
	assert exc.value.status_code == 403


def test_telegram_plain_text_goes_to_ai_when_crm_idle(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	result = tg_mod.telegram_webhook(
		"secret",
		payload={"message": {"text": "فروش این ماه؟", "chat": {"id": 7}}},
		db=MagicMock(),
	)
	assert result == {"ok": True}
	assert captured["message"][0]["text"] == "فروش این ماه؟"


def test_telegram_menu_command_goes_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	tg_mod.telegram_webhook(
		"secret",
		payload={"message": {"text": "/menu@HesabixBot", "chat": {"id": 7}}},
		db=MagicMock(),
	)
	assert captured["message"][0]["text"] == "/menu@HesabixBot"


def test_telegram_crm_command_does_not_go_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	tg_mod.telegram_webhook(
		"secret",
		payload={"message": {"text": "/crmchat", "chat": {"id": 7}}},
		db=MagicMock(),
	)
	assert captured["message"] == []


def test_telegram_crm_consumes_plain_text_not_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=True)
	tg_mod.telegram_webhook(
		"secret",
		payload={"message": {"text": "سلام مشتری", "chat": {"id": 7}}},
		db=MagicMock(),
	)
	assert captured["message"] == []


def test_telegram_menu_callback_goes_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch)
	tg_mod.telegram_webhook(
		"secret",
		payload={
			"callback_query": {
				"id": "q1",
				"data": "menu:chat",
				"from": {"id": 7},
				"message": {"chat": {"id": 7}},
			}
		},
		db=MagicMock(),
	)
	assert captured["callback"][0]["data"] == "menu:chat"


def test_telegram_approve_callback_goes_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch)
	tg_mod.telegram_webhook(
		"secret",
		payload={
			"callback_query": {
				"id": "q2",
				"data": "ai:approve:abc",
				"from": {"id": 7},
				"message": {"chat": {"id": 7}},
			}
		},
		db=MagicMock(),
	)
	assert captured["callback"][0]["data"] == "ai:approve:abc"
