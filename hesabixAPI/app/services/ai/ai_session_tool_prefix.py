"""Append-only per-session tool prefix so provider prompt cache can hit.

First user message in a session discovers tools as usual. Later messages keep
that ordered prefix and only append newly ranked names. Authorization is
re-checked every call; the prefix is never a permission decision.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import AbstractSet, Dict, List, Optional, Sequence, Tuple

from app.services.ai.ai_constants import SESSION_TOOL_PREFIX_TTL_SEC

logger = logging.getLogger(__name__)

REDIS_KEY_PREFIX = "hesabix:ai:session_tools:"

_lock = threading.Lock()
_store: Dict[int, Tuple[List[str], float]] = {}


def reset_session_tool_prefix_for_tests() -> None:
    with _lock:
        _store.clear()


def compose_session_tool_order(
    ranked: Sequence[str],
    previous: Sequence[str],
    *,
    authorized: AbstractSet[str],
    max_tools: int,
) -> List[str]:
    auth = {n for n in authorized if n}
    cap = max(1, int(max_tools))
    prev = [n for n in previous if n in auth]
    seen = set(prev)
    extras = [n for n in ranked if n in auth and n not in seen]
    if not prev:
        return [n for n in ranked if n in auth][:cap]
    if len(prev) >= cap:
        return prev[:cap]
    return prev + extras[: cap - len(prev)]


def _redis_client():
    try:
        from app.core.cache import get_redis_client

        return get_redis_client()
    except Exception:
        return None


def load_session_tool_prefix(session_id: Optional[int]) -> List[str]:
    if not session_id:
        return []
    sid = int(session_id)
    now = time.monotonic()
    with _lock:
        entry = _store.get(sid)
        if entry and entry[1] > now:
            return list(entry[0])
        if entry:
            _store.pop(sid, None)
    client = _redis_client()
    if client is None:
        return []
    try:
        raw = client.get(f"{REDIS_KEY_PREFIX}{sid}")
        if not raw:
            return []
        names = json.loads(raw)
        if not isinstance(names, list):
            return []
        clean = [str(n) for n in names if n]
        with _lock:
            _store[sid] = (clean, now + SESSION_TOOL_PREFIX_TTL_SEC)
        return list(clean)
    except Exception as exc:
        logger.debug("session tool prefix redis read skipped: %s", exc)
        return []


def store_session_tool_prefix(session_id: Optional[int], names: Sequence[str]) -> List[str]:
    if not session_id:
        return list(names)
    sid = int(session_id)
    clean = [str(n) for n in names if n]
    expires = time.monotonic() + SESSION_TOOL_PREFIX_TTL_SEC
    with _lock:
        _store[sid] = (clean, expires)
    client = _redis_client()
    if client is None:
        return clean
    try:
        client.setex(
            f"{REDIS_KEY_PREFIX}{sid}",
            int(SESSION_TOOL_PREFIX_TTL_SEC),
            json.dumps(clean, ensure_ascii=False),
        )
    except Exception as exc:
        logger.debug("session tool prefix redis write skipped: %s", exc)
    return clean
