"""فاز ۳ ربات: پلن، گزارش دکمه‌ای، صوت، عکس فاکتور."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.messenger_ai_channel import should_route_message_to_ai
from app.services.messenger_ai_media import extract_messenger_media, should_route_message_to_ai as route_media
from app.services.messenger_ai_plans import format_plan_line, period_from_token
from app.services.messenger_ai_reports import format_quick_report, report_period_range
from app.services.messenger_ai_webhook import route_messenger_inbound
from adapters.api.v1.integrations import telegram as tg_mod
from adapters.api.v1.integrations import bale as bale_mod


def test_extract_voice_and_photo():
	voice = extract_messenger_media({
		"voice": {"file_id": "v1", "mime_type": "audio/ogg", "file_size": 12},
		"chat": {"id": 1},
	})
	assert voice is not None
	assert voice.kind == "voice"
	assert voice.file_id == "v1"

	photo = extract_messenger_media({
		"photo": [
			{"file_id": "p-small", "file_size": 100},
			{"file_id": "p-big", "file_size": 900_000},
		],
		"caption": "فاکتور",
	})
	assert photo is not None
	assert photo.kind == "photo"
	assert photo.file_id == "p-big"
	assert photo.caption == "فاکتور"

	image_doc = extract_messenger_media({
		"document": {"file_id": "d1", "mime_type": "image/png", "file_name": "inv.png"},
	})
	assert image_doc is not None
	assert image_doc.kind == "document_image"

	assert extract_messenger_media({"text": "سلام"}) is None
	pdf = extract_messenger_media({
		"document": {"file_id": "pdf", "mime_type": "application/pdf", "file_name": "inv.pdf"},
	})
	assert pdf is not None
	assert pdf.kind == "document"
	assert pdf.filename == "inv.pdf"


def test_should_route_voice_and_photo_not_pdf():
	assert should_route_message_to_ai({"voice": {"file_id": "v1"}, "chat": {"id": 1}}) is True
	assert route_media({"photo": [{"file_id": "p1"}]}) is True
	assert should_route_message_to_ai({"text": "فروش؟"}) is True
	assert should_route_message_to_ai({"text": "/crmchat"}) is False
	assert should_route_message_to_ai({"document": {"file_id": "x", "mime_type": "application/pdf"}}) is True


def test_period_token_and_plan_line():
	assert period_from_token("m") == "monthly"
	assert period_from_token("y") == "yearly"
	assert period_from_token("nope") == ""
	line = format_plan_line(
		{"id": 3, "name": "Pro", "plan_type": "subscription", "pricing_config": {"subscription": {"monthly_price": 10}}},
		current_id=3,
	)
	assert "Pro" in line
	assert "✅" in line


def test_report_period_range_today(monkeypatch):
	monkeypatch.setattr(
		"app.services.messenger_ai_reports.business_today",
		lambda business_id: date(2026, 12, 9),
	)
	assert report_period_range("today", 1) == ("2026-12-09", "2026-12-09")
	start, end = report_period_range("week", 1)
	assert end == "2026-12-09"
	assert start == "2026-12-03"
	assert report_period_range("month", 1)[0] == "2026-12-01"
	assert report_period_range("year", 1)[0] == "2026-01-01"


def test_format_quick_report_includes_summaries():
	text = format_quick_report(
		{
			"from_date": "2026-12-01",
			"to_date": "2026-12-09",
			"has_any": True,
			"sales": {"summary": {"total_invoice_count": 4, "total_net": 120000}},
			"purchases": {"summary": {"total_invoice_count": 1, "total_net": 5000}},
			"customers": {"items": [{"person_name": "احمدی", "total_sales": 80000}]},
		},
		title="گزارش",
	)
	assert "120,000" in text
	assert "احمدی" in text
	assert "فروش" in text


def test_webhook_routes_voice_when_crm_idle(monkeypatch):
	captured = {"message": []}

	async def _msg(message, db, provider):
		captured["message"].append(message)
		return True

	monkeypatch.setattr(tg_mod, "get_effective_notifications_settings", lambda db=None: {
		"telegram_webhook_secret": "secret",
		"telegram_bot_token": "tok",
	})
	monkeypatch.setattr(tg_mod, "TelegramProvider", lambda **kw: SimpleNamespace(
		send_text=lambda *a, **k: True,
		answer_callback_query=lambda *a, **k: True,
	))
	monkeypatch.setattr(tg_mod, "dispatch_operator_messenger_message", lambda *a, **k: False)
	monkeypatch.setattr(tg_mod, "handle_telegram_message", _msg)
	monkeypatch.setattr(tg_mod, "handle_telegram_callback_query", lambda *a, **k: True)
	result = tg_mod.telegram_webhook(
		"secret",
		payload={"message": {"voice": {"file_id": "v1"}, "chat": {"id": 7}}},
		db=MagicMock(),
	)
	assert result == {"ok": True}
	assert captured["message"][0]["voice"]["file_id"] == "v1"


def test_webhook_routes_photo_on_bale(monkeypatch):
	captured = {"message": []}

	async def _msg(message, db, provider):
		captured["message"].append(message)
		return True

	monkeypatch.setattr(bale_mod, "get_effective_notifications_settings", lambda db=None: {
		"bale_webhook_secret": "secret",
		"bale_bot_token": "tok",
	})
	monkeypatch.setattr(bale_mod, "BaleProvider", lambda **kw: SimpleNamespace(
		send_text=lambda *a, **k: True,
		answer_callback_query=lambda *a, **k: True,
	))
	monkeypatch.setattr(bale_mod, "dispatch_operator_messenger_message", lambda *a, **k: False)
	monkeypatch.setattr(bale_mod, "handle_bale_message", _msg)
	monkeypatch.setattr(bale_mod, "handle_bale_callback_query", lambda *a, **k: True)
	bale_mod.bale_webhook(
		"secret",
		payload={"message": {"photo": [{"file_id": "p1"}], "chat": {"id": 9}}},
		db=MagicMock(),
	)
	assert captured["message"][0]["photo"][0]["file_id"] == "p1"


def test_route_inbound_shared_voice():
	captured = {"m": []}

	async def handle_message(message, db, provider):
		captured["m"].append(message)
		return True

	async def handle_callback(*a, **k):
		return True

	route_messenger_inbound(
		platform="telegram",
		payload={"message": {"voice": {"file_id": "v"}, "chat": {"id": 1}}},
		db=MagicMock(),
		provider=SimpleNamespace(send_text=lambda *a, **k: True),
		handle_message=handle_message,
		handle_callback=handle_callback,
		dispatch=lambda *a, **k: False,
	)
	assert captured["m"]


def test_main_menu_includes_reports_and_plans(monkeypatch):
	from app.services.telegram_ai_chat_service import MessengerAIChatService
	import app.services.telegram_ai_chat_service as svc_mod

	monkeypatch.setattr(svc_mod, "user_has_crm_web_chat_messenger_access", lambda *a, **k: False)
	sent = []

	class P:
		def send_text(self, chat_id, text, parse_mode=None, reply_markup=None):
			sent.append(reply_markup)
			return True

	ctx = SimpleNamespace(
		can_access_support_operator=lambda: False,
		is_superadmin=lambda: False,
		user=SimpleNamespace(id=1),
	)
	svc = MessengerAIChatService(
		MagicMock(),
		1,
		2,
		P(),
		locale="en",
		session_repo=MagicMock(),
		platform="telegram",
	)
	svc.send_main_menu(ctx)  # type: ignore[arg-type]
	inline = next(m for m in sent if m and "inline_keyboard" in m)
	buttons = [b["callback_data"] for row in inline["inline_keyboard"] for b in row]
	assert "menu:reports" in buttons
	assert "menu:plans" in buttons
	assert "menu:settings" in buttons
	assert "menu:help" in buttons
	bar = next(m for m in sent if m and "keyboard" in m)
	labels = [b["text"] for row in bar["keyboard"] for b in row]
	assert any("reports" in t.lower() or "گزارش" in t for t in labels)
	assert any("plan" in t.lower() or "پلن" in t for t in labels)


def test_plan_callback_dispatches_period():
	from app.services.telegram_ai_chat_handler import handle_plan_callback
	import asyncio

	svc = SimpleNamespace(
		send_plans_menu=lambda ctx: "menu",
		send_plan_periods=lambda ctx, pid: ("periods", pid),
		confirm_plan_subscribe=lambda ctx, pid, period: ("buy", pid, period),
	)
	assert asyncio.run(handle_plan_callback(svc, MagicMock(), ["4"])) == ("periods", 4)
	assert asyncio.run(handle_plan_callback(svc, MagicMock(), ["4", "m"])) == ("buy", 4, "monthly")
