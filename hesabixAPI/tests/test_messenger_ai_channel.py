"""مسیریابی و قرارداد مشترک کانال چت AI (فاز ۲)."""
from __future__ import annotations

from app.services.ai.ai_channel_policy import (
	CHANNEL_BALE,
	CHANNEL_TELEGRAM,
	allowlist_for_channel,
)
from app.services.messenger_ai_channel import (
	BALE_AI_CHANNEL,
	TELEGRAM_AI_CHANNEL,
	channel_for_platform,
	messenger_bot_command,
	should_route_message_to_ai,
	should_route_text_to_ai,
)
from app.services.telegram_ai_chat_text import (
	MESSENGER_MESSAGE_LIMIT,
	TELEGRAM_MESSAGE_LIMIT,
	split_messenger_text,
	split_telegram_text,
)
from app.services.telegram_ai_chat_service import MessengerAIChatService, TelegramAIChatService


def test_bot_command_strips_mention_and_args():
	assert messenger_bot_command("/menu") == "/menu"
	assert messenger_bot_command("/menu@HesabixBot") == "/menu"
	assert messenger_bot_command("/start@Bot extra") == "/start"
	assert messenger_bot_command("فروش این ماه") == ""
	assert messenger_bot_command("") == ""


def test_should_route_ai_commands_and_plain_text():
	assert should_route_text_to_ai("فروش این ماه؟") is True
	assert should_route_text_to_ai("/menu") is True
	assert should_route_text_to_ai("/help@Bot") is True
	assert should_route_text_to_ai("/start") is True
	assert should_route_text_to_ai("/chat") is True
	assert should_route_text_to_ai("/reports") is True
	assert should_route_text_to_ai("/plans") is True
	assert should_route_text_to_ai("/sessions") is True
	assert should_route_text_to_ai("/settings") is True
	assert should_route_text_to_ai("/crmchat") is False
	assert should_route_text_to_ai("/crm") is False
	assert should_route_text_to_ai("/unlink") is False
	assert should_route_text_to_ai("/list") is False
	assert should_route_text_to_ai("") is False
	assert should_route_message_to_ai({"voice": {"file_id": "v"}}) is True
	assert should_route_message_to_ai({"photo": [{"file_id": "p"}]}) is True


def test_platform_channel_maps():
	assert channel_for_platform("telegram") is TELEGRAM_AI_CHANNEL
	assert channel_for_platform("bale") is BALE_AI_CHANNEL
	assert TELEGRAM_AI_CHANNEL.ai_channel == CHANNEL_TELEGRAM
	assert BALE_AI_CHANNEL.ai_channel == CHANNEL_BALE
	assert allowlist_for_channel(CHANNEL_TELEGRAM) is None
	assert allowlist_for_channel(CHANNEL_BALE) is None


def test_split_alias_matches_telegram():
	assert MESSENGER_MESSAGE_LIMIT == TELEGRAM_MESSAGE_LIMIT
	text = "x" * (TELEGRAM_MESSAGE_LIMIT + 20)
	assert split_messenger_text(text) == split_telegram_text(text)


def test_service_alias_and_platform_channel():
	assert TelegramAIChatService is MessengerAIChatService
	from unittest.mock import MagicMock

	class _P:
		def send_text(self, *a, **k):
			return True

		def send_chat_action(self, *a, **k):
			return True

	svc = MessengerAIChatService(MagicMock(), 1, 2, _P(), locale="fa", session_repo=MagicMock(), platform="bale")
	assert svc.platform == "bale"
	assert svc.ai_channel == CHANNEL_BALE
	assert svc.provider is svc.telegram_provider
