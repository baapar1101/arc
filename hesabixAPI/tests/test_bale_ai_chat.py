"""مسیریابی چت AI روی وب‌هوک بله (فاز ۱ — تراز تلگرام)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from adapters.api.v1.integrations import bale as bale_mod
from adapters.db.models.bale import BaleAISession
from adapters.db.repositories.bale_repo import BaleAISessionRepository
from app.services.telegram_ai_chat_handler import get_user_by_messenger_chat_id
from app.services.telegram_ai_chat_service import TelegramAIChatService


class _FakeProvider:
	def __init__(self, **kwargs):
		self.sent: list[dict] = []

	def send_text(self, chat_id, text, parse_mode=None, reply_markup=None):
		self.sent.append(
			{"chat_id": chat_id, "text": text, "reply_markup": reply_markup}
		)
		return True

	def answer_callback_query(self, *args, **kwargs):
		return True

	def send_chat_action(self, *args, **kwargs):
		return True


def _settings(_db=None):
	return {"bale_webhook_secret": "secret", "bale_bot_token": "tok"}


def _patch_webhook(monkeypatch, *, crm=False, ai_message=None, ai_callback=None, provider=None):
	prov = provider or _FakeProvider()
	monkeypatch.setattr(bale_mod, "get_effective_notifications_settings", _settings)
	monkeypatch.setattr(bale_mod, "BaleProvider", lambda **kw: prov)
	monkeypatch.setattr(
		bale_mod,
		"dispatch_operator_messenger_message",
		lambda *a, **k: crm,
	)
	captured = {"message": [], "callback": []}

	async def _msg(message, db, provider):
		captured["message"].append(message)
		if ai_message:
			return await ai_message(message, db, provider)
		return True

	async def _cb(cq, db, provider):
		captured["callback"].append(cq)
		if ai_callback:
			return await ai_callback(cq, db, provider)
		return True

	monkeypatch.setattr(bale_mod, "handle_bale_message", _msg)
	monkeypatch.setattr(bale_mod, "handle_bale_callback_query", _cb)
	return prov, captured


def test_bale_ai_session_table_matches_telegram_shape():
	assert BaleAISession.__tablename__ == "bale_ai_sessions"
	cols = set(BaleAISession.__table__.columns.keys())
	assert {"user_id", "chat_id", "session_id", "business_id", "is_active"} <= cols
	assert issubclass(BaleAISessionRepository, object)
	assert hasattr(BaleAISessionRepository, "get_active_session")
	assert hasattr(BaleAISessionRepository, "create_or_update_session")


def test_service_accepts_injected_bale_session_repo():
	repo = MagicMock()
	service = TelegramAIChatService(
		MagicMock(),
		1,
		99,
		_FakeProvider(),
		locale="fa",
		session_repo=repo,
	)
	assert service.session_repo is repo
	assert service.chat_id == 99


def test_get_user_by_messenger_chat_id_uses_bale_column():
	db = MagicMock()
	db.execute.return_value.scalars.return_value.first.return_value = SimpleNamespace(id=7)
	user = get_user_by_messenger_chat_id(db, 55, "bale_chat_id")
	assert user.id == 7
	assert db.execute.called


def test_webhook_rejects_bad_secret(monkeypatch):
	monkeypatch.setattr(bale_mod, "get_effective_notifications_settings", _settings)
	with pytest.raises(HTTPException) as exc:
		bale_mod.bale_webhook("wrong", payload={}, db=MagicMock())
	assert exc.value.status_code == 403


def test_plain_text_goes_to_ai_when_crm_idle(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	result = bale_mod.bale_webhook(
		"secret",
		payload={
			"update_id": 1,
			"message": {
				"text": "فروش این ماه؟",
				"chat": {"id": 42},
				"from": {"language_code": "fa"},
			},
		},
		db=MagicMock(),
	)
	assert result == {"ok": True}
	assert captured["message"][0]["text"] == "فروش این ماه؟"
	assert captured["callback"] == []


def test_menu_command_goes_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	bale_mod.bale_webhook(
		"secret",
		payload={"message": {"text": "/menu", "chat": {"id": 42}}},
		db=MagicMock(),
	)
	assert captured["message"][0]["text"] == "/menu"


def test_start_without_token_goes_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	bale_mod.bale_webhook(
		"secret",
		payload={"message": {"text": "/start", "chat": {"id": 42}}},
		db=MagicMock(),
	)
	assert captured["message"][0]["text"] == "/start"


def test_crm_consumes_plain_text_not_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=True)
	bale_mod.bale_webhook(
		"secret",
		payload={"message": {"text": "سلام مشتری", "chat": {"id": 42}}},
		db=MagicMock(),
	)
	assert captured["message"] == []


def test_edited_message_does_not_hit_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch, crm=False)
	bale_mod.bale_webhook(
		"secret",
		payload={"edited_message": {"text": "ویرایش", "chat": {"id": 42}}},
		db=MagicMock(),
	)
	assert captured["message"] == []


def test_menu_callback_goes_to_ai_not_unsupported(monkeypatch):
	prov, captured = _patch_webhook(monkeypatch)
	result = bale_mod.bale_webhook(
		"secret",
		payload={
			"callback_query": {
				"id": "q1",
				"data": "menu:chat",
				"from": {"id": 42, "language_code": "fa"},
				"message": {"chat": {"id": 42}},
			}
		},
		db=MagicMock(),
	)
	assert result == {"ok": True}
	assert captured["callback"][0]["data"] == "menu:chat"
	assert all("not supported" not in (m.get("text") or "") for m in prov.sent)


def test_approve_callback_goes_to_ai(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch)
	bale_mod.bale_webhook(
		"secret",
		payload={
			"callback_query": {
				"id": "q2",
				"data": "ai:approve:abc123",
				"from": {"id": 42},
				"message": {"chat": {"id": 42}},
			}
		},
		db=MagicMock(),
	)
	assert captured["callback"][0]["data"] == "ai:approve:abc123"


def test_crm_callback_goes_to_shared_handler(monkeypatch):
	_prov, captured = _patch_webhook(monkeypatch)
	bale_mod.bale_webhook(
		"secret",
		payload={
			"callback_query": {
				"id": "q3",
				"data": "crm:start",
				"from": {"id": 42},
				"message": {"chat": {"id": 42}},
			}
		},
		db=MagicMock(),
	)
	assert captured["callback"][0]["data"] == "crm:start"
	assert captured["message"] == []


def test_bale_download_url_accepts_cdn_and_relative_paths():
	from app.services.providers.bale_provider import BALE_API_BASE, BaleProvider

	provider = BaleProvider(bot_token="tok")
	assert provider._download_url("file_1.oga") == f"{BALE_API_BASE}/file/bottok/file_1.oga"
	assert provider._download_url("https://cdn.bale.ai/x.oga") == "https://cdn.bale.ai/x.oga"
	assert provider._download_url("../secret") is None
