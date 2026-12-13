from __future__ import annotations

import json
from typing import Any, Dict, Optional
from urllib import request

import httpx
import structlog

from app.core.settings import get_settings

logger = structlog.get_logger()

BALE_API_BASE = "https://tapi.bale.ai"


def bale_reply_markup(reply_markup: Dict[str, Any] | None) -> Dict[str, Any] | None:
	"""کیبورد را به فیلدهایی که API بله واقعاً می‌پذیرد محدود می‌کند.

	ReplyKeyboardMarkup بله فقط ``keyboard`` دارد؛ ``resize_keyboard`` و
	``is_persistent`` (مخصوص تلگرام) باعث می‌شود نوار دکمه‌ها اصلاً نیاید.
	دکمهٔ متنی ساده را رشته می‌فرستیم، همان شکلی که مستند بله اجازه داده.
	"""
	if not reply_markup:
		return None
	if "keyboard" in reply_markup:
		rows: list[list[str]] = []
		for row in reply_markup.get("keyboard") or []:
			if not isinstance(row, list):
				continue
			labels: list[str] = []
			for button in row:
				if isinstance(button, str):
					label = button.strip()
				elif isinstance(button, dict):
					label = str(button.get("text") or "").strip()
				else:
					continue
				if label:
					labels.append(label)
			if labels:
				rows.append(labels)
		return {"keyboard": rows} if rows else None
	if "inline_keyboard" in reply_markup:
		rows = []
		for row in reply_markup.get("inline_keyboard") or []:
			if not isinstance(row, list):
				continue
			cleaned = []
			for button in row:
				if not isinstance(button, dict):
					continue
				text = str(button.get("text") or "").strip()
				if not text:
					continue
				item: Dict[str, Any] = {"text": text}
				callback = button.get("callback_data")
				url = button.get("url")
				if callback:
					item["callback_data"] = str(callback)
				elif url:
					item["url"] = str(url)
				cleaned.append(item)
			if cleaned:
				rows.append(cleaned)
		return {"inline_keyboard": rows} if rows else None
	if reply_markup.get("remove_keyboard"):
		return {"remove_keyboard": True}
	return None


