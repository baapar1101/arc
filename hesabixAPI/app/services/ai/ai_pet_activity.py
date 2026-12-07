"""وضعیت همراه شناور AI از روی runهای فعال کاربر."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import and_, or_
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


def _headline_for_item(
    *,
    pet_status: str,
    title: str,
    phase: Optional[str],
    approval_ops: list[dict[str, Any]],
    stop_message: Optional[str],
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
        return f"{title} · {phase}"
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
    message = budget.get("stop_message_fa")
    return str(message) if message else None


def _latest_approval_ops(db: Session, session_id: int) -> list[dict[str, Any]]:
    msg = (
        db.query(AIChatMessage)
        .filter(
            AIChatMessage.session_id == session_id,
            AIChatMessage.role == MessageRole.ASSISTANT.value,
        )
        .order_by(AIChatMessage.id.desc())
        .first()
    )
    if msg is None:
        return []
    return extract_pending_approval_ops(parse_json_field(msg.function_results))


def _item_from_row(
    db: Session,
    row: AIAgentRun,
    session: AIChatSession,
) -> dict[str, Any]:
    live = agent_run_hub.is_live(row.run_id)
    fresh = is_running_row_fresh(row.updated_at)
    pet_status = pet_status_for_run(status=row.status, live=live, fresh=fresh)
    approval_ops: list[dict[str, Any]] = []
    if pet_status == PET_STATUS_NEEDS_INPUT:
        approval_ops = _latest_approval_ops(db, session.id)
    can_continue = row.status in AIAgentRunStatus.RESUMABLE or (
        row.status == AIAgentRunStatus.RUNNING and not live and not fresh
    )
    stop_message = _stop_message_from_row(row)
    title = session.title or ""
    return {
        "session_id": session.id,
        "title": title,
        "run_id": row.run_id,
        "status": row.status,
        "pet_status": pet_status,
        "live": live,
        "can_continue": bool(can_continue),
        "phase": row.phase,
        "headline": _headline_for_item(
            pet_status=pet_status,
            title=title,
            phase=row.phase,
            approval_ops=approval_ops,
            stop_message=stop_message,
        ),
        "stop_message_fa": stop_message,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "approval_ops": approval_ops,
    }


def list_pet_activity(
    db: Session,
    *,
    user_id: int,
    business_id: int,
    limit: int = _ACTIVITY_LIMIT,
) -> dict[str, Any]:
    cutoff = datetime.utcnow() - _READY_WINDOW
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

    seen_sessions: set[int] = set()
    items: list[dict[str, Any]] = []
    for row, session in rows:
        if session.id in seen_sessions:
            continue
        if (
            row.status == AIAgentRunStatus.INTERRUPTED
            and (row.stop_reason or "") == _STALE_APPROVAL_STOP
        ):
            continue
        item = _item_from_row(db, row, session)
        if item["pet_status"] == PET_STATUS_NEEDS_INPUT:
            if not item.get("approval_ops"):
                continue
            if is_stale_approval_timestamp(row.updated_at):
                continue
        seen_sessions.add(session.id)
        items.append(item)
        if len(items) >= limit:
            break

    items.sort(key=lambda item: _PET_PRIORITY.get(item["pet_status"], 9))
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
