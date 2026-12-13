"""دستورها، کیبورد پایین، زبان و setMyCommands ربات تلگرام/بله."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.messenger_bot_ux import (
	MESSENGER_DEFAULT_LOCALE,
	action_from_command,
	bot_commands_for_locale,
	ensure_global_command_menu,
	help_text,
	home_action_from_text,
	button_label,
	home_reply_keyboard,
	persist_messenger_locale,
	register_messenger_bot_commands,
	reset_global_command_menu_state,
)
from app.services.providers.bale_provider import bale_reply_markup
from app.services.telegram_ai_chat_text import telegram_locale_from


def test_default_locale_is_fa_without_language_code():
	assert telegram_locale_from({}) == MESSENGER_DEFAULT_LOCALE
	assert telegram_locale_from({"from": {}}) == "fa"
	assert telegram_locale_from({"from": {"language_code": "en"}}) == "en"
	assert telegram_locale_from({"from": {"language_code": "fa"}}) == "fa"


def test_user_messenger_locale_wins_over_telegram_language_code():
	user = SimpleNamespace(messenger_locale="ar")
	assert telegram_locale_from({"from": {"language_code": "en"}}, user=user) == "ar"
	assert telegram_locale_from({"from": {"language_code": "en"}}, preferred="tr") == "tr"


def test_command_and_reply_button_map_to_actions():
	assert action_from_command("/chat@Bot") is None  # caller strips via messenger_bot_command
	from app.services.messenger_ai_channel import messenger_bot_command

	assert action_from_command(messenger_bot_command("/chat@Bot")) == "chat"
	assert action_from_command("/reports") == "reports"
	assert action_from_command("/crm") is None
	assert home_action_from_text("💬 Chat with AI", "en") == "chat"
	assert home_action_from_text("📊 گزارش‌های سریع", "fa") == "reports"
	assert home_action_from_text("🌐 Language", "en") == "settings"
	assert home_action_from_text("❓ راهنما", "fa") == "help"


def test_help_lists_standard_commands():
	en = help_text("en")
	fa = help_text("fa")
	for body in (en, fa):
		assert "/chat" in body
		assert "/crm" in body
		assert "/reports" in body
		assert "/settings" in body


def test_home_keyboard_hides_crm_without_access():
	kb = home_reply_keyboard("en", has_crm=False, has_tickets=False, has_admin=False)
	labels = [b["text"] for row in kb["keyboard"] for b in row]
	assert "🖥 CRM web chat" not in labels
	assert "🎫 Support tickets" not in labels
	assert kb["resize_keyboard"] is True
	kb2 = home_reply_keyboard("en", has_crm=True, has_tickets=True, has_admin=True)
	labels2 = [b["text"] for row in kb2["keyboard"] for b in row]
	assert "🖥 CRM web chat" in labels2
	assert "👥 System admin" in labels2


def test_bot_commands_include_ai_and_crm():
	cmds = {c["command"] for c in bot_commands_for_locale("fa")}
	assert {"start", "menu", "help", "chat", "reports", "plans", "crm", "settings"} <= cmds


def test_bale_reply_keyboard_drops_telegram_only_fields():
	bar = home_reply_keyboard("fa", has_crm=False, has_tickets=False, has_admin=False)
	sent = bale_reply_markup(bar)
	assert sent is not None
	assert "resize_keyboard" not in sent
	assert "is_persistent" not in sent
	labels = [label for row in sent["keyboard"] for label in row]
	for action in ("chat", "reports", "plans", "sessions"):
		assert button_label("fa", action) in labels
	assert all(isinstance(label, str) for label in labels)


def test_bale_inline_menu_keeps_ai_callbacks():
	markup = bale_reply_markup({
		"inline_keyboard": [
			[{"text": "💬 گفت‌وگو با AI", "callback_data": "menu:chat"}],
			[{"text": "📊 گزارش‌های سریع", "callback_data": "menu:reports"}],
			[{"text": "💳 پلن‌های هوش مصنوعی", "callback_data": "menu:plans"}],
			[{"text": "📋 جلسات من", "callback_data": "menu:sessions"}],
		]
	})
	data = [b["callback_data"] for row in markup["inline_keyboard"] for b in row]
	assert data == ["menu:chat", "menu:reports", "menu:plans", "menu:sessions"]


def test_bale_command_menu_registers_once_with_ai_commands():
	reset_global_command_menu_state()
	calls = []

	class P:
		command_menu_is_global = True

		def set_my_commands(self, commands, language_code=None, scope=None):
			calls.append((language_code, [c["command"] for c in commands]))
			return True

	assert register_messenger_bot_commands(P()) is True
	assert len(calls) == 1
	assert calls[0][0] is None
	assert {"chat", "reports", "plans", "sessions", "menu"} <= set(calls[0][1])
	assert ensure_global_command_menu(P()) is True
	assert ensure_global_command_menu(P()) is True
	assert len(calls) == 2
	reset_global_command_menu_state()


def test_register_commands_calls_provider_per_language():
	calls = []

	class P:
		def set_my_commands(self, commands, language_code=None, scope=None):
			calls.append((language_code, [c["command"] for c in commands]))
			return True

	assert register_messenger_bot_commands(P()) is True
	langs = [c[0] for c in calls]
	assert None in langs
	assert "fa" in langs
	assert "en" in langs
	assert "chat" in calls[0][1]
	assert "crm" in calls[0][1]


def test_persist_messenger_locale_canonicalizes():
	user = SimpleNamespace(messenger_locale=None)
	assert persist_messenger_locale(user, "fa-IR") == "fa"
	assert user.messenger_locale == "fa"


def test_main_menu_sends_inline_and_reply_keyboard(monkeypatch):
	from app.services.telegram_ai_chat_service import MessengerAIChatService
	import app.services.telegram_ai_chat_service as svc_mod

	monkeypatch.setattr(svc_mod, "user_has_crm_web_chat_messenger_access", lambda *a, **k: True)
	sent = []

	class P:
		def send_text(self, chat_id, text, parse_mode=None, reply_markup=None):
			sent.append(reply_markup)
			return True

	ctx = SimpleNamespace(
		can_access_support_operator=lambda: True,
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
		platform="bale",
	)
	svc.send_main_menu(ctx)  # type: ignore[arg-type]
	inline = next(m for m in sent if m and "inline_keyboard" in m)
	data = [b["callback_data"] for row in inline["inline_keyboard"] for b in row]
	assert "crm:start" in data
	assert "menu:chat" in data
	bar = next(m for m in sent if m and "keyboard" in m)
	assert any(b["text"] == "🖥 CRM web chat" for row in bar["keyboard"] for b in row)
