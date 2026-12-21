"""
ابزارهای برنامهٔ کاری موقت agent در جلسهٔ چت.
"""
from __future__ import annotations

from typing import Any, Dict, TYPE_CHECKING

from sqlalchemy.orm import Session

from app.services.ai.ai_background_goal import (
    GOAL_TOOL_NAME,
    apply_background_goal_budget,
    mark_plan_as_background_goal,
    touch_agent_run,
)
from app.services.ai.ai_session_todo_service import (
    SESSION_TODO_TOOL_NAMES,
    create_session_plan,
    list_session_todos,
    parse_plan_items_arg,
    resolve_todo_public_id,
    todo_id_from_args,
    todos_dicts_from_rows,
    todos_summary,
    update_session_todo,
)
from app.services.ai.function_registry import AIRole, AIFunction

if TYPE_CHECKING:
    from app.services.ai.function_registry import AIFunctionRegistry


def apply_session_todo_update(
    db: Session,
    session_id: int,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    from app.services.ai.ai_grok_todos import (
        cursor_todos_from_args,
        sync_cursor_todos_to_session,
    )

    payload = args if isinstance(args, dict) else {}
    todo_id = todo_id_from_args(payload)
    title = str(payload.get("title") or payload.get("content") or "").strip()
    if not todo_id and cursor_todos_from_args(payload):
        sync_args = dict(payload)
        sync_args.setdefault("merge", False)
        rows = sync_cursor_todos_to_session(db, session_id, sync_args)
        return {
            "success": True,
            "merged": True,
            "items": todos_dicts_from_rows(rows),
            "summary": todos_summary(rows),
        }
    resolved = resolve_todo_public_id(
        db,
        session_id,
        todo_id=todo_id,
        title=title,
    )
    if not resolved:
        rows = list_session_todos(db, session_id)
        return {
            "ok": False,
            "success": False,
            "error": "INVALID_ARGUMENTS",
            "message": (
                "todo_id الزامی است. شناسه را از list_session_todos بگیر "
                "یا عنوان همان مرحله را بفرست."
            ),
            "items": todos_dicts_from_rows(rows),
            "required_args": ["todo_id"],
        }
    row = update_session_todo(
        db,
        session_id,
        todo_id=resolved,
        title=payload.get("title") if todo_id else None,
        description=payload.get("description"),
        status=payload.get("status"),
        order=payload.get("order"),
        linked_tool=payload.get("linked_tool"),
        error_message=payload.get("error_message"),
    )
    all_rows = list_session_todos(db, session_id)
    return {
        "success": True,
        "item": todos_dicts_from_rows([row])[0],
        "summary": todos_summary(all_rows),
    }


def register_session_todo_functions(registry: "AIFunctionRegistry") -> None:
    create_handler = registry._create_handler  # noqa: SLF001

    def _require_session(context: Dict[str, Any]) -> int:
        session_id = context.get("session_id")
        if not session_id:
            raise ValueError("AI_VE_08650f7b1a33")
        return int(session_id)

    def create_session_plan_handler(args: Dict[str, Any], context: Dict[str, Any]) -> Any:
        from sqlalchemy.orm import Session

        db: Session = context["db"]
        session_id = _require_session(context)
        items = parse_plan_items_arg(args.get("items"))
        plan_title = (args.get("plan_title") or "").strip() or None
        replace = bool(args.get("replace_existing", True))
        rows = create_session_plan(
            db,
            session_id,
            items,
            origin_message_id=context.get("origin_message_id"),
            plan_title=plan_title,
            replace_existing=replace,
        )
        summary = todos_summary(rows)
        return {
            "success": True,
            "plan_title": plan_title,
            "items": todos_dicts_from_rows(rows),
            "summary": summary,
        }

    def start_background_goal_handler(args: Dict[str, Any], context: Dict[str, Any]) -> Any:
        from sqlalchemy.orm import Session

        db: Session = context["db"]
        session_id = _require_session(context)
        title = str(args.get("title") or "").strip()
        if not title:
            raise ValueError("AI_VE_2bf627562437")
        raw_items = args.get("items")
        if isinstance(raw_items, list) and raw_items:
            items = parse_plan_items_arg(raw_items)
        else:
            items = [{"title": title, "description": str(args.get("reason") or "").strip()}]
        rows = create_session_plan(
            db,
            session_id,
            items,
            origin_message_id=context.get("origin_message_id"),
            plan_title=title,
            replace_existing=bool(args.get("replace_existing", True)),
        )
        mark_plan_as_background_goal(rows, title)
        db.flush()
        budget = context.get("agent_budget")
        if budget is not None:
            apply_background_goal_budget(budget)
        service = context.get("ai_service")
        if service is not None:
            service._background_goal_title = title
        touch_agent_run(getattr(service, "_tracked_run_id", None), 0)
        summary = todos_summary(rows)
        return {
            "success": True,
            "background": True,
            "title": title,
            "summary": summary,
            "message": (
                "هدف روی سرور فعال شد. کاربر می‌تواند صفحه یا تماس را ببندد. "
                "مراحل را تا پایان ادامه بده. نتیجه در همین گفتگو می‌ماند."
            ),
        }

    def list_session_todos_handler(args: Dict[str, Any], context: Dict[str, Any]) -> Any:
        from sqlalchemy.orm import Session

        db: Session = context["db"]
        session_id = _require_session(context)
        include_completed = bool(args.get("include_completed", True))
        rows = list_session_todos(db, session_id, include_completed=include_completed)
        summary = todos_summary(rows)
        return {
            "items": todos_dicts_from_rows(rows),
            "summary": summary,
        }

    def update_session_todo_handler(args: Dict[str, Any], context: Dict[str, Any]) -> Any:
        db: Session = context["db"]
        session_id = _require_session(context)
        return apply_session_todo_update(db, session_id, args if isinstance(args, dict) else {})

    registry.register(
        AIFunction(
            name="create_session_plan",
            description=(
                "ساخت برنامهٔ کاری چندمرحله‌ای برای سناریوی پیچیده در همین گفت‌وگو. "
                "فقط وقتی کار بیش از یک مرحلهٔ مجزا دارد استفاده کن. "
                "هر آیتم باید title داشته باشد؛ description و linked_tool اختیاری‌اند."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "plan_title": {
                        "type": "string",
                        "description": "عنوان کلی برنامه (اختیاری)",
                    },
                    "replace_existing": {
                        "type": "boolean",
                        "description": "جایگزینی برنامهٔ باز قبلی (پیش‌فرض: true)",
                    },
                    "items": {
                        "type": "array",
                        "description": "لیست مراحل کار",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "description": {"type": "string"},
                                "status": {
                                    "type": "string",
                                    "enum": [
                                        "pending",
                                        "in_progress",
                                        "done",
                                        "skipped",
                                        "error",
                                    ],
                                },
                                "order": {"type": "integer"},
                                "linked_tool": {
                                    "type": "string",
                                    "description": "نام ابزار مرتبط با این مرحله",
                                },
                            },
                            "required": ["title"],
                        },
                    },
                },
                "required": ["items"],
            },
            handler=create_handler(create_session_plan_handler),
            allowed_roles={AIRole.USER, AIRole.BUSINESS_OWNER, AIRole.OPERATOR, AIRole.ADMIN},
            required_permissions=[],
            category="agent",
            is_readonly=False,
            requires_approval=False,
            risk_level="safe",
            is_agent_internal=True,
        )
    )

    registry.register(
        AIFunction(
            name=GOAL_TOOL_NAME,
            description=(
                "فعال کردن هدف پس‌زمینه، مثل /goal. "
                "خودت وقتی صدا بزن که کار طولانی است (حسابرسی، گزارش کامل، چند ساعت) "
                "یا کاربر ممکن است صفحه را ببندد. "
                "بعد از این فراخوانی کار روی سرور می‌ماند و قطع اتصال آن را لغو نمی‌کند. "
                "برای سؤال کوتاه استفاده نکن."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "عنوان هدف، کوتاه و مشخص",
                    },
                    "reason": {
                        "type": "string",
                        "description": "چرا این کار باید در پس‌زمینه بماند",
                    },
                    "items": {
                        "type": "array",
                        "description": "مراحل هدف؛ اگر خالی باشد خود عنوان یک مرحله می‌شود",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "description": {"type": "string"},
                            },
                            "required": ["title"],
                        },
                    },
                },
                "required": ["title"],
            },
            handler=create_handler(start_background_goal_handler),
            allowed_roles={AIRole.USER, AIRole.BUSINESS_OWNER, AIRole.OPERATOR, AIRole.ADMIN},
            required_permissions=[],
            category="agent",
            is_readonly=False,
            requires_approval=False,
            risk_level="safe",
            is_agent_internal=True,
        )
    )

    registry.register(
        AIFunction(
            name="list_session_todos",
            description=(
                "خواندن برنامهٔ کاری جاری این گفت‌وگو و وضعیت هر مرحله. "
                "قبل از به‌روزرسانی وضعیت از این ابزار استفاده کن."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "include_completed": {
                        "type": "boolean",
                        "description": "شامل آیتم‌های انجام‌شده (پیش‌فرض: true)",
                    },
                },
            },
            handler=create_handler(list_session_todos_handler),
            allowed_roles={AIRole.USER, AIRole.BUSINESS_OWNER, AIRole.OPERATOR, AIRole.ADMIN},
            required_permissions=[],
            category="agent",
            is_readonly=True,
            requires_approval=False,
            risk_level="safe",
            is_agent_internal=True,
        )
    )

    registry.register(
        AIFunction(
            name="update_session_todo",
            description=(
                "به‌روزرسانی یک آیتم برنامهٔ کاری: تغییر وضعیت (in_progress/done/skipped/error)، "
                "عنوان، یا ابزار مرتبط. قبل از شروع هر مرحله in_progress و بعد done بزن."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "todo_id": {
                        "type": "string",
                        "description": "شناسه آیتم از list_session_todos یا create_session_plan",
                    },
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "status": {
                        "type": "string",
                        "enum": [
                            "pending",
                            "in_progress",
                            "done",
                            "skipped",
                            "error",
                        ],
                    },
                    "order": {"type": "integer"},
                    "linked_tool": {"type": "string"},
                    "error_message": {
                        "type": "string",
                        "description": "توضیح خطا هنگام status=error",
                    },
                },
                "required": ["todo_id"],
            },
            handler=create_handler(update_session_todo_handler),
            allowed_roles={AIRole.USER, AIRole.BUSINESS_OWNER, AIRole.OPERATOR, AIRole.ADMIN},
            required_permissions=[],
            category="agent",
            is_readonly=False,
            requires_approval=False,
            risk_level="safe",
            is_agent_internal=True,
        )
    )


__all__ = ["register_session_todo_functions", "SESSION_TODO_TOOL_NAMES"]
