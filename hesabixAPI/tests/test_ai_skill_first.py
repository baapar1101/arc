"""Skill-first tool offer canary and compose."""
from __future__ import annotations

from app.services.ai.ai_skill_first import compose_skill_first_names, skill_first_allows
from app.services.ai.ai_tool_index import get_tool_index


def test_skill_first_canary_off_when_percent_zero(monkeypatch):
    monkeypatch.setattr("app.services.ai.ai_skill_first.SKILL_FIRST_ENABLED", False)
    monkeypatch.setattr("app.services.ai.ai_skill_first.SKILL_FIRST_CANARY_PERCENT", 0)
    monkeypatch.delenv("HESABIX_SKILL_FIRST_PERCENT", raising=False)
    assert skill_first_allows(business_id=1, user_id=1) is False


def test_skill_first_master_flag_forces_on(monkeypatch):
    monkeypatch.setattr("app.services.ai.ai_skill_first.SKILL_FIRST_ENABLED", True)
    assert skill_first_allows(business_id=None, user_id=None) is True


def test_compose_keeps_ranked_domain_and_drops_unrelated():
    idx = get_tool_index()
    financial = next(iter(idx.category_tools.get("financial") or ["search_invoices"]))
    warehouse = next(iter(idx.category_tools.get("warehouse") or ["get_inventory_status"]))
    core = next(iter(idx.core_names))
    unrelated = "unrelated_authorized_tool"
    ranked = [financial, warehouse, unrelated, core, "not_a_tool"]
    out = compose_skill_first_names(
        ranked_names=ranked,
        authorized={financial, warehouse, unrelated, core},
        skill_tools=set(),
        user_query="گزارش فروش این ماه و موجودی کالاهای کم",
        forced_names=set(),
        max_tools=20,
        domain_limit=2,
    )
    assert financial in out
    assert warehouse in out
    assert unrelated not in out
    assert "not_a_tool" not in out


def test_compose_includes_forced_and_skill_tools():
    idx = get_tool_index()
    core = next(iter(idx.core_names))
    extra = "search_business_knowledge"
    out = compose_skill_first_names(
        ranked_names=[core],
        authorized={core, extra, "spawn_subagent"},
        skill_tools={extra},
        user_query="سلام",
        forced_names={"spawn_subagent"},
        max_tools=8,
    )
    assert out[0] == "spawn_subagent"
    assert extra in out
    assert core in out


def test_compose_never_includes_unauthorized():
    out = compose_skill_first_names(
        ranked_names=["search_invoices"],
        authorized={"query_business_data"},
        skill_tools={"search_invoices"},
        user_query="فاکتور فروش",
        forced_names={"search_invoices"},
        max_tools=10,
    )
    assert "search_invoices" not in out
