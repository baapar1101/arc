"""Shared locale helpers for PDF/Excel exports."""
from __future__ import annotations

import re
from typing import Any

from app.core.i18n import ARABIC_SCRIPT_LOCALES, PERSIAN_FAMILY_LOCALES, Translator, get_translator


def resolve_export_locale(locale: str | None = None, is_fa: bool = False) -> str:
    from app.core.i18n import DEFAULT_LOCALE, canonical_locale

    if locale:
        return canonical_locale(locale) or locale
    return "fa" if is_fa else DEFAULT_LOCALE


def export_translator(locale: str | None = None, is_fa: bool = False) -> tuple[str, Translator]:
    loc = resolve_export_locale(locale, is_fa)
    return loc, get_translator(loc)


def is_arabic_script(locale: str) -> bool:
    return locale in ARABIC_SCRIPT_LOCALES


def listcol_msgid(en: str) -> str:
    body = re.sub(r"[^A-Za-z0-9]+", "_", en or "").strip("_").upper() or "LABEL"
    return "LISTCOL_" + body


def column_label(tr: Translator, col: Any) -> str:
    en = getattr(col, "label_en", "") or ""
    return tr.t(listcol_msgid(en), default=en)


def statement_line_label(line: dict, locale: str) -> str:
    if locale in PERSIAN_FAMILY_LOCALES:
        return str(line.get("label_fa") or line.get("label_en") or "")
    return str(line.get("label_en") or line.get("label_fa") or "")


def pair_label(tr: Translator, en: str) -> str:
    return tr.t(listcol_msgid(en), default=en)
