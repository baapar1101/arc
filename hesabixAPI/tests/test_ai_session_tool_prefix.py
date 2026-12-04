"""Append-only session tool prefix is not an authorization decision."""
from __future__ import annotations

from app.services.ai.ai_provider_context import (
    apply_anthropic_tool_cache,
    ordered_tool_fingerprint,
    resolve_provider_context_policy,
)
from app.services.ai.ai_session_tool_prefix import (
    compose_session_tool_order,
    load_session_tool_prefix,
    reset_session_tool_prefix_for_tests,
    store_session_tool_prefix,
)
from app.services.ai.ai_tool_rollout import progressive_rollout_allows


def test_compose_first_turn_takes_ranked_cap():
    order = compose_session_tool_order(
        ["c", "a", "b"],
        [],
        authorized={"a", "b", "c"},
        max_tools=2,
    )
    assert order == ["c", "a"]


def test_compose_keeps_prefix_and_appends():
    order = compose_session_tool_order(
        ["x", "y", "a"],
        ["a", "b"],
        authorized={"a", "b", "x", "y"},
        max_tools=4,
    )
    assert order == ["a", "b", "x", "y"]


def test_compose_drops_unauthorized_prefix_names():
    order = compose_session_tool_order(
        ["keep"],
        ["gone", "keep"],
        authorized={"keep"},
        max_tools=3,
    )
    assert order == ["keep"]


def test_memory_store_roundtrip(monkeypatch):
    reset_session_tool_prefix_for_tests()
    monkeypatch.setattr(
        "app.services.ai.ai_session_tool_prefix._redis_client",
        lambda: None,
    )
    assert load_session_tool_prefix(9) == []
    store_session_tool_prefix(9, ["search_invoices", "get_invoice_details"])
    assert load_session_tool_prefix(9) == ["search_invoices", "get_invoice_details"]
    reset_session_tool_prefix_for_tests()


def test_ordered_fingerprint_changes_with_order():
    a = ordered_tool_fingerprint([("search_invoices", "1"), ("list_accounts", "1")])
    b = ordered_tool_fingerprint([("list_accounts", "1"), ("search_invoices", "1")])
    assert a != b


def test_anthropic_breakpoint_on_prefix_not_last_tool():
    policy = resolve_provider_context_policy(
        "anthropic",
        fingerprint="abc",
        cache_breakpoint_index=0,
    )
    tools = apply_anthropic_tool_cache(
        [{"name": "a"}, {"name": "b"}, {"name": "c"}],
        policy,
    )
    assert tools is not None
    assert "cache_control" in tools[0]
    assert "cache_control" not in tools[1]
    assert "cache_control" not in tools[2]


def test_progressive_canary_independent_of_master_flag(monkeypatch):
    monkeypatch.setattr(
        "app.services.ai.ai_tool_rollout.PROGRESSIVE_SCHEMA_LOADING",
        False,
    )
    monkeypatch.setattr(
        "app.services.ai.ai_tool_rollout.PROGRESSIVE_CANARY_PERCENT",
        0,
    )
    monkeypatch.delenv("HESABIX_PROGRESSIVE_SCHEMA_PERCENT", raising=False)
    assert progressive_rollout_allows(1) is False
    monkeypatch.setattr(
        "app.services.ai.ai_tool_rollout.PROGRESSIVE_CANARY_PERCENT",
        100,
    )
    assert progressive_rollout_allows(1) is True
    assert progressive_rollout_allows(None) is False
