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
	session_update_payload,
	voice_instructions,
)
from app.services.voice.realtime_plan import RealtimePlan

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
	) -> None:
		self._socket = socket
		self._on_tool = on_tool
		self._send_event = send_event
		self._send_pcm = send_pcm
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
		self._ready_call: tuple[str, dict[str, Any]] | None = None
		self._tool_tasks: set[asyncio.Task] = set()

	async def configure(
		self,
		model: str,
		language: str = "fa",
		*,
		provider: str | None = None,
		voice_id: str | None = None,
		session_plan: dict | None = None,
	) -> None:
		if provider == UPSTREAM_CURSOR:
			payload = grok_session_update_payload(
				instructions=voice_instructions(language),
				voice_id=voice_id,
				language=language,
				session_plan=session_plan,
			)
		else:
			payload = session_update_payload(
				instructions=voice_instructions(language),
				model=model,
				language=language,
			)
		await self._send_upstream(payload)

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
		if self._closed:
			return
		try:
			await self._send_upstream({"type": "response.cancel"})
			await self._send_upstream({"type": "input_audio_buffer.clear"})
		except Exception:
			logger.debug("realtime_barge_failed", exc_info=True)

	async def close(self) -> None:
		self._closed = True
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
				play = self._play_next
				self._play_next = False
			await self._begin_response(play=play)
			return
		if "function_call" in kind:
			if kind == "response.function_call_arguments.done":
				self._spawn_tool(event)
			return
		if kind == "response.done":
			async with self._io_lock:
				self._response_open = False
			await self._finish_response()
			async with self._io_lock:
				await self._submit_ready()
			return
		if kind in {"response.output_audio.delta", "response.audio.delta"}:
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
		if kind in {
			"conversation.item.input_audio_transcription.completed",
			"conversation.item.input_audio_transcription.done",
		}:
			transcript = str(event.get("transcript") or "").strip()
			if transcript:
				await self._send_event({"type": "transcript_final", "text": transcript})
			return
		if kind == "input_audio_buffer.speech_started":
			await self._send_event({"type": "speech_start"})
			return
		if kind == "input_audio_buffer.speech_stopped":
			await self._send_event({"type": "speech_end"})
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
		raw_args = event.get("arguments") or "{}"
		try:
			parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
			if isinstance(parsed, dict):
				request_text = str(parsed.get("request") or "").strip()
		except json.JSONDecodeError:
			request_text = ""
		if name not in {"ask_hesabix", "send_task"}:
			output = {"speak": "این کار از مسیر صوت انجام نمی‌شود.", "ok": False}
		elif len(request_text) > REQUEST_CHAR_LIMIT:
			output = {
				"ok": False,
				"speak": "درخواست خیلی طولانی است. لطفاً کوتاه‌تر بگویید.",
			}
		else:
			try:
				output = await self._on_tool(request_text)
			except Exception:
				logger.exception("realtime_tool_failed")
				output = {"ok": False, "speak": "الان نتوانستم کار را انجام بدهم."}
		if not isinstance(output, dict):
			output = {"ok": False, "speak": "الان نتوانستم کار را انجام بدهم."}
		async with self._io_lock:
			display = str(output.get("display") or output.get("speak") or "").strip()
			cites = output.get("citations")
			self._pending_display = display
			self._pending_citations = (
				[item for item in cites if isinstance(item, dict)] if isinstance(cites, list) else []
			)
			self._ready_call = (call_id, output)
			if not self._response_open:
				await self._submit_ready()

	async def _begin_response(self, *, play: bool) -> None:
		self._mode = "play" if play else "hold"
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
		if self._closed or not self._ready_call:
			return
		call_id, output = self._ready_call
		self._ready_call = None
		self._play_next = bool(self._pending_display)
		spoken = {
			"ok": bool(output.get("ok", True)),
			"speak": str(output.get("speak") or ""),
			"awaiting_approval": bool(output.get("awaiting_approval")),
		}
		try:
			await self._socket.send_json(
				{
					"type": "conversation.item.create",
					"item": {
						"type": "function_call_output",
						"call_id": call_id,
						"output": json.dumps(spoken, ensure_ascii=False),
					},
				}
			)
			await self._socket.send_json({"type": "response.create"})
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
			await self._send_pcm(pcm)

	async def _finish_response(self) -> None:
		heard = "".join(self._transcript).strip()
		if self._mode == "hold":
			if self._audio_hold:
				await self._flush_held_audio()
			if heard:
				await self._commit_turn(heard, [])
		elif self._mode == "play":
			await self._send_event({"type": "voice_status", "phase": "listening"})
		self._mode = "hold"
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
