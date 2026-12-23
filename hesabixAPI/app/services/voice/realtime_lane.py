"""پل صوت زنده: PCM کلاینت ۱۶کیلوهرتز ↔ gpt-realtime ۲۴کیلوهرتز.

مغز کار ask_hesabix است و همان عامل متنی حسابیکس را صدا می‌زند.
"""

from __future__ import annotations

import asyncio
import audioop
import base64
import json
import logging
from typing import Any, Awaitable, Callable

from app.services.voice.conversation_mode import REALTIME_SAMPLE_RATE_HZ, UPSTREAM_CURSOR
from app.services.voice.cursor_voice_mint import REQUEST_CHAR_LIMIT
from app.services.voice.realtime_connect import (
	RealtimeConnectError,
	RealtimeSocket,
	connect_choice,
	grok_session_update_payload,
	receipt_turn_instructions,
	resolve_voice_output,
	session_update_payload,
	voice_instructions,
	work_landed_instructions,
)
from app.services.voice.realtime_plan import RealtimePlan
from app.services.voice.voice_work import VoiceWorkBoard, looks_like_status_ask

logger = logging.getLogger(__name__)


def benign_realtime_error(event: dict[str, Any]) -> bool:
	"""قطع وقتی پاسخی در جریان نیست خطا نیست؛ کلاینت در شروع ضبط همیشه لغو می‌فرستد."""
	err = event.get("error") if isinstance(event.get("error"), dict) else {}
	code = str(err.get("code") or "")
	message = str(err.get("message") or event.get("message") or "").lower()
	if code == "response_cancel_not_active":
		return True
	if "no active response" in message:
		return True
	if "truncate" in message or "audio_end_ms" in message:
		return True
	return False

ToolHandler = Callable[[str], Awaitable[dict[str, Any]]]
EventSender = Callable[[dict[str, Any]], Awaitable[None]]

_TRANSCRIPT_UPDATED = "conversation.item.input_audio_transcription.updated"
_TRANSCRIPT_DONE = {
	"conversation.item.input_audio_transcription.completed",
	"conversation.item.input_audio_transcription.done",
}


def client_transcript_event(kind: str, event: dict[str, Any]) -> dict[str, Any] | None:
	"""Map one xAI transcription event to the client caption/message event.

	Grok sends the growing sentence on ``updated`` and also repeats
	``completed`` with ``status=in_progress`` until the utterance is done.
	Those snapshots are cumulative, so each one must replace the same turn.
	"""
	if kind != _TRANSCRIPT_UPDATED and kind not in _TRANSCRIPT_DONE:
		return None
	transcript = str(event.get("transcript") or event.get("text") or "").strip()
	if not transcript:
		return None
	status = str(event.get("status") or "").strip().lower()
	partial = kind == _TRANSCRIPT_UPDATED or status == "in_progress"
	payload: dict[str, Any] = {
		"type": "transcript_partial" if partial else "transcript_final",
		"text": transcript,
	}
	item_id = str(event.get("item_id") or "").strip()
	if item_id:
		payload["item_id"] = item_id
	return payload


class PcmResampler:
	def __init__(self, src_rate: int, dst_rate: int) -> None:
		self.src_rate = src_rate
		self.dst_rate = dst_rate
		self._state = None

	def push(self, pcm: bytes) -> bytes:
		if not pcm or self.src_rate == self.dst_rate:
			return pcm
		converted, self._state = audioop.ratecv(
			pcm, 2, 1, self.src_rate, self.dst_rate, self._state
		)
		return converted


