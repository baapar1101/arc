from __future__ import annotations

import json
from typing import Any, Dict, Optional
from urllib import request, parse
import structlog

from app.core.settings import get_settings

logger = structlog.get_logger()

# مسیر خروجی Bot API. وب‌هوک ورودی جداست: Xray محلی فقط خروجی است.
TELEGRAM_OUTBOUND_INTERMEDIARY = "intermediary"
TELEGRAM_OUTBOUND_LOCAL_PROXY = "local_proxy"
TELEGRAM_OUTBOUND_DIRECT = "direct"
TELEGRAM_OUTBOUND_MODES = frozenset({
	TELEGRAM_OUTBOUND_INTERMEDIARY,
	TELEGRAM_OUTBOUND_LOCAL_PROXY,
	TELEGRAM_OUTBOUND_DIRECT,
})
DEFAULT_TELEGRAM_LOCAL_PROXY = "http://127.0.0.1:10809"


def resolve_telegram_outbound_mode(proxy_config: Dict[str, Any] | None) -> str:
	"""حالت صریح بر پرچم قدیمی enabled اولویت دارد."""
	cfg = proxy_config or {}
	mode = str(cfg.get("mode") or "").strip().lower()
	if mode in TELEGRAM_OUTBOUND_MODES:
		return mode
	if cfg.get("enabled") and str(cfg.get("base_url") or "").strip():
		return TELEGRAM_OUTBOUND_INTERMEDIARY
	return TELEGRAM_OUTBOUND_DIRECT


def webhook_uses_intermediary(proxy_config: Dict[str, Any] | None) -> bool:
	"""پیام ورودی تلگرام به سرور ایران نمی‌رسد. واسط و پروکسی محلی وب‌هوک را روی سرور واسط نگه می‌دارند."""
	cfg = proxy_config or {}
	if not str(cfg.get("base_url") or "").strip():
		return False
	return resolve_telegram_outbound_mode(cfg) in {
		TELEGRAM_OUTBOUND_INTERMEDIARY,
		TELEGRAM_OUTBOUND_LOCAL_PROXY,
	}


def normalize_local_proxy_url(value: str | None) -> str:
	raw = (value or "").strip() or DEFAULT_TELEGRAM_LOCAL_PROXY
	parsed = parse.urlparse(raw)
	if parsed.scheme not in {"http", "https"} or not parsed.hostname:
		raise ValueError("invalid local proxy url")
	return raw


