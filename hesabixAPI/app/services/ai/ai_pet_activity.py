"""وضعیت همراه شناور AI از روی runهای فعال کاربر."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Protocol

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from adapters.db.models.ai_agent_run import AIAgentRun, AIAgentRunStatus
from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
from adapters.db.models.ai_chat_session import AIChatSession
from app.services.ai.ai_run_hub import agent_run_hub, is_running_row_fresh
from app.services.ai.chat_message_builder import parse_json_field
from app.services.ai.ai_write_guard import (
    extract_pending_approval_ops,
    is_stale_approval_timestamp,
)

PET_STATUS_NEEDS_INPUT = "needs_input"
PET_STATUS_BLOCKED = "blocked"
PET_STATUS_READY = "ready"
PET_STATUS_RUNNING = "running"
PET_STATUS_IDLE = "idle"

_PET_PRIORITY = {
    PET_STATUS_NEEDS_INPUT: 0,
    PET_STATUS_BLOCKED: 1,
    PET_STATUS_READY: 2,
    PET_STATUS_RUNNING: 3,
    PET_STATUS_IDLE: 4,
}

_ACTIVE_STATUSES = (
    AIAgentRunStatus.RUNNING,
    AIAgentRunStatus.INTERRUPTED,
    AIAgentRunStatus.BUDGET_EXHAUSTED,
    AIAgentRunStatus.AWAITING_APPROVAL,
    AIAgentRunStatus.ERROR,
)

_READY_WINDOW = timedelta(minutes=20)
_ACTIVITY_LIMIT = 20
_STALE_APPROVAL_STOP = "stale_approval"

_PHASE_KEYS = {
    "gather_context": ("PET_PHASE_GATHER_CONTEXT", "Reading your books"),
    "agent_loop": ("PET_PHASE_AGENT_LOOP", "Working on it"),
    "synthesize": ("PET_PHASE_SYNTHESIZE", "Writing the answer"),
    "persist": ("PET_PHASE_PERSIST", "Saving"),
    "done": ("PET_PHASE_DONE", "Done"),
    "error": ("PET_PHASE_ERROR", "Stopped"),
    "interrupted": ("PET_PHASE_INTERRUPTED", "Paused"),
}


class _Translator(Protocol):
    def t(self, key: str, default: str | None = None) -> str: ...


def _utc_naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def pet_status_for_run(
    *,
    status: str,
    live: bool = False,
    fresh: bool = False,
) -> str:
    """نگاشت وضعیت run به چهار حالت Codex-like."""
    if status == AIAgentRunStatus.AWAITING_APPROVAL:
        return PET_STATUS_NEEDS_INPUT
    if status in (
        AIAgentRunStatus.ERROR,
        AIAgentRunStatus.INTERRUPTED,
        AIAgentRunStatus.BUDGET_EXHAUSTED,
    ):
        return PET_STATUS_BLOCKED
    if status == AIAgentRunStatus.RUNNING:
        if live or fresh:
            return PET_STATUS_RUNNING
        return PET_STATUS_BLOCKED
    if status == AIAgentRunStatus.COMPLETED:
        return PET_STATUS_READY
    return PET_STATUS_IDLE


def pick_aggregate_pet_status(statuses: list[str]) -> str:
    best = PET_STATUS_IDLE
    best_rank = _PET_PRIORITY[PET_STATUS_IDLE]
    for status in statuses:
        rank = _PET_PRIORITY.get(status, best_rank)
        if rank < best_rank:
            best = status
            best_rank = rank
    return best


def localize_pet_phase(phase: Optional[str], translator: Optional[_Translator]) -> str:
    raw = (phase or "").strip()
    if not raw:
        return ""
    key, default = _PHASE_KEYS.get(raw, (None, raw))
    if translator is None or key is None:
        return default
    return translator.t(key, default=default)


def _headline_for_item(
    *,
    pet_status: str,
    title: str,
    phase: Optional[str],
    approval_ops: list[dict[str, Any]],
    stop_message: Optional[str],
    translator: Optional[_Translator] = None,
) -> str:
    if pet_status == PET_STATUS_NEEDS_INPUT:
        for op in approval_ops:
            label = op.get("label") or op.get("function")
            if isinstance(label, str) and label.strip():
                return label.strip()
        return title
    if pet_status == PET_STATUS_BLOCKED and stop_message:
        return stop_message
    if phase and pet_status == PET_STATUS_RUNNING:
        label = localize_pet_phase(phase, translator)
        if title and label:
            return f"{title} · {label}"
        return label or title
    return title


def _stop_message_from_row(row: AIAgentRun) -> Optional[str]:
    if not row.budget_json:
        return None
    try:
        import json

        budget = json.loads(row.budget_json)
    except (TypeError, ValueError):
        return None
    if not isinstance(budget, dict):
        return None
    message = budget.get("stop_message_fa") or budget.get("stop_message")
    return str(message) if message else None


def _approval_ops_by_session(db: Session, session_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    if not session_ids:
        return {}
    latest_ids = (
        db.query(func.max(AIChatMessage.id))
        .filter(
            AIChatMessage.session_id.in_(session_ids),
            AIChatMessage.role == MessageRole.ASSISTANT.value,
        )
        .group_by(AIChatMessage.session_id)
    )
    rows = (
        db.query(AIChatMessage)
        .filter(AIChatMessage.id.in_(latest_ids))
        .all()
    )
    out: dict[int, list[dict[str, Any]]] = {}
    for msg in rows:
        out[int(msg.session_id)] = extract_pending_approval_ops(
            parse_json_field(msg.function_results)
        )
    return out


def _item_from_row(
    row: AIAgentRun,
    session: AIChatSession,
    *,
    approval_ops: list[dict[str, Any]],
    translator: Optional[_Translator] = None,
) -> dict[str, Any]:
    live = agent_run_hub.is_live(row.run_id)
    fresh = is_running_row_fresh(row.updated_at)
    pet_status = pet_status_for_run(status=row.status, live=live, fresh=fresh)
    can_continue = row.status in AIAgentRunStatus.RESUMABLE or (
        row.status == AIAgentRunStatus.RUNNING and not live and not fresh
    )
    stop_message = _stop_message_from_row(row)
    title = session.title or ""
    phase_label = localize_pet_phase(row.phase, translator)
    return {
        "session_id": session.id,
        "title": title,
        "run_id": row.run_id,
        "status": row.status,
        "pet_status": pet_status,
        "live": live,
        "can_continue": bool(can_continue),
        "phase": row.phase,
        "phase_label": phase_label,
        "headline": _headline_for_item(
            pet_status=pet_status,
            title=title,
            phase=row.phase,
            approval_ops=approval_ops,
            stop_message=stop_message,
            translator=translator,
        ),
        "stop_message_fa": stop_message,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "approval_ops": approval_ops,
    }


def _item_from_session(session: AIChatSession) -> dict[str, Any]:
    title = session.title or ""
    return {
        "session_id": session.id,
        "title": title,
        "run_id": None,
        "status": "",
        "pet_status": PET_STATUS_IDLE,
        "live": False,
        "can_continue": False,
        "phase": None,
        "phase_label": "",
        "headline": title,
        "stop_message_fa": None,
        "updated_at": session.updated_at.isoformat() if session.updated_at else None,
        "approval_ops": [],
    }


def sort_pet_activity_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """اول توجه (needs_input …)، داخل هر وضعیت تازه‌ترین."""
    ranked = list(items)
    ranked.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    ranked.sort(key=lambda item: _PET_PRIORITY.get(str(item.get("pet_status") or PET_STATUS_IDLE), 9))
    return ranked


def list_pet_activity(
    db: Session,
    *,
    user_id: int,
    business_id: int,
    limit: int = _ACTIVITY_LIMIT,
    translator: Optional[_Translator] = None,
) -> dict[str, Any]:
    cutoff = _utc_naive_now() - _READY_WINDOW
    rows = (
        db.query(AIAgentRun, AIChatSession)
        .join(AIChatSession, AIChatSession.id == AIAgentRun.session_id)
        .filter(
            AIAgentRun.user_id == user_id,
            AIAgentRun.business_id == business_id,
            or_(
                AIAgentRun.status.in_(_ACTIVE_STATUSES),
                and_(
                    AIAgentRun.status == AIAgentRunStatus.COMPLETED,
                    AIAgentRun.updated_at >= cutoff,
                ),
            ),
        )
        .order_by(AIAgentRun.updated_at.desc(), AIAgentRun.id.desc())
        .limit(80)
        .all()
    )

    pending_session_ids: list[int] = []
    prelim: list[tuple[AIAgentRun, AIChatSession, str]] = []
    seen_sessions: set[int] = set()
    for row, session in rows:
        if session.id in seen_sessions:
            continue
        if (
            row.status == AIAgentRunStatus.INTERRUPTED
            and (row.stop_reason or "") == _STALE_APPROVAL_STOP
        ):
            continue
        live = agent_run_hub.is_live(row.run_id)
        fresh = is_running_row_fresh(row.updated_at)
        pet_status = pet_status_for_run(status=row.status, live=live, fresh=fresh)
        if pet_status == PET_STATUS_NEEDS_INPUT:
            pending_session_ids.append(int(session.id))
        prelim.append((row, session, pet_status))
        seen_sessions.add(session.id)
        if len(prelim) >= limit:
            break

    ops_map = _approval_ops_by_session(db, pending_session_ids)
    items: list[dict[str, Any]] = []
    for row, session, pet_status in prelim:
        ops = ops_map.get(int(session.id), []) if pet_status == PET_STATUS_NEEDS_INPUT else []
        if pet_status == PET_STATUS_NEEDS_INPUT:
            if not ops:
                continue
            if is_stale_approval_timestamp(row.updated_at):
                continue
        items.append(
            _item_from_row(
                row,
                session,
                approval_ops=ops,
                translator=translator,
            )
        )

    seen_ids = {int(item["session_id"]) for item in items if item.get("session_id")}
    recent_sessions = (
        db.query(AIChatSession)
        .filter(
            AIChatSession.user_id == user_id,
            AIChatSession.business_id == business_id,
        )
        .order_by(AIChatSession.updated_at.desc(), AIChatSession.id.desc())
        .limit(limit)
        .all()
    )
    for session in recent_sessions:
        if int(session.id) in seen_ids:
            continue
        items.append(_item_from_session(session))
        seen_ids.add(int(session.id))
        if len(items) >= limit:
            break

    items = sort_pet_activity_items(items)
    aggregate = pick_aggregate_pet_status(
        [str(item.get("pet_status") or PET_STATUS_IDLE) for item in items]
    )
    headline = ""
    if items:
        headline = str(items[0].get("headline") or items[0].get("title") or "")
    return {
        "items": items,
        "pet_status": aggregate,
        "headline": headline,
    }
