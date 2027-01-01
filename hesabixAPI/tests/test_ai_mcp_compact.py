"""Compact MCP discovery surface and grouped OAuth consent picker."""
from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from adapters.api.v1.ai.mcp_oauth import _authorization_html
from app.core.ai_mcp_plugin_dependency import STATUS_TOOL_NAME
from app.services.ai.ai_mcp_compact import (
    COMPACT_TOOL_THRESHOLD,
    INVOKE_READ_TOOL,
    INVOKE_WRITE_TOOL,
    LIST_CATEGORIES_TOOL,
    SEARCH_TOOLS_TOOL,
    default_category_label,
    should_compact_tool_list,
)
from app.services.ai.ai_mcp_service import handle_mcp_request


ACTIVE = {
    "code": "ai_mcp_server",
    "name": "AI MCP Server",
    "is_active": True,
    "reason": "active",
    "message": "فعال است",
    "marketplace_path": "/plugin-marketplace",
    "locale": "fa",
}


def _ctx(*, writes=True, scoped=True):
    ctx = MagicMock()
    ctx.business_id = 1
    ctx.mcp_scopes = {"ai:tools:read", "ai:tools:write"} if writes else {"ai:tools:read"}
    ctx.mcp_tool_permissions = {"search_invoices"} if scoped else None
    ctx.get_user_id.return_value = 9
    ctx.mcp_connection_id = 3
    ctx.language = "fa"
    return ctx


def _definitions(count: int, *, readonly=True):
    registry = MagicMock()
    registry.get_function.return_value = MagicMock(requires_approval=False, intent_write=False, always_confirm=False, side_effect="none")
    definitions = [
        {
            "function": {
                "name": f"tool_{index:03d}",
                "description": f"ابزار {index}",
                "parameters": {"type": "object", "properties": {}},
            }
        }
        for index in range(count)
    ]
    return registry, definitions, readonly


def _run(body, ctx, definitions, registry):
    with patch("app.services.ai.ai_mcp_service.get_ai_mcp_plugin_access", return_value=ACTIVE):
        with patch("app.services.ai.ai_mcp_service._get_tools", return_value=(registry, definitions)):
            with patch("app.services.ai.ai_mcp_service._mcp_readonly", return_value=True):
                return asyncio.run(handle_mcp_request(MagicMock(), ctx, body, business_id=1))


def test_compact_threshold():
    assert should_compact_tool_list(COMPACT_TOOL_THRESHOLD) is False
    assert should_compact_tool_list(COMPACT_TOOL_THRESHOLD + 1) is True
    assert default_category_label("persons", locale="fa") == "اشخاص"
    assert default_category_label("warehouse", locale="en") == "Warehouse"


def test_tools_list_stays_direct_when_catalog_is_small():
    registry, definitions, _ = _definitions(3)
    result = _run({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, _ctx(), definitions, registry)
    names = {item["name"] for item in result["result"]["tools"]}
    assert "tool_000" in names
    assert STATUS_TOOL_NAME in names
    assert LIST_CATEGORIES_TOOL not in names
    assert "nextCursor" not in result["result"]


def test_tools_list_compacts_large_catalog_for_chatgpt():
    registry, definitions, _ = _definitions(COMPACT_TOOL_THRESHOLD + 5)
    result = _run({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, _ctx(), definitions, registry)
    names = [item["name"] for item in result["result"]["tools"]]
    assert names == sorted(names)
    assert set(names) == {
        STATUS_TOOL_NAME,
        LIST_CATEGORIES_TOOL,
        SEARCH_TOOLS_TOOL,
        INVOKE_READ_TOOL,
        INVOKE_WRITE_TOOL,
    }
    assert "tool_000" not in names
    assert "nextCursor" not in result["result"]
    assert len(result["result"]["tools"]) <= 6


def test_compact_write_invoke_is_hidden_without_write_scope():
    registry, definitions, _ = _definitions(COMPACT_TOOL_THRESHOLD + 5)
    result = _run(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
        _ctx(writes=False),
        definitions,
        registry,
    )
    names = {item["name"] for item in result["result"]["tools"]}
    assert INVOKE_READ_TOOL in names
    assert INVOKE_WRITE_TOOL not in names


def test_search_helper_works_even_when_not_in_grant():
    registry, definitions, _ = _definitions(2)
    ctx = _ctx()
    with patch("app.services.ai.ai_mcp_discovery.search_mcp_tools", return_value={"items": [{"name": "tool_000"}], "total": 1}):
        result = _run(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": SEARCH_TOOLS_TOOL, "arguments": {"query": "فاکتور"}}},
            ctx,
            definitions,
            registry,
        )
    assert result["result"]["isError"] is False
    assert "tool_000" in result["result"]["content"][0]["text"]


def test_invoke_read_tool_dispatches_to_granted_tool():
    registry, definitions, _ = _definitions(1)
    ctx = _ctx()
    with patch("app.services.ai.ai_db_helpers.run_ai_registry_function", return_value={"ok": True}):
        with patch("app.services.oa_mcp_confirmation.gate_sensitive_oa_call", return_value=None):
            result = _run(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": INVOKE_READ_TOOL, "arguments": {"name": "tool_000", "arguments": {}}},
                },
                ctx,
                definitions,
                registry,
            )
    assert result["result"]["isError"] is False
    assert "ok" in result["result"]["content"][0]["text"]


def test_oauth_consent_page_groups_tools_and_does_not_render_a_flat_list():
    html_body = _authorization_html("rid", "ChatGPT", False, locale="fa")
    assert 'id="toolSearch"' in html_body
    assert 'id="toolSummary"' in html_body
    assert "renderToolPicker" in html_body
    assert "selectedTools" in html_body
    assert "tool-groups" in html_body
    assert 'id="grantAll"' in html_body
