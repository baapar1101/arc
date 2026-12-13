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
from app.services.voice.voice_delivery import enqueue_voice_delivery
from app.services.voice.voice_handoff import (
	CHANNEL_LABELS,
	clear_handoff,
	linked_channels,
	load_handoff,
	offer_sentence,
	parse_channel_choice,
	save_handoff,
)
from app.services.voice.voice_speak import voice_utterance

logger = logging.getLogger(__name__)

SendEvent = Callable[[dict[str, Any]], Awaitable[None]]
_INCOMPLETE = {"wall_clock", "max_iterations", "diminishing_returns", "token_budget"}
_VOICE_HISTORY = 4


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

	pending_reply = _pending_reply(
		user=user,
		session_id=session_id,
		text=text,
	)
	if pending_reply is not None:
		return pending_reply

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
		prev = msg_repo.get_session_messages(session_id, limit=_VOICE_HISTORY)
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
	stop_reason = ""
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
				channel="voice",
				exploration_mode="off",
				iteration_cap=2,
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
					budget = chunk.get("agent_budget")
					if isinstance(budget, dict) and budget.get("stop_reason"):
						stop_reason = str(budget.get("stop_reason") or "")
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
	elif uttered.offer_delivery or stop_reason in _INCOMPLETE:
		sentence = offer_sentence(_linked_for(user))
		if sentence:
			save_handoff(
				session_id,
				{
					"user_id": int(user.id),
					"business_id": int(business_id),
					"session_id": int(session_id),
					"request_text": text,
					"full_text": display,
					"summary": spoken,
					"incomplete": stop_reason in _INCOMPLETE,
					"locale": locale,
					"execution_mode": execution_mode,
					"request_model": request_model,
					"api_key_id": int(api_key_id or 0),
				},
			)
			spoken = f"{spoken} {sentence}".strip()
			display = f"{display}\n\n{sentence}".strip()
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


def _pending_reply(*, user, session_id: int, text: str) -> dict[str, Any] | None:
	pending = load_handoff(session_id)
	if not pending:
		return None
	choice = parse_channel_choice(text, _linked_for(user))
	if choice is None and len(text) > 80:
		clear_handoff(session_id)
		return None
	if choice is None:
		sentence = offer_sentence(_linked_for(user)) or "بگو نتیجه را به کدام کانال بفرستم."
		return _said(sentence)
	if choice == "decline":
		clear_handoff(session_id)
		return _said("باشد. همان خلاصه روی صفحه می‌ماند.")
	payload = dict(pending)
	payload["channel"] = choice
	queued = enqueue_voice_delivery(payload)
	clear_handoff(session_id)
	label = CHANNEL_LABELS.get(choice, choice)
	if queued:
		return _said(f"باشد. نتیجه را به {label} می‌فرستم. می‌توانی پنجره را ببندی.")
	return _said("صف ارسال الان در دسترس نیست. نتیجه روی صفحه می‌ماند.")


def _linked_for(user) -> list[str]:
	from adapters.db.models.user import User

	try:
		with get_db_session() as db:
			row = db.get(User, int(getattr(user, "id", 0) or 0))
			return linked_channels(row if row is not None else user)
	except Exception:
		logger.exception("voice_linked_channels_failed")
		return linked_channels(user)


def _said(text: str) -> dict[str, Any]:
	return {
		"ok": True,
		"speak": text,
		"display": text,
		"citations": [],
		"awaiting_approval": False,
	}
