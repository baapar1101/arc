"""Locale helpers for operator messenger flows (Telegram/Bale)."""
from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Any

from app.core.i18n import DEFAULT_LOCALE, Translator, get_translator
from app.services.telegram_ai_chat_text import telegram_locale_from, tg_t

_crm_tr: ContextVar[Translator] = ContextVar("crm_operator_tr")


def bind_messenger_locale(raw_message: dict | None) -> Token:
    loc = telegram_locale_from(raw_message) if raw_message else DEFAULT_LOCALE
    return _crm_tr.set(get_translator(loc))


def reset_messenger_locale(token: Token) -> None:
    _crm_tr.reset(token)


def messenger_tr() -> Translator:
    try:
        return _crm_tr.get()
    except LookupError:
        return get_translator(DEFAULT_LOCALE)


def t(key: str, default: str, **kwargs: Any) -> str:
    return tg_t(messenger_tr(), key, default, **kwargs)