class RealtimeLane:
	def __init__(
		self,
		socket: RealtimeSocket,
		*,
		client_rate: int,
		on_tool: ToolHandler,
		send_event: EventSender,
		send_pcm: Callable[[bytes], Awaitable[None]],
		work: VoiceWorkBoard | None = None,
	) -> None:
		self._socket = socket
		self._on_tool = on_tool
		self._send_event = send_event
		self._send_pcm = send_pcm
		self._work = work if work is not None else VoiceWorkBoard()
		self._up = PcmResampler(client_rate, REALTIME_SAMPLE_RATE_HZ)
		self._down = PcmResampler(REALTIME_SAMPLE_RATE_HZ, client_rate)
		self._reader: asyncio.Task | None = None
		self._handled: set[str] = set()
		self._closed = False
		self._mode = "hold"
		self._play_next = False
		self._audio_hold = bytearray()
		self._transcript: list[str] = []
		self._pending_display = ""
		self._pending_citations: list[dict[str, Any]] = []
		self._io_lock = asyncio.Lock()
		self._response_open = False
		self._assistant_audible = False
		self._response_had_tool = False
		self._response_is_followup = False
		self._followup_pending = False
		self._ready_calls: list[tuple[str, dict[str, Any], bool, str | None]] = []
		self._tool_tasks: set[asyncio.Task] = set()
		self._job_task: asyncio.Task | None = None
		self._held_landed: str | None = None
		self._queued_requests: list[str] = []
		self._caller_speaking = False
		self._response_owed = False
		self._nudge_seq = 0
		self._work.set_note_listener(self._on_work_note)
		self._language = "fa"
		self._provider: str | None = None
		self._voice_id: str | None = None
		self._session_plan: dict | None = None
		self._speed: float | None = None

	async def configure(
		self,
		model: str,
		language: str = "fa",
		*,
		provider: str | None = None,
		voice_id: str | None = None,
		session_plan: dict | None = None,
		speed: float | None = None,
	) -> None:
		self._language = language
		self._provider = provider
		self._voice_id = voice_id
		self._session_plan = session_plan
		self._speed = speed
		if provider == UPSTREAM_CURSOR:
			payload = grok_session_update_payload(
				instructions=voice_instructions(language),
				voice_id=voice_id,
				language=language,
				session_plan=session_plan,
				speed=speed,
			)
		else:
			payload = session_update_payload(
				instructions=voice_instructions(language),
				model=model,
				language=language,
			)
		await self._send_upstream(payload)

	async def update_settings(
		self,
		*,
		voice_id: str | None = None,
		speed: float | None = None,
		language: str | None = None,
	) -> None:
		if voice_id:
			self._voice_id = voice_id
		if speed is not None:
			self._speed = speed
		if language:
			self._language = language
		await self.configure(
			"grok-voice-latest",
			language=getattr(self, "_language", "fa"),
			provider=getattr(self, "_provider", None),
			voice_id=getattr(self, "_voice_id", None),
			session_plan=getattr(self, "_session_plan", None),
			speed=getattr(self, "_speed", None),
		)

	def start_reader(self) -> None:
		self._reader = asyncio.create_task(self._read_loop())

	async def append_client_pcm(self, pcm16: bytes) -> None:
		if self._closed or not pcm16:
			return
		upstream = self._up.push(pcm16)
		if not upstream:
			return
		await self._send_upstream(
			{
				"type": "input_audio_buffer.append",
				"audio": base64.b64encode(upstream).decode("ascii"),
			}
		)

	async def barge_in(self) -> None:
		"""قطع پاسخ جاری بدون پاک کردن صدای کاربر که تازه شروع شده."""
		if self._closed:
			return
		self._mode = "drop"
		self._audio_hold.clear()
		try:
			await self._send_upstream({"type": "response.cancel"})
		except Exception:
			logger.debug("realtime_barge_failed", exc_info=True)
		await self._send_event({"type": "playback_clear"})

	async def close(self) -> None:
		self._closed = True
		if self._job_task is not None and not self._job_task.done():
			self._job_task.cancel()
			try:
				await self._job_task
			except (asyncio.CancelledError, Exception):
				pass
			self._job_task = None
		if self._reader is not None:
			self._reader.cancel()
			try:
				await self._reader
			except asyncio.CancelledError:
				pass
			self._reader = None
		await self._socket.close()

	async def _read_loop(self) -> None:
		while not self._closed:
			event = await self._socket.recv_json()
			if event is None:
				if not self._closed:
					await self._send_event(
						{"type": "error", "error": "REALTIME_CLOSED", "message": "voice realtime closed"}
					)
				return
			try:
				await self._on_upstream(event)
			except Exception:
				logger.exception("realtime_event_failed")

	async def _on_upstream(self, event: dict[str, Any]) -> None:
		kind = str(event.get("type") or "")
		if kind == "response.created":
			async with self._io_lock:
				self._response_open = True
				self._response_owed = False
				self._response_had_tool = False
				self._response_is_followup = self._followup_pending
				self._followup_pending = False
				play = self._play_next or self._response_is_followup
				self._play_next = False
			self._assistant_audible = False
			await self._begin_response(play=play)
			return
		if "function_call" in kind:
			self._response_had_tool = True
			if kind == "response.function_call_arguments.done":
				self._spawn_tool(event)
			return
		if kind == "response.done":
			async with self._io_lock:
				self._response_open = False
			await self._finish_response()
			async with self._io_lock:
				await self._submit_ready()
			await self._release_landed()
			return
		if kind in {"response.output_audio.delta", "response.audio.delta"}:
			if self._mode != "drop":
				await self._take_audio(event.get("delta"))
			return
		if kind in {
			"response.output_audio_transcript.delta",
			"response.audio_transcript.delta",
		}:
			piece = event.get("delta") or ""
			if self._mode != "drop" and isinstance(piece, str) and piece:
				self._transcript.append(piece)
			return
		transcript_event = client_transcript_event(kind, event)
		if transcript_event is not None:
			await self._send_event(transcript_event)
			return
		if kind == "input_audio_buffer.speech_started":
			self._caller_speaking = True
			if self._response_open and self._assistant_audible:
				await self.barge_in()
			await self._send_event({"type": "speech_start"})
			return
		if kind == "input_audio_buffer.speech_stopped":
			self._caller_speaking = False
			await self._send_event({"type": "speech_end"})
			await self._release_landed()
			return
		if kind == "error":
			if benign_realtime_error(event):
				err = event.get("error") if isinstance(event.get("error"), dict) else {}
				logger.debug(
					"voice_realtime_benign code=%s",
					err.get("code") or "",
				)
				return
			err = event.get("error") if isinstance(event.get("error"), dict) else {}
			await self._send_event(
				{
					"type": "error",
					"error": "REALTIME_UPSTREAM",
					"message": str(err.get("message") or event.get("message") or "realtime error"),
				}
			)

	async def _drop_tool_speech(self) -> None:
		"""پاسخی که ابزار صدا می‌زند نباید همان جواب را دوباره با صدا بخواند."""
		already = self._mode == "drop"
		self._response_had_tool = True
		self._mode = "drop"
		self._audio_hold.clear()
		self._transcript.clear()
		if not already:
			await self._send_event({"type": "playback_clear"})

	def _spawn_tool(self, event: dict[str, Any]) -> None:
		task = asyncio.create_task(self._finish_tool(event))
		self._tool_tasks.add(task)
		task.add_done_callback(self._tool_tasks.discard)

	async def _finish_tool(self, event: dict[str, Any]) -> None:
		call_id = str(event.get("call_id") or "")
		name = str(event.get("name") or "")
		if not call_id or call_id in self._handled:
			return
		self._handled.add(call_id)
		request_text = ""
		parsed: Any = {}
		raw_args = event.get("arguments") or "{}"
		try:
			parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
			if isinstance(parsed, dict):
				request_text = str(parsed.get("request") or "").strip()
		except json.JSONDecodeError:
			request_text = ""
		if name == "set_voice_output":
			await self._apply_voice_output(call_id, parsed if isinstance(parsed, dict) else {})
			return
		if name == "stay_silent":
			await self._queue_tool_output(call_id, {"ok": True}, display="", speak=False)
			return
		if name == "peek_agents":
			await self._queue_tool_output(
				call_id,
				self._work.peek_payload(),
				display="",
				speak=True,
			)
			return
		if name not in {"ask_hesabix", "send_task"}:
			output = {"speak": "این کار از مسیر صوت انجام نمی‌شود.", "ok": False}
			await self._queue_tool_output(call_id, output)
			return
		if looks_like_status_ask(request_text) and self._work.has_recent_job:
			await self._queue_tool_output(call_id, self._work.peek_payload(), display="", speak=True)
			return
		if not request_text:
			await self._queue_tool_output(
				call_id,
				{"error": "missing request"},
				display="",
				speak=True,
			)
			return
		if self._work.busy:
			self._queued_requests.append(request_text)
			await self._queue_tool_output(
				call_id,
				{"receipt": "queued behind the current work", "behind": self._work.task},
				display="",
				speak=True,
				response_instructions=receipt_turn_instructions(self._language),
			)
			return
		if len(request_text) > REQUEST_CHAR_LIMIT:
			output = {
				"ok": False,
				"speak": "درخواست خیلی طولانی است. لطفاً کوتاه‌تر بگویید.",
			}
			await self._queue_tool_output(call_id, output)
			return
		self._work.start(request_text)
		await self._queue_tool_output(
			call_id,
			{"receipt": "under way"},
			display="",
			speak=True,
			response_instructions=receipt_turn_instructions(self._language),
		)
		await self._send_event({"type": "voice_status", "phase": "thinking"})
		self._job_task = asyncio.create_task(self._run_job(request_text))

	async def _apply_voice_output(self, call_id: str, args: dict[str, Any]) -> None:
		resolved = resolve_voice_output(
			voice=args.get("voice"),
			speed=args.get("speed"),
			current_voice=self._voice_id,
			current_speed=self._speed,
		)
		if resolved.get("ok"):
			try:
				await self.update_settings(
					voice_id=str(resolved.get("voice_id") or "") or None,
					speed=resolved.get("speed"),
				)
			except Exception:
				logger.exception("voice_output_update_failed")
				resolved = {"ok": False, "speak": "الان نتوانستم صدا را عوض کنم."}
			else:
				await self._send_event(
					{
						"type": "voice_output",
						"voice_id": self._voice_id,
						"speed": self._speed,
					}
				)
		await self._queue_tool_output(
			call_id,
			{"ok": bool(resolved.get("ok")), "speak": str(resolved.get("speak") or "")},
		)

	async def _run_job(self, request_text: str) -> None:
		try:
			output = await self._on_tool(request_text)
		except asyncio.CancelledError:
			self._work.finish({"ok": False, "speak": "متوقف شد."}, error=True)
			raise
		except Exception:
			logger.exception("realtime_tool_failed")
			output = {"ok": False, "speak": "الان نتوانستم کار را انجام بدهم."}
		if not isinstance(output, dict):
			output = {"ok": False, "speak": "الان نتوانستم کار را انجام بدهم."}
		self._work.finish(output, error=output.get("ok") is False)
		display = str(output.get("display") or output.get("speak") or "").strip()
		speak = str(output.get("speak") or display).strip()
		cites = output.get("citations")
		citations = [item for item in cites if isinstance(item, dict)] if isinstance(cites, list) else []
		if display:
			await self._commit_turn(display, citations)
		landed = speak or display
		if landed:
			await self._land_work(landed)
		if self._queued_requests and not self._closed:
			queued = self._queued_requests.pop(0).strip()
			if queued:
				self._work.start(queued)
				await self._send_event({"type": "voice_status", "phase": "thinking"})
				self._job_task = asyncio.create_task(self._run_job(queued))

	async def _queue_tool_output(
		self,
		call_id: str,
		output: dict[str, Any],
		display: str | None = None,
		*,
		speak: bool = True,
		response_instructions: str | None = None,
	) -> None:
		async with self._io_lock:
			if display is None:
				display = str(output.get("display") or output.get("speak") or "").strip()
			self._pending_display = display
			self._pending_citations = []
			self._ready_calls.append((call_id, output, speak, response_instructions))
			if not self._response_open:
				await self._submit_ready()

	async def _on_work_note(self, note: str) -> None:
		if self._closed or not note.strip():
			return
		try:
			await self._seed_nudge("work_overheard", {"status": "in progress", "steps": [note.strip()]})
		except Exception:
			logger.debug("voice_overheard_not_sent", exc_info=True)

	async def _land_work(self, speak: str) -> None:
		body = speak.strip()
		if not body or self._closed:
			return
		self._held_landed = body
		await self._release_landed()

	async def _release_landed(self) -> None:
		body = (self._held_landed or "").strip()
		if not body or self._closed:
			return
		async with self._io_lock:
			if self._response_open or self._ready_calls or self._caller_speaking or self._response_owed:
				return
			self._held_landed = None
		self._followup_pending = True
		try:
			await self._seed_nudge("work_landed", {"status": "landed", "updates": [body]})
			await self._create_response(work_landed_instructions(self._language))
		except Exception:
			self._followup_pending = False
			logger.info("voice_followup_not_sent")

	async def _seed_nudge(self, name: str, payload: dict[str, Any]) -> None:
		from datetime import datetime, timezone

		self._nudge_seq += 1
		call_id = f"seeded-nudge-{name}-{self._nudge_seq}"
		stamped = dict(payload)
		stamped["at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
		await self._socket.send_json(
			{
				"type": "conversation.item.create",
				"item": {
					"type": "function_call",
					"name": name,
					"call_id": call_id,
					"arguments": "{}",
				},
			}
		)
		await self._socket.send_json(
			{
				"type": "conversation.item.create",
				"item": {
					"type": "function_call_output",
					"call_id": call_id,
					"output": json.dumps(stamped, ensure_ascii=False),
				},
			}
		)

	async def _create_response(self, instructions: str | None = None) -> None:
		payload: dict[str, Any] = {"type": "response.create"}
		if instructions:
			payload["response"] = {"instructions": instructions}
		self._response_owed = True
		await self._socket.send_json(payload)

	async def _begin_response(self, *, play: bool) -> None:
		# پخش زنده می‌ماند؛ پاسخ ابزار جدا قطع می‌شود تا جواب دو بار گفته نشود.
		self._mode = "play"
		self._audio_hold.clear()
		self._transcript.clear()
		if not play or not self._pending_display:
			return
		await self._commit_turn(self._pending_display, self._pending_citations)
		self._pending_display = ""
		self._pending_citations = []
		await self._send_event({"type": "voice_status", "phase": "speaking"})

	async def _submit_ready(self) -> None:
		"""خروجی ابزار را فقط وقتی پاسخ فعلی تمام شده بفرست. قفل باید گرفته باشد."""
		if self._closed or not self._ready_calls:
			return
		pending = list(self._ready_calls)
		self._ready_calls.clear()
		self._play_next = bool(self._pending_display)
		speak = False
		response_instructions = None
		try:
			for call_id, output, wants_speak, instructions in pending:
				await self._socket.send_json(
					{
						"type": "conversation.item.create",
						"item": {
							"type": "function_call_output",
							"call_id": call_id,
							"output": json.dumps(output, ensure_ascii=False),
						},
					}
				)
				if wants_speak:
					speak = True
					response_instructions = instructions or response_instructions
			if speak:
				await self._create_response(response_instructions)
		except Exception:
			logger.info("voice_tool_output_not_sent")

	async def _send_upstream(self, payload: dict[str, Any]) -> None:
		if self._closed:
			return
		async with self._io_lock:
			if self._closed:
				return
			await self._socket.send_json(payload)

	async def _take_audio(self, delta: Any) -> None:
		if not isinstance(delta, str) or not delta:
			return
		raw = base64.b64decode(delta)
		pcm = self._down.push(raw)
		if pcm:
			self._assistant_audible = True
			await self._send_pcm(pcm)

	async def _finish_response(self) -> None:
		heard = "".join(self._transcript).strip()
		spoken_turn = not self._response_is_followup
		if self._mode == "hold":
			if self._audio_hold:
				await self._flush_held_audio()
			if heard and spoken_turn:
				await self._commit_turn(heard, [])
		elif spoken_turn:
			if heard:
				await self._commit_turn(heard, [])
			await self._send_event({"type": "voice_status", "phase": "listening"})
		else:
			await self._send_event({"type": "voice_status", "phase": "listening"})
		self._mode = "hold"
		self._assistant_audible = False
		self._audio_hold.clear()
		self._transcript.clear()

	async def _flush_held_audio(self) -> None:
		pending = bytes(self._audio_hold)
		self._audio_hold.clear()
		step = 9600
		for offset in range(0, len(pending), step):
			await self._send_pcm(pending[offset : offset + step])

	async def _commit_turn(self, text: str, citations: list[dict[str, Any]]) -> None:
		body = text.strip()
		if not body:
			return
		event: dict[str, Any] = {"type": "assistant_done", "text": body}
		if citations:
			event["function_results"] = {"_citations": citations}
		await self._send_event(event)


async def open_realtime_lane(
	plan: RealtimePlan,
	*,
	safety_id: str,
	client_rate: int,
	on_tool: ToolHandler,
	send_event: EventSender,
	send_pcm: Callable[[bytes], Awaitable[None]],
	language: str = "fa",
	work: VoiceWorkBoard | None = None,
) -> RealtimeLane:
	if not plan.choice.uses_realtime:
		raise RealtimeConnectError(plan.choice.reason)
	socket = await connect_choice(
		plan.choice,
		safety_id=safety_id,
		chatgpt_cookie=plan.chatgpt_cookie,
		chatgpt_access_token=plan.chatgpt_access_token,
		api_key=plan.api_key,
		api_base=plan.api_base,
		proxy=plan.proxy,
		cursor_mint=plan.cursor_mint,
	)
	lane = RealtimeLane(
		socket,
		client_rate=client_rate,
		on_tool=on_tool,
		send_event=send_event,
		send_pcm=send_pcm,
		work=work,
	)
	mint = plan.cursor_mint
	await lane.configure(
		plan.choice.model,
		language=language,
		provider=plan.choice.provider,
		voice_id=getattr(mint, "voice_id", None) if mint is not None else None,
		session_plan=getattr(mint, "session_plan", None) if mint is not None else None,
	)
	lane.start_reader()
	return lane
