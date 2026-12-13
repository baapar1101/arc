"""پیشنهاد ارسال نتیجهٔ طولانی و به خاطر سپردن تأیید کاربر.

کارگرهای uvicorn جدا هستند، پس پیشنهاد باز در Redis می‌ماند.
اگر Redis نباشد فقط همان فرایند آن را دارد.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

HANDOFF_TTL_SEC = 30 * 60
CHANNELS = ("telegram", "bale", "email")
CHANNEL_LABELS = {
	"telegram": "تلگرام",
	"bale": "بله",
	"email": "ایمیل",
}

_DECLINE = re.compile(
	r"^(?:نه|نخیر|نمی‌?خوام|نمیخوام|لازم نیست|نفرست|نفرستید)(?:\s|$)"
)
_YES = re.compile(r"^(?:آره|اره|باشه|حتما|بفرست|بفرستید)(?:\s|$|[.،!])")
_TELEGRAM = re.compile(r"تلگرام|telegram", re.IGNORECASE)
_EMAIL = re.compile(r"ایمیل|email|(?<!\S)میل(?!\S)", re.IGNORECASE)
_BALE = re.compile(
	r"پیام‌?رسان\s*بله|به\s*بله|روی\s*بله|از\s*طریق\s*بله|\bbale\b",
	re.IGNORECASE,
)

_memory: dict[int, dict[str, Any]] = {}


def linked_channels(user) -> list[str]:
	if user is None:
		return []
	found: list[str] = []
	if getattr(user, "telegram_chat_id", None):
		found.append("telegram")
	if getattr(user, "bale_chat_id", None):
		found.append("bale")
	email = str(getattr(user, "email", None) or "").strip()
	if "@" in email:
		found.append("email")
	return found


def offer_sentence(linked: list[str]) -> str:
	names = [CHANNEL_LABELS[name] for name in linked if name in CHANNEL_LABELS]
	if not names:
		return ""
	joined = " یا ".join(names)
	return (
		f"این نتیجه طولانی است. می‌خواهی کاملش را به {joined} بفرستم؟ "
		"اسم کانال را بگو. بعد از تأیید می‌توانی پنجره را ببندی."
	)


def parse_channel_choice(text: str, linked: list[str]) -> str | None:
	"""یک کانال، decline، یا None اگر جمله جواب پیشنهاد نیست.

	«بله» تنها هم تأیید است و هم نام پیام‌رسان؛ آن را کانال حساب نمی‌کنیم.
	«آره» فقط وقتی یک کانال وصل باشد کافی است.
	"""
	raw = (text or "").strip()
	if not raw:
		return None
	if _DECLINE.match(raw) and len(raw) <= 40:
		return "decline"
	allowed = [name for name in linked if name in CHANNELS]
	picked: list[str] = []
	if _TELEGRAM.search(raw) and "telegram" in allowed:
		picked.append("telegram")
	if _EMAIL.search(raw) and "email" in allowed:
		picked.append("email")
	if _BALE.search(raw) and "bale" in allowed:
		picked.append("bale")
	if len(picked) == 1:
		return picked[0]
	if len(picked) > 1:
		return None
	if _YES.match(raw) and len(allowed) == 1:
		return allowed[0]
	return None


def save_handoff(session_id: int, payload: dict[str, Any]) -> None:
	body = json.dumps(payload, ensure_ascii=False)
	client = _redis()
	if client is not None:
		try:
			client.setex(_key(session_id), HANDOFF_TTL_SEC, body)
			return
		except Exception:
			logger.warning("voice_handoff_redis_save_failed", exc_info=True)
	_memory[int(session_id)] = payload


def load_handoff(session_id: int) -> dict[str, Any] | None:
	client = _redis()
	if client is not None:
		try:
			raw = client.get(_key(session_id))
			if not raw:
				return None
			parsed = json.loads(raw)
			return parsed if isinstance(parsed, dict) else None
		except Exception:
			logger.warning("voice_handoff_redis_load_failed", exc_info=True)
	stored = _memory.get(int(session_id))
	return dict(stored) if stored else None


def clear_handoff(session_id: int) -> None:
	_memory.pop(int(session_id), None)
	client = _redis()
	if client is None:
		return
	try:
		client.delete(_key(session_id))
	except Exception:
		logger.warning("voice_handoff_redis_clear_failed", exc_info=True)


def _key(session_id: int) -> str:
	return f"voice_handoff:{int(session_id)}"


def _redis():
	from app.core.cache import get_redis_client

	return get_redis_client()
