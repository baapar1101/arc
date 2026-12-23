from __future__ import annotations

from typing import Any, Optional
import asyncio
import json
import logging
import os
import base64
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from adapters.db.session import SessionLocal, get_db_session
from adapters.db.repositories.api_key_repo import ApiKeyRepository
from adapters.db.repositories.ai_chat_repository import AIChatSessionRepository, AIChatMessageRepository
from adapters.db.models.user import User
from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
from adapters.db.models.ai_voice_interaction import AIVoiceInteraction
from app.core.security import hash_api_key
from app.services.ai.ai_service import AIService
from app.core.auth_dependency import AuthContext
from app.core.i18n import apply_format, get_translator, negotiate_locale
from app.core.responses import ApiError
from app.core.settings import get_settings
import time

from app.services.voice.voice_handoff import offer_sentence, save_handoff
from app.services.voice.voice_speak import voice_utterance
from app.services.voice.vad import VadEndpointing, VadConfig
from app.services.voice.tts import TTSConfig, TextChunker, StreamingTTS
from app.services.voice.webm_decode import WebmOpusStreamDecoder, webm_opus_available
from app.services.voice.contracts import VoiceResolveRequest
from app.services.voice.runtime import resolve_voice_stack
from app.services.voice.session_limit import VoiceSessionGuard
from app.services.voice.audio_wav import max_pcm_bytes_for_seconds, pcm_duration_seconds
from app.services.ai.ai_ops_metrics import log_ai_event
from app.services.ws_api_key_handshake import (
	WsAuthClientDisconnected,
	WsAuthRejected,
	WsAuthTimeout,
	close_ws_safe,
	read_api_key_from_first_text_message,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["هوش مصنوعی"])


def _voice_deps_ready() -> str | None:
	"""اگر وابستگی‌های صوتی نصب نیستند، کد خطا برمی‌گرداند."""
	try:
		import webrtcvad  # noqa: F401
	except ImportError:
		return "VOICE_DEPS_MISSING"
	try:
		import numpy  # noqa: F401
	except ImportError:
		return "VOICE_DEPS_MISSING"
	return None


def _availability_error_message(
	reason: str | None,
	details: dict[str, Any],
	tr=None,
) -> str:
	tr = tr or get_translator("en")
	message = details.get("message") or tr.t("VOICE_UNKNOWN_ERROR", default="Unknown error")
	if reason == "NO_ACTIVE_SUBSCRIPTION":
		return tr.t(
			"VOICE_NO_ACTIVE_SUBSCRIPTION",
			default="No active subscription.\n\nChoose a plan in the app to use AI.",
		)
	if reason == "QUOTA_EXCEEDED":
		subscription = details.get("subscription", {})
		tokens_used = subscription.get("tokens_used", 0)
		tokens_limit = subscription.get("tokens_limit", 0)
		return apply_format(
			tr.t(
				"VOICE_QUOTA_EXCEEDED",
				default="Your quota is used up.\n\nUsed: {used}\nLimit: {limit}",
			),
			used=f"{tokens_used:,}",
			limit=f"{tokens_limit:,}",
		)
	if reason == "INSUFFICIENT_FUNDS":
		wallet = details.get("wallet", {})
		balance = wallet.get("balance", 0)
		estimated_cost = wallet.get("estimated_cost", 0)
		return apply_format(
			tr.t(
				"VOICE_INSUFFICIENT_FUNDS",
				default="Insufficient wallet balance.\n\nCurrent balance: {balance}\nEstimated cost: {cost}",
			),
			balance=f"{balance:,.0f}",
			cost=f"{estimated_cost:,.0f}",
		)
	return apply_format(tr.t("VOICE_GENERIC_ERROR", default="{message}"), message=message)


async def _forward_agent_chunk(chunk: dict[str, Any], send_event) -> bool:
	"""
	رویدادهای agent را به کلاینت صوتی تبدیل می‌کند.
	True یعنی chunk مصرف شد و نیازی به پردازش delta نیست.
	"""
	ev = chunk.get("event")
	if ev == "status":
		phase = chunk.get("phase")
		if phase in ("thinking", "exploring", "agent_progress"):
			await send_event({"type": "voice_status", "phase": "thinking"})
		elif phase == "planning_tools":
			await send_event({"type": "voice_status", "phase": "planning_tools"})
		elif phase == "writing":
			await send_event({"type": "voice_status", "phase": "thinking"})
		elif phase == "awaiting_approval":
			await send_event({"type": "voice_status", "phase": "awaiting_approval"})
			await send_event({"type": "approval_required", "phase": "awaiting_approval"})
		else:
			await send_event({"type": "voice_status", "phase": phase or "thinking"})
		return True
	if ev == "tool_start":
		await send_event(
			{
				"type": "voice_status",
				"phase": "tool_running",
				"tool": chunk.get("tool"),
				"tool_key": chunk.get("tool_key"),
				"label": chunk.get("label"),
			}
		)
		return True
	if ev == "tool_end" and chunk.get("approval_required"):
		await send_event(
			{
				"type": "approval_required",
				"detail": chunk.get("approval_detail") or {
					"function": chunk.get("tool"),
					"label": chunk.get("label"),
				},
			}
		)
		return False
	if ev == "trace_step":
		await send_event(
			{
				"type": "trace_step",
				"step": chunk.get("step") or chunk,
			}
		)
		return True
	return False


