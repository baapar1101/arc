from __future__ import annotations

from types import SimpleNamespace

from app.services.ai.grok_build_login import ensure_grok_api_key


class _Resp:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _Client:
    def __init__(self, response: _Resp, **kwargs):
        self._response = response

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, *args, **kwargs):
        return self._response


def test_ensure_grok_api_key_falls_back_after_refresh_401(monkeypatch):
    stored = {
        "refresh_token": "rt",
        "access_token": "at",
        "access_expires_at_ms": 1,
        "ended": False,
    }
    saved = {}

    monkeypatch.setattr(
        "app.services.ai.grok_build_login._load_session",
        lambda db: stored,
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_login._save_session",
        lambda db, payload: saved.update(payload),
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_login.httpx.Client",
        lambda **kwargs: _Client(_Resp(401, {"error": "invalid_grant"})),
    )
    monkeypatch.setattr(
        "app.services.ai.ai_provider_service.resolve_provider_connection",
        lambda db, provider, **kwargs: (provider, "stored-key", None, False),
    )

    assert ensure_grok_api_key(SimpleNamespace()) == "stored-key"
    assert saved.get("ended") is True


def test_ensure_grok_api_key_raises_when_refresh_and_key_missing(monkeypatch):
    stored = {
        "refresh_token": "rt",
        "access_token": "at",
        "access_expires_at_ms": 1,
        "ended": False,
    }
    monkeypatch.setattr(
        "app.services.ai.grok_build_login._load_session",
        lambda db: stored,
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_login._save_session",
        lambda db, payload: None,
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_login.httpx.Client",
        lambda **kwargs: _Client(_Resp(401, {})),
    )

    def _missing(db, provider, **kwargs):
        raise RuntimeError("no cred")

    monkeypatch.setattr(
        "app.services.ai.ai_provider_service.resolve_provider_connection",
        _missing,
    )
    try:
        ensure_grok_api_key(SimpleNamespace())
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "Sign in" in str(exc)
