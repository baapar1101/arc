"""In-app Grok Build login.

One browser login is stored as a session. While that session can still be
refreshed, ticket replies keep using it and the admin is not asked to sign in
again. A new link is required only after Cursor says the session has ended.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import threading
import time
import uuid
from typing import Any, Dict, Optional

import httpx

from app.services.ai.encryption import decrypt_api_key, encrypt_api_key

logger = logging.getLogger(__name__)

_SESSION_KEY = "grok_build_session"
_CLIENT_ID = "KbZUR41cY7W6zRSdpSUJ7I7mLYBKOCmB"
_BACKEND = "https://api2.cursor.sh"
_REFRESH_SKEW_MS = 5 * 60 * 1000
_LEGACY_LIFETIME_MS = 60 * 24 * 60 * 60 * 1000
_SESSION_FAMILY_LIFETIME_MS = 25 * 60 * 60 * 1000

_LOCK = threading.Lock()
_STATE: Dict[str, Any] = {
    "status": "idle",
    "login_url": None,
    "error": None,
}
_PENDING: Dict[str, str] = {}
_THREAD: Optional[threading.Thread] = None


def grok_proxy_url() -> Optional[str]:
    for name in (
        "GROK_BUILD_HTTP_PROXY",
        "HTTPS_PROXY",
        "https_proxy",
        "HTTP_PROXY",
        "http_proxy",
    ):
        value = (os.environ.get(name) or "").strip()
        if value:
            return value
    return "http://127.0.0.1:10809"


def apply_grok_runtime_env() -> None:
    """The Grok Build bridge only honors the proxy when these are set."""
    proxy = grok_proxy_url()
    if proxy:
        os.environ.setdefault("https_proxy", proxy)
        os.environ.setdefault("HTTPS_PROXY", proxy)
        os.environ.setdefault("http_proxy", proxy)
        os.environ.setdefault("HTTP_PROXY", proxy)
    os.environ.setdefault("NODE_USE_ENV_PROXY", "1")
    os.environ.setdefault("CURSOR_SDK_USE_HTTP1_FOR_AGENT", "1")
    try:
        from app.services.ai.grok_build_inherit import ensure_subagent_inherit_support

        ensure_subagent_inherit_support()
    except Exception:
        logger.debug("Grok subagent inherit patch skipped", exc_info=True)


def _snapshot() -> Dict[str, Any]:
    return {
        "status": _STATE["status"],
        "login_url": _STATE.get("login_url"),
        "error": _STATE.get("error"),
    }


def login_status(db: Any = None) -> Dict[str, Any]:
    with _LOCK:
        snapshot = _snapshot()
    if db is not None:
        snapshot["session"] = session_state(db)
    return snapshot


def start_login() -> Dict[str, Any]:
    global _THREAD
    with _LOCK:
        if _STATE["status"] == "pending" and _THREAD is not None and _THREAD.is_alive():
            return _snapshot()
        verifier = _b64url(secrets.token_bytes(32))
        challenge = _b64url(hashlib.sha256(verifier.encode("utf-8")).digest())
        login_uuid = str(uuid.uuid4())
        login_url = (
            "https://cursor.com/loginDeepControl"
            f"?challenge={challenge}&uuid={login_uuid}&mode=login&redirectTarget=sdk"
        )
        _PENDING.clear()
        _PENDING["uuid"] = login_uuid
        _PENDING["verifier"] = verifier
        _STATE.update(status="pending", login_url=login_url, error=None)
        _THREAD = threading.Thread(
            target=_poll_and_store,
            name="grok-build-login",
            daemon=True,
        )
        _THREAD.start()
        return _snapshot()


def _poll_and_store() -> None:
    from adapters.db.session import get_db_session
    from app.services.ai.ai_provider_service import create_or_update_credential

    with _LOCK:
        login_uuid = _PENDING.get("uuid")
        verifier = _PENDING.get("verifier")
    if not login_uuid or not verifier:
        _fail("Login session was not started")
        return
    try:
        tokens = _poll_for_tokens(login_uuid, verifier)
        access_token = tokens["access_token"]
        api_key = _mint_api_key(access_token)
        with get_db_session() as db:
            _save_session(db, tokens)
            create_or_update_credential(
                db,
                "grok_build",
                display_name="Grok Build",
                api_key=api_key,
                is_active=True,
                function_calling_enabled=False,
            )
    except Exception as exc:
        logger.exception("Grok Build login failed")
        _fail(str(exc)[:400])
        return
    with _LOCK:
        _PENDING.clear()
        _STATE.update(status="completed", error=None)


def session_state(db: Any) -> str:
    """missing, valid, or expired.

    A stored refresh token stays valid until Cursor ends it. A previously saved
    API key with no expiry is also treated as signed in, so ticket replies do
    not ask for the browser again.
    """
    stored = _load_session(db)
    if stored and stored.get("ended"):
        return "expired"
    if stored and stored.get("refresh_token"):
        return "valid"
    try:
        from app.services.ai.ai_provider_service import resolve_provider_connection

        _, api_key, _, _ = resolve_provider_connection(db, "grok_build")
        if api_key:
            return "valid"
    except Exception:
        pass
    return "missing"


def grok_oauth_ready(db: Any) -> bool:
    """True when a refreshable Grok Build login is stored and not ended."""
    stored = _load_session(db)
    return bool(stored and stored.get("refresh_token") and not stored.get("ended"))


def ensure_grok_access_token(db: Any) -> str:
    """Return a live OAuth access token. Voice mint cannot use the SDK API key."""
    stored = _load_session(db)
    if not stored or stored.get("ended") or not stored.get("refresh_token"):
        raise RuntimeError("Grok Build session is missing. Sign in once from system settings.")
    if _session_needs_refresh(stored, int(time.time() * 1000)) or not stored.get("access_token"):
        stored = _refresh_session(db, stored)
    token = stored.get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise RuntimeError("Grok Build session is missing. Sign in once from system settings.")
    return token.strip()


def ensure_grok_api_key(db: Any) -> str:
    """Return the stored Grok Build key, refreshing the session first when it is due."""
    stored = _load_session(db)
    if stored and stored.get("refresh_token") and not stored.get("ended"):
        if _session_needs_refresh(stored, int(time.time() * 1000)):
            try:
                stored = _refresh_session(db, stored)
            except Exception as exc:
                logger.warning(
                    "Grok Build session refresh failed; using stored API key: %s",
                    exc,
                )
    from app.services.ai.ai_provider_service import resolve_provider_connection

    try:
        _, api_key, _, _ = resolve_provider_connection(db, "grok_build")
    except Exception:
        api_key = ""
    if api_key:
        return api_key
    if not stored or not stored.get("access_token") or stored.get("ended"):
        raise RuntimeError("Grok Build session is missing. Sign in once from system settings.")
    api_key = _mint_api_key(stored["access_token"])
    from app.services.ai.ai_provider_service import create_or_update_credential

    create_or_update_credential(
        db,
        "grok_build",
        display_name="Grok Build",
        api_key=api_key,
        is_active=True,
        function_calling_enabled=False,
    )
    return api_key


def _session_needs_refresh(stored: Dict[str, Any], now_ms: int) -> bool:
    expires_at = int(stored.get("access_expires_at_ms") or 0)
    return expires_at <= 0 or now_ms >= expires_at - _REFRESH_SKEW_MS


def _refresh_session(db: Any, stored: Dict[str, Any]) -> Dict[str, Any]:
    proxy = grok_proxy_url()
    body = {
        "grant_type": "refresh_token",
        "client_id": _CLIENT_ID,
        "refresh_token": stored["refresh_token"],
    }
    try:
        with httpx.Client(proxy=proxy, timeout=40.0) as client:
            response = client.post(f"{_BACKEND}/oauth/token", json=body)
            payload = response.json()
    except Exception as exc:
        raise RuntimeError("Could not refresh the Grok Build session") from exc
    if isinstance(payload, dict) and payload.get("shouldLogout") is True:
        stored["ended"] = True
        _save_session(db, stored)
        raise RuntimeError("Grok Build session ended. Sign in again from system settings.")
    access_token = payload.get("access_token") if isinstance(payload, dict) else None
    if response.status_code != 200 or not isinstance(access_token, str) or not access_token:
        if response.status_code in (401, 403):
            stored["ended"] = True
            _save_session(db, stored)
        raise RuntimeError(f"Grok Build session refresh failed (HTTP {response.status_code})")
    refresh_token = payload.get("refresh_token")
    now_ms = int(time.time() * 1000)
    updated = {
        "access_token": access_token,
        "refresh_token": refresh_token if isinstance(refresh_token, str) and refresh_token else stored["refresh_token"],
        "obtained_at_ms": now_ms,
        "access_expires_at_ms": _access_expires_at_ms(
            access_token,
            now_ms,
            refresh_token if isinstance(refresh_token, str) else stored["refresh_token"],
        ),
        "endpoint": _BACKEND,
        "ended": False,
    }
    _save_session(db, updated)
    return updated


def _save_session(db: Any, payload: Dict[str, Any]) -> None:
    from adapters.db.models.system_setting import SystemSetting

    raw = encrypt_api_key(json.dumps(payload))
    obj = db.query(SystemSetting).filter(SystemSetting.key == _SESSION_KEY).first()
    if obj is None:
        obj = SystemSetting(key=_SESSION_KEY, value_json=raw)
        db.add(obj)
    else:
        obj.value_json = raw
        obj.value_string = None
    db.flush()


def _load_session(db: Any) -> Optional[Dict[str, Any]]:
    from adapters.db.models.system_setting import SystemSetting

    obj = db.query(SystemSetting).filter(SystemSetting.key == _SESSION_KEY).first()
    if obj is None or not obj.value_json:
        return None
    raw = decrypt_api_key(obj.value_json)
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _access_expires_at_ms(access_token: str, obtained_at_ms: int, refresh_token: str) -> int:
    exp = _jwt_exp_ms(access_token)
    if exp:
        return exp
    lifetime = _SESSION_FAMILY_LIFETIME_MS if str(refresh_token).startswith("session_rt_") else _LEGACY_LIFETIME_MS
    return obtained_at_ms + lifetime


def _jwt_exp_ms(token: str) -> Optional[int]:
    try:
        payload = token.split(".")[1]
        padding = "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload + padding))
        exp = data.get("exp")
        if isinstance(exp, (int, float)):
            return int(exp * 1000)
    except Exception:
        return None
    return None


def _poll_for_tokens(login_uuid: str, verifier: str) -> Dict[str, Any]:
    delay = 1.0
    use_get = False
    failures = 0
    proxy = grok_proxy_url()
    with httpx.Client(proxy=proxy, timeout=30.0) as client:
        for _ in range(180):
            try:
                if use_get:
                    response = client.get(
                        "https://api2.cursor.sh/auth/poll",
                        params={"uuid": login_uuid, "verifier": verifier},
                        headers={"accept": "application/json"},
                    )
                else:
                    response = client.post(
                        "https://api2.cursor.sh/auth/poll",
                        json={"uuid": login_uuid, "verifier": verifier},
                        headers={"accept": "application/json"},
                    )
            except httpx.HTTPError:
                failures += 1
                if failures >= 5:
                    raise RuntimeError("Could not reach Grok Build through the proxy")
                time.sleep(delay)
                delay = min(delay * 1.2, 10.0)
                continue
            # Cursor answers 404 until the browser login is confirmed.
            if response.status_code == 404:
                time.sleep(delay)
                delay = min(delay * 1.2, 10.0)
                continue
            if response.status_code != 200:
                failures += 1
                if failures >= 8:
                    raise RuntimeError(f"Grok Build login poll returned HTTP {response.status_code}")
                time.sleep(delay)
                delay = min(delay * 1.2, 10.0)
                continue
            failures = 0
            try:
                payload = response.json()
            except Exception:
                time.sleep(delay)
                continue
            access_token = payload.get("accessToken") if isinstance(payload, dict) else None
            refresh_token = payload.get("refreshToken") if isinstance(payload, dict) else None
            if isinstance(access_token, str) and access_token and isinstance(refresh_token, str) and refresh_token:
                now_ms = int(time.time() * 1000)
                return {
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "obtained_at_ms": now_ms,
                    "access_expires_at_ms": _access_expires_at_ms(access_token, now_ms, refresh_token),
                    "endpoint": _BACKEND,
                    "ended": False,
                }
            time.sleep(delay)
            delay = min(delay * 1.2, 10.0)
    raise RuntimeError("Login timed out before it was confirmed")


def _mint_api_key(access_token: str) -> str:
    proxy = grok_proxy_url()
    with httpx.Client(proxy=proxy, timeout=40.0) as client:
        response = client.post(
            "https://api2.cursor.sh/aiserver.v1.DashboardService/CreateUserApiKey",
            json={"name": "hesabix-ticket-reply"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
            },
        )
    if response.status_code != 200:
        raise RuntimeError(f"Could not store the Grok Build key (HTTP {response.status_code})")
    payload = response.json()
    api_key = payload.get("apiKey") if isinstance(payload, dict) else None
    if not isinstance(api_key, str) or not api_key:
        raise RuntimeError("Grok Build did not return a key")
    return api_key


def _fail(message: str) -> None:
    with _LOCK:
        _PENDING.clear()
        _STATE.update(status="failed", error=message)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")
