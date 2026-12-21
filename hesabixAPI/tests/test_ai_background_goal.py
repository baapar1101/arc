from app.services.ai.ai_background_goal import (
    apply_background_goal_budget,
    mark_plan_as_background_goal,
    open_background_goal_title,
)
from app.services.ai.ai_budget import AgentBudget
from app.services.ai.ai_background_goal import _notice_text


class _Row:
    def __init__(self, title, status="pending", extra=None):
        self.title = title
        self.status = status
        self.extra_json = extra


def test_goal_budget_outlasts_the_short_voice_cap():
    budget = AgentBudget(
        max_iterations=2,
        wall_clock_sec=45.0,
        max_extensions=0,
        absolute_max_iterations=2,
    )
    apply_background_goal_budget(budget)
    assert budget.wall_clock_sec == 4 * 60 * 60
    assert budget.max_iterations == 40
    assert budget.max_extensions > 0


def test_goal_mark_is_on_an_open_step():
    rows = [
        _Row("قدیمی", status="done"),
        _Row("حسابرسی صندوق"),
    ]
    mark_plan_as_background_goal(rows, "حسابرسی سال")
    assert rows[0].extra_json is None
    assert "background_goal" in rows[1].extra_json


def test_notice_asks_for_on_screen_approval():
    text = _notice_text(
        title="حسابرسی",
        body="",
        awaiting_approval=True,
        stop_reason=None,
    )
    assert "تأیید" in text
    assert "حسابرسی" in text


def test_open_goal_title_ignores_finished_steps(monkeypatch):
    row = _Row("حسابرسی", extra='{"background_goal": true, "title": "حسابرسی سال"}')

    def _list(_db, _session_id, include_completed=True):
        assert include_completed is False
        return [row]

    monkeypatch.setattr(
        "app.services.ai.ai_session_todo_service.list_session_todos",
        _list,
    )
    assert open_background_goal_title(object(), 1) == "حسابرسی سال"
