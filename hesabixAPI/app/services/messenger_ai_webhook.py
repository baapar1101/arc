"""مسیریابی مشترک ورودی ربات بعد از اتصال/قطع حساب: callback → CRM → AI."""
from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict

from sqlalchemy.orm import Session

from app.core.i18n import get_translator
from app.services.messenger_ai_channel import (
	provider_send,
	run_messenger_coro,
	should_route_message_to_ai,
)
from app.services.telegram_ai_chat_text import telegram_locale_from

logger = logging.getLogger(__name__)

HandleMessage = Callable[[Dict[str, Any], Session, Any], Awaitable[bool]]
HandleCallback = Callable[[Dict[str, Any], Session, Any], Awaitable[bool]]
DispatchFn = Callable[..., bool]


def route_messenger_inbound(
	*,
	platform: str,
	payload: Dict[str, Any],
	db: Session,
	provider: Any,
	handle_message: HandleMessage,
	handle_callback: HandleCallback,
	dispatch: DispatchFn,
) -> Dict[str, Any]:
	"""اولویت: دکمهٔ اینلاین، سپس پل CRM اگر فعال، سپس چت AI.

	`edited_message` فقط به CRM می‌رود (شارژ دوبارهٔ AI روی ویرایش ممنوع است).
	"""
	if payload.get("callback_query"):
		cq = payload["callback_query"]
		try:
			run_messenger_coro(lambda: handle_callback(cq, db, provider))
		except Exception as e:
			logger.error("Error handling %s AI callback: %s", platform, e, exc_info=True)
		return {"ok": True}

	message = payload.get("message")
	edited = payload.get("edited_message")
	raw = message or edited
	if not raw:
		return {"ok": True}

	chat = raw.get("chat") or {}
	chat_id = chat.get("id")
	if chat_id is None:
		return {"ok": True}

	if dispatch(
		db,
		platform=platform,
		message=raw,
		send=provider_send(provider, int(chat_id)),
	):
		return {"ok": True}

	if not message:
		return {"ok": True}

	if not should_route_message_to_ai(message):
		return {"ok": True}

	try:
		run_messenger_coro(lambda: handle_message(message, db, provider))
	except Exception as e:
		logger.error("Error handling %s AI message: %s", platform, e, exc_info=True)
		try:
			provider.send_text(
				chat_id=int(chat_id),
				text=get_translator(telegram_locale_from(message)).t(
					"TG_MESSAGE_PROCESS_ERROR",
					default="❌ Error processing your message. Please try again.",
				),
			)
		except Exception as send_error:
			logger.error("Error sending %s AI error message: %s", platform, send_error, exc_info=True)
	return {"ok": True}
