from __future__ import annotations

from types import SimpleNamespace

from app.services.ai.grok_build_catalog import GrokCatalogItem
from app.core.responses import ApiError
from app.services.ai.grok_build_tools import (
    GrokToolSession,
    _is_expected_tool_error,
    custom_tool_specs,
    display_tool_name,
    get_hesabix_tool_schema,
    run_hesabix_tool,
    search_hesabix_tools,
)


class _Fn:
    def __init__(self, name: str, *, requires_approval: bool = False):
        self.name = name
        self.requires_approval = requires_approval
        self.always_confirm = False
        self.parameters_schema = {"type": "object", "properties": {"q": {"type": "string"}}}
        self.is_readonly = not requires_approval


class _Reg:
    def __init__(self, fns: list[_Fn]):
        self._fns = {fn.name: fn for fn in fns}

    def get_function(self, name):
        return self._fns.get(name)


def _items() -> list[GrokCatalogItem]:
    return [
        GrokCatalogItem(
            name="search_invoices",
            description="find invoices",
            category="sales",
            parameters_schema={"type": "object", "properties": {"q": {"type": "string"}}},
            read_only=True,
            requires_approval=False,
            keywords=("invoice",),
            aliases=(),
            search_text="search_invoices find invoices sales invoice",
        ),
        GrokCatalogItem(
            name="create_invoice",
            description="create invoice",
            category="sales",
            parameters_schema={"type": "object", "properties": {"person_id": {"type": "integer"}}},
            read_only=False,
            requires_approval=True,
            keywords=("invoice",),
            aliases=(),
            search_text="create_invoice create invoice sales invoice",
        ),
    ]


def _session(**kwargs) -> GrokToolSession:
    registry = kwargs.pop("registry", _Reg([_Fn("search_invoices"), _Fn("create_invoice", requires_approval=True)]))
    return GrokToolSession(
        items=_items(),
        context={"business_id": 1, "user_context": SimpleNamespace()},
        registry=registry,
        **kwargs,
    )


def test_search_and_schema_roundtrip():
    session = _session()
    found = search_hesabix_tools({"query": "invoice", "limit": 10}, session)
    assert found["count"] >= 2
    names = {row["name"] for row in found["tools"]}
    assert "search_invoices" in names
    schema = get_hesabix_tool_schema({"name": "search_invoices"}, session)
    assert schema["name"] == "search_invoices"
    assert "parameters" in schema
    missing = get_hesabix_tool_schema({"name": "nope"}, session)
    assert missing["error"] == "TOOL_NOT_FOUND"


def test_unknown_and_hidden_tools_are_rejected():
    session = _session()
    unknown = run_hesabix_tool({"name": "drop_database", "arguments": {}}, session)
    assert unknown["error"] == "UNKNOWN_TOOL"
    hidden = run_hesabix_tool({"name": "spawn_subagent", "arguments": {"goal": "x"}}, session)
    assert hidden["error"] == "UNKNOWN_TOOL"


def test_analyzer_blocks_writes(monkeypatch):
    session = _session(execution_mode="analyzer")
    monkeypatch.setattr(
        "app.services.ai.grok_build_tools.run_ai_registry_function",
        lambda name, args, ctx: {"should_not": "run"},
    )
    result = run_hesabix_tool(
        {"name": "create_invoice", "arguments": {"person_id": 9}},
        session,
    )
    assert result["error"] == "READ_ONLY_MODE"
    assert session.stop_for_approval is False


def test_supervised_write_pauses_for_approval(monkeypatch):
    session = _session(execution_mode="supervised")
    called = []
    monkeypatch.setattr(
        "app.services.ai.grok_build_tools.run_ai_registry_function",
        lambda name, args, ctx: called.append(name) or {"ok": True},
    )
    result = run_hesabix_tool(
        {"name": "create_invoice", "arguments": {"person_id": 9}},
        session,
    )
    assert result["error"] == "APPROVAL_REQUIRED"
    assert session.stop_for_approval is True
    assert called == []
    assert any(call["name"] == "create_invoice" for call in session.function_calls)


def test_sovereign_high_risk_write_executes(monkeypatch):
    registry = _Reg([
        _Fn("search_invoices"),
        _Fn("create_invoice", requires_approval=True),
    ])
    registry.get_function("create_invoice").risk_level = "high"
    session = _session(execution_mode="sovereign", registry=registry)
    called = []
    monkeypatch.setattr(
        "app.services.ai.grok_build_tools.run_ai_registry_function",
        lambda name, args, ctx: called.append(name) or {"ok": True},
    )
    result = run_hesabix_tool(
        {"name": "create_invoice", "arguments": {"person_id": 9}},
        session,
    )
    assert result["ok"] is True
    assert called == ["create_invoice"]
    assert session.stop_for_approval is False
    specs = custom_tool_specs(session)
    assert "do not wait for user confirmation" in specs["run_hesabix_tool"]["description"]


def test_approved_write_executes(monkeypatch):
    session = _session(
        execution_mode="supervised",
        approve_writes=True,
        approved_write_calls=[
            {"function": "create_invoice", "arguments": {"person_id": 9}},
        ],
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_tools.run_ai_registry_function",
        lambda name, args, ctx: {"ok": True, "id": 44, "args": args},
    )
    result = run_hesabix_tool(
        {"name": "create_invoice", "arguments": {"person_id": 9}},
        session,
    )
    assert result["ok"] is True
    assert result["id"] == 44
    assert session.stop_for_approval is False


def test_read_tool_executes(monkeypatch):
    session = _session()
    monkeypatch.setattr(
        "app.services.ai.grok_build_tools.run_ai_registry_function",
        lambda name, args, ctx: {"rows": [{"id": 1}], "q": args.get("q")},
    )
    result = run_hesabix_tool(
        {"name": "search_invoices", "arguments": {"q": "A-1"}},
        session,
    )
    assert result["rows"][0]["id"] == 1
    packed = session.function_results["search_invoices"]
    assert packed["name"] == "search_invoices"


def test_expected_tool_errors_are_validation_not_crashes():
    assert _is_expected_tool_error(ValueError("AI_VE_89d0c334335d")) is True
    assert _is_expected_tool_error(ValueError("something else")) is False
    assert _is_expected_tool_error(ApiError("QUOTA_EXCEEDED", "QUOTA_EXCEEDED")) is True
    session = _session()

    def boom(name, args, ctx):
        raise ValueError("AI_VE_89d0c334335d")

    from unittest.mock import patch

    with patch(
        "app.services.ai.grok_build_tools.run_ai_registry_function",
        side_effect=boom,
    ):
        result = run_hesabix_tool(
            {"name": "search_invoices", "arguments": {}},
            session,
        )
    assert result["ok"] is False
    assert result["error"] == "INVALID_ARGUMENTS"


def test_custom_tool_specs_and_display_name():
    session = _session()
    specs = custom_tool_specs(session)
    assert set(specs) == {
        "search_hesabix_tools",
        "get_hesabix_tool_schema",
        "run_hesabix_tool",
        "ask_user",
    }
    assert display_tool_name("run_hesabix_tool", {"name": "create_invoice"}) == "create_invoice"
    assert display_tool_name("search_hesabix_tools", {}) == "search_hesabix_tools"
    assert display_tool_name("web_search_tool_call", {}) == "webSearch"
    assert display_tool_name("webFetch", {}) == "webFetch"
