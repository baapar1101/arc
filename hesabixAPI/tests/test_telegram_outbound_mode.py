"""مسیر خروجی تلگرام: سرور واسط، پروکسی محلی، یا اتصال مستقیم."""

from urllib import request

import pytest

from app.services.providers.telegram_provider import (
	DEFAULT_TELEGRAM_LOCAL_PROXY,
	TELEGRAM_OUTBOUND_DIRECT,
	TELEGRAM_OUTBOUND_INTERMEDIARY,
	TELEGRAM_OUTBOUND_LOCAL_PROXY,
	TelegramProvider,
	normalize_local_proxy_url,
	resolve_telegram_outbound_mode,
	webhook_uses_intermediary,
)


def test_legacy_enabled_proxy_stays_on_intermediary():
	mode = resolve_telegram_outbound_mode({
		"enabled": True,
		"base_url": "https://eucdn.example/telegram",
	})
	assert mode == TELEGRAM_OUTBOUND_INTERMEDIARY


def test_explicit_mode_wins_over_legacy_flag():
	mode = resolve_telegram_outbound_mode({
		"mode": TELEGRAM_OUTBOUND_LOCAL_PROXY,
		"enabled": True,
		"base_url": "https://eucdn.example",
	})
	assert mode == TELEGRAM_OUTBOUND_LOCAL_PROXY


def test_missing_config_is_direct():
	assert resolve_telegram_outbound_mode(None) == TELEGRAM_OUTBOUND_DIRECT
	assert resolve_telegram_outbound_mode({"enabled": False}) == TELEGRAM_OUTBOUND_DIRECT


def test_local_proxy_url_rejects_socks_and_blank_uses_default():
	assert normalize_local_proxy_url("") == DEFAULT_TELEGRAM_LOCAL_PROXY
	assert normalize_local_proxy_url(None) == DEFAULT_TELEGRAM_LOCAL_PROXY
	with pytest.raises(ValueError):
		normalize_local_proxy_url("socks5://127.0.0.1:10808")


def test_webhook_stays_on_intermediary_for_local_proxy():
	cfg = {"mode": TELEGRAM_OUTBOUND_LOCAL_PROXY, "base_url": "https://eucdn.example"}
	assert webhook_uses_intermediary(cfg) is True
	assert webhook_uses_intermediary({"mode": TELEGRAM_OUTBOUND_DIRECT, "base_url": "https://eucdn.example"}) is False
	assert webhook_uses_intermediary({"mode": TELEGRAM_OUTBOUND_LOCAL_PROXY, "base_url": ""}) is False


def _capture_open(monkeypatch, provider: TelegramProvider, req):
	seen = {}

	def fake_build(handler):
		seen["proxies"] = dict(getattr(handler, "proxies", {}) or {})

		class _Opener:
			def open(self, opened_req, timeout=None):
				seen["url"] = opened_req.full_url
				seen["timeout"] = timeout

				class _Resp:
					status = 200

					def read(self):
						return b'{"ok": true}'

					def getcode(self):
						return 200

					def __enter__(self):
						return self

					def __exit__(self, *args):
						return False

				return _Resp()

		return _Opener()

	monkeypatch.setattr(request, "build_opener", fake_build)
	with provider._urlopen(req, timeout=4):
		pass
	return seen


