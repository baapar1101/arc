"""Parse ION/Grok `/goal` messages and arm a durable session goal."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

_GOAL_RE = re.compile(r"^/goal(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)
_TIME_LIMIT_RE = re.compile(
    r"^(?:(\d+)\s*(?:m|min|mins|minute|minutes|h|hr|hrs|hour|hours))\b[\s,:-]*",
    re.IGNORECASE,
)

GOAL_USAGE = "Usage: /goal <objective>"


@dataclass(frozen=True)
class GoalCommand:
    matched: bool
    objective: str = ""
    dropped_time_limit: bool = False
    usage_only: bool = False


def parse_goal_command(text: str) -> GoalCommand:
    raw = (text or "").strip()
    match = _GOAL_RE.match(raw)
    if not match:
        return GoalCommand(matched=False)
    objective = (match.group(1) or "").strip()
    if not objective:
        return GoalCommand(matched=True, usage_only=True)
    dropped = False
    timed = _TIME_LIMIT_RE.match(objective)
    if timed:
        objective = objective[timed.end() :].strip()
        dropped = True
        if not objective:
            return GoalCommand(matched=True, usage_only=True, dropped_time_limit=True)
    return GoalCommand(
        matched=True,
        objective=objective,
        dropped_time_limit=dropped,
    )


def start_user_goal(db: Any, session_id: int, title: str) -> str:
    from app.services.ai.ai_background_goal import mark_plan_as_background_goal
    from app.services.ai.ai_session_todo_service import create_session_plan

    clean = (title or "").strip()
    if not clean:
        raise ValueError(GOAL_USAGE)
    rows = create_session_plan(
        db,
        int(session_id),
        [{"title": clean}],
        plan_title=clean,
        replace_existing=True,
    )
    mark_plan_as_background_goal(rows, clean)
    db.flush()
    return clean


def goal_prompt_note(objective: str, *, dropped_time_limit: bool = False) -> str:
    note = (
        f"The user started a durable goal: {objective}\n"
        "Keep working until that objective is actually complete. "
        "Use updateTodos or create_session_plan to show progress. "
        "If a decision is required, call ask_user and stop."
    )
    if dropped_time_limit:
        note += " Time-limited goals are not supported; pursue the objective without a deadline."
    return note
