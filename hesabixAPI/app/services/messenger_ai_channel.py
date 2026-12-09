"""قرارداد مشترک کانال چت AI روی تلگرام و بله."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Coroutine, TypeVar

from sqlalchemy.orm import Session

from app.services.ai.ai_channel_policy import CHANNEL_BALE, CHANNEL_TELEGRAM
from app.services.async_isolated import run_coroutine_isolated
from app.services.messenger_bot_ux import MESSENGER_HOME_COMMANDS

MESSENGER_AI_COMMANDS = MESSENGER_HOME_COMMANDS
MESSENGER_PLATFORMS = frozenset({"telegram", "bale"})

T = TypeVar("T")


@dataclass(frozen=True)
class MessengerAIChannel:
	platform: str
	chat_id_field: str
	ai_channel: str
	not_linked_key: str
	not_linked_default: str


TELEGRAM_AI_CHANNEL = MessengerAIChannel(
	platform="telegram",
	chat_id_field="telegram_chat_id",
	ai_channel=CHANNEL_TELEGRAM,
	not_linked_key="TG_NOT_LINKED",
	not_linked_default="❌ Your Telegram is not linked.\n\nCreate a Telegram link from the app and try again.",
)

BALE_AI_CHANNEL = MessengerAIChannel(
	platform="bale",
	chat_id_field="bale_chat_id",
	ai_channel=CHANNEL_BALE,
	not_linked_key="BALE_LINK_FIRST",
	not_linked_default="❌ Link Bale from the app first.",
)


def channel_for_platform(platform: str) -> MessengerAIChannel:
	if platform == "bale":
		return BALE_AI_CHANNEL
	return TELEGRAM_AI_CHANNEL


def messenger_bot_command(text: str) -> str:
	"""اولین توکن دستور: `/menu@BotName extra` → `/menu`."""
	plain = (text or "").strip()
	if not plain.startswith("/"):
		return ""
	first = plain.split(maxsplit=1)[0]
	return first.split("@", 1)[0].lower()


def should_route_text_to_ai(text: str) -> bool:
	"""متن آزاد یا دستورات منوی AI؛ دستورات CRM/سایر `/` اینجا نمی‌آیند."""
	plain = (text or "").strip()
	if not plain:
		return False
	if not plain.startswith("/"):
		return True
	return messenger_bot_command(plain) in MESSENGER_AI_COMMANDS


def should_route_message_to_ai(message: dict | None) -> bool:
	from app.services.messenger_ai_media import should_route_message_to_ai as _route

	return _route(message)


def session_repo_for_platform(db: Session, platform: str) -> Any:
	if platform == "bale":
		from adapters.db.repositories.bale_repo import BaleAISessionRepository

		return BaleAISessionRepository(db)
	from adapters.db.repositories.telegram_repo import TelegramAISessionRepository

	return TelegramAISessionRepository(db)


def run_messenger_coro(factory: Callable[[], Coroutine[Any, Any, T]]) -> T:
	return run_coroutine_isolated(factory)


def provider_send(provider: Any, chat_id: int):
	"""امضای send فلو CRM: (text, inline_keyboard=None)."""

	def _send(msg: str, inline_keyboard: Any = None) -> Any:
		rm = {"inline_keyboard": inline_keyboard} if inline_keyboard else None
		return provider.send_text(int(chat_id), msg, parse_mode=None, reply_markup=rm)

	return _send


def send_messenger_typing(provider: Any, chat_id: int) -> None:
	fn = getattr(provider, "send_chat_action", None)
	if not callable(fn):
		return
	try:
		fn(int(chat_id), "typing")
	except Exception:
		return
