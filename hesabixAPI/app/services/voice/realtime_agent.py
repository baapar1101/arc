"""اجرای عامل متنی از داخل تماس Realtime. صوت را خودش نمی‌سازد."""

from __future__ import annotations

import asyncio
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
_VOICE_HISTORY = 12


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
	web_search_enabled: bool = True,
	work=None,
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

	first_turn = False
	with get_db_session() as db:
		ctx = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db)
		ai_service = AIService(db, ctx, business_id)
		availability = ai_service.check_availability(
			estimated_tokens=max(100, len(text) * 2),
			reserve=False,
		)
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
		first_turn = len(prev) == 0

	if first_turn:
		from adapters.api.v1.ai.chat import schedule_opening_chat_title

		schedule_opening_chat_title(
			session_id,
			text,
			AuthContext(user=user, api_key_id=api_key_id or 0, language=locale),
			business_id,
		)

	await send_event({"type": "voice_status", "phase": "thinking"})
	goal_event = asyncio.Event()
	goal_box: dict[str, str] = {}
	collected: dict[str, Any] = {
		"parts": [],
		"awaiting": False,
		"citations": [],
		"stop_reason": "",
		"api_error": None,
		"error": None,
	}

	from app.services.ai.ai_agent_run import (
		AGENT_RUN_STATUS_COMPLETED,
		AGENT_RUN_STATUS_RUNNING,
		new_agent_run_id,
	)
	from app.services.ai.ai_agent_run_store import persist_agent_run_checkpoint
	from app.services.ai.ai_run_hub import agent_run_hub

	run_id = new_agent_run_id()
	persist_agent_run_checkpoint(
		run_id=run_id,
		session_id=session_id,
		user_id=int(user.id),
		business_id=business_id,
		snapshot={"run_id": run_id, "status": AGENT_RUN_STATUS_RUNNING, "phase": "agent_loop"},
		status=AGENT_RUN_STATUS_RUNNING,
	)

	async def _producer(live) -> None:
		from adapters.api.v1.ai.chat import _publish_chunk
		from app.services.ai.ai_stream_errors import stream_error_payload

		try:
			with get_db_session() as db:
				ctx = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db)
				ai_service = AIService(db, ctx, business_id)
				ai_service._tracked_run_id = live.run_id
				ai_service._force_reply_language = locale
				async for chunk in ai_service.chat_completion_stream(
					messages=messages,
					use_function_calling=True,
					session_business_id=business_id,
					session_id=session_id,
					request_model=request_model,
					execution_mode=execution_mode,
					web_search_enabled=web_search_enabled,
					user_query=text,
					approve_writes=False,
					channel="voice",
					exploration_mode="off",
					iteration_cap=8,
				):
					if work is not None:
						work.note_chunk(chunk)
					title = getattr(ai_service, "_background_goal_title", None)
					if title and not goal_event.is_set():
						goal_box["title"] = str(title)
						goal_event.set()
					if chunk.get("event") in {"status", "tool_end"} and (
						chunk.get("phase") == "awaiting_approval" or chunk.get("approval_required")
					):
						collected["awaiting"] = True
					if not goal_event.is_set():
						try:
							consumed = await _forward_agent_chunk(chunk, send_event)
						except Exception:
							logger.debug("voice_forward_after_close", exc_info=True)
							consumed = False
						if consumed:
							_publish_chunk(live, chunk)
							continue
					delta = (chunk.get("delta") or {}).get("content") or ""
					if delta:
						collected["parts"].append(delta)
					if chunk.get("done"):
						raw_cites = chunk.get("citations")
						if isinstance(raw_cites, list):
							collected["citations"] = [
								item for item in raw_cites if isinstance(item, dict)
							]
						budget = chunk.get("agent_budget")
						if isinstance(budget, dict) and budget.get("stop_reason"):
							collected["stop_reason"] = str(budget.get("stop_reason") or "")
						if collected["stop_reason"] == "cancel":
							live.publish(
								stream_error_payload(code="RUN_CANCELLED", run_id=live.run_id)
							)
						else:
							_publish_chunk(live, chunk)
							persist_agent_run_checkpoint(
								run_id=live.run_id,
								session_id=session_id,
								user_id=int(user.id),
								business_id=business_id,
								snapshot={"run_id": live.run_id, "status": AGENT_RUN_STATUS_COMPLETED},
								status=AGENT_RUN_STATUS_COMPLETED,
								stop_reason=collected["stop_reason"] or None,
							)
						return
					_publish_chunk(live, chunk)
				live.publish(
					{
						"content": "".join(collected["parts"]),
						"done": True,
						"run_id": live.run_id,
					}
				)
		except asyncio.CancelledError:
			collected["cancelled"] = True
			if getattr(live, "cancel_requested", False):
				try:
					live.publish(stream_error_payload(code="RUN_CANCELLED", run_id=live.run_id))
				except Exception:
					logger.debug("voice_cancel_publish_failed", exc_info=True)
			raise
		except ApiError as exc:
			collected["api_error"] = exc
			try:
				live.publish(stream_error_payload(exc, run_id=live.run_id))
			except Exception:
				logger.debug("voice_error_publish_failed", exc_info=True)
		except Exception as exc:
			collected["error"] = exc
			try:
				live.publish(stream_error_payload(exc, run_id=live.run_id))
			except Exception:
				logger.debug("voice_error_publish_failed", exc_info=True)

	live = await agent_run_hub.attach_or_start(
		run_id=run_id,
		session_id=session_id,
		user_id=int(user.id),
		producer=_producer,
	)
	task = live.task
	try:
		while task is None or not task.done():
			if goal_event.is_set():
				break
			task = live.task
			if task is None:
				await asyncio.sleep(0.05)
				continue
			await asyncio.wait({task}, timeout=0.25)
	except asyncio.CancelledError:
		raise

	if goal_event.is_set() and task is not None and not task.done():
		title = goal_box.get("title") or "این کار"
		await send_event({"type": "background_run", "run_id": run_id, "title": title})
		linked = _linked_for(user)
		label = CHANNEL_LABELS.get(linked[0], "") if linked else ""
		if label:
			spoken = (
				f"هدف «{title}» را روی سرور ادامه می‌دهم. "
				f"می‌توانی پنجره را ببندی. وقتی تمام شد به {label} خبر می‌دهم."
			)
		else:
			spoken = (
				f"هدف «{title}» را روی سرور ادامه می‌دهم. "
				"می‌توانی پنجره را ببندی و بعداً همین گفتگو را ببینی."
			)
		_persist_voice_answer(session_id, spoken, [])

		def _persist_later(done: asyncio.Task) -> None:
			if done.cancelled() or collected.get("cancelled"):
				return
			if collected.get("stop_reason") == "cancel":
				return
			_persist_voice_answer(
				session_id,
				"".join(collected["parts"]),
				collected["citations"],
			)

		task.add_done_callback(_persist_later)
		said = _said(spoken)
		said["run_id"] = run_id
		return said

	if task is not None and (task.cancelled() or collected.get("cancelled")):
		return _said("متوقف شد.")
	if task is not None and not task.done():
		await task
	elif task is not None and task.done() and not task.cancelled():
		await task
	api_error = collected["api_error"]
	if api_error is not None:
		await send_event(
			{"type": "error", "error": api_error.error_code, "message": api_error.message}
		)
		return {"ok": False, "speak": api_error.message, "awaiting_approval": False}
	if collected["error"] is not None:
		logger.exception("realtime_agent_failed", exc_info=collected["error"])
		await send_event(
			{"type": "error", "error": "VOICE_STREAM_FAILED", "message": "agent failed"}
		)
		return {"ok": False, "speak": "الان نتوانستم کار را انجام بدهم.", "awaiting_approval": False}

	parts = collected["parts"]
	awaiting = bool(collected["awaiting"])
	citations = collected["citations"]
	stop_reason = str(collected["stop_reason"] or "")
	if stop_reason == "cancel":
		return _said("متوقف شد.")

	uttered = voice_utterance("".join(parts))
	display = uttered.display
	spoken = uttered.speak
	if awaiting:
		spoken = "این کار منتظر تأیید روی صفحه است. لطفاً همان‌جا تأیید کنید."
		display = spoken
	elif (uttered.offer_delivery or stop_reason in _INCOMPLETE) and not _wants_short_answer(text):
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
			# پیشنهاد کانال را در جواب صوتی نخوان؛ فقط برای ارسال بعدی نگه دار.
			_ = sentence
	if not spoken:
		spoken = "پاسخی برای گفتن نبود."
		display = spoken
	_persist_voice_answer(session_id, display, citations)
	return {
		"ok": True,
		"speak": spoken,
		"display": display,
		"citations": citations,
		"awaiting_approval": awaiting,
	}


def _persist_voice_answer(
	session_id: int,
	content: str,
	citations: list[dict[str, Any]] | None,
) -> None:
	body = (content or "").strip()
	if not body:
		return
	results_json = None
	if citations:
		results_json = json.dumps({"_citations": citations}, ensure_ascii=False)
	try:
		with get_db_session() as db:
			db.add(
				AIChatMessage(
					session_id=session_id,
					role=MessageRole.ASSISTANT.value,
					content=body,
					function_results=results_json,
					tokens_used=0,
				)
			)
			db.commit()
	except Exception:
		logger.exception("realtime_agent_persist_failed")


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


def _wants_short_answer(text: str) -> bool:
	raw = (text or "").strip()
	return any(token in raw for token in ("فقط", "کوتاه", "عدد را بگو", "just the number", "short answer"))


def _said(text: str) -> dict[str, Any]:
	return {
		"ok": True,
		"speak": text,
		"display": text,
		"citations": [],
		"awaiting_approval": False,
	}
