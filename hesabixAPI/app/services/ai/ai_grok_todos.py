"""Copy Grok Build native todos onto the Hesabix session plan."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from adapters.db.models.ai_session_todo import AISessionTodoStatus

_CURSOR_TODO_TOOLS = frozenset(
    {
        "updatetodos",
        "update_todos",
        "todowrite",
        "todo_write",
        "createplan",
        "create_plan",
    }
)
_SESSION_TODO_TOOLS = frozenset(
    {
        "create_session_plan",
        "list_session_todos",
        "update_session_todo",
        "start_background_goal",
    }
)


def is_cursor_todo_tool(name: str) -> bool:
    return (name or "").strip().lower() in _CURSOR_TODO_TOOLS


def is_session_todo_tool(name: str) -> bool:
    return (name or "").strip() in _SESSION_TODO_TOOLS


def map_cursor_todo_status(value: Any) -> str:
    status = str(value or "").strip().lower().replace("-", "_")
    if status in {"completed", "complete", "done", "success"}:
        return AISessionTodoStatus.DONE
    if status in {"cancelled", "canceled", "skipped"}:
        return AISessionTodoStatus.SKIPPED
    if status in {"in_progress", "inprogress", "running"}:
        return AISessionTodoStatus.IN_PROGRESS
    if status == "error":
        return AISessionTodoStatus.ERROR
    return AISessionTodoStatus.PENDING


def cursor_todos_from_args(args: Any) -> List[Dict[str, Any]]:
    payload = args if isinstance(args, dict) else {}
    raw_items = payload.get("todos")
    if not isinstance(raw_items, list):
        plan = payload.get("plan")
        if isinstance(plan, str) and plan.strip():
            return [{"title": plan.strip()[:300], "status": AISessionTodoStatus.PENDING}]
        if isinstance(plan, dict):
            raw_items = plan.get("todos") or plan.get("items") or plan.get("steps")
        elif isinstance(plan, list):
            raw_items = plan
    items: List[Dict[str, Any]] = []
    if not isinstance(raw_items, list):
        return items
    for index, raw in enumerate(raw_items):
        if isinstance(raw, str):
            title = raw.strip()
            status = AISessionTodoStatus.PENDING
        elif isinstance(raw, dict):
            title = str(
                raw.get("content") or raw.get("title") or raw.get("text") or ""
            ).strip()
            status = map_cursor_todo_status(raw.get("status"))
        else:
            continue
        if not title:
            continue
        items.append({"title": title[:300], "status": status, "order": index})
    return items


def sync_cursor_todos_to_session(
    db: Any,
    session_id: int,
    args: Any,
    *,
    plan_title: Optional[str] = None,
) -> List[Any]:
    from app.services.ai.ai_session_todo_service import create_session_plan

    items = cursor_todos_from_args(args)
    if not items:
        return []
    merge = True
    if isinstance(args, dict) and "merge" in args:
        merge = bool(args.get("merge"))
    return create_session_plan(
        db,
        int(session_id),
        items,
        plan_title=plan_title,
        replace_existing=not merge,
    )


def snapshot_session_todos(db: Any, session_id: int) -> Optional[Dict[str, Any]]:
    from app.services.ai.ai_background_goal import open_background_goal_title
    from app.services.ai.ai_session_todo_service import (
        build_todo_snapshot_payload,
        list_session_todos,
    )

    rows = list_session_todos(db, int(session_id))
    if not rows:
        return None
    title = open_background_goal_title(db, int(session_id))
    return build_todo_snapshot_payload(rows, plan_title=title)
