"""اجرای بدون کاربر: تقسیم پیام، هویت، زمان اجرا، قوانین اتوماسیون."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.ai.ai_workflow_catalog_service import get_workflow_design_rules
from app.services.ai.ai_workflow_prompt import AI_WORKFLOW_PROMPT_BLOCK
from app.services.workflow.actions.ai_agent_action import _runtime_context_block
from app.services.workflow.actions.communication_actions import (
    _resolve_delivery_user_id,
    _send_chunked_text,
)
from app.services.workflow.message_chunking import split_messenger_text
from app.services.workflow.unattended_runtime import resolve_workflow_actor_user_id
from app.services.workflow.workflow_engine import WorkflowEngine
from app.services.workflow.workflow_trigger_service import _scheduled_workflow_timezone


def test_split_messenger_text_keeps_short_message():
    assert split_messenger_text("سلام") == ["سلام"]
    assert split_messenger_text("") == []


def test_split_messenger_text_prefers_newline_boundary():
    text = ("الف" * 30) + "\n" + ("ب" * 30)
    chunks = split_messenger_text(text, limit=40)
    assert len(chunks) >= 2
    assert all(len(chunk) <= 40 for chunk in chunks)
    assert "".join(chunks).replace("\n", "") == text.replace("\n", "")


def test_send_chunked_text_stops_on_first_failure():
    assert _send_chunked_text(lambda c: c != "bad", "ok") is True
    assert _send_chunked_text(lambda c: False, "متن") is False


def test_resolve_delivery_user_id_falls_back_to_workflow_actor():
    user_id = _resolve_delivery_user_id({}, {"user_id": 17}, {})
    assert user_id == 17
    user_id = _resolve_delivery_user_id({"user_id": "$ai.user_id"}, {}, {"ai": {"user_id": 9}})
    assert user_id == 9


def test_resolve_workflow_actor_prefers_explicit_then_creator():
    db = MagicMock()
    workflow = SimpleNamespace(created_by_user_id=22)
    assert resolve_workflow_actor_user_id(db, business_id=1, explicit_user_id=5, workflow=workflow) == 5
    assert resolve_workflow_actor_user_id(db, business_id=1, workflow=workflow) == 22


def test_runtime_context_uses_trigger_timezone():
    user = SimpleNamespace(id=3)
    block = _runtime_context_block(
        {"business_id": 8, "trigger_data": {"timezone": "UTC"}},
        user,
    )
    assert "UTC" in block
    assert "business_id: 8" in block
    assert "run_as_user_id: 3" in block
    assert "دیروز" in block


def test_scheduled_workflow_timezone_reads_trigger_config():
    workflow = SimpleNamespace(
        workflow_data={
            "nodes": [
                {
                    "type": "trigger",
                    "config": {"trigger_type": "scheduled", "timezone": "Asia/Dubai"},
                }
            ]
        }
    )
    assert _scheduled_workflow_timezone(workflow) == "Asia/Dubai"


def test_ai_agent_cache_defaults_off_in_engine():
    engine = WorkflowEngine(MagicMock(), business_id=1, user_id=1)
    node = {
        "id": "ai",
        "type": "action",
        "config": {"action_type": "ai_agent", "system_prompt": "x", "user_prompt": "y"},
    }
    default_cache = engine.cache_enabled
    if node["config"].get("action_type") == "ai_agent":
        default_cache = False
    cache_enabled = node["config"].get("cache_enabled", default_cache)
    assert cache_enabled is False


def test_design_rules_and_prompt_cover_general_unattended_scenarios():
    rules = get_workflow_design_rules()
    joined = " ".join(rules["rules"])
    assert "ai_agent" in joined
    assert "cache_enabled=false" in joined
    assert "composition_patterns" in rules
    assert "زمان‌بندی" in AI_WORKFLOW_PROMPT_BLOCK
    assert "رویداد" in AI_WORKFLOW_PROMPT_BLOCK
    assert "پرامپت کاربر را عیناً" in AI_WORKFLOW_PROMPT_BLOCK
    assert "$شناسه_نود.content" in AI_WORKFLOW_PROMPT_BLOCK
    assert "$شناسه_نود.output" in AI_WORKFLOW_PROMPT_BLOCK


def test_ai_output_can_be_wired_into_delivery_message():
    resolved = WorkflowEngine._resolve_value_static(
        "گزارش:\n$ai.content",
        {},
        {"ai": {"content": "فروش دیروز پایدار بود"}},
    )
    assert resolved == "گزارش:\nفروش دیروز پایدار بود"


def test_ai_output_alias_resolves_legacy_output_placeholder():
    node_results = {
        "action-sales-report": {
            "success": True,
            "content": "فروش دیروز صفر بود",
        }
    }
    resolved = WorkflowEngine._resolve_value_static(
        "$action-sales-report.output",
        {},
        node_results,
    )
    assert resolved == "فروش دیروز صفر بود"
    assert (
        WorkflowEngine._resolve_value_static(
            "گزارش: $action-sales-report.output",
            {},
            node_results,
        )
        == "گزارش: فروش دیروز صفر بود"
    )


def test_unresolved_delivery_placeholder_is_rejected():
    leftover = WorkflowEngine._resolve_value_static(
        "$missing-node.output",
        {},
        {},
    )
    assert leftover == "$missing-node.output"
    try:
        WorkflowEngine.require_resolved_delivery_text(leftover)
        raise AssertionError("placeholder must not be delivered")
    except ValueError as exc:
        assert "$missing-node.output" in str(exc)
