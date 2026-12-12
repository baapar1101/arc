"""اجرای عامل متنی از داخل تماس Realtime. صوت را خودش نمی‌سازد."""

from __future__ import annotations

import json
import logging
from typing import Any, Awaitable, Callable

from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
from adapters.db.repositories.ai_chat_repository import AIChatMessageRepository
from adapters.db.session import get_db_session
from app.core.auth_dependency import AuthContext
from app.core.responses import ApiError
from app.services.ai.ai_service import AIService
from app.services.voice.voice_speak import voice_utterance

logger = logging.getLogger(__name__)

SendEvent = Callable[[dict[str, Any]], Awaitable[None]]


async def speak_with_agent(
	*,
	user,
	api_key_id: int,
	locale: str,
	business_id: int,
	session_id: int,
	request_text: str,
	request_model: str | None,
	execution_mode: str | None,
	send_event: SendEvent,
	tr,
) -> dict[str, Any]:
	from adapters.api.v1.ai.voice_ws import _availability_error_message, _forward_agent_chunk

	text = (request_text or "").strip()
	if not text:
		return {"ok": False, "speak": "درخواستی نشنیدم.", "awaiting_approval": False}

	with get_db_session() as db:
		ctx = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db)
		ai_service = AIService(db, ctx, business_id)
		availability = ai_service.check_availability(estimated_tokens=max(100, len(text) * 2))
		if not availability["can_use"]:
			reason = availability.get("reason")
			details = availability.get("details", {}) or {}
			message = _availability_error_message(reason, details, tr=tr)
			await send_event(
				{"type": "error", "error": reason or "AVAILABILITY_CHECK_FAILED", "message": message}
			)
			return {"ok": False, "speak": message, "awaiting_approval": False}
		msg_repo = AIChatMessageRepository(db)
		prev = msg_repo.get_session_messages(session_id, limit=50)
		messages = [{"role": m.role, "content": m.content} for m in prev]
		messages.append({"role": "user", "content": text})
		db.add(
			AIChatMessage(
				session_id=session_id,
				role=MessageRole.USER.value,
				content=text,
				tokens_used=0,
			)
		)
		db.commit()

	await send_event({"type": "voice_status", "phase": "thinking"})
	parts: list[str] = []
	awaiting = False
	citations: list[dict[str, Any]] = []
	try:
		with get_db_session() as db:
			ctx = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db)
			ai_service = AIService(db, ctx, business_id)
			async for chunk in ai_service.chat_completion_stream(
				messages=messages,
				use_function_calling=True,
				session_business_id=business_id,
				session_id=session_id,
				request_model=request_model,
				execution_mode=execution_mode,
				user_query=text,
				approve_writes=False,
			):
				if chunk.get("event") in {"status", "tool_end"} and (
					chunk.get("phase") == "awaiting_approval" or chunk.get("approval_required")
				):
					awaiting = True
				if await _forward_agent_chunk(chunk, send_event):
					continue
				delta = (chunk.get("delta") or {}).get("content") or ""
				if delta:
					parts.append(delta)
				if chunk.get("done"):
					raw_cites = chunk.get("citations")
					if isinstance(raw_cites, list):
						citations = [item for item in raw_cites if isinstance(item, dict)]
	except ApiError as exc:
		await send_event({"type": "error", "error": exc.error_code, "message": exc.message})
		return {"ok": False, "speak": exc.message, "awaiting_approval": False}
	except Exception:
		logger.exception("realtime_agent_failed")
		await send_event(
			{"type": "error", "error": "VOICE_STREAM_FAILED", "message": "agent failed"}
		)
		return {"ok": False, "speak": "الان نتوانستم کار را انجام بدهم.", "awaiting_approval": False}

	uttered = voice_utterance("".join(parts))
	display = uttered.display
	spoken = uttered.speak
	if awaiting:
		spoken = "این کار منتظر تأیید روی صفحه است. لطفاً همان‌جا تأیید کنید."
		display = spoken
	if not spoken:
		spoken = "پاسخی برای گفتن نبود."
		display = spoken
	results_json = None
	if citations:
		results_json = json.dumps({"_citations": citations}, ensure_ascii=False)

	try:
		with get_db_session() as db:
			db.add(
				AIChatMessage(
					session_id=session_id,
					role=MessageRole.ASSISTANT.value,
					content=display,
					function_results=results_json,
					tokens_used=0,
				)
			)
			db.commit()
	except Exception:
		logger.exception("realtime_agent_persist_failed")
	return {
		"ok": True,
		"speak": spoken,
		"display": display,
		"citations": citations,
		"awaiting_approval": awaiting,
	}