def test_local_proxy_targets_telegram_and_ignores_env_proxy(monkeypatch):
	monkeypatch.setenv("https_proxy", "http://env-proxy.example:9")
	monkeypatch.setenv("HTTPS_PROXY", "http://env-proxy.example:9")
	provider = TelegramProvider(
		bot_token="123:abc",
		proxy_config={
			"mode": TELEGRAM_OUTBOUND_LOCAL_PROXY,
			"local_proxy_url": "http://127.0.0.1:10809",
			"enabled": True,
			"base_url": "https://eucdn.example",
		},
	)
	seen = _capture_open(
		monkeypatch,
		provider,
		request.Request("https://api.telegram.org/bot123:abc/sendMessage", data=b"{}", method="POST"),
	)
	assert seen["proxies"] == {"http": "http://127.0.0.1:10809", "https": "http://127.0.0.1:10809"}
	assert seen["url"].startswith("https://api.telegram.org/")
	captured = {}

	def fake_urlopen(self, req, timeout=10):
		captured["url"] = req.full_url

		class _Resp:
			status = 200

			def read(self):
				return b'{"ok": true}'

			def getcode(self):
				return 200

			def __enter__(self):
				return self

			def __exit__(self, *args):
				return False

		return _Resp()

	monkeypatch.setattr(TelegramProvider, "_urlopen", fake_urlopen)
	assert provider.send_text(7, "hello") is True
	assert captured["url"] == "https://api.telegram.org/bot123:abc/sendMessage"


def test_intermediary_bypasses_env_proxy(monkeypatch):
	monkeypatch.setenv("https_proxy", "http://env-proxy.example:9")
	provider = TelegramProvider(
		bot_token="123:abc",
		proxy_config={
			"mode": TELEGRAM_OUTBOUND_INTERMEDIARY,
			"base_url": "https://eucdn.example",
			"api_key": "secret",
		},
	)
	captured = {}

	def fake_urlopen(self, req, timeout=10):
		captured["url"] = req.full_url
		captured["key"] = req.get_header("X-proxy-key")
		captured["mode"] = self.outbound_mode()

		class _Resp:
			status = 200

			def read(self):
				return b'{"ok": true, "description": "ok"}'

			def getcode(self):
				return 200

			def __enter__(self):
				return self

			def __exit__(self, *args):
				return False

		return _Resp()

	monkeypatch.setattr(TelegramProvider, "_urlopen", fake_urlopen)
	assert provider.send_text(7, "hello") is True
	assert captured["url"] == "https://eucdn.example/telegram/send"
	assert captured["mode"] == TELEGRAM_OUTBOUND_INTERMEDIARY
	assert captured["key"] == "secret"


def test_intermediary_file_download_falls_back_to_local_proxy(monkeypatch):
	provider = TelegramProvider(
		bot_token="123:abc",
		proxy_config={
			"mode": TELEGRAM_OUTBOUND_INTERMEDIARY,
			"base_url": "https://eucdn.example",
			"api_key": "secret",
			"local_proxy_url": "http://127.0.0.1:10809",
		},
	)
	calls = []

	def fake_open(self, req, timeout=10, *, proxies=None):
		calls.append({"url": req.full_url, "proxies": dict(proxies or {}), "timeout": timeout})

		class _Resp:
			status = 200

			def read(self):
				return b"OGGDATA"

			def getcode(self):
				return 200

			def __enter__(self):
				return self

			def __exit__(self, *args):
				return False

		if "/telegram/file" in req.full_url:
			from urllib.error import HTTPError
			from io import BytesIO

			raise HTTPError(req.full_url, 404, "Not Found", hdrs=None, fp=BytesIO(b"missing"))
		return _Resp()

	monkeypatch.setattr(TelegramProvider, "_open_url", fake_open)
	data = provider.download_file("voice/file_1.oga")
	assert data == b"OGGDATA"
	assert calls[0]["url"] == "https://eucdn.example/telegram/file"
	assert calls[0]["proxies"] == {}
	assert calls[1]["url"] == "https://api.telegram.org/file/bot123:abc/voice/file_1.oga"
	assert calls[1]["proxies"] == {"http": "http://127.0.0.1:10809", "https": "http://127.0.0.1:10809"}


def test_direct_uses_telegram_without_proxy(monkeypatch):
	monkeypatch.setenv("https_proxy", "http://env-proxy.example:9")
	provider = TelegramProvider(bot_token="123:abc", proxy_config={"mode": TELEGRAM_OUTBOUND_DIRECT})
	seen = _capture_open(
		monkeypatch,
		provider,
		request.Request("https://api.telegram.org/bot123:abc/getMe", data=b"{}", method="POST"),
	)
	assert seen["proxies"] == {}
