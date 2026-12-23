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


def test_login_poll_waits_through_pending_404(monkeypatch):
    from app.services.ai import grok_build_login as login

    calls = {"n": 0}

    class _PollResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _PollClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            calls["n"] += 1
            if calls["n"] < 3:
                return _PollResp(404, {"error": "not_found"})
            return _PollResp(200, {"accessToken": "at", "refreshToken": "rt"})

        def get(self, *args, **kwargs):
            raise AssertionError("login poll should stay on POST")

    monkeypatch.setattr(login.httpx, "Client", _PollClient)
    monkeypatch.setattr(login.time, "sleep", lambda *_args, **_kwargs: None)
    tokens = login._poll_for_tokens("uuid", "verifier")
    assert tokens["access_token"] == "at"
    assert tokens["refresh_token"] == "rt"
    assert calls["n"] == 3
