"""متن قابل‌گفتن تماس صوتی: فقط جمع‌بندی، نه شرح ابزار و استدلال."""

from __future__ import annotations

import re
from dataclasses import dataclass

_SPEAK_LIMIT = 420
_OFFER_CHARS = 450

_SUMMARY_HEADING = re.compile(
	r"(?m)^(?:#{1,6}[ \t]*)?خلاصه(?:[ \t]+اجرایی)?[ \t]*$"
)
_NEXT_HEADING = re.compile(r"(?m)^#{1,6}[ \t]+\S")
_PROGRESS_END = re.compile(
	r"(می‌کنم|می‌گیرم|می‌گیریم|فراخوانی می‌کنم|پیدا می‌کنم|بررسی می‌کنم|برسی می‌کنم)\s*[.۔]?\s*$"
)
_TOOLISH = re.compile(r"`[A-Za-z_]{3,}`|اسکیمای|پارامتر صحیح")
_MARKDOWN = re.compile(r"[*_`#]+")
_TABLE_LINE = re.compile(r"(?m)^[ \t]*\|.+\|[ \t]*$")
_TABLE_NOTE = "نتیجه را به صورت جدول روی صفحه گذاشتم."


@dataclass(frozen=True)
class VoiceUtterance:
	display: str
	speak: str
	offer_delivery: bool = False


def voice_utterance(raw: str) -> VoiceUtterance:
	text = (raw or "").strip()
	if not text:
		return VoiceUtterance(display="", speak="")
	section = _summary_section(text)
	if section:
		body = section
	else:
		body = _without_leading_progress(text)
	display = body.strip() or text
	had_table = _has_table(display)
	spoken_source = _without_tables(display) if had_table else display
	speak = _short_spoken(_plain(spoken_source))
	if had_table and not speak:
		speak = _TABLE_NOTE
	offer = had_table or len(speak) > _OFFER_CHARS
	if len(speak) > _SPEAK_LIMIT:
		speak = speak[:_SPEAK_LIMIT].rstrip() + "…"
		offer = True
	return VoiceUtterance(display=display, speak=speak, offer_delivery=offer)


def _summary_section(text: str) -> str:
	match = _SUMMARY_HEADING.search(text)
	if not match:
		return ""
	rest = text[match.end() :].lstrip("\n")
	nxt = _NEXT_HEADING.search(rest)
	section = rest[: nxt.start()] if nxt else rest
	return section.strip()


def _without_leading_progress(text: str) -> str:
	blocks = re.split(r"\n\s*\n", text.strip())
	kept: list[str] = []
	skipping = True
	for block in blocks:
		if skipping and _is_progress(block):
			continue
		skipping = False
		kept.append(block)
	if not kept:
		return text.strip()
	return "\n\n".join(kept).strip()


def _is_progress(block: str) -> bool:
	line = " ".join(block.split())
	if not line:
		return True
	if _TOOLISH.search(line):
		return True
	return bool(_PROGRESS_END.search(line)) and len(line) < 320


def _has_table(text: str) -> bool:
	if "```table" in text.lower():
		return True
	return bool(_TABLE_LINE.search(text))


def _without_tables(text: str) -> str:
	def _fence(match: re.Match[str]) -> str:
		return "" if "|" in match.group(0) else match.group(0)

	cleaned = re.sub(r"```.*?```", _fence, text, flags=re.DOTALL)
	kept = [line for line in cleaned.splitlines() if not _TABLE_LINE.match(line)]
	return "\n".join(kept).strip()


def _short_spoken(text: str) -> str:
	parts = [part.strip() for part in re.split(r"(?<=[.۔!?؟])\s+", text) if part.strip()]
	if len(parts) <= 2:
		return text
	return " ".join(parts[:2])


def _plain(text: str) -> str:
	cleaned = _MARKDOWN.sub("", text)
	cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
	cleaned = re.sub(r"\n{2,}", "\n", cleaned)
	return cleaned.strip()
