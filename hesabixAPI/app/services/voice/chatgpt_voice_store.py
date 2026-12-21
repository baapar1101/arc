"""نشست ChatGPT برای صدای Realtime. کوکی خام به کلاینت برنمی‌گردد."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.services.ai.encryption import decrypt_api_key, encrypt_api_key
from app.services.system_settings_service import _get_setting, _upsert_setting_string
from adapters.db.models.system_setting import SystemSetting

COOKIE_KEY = "voice_chatgpt_cookie"
ACCESS_KEY = "voice_chatgpt_access_token"
META_KEY = "voice_chatgpt_meta"


def chatgpt_cookie_configured(db: Session) -> bool:
	return bool(load_chatgpt_cookie(db) or load_chatgpt_access_token(db))


def _load_secret(db: Session, key: str) -> str:
	row = _get_setting(db, key)
	raw = ""
	if row is not None:
		raw = (row.value_json or row.value_string or "").strip()
	if not raw:
		return ""
	plain = decrypt_api_key(raw)
	return (plain or "").strip()


def _save_secret(db: Session, key: str, plain: str) -> None:
	"""توکن رمزشده از سقف ۲۵۵ نویسه‌ای value_string بلندتر است، پس در value_json می‌نشیند."""
	stored = encrypt_api_key(plain) if plain else ""
	row = _get_setting(db, key)
	if row is None:
		row = SystemSetting(key=key)
		db.add(row)
	row.value_string = None
	row.value_json = stored or None
	db.flush()


def load_chatgpt_cookie(db: Session) -> str:
	return _load_secret(db, COOKIE_KEY)


def load_chatgpt_access_token(db: Session) -> str:
	return _load_secret(db, ACCESS_KEY)


def load_chatgpt_meta(db: Session) -> dict[str, Any]:
	row = _get_setting(db, META_KEY)
	raw = (row.value_string or "").strip() if row and row.value_string else ""
	if not raw:
		return {}
	try:
		data = json.loads(raw)
	except json.JSONDecodeError:
		return {}
	return data if isinstance(data, dict) else {}


def save_chatgpt_cookie(db: Session, cookie: str, meta: dict[str, Any] | None = None) -> None:
	plain = (cookie or "").strip()
	if not plain:
		clear_chatgpt_session(db)
		return
	_save_secret(db, COOKIE_KEY, plain)
	if meta is not None:
		_upsert_setting_string(db, META_KEY, json.dumps(meta, ensure_ascii=False))


def save_chatgpt_access_token(db: Session, token: str, meta: dict[str, Any] | None = None) -> None:
	plain = (token or "").strip()
	if not plain:
		_save_secret(db, ACCESS_KEY, "")
		return
	_save_secret(db, ACCESS_KEY, plain)
	if meta is not None:
		_upsert_setting_string(db, META_KEY, json.dumps(meta, ensure_ascii=False))


def save_chatgpt_meta(db: Session, meta: dict[str, Any]) -> None:
	_upsert_setting_string(db, META_KEY, json.dumps(meta, ensure_ascii=False))


def clear_chatgpt_session(db: Session) -> None:
	_save_secret(db, COOKIE_KEY, "")
	_save_secret(db, ACCESS_KEY, "")
	_upsert_setting_string(db, META_KEY, "{}")


def public_chatgpt_status(db: Session) -> dict[str, Any]:
	meta = load_chatgpt_meta(db)
	email = str(meta.get("email") or "")
	masked = ""
	if "@" in email:
		name, _, domain = email.partition("@")
		masked = (name[:2] + "…@" + domain) if name else email
	return {
		"configured": chatgpt_cookie_configured(db),
		"ok": bool(meta.get("ok")),
		"plan_type": meta.get("plan_type"),
		"email": masked or None,
		"error": meta.get("error"),
	}
