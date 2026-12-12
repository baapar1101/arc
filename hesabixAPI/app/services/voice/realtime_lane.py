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

from app.services.voice.conversation_mode import REALTIME_SAMPLE_RATE_HZ
from app.services.voice.realtime_connect import (
	RealtimeConnectError,
	RealtimeSocket,
	connect_choice,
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

	async def configure(self, model: str) -> None:
		await self._socket.send_json(
			session_update_payload(instructions=voice_instructions(), model=model)
		)

	def start_reader(self) -> None:
		self._reader = asyncio.create_task(self._read_loop())

	async def append_client_pcm(self, pcm16: bytes) -> None:
		if self._closed or not pcm16:
			return
		upstream = self._up.push(pcm16)
		if not upstream:
			return
		await self._socket.send_json(
			{
				"type": "input_audio_buffer.append",
				"audio": base64.b64encode(upstream).decode("ascii"),
			}
		)

	async def barge_in(self) -> None:
		if self._closed:
			return
		try:
			await self._socket.send_json({"type": "response.cancel"})
			await self._socket.send_json({"type": "input_audio_buffer.clear"})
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
		if kind in {"response.output_audio.delta", "response.audio.delta"}:
			delta = event.get("delta")
			if isinstance(delta, str) and delta:
				raw = base64.b64decode(delta)
				pcm = self._down.push(raw)
				if pcm:
					await self._send_pcm(pcm)
			return
		if kind in {
			"response.output_audio_transcript.delta",
			"response.audio_transcript.delta",
		}:
			text = event.get("delta") or ""
			if text:
				await self._send_event({"type": "assistant_text_delta", "text": text})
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
		if kind == "response.function_call_arguments.done":
			await self._finish_tool(event)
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
		if name != "ask_hesabix":
			output = {"speak": "این کار از مسیر صوت انجام نمی‌شود.", "ok": False}
		else:
			output = await self._on_tool(request_text)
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
		await self._socket.send_json({"type": "response.create"})


async def open_realtime_lane(
	plan: RealtimePlan,
	*,
	safety_id: str,
	client_rate: int,
	on_tool: ToolHandler,
	send_event: EventSender,
	send_pcm: Callable[[bytes], Awaitable[None]],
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
	)
	lane = RealtimeLane(
		socket,
		client_rate=client_rate,
		on_tool=on_tool,
		send_event=send_event,
		send_pcm=send_pcm,
	)
	await lane.configure(plan.choice.model)
	lane.start_reader()
	return lane
