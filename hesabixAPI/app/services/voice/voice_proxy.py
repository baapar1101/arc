"""پروکسی خروج Realtime. درخواست مستقیم به openai.com و chatgpt.com رد می‌شود."""

from __future__ import annotations

import logging
import os
import socket
from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse

from sqlalchemy.orm import Session

from app.core.settings import get_settings
from app.services.system_settings_service import _get_setting, _upsert_setting_string
from app.services.voice.realtime_connect import RealtimeConnectError

logger = logging.getLogger(__name__)

PROXY_KEY = "voice_openai_proxy"
REWRITE_KEY = "voice_openai_rewrite_host"
UPSTREAM_KEY = "voice_openai_upstream_host"

_DIRECT_BLOCKED_SUFFIXES = ("openai.com", "chatgpt.com")


@dataclass(frozen=True)
class VoiceProxyConfig:
	proxy_url: str = ""
	rewrite_host: str = ""
	upstream_host: str = ""

	def public_dict(self) -> dict[str, str]:
		return {
			"voice_openai_proxy": self.proxy_url,
			"voice_openai_rewrite_host": self.rewrite_host,
			"voice_openai_upstream_host": self.upstream_host,
			"voice_proxy_configured": "1" if (self.proxy_url or self.rewrite_host) else "",
		}


def _db_string(db: Session | None, key: str) -> str:
	if db is None:
		return ""
	row = _get_setting(db, key)
	if row is None or not row.value_string:
		return ""
	return row.value_string.strip()


def _env_proxy() -> str:
	settings = get_settings()
	configured = (getattr(settings, "voice_openai_proxy", None) or "").strip()
	if configured:
		return configured
	for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
		value = (os.environ.get(name) or "").strip()
		if value:
			return value
	return ""


def load_voice_proxy(db: Session | None = None) -> VoiceProxyConfig:
	settings = get_settings()
	proxy = _db_string(db, PROXY_KEY) or _env_proxy()
	rewrite = _db_string(db, REWRITE_KEY) or (getattr(settings, "voice_openai_rewrite_host", None) or "").strip()
	upstream = _db_string(db, UPSTREAM_KEY) or (getattr(settings, "voice_openai_upstream_host", None) or "").strip()
	return VoiceProxyConfig(proxy_url=proxy, rewrite_host=rewrite, upstream_host=upstream)


def save_voice_proxy(
	db: Session,
	*,
	proxy_url: str | None = None,
	rewrite_host: str | None = None,
	upstream_host: str | None = None,
) -> VoiceProxyConfig:
	if proxy_url is not None:
		_upsert_setting_string(db, PROXY_KEY, proxy_url.strip())
	if rewrite_host is not None:
		_upsert_setting_string(db, REWRITE_KEY, rewrite_host.strip())
	if upstream_host is not None:
		_upsert_setting_string(db, UPSTREAM_KEY, upstream_host.strip())
	return load_voice_proxy(db)


def apply_rewrite(url: str, rewrite: str) -> str:
	host = (rewrite or "").strip()
	if not host:
		return url
	parsed = urlparse(url)
	if "://" in host:
		base = urlparse(host)
		path = (base.path.rstrip("/") + parsed.path) if base.path not in {"", "/"} else parsed.path
		return urlunparse(
			(
				base.scheme or parsed.scheme,
				base.netloc,
				path or "/",
				parsed.params,
				parsed.query,
				parsed.fragment,
			)
		)
	return urlunparse(parsed._replace(netloc=host))


def host_requires_proxy(url: str) -> bool:
	host = (urlparse(url).hostname or "").lower()
	return any(host == suffix or host.endswith("." + suffix) for suffix in _DIRECT_BLOCKED_SUFFIXES)


def assert_proxy_ready(cfg: VoiceProxyConfig, url: str, *, timeout: float = 0.4) -> str:
	"""اگر مقصد هنوز openai/chatgpt است، بدون پروکسی سالم درخواست نرو."""
	if not host_requires_proxy(url):
		return cfg.proxy_url
	proxy = (cfg.proxy_url or "").strip()
	if not proxy:
		raise RealtimeConnectError("VOICE_PROXY_REQUIRED")
	parsed = urlparse(proxy)
	probe_host = parsed.hostname or "127.0.0.1"
	port = parsed.port or (443 if parsed.scheme == "https" else 1080)
	try:
		with socket.create_connection((probe_host, port), timeout=timeout):
			return proxy
	except OSError as exc:
		logger.warning("voice_proxy_down host=%s port=%s", probe_host, port)
		raise RealtimeConnectError("VOICE_PROXY_DOWN") from exc


def upstream_headers(cfg: VoiceProxyConfig) -> dict[str, str]:
	host = (cfg.upstream_host or "").strip()
	if not host:
		return {}
	return {"Host": host, "Origin": f"https://{host}"}
