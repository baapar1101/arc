from __future__ import annotations

from app.services.ai.ai_ask_user import normalize_ask_user_args
from app.services.ai.ai_chat_goal import parse_goal_command
from app.services.ai.ai_grok_todos import cursor_todos_from_args, map_cursor_todo_status
from app.services.ai.grok_build_inherit import grok_chat_tool_policy
from app.services.ai.grok_build_tools import GrokToolSession, ask_user, custom_tool_specs


def test_goal_command_parses_objective_and_drops_time_limit():
    empty = parse_goal_command("/goal")
    assert empty.matched and empty.usage_only
    timed = parse_goal_command("/goal 30m close the books")
    assert timed.objective == "close the books"
    assert timed.dropped_time_limit is True
    plain = parse_goal_command("/goal جمع فروش امروز")
    assert plain.objective == "جمع فروش امروز"
    assert parse_goal_command("فروش امروز").matched is False


def test_ask_user_normalizes_options_and_pauses_session():
    question = normalize_ask_user_args(
        {
            "title": "کدام انبار؟",
            "questions": [
                {
                    "prompt": "کدام انبار؟",
                    "options": [{"id": "a", "label": "مرکزی"}, "شعبه"],
                }
            ],
        }
    )
    assert question["questions"][0]["options"][1]["label"] == "شعبه"
    session = GrokToolSession(items=[], context={})
    result = ask_user(
        {"title": "کدام انبار؟", "questions": [{"prompt": "کدام انبار؟"}]},
        session,
    )
    assert result["error"] == "QUESTION_REQUIRED"
    assert session.stop_for_question is True
    assert "ask_user" in custom_tool_specs(session)


def test_cursor_todos_map_onto_session_statuses():
    items = cursor_todos_from_args(
        {
            "todos": [
                {"content": "Read invoices", "status": "completed"},
                {"content": "Write report", "status": "in_progress"},
            ]
        }
    )
    assert items[0]["status"] == "done"
    assert items[1]["status"] == "in_progress"
    assert map_cursor_todo_status("cancelled") == "skipped"


def test_grok_chat_policy_allows_native_todos(monkeypatch):
    monkeypatch.setattr(
        "app.services.ai.grok_build_inherit.ensure_subagent_inherit_support",
        lambda: True,
    )
    allowed, disallowed = grok_chat_tool_policy()
    assert "updateTodos" in allowed
    assert "readTodos" in allowed
    assert "shell" in disallowed
