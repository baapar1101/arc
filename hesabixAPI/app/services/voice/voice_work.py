"""وضعیت کار جاری تماس صوتی؛ خط از همین‌جا peek می‌کند."""

from __future__ import annotations

import re
from typing import Any, Awaitable, Callable


_STATUS_ASK = re.compile(
	"|".join(
		[
			r"وضعیت.+(چیه|چیست|چطور|چه طور)",
			r"هنوز\s*(تموم|تمام)",
			r"(تموم|تمام)\s*نشده",
			r"نتیجه قبلی",
			r"کجا رسیدی",
			r"چطور پیش",
			r"how is it going",
			r"what('?s| is) the status",
			r"done yet",
		]
	),
	re.IGNORECASE,
)
_PROGRESS_NOTE = re.compile(r"(در حال|می‌گیرم|می‌کنم|می‌خوانم|بررسی|می گیرم|می کنم|می خوانم)")

NoteListener = Callable[[str], Awaitable[None] | None]


def looks_like_status_ask(text: str) -> bool:
	raw = (text or "").strip()
	if not raw:
		return False
	return _STATUS_ASK.search(raw) is not None


class VoiceWorkBoard:
	"""یک کار حسابیکس در هر تماس؛ سؤال وضعیت اجرای تازه نمی‌سازد."""

	def __init__(self) -> None:
		self.status = "idle"
		self.task = ""
		self.phase = ""
		self.latest_note = ""
		self.speak = ""
		self.display = ""
		self.awaiting_approval = False
		self._note_listener: NoteListener | None = None

	def set_note_listener(self, listener: NoteListener | None) -> None:
		self._note_listener = listener

	@property
	def busy(self) -> bool:
		return self.status == "working"

	@property
	def has_recent_job(self) -> bool:
		return bool(self.task) and self.status in {"working", "parked", "finished", "errored"}

	def start(self, task: str) -> None:
		self.status = "working"
		self.task = (task or "").strip()
		self.phase = "agent_loop"
		self.latest_note = ""
		self.speak = ""
		self.display = ""
		self.awaiting_approval = False

	def note_chunk(self, chunk: dict[str, Any] | None) -> None:
		if not isinstance(chunk, dict) or self.status != "working":
			return
		event = str(chunk.get("event") or "")
		if event == "agent_run":
			phase = str(chunk.get("phase") or "").strip()
			if phase:
				self.phase = phase
			return
		if event == "status":
			phase = str(chunk.get("phase") or "").strip()
			if phase:
				self.phase = phase
			if phase == "awaiting_approval":
				self.status = "parked"
				self.awaiting_approval = True
			message = str(chunk.get("message") or chunk.get("label") or "").strip()
			if message:
				self._set_note(message)
			return
		if event == "tool_start":
			self.phase = "tool_running"
			label = str(chunk.get("label") or chunk.get("tool") or "").strip()
			if label:
				self._set_note(label)
			return
		if event == "tool_end" and chunk.get("approval_required"):
			self.status = "parked"
			self.phase = "awaiting_approval"
			self.awaiting_approval = True
			return
		if chunk.get("done"):
			return
		delta = str(((chunk.get("delta") or {}).get("content") or "")).strip()
		if not delta:
			return
		line = delta.splitlines()[0].strip()
		if 0 < len(line) <= 240 and _PROGRESS_NOTE.search(line):
			self._set_note(line)

	def finish(self, output: dict[str, Any] | None, *, error: bool = False) -> None:
		payload = output if isinstance(output, dict) else {}
		self.speak = str(payload.get("speak") or "").strip()
		self.display = str(payload.get("display") or self.speak).strip()
		self.awaiting_approval = bool(payload.get("awaiting_approval"))
		if error or payload.get("ok") is False:
			self.status = "errored"
			self.phase = "error"
			if not self.latest_note:
				self.latest_note = self.speak or "کار تمام نشد."
			return
		if self.awaiting_approval:
			self.status = "parked"
			self.phase = "awaiting_approval"
			self.latest_note = self.speak or "منتظر تأیید روی صفحه است."
			return
		self.status = "finished"
		self.phase = "done"
		if self.speak:
			self.latest_note = self.speak[:300]

	def peek_text(self) -> str:
		lines = [f"Agent status: {self.status}"]
		if self.task:
			lines.append(f"Task: {self.task}")
		if self.phase:
			lines.append(f"Step: {self.phase}")
		if self.latest_note:
			lines.append(f"Latest note: {self.latest_note}")
		if self.status == "finished" and self.speak:
			lines.append(f"Last result: {self.speak}")
		if self.status == "idle" and not self.task:
			lines.append("No job is running.")
		return "\n".join(lines)

	def peek_payload(self) -> dict[str, Any]:
		return {"result": self.peek_text()}

	def _set_note(self, note: str) -> None:
		text = note.strip()[:300]
		if not text or text == self.latest_note:
			return
		self.latest_note = text
		listener = self._note_listener
		if listener is None:
			return
		result = listener(text)
		if hasattr(result, "__await__"):
			try:
				import asyncio

				loop = asyncio.get_running_loop()
				loop.create_task(result)  # type: ignore[arg-type]
			except RuntimeError:
				return
