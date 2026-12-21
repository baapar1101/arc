from __future__ import annotations

import json
import re
from typing import Iterable

from adapters.db.models.email_config import EmailConfig
from app.services.support.support_mail_parse import DEFAULT_SKIP_LOCALPARTS

_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_MD_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>", re.IGNORECASE)

ASSISTANT_FOOTER = (
    "\n\n—\n"
    "این پاسخ اولیهٔ دستیار پشتیبانی حسابیکس است. "
    "برای صحبت با پشتیبان انسان بنویسید: پشتیبان انسانی."
)
CALLBACK_PHRASES = (
    "با من تماس",
    "تماس بگیرید",
    "تماس کنین",
    "زنگ بزن",
    "زنگ بزنید",
    "call me",
    "please call",
    "give me a call",
)


def user_requests_callback(text: str) -> bool:
    folded = (text or "").strip().lower()
    if not folded:
        return False
    return any(phrase in folded for phrase in CALLBACK_PHRASES)


def append_assistant_footer(body: str) -> str:
    text = (body or "").rstrip()
    if "پشتیبان انسانی" in text:
        return text
    return text + ASSISTANT_FOOTER


def ticket_user_notify_channels(ticket) -> list[str]:
    channels = ["inapp", "telegram", "sms"]
    if not getattr(ticket, "email_thread_id", None):
        channels.insert(1, "email")
    return channels


def parse_csv_or_json(raw: str | None, fallback: Iterable[str] = ()) -> list[str]:
    text = (raw or "").strip()
    if not text:
        return [str(item) for item in fallback]
    if text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [str(item).strip() for item in data if str(item).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


def skip_localparts_for(config: EmailConfig) -> list[str]:
    return parse_csv_or_json(config.skip_localparts, DEFAULT_SKIP_LOCALPARTS)


def skip_addresses_for(config: EmailConfig) -> list[str]:
    return [item.lower() for item in parse_csv_or_json(config.skip_addresses)]


def is_support_mailbox(config: EmailConfig) -> bool:
    return (
        str(getattr(config, "purpose", "") or "").strip().lower() == "support"
        and bool(getattr(config, "support_enabled", False))
        and bool(getattr(config, "imap_host", None))
    )


def neutralize_inbound_markdown(text: str | None) -> str:
    """Turn markdown links in inbound mail into plain text so ticket bubbles cannot phish."""
    value = text or ""
    value = _MD_IMAGE.sub(lambda m: f"{m.group(1)} ({m.group(2)})".strip(), value)
    value = _MD_LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", value)
    value = _MD_AUTOLINK.sub(r"\1", value)
    return value.replace("](", "] (")


AI_SKIP_MARKER = "[[HESABIX_SKIP:spam]]"
_AI_SKIP_RE = re.compile(r"\[\[HESABIX_SKIP:([a-z]{3,12})\]\]", re.IGNORECASE)
_URL_RE = re.compile(r"https?://", re.IGNORECASE)
_SPAM_PHRASES = (
    "تخفیف ویژه",
    "فقط امروز",
    "فرصت طلایی",
    "قرعه‌کشی",
    "برنده شوید",
    "کلیک کنید",
    "unsubscribe",
    "click here",
    "limited time offer",
    "you have won",
    "congratulations you won",
    "crypto investment",
    "work from home",
    "make money fast",
    "viagra",
    "casino bonus",
)


def heuristic_spam_reason(subject: str | None, body: str | None) -> str | None:
    """Cheap local check. Returns a reason or None. Does not call an LLM."""
    text = f"{subject or ''}\n{body or ''}"
    folded = text.lower()
    score = 0
    ads = False
    for phrase in _SPAM_PHRASES:
        if phrase.lower() in folded:
            score += 25
            ads = True
    urls = _URL_RE.findall(text)
    if len(urls) >= 4:
        score += 30
    elif len(urls) >= 2:
        score += 15
    if text.count("!") >= 5:
        score += 10
    words = [part for part in re.split(r"\s+", text) if part]
    if words and len(urls) / max(len(words), 1) > 0.12:
        score += 20
    if score >= 70:
        return "ads" if ads else "spam"
    return None


def auto_reply_skip_reason(text: str | None) -> str | None:
    match = _AI_SKIP_RE.search(text or "")
    if not match:
        return None
    kind = match.group(1).strip().lower()
    if kind in {"spam", "ads", "abuse", "phish"}:
        return kind
    return "spam"


def ai_skip_system_instruction() -> str:
    return (
        "اگر پیام تبلیغات، اسپم، فیشینگ، یا نامرتبط با پشتیبانی محصول است "
        f"فقط دقیقاً این را بنویس و هیچ متن دیگری ننویس: {AI_SKIP_MARKER}"
    )