class BaleProvider:
	# بله یک فهرست فرمان برای همهٔ کاربران دارد؛ language_code را نمی‌پذیرد.
	command_menu_is_global = True

	def __init__(self, *, bot_token: str | None = None) -> None:
		self._env_settings = get_settings()
		self.bot_token = bot_token or getattr(self._env_settings, "bale_bot_token", None)

	def is_configured(self) -> bool:
		return bool(self.bot_token)

	def send_text(
		self,
		chat_id: int,
		text: str,
		parse_mode: str | None = None,
		reply_markup: Dict[str, Any] | None = None,
	) -> bool:
		"""ارسال پیام متنی به چت بله. API مشابه تلگرام؛ reply_markup اختیاری است."""
		if not self.is_configured():
			return False
		token = self.bot_token
		assert token
		url = f"{BALE_API_BASE}/bot{token}/sendMessage"
		data: Dict[str, Any] = {
			"chat_id": chat_id,
			"text": text,
		}
		if parse_mode:
			data["parse_mode"] = parse_mode
		markup = bale_reply_markup(reply_markup)
		if markup:
			data["reply_markup"] = markup
		body = json.dumps(data, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with request.urlopen(req, timeout=10) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				ok = j.get("ok") is True
				if not ok:
					logger.warning("bale_send_failed", chat_id=chat_id, response=j)
				return ok
		except Exception as exc:
			logger.error(
				"bale_send_exception",
				chat_id=chat_id,
				exception_type=type(exc).__name__,
				exception_message=str(exc),
			)
			return False

	def send_chat_action(self, chat_id: int, action: str = "typing") -> bool:
		"""وضعیت «در حال نوشتن»؛ API بله مشابه تلگرام است."""
		if not self.is_configured():
			return False
		token = self.bot_token
		assert token
		url = f"{BALE_API_BASE}/bot{token}/sendChatAction"
		body = json.dumps(
			{"chat_id": chat_id, "action": action},
			ensure_ascii=False,
		).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with request.urlopen(req, timeout=5) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				return bool(json.loads(raw).get("ok"))
		except Exception:
			return False

	def answer_callback_query(
		self,
		callback_query_id: str,
		text: str | None = None,
		show_alert: bool = False,
	) -> bool:
		"""پاسخ به callback دکمهٔ اینلاین (الزامی پس از کلیک طبق مستندات بله)."""
		if not self.is_configured() or not callback_query_id:
			return False
		token = self.bot_token
		assert token
		url = f"{BALE_API_BASE}/bot{token}/answerCallbackQuery"
		payload: Dict[str, Any] = {"callback_query_id": str(callback_query_id)}
		if text:
			payload["text"] = str(text)[:200]
		if show_alert:
			payload["show_alert"] = True
		body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with request.urlopen(req, timeout=10) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				return j.get("ok") is True
		except Exception as exc:
			logger.error(
				"bale_answer_callback_exception",
				exception_type=type(exc).__name__,
				exception_message=str(exc),
			)
			return False

	def send_document(
		self,
		chat_id: int,
		file_bytes: bytes,
		filename: str,
		caption: str | None = None,
	) -> bool:
		"""
		ارسال فایل (مستند) به چت؛ API مشابه تلگرام: sendDocument
		https://docs.bale.ai/ — multipart/form-data
		"""
		if not self.is_configured():
			return False
		token = self.bot_token
		assert token
		url = f"{BALE_API_BASE}/bot{token}/sendDocument"
		data: Dict[str, Any] = {"chat_id": str(int(chat_id))}
		if caption is not None and str(caption).strip():
			data["caption"] = str(caption).strip()[:1024]
		files = {
			"document": (filename or "file.bin", file_bytes, "application/octet-stream"),
		}
		try:
			with httpx.Client(timeout=120.0) as client:
				resp = client.post(url, data=data, files=files)
			if resp.status_code != 200:
				logger.warning(
					"bale_send_document_http",
					status=resp.status_code,
					body=resp.text[:500],
				)
				return False
			try:
				j = resp.json()
			except Exception:
				return False
			ok = j.get("ok") is True
			if not ok:
				logger.warning("bale_send_document_failed", response=j)
			return ok
		except Exception as exc:
			logger.error(
				"bale_send_document_exception",
				chat_id=chat_id,
				exception_type=type(exc).__name__,
				exception_message=str(exc),
			)
			return False

	def set_webhook(self, *, url: str, drop_pending_updates: bool = False) -> tuple[bool, str | None]:
		"""
		ثبت وب‌هوک ربات در بله. طبق مستندات: https://docs.bale.ai/
		پورت‌های مجاز: 443، 88
		"""
		if not self.is_configured():
			logger.warning("bale_set_webhook_failed", reason="bot_not_configured")
			return False, "bot_not_configured"

		token = self.bot_token
		assert token
		api_url = f"{BALE_API_BASE}/bot{token}/setWebhook"
		payload: Dict[str, Any] = {"url": url}
		if drop_pending_updates:
			payload["drop_pending_updates"] = True

		body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
		req = request.Request(api_url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with request.urlopen(req, timeout=10) as resp:
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				ok = j.get("ok") is True
				description = j.get("description")
				if ok:
					logger.info("bale_set_webhook_success", webhook_url=url)
				else:
					logger.warning("bale_set_webhook_failed", webhook_url=url, response=j)
				return ok, description
		except Exception as exc:
			logger.error(
				"bale_set_webhook_exception",
				webhook_url=url,
				exception_type=type(exc).__name__,
				exception_message=str(exc),
			)
			return False, str(exc)

	def set_my_commands(
		self,
		commands: list[dict[str, str]],
		language_code: str | None = None,
		scope: dict[str, Any] | None = None,
	) -> bool:
		"""ثبت دستورات منوی /. بله scope و language_code تلگرام را ندارد."""
		del language_code, scope
		if not self.is_configured():
			return False
		token = self.bot_token
		assert token
		url = f"{BALE_API_BASE}/bot{token}/setMyCommands"
		payload: Dict[str, Any] = {"commands": commands}
		body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with request.urlopen(req, timeout=10) as resp:
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				ok = bool(j.get("ok"))
				if not ok:
					logger.warning("bale_set_my_commands_failed", response=j)
				return ok
		except Exception as exc:
			logger.error("bale_set_my_commands_exception", error=str(exc))
			return False

	def get_file(self, file_id: str) -> Dict[str, Any]:
		if not self.is_configured():
			return {}
		token = self.bot_token
		assert token
		url = f"{BALE_API_BASE}/bot{token}/getFile"
		body = json.dumps({"file_id": str(file_id)}, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with request.urlopen(req, timeout=15) as resp:
				j = json.loads(resp.read().decode("utf-8"))
			if j.get("ok") is not True:
				logger.warning("bale_get_file_failed", response=j)
				return {}
			result = j.get("result") or {}
			return result if isinstance(result, dict) else {}
		except Exception as exc:
			logger.error("bale_get_file_exception", error=str(exc))
			return {}

	def _download_url(self, file_path: str) -> str | None:
		raw = str(file_path or "").strip()
		if not raw or ".." in raw:
			return None
		if raw.startswith("https://") or raw.startswith("http://"):
			return raw
		token = self.bot_token
		assert token
		return f"{BALE_API_BASE}/file/bot{token}/{raw.lstrip('/')}"

	def download_file(self, file_path: str) -> bytes:
		if not self.is_configured():
			return b""
		url = self._download_url(file_path)
		if not url:
			return b""
		try:
			with httpx.Client(timeout=30.0, follow_redirects=True) as client:
				resp = client.get(url)
			if resp.status_code != 200:
				logger.warning("bale_download_file_http", status=resp.status_code, host=str(resp.url.host if resp.url else ""))
				return b""
			return resp.content or b""
		except Exception as exc:
			logger.error("bale_download_file_exception", error=str(exc))
			return b""
