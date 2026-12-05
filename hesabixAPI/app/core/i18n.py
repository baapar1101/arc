from __future__ import annotations

from typing import Any, Callable

from fastapi import Request
from .i18n_catalog import get_gettext_translation


SUPPORTED_LOCALES: tuple[str, ...] = (
	"fa",
	"fa-AF",
	"ps",
	"ar",
	"tr",
	"ckb",
	"en",
)
DEFAULT_LOCALE: str = "en"
PERSIAN_FAMILY_LOCALES: frozenset[str] = frozenset({"fa", "fa-AF"})
ARABIC_SCRIPT_LOCALES: frozenset[str] = frozenset({"fa", "fa-AF", "ps", "ar", "ckb"})

_CANONICAL_ALIASES: dict[str, str] = {
	"fa": "fa",
	"fa-ir": "fa",
	"fa-af": "fa-AF",
	"prs": "fa-AF",
	"ps": "ps",
	"ps-af": "ps",
	"ar": "ar",
	"tr": "tr",
	"tr-tr": "tr",
	"ckb": "ckb",
	"ckb-iq": "ckb",
	"ckb-ir": "ckb",
	"ku": "ckb",
	"en": "en",
	"en-us": "en",
	"en-gb": "en",
}


def catalog_language(locale: str) -> str:
	"""پوشهٔ gettext از خط تیره به‌جای زیرخط استفاده می‌کند (fa-AF → fa_AF)."""
	return (locale or DEFAULT_LOCALE).replace("-", "_")


def canonical_locale(tag: str | None) -> str | None:
	if not tag:
		return None
	raw = tag.strip().lower().replace("_", "-")
	if not raw:
		return None
	if raw in _CANONICAL_ALIASES:
		return _CANONICAL_ALIASES[raw]
	base = raw.split("-")[0]
	return _CANONICAL_ALIASES.get(base)


def apply_format(template: str, **kwargs: Any) -> str:
	"""
	جایگزینی متغیرها در رشتهٔ ترجمه‌شده. ابتدا str.format؛ در خطا (مثلاً براکت اضافی در متن)
	یا ناسازگاری placeholder، با replace برای هر کلید.
	"""
	if not kwargs:
		return template
	try:
		return template.format(**kwargs)
	except (KeyError, ValueError, IndexError):
		out = template
		for k, v in kwargs.items():
			out = out.replace("{" + k + "}", str(v))
		return out


def negotiate_locale(accept_language: str | None) -> str:
	if not accept_language:
		return DEFAULT_LOCALE
	parts = [p.strip() for p in accept_language.split(",") if p.strip()]
	for part in parts:
		lang = part.split(";")[0].strip()
		canonical = canonical_locale(lang)
		if canonical in SUPPORTED_LOCALES:
			return canonical
	return DEFAULT_LOCALE


class Translator:
	def __init__(self, locale: str) -> None:
		canonical = canonical_locale(locale) or DEFAULT_LOCALE
		self.locale = canonical if canonical in SUPPORTED_LOCALES else DEFAULT_LOCALE
		self._gt = get_gettext_translation(catalog_language(self.locale))

	def t(self, key: str, default: str | None = None) -> str:
		"""Translate a key using gettext. Falls back to default or key if not found."""
		try:
			if self._gt is not None:
				msg = self._gt.gettext(key)
				if msg and msg != key:
					return msg
		except Exception:
			pass
		return default or key

	def __call__(self, key: str, default: str | None = None) -> str:
		return self.t(key, default=default)


async def locale_dependency(request: Request) -> Translator:
	lang = negotiate_locale(request.headers.get("Accept-Language"))
	return Translator(lang)


def get_request_translator(request: Request) -> Translator:
	"""همان مترجمی که میدلور و get_current_user روی request.state گذاشته‌اند (با fallback منطقی)."""
	t = getattr(request.state, "translator", None)
	if t is not None:
		return t
	lang = negotiate_locale(request.headers.get("Accept-Language"))
	return Translator(lang)


def get_translator(locale: str = DEFAULT_LOCALE) -> Translator:
	"""Get translator for the given locale"""
	return Translator(locale)


def gettext(key: str, locale: str = DEFAULT_LOCALE) -> str:
	"""Get translation for a key using gettext"""
	translator = get_translator(locale)
	return translator.t(key)
