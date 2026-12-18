from __future__ import annotations

from app.services.ai.grok_build_events import GrokEventMapper


def test_task_tool_start_and_finish_become_subagent_cards():
    mapper = GrokEventMapper(chat_language="fa")
    start = mapper.map(
        {
            "type": "tool_call",
            "name": "task",
            "status": "running",
            "call_id": "call-7",
            "args": {
                "description": "جمع فروش ماه",
                "prompt": "گزارش فروش این ماه را جمع کن",
            },
        }
    )
    card = next(ev for ev in start if ev.get("kind") == "subagent")
    assert card["state"] == "active"
    assert card["subagent_id"] == "call-7"
    assert card["title_params"]["goal"] == "جمع فروش ماه"
    assert card["tool"] == "task"
    assert not any(ev.get("event") == "tool_start" for ev in start)

    end = mapper.map(
        {
            "type": "tool_call",
            "name": "task",
            "status": "completed",
            "call_id": "call-7",
            "args": {
                "description": "جمع فروش ماه",
                "prompt": "گزارش فروش این ماه را جمع کن",
            },
            "result": {
                "status": "success",
                "value": {
                    "agentId": "child-9",
                    "durationMs": 1200,
                    "resultSuffix": "فروش جمع شد",
                },
            },
        }
    )
    done = next(ev for ev in end if ev.get("kind") == "subagent")
    assert done["state"] == "done"
    assert done["subagent_id"] == "call-7"
    assert done["step_id"] == "subagent_call-7"
    assert "فروش جمع شد" in (done.get("body_markdown") or "")
    assert any(step.get("kind") == "subagent" for step in mapper.trace_steps)


def test_task_message_updates_active_subagent_card():
    mapper = GrokEventMapper(chat_language="en")
    mapper.map(
        {
            "type": "tool_call",
            "name": "task",
            "status": "running",
            "call_id": "call-3",
            "args": {"description": "Check debtors"},
        }
    )
    update = mapper.map(
        {
            "type": "task",
            "agent_id": "parent-1",
            "run_id": "run-1",
            "status": "completed",
            "text": "Debtors listed",
        }
    )
    card = next(ev for ev in update if ev.get("kind") == "subagent")
    assert card["state"] == "done"
    assert card["subagent_id"] == "call-3"
    assert "Debtors listed" in (card.get("body_markdown") or "")


def test_failed_task_marks_subagent_card_error():
    mapper = GrokEventMapper()
    mapped = mapper.map(
        {
            "type": "tool_call",
            "name": "task",
            "status": "error",
            "call_id": "call-err",
            "args": {"description": "Broken child"},
            "result": {"status": "error", "error": {"message": "nope"}},
        }
    )
    card = next(ev for ev in mapped if ev.get("kind") == "subagent")
    assert card["state"] == "error"