@router.websocket("/ws/ai/voice")
async def ai_voice_ws(websocket: WebSocket):
	"""
	WebSocket دوطرفه برای گفت‌وگوی صوتی با AI.

	- احراز هویت: اولین پیام JSON روی TLS: {"type":"auth","api_key":"..."} (نه در query)
	- ورودی صوت: PCM16 (mono, sample_rate=voice_sample_rate_hz) به صورت binary frame
	- خروجی: JSON event + PCM16 output به صورت binary frame
	"""
	await websocket.accept()
	from app.services.voice.realtime_connect import resolve_voice_locale

	locale = resolve_voice_locale(None, websocket.headers.get("accept-language"))
	tr = get_translator("fa" if locale == "auto" else locale)
	try:
		api_key = await read_api_key_from_first_text_message(websocket)
	except WsAuthClientDisconnected:
		return
	except WsAuthTimeout:
		await close_ws_safe(websocket, 4408)
		return
	except WsAuthRejected as e:
		await close_ws_safe(websocket, e.close_code)
		return

	# Auth (short DB session)
	db: Session = SessionLocal()
	user: Optional[User] = None
	api_key_id: Optional[int] = None
	try:
		key_hash = hash_api_key(api_key)
		repo = ApiKeyRepository(db)
		obj = repo.get_by_hash(key_hash)
		if not obj or obj.revoked_at is not None:
			await close_ws_safe(websocket, 4401)
			return
		api_key_id = obj.id
		user = db.get(User, obj.user_id)
		if not user or not user.is_active:
			await close_ws_safe(websocket, 4401)
			return
	finally:
		db.close()

	settings = get_settings()
	if not settings.voice_enabled:
		await close_ws_safe(websocket, 4403)
		return

	session_guard = VoiceSessionGuard(user.id)
	try:
		await session_guard.acquire()
	except ApiError as exc:
		await websocket.send_text(
			json.dumps(
				{"type": "error", "error": exc.error_code, "message": exc.message},
				ensure_ascii=False,
			)
		)
		await close_ws_safe(websocket, 4429)
		return

	# Realtime به VAD محلی نیاز ندارد. اگر اینجا سوکت را ببندیم، کلاینت فقط «اتصال قطع شد» می‌بیند.
	deps_missing = _voice_deps_ready()

	# State
	session_id = None  # type: Optional[int]
	business_id = None  # type: Optional[int]
	collect_data_opt_in: bool = False
	cancel_event = asyncio.Event()
	currently_speaking = False
	utterance_lock = asyncio.Lock()
	audio_transport: str = "binary"  # binary | base64
	input_codec: str = "pcm"  # pcm | webm_opus
	webm_decoder: WebmOpusStreamDecoder | None = None
	connection_start_time = time.time()
	last_activity_time = time.time()
	SESSION_TIMEOUT_SECONDS = 3600  # 1 hour timeout
	ACTIVITY_TIMEOUT_SECONDS = 300  # 5 minutes inactivity timeout
	request_model: Optional[str] = None
	execution_mode: Optional[str] = None
	web_search_enabled: bool = True
	realtime_lane = None
	not_started_sent = False
	stt = None
	tts = None
	resolved_stt_code = ""
	resolved_tts_code = ""
	dummy_tts = (settings.voice_tts_engine or "dummy").strip().lower() == "dummy"
	tts_engine = (settings.voice_tts_engine or "dummy").strip().lower()

	# Configs
	audio_sample_rate = int(settings.voice_sample_rate_hz)
	frame_ms = int(settings.voice_frame_ms)
	vad_cfg = VadConfig(
		sample_rate_hz=audio_sample_rate,
		frame_ms=frame_ms,
		mode=int(settings.voice_vad_mode),
		silence_ms=int(settings.voice_vad_silence_ms),
		min_speech_ms=int(settings.voice_vad_min_speech_ms),
		pre_roll_ms=int(settings.voice_vad_pre_roll_ms),
		max_utterance_ms=int(settings.voice_vad_max_utterance_ms),
	)
	vad = VadEndpointing(vad_cfg)
	text_chunker = TextChunker()

	async def send_event(event: dict[str, Any]) -> None:
		await websocket.send_text(json.dumps(event, ensure_ascii=False))

	def _process_audio_frame(frame: bytes) -> None:
		nonlocal currently_speaking
		if session_id is None or business_id is None or not frame:
			return
		vad_event = vad.process_bytes(frame)
		if vad_event.speech_started:
			if currently_speaking:
				cancel_event.set()
			logger.info("voice speech_start session_id=%s", session_id)
			asyncio.create_task(send_event({"type": "speech_start"}))
		if vad_event.utterance_completed and vad_event.utterance_pcm is not None:
			logger.info(
				"voice utterance_ready session_id=%s bytes=%s",
				session_id,
				len(vad_event.utterance_pcm),
			)
			_schedule_utterance(vad_event.utterance_pcm)

	async def _ingest_audio(frame: bytes) -> None:
		nonlocal realtime_lane
		if realtime_lane is not None:
			try:
				await realtime_lane.append_client_pcm(frame)
			except Exception as exc:
				logger.warning("voice_realtime_audio_failed err=%s", exc)
				lane = realtime_lane
				realtime_lane = None
				await lane.close()
				await send_event(
					{
						"type": "error",
						"error": "REALTIME_CLOSED",
						"message": tr.t(
							"VOICE_REALTIME_CLOSED",
							default="Live voice closed. The previous speech path will be used.",
						),
					}
				)
			return
		if deps_missing:
			return
		pcm = frame
		pipeline_rate = int(settings.voice_sample_rate_hz)
		if audio_sample_rate != pipeline_rate and pcm:
			from app.services.voice.realtime_lane import PcmResampler

			pcm = PcmResampler(audio_sample_rate, pipeline_rate).push(pcm)
		_process_audio_frame(pcm)

	async def _send_audio_frame(pcm_frame: bytes, capture: bytearray | None) -> None:
		if capture is not None:
			capture.extend(pcm_frame)
		if audio_transport == "base64":
			await send_event({"type": "assistant_audio", "audio_b64": base64.b64encode(pcm_frame).decode("ascii")})
		else:
			await websocket.send_bytes(pcm_frame)

	async def _speak_pipeline_text(spoken: str) -> None:
		"""پاسخ کوتاه مسیر جایگزین، بدون یک دور تازهٔ عامل."""
		body = (spoken or "").strip()
		if not body or tts is None:
			return
		text_chunker.reset()
		cancel_event.clear()
		await send_event({"type": "voice_status", "phase": "speaking"})
		pieces = text_chunker.push(body)
		tail = text_chunker.flush()
		if tail:
			pieces.append(tail)
		try:
			for piece in pieces:
				async for pcm_frame in tts.synthesize_stream_pcm16(
					text=piece, cancel_event=cancel_event
				):
					await _send_audio_frame(pcm_frame, None)
		except Exception:
			logger.exception("voice_short_reply_failed")
		if session_id is not None:
			try:
				with get_db_session() as db_short:
					db_short.add(
						AIChatMessage(
							session_id=int(session_id),
							role=MessageRole.ASSISTANT.value,
							content=body,
							tokens_used=0,
						)
					)
					db_short.commit()
			except Exception:
				logger.exception("voice_short_reply_persist_failed")
		await send_event({"type": "voice_status", "phase": "listening"})
		await send_event({"type": "assistant_done", "text": body})

	async def _handle_utterance(utterance_pcm: bytes) -> None:
		nonlocal currently_speaking, last_activity_time
		last_activity_time = time.time()
		if stt is None or tts is None:
			await send_event({"type": "error", "error": "NOT_STARTED", "message": tr.t("VOICE_SEND_START_FIRST", default="Send the start message first")})
			return

		max_bytes = max_pcm_bytes_for_seconds(int(settings.voice_stt_max_seconds), audio_sample_rate)
		if len(utterance_pcm) > max_bytes:
			await send_event({"type": "error", "error": "AUDIO_TOO_LONG", "message": tr.t("VOICE_AUDIO_TOO_LONG", default="Audio duration exceeds the allowed limit")})
			return

		await send_event({"type": "speech_end"})
		stt_started = time.time()

		# STT with retry
		max_retries = 3
		retry_delay = 0.5
		text = None
		for attempt in range(max_retries):
			try:
				await send_event({"type": "stt_started"})
				result = await stt.transcribe_pcm16(utterance_pcm, sample_rate_hz=audio_sample_rate)
				text = (getattr(result, "text", None) or result or "")
				if not isinstance(text, str):
					text = str(text)
				text = text.strip()
				await send_event({"type": "transcript_final", "text": text})
				log_ai_event(
					"voice_stt_ms",
					business_id=business_id,
					user_id=user.id if user else None,
					session_id=session_id,
					extra={
						"ms": int((time.time() - stt_started) * 1000),
						"code": resolved_stt_code,
					},
				)
				break
			except Exception as exc:
				if attempt < max_retries - 1:
					logger.warning(f"STT attempt {attempt + 1} failed, retrying: {exc}")
					await asyncio.sleep(retry_delay * (attempt + 1))
				else:
					logger.exception("STT failed after all retries")
					await send_event({"type": "error", "error": "STT_FAILED", "message": str(exc)})
					return

		if not text:
			await send_event({"type": "error", "error": "EMPTY_TRANSCRIPT", "message": tr.t("VOICE_EMPTY_TRANSCRIPT", default="No speech could be recognized")})
			return

		from app.services.voice.realtime_agent import _linked_for, _pending_reply

		if session_id is not None:
			pending_voice = _pending_reply(user=user, session_id=int(session_id), text=text)
			if pending_voice is not None:
				await _speak_pipeline_text(pending_voice["speak"])
				return

		messages: list[dict[str, Any]]
		first_turn = False
		with get_db_session() as db_utterance:
			ctx = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db_utterance)
			ai_service = AIService(db_utterance, ctx, business_id)
			estimated_tokens = max(100, len(text) * 2)
			availability = ai_service.check_availability(
				estimated_tokens=estimated_tokens,
				reserve=False,
			)
			if not availability["can_use"]:
				reason = availability.get("reason")
				details = availability.get("details", {}) or {}
				error_msg = _availability_error_message(reason, details, tr=tr)
				await send_event(
					{
						"type": "error",
						"error": reason or "AVAILABILITY_CHECK_FAILED",
						"message": error_msg,
					}
				)
				return

			msg_repo = AIChatMessageRepository(db_utterance)
			prev = msg_repo.get_session_messages(session_id, limit=50)
			messages = [{"role": m.role, "content": m.content} for m in prev]
			messages.append({"role": "user", "content": text})

			user_message = AIChatMessage(
				session_id=session_id,
				role=MessageRole.USER.value,
				content=text,
				tokens_used=0,
			)
			db_utterance.add(user_message)
			db_utterance.commit()
			first_turn = len(prev) == 0

		if first_turn:
			from adapters.api.v1.ai.chat import schedule_opening_chat_title

			schedule_opening_chat_title(
				int(session_id),
				text,
				AuthContext(user=user, api_key_id=api_key_id or 0, language=locale),
				business_id,
			)

		await send_event({"type": "voice_status", "phase": "thinking"})

		# LLM streaming + TTS streaming
		cancel_event.clear()
		currently_speaking = True
		text_chunker.reset()

		accumulated_text = ""
		voice_stop_reason = ""
		voice_citations: list[dict[str, Any]] = []
		final_usage: dict[str, Any] | None = None
		assistant_audio_capture: bytearray | None = bytearray() if collect_data_opt_in else None
		assistant_message_id: int | None = None
		first_audio_logged = False
		ttfa_origin = time.time()

		try:
			with get_db_session() as db4:
				ctx = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db4)
				ai_service = AIService(db4, ctx, business_id)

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
					if cancel_event.is_set():
						await send_event({"type": "cancelled"})
						break

					if await _forward_agent_chunk(chunk, send_event):
						continue

					delta = chunk.get("delta", {})
					delta_text = delta.get("content", "") or ""
					if delta_text:
						accumulated_text += delta_text

					if chunk.get("usage"):
						final_usage = chunk["usage"]
					if chunk.get("done", False):
						raw_cites = chunk.get("citations")
						if isinstance(raw_cites, list):
							voice_citations = [
								item for item in raw_cites if isinstance(item, dict)
							]
						budget = chunk.get("agent_budget")
						if isinstance(budget, dict) and budget.get("stop_reason"):
							voice_stop_reason = str(budget.get("stop_reason") or "")
						break

				uttered = voice_utterance(accumulated_text)
				speak_text = uttered.speak
				display_text = uttered.display or speak_text
				incomplete = voice_stop_reason in {
					"wall_clock",
					"max_iterations",
					"diminishing_returns",
					"token_budget",
				}
				if session_id is not None and (uttered.offer_delivery or incomplete):
					sentence = offer_sentence(_linked_for(user))
					if sentence:
						save_handoff(
							int(session_id),
							{
								"user_id": int(user.id),
								"business_id": int(business_id),
								"session_id": int(session_id),
								"request_text": text,
								"full_text": display_text,
								"summary": speak_text,
								"incomplete": incomplete,
								"locale": locale,
								"execution_mode": execution_mode,
								"request_model": request_model,
								"api_key_id": int(api_key_id or 0),
							},
						)
						speak_text = f"{speak_text} {sentence}".strip()
						display_text = f"{display_text}\n\n{sentence}".strip()
				accumulated_text = display_text
				if not cancel_event.is_set() and speak_text:
					await send_event({"type": "voice_status", "phase": "speaking"})
					pieces = text_chunker.push(speak_text)
					tail = text_chunker.flush()
					if tail:
						pieces.append(tail)
					for speak_text in pieces:
						async for pcm_frame in tts.synthesize_stream_pcm16(
							text=speak_text, cancel_event=cancel_event
						):
							if cancel_event.is_set():
								break
							if not first_audio_logged:
								first_audio_logged = True
								log_ai_event(
									"voice_ttfa_ms",
									business_id=business_id,
									user_id=user.id if user else None,
									session_id=session_id,
									extra={
										"ms": int((time.time() - ttfa_origin) * 1000),
										"tts_code": resolved_tts_code,
									},
								)
							await _send_audio_frame(pcm_frame, assistant_audio_capture)

		except ApiError as exc:
			await send_event({"type": "error", "error": exc.error_code, "message": exc.message})
		except Exception as exc:
			logger.exception("LLM/TTS streaming failed")
			await send_event({"type": "error", "error": "VOICE_STREAM_FAILED", "message": str(exc)})
		finally:
			currently_speaking = False

		# commit assistant + charge/log
		if not cancel_event.is_set() and accumulated_text.strip():
			try:
				with get_db_session() as db_commit:
					session_repo = AIChatSessionRepository(db_commit)
					commit_session = session_repo.get_by_id(session_id)
					if not commit_session:
						raise ApiError("SESSION_NOT_FOUND", "SESSION_NOT_FOUND", http_status=404)

					ctx_commit = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=None)
					ai_commit_service = AIService(db_commit, ctx_commit, business_id)

					usage = final_usage or {}
					input_tokens = int(usage.get("input_tokens", 0) or 0)
					output_tokens = int(usage.get("output_tokens", 0) or 0)
					charge_result = ai_commit_service.check_quota_and_charge(
						input_tokens, output_tokens, usage=usage
					)

					from app.services.ai.ai_content_sanitize import sanitize_assistant_content

					accumulated_text = sanitize_assistant_content(accumulated_text or "")
					results_json = None
					if voice_citations:
						results_json = json.dumps(
							{"_citations": voice_citations}, ensure_ascii=False
						)

					assistant_message = AIChatMessage(
						session_id=session_id,
						role=MessageRole.ASSISTANT.value,
						content=accumulated_text,
						function_results=results_json,
						tokens_used=input_tokens + output_tokens,
					)
					db_commit.add(assistant_message)

					ai_commit_service.log_usage(
						provider=ai_commit_service.config.provider if ai_commit_service.config else "openai",
						model=ai_commit_service.config.model_name if ai_commit_service.config else "gpt-4",
						input_tokens=input_tokens,
						output_tokens=output_tokens,
						cost=charge_result.get("cost", 0),
						payment_method=charge_result.get("payment_method", "free"),
						wallet_transaction_id=charge_result.get("wallet_transaction_id"),
						document_id=charge_result.get("document_id"),
						context={"type": "voice_chat", "ai_session_id": session_id},
					)

					from datetime import datetime as _dt
					commit_session.updated_at = _dt.utcnow()
					db_commit.commit()
					db_commit.refresh(assistant_message)
					assistant_message_id = assistant_message.id
					from app.services.ai.ai_memory_hooks import schedule_memory_update_after_chat

					schedule_memory_update_after_chat(session_id, business_id, ctx_commit)
			except Exception:
				logger.exception("Failed to commit assistant voice message")

		interaction_id: int | None = None
		try:
			in_path: str | None = None
			out_path: str | None = None
			store_audio = collect_data_opt_in and settings.voice_data_collection_enabled
			if store_audio:
				base_dir = settings.voice_data_collection_dir
				now = datetime.utcnow()
				day = now.strftime("%Y-%m-%d")
				dir_path = os.path.join(base_dir, day, f"user_{user.id}", f"ai_session_{session_id}")
				os.makedirs(dir_path, exist_ok=True)
				ts = now.strftime("%H%M%S_%f")
				in_path = os.path.join(dir_path, f"{ts}_input.pcm16")
				out_path = os.path.join(dir_path, f"{ts}_assistant.pcm16")
				with open(in_path, "wb") as f:
					f.write(utterance_pcm)
				if assistant_audio_capture is not None:
					with open(out_path, "wb") as f:
						f.write(bytes(assistant_audio_capture))
				else:
					out_path = None

			meta = {
				"input_audio": {"format": "pcm_s16le", "sample_rate": audio_sample_rate, "channels": 1},
				"output_audio": {
					"format": "pcm_s16le",
					"sample_rate": int(settings.voice_tts_output_sample_rate_hz),
					"channels": 1,
				},
				"stt": {
					"engine": "faster-whisper",
					"language": settings.voice_stt_language,
					"model": settings.voice_stt_model_size_or_path,
				},
				"tts": {
					"engine": settings.voice_tts_engine,
					"model_name": settings.voice_tts_model_name,
					"model_path": settings.voice_tts_model_path,
				},
				"usage": final_usage,
				"audio_stored": store_audio,
			}

			with get_db_session() as db5:
				obj = AIVoiceInteraction(
					user_id=user.id,
					business_id=business_id,
					ai_session_id=session_id,
					consent=store_audio,
					input_transcript=text,
					input_audio_path=in_path,
					assistant_text=accumulated_text,
					assistant_audio_path=out_path,
					stt_model=settings.voice_stt_model_size_or_path,
					tts_engine=settings.voice_tts_engine,
					tts_model=settings.voice_tts_model_name or settings.voice_tts_model_path,
					meta_json=json.dumps(meta, ensure_ascii=False),
				)
				db5.add(obj)
				db5.commit()
				db5.refresh(obj)
				interaction_id = obj.id
		except Exception:
			logger.exception("voice interaction record failed")

		await send_event({"type": "voice_status", "phase": "listening"})
		done_event: dict[str, Any] = {
			"type": "assistant_done",
			"text": accumulated_text,
			"usage": final_usage,
			"message_id": assistant_message_id,
			"interaction_id": interaction_id,
		}
		if voice_citations:
			done_event["function_results"] = {"_citations": voice_citations}
		await send_event(done_event)

	await send_event(
		{
			"type": "ready",
			"input_audio": {"format": "pcm_s16le", "sample_rate": audio_sample_rate, "channels": 1, "frame_ms": frame_ms},
			"output_audio": {
				"format": "pcm_s16le",
				"sample_rate": int(settings.voice_tts_output_sample_rate_hz),
				"channels": 1,
				"frame_ms": int(settings.voice_tts_frame_ms),
			},
			"tts": {
				"engine": tts_engine,
				"dummy_warning": tts_engine == "dummy",
			},
			"webm_opus_supported": webm_opus_available(),
		}
	)

	def _schedule_utterance(utterance_pcm: bytes) -> None:
		async def _run() -> None:
			async with utterance_lock:
				await _handle_utterance(utterance_pcm)

		asyncio.create_task(_run())

	try:
		while True:
			# Check for timeout
			current_time = time.time()
			if session_id is not None and current_time - connection_start_time > SESSION_TIMEOUT_SECONDS:
				await send_event({"type": "error", "error": "SESSION_TIMEOUT", "message": tr.t("VOICE_SESSION_TIMEOUT", default="Session closed because of timeout")})
				break
			if session_id is not None and current_time - last_activity_time > ACTIVITY_TIMEOUT_SECONDS:
				await send_event({"type": "error", "error": "INACTIVITY_TIMEOUT", "message": tr.t("VOICE_INACTIVITY_TIMEOUT", default="Session closed because of inactivity")})
				break
			
			# Use asyncio.wait_for for message receive timeout
			try:
				message = await asyncio.wait_for(websocket.receive(), timeout=1.0)
			except asyncio.TimeoutError:
				# Continue loop to check timeouts
				continue
			
			msg_type = message.get("type")
			last_activity_time = time.time()

			# control
			if msg_type == "websocket.receive" and message.get("text") is not None:
				try:
					payload = json.loads(message["text"])
				except Exception:
					await send_event({"type": "error", "error": "INVALID_JSON", "message": tr.t("VOICE_INVALID_JSON", default="Invalid message format")})
					continue

				action = payload.get("type")
				if action == "audio":
					b64 = payload.get("audio_b64")
					if not isinstance(b64, str) or not b64:
						await send_event({"type": "error", "error": "INVALID_AUDIO", "message": tr.t("VOICE_INVALID_AUDIO_B64", default="audio_b64 is invalid")})
						continue
					try:
						frame = base64.b64decode(b64)
					except Exception:
						await send_event({"type": "error", "error": "INVALID_AUDIO", "message": tr.t("VOICE_INVALID_BASE64", default="base64 is invalid")})
						continue
					if session_id is None or business_id is None:
						await send_event({"type": "error", "error": "NOT_STARTED", "message": tr.t("VOICE_SEND_START_FIRST", default="Send the start message first")})
						continue
					await _ingest_audio(frame)
					continue

				if action == "audio_webm":
					b64 = payload.get("data_b64")
					if not isinstance(b64, str) or not b64:
						await send_event({"type": "error", "error": "INVALID_AUDIO", "message": tr.t("VOICE_INVALID_DATA_B64", default="data_b64 is invalid")})
						continue
					if session_id is None or business_id is None:
						await send_event({"type": "error", "error": "NOT_STARTED", "message": tr.t("VOICE_SEND_START_FIRST", default="Send the start message first")})
						continue
					if webm_decoder is None:
						await send_event(
							{
								"type": "error",
								"error": "WEBM_NOT_SUPPORTED",
								"message": tr.t("VOICE_WEBM_NOT_SUPPORTED", default="Server does not support WebM/Opus (PyAV is not installed)."),
							}
						)
						continue
					try:
						chunk = base64.b64decode(b64)
						pcm = webm_decoder.feed(chunk)
						if pcm:
							await _ingest_audio(pcm)
					except Exception as exc:
						logger.warning("audio_webm decode failed: %s", exc)
					continue

				if action == "start":
					requested_session_id = payload.get("session_id")
					if not isinstance(requested_session_id, int):
						await send_event({"type": "error", "error": "SESSION_ID_REQUIRED", "message": tr.t("VOICE_SESSION_ID_REQUIRED", default="session_id is required")})
						continue

					collect_data_opt_in = bool(payload.get("collect_data", False))
					if collect_data_opt_in and not settings.voice_data_collection_enabled:
						collect_data_opt_in = False

					transport = payload.get("audio_transport", "binary")
					if transport not in ("binary", "base64"):
						await send_event({"type": "error", "error": "INVALID_TRANSPORT", "message": tr.t("VOICE_INVALID_TRANSPORT", default="audio_transport is invalid")})
						continue
					audio_transport = transport

					codec = str(payload.get("input_codec", "pcm") or "pcm").strip().lower()
					if codec not in ("pcm", "webm_opus"):
						await send_event({"type": "error", "error": "INVALID_CODEC", "message": tr.t("VOICE_INVALID_CODEC", default="input_codec is invalid")})
						continue
					if codec == "webm_opus" and not webm_opus_available():
						await send_event(
							{
								"type": "error",
								"error": "WEBM_NOT_SUPPORTED",
								"message": tr.t("VOICE_INSTALL_PYAV", default="For local WebM/Opus, install PyAV."),
							}
						)
						continue
					input_codec = codec
					webm_decoder = WebmOpusStreamDecoder(audio_sample_rate) if codec == "webm_opus" else None

					with get_db_session() as db2:
						session_repo = AIChatSessionRepository(db2)
						ai_session = session_repo.get_by_id(requested_session_id)
						if not ai_session or ai_session.user_id != user.id:
							await send_event({"type": "error", "error": "SESSION_NOT_FOUND", "message": tr.t("VOICE_SESSION_NOT_FOUND", default="Conversation not found")})
							continue
						
						# Check business access
						ctx_check = AuthContext(user=user, api_key_id=api_key_id or 0, language=locale, db=db2)
						if not ctx_check.can_access_business(ai_session.business_id):
							await send_event({"type": "error", "error": "FORBIDDEN", "message": tr.t("VOICE_FORBIDDEN_BUSINESS", default="You do not have access to this business")})
							continue
						
						# Check availability before starting session
						ai_service_check = AIService(db2, ctx_check, ai_session.business_id)
						availability = ai_service_check.check_availability(
							estimated_tokens=1000,
							reserve=False,
						)
						
						if not availability["can_use"]:
							reason = availability.get("reason")
							details = availability.get("details", {}) or {}
							error_msg = _availability_error_message(reason, details, tr=tr)
							await send_event(
								{
									"type": "error",
									"error": reason or "AVAILABILITY_CHECK_FAILED",
									"message": error_msg,
								}
							)
							continue
						
						session_id = requested_session_id
						business_id = ai_session.business_id
						connection_start_time = time.time()
						last_activity_time = time.time()
						request_model = (
							str(payload.get("model_code")).strip()
							if payload.get("model_code")
							else None
						)
						execution_mode = (
							str(payload.get("execution_mode")).strip()
							if payload.get("execution_mode")
							else None
						)
						if "web_search_enabled" in payload:
							web_search_enabled = bool(payload.get("web_search_enabled"))
							ai_session.web_search_enabled = web_search_enabled
							db2.commit()
						else:
							stored = getattr(ai_session, "web_search_enabled", None)
							web_search_enabled = True if stored is None else bool(stored)
						requested_language = str(payload.get("language") or "").strip()
						locale = resolve_voice_locale(
							requested_language or None,
							websocket.headers.get("accept-language"),
						)
						tr = get_translator("fa" if locale == "auto" else locale)
						from app.services.voice.realtime_plan import plan_realtime

						plan = plan_realtime(db2, int(business_id))
						if plan.choice.provider == "cursor":
							from dataclasses import replace

							from app.services.ai.grok_agent_bind import ensure_session_grok_agent
							from app.services.voice.conversation_mode import (
								CONVERSATION_PIPELINE,
								ConversationChoice,
							)
							from app.services.voice.cursor_voice_mint import mint_for_db

							try:
								agent_id = ensure_session_grok_agent(db2, int(requested_session_id))
								mint = mint_for_db(db2, agent_id=agent_id, language=locale)
								plan = replace(
									plan,
									cursor_mint=mint,
									grok_agent_id=agent_id or "",
									choice=replace(plan.choice, model=mint.model or plan.choice.model),
								)
							except Exception as mint_exc:
								logger.warning("cursor_voice_mint_fallback err=%s", mint_exc)
								plan = replace(
									plan,
									choice=ConversationChoice(
										engine=CONVERSATION_PIPELINE,
										provider=None,
										model=plan.choice.model,
										reason="cursor_mint_failed",
									),
									cursor_mint=None,
								)
						stack = None
						# گفت‌وگوی زنده به کلید STT/TTS ابری نیاز ندارد.
						if not plan.choice.uses_realtime:
							try:
								stack = resolve_voice_stack(
									db2,
									VoiceResolveRequest(
										business_id=int(business_id),
										stt_code=str(payload.get("stt_code")).strip() if payload.get("stt_code") else None,
										tts_code=str(payload.get("tts_code")).strip() if payload.get("tts_code") else None,
										language=locale,
									),
								)
							except ApiError as exc:
								await send_event(
									{"type": "error", "error": exc.error_code, "message": exc.message}
								)
								session_id = None
								business_id = None
								continue
						if stack is not None:
							stt = stack.stt
							tts = StreamingTTS(
								TTSConfig(
									engine=stack.tts_provider,
									language=stack.language,
									output_sample_rate_hz=int(settings.voice_tts_output_sample_rate_hz),
									frame_ms=int(settings.voice_tts_frame_ms),
								),
								stack.tts_engine,
							)
							resolved_stt_code = stack.stt_code
							resolved_tts_code = stack.tts_code
							tts_engine = stack.tts_provider
							dummy_tts = stack.dummy_tts
						else:
							stt = None
							tts = None
							resolved_stt_code = ""
							resolved_tts_code = ""
							tts_engine = "realtime"
							dummy_tts = False

					cancel_event.clear()
					vad.reset()
					voice_engine = "pipeline"
					realtime_provider = None
					realtime_model = None
					realtime_fallback = None
					if realtime_lane is not None:
						await realtime_lane.close()
						realtime_lane = None
					try:
						from app.services.voice.realtime_agent import speak_with_agent
						from app.services.voice.realtime_lane import open_realtime_lane

						if plan.choice.uses_realtime:
							from app.services.voice.voice_work import VoiceWorkBoard

							work = VoiceWorkBoard()

							async def _on_tool(request_text: str) -> dict:
								return await speak_with_agent(
									user=user,
									api_key_id=api_key_id or 0,
									locale=locale,
									business_id=int(business_id),
									session_id=int(session_id),
									request_text=request_text,
									request_model=request_model,
									execution_mode=execution_mode,
									web_search_enabled=web_search_enabled,
									send_event=send_event,
									tr=tr,
									work=work,
								)

							audio_sample_rate = 24000
							realtime_lane = await open_realtime_lane(
								plan,
								safety_id=f"user-{user.id}",
								client_rate=audio_sample_rate,
								on_tool=_on_tool,
								send_event=send_event,
								send_pcm=lambda pcm: _send_audio_frame(pcm, None),
								language=locale,
								work=work,
							)
							voice_engine = "realtime"
							realtime_provider = plan.choice.provider
							realtime_model = plan.choice.model
							tts_engine = "grok_voice" if plan.choice.provider == "cursor" else "realtime"
							resolved_stt_code = "grok-transcribe" if plan.choice.provider == "cursor" else (plan.choice.model or "")
							resolved_tts_code = (plan.cursor_mint.voice_id if plan.cursor_mint else "") or "helios"
					except Exception as exc:
						logger.warning("voice_realtime_fallback err=%s", exc)
						realtime_fallback = str(exc)
						if realtime_lane is not None:
							await realtime_lane.close()
							realtime_lane = None
						voice_engine = "pipeline"
					if voice_engine != "realtime" and stack is None:
						try:
							with get_db_session() as db_stack:
								stack = resolve_voice_stack(
									db_stack,
									VoiceResolveRequest(
										business_id=int(business_id),
										stt_code=str(payload.get("stt_code")).strip() if payload.get("stt_code") else None,
										tts_code=str(payload.get("tts_code")).strip() if payload.get("tts_code") else None,
										language=locale,
									),
								)
							stt = stack.stt
							tts = StreamingTTS(
								TTSConfig(
									engine=stack.tts_provider,
									language=stack.language,
									output_sample_rate_hz=int(settings.voice_tts_output_sample_rate_hz),
									frame_ms=int(settings.voice_tts_frame_ms),
								),
								stack.tts_engine,
							)
							resolved_stt_code = stack.stt_code
							resolved_tts_code = stack.tts_code
							tts_engine = stack.tts_provider
							dummy_tts = stack.dummy_tts
						except ApiError as exc:
							await send_event(
								{"type": "error", "error": exc.error_code, "message": exc.message}
							)
							session_id = None
							business_id = None
							continue
					if voice_engine != "realtime" and deps_missing:
						await send_event(
							{
								"type": "error",
								"error": deps_missing,
								"message": tr.t(
									"VOICE_DEPS_NOT_INSTALLED",
									default="Voice server dependencies are not installed.",
								),
							}
						)
						session_id = None
						business_id = None
						continue
					not_started_sent = False
					await send_event(
						{
							"type": "started",
							"session_id": session_id,
							"business_id": business_id,
							"engine": voice_engine,
							"realtime_provider": realtime_provider,
							"realtime_model": realtime_model,
							"realtime_fallback": realtime_fallback,
							"audio_transport": audio_transport,
							"data_collection": {
								"enabled": bool(settings.voice_data_collection_enabled),
								"opt_in": collect_data_opt_in,
							},
							"tts": {
								"engine": tts_engine,
								"dummy_warning": dummy_tts,
								"code": resolved_tts_code,
							},
							"stt": {"code": resolved_stt_code},
							"model_code": request_model,
							"execution_mode": execution_mode,
							"input_codec": input_codec,
							"webm_opus_supported": webm_opus_available(),
							"language": locale,
							"input_audio": {
								"format": "pcm_s16le",
								"sample_rate": 24000 if voice_engine == "realtime" else audio_sample_rate,
								"channels": 1,
							},
							"output_audio": {
								"format": "pcm_s16le",
								"sample_rate": 24000 if voice_engine == "realtime" else int(settings.voice_tts_output_sample_rate_hz),
								"channels": 1,
							},
							"live_voice": voice_engine == "realtime",
							"voices": ["helios", "ara", "eve", "leo", "rex", "sal"] if realtime_provider == "cursor" else [],
							"voice_id": resolved_tts_code if voice_engine == "realtime" else "",
							"speeds": [0.8, 1.0, 1.2, 1.5] if voice_engine == "realtime" else [],
						}
					)
					continue

				if action == "voice_settings":
					if realtime_lane is None:
						continue
					try:
						await realtime_lane.update_settings(
							voice_id=str(payload.get("voice_id") or "").strip() or None,
							speed=payload.get("speed"),
							language=str(payload.get("language") or "").strip() or None,
						)
						await send_event({"type": "voice_settings_ack"})
					except Exception as exc:
						logger.warning("voice_settings_failed err=%s", exc)
					continue

				if action == "barge_in":
					cancel_event.set()
					if realtime_lane is not None:
						await realtime_lane.barge_in()
					await send_event({"type": "barge_in_ack"})
					continue

				if action == "stop":
					if realtime_lane is not None:
						await realtime_lane.close()
						realtime_lane = None
					await send_event({"type": "stopped"})
					break

				await send_event({"type": "error", "error": "UNKNOWN_COMMAND", "message": tr.t("VOICE_UNKNOWN_COMMAND", default="Unknown command")})
				continue

			# audio frames — حتی اگر کلاینت webm اعلام کرده، PCM باینری را هم بپذیر
			if msg_type == "websocket.receive" and message.get("bytes") is not None:
				if session_id is None or business_id is None:
					if not not_started_sent:
						not_started_sent = True
						await send_event({"type": "error", "error": "NOT_STARTED", "message": tr.t("VOICE_SEND_START_FIRST", default="Send the start message first")})
					continue
				not_started_sent = False

				frame = message["bytes"]
				last_activity_time = time.time()
				await _ingest_audio(frame)
				continue

			if msg_type == "websocket.disconnect":
				break

	except WebSocketDisconnect:
		pass
	finally:
		try:
			if realtime_lane is not None:
				await realtime_lane.close()
		except Exception:
			pass
		try:
			await session_guard.release()
		except Exception:
			pass
		try:
			await websocket.close()
		except Exception:
			pass