"""حضور صفحهٔ کلاینت برای اجرای زندهٔ چت.

ION هنگام ارسال و در طول کار، دیده‌شدن صفحه را گزارش می‌کند.
پایان کار فقط وقتی اطلاع داده می‌شود که این گزارش تازه و visible نباشد.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

PRESENCE_REDIS_PREFIX = "hesabix:ai:presence:"
PRESENCE_TTL_SEC = 180
PRESENCE_STALE_SEC = 15.0

_lock = threading.Lock()
_sessions: dict[int, dict[str, Any]] = {}


def _redis_client():
    try:
        from app.core.cache import get_redis_client

        return get_redis_client()
    except Exception:
        return None


def _redis_key(session_id: int) -> str:
    return f"{PRESENCE_REDIS_PREFIX}{int(session_id)}"


def _now() -> float:
    return time.time()


def _normalize(payload: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not isinstance(payload, dict):
        return None
    try:
        session_id = int(payload.get("session_id") or 0)
        user_id = int(payload.get("user_id") or 0)
    except (TypeError, ValueError):
        return None
    if session_id <= 0 or user_id <= 0:
        return None
    try:
        ts = float(payload.get("ts") or 0)
    except (TypeError, ValueError):
        ts = 0.0
    return {
        "session_id": session_id,
        "user_id": user_id,
        "watch": bool(payload.get("watch")),
        "visible": bool(payload.get("visible")),
        "ts": ts,
        "run_id": str(payload.get("run_id") or ""),
    }


def _write(state: dict[str, Any]) -> None:
    session_id = int(state["session_id"])
    with _lock:
        _sessions[session_id] = dict(state)
    client = _redis_client()
    if client is None:
        return
    try:
        client.setex(_redis_key(session_id), PRESENCE_TTL_SEC, json.dumps(state))
    except Exception as exc:
        logger.debug("chat presence redis write skipped session=%s: %s", session_id, exc)


def _read(session_id: int) -> Optional[dict[str, Any]]:
    client = _redis_client()
    if client is not None:
        try:
            raw = client.get(_redis_key(int(session_id)))
            if raw:
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                parsed = _normalize(json.loads(raw))
                if parsed is not None:
                    return parsed
        except Exception as exc:
            logger.debug("chat presence redis read skipped session=%s: %s", session_id, exc)
    with _lock:
        return _normalize(_sessions.get(int(session_id)))


def begin_watch(
    *,
    session_id: int,
    user_id: int,
    visible: bool,
    run_id: str = "",
) -> dict[str, Any]:
    state = {
        "session_id": int(session_id),
        "user_id": int(user_id),
        "watch": True,
        "visible": bool(visible),
        "ts": _now(),
        "run_id": str(run_id or ""),
    }
    _write(state)
    return state


def update_presence(
    *,
    session_id: int,
    user_id: int,
    visible: bool,
    run_id: str = "",
) -> Optional[dict[str, Any]]:
    current = _read(session_id)
    if current is None or int(current["user_id"]) != int(user_id):
        if current is not None:
            return None
        current = {
            "session_id": int(session_id),
            "user_id": int(user_id),
            "watch": True,
            "visible": bool(visible),
            "ts": _now(),
            "run_id": str(run_id or ""),
        }
    else:
        current = dict(current)
        current["visible"] = bool(visible)
        current["ts"] = _now()
        if run_id:
            current["run_id"] = str(run_id)
        current["watch"] = True
    _write(current)
    return current


def mark_client_disconnected(*, session_id: int, user_id: int) -> Optional[dict[str, Any]]:
    """قطع SSE یعنی صفحه دیگر رویداد زنده نمی‌بیند؛ برای اطلاع پایان کار غایب حساب شود."""
    current = _read(session_id)
    if current is None or not current.get("watch"):
        return current
    if int(current["user_id"]) != int(user_id):
        return None
    current = dict(current)
    current["visible"] = False
    current["ts"] = _now()
    _write(current)
    return current


def bind_run(*, session_id: int, user_id: int, run_id: str) -> Optional[dict[str, Any]]:
    current = _read(session_id)
    if current is None or not current.get("watch"):
        return current
    if int(current["user_id"]) != int(user_id):
        return None
    current = dict(current)
    current["run_id"] = str(run_id or "")
    _write(current)
    return current


def session_watch_state(session_id: int, user_id: int) -> Optional[dict[str, Any]]:
    current = _read(session_id)
    if current is None or int(current["user_id"]) != int(user_id):
        return None
    return current


def is_user_present(session_id: int, user_id: int, *, now: Optional[float] = None) -> bool:
    current = session_watch_state(session_id, user_id)
    if current is None or not current.get("watch"):
        return True
    if not current.get("visible"):
        return False
    current_ts = float(current.get("ts") or 0)
    stamp = _now() if now is None else float(now)
    return (stamp - current_ts) <= PRESENCE_STALE_SEC


def clear_session(session_id: int) -> None:
    with _lock:
        _sessions.pop(int(session_id), None)
    client = _redis_client()
    if client is None:
        return
    try:
        client.delete(_redis_key(int(session_id)))
    except Exception:
        pass