class TelegramProvider:
	def __init__(self, *, bot_token: str | None = None, proxy_config: Dict[str, Any] | None = None) -> None:
		"""
		`bot_token` در صورت ارسال، جایگزین مقدار موجود در تنظیمات محیطی می‌شود.
		"""
		self._env_settings = get_settings()
		self.bot_token = bot_token or self._env_settings.telegram_bot_token
		self.proxy_config = proxy_config or {}

	def is_configured(self) -> bool:
		return bool(self.bot_token)

	def outbound_mode(self) -> str:
		return resolve_telegram_outbound_mode(self.proxy_config)

	def _proxy_enabled(self) -> bool:
		if self.outbound_mode() != TELEGRAM_OUTBOUND_INTERMEDIARY:
			return False
		return bool(str(self.proxy_config.get("base_url") or "").strip())

	def _local_proxy_url(self) -> str:
		try:
			return normalize_local_proxy_url(self.proxy_config.get("local_proxy_url"))
		except ValueError:
			return DEFAULT_TELEGRAM_LOCAL_PROXY

	def _local_proxy_map(self) -> Dict[str, str]:
		local_url = self._local_proxy_url()
		return {"http": local_url, "https": local_url}

	def _open_url(self, req, timeout: int, *, proxies: Dict[str, str] | None):
		opener = request.build_opener(request.ProxyHandler(proxies or {}))
		return opener.open(req, timeout=timeout)

	def _urlopen(self, req, timeout: int = 10):
		"""direct و سرور واسط پروکسی محیطی را نادیده می‌گیرند تا با حالت پروکسی محلی قاطی نشوند."""
		mode = self.outbound_mode()
		proxies: Dict[str, str] = {}
		if mode == TELEGRAM_OUTBOUND_LOCAL_PROXY:
			proxies = self._local_proxy_map()
		logger.info(
			"telegram_outbound_open",
			mode=mode,
			local_proxy=bool(proxies),
		)
		return self._open_url(req, timeout, proxies=proxies)

	def _read_http_bytes(
		self,
		req,
		timeout: int,
		*,
		proxies: Dict[str, str] | None,
		event: str,
	) -> bytes:
		try:
			with self._open_url(req, timeout, proxies=proxies) as resp:
				status = getattr(resp, "status", None)
				if status is None and hasattr(resp, "getcode"):
					status = resp.getcode()
				if status not in (None, 200):
					logger.error(event, status=status)
					return b""
				return resp.read() or b""
		except Exception as exc:
			logger.error(event, error=str(exc))
			return b""

	def _telegram_cdn_url(self, path: str) -> str:
		token = self.bot_token
		assert token
		return f"https://api.telegram.org/file/bot{token}/{path}"

	def _proxy_request(self, method: str, payload: Dict[str, Any]) -> tuple[bool, str | None]:
		if not self._proxy_enabled():
			logger.warning("telegram_proxy_request_failed", reason="proxy_not_configured", method=method)
			return False, "proxy_not_configured"
		
		base_url = str(self.proxy_config.get("base_url")).rstrip("/")
		url = f"{base_url}/telegram/send"
		body = json.dumps({"method": method, "payload": payload}, ensure_ascii=False).encode("utf-8")
		
		logger.info("telegram_proxy_request_start", 
			method=method,
			proxy_url=url,
			payload_keys=list(payload.keys()) if isinstance(payload, dict) else None,
			has_api_key=bool(self.proxy_config.get("api_key"))
		)
		
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		api_key = self.proxy_config.get("api_key")
		if api_key:
			req.add_header("X-Proxy-Key", str(api_key))
		
		try:
			with self._urlopen(req, timeout=10) as resp:
				raw = resp.read().decode("utf-8")
				http_code = resp.getcode()
				
				try:
					j = json.loads(raw)
				except json.JSONDecodeError:
					logger.error("telegram_proxy_request_invalid_json", 
						method=method,
						http_code=http_code,
						response_preview=raw[:200] if raw else None
					)
					return False, "invalid_proxy_response"
				
				ok = bool(j.get("ok"))
				description = j.get("description")
				if not ok and not description:
					description = j.get("error")
				
				if ok:
					logger.info("telegram_proxy_request_success", 
						method=method,
						http_code=http_code,
						description=description
					)
				else:
					logger.error("telegram_proxy_request_failed", 
						method=method,
						http_code=http_code,
						error=description,
						response=j
					)
				
				return ok, description
				
		except Exception as exc:
			logger.error("telegram_proxy_request_exception", 
				method=method,
				proxy_url=url,
				exception_type=type(exc).__name__,
				exception_message=str(exc)
			)
			return False, str(exc)

	def set_my_commands(
		self,
		commands: list[dict[str, str]],
		language_code: str | None = None,
		scope: dict[str, Any] | None = None,
	) -> bool:
		"""ثبت دستورات منوی / در تلگرام (BotFather جایگزین نمی‌شود؛ همان Bot را آپدیت می‌کند)."""
		if not self.is_configured():
			return False
		payload: Dict[str, Any] = {"commands": commands}
		if language_code:
			payload["language_code"] = language_code
		if scope:
			payload["scope"] = scope
		if self._proxy_enabled():
			ok, _ = self._proxy_request("setMyCommands", payload)
			return ok
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/setMyCommands"
		body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=10) as resp:
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				return bool(j.get("ok"))
		except Exception:
			return False

	def send_text(
		self,
		chat_id: int,
		text: str,
		parse_mode: str | None = "HTML",
		reply_markup: Dict[str, Any] | None = None
	) -> bool:
		"""ارسال پیام متنی با امکان اضافه کردن Inline Keyboard"""
		if not self.is_configured():
			return False
		if self._proxy_enabled():
			payload: Dict[str, Any] = {
				"chat_id": chat_id,
				"text": text,
			}
			if parse_mode:
				payload["parse_mode"] = parse_mode
			if reply_markup:
				payload["reply_markup"] = reply_markup
			ok, _ = self._proxy_request("sendMessage", payload)
			return ok
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/sendMessage"
		data: Dict[str, Any] = {
			"chat_id": chat_id,
			"text": text,
		}
		if parse_mode:
			data["parse_mode"] = parse_mode
		if reply_markup:
			# شیء تودرتو؛ json.dumps(data) یک بار کل بدنه را می‌سازد (نه رشتهٔ JSON دوبل)
			data["reply_markup"] = reply_markup

		body = json.dumps(data, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=10) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				return bool(j.get("ok"))
		except Exception:
			return False

	def send_document(
		self,
		chat_id: int,
		file_bytes: bytes,
		filename: str,
		caption: str | None = None,
		*,
		as_photo: bool = False,
	) -> bool:
		"""ارسال فایل یا تصویر به چت تلگرام."""
		if not self.is_configured() or not file_bytes:
			return False
		method = "sendPhoto" if as_photo else "sendDocument"
		field = "photo" if as_photo else "document"
		caption_text = str(caption).strip()[:1024] if caption and str(caption).strip() else None
		safe_name = (filename or "file.bin").replace('"', "")
		if self._proxy_enabled():
			import base64

			payload: Dict[str, Any] = {
				"chat_id": int(chat_id),
				"filename": safe_name,
				"document_base64": base64.b64encode(file_bytes).decode("ascii"),
			}
			if caption_text:
				payload["caption"] = caption_text
			ok, _ = self._proxy_request(method, payload)
			if ok:
				return True
			logger.warning("telegram_send_document_proxy_fallback", method=method)
		return self._send_multipart_file(
			chat_id=int(chat_id),
			method=method,
			field=field,
			file_bytes=file_bytes,
			filename=safe_name,
			caption=caption_text,
		)

	def _send_multipart_file(
		self,
		*,
		chat_id: int,
		method: str,
		field: str,
		file_bytes: bytes,
		filename: str,
		caption: str | None,
	) -> bool:
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/{method}"
		try:
			import httpx

			data: Dict[str, Any] = {"chat_id": str(chat_id)}
			if caption:
				data["caption"] = caption
			files = {field: (filename, file_bytes, "application/octet-stream")}
			proxies = None
			if self.outbound_mode() == TELEGRAM_OUTBOUND_LOCAL_PROXY or self._proxy_enabled():
				proxy_url = self._local_proxy_url()
				proxies = {"http://": proxy_url, "https://": proxy_url}
			with httpx.Client(timeout=120.0, proxy=None if not proxies else proxies.get("https://")) as client:
				resp = client.post(url, data=data, files=files)
			if resp.status_code != 200:
				logger.warning("telegram_send_document_http", status=resp.status_code, body=resp.text[:400])
				return False
			return bool(resp.json().get("ok"))
		except Exception as exc:
			logger.error("telegram_send_document_exception", error=str(exc))
			return False

	def send_chat_action(self, chat_id: int, action: str = "typing") -> bool:
		"""وضعیت «در حال نوشتن» در تلگرام (CHN-01)."""
		if not self.is_configured():
			return False
		if self._proxy_enabled():
			ok, _ = self._proxy_request(
				"sendChatAction",
				{"chat_id": chat_id, "action": action},
			)
			return ok
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/sendChatAction"
		body = json.dumps(
			{"chat_id": chat_id, "action": action},
			ensure_ascii=False,
		).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=5) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				return bool(json.loads(raw).get("ok"))
		except Exception:
			return False

	def edit_message_text(
		self,
		chat_id: int,
		message_id: int,
		text: str,
		parse_mode: str | None = "HTML",
		reply_markup: Dict[str, Any] | None = None
	) -> bool:
		"""ویرایش متن پیام با امکان تغییر Inline Keyboard"""
		if not self.is_configured():
			return False
		if self._proxy_enabled():
			payload: Dict[str, Any] = {
				"chat_id": chat_id,
				"message_id": message_id,
				"text": text,
			}
			if parse_mode:
				payload["parse_mode"] = parse_mode
			if reply_markup:
				payload["reply_markup"] = reply_markup
			ok, _ = self._proxy_request("editMessageText", payload)
			return ok
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/editMessageText"
		data: Dict[str, Any] = {
			"chat_id": chat_id,
			"message_id": message_id,
			"text": text,
		}
		if parse_mode:
			data["parse_mode"] = parse_mode
		if reply_markup:
			data["reply_markup"] = reply_markup

		body = json.dumps(data, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=10) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				return bool(j.get("ok"))
		except Exception:
			return False
	
	def edit_message_reply_markup(
		self,
		chat_id: int,
		message_id: int,
		reply_markup: Dict[str, Any] | None = None
	) -> bool:
		"""ویرایش فقط Inline Keyboard یک پیام"""
		if not self.is_configured():
			return False
		if self._proxy_enabled():
			payload: Dict[str, Any] = {
				"chat_id": chat_id,
				"message_id": message_id,
			}
			if reply_markup:
				payload["reply_markup"] = reply_markup
			ok, _ = self._proxy_request("editMessageReplyMarkup", payload)
			return ok
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/editMessageReplyMarkup"
		data: Dict[str, Any] = {
			"chat_id": chat_id,
			"message_id": message_id,
		}
		if reply_markup:
			data["reply_markup"] = reply_markup

		body = json.dumps(data, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=10) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				return bool(j.get("ok"))
		except Exception:
			return False
	
	def answer_callback_query(
		self,
		callback_query_id: str,
		text: str | None = None,
		show_alert: bool = False
	) -> bool:
		"""پاسخ به Callback Query (برای حذف loading)"""
		if not self.is_configured():
			return False
		if self._proxy_enabled():
			payload: Dict[str, Any] = {
				"callback_query_id": callback_query_id,
			}
			if text:
				payload["text"] = text
			if show_alert:
				payload["show_alert"] = True
			ok, _ = self._proxy_request("answerCallbackQuery", payload)
			return ok
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/answerCallbackQuery"
		data: Dict[str, Any] = {
			"callback_query_id": callback_query_id,
		}
		if text:
			data["text"] = text
		if show_alert:
			data["show_alert"] = True
		
		body = json.dumps(data, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=10) as resp:
				if resp.status != 200:
					return False
				raw = resp.read().decode("utf-8")
				j = json.loads(raw)
				return bool(j.get("ok"))
		except Exception:
			return False

	def set_webhook(self, *, url: str, secret_token: str | None = None, drop_pending_updates: bool = False) -> tuple[bool, str | None]:
		"""
		وب‌هوک ربات را در تلگرام ثبت می‌کند و نتیجه را برمی‌گرداند.
		"""
		if not self.is_configured():
			logger.error("telegram_set_webhook_failed", reason="bot_not_configured")
			return False, "bot_not_configured"
		
		payload: dict[str, object] = {"url": url, "drop_pending_updates": drop_pending_updates}
		if secret_token:
			payload["secret_token"] = secret_token
		
		logger.info("telegram_set_webhook_start", 
			webhook_url=url,
			has_secret_token=bool(secret_token),
			drop_pending_updates=drop_pending_updates,
			outbound_mode=self.outbound_mode(),
			proxy_enabled=self._proxy_enabled()
		)
		
		if self._proxy_enabled():
			logger.info("telegram_set_webhook_using_proxy")
			return self._proxy_request("setWebhook", payload)
		
		# استفاده مستقیم از Telegram API
		token = self.bot_token
		assert token
		telegram_url = f"https://api.telegram.org/bot{token}/setWebhook"
		
		logger.info("telegram_set_webhook_direct", has_token=True, method="setWebhook")
		
		data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
		req = request.Request(telegram_url, data=data, method="POST")
		req.add_header("Content-Type", "application/json")
		
		try:
			with self._urlopen(req, timeout=10) as resp:
				http_code = resp.getcode()
				raw = resp.read().decode("utf-8")
				
				try:
					j = json.loads(raw)
				except json.JSONDecodeError:
					logger.error("telegram_set_webhook_invalid_response", 
						http_code=http_code,
						response_preview=raw[:200] if raw else None
					)
					return False, "invalid_response"
				
				ok = bool(j.get("ok"))
				description = j.get("description")
				
				if ok:
					logger.info("telegram_set_webhook_success", 
						webhook_url=url,
						http_code=http_code,
						description=description
					)
				else:
					logger.error("telegram_set_webhook_failed", 
						webhook_url=url,
						http_code=http_code,
						error=description,
						response=j
					)
				
				return ok, description
				
		except Exception as exc:
			logger.error("telegram_set_webhook_exception", 
				webhook_url=url,
				exception_type=type(exc).__name__,
				exception_message=str(exc)
			)
			return False, str(exc)

	def _proxy_headers(self) -> dict[str, str]:
		headers = {"Content-Type": "application/json"}
		api_key = self.proxy_config.get("api_key")
		if api_key:
			headers["X-Proxy-Key"] = str(api_key)
		return headers

	def _call_bot_api(self, method: str, payload: Dict[str, Any], *, timeout: int = 15) -> Dict[str, Any]:
		if not self.is_configured():
			return {"ok": False, "description": "bot_not_configured"}
		if self._proxy_enabled():
			base_url = str(self.proxy_config.get("base_url")).rstrip("/")
			url = f"{base_url}/telegram/send"
			body = json.dumps({"method": method, "payload": payload}, ensure_ascii=False).encode("utf-8")
			req = request.Request(url, data=body, method="POST")
			for key, value in self._proxy_headers().items():
				req.add_header(key, value)
			try:
				with self._urlopen(req, timeout=timeout) as resp:
					raw = resp.read().decode("utf-8")
					return json.loads(raw)
			except Exception as exc:
				logger.error("telegram_bot_api_proxy_exception", method=method, error=str(exc))
				return {"ok": False, "description": str(exc)}
		token = self.bot_token
		assert token
		url = f"https://api.telegram.org/bot{token}/{method}"
		body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
		req = request.Request(url, data=body, method="POST")
		req.add_header("Content-Type", "application/json")
		try:
			with self._urlopen(req, timeout=timeout) as resp:
				return json.loads(resp.read().decode("utf-8"))
		except Exception as exc:
			logger.error("telegram_bot_api_exception", method=method, error=str(exc))
			return {"ok": False, "description": str(exc)}

	def get_file(self, file_id: str) -> Dict[str, Any]:
		"""متادیتای فایل تلگرام (file_path برای دانلود)."""
		j = self._call_bot_api("getFile", {"file_id": str(file_id)})
		if not j.get("ok"):
			logger.error("telegram_get_file_failed", file_id=file_id, response=j)
			return {}
		result = j.get("result") or {}
		return result if isinstance(result, dict) else {}

	def download_file(self, file_path: str) -> bytes:
		"""دانلود بایت فایل از file_path خروجی getFile."""
		path = str(file_path or "").lstrip("/")
		if not path or ".." in path:
			return b""
		if self._proxy_enabled():
			base_url = str(self.proxy_config.get("base_url")).rstrip("/")
			url = f"{base_url}/telegram/file"
			body = json.dumps({"file_path": path}, ensure_ascii=False).encode("utf-8")
			req = request.Request(url, data=body, method="POST")
			for key, value in self._proxy_headers().items():
				req.add_header(key, value)
			data = self._read_http_bytes(
				req,
				30,
				proxies={},
				event="telegram_download_proxy_exception",
			)
			if data:
				return data
			# هاست واسط ممکن است /telegram/file را rewrite نکرده باشد؛ از Xray محلی به CDN تلگرام می‌رویم.
			logger.warning("telegram_download_fallback_local_proxy")
			cdn_req = request.Request(self._telegram_cdn_url(path), method="GET")
			return self._read_http_bytes(
				cdn_req,
				30,
				proxies=self._local_proxy_map(),
				event="telegram_download_local_proxy_exception",
			)
		cdn_req = request.Request(self._telegram_cdn_url(path), method="GET")
		if self.outbound_mode() == TELEGRAM_OUTBOUND_LOCAL_PROXY:
			return self._read_http_bytes(
				cdn_req,
				30,
				proxies=self._local_proxy_map(),
				event="telegram_download_local_proxy_exception",
			)
		return self._read_http_bytes(
			cdn_req,
			30,
			proxies={},
			event="telegram_download_exception",
		)
