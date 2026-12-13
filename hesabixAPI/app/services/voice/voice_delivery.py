"""ارسال نتیجهٔ کامل تماس، بعد از بسته شدن پنجره.

تابع سطح ماژول است تا RQ بتواند آن را pickle کند.
نوشتن در دفتر فقط با تأیید روی صفحه انجام می‌شود؛ این کار تأیید نمی‌دهد.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_INCOMPLETE = {"wall_clock", "max_iterations", "diminishing_returns", "token_budget"}
_CHUNK = 3500


def enqueue_voice_delivery(payload: dict[str, Any]) -> bool:
	from app.core.queue import QUEUE_DEFAULT, get_queue_service

	queue = get_queue_service()
	if not queue or not queue.enabled:
		return False
	job = queue.enqueue(
		deliver_voice_result,
		payload,
		queue_name=QUEUE_DEFAULT,
		timeout=900,
		result_ttl=3600,
	)
	return job is not None


def deliver_voice_result(payload: dict[str, Any]) -> None:
	if not isinstance(payload, dict):
		return
	channel = str(payload.get("channel") or "")
	user_id = int(payload.get("user_id") or 0)
	if channel not in {"telegram", "bale", "email"} or user_id <= 0:
		logger.warning("voice_delivery_skipped channel=%s", channel)
		return
	text = str(payload.get("full_text") or "").strip()
	incomplete = bool(payload.get("incomplete")) or str(payload.get("stop_reason") or "") in _INCOMPLETE
	if incomplete or not text:
		text = _complete_answer(payload) or text
		if text:
			_persist_answer(int(payload.get("session_id") or 0), text)
	if not text:
		text = "نتوانستم نتیجه را کامل کنم."
	_send(channel, user_id, text)


def _complete_answer(payload: dict[str, Any]) -> str:
	import asyncio

	async def _go() -> str:
		from adapters.db.models.user import User
		from adapters.db.repositories.ai_chat_repository import AIChatMessageRepository
		from adapters.db.session import get_db_session
		from app.core.auth_dependency import AuthContext
		from app.services.ai.ai_service import AIService

		parts: list[str] = []
		with get_db_session() as db:
			user = db.get(User, int(payload["user_id"]))
			if user is None:
				return ""
			business_id = int(payload["business_id"])
			session_id = int(payload["session_id"])
			request = str(payload.get("request_text") or "").strip()
			ctx = AuthContext(
				user=user,
				api_key_id=int(payload.get("api_key_id") or 0),
				language=str(payload.get("locale") or "fa"),
				db=db,
			)
			ai_service = AIService(db, ctx, business_id)
			repo = AIChatMessageRepository(db)
			prev = repo.get_session_messages(session_id, limit=12)
			messages = [{"role": m.role, "content": m.content} for m in prev]
			while messages and messages[-1]["role"] == "assistant":
				messages.pop()
			if not messages or messages[-1]["content"] != request:
				messages.append({"role": "user", "content": request})
			async for chunk in ai_service.chat_completion_stream(
				messages=messages,
				use_function_calling=True,
				session_business_id=business_id,
				session_id=session_id,
				request_model=payload.get("request_model"),
				execution_mode=payload.get("execution_mode"),
				user_query=request,
				approve_writes=False,
				channel="background",
			):
				delta = (chunk.get("delta") or {}).get("content") or ""
				if delta:
					parts.append(delta)
		return "".join(parts).strip()

	try:
		return asyncio.run(_go())
	except Exception:
		logger.exception("voice_delivery_agent_failed")
		return ""


def _persist_answer(session_id: int, text: str) -> None:
	if session_id <= 0 or not text.strip():
		return
	from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
	from adapters.db.session import get_db_session

	try:
		with get_db_session() as db:
			db.add(
				AIChatMessage(
					session_id=session_id,
					role=MessageRole.ASSISTANT.value,
					content=text,
					tokens_used=0,
				)
			)
			db.commit()
	except Exception:
		logger.exception("voice_delivery_persist_failed")


def _send(channel: str, user_id: int, text: str) -> None:
	from adapters.db.models.user import User
	from adapters.db.session import get_db_session
	from app.services.email_service import EmailService
	from app.services.providers.bale_provider import BaleProvider
	from app.services.providers.telegram_provider import TelegramProvider
	from app.services.system_settings_service import get_effective_notifications_settings

	body = text.strip()
	with get_db_session() as db:
		user = db.get(User, user_id)
		if user is None:
			logger.warning("voice_delivery_user_missing")
			return
		notify = get_effective_notifications_settings(db)
		if channel == "telegram":
			chat_id = getattr(user, "telegram_chat_id", None)
			provider = TelegramProvider(
				bot_token=notify.get("telegram_bot_token"),
				proxy_config=notify.get("telegram_proxy"),
			)
			if not chat_id or not provider.is_configured():
				logger.warning("voice_delivery_telegram_unavailable")
				return
			for index, piece in enumerate(_chunks(body), start=1):
				if not provider.send_text(int(chat_id), piece, parse_mode=None):
					raise RuntimeError(f"telegram chunk {index} failed")
			return
		if channel == "bale":
			chat_id = getattr(user, "bale_chat_id", None)
			provider = BaleProvider(bot_token=notify.get("bale_bot_token"))
			if not chat_id or not provider.is_configured():
				logger.warning("voice_delivery_bale_unavailable")
				return
			for index, piece in enumerate(_chunks(body), start=1):
				if not provider.send_text(int(chat_id), piece, parse_mode=None):
					raise RuntimeError(f"bale chunk {index} failed")
			return
		email = str(getattr(user, "email", None) or "").strip()
		if "@" not in email:
			logger.warning("voice_delivery_email_missing")
			return
		sent = EmailService(db).send_email(
			to=email,
			subject="نتیجه گفت‌وگوی حسابیکس",
			body=body,
		)
		if not sent:
			raise RuntimeError("email send failed")


def _chunks(text: str) -> list[str]:
	body = text.strip()
	if len(body) <= _CHUNK:
		return [body]
	parts = [body[offset : offset + _CHUNK] for offset in range(0, len(body), _CHUNK)]
	total = len(parts)
	if total == 1:
		return parts
	return [
		f"بخش {_fa_digits(index)} از {_fa_digits(total)}\n{part}"
		for index, part in enumerate(parts, start=1)
	]


def _fa_digits(value: int) -> str:
	return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
