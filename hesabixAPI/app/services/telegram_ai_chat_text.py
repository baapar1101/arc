"""کمک‌کننده‌های متن تلگرام بدون وابستگی به AIService."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.i18n import Translator, apply_format, canonical_locale, get_translator

TELEGRAM_MESSAGE_LIMIT = 3500
TELEGRAM_CALLBACK_DATA_LIMIT = 64
TELEGRAM_NEW_CHAT_TITLE_TOKEN = "گفت‌وگوی جدید"
TELEGRAM_LEGACY_CHAT_TITLE_TOKEN = "جلسه چت جدید"
TELEGRAM_APPROVE_PREFIX = "ai:approve:"
TELEGRAM_REJECT_PREFIX = "ai:reject:"
MESSENGER_MESSAGE_LIMIT = TELEGRAM_MESSAGE_LIMIT
MESSENGER_CALLBACK_DATA_LIMIT = TELEGRAM_CALLBACK_DATA_LIMIT


def telegram_locale_from(obj: dict | None, user: Any = None, preferred: str | None = None) -> str:
    from app.services.messenger_bot_ux import messenger_fallback_locale

    stored = preferred if preferred is not None else (
        getattr(user, "messenger_locale", None) if user is not None else None
    )
    loc = canonical_locale(stored)
    if loc:
        return loc
    from_user = (obj or {}).get("from") or {}
    return messenger_fallback_locale(from_user.get("language_code"))


messenger_locale_from = telegram_locale_from


def tg_t(tr: Translator, key: str, default: str, **kwargs: Any) -> str:
    msg = tr.t(key, default=default)
    return apply_format(msg, **kwargs) if kwargs else msg


def telegram_approval_hint(tr: Optional[Translator] = None) -> str:
    tr = tr or get_translator("en")
    return tr.t(
        "TG_APPROVAL_HINT",
        default="\n\nUse the buttons below to approve or reject this operation.",
    )


def split_telegram_text(text: str, limit: int = TELEGRAM_MESSAGE_LIMIT) -> List[str]:
    """صفحه‌بندی پاسخ بلند تلگرام بدون برش وسط کلمه در حد امکان."""
    body = (text or "").strip()
    if not body:
        return [""]
    if len(body) <= limit:
        return [body]
    chunks: List[str] = []
    rest = body
    while rest:
        if len(rest) <= limit:
            chunks.append(rest)
            break
        cut = rest.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind(" ", 0, limit)
        if cut < limit // 3:
            cut = limit
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    return chunks or [body[:limit]]


def telegram_approval_inline_rows(
    ops: List[Dict[str, Any]],
    *,
    max_ops: int = 3,
    tr: Optional[Translator] = None,
) -> List[List[Dict[str, str]]]:
    """دکمه‌های تأیید/رد با callback_data زیر سقف ۶۴ بایت تلگرام."""
    tr = tr or get_translator("en")
    rows: List[List[Dict[str, str]]] = []
    for op in ops[: max(0, max_ops)]:
        aid = str(op.get("approval_id") or "").strip()
        if not aid:
            continue
        approve_data = f"{TELEGRAM_APPROVE_PREFIX}{aid}"
        reject_data = f"{TELEGRAM_REJECT_PREFIX}{aid}"
        if (
            len(approve_data.encode("utf-8")) > TELEGRAM_CALLBACK_DATA_LIMIT
            or len(reject_data.encode("utf-8")) > TELEGRAM_CALLBACK_DATA_LIMIT
        ):
            continue
        fallback = tr.t("TG_OPERATION", default="Operation")
        label = str(op.get("label") or op.get("function") or fallback).strip()
        if len(label) > 18:
            label = label[:17] + "…"
        rows.append(
            [
                {
                    "text": tg_t(tr, "TG_APPROVE_LABEL", "✅ Approve {label}", label=label),
                    "callback_data": approve_data,
                },
                {"text": tr.t("TG_REJECT", default="❌ Reject"), "callback_data": reject_data},
            ]
        )
    return rows


split_messenger_text = split_telegram_text
messenger_approval_inline_rows = telegram_approval_inline_rows
messenger_approval_hint = telegram_approval_hint
