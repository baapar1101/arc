"""دستهٔ اجرای زندهٔ Grok برای ارسال متن وسط کار."""
from __future__ import annotations

import logging
import threading
from typing import Any, Optional

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_runs: dict[int, dict[str, Any]] = {}


def bind_live_grok_run(session_id: Optional[int], run: Any, hesabix_run_id: Optional[str] = None) -> None:
    if not session_id or run is None:
        return
    with _lock:
        _runs[int(session_id)] = {
            "run": run,
            "hesabix_run_id": str(hesabix_run_id or ""),
        }


def unbind_live_grok_run(session_id: Optional[int], run: Any = None) -> None:
    if not session_id:
        return
    with _lock:
        current = _runs.get(int(session_id))
        if current is None:
            return
        if run is not None and current.get("run") is not run:
            return
        _runs.pop(int(session_id), None)


def live_grok_hesabix_run_id(session_id: int) -> Optional[str]:
    with _lock:
        current = _runs.get(int(session_id))
    if not current:
        return None
    run_id = str(current.get("hesabix_run_id") or "").strip()
    return run_id or None


def steer_live_grok_run(session_id: int, text: str) -> str:
    """متن را به اجرای زنده می‌دهد.

    خروجی: delivered، queued، یا fallback.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return "fallback"
    with _lock:
        current = _runs.get(int(session_id))
        run = None if current is None else current.get("run")
    if run is None or not hasattr(run, "steer"):
        return "fallback"
    prompt = (
        "The user sent a new message while you are still working. "
        "Read it now and adjust the current work:\n"
        f"{cleaned}"
    )
    try:
        outcome = run.steer(prompt)
    except Exception as exc:
        logger.warning("Grok steer failed for session %s: %s", session_id, exc)
        return "fallback"
    if outcome == "complete_delivered":
        return "delivered"
    if isinstance(outcome, str) and outcome == "queued":
        return "queued"
    if getattr(outcome, "outcome", None) == "queued":
        return "queued"
    return "fallback"
