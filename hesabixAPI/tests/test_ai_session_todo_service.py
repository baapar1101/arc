"""تست سرویس برنامهٔ کاری جلسهٔ چت AI."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from adapters.db.models.ai_session_todo import AISessionTodo, AISessionTodoStatus
from adapters.db.session import Base
from app.services.ai.ai_session_todo_events import drain_session_todo_sse, reset_session_todo_sse_buffer
from app.services.ai.ai_function_extensions_session_todos import apply_session_todo_update
from app.services.ai.ai_session_todo_service import (
    create_session_plan,
    format_session_todos_for_prompt,
    list_session_todos,
    apply_user_todo_status,
    required_plan_tool_choice,
    resolve_todo_public_id,
    session_plan_tools_prompt_block,
    should_expose_session_plan_tools,
    todo_id_from_args,
    tools_include_name,
    update_session_todo,
)


@pytest.fixture()
def db() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[AISessionTodo.__table__])
    factory = sessionmaker(bind=engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def test_create_and_update_session_plan_emits_sse(db: Session) -> None:
    reset_session_todo_sse_buffer()
    rows = create_session_plan(
        db,
        10,
        [
            {"title": "جمع‌آوری داده", "order": 0},
            {"title": "تحلیل", "order": 1},
        ],
        plan_title="گزارش فروش",
    )
    db.commit()
    assert len(rows) == 2
    assert rows[0].status == AISessionTodoStatus.PENDING

    events = drain_session_todo_sse()
    assert len(events) == 1
    assert events[0]["event"] == "session_todo_snapshot"
    assert events[0]["summary"]["total"] == 2

    todo_id = rows[0].public_id
    update_session_todo(db, 10, todo_id=todo_id, status="in_progress")
    db.commit()
    updated = list_session_todos(db, 10)
    assert updated[0].status == AISessionTodoStatus.IN_PROGRESS
    assert updated[0].started_at is not None

    update_session_todo(db, 10, todo_id=todo_id, status="done")
    db.commit()
    done_rows = list_session_todos(db, 10)
    assert done_rows[0].status == AISessionTodoStatus.DONE
    assert done_rows[0].completed_at is not None


def test_format_session_todos_for_prompt(db: Session) -> None:
    create_session_plan(
        db,
        10,
        [{"title": "مرحله اول"}, {"title": "مرحله دوم", "status": "in_progress"}],
    )
    db.commit()
    text = format_session_todos_for_prompt(db, 10)
    assert "برنامهٔ کاری جاری" in text
    assert "مرحله اول" in text


def test_should_expose_session_plan_tools_complex_query() -> None:
    assert should_expose_session_plan_tools(
        "گزارش فروش ۶ ماه را با موجودی انبار مقایسه کن و لیست بدهکاران را هم بساز"
    )
    assert not should_expose_session_plan_tools("سلام")


def test_required_plan_tool_choice_only_complex_openai_first_round() -> None:
    choice = required_plan_tool_choice(
        complexity="complex",
        iteration=1,
        has_open_todos=False,
        plan_tool_available=True,
        provider_type="openai",
    )
    assert choice == {
        "type": "function",
        "function": {"name": "create_session_plan"},
    }
    assert (
        required_plan_tool_choice(
            complexity="medium",
            iteration=1,
            has_open_todos=False,
            plan_tool_available=True,
            provider_type="openai",
        )
        is None
    )
    assert (
        required_plan_tool_choice(
            complexity="complex",
            iteration=1,
            has_open_todos=True,
            plan_tool_available=True,
            provider_type="openai",
        )
        is None
    )
    assert (
        required_plan_tool_choice(
            complexity="complex",
            iteration=2,
            has_open_todos=False,
            plan_tool_available=True,
            provider_type="openai",
        )
        is None
    )
    assert (
        required_plan_tool_choice(
            complexity="complex",
            iteration=1,
            has_open_todos=False,
            plan_tool_available=True,
            provider_type="anthropic",
        )
        == {
            "type": "function",
            "function": {"name": "create_session_plan"},
        }
    )
    assert (
        required_plan_tool_choice(
            complexity="complex",
            iteration=1,
            has_open_todos=False,
            plan_tool_available=True,
            provider_type="local",
        )
        is None
    )


def test_session_plan_prompt_require_first() -> None:
    optional = session_plan_tools_prompt_block()
    required = session_plan_tools_prompt_block(require_first=True)
    assert "می‌توانی از create_session_plan استفاده کنی" in optional
    assert "اولین فراخوانی ابزار باید create_session_plan باشد" in required
    assert "الزامی" in required


def test_tools_include_name_finds_openai_function() -> None:
    tools = [
        {"type": "function", "function": {"name": "search_invoices"}},
        {"type": "function", "function": {"name": "create_session_plan"}},
    ]
    assert tools_include_name(tools, "create_session_plan")
    assert not tools_include_name(tools, "update_session_todo")
    assert not tools_include_name(None, "create_session_plan")


def test_replace_existing_plan_clears_open_items(db: Session) -> None:
    create_session_plan(db, 10, [{"title": "قدیمی"}])
    db.commit()
    create_session_plan(
        db,
        10,
        [{"title": "جدید"}],
        replace_existing=True,
    )
    db.commit()
    rows = list_session_todos(db, 10)
    assert len(rows) == 1
    assert rows[0].title == "جدید"


def test_todo_id_from_args_accepts_aliases() -> None:
    assert todo_id_from_args({"todo_id": "abc"}) == "abc"
    assert todo_id_from_args({"id": "xyz"}) == "xyz"
    assert todo_id_from_args({"item_id": "  n1  "}) == "n1"
    assert todo_id_from_args({"todos": [{"title": "a"}]}) == ""
    assert todo_id_from_args({}) == ""


def test_apply_session_todo_update_by_title_without_id(db: Session) -> None:
    create_session_plan(db, 10, [{"title": "جمع‌آوری داده"}, {"title": "تحلیل"}])
    db.commit()
    missing = apply_session_todo_update(db, 10, {"status": "in_progress"})
    assert missing["error"] == "INVALID_ARGUMENTS"
    assert missing["items"]
    updated = apply_session_todo_update(
        db, 10, {"title": "تحلیل", "status": "in_progress"}
    )
    assert updated["success"] is True
    assert updated["item"]["status"] == "in_progress"
    merged = apply_session_todo_update(
        db,
        10,
        {
            "todos": [
                {"content": "جمع‌آوری داده", "status": "completed"},
                {"content": "تحلیل", "status": "in_progress"},
            ]
        },
    )
    assert merged["success"] is True
    assert merged["merged"] is True


def test_resolve_todo_public_id_by_title_and_index(db: Session) -> None:
    rows = create_session_plan(
        db,
        10,
        [{"title": "جمع‌آوری داده"}, {"title": "تحلیل"}],
    )
    db.commit()
    assert resolve_todo_public_id(db, 10, todo_id=rows[0].public_id) == rows[0].public_id
    assert resolve_todo_public_id(db, 10, title="تحلیل") == rows[1].public_id
    assert resolve_todo_public_id(db, 10, todo_id="2") == rows[1].public_id
    assert resolve_todo_public_id(db, 10, todo_id="") == ""


def test_apply_user_todo_status_skip_and_reject_closed(db: Session) -> None:
    rows = create_session_plan(db, 10, [{"title": "جمع‌آوری"}, {"title": "تحلیل"}])
    db.commit()
    skipped = apply_user_todo_status(db, 10, rows[0].public_id, "skipped")
    db.commit()
    assert skipped[0].status == "skipped"
    try:
        apply_user_todo_status(db, 10, rows[0].public_id, "done")
        raise AssertionError("closed item should reject")
    except ValueError:
        pass
    try:
        apply_user_todo_status(db, 10, rows[1].public_id, "in_progress")
        raise AssertionError("in_progress is not a user decision")
    except ValueError:
        pass
    done_rows = apply_user_todo_status(db, 10, rows[1].public_id, "done")
    assert done_rows[1].status == "done"
