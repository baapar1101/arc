"""Platform support-desk MCP: isolation from business MCP, operator access, no write-scope split."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.responses import ApiError
from app.services.ai.ai_function_extensions_mcp_support import (
    HISTORY,
    REPLY,
    SEARCH,
    get_user_support_ticket_history_handler,
    reply_support_ticket_handler,
    search_support_tickets_handler,
)
from app.services.ai.ai_function_extensions_mcp_support_business import (
    TICKET_READ_WRAPPER_NAMES,
)
from app.services.ai.ai_mcp_discovery import (
    AGENT_TOOL_NAME,
    mcp_support_visible_definitions,
    mcp_visible_definitions,
    support_tool_catalog,
)
from app.services.ai.ai_mcp_support_connections import (
    SUPPORT_MCP_BEARER_PREFIX,
    SUPPORT_MCP_KEY_TYPE,
    SUPPORT_MCP_READ_SCOPE,
    SUPPORT_MCP_WRITE_SCOPE,
    create_support_connection,
    list_support_connections,
    revoke_support_connection,
)
from app.services.ai.ai_mcp_support_service import (
    SERVER_NAME,
    handle_support_mcp_request,
    prepare_support_mcp_tool_arguments,
)
from app.services.ai.ai_tool_capability import resolve_tool_capability
from app.services.ai.ai_tool_catalog_quality import parse_registered_tool_fields
from app.services.ai.ai_tool_keys import TOOL_L10N_KEYS, TOOL_LABELS_FA
from app.services.ai.ai_tool_manifest import get_manifest_entry
from app.services.ai.ai_write_guard import is_write_function

SUPPORT_READ_TOOLS = (
    "search_support_tickets",
    "get_support_ticket",
    "list_support_ticket_messages",
    "list_support_ticket_events",
    "get_support_dashboard_stats",
    "list_overdue_support_tickets",
    "list_support_activity",
    "get_user_support_ticket_history",
    "list_support_operators",
    "list_support_categories",
    "list_support_priorities",
    "list_support_statuses",
    "list_support_response_templates",
    "list_support_ticket_attachments",
    "get_support_ticket_attachment",
    "suggest_support_ticket_reply",
    "get_ticket_business_access",
    *TICKET_READ_WRAPPER_NAMES,
)
SUPPORT_WRITE_TOOLS = (
    "upload_support_ticket_attachment",
    "reply_support_ticket",
    "add_support_internal_note",
    "assign_support_ticket",
    "update_support_ticket_status",
    "update_support_ticket_priority",
    "update_support_ticket_category",
    "close_support_ticket",
    "reopen_support_ticket",
    "mark_support_ticket_read",
    "bulk_assign_support_tickets",
    "bulk_update_support_ticket_status",
    "request_ticket_business_access",
)
SUPPORT_TOOLS = SUPPORT_READ_TOOLS + SUPPORT_WRITE_TOOLS


def _ctx(*, superadmin: bool = False, operator: bool = True, user_id: int = 9):
    ctx = MagicMock()
    ctx.business_id = None
    ctx.user = SimpleNamespace(id=user_id, first_name="اپراتور", last_name="تست", email="op@test.ir")
    ctx.mcp_scopes = {SUPPORT_MCP_READ_SCOPE, SUPPORT_MCP_WRITE_SCOPE}
    ctx.mcp_tool_permissions = None
    ctx.mcp_connection_id = 4
    ctx.mcp_channel = "support"
    ctx.get_user_id.return_value = user_id
    ctx.is_superadmin.return_value = superadmin
    ctx.can_access_support_operator.return_value = superadmin or operator
    ctx.has_app_permission.side_effect = lambda perm: superadmin or (operator and perm == "support_operator")
    ctx.is_business_owner.return_value = False
    ctx.can_access_business.return_value = False
    return ctx


def _rpc(method: str, params=None, req_id=1):
    return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}


def _run(ctx, body):
    return asyncio.run(handle_support_mcp_request(MagicMock(), ctx, body))


def _tool_names(definitions):
    return {str((item.get("function") or {}).get("name")) for item in definitions}


def test_ticket_read_wrappers_cover_channel_allowlist():
    from app.services.ai.ai_channel_policy import CHANNEL_TICKET_READ_TOOLS
    from app.services.ai.ai_function_extensions_mcp_support_business import TICKET_WRAPPER_TO_INNER

    assert set(TICKET_WRAPPER_TO_INNER.values()) == set(CHANNEL_TICKET_READ_TOOLS)


def test_support_tools_are_registered_with_strict_isolation_metadata():
    parsed = parse_registered_tool_fields()
    for name in SUPPORT_TOOLS:
        assert name in parsed, name
        fields = parsed[name]
        assert fields["required_permissions"] == ["support_operator"], name
        assert fields["business_context_required"] is False, name
        assert fields["category"] == "support", name
        if name in SUPPORT_READ_TOOLS:
            assert fields["is_readonly"] is True, name
            assert fields["requires_approval"] is False, name
        else:
            assert fields["is_readonly"] is False, name
            assert fields["requires_approval"] is True, name
    assert parsed["bulk_assign_support_tickets"]["risk_level"] == "high"
    assert parsed["bulk_update_support_ticket_status"]["risk_level"] == "high"
    assert SEARCH["additionalProperties"] is False
    assert "business_id" not in SEARCH["properties"]
    assert "user_id" not in SEARCH["properties"]
    assert HISTORY["required"] == ["ticket_user_id"]
    assert "user_id" not in HISTORY["properties"]
    assert REPLY["required"] == ["ticket_id"]
    assert "template_id" in REPLY["properties"]
    assert "attachment_ids" in REPLY["properties"]
    assert "files" in REPLY["properties"]
    assert REPLY["properties"]["files"]["maxItems"] == 5
    assert "minLength" not in REPLY["properties"]["content"]
    assert REPLY["properties"]["content"]["maxLength"] == 8000
    assert SEARCH["properties"]["take"]["maximum"] == 50
    assert "assigned_to_me" in SEARCH["properties"]


def test_support_manifest_capability_and_write_classification():
    for name in SUPPORT_TOOLS:
        entry = get_manifest_entry(name)
        assert entry is not None, name
        assert entry.domains == ("support",)
        assert entry.capability == "platform.support"
        assert resolve_tool_capability(name, entry.domains) == "platform.support"
        assert name in TOOL_L10N_KEYS
        assert name in TOOL_LABELS_FA
        if name in SUPPORT_WRITE_TOOLS:
            assert entry.intent_write is True
            assert is_write_function(name) is True
        else:
            assert entry.intent_write is False
            assert is_write_function(name) is False
    assert get_manifest_entry("bulk_assign_support_tickets").always_confirm is True
    assert get_manifest_entry("bulk_update_support_ticket_status").always_confirm is True
    from app.services.ai.ai_function_extensions_mcp_support import BULK_ASSIGN

    assert BULK_ASSIGN["properties"]["ticket_ids"]["maxItems"] == 20


def test_business_mcp_excludes_support_tools_even_for_superadmin():
    ctx = _ctx(superadmin=True)
    ctx.business_id = 7
    ctx.can_access_business.return_value = True
    _registry, definitions = mcp_visible_definitions(MagicMock(), ctx, 7)
    names = _tool_names(definitions)
    assert names
    assert names.isdisjoint(SUPPORT_TOOLS)
    assert AGENT_TOOL_NAME not in names


def test_support_mcp_includes_all_tools_for_operator_and_superadmin():
    for ctx in (_ctx(operator=True, superadmin=False), _ctx(superadmin=True)):
        _registry, definitions = mcp_support_visible_definitions(MagicMock(), ctx)
        names = _tool_names(definitions)
        assert set(SUPPORT_TOOLS) <= names
        assert "search_invoices" not in names
        assert "search_ticket_invoices" in names
        assert "create_invoice" not in names
        assert AGENT_TOOL_NAME not in names
        assert all(
            (fn := _registry.get_function(name))
            and fn.category == "support"
            and not fn.business_context_required
            for name in SUPPORT_TOOLS
        )


def test_support_mcp_hides_tools_from_regular_business_user():
    ctx = _ctx(operator=False, superadmin=False)
    ctx.business_id = 3
    ctx.can_access_business.return_value = True
    ctx.has_app_permission.return_value = False
    ctx.can_access_support_operator.return_value = False
    _registry, definitions = mcp_support_visible_definitions(MagicMock(), ctx)
    assert _tool_names(definitions).isdisjoint(SUPPORT_TOOLS)


def test_support_catalog_does_not_split_read_and_write():
    ctx = _ctx(operator=True)
    ctx.mcp_scopes = {SUPPORT_MCP_READ_SCOPE}
    catalog = support_tool_catalog(MagicMock(), ctx)
    names = {item["name"] for item in catalog}
    assert set(SUPPORT_TOOLS) <= names
    assert AGENT_TOOL_NAME not in names
    writes = [item for item in catalog if item["name"] in SUPPORT_WRITE_TOOLS]
    assert writes
    assert all(item["read_only"] is False for item in writes)
    assert all(item["capability"] == "platform.support" for item in catalog if item["name"] in SUPPORT_TOOLS)


def test_prepare_support_arguments_remap_customer_user_and_strip_identity():
    cleaned = prepare_support_mcp_tool_arguments(
        {
            "user_id": 44,
            "business_id": 99,
            "_approve_writes": True,
            "approve_writes": True,
            "confirmation_id": "x",
            "ticket_id": 12,
            "content": "پاسخ",
        }
    )
    assert cleaned["ticket_user_id"] == 44
    assert "user_id" not in cleaned
    assert "business_id" not in cleaned
    assert "_approve_writes" not in cleaned
    assert "approve_writes" not in cleaned
    assert "confirmation_id" not in cleaned
    assert cleaned["ticket_id"] == 12
    assert cleaned["content"] == "پاسخ"


def test_prepare_support_arguments_keeps_business_id_only_for_grant_request():
    kept = prepare_support_mcp_tool_arguments(
        {"ticket_id": 3, "business_id": 88},
        "request_ticket_business_access",
    )
    assert kept["business_id"] == 88
    stripped = prepare_support_mcp_tool_arguments(
        {"ticket_id": 3, "business_id": 88},
        "search_ticket_invoices",
    )
    assert "business_id" not in stripped


def test_ticket_invoice_wrapper_is_ticket_scoped_not_tenant_catalog():
    from app.services.ai.function_registry import registry

    fn = registry.get_function("search_ticket_invoices")
    schema = fn.parameters_schema
    assert schema["additionalProperties"] is False
    assert "ticket_id" in schema["properties"]
    assert "business_id" not in schema["properties"]
    assert "ticket_id" in schema["required"]
    inner = registry.get_function("search_invoices")
    assert inner is not None
    assert inner.category != "support"


def test_support_initialize_and_tools_list_include_writes_without_write_scope():
    ctx = _ctx(operator=True)
    ctx.mcp_scopes = {SUPPORT_MCP_READ_SCOPE}
    init = _run(ctx, _rpc("initialize", {"protocolVersion": "2025-11-25"}))
    assert init["result"]["serverInfo"]["name"] == SERVER_NAME
    listed = _run(ctx, _rpc("tools/list"))
    names = {tool["name"] for tool in listed["result"]["tools"]}
    assert set(SUPPORT_TOOLS) <= names
    assert AGENT_TOOL_NAME not in names
    resources = _run(ctx, _rpc("resources/list"))
    uris = {item["uri"] for item in resources["result"]["resources"]}
    assert uris == {"hesabix://support/inbox", "hesabix://mcp/capabilities"}


def test_support_tools_call_does_not_require_write_scope():
    ctx = _ctx(operator=True)
    ctx.mcp_scopes = {SUPPORT_MCP_READ_SCOPE}
    with patch("app.services.ai.ai_db_helpers.run_ai_registry_function", return_value={"id": 12, "ok": True}) as call:
        result = _run(
            ctx,
            _rpc(
                "tools/call",
                {"name": "reply_support_ticket", "arguments": {"ticket_id": 12, "content": "سلام"}},
            ),
        )
    assert result["result"]["isError"] is False
    call.assert_called_once()
    assert call.call_args.args[0] == "reply_support_ticket"
    assert call.call_args.args[1] == {"ticket_id": 12, "content": "سلام"}
    assert call.call_args.args[2]["business_id"] is None


def test_support_tools_call_rejects_business_tools():
    ctx = _ctx(superadmin=True)
    result = _run(ctx, _rpc("tools/call", {"name": "search_invoices", "arguments": {"search": "فاکتور"}}))
    assert result["error"]["code"] == -32602
    assert "not permitted" in result["error"]["message"]


def test_search_support_tickets_defaults_to_open_only():
    db = MagicMock()
    open_status = SimpleNamespace(id=2)
    db.query.return_value.filter.return_value.all.return_value = [open_status]
    ticket = SimpleNamespace(
        id=8,
        title="خطا",
        user_id=3,
        user=SimpleNamespace(id=3, first_name="علی", last_name="رضایی", email="hidden@x.ir"),
        category=SimpleNamespace(name="فنی"),
        priority=SimpleNamespace(name="بالا"),
        status=SimpleNamespace(name="باز", is_final=False),
        assigned_operator=None,
        sla_breached=False,
        first_response_due_at=None,
        resolution_due_at=None,
        last_message_at=None,
        created_at=None,
        updated_at=None,
    )
    ctx = {
        "db": db,
        "user_context": _ctx(operator=True),
        "business_id": None,
    }
    with patch(
        "app.services.ai.ai_function_extensions_mcp_support._last_message_previews",
        return_value={},
    ), patch(
        "adapters.db.repositories.support.ticket_repository.TicketRepository.get_operator_tickets",
        return_value=([ticket], 1),
    ) as search:
        payload = search_support_tickets_handler({}, ctx)
    query = search.call_args.args[0]
    assert query.filters
    assert any(item.property == "status_id" and item.operator == "in" and item.value == [2] for item in query.filters)
    assert "email" not in payload["items"][0]["user"]
    assert payload["items"][0]["id"] == 8


def test_history_handler_uses_ticket_user_id_not_operator_identity():
    ctx = {
        "db": MagicMock(),
        "user_context": _ctx(operator=True, user_id=9),
        "business_id": None,
    }
    with patch(
        "app.services.support.support_dashboard_service.SupportDashboardService.get_user_ticket_history",
        return_value=[{"id": 1}],
    ) as history:
        payload = get_user_support_ticket_history_handler({"ticket_user_id": 44, "take": 5}, ctx)
    history.assert_called_once()
    assert history.call_args.args[0] == 44
    assert payload["items"] == [{"id": 1}]


def test_reply_handler_sends_public_operator_reply():
    actor = _ctx(operator=True, user_id=9)
    ctx = {"db": MagicMock(), "user_context": actor, "business_id": None}
    import app.services.support.operator_ticket_actions as ticket_actions

    with patch.object(
        ticket_actions,
        "reply_as_operator",
        return_value={"id": 21, "is_internal": False},
    ) as reply:
        payload = reply_support_ticket_handler({"ticket_id": 12, "content": "پاسخ اپراتور"}, ctx)
    reply.assert_called_once()
    kwargs = reply.call_args.kwargs
    assert kwargs["ticket_id"] == 12
    assert kwargs["actor_id"] == 9
    assert kwargs["is_internal"] is False
    assert kwargs["content"] == "پاسخ اپراتور"
    assert payload["id"] == 21


def test_create_support_connection_grants_both_scopes_and_platform_prefix():
    db = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.count.return_value = 0
    db.query.return_value = query
    created = {}

    def add(row):
        created["row"] = row

    def refresh(row):
        row.id = 15
        if row.created_at is None:
            row.created_at = datetime.utcnow()

    db.add.side_effect = add
    db.refresh.side_effect = refresh
    ctx = _ctx(operator=True, user_id=9)
    with patch(
        "app.services.ai.ai_mcp_support_connections.generate_api_key",
        return_value=("mcp_sup_secret", "hash"),
    ):
        payload = create_support_connection(db, ctx, name="اتصال تست", resource="https://api.example/api/v1/ai/mcp/support")
    row = created["row"]
    assert row.key_type == SUPPORT_MCP_KEY_TYPE
    assert row.business_id is None
    assert row.mcp_tool_permissions is None
    assert SUPPORT_MCP_BEARER_PREFIX == "mcp_sup_"
    assert payload["token"].startswith(SUPPORT_MCP_BEARER_PREFIX)
    assert SUPPORT_MCP_READ_SCOPE in payload["scopes"]
    assert SUPPORT_MCP_WRITE_SCOPE in payload["scopes"]
    assert payload["channel"] == "support"
    assert payload["token_once"] is True


def test_operator_cannot_revoke_another_operators_support_connection():
    db = MagicMock()
    row = SimpleNamespace(
        id=3,
        user_id=99,
        name="دیگر",
        scopes='["ai:tools:read","ai:tools:write"]',
        created_at=datetime.utcnow(),
        expires_at=datetime.utcnow() + timedelta(days=10),
        last_used_at=None,
        revoked_at=None,
        key_type=SUPPORT_MCP_KEY_TYPE,
        oauth_grant_id=None,
        oauth_client_id=None,
        mcp_tool_permissions=None,
    )
    query = MagicMock()
    query.filter.return_value = query
    query.first.return_value = row
    db.query.return_value = query
    ctx = _ctx(operator=True, superadmin=False, user_id=9)
    with pytest.raises(ApiError) as exc:
        revoke_support_connection(db, ctx, 3)
    assert exc.value.code == "FORBIDDEN"


def test_superadmin_lists_all_support_connections():
    now = datetime.utcnow()
    rows = [
        SimpleNamespace(
            id=1,
            user_id=9,
            name="مال من",
            scopes='["ai:tools:read","ai:tools:write"]',
            created_at=now,
            expires_at=now + timedelta(days=10),
            last_used_at=None,
            revoked_at=None,
            oauth_grant_id=None,
            oauth_client_id=None,
            mcp_tool_permissions=None,
        ),
        SimpleNamespace(
            id=2,
            user_id=44,
            name="اپراتور دیگر",
            scopes='["ai:tools:read","ai:tools:write"]',
            created_at=now,
            expires_at=now + timedelta(days=10),
            last_used_at=None,
            revoked_at=None,
            oauth_grant_id=None,
            oauth_client_id=None,
            mcp_tool_permissions=None,
        ),
    ]
    db = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.order_by.return_value.all.return_value = rows
    db.query.side_effect = lambda model: query if model.__name__ == "ApiKey" else MagicMock(
        filter=lambda *a, **k: SimpleNamespace(all=lambda: [
            SimpleNamespace(id=9, first_name="اپراتور", last_name="یک", email="a@x.ir"),
            SimpleNamespace(id=44, first_name="اپراتور", last_name="دو", email="b@x.ir"),
        ])
    )
    items = list_support_connections(db, _ctx(superadmin=True, user_id=1))
    assert {item["id"] for item in items} == {1, 2}
    assert all(item["channel"] == "support" for item in items)
    assert all(item["client_kind"] == "manual" for item in items)


def test_search_assigned_to_me_filters_current_operator():
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = []
    ctx = {
        "db": db,
        "user_context": _ctx(operator=True, user_id=9),
        "business_id": None,
    }
    with patch(
        "app.services.ai.ai_function_extensions_mcp_support._last_message_previews",
        return_value={},
    ), patch(
        "adapters.db.repositories.support.ticket_repository.TicketRepository.get_operator_tickets",
        return_value=([], 0),
    ) as search:
        search_support_tickets_handler({"assigned_to_me": True}, ctx)
    query = search.call_args.args[0]
    assert any(
        item.property == "assigned_operator_id" and item.value == 9
        for item in query.filters
    )


def test_update_status_does_not_reassign_when_operator_omitted():
    from app.services.ai.ai_function_extensions_mcp_support import update_support_ticket_status_handler
    import app.services.support.operator_ticket_actions as ticket_actions

    actor = _ctx(operator=True, user_id=9)
    ctx = {"db": MagicMock(), "user_context": actor, "business_id": None}
    with patch.object(
        ticket_actions,
        "update_status",
        return_value={"id": 12, "status_id": 3},
    ) as update:
        update_support_ticket_status_handler({"ticket_id": 12, "status_id": 3}, ctx)
    assert update.call_args.kwargs["assigned_operator_id"] is None


def test_support_oauth_resource_is_not_business_mcp():
    from adapters.api.v1.ai.mcp_oauth import mcp_resource_channel

    request = MagicMock()
    request.url_for.side_effect = lambda name: SimpleNamespace(
        path="/api/v1/ai/mcp" if name == "mcp_jsonrpc_endpoint" else "/api/v1/ai/mcp/support"
    )
    with patch("adapters.api.v1.ai.mcp_oauth._base_url", return_value="https://api.hesabix.ir"):
        assert mcp_resource_channel("https://api.hesabix.ir/api/v1/ai/mcp/support", request) == "support"
        assert mcp_resource_channel("https://api.hesabix.ir/api/v1/ai/mcp", request) == "business"
        assert mcp_resource_channel("https://api.hesabix.ir/other", request) is None


def test_operator_oauth_on_chatgpt_business_resource_is_support():
    from adapters.api.v1.ai.mcp_oauth import _oauth_channel_for_user

    request = MagicMock()
    request.url_for.side_effect = lambda name: SimpleNamespace(
        path="/api/v1/ai/mcp" if name == "mcp_jsonrpc_endpoint" else "/api/v1/ai/mcp/support"
    )
    resource = "https://hsxn.hesabix.ir/api/v1/ai/mcp"
    with patch("adapters.api.v1.ai.mcp_oauth._base_url", return_value="https://hsxn.hesabix.ir"):
        assert _oauth_channel_for_user(resource, request, _ctx(operator=True)) == "support"
        assert _oauth_channel_for_user(resource, request, _ctx(superadmin=True, operator=False)) == "support"
        assert _oauth_channel_for_user(
            resource, request, _ctx(operator=False, superadmin=False)
        ) == "business"
        assert _oauth_channel_for_user(
            "https://hsxn.hesabix.ir/api/v1/ai/mcp/support",
            request,
            _ctx(operator=True),
        ) == "support"


def test_business_mcp_endpoint_accepts_support_oauth_bearer():
    from adapters.api.v1.ai.mcp import get_mcp_context

    request = MagicMock()
    request.headers = {
        "authorization": "Bearer mcp_sup_abc",
        "accept-language": "en",
    }
    request.state.diagnostic_request_id = "d1"
    request.url.path = "/api/v1/ai/mcp"
    support_ctx = _ctx(operator=True)
    with patch(
        "adapters.api.v1.ai.mcp.authenticate_support_mcp_bearer",
        return_value=support_ctx,
    ) as auth, patch(
        "adapters.api.v1.ai.mcp._resource",
        return_value="https://hsxn.hesabix.ir/api/v1/ai/mcp",
    ), patch(
        "adapters.api.v1.ai.mcp._base_url",
        return_value="https://hsxn.hesabix.ir",
    ):
        result = get_mcp_context(request, MagicMock())
    assert result is support_ctx
    auth.assert_called_once()
    assert auth.call_args.args[2] == "https://hsxn.hesabix.ir/api/v1/ai/mcp"


def test_support_protected_resource_metadata_advertises_support_url():
    from adapters.api.v1.ai.mcp_oauth import protected_resource_metadata

    request = MagicMock()
    request.url_for.side_effect = lambda name: SimpleNamespace(
        path="/api/v1/ai/mcp" if name == "mcp_jsonrpc_endpoint" else "/api/v1/ai/mcp/support"
    )
    with patch("adapters.api.v1.ai.mcp_oauth._base_url", return_value="https://api.hesabix.ir"), patch(
        "adapters.api.v1.ai.mcp_oauth._issuer", return_value="https://api.hesabix.ir"
    ):
        payload = protected_resource_metadata(request, resource_path="api/v1/ai/mcp/support")
    assert payload["resource"] == "https://api.hesabix.ir/api/v1/ai/mcp/support"


def test_support_mcp_filters_oauth_tool_permissions():
    ctx = _ctx(operator=True)
    ctx.mcp_tool_permissions = {"search_support_tickets", "get_support_ticket"}
    _registry, definitions = mcp_support_visible_definitions(MagicMock(), ctx)
    assert _tool_names(definitions) == {"search_support_tickets", "get_support_ticket"}


def test_list_operators_omits_email():
    from app.services.ai.ai_function_extensions_mcp_support import list_support_operators_handler

    op = SimpleNamespace(id=4, first_name="علی", last_name="رضایی", email="hidden@x.ir")
    with patch(
        "adapters.db.repositories.user_repo.UserRepository.get_support_operators",
        return_value=[op],
    ):
        payload = list_support_operators_handler({}, {"db": MagicMock(), "user_context": _ctx()})
    assert payload["items"][0]["id"] == 4
    assert "email" not in payload["items"][0]


def test_support_authorization_html_keeps_client_markup_and_skips_business():
    from adapters.api.v1.ai.mcp_oauth import _authorization_html

    html_body = _authorization_html(
        "rid",
        "ChatGPT",
        False,
        locale="en",
        channel="support",
    )
    assert '<span class="client">ChatGPT</span>' in html_body
    assert "&lt;span class=\"client\"" not in html_body
    assert 'mcpChannel="support"' in html_body
    assert "grantChannel=mcpChannel" in html_body
    assert "grantChannel=consent.channel||mcpChannel" in html_body
    assert 'id="grantAll"' in html_body
    assert 'id="grantNone"' in html_body
    assert "Support desk connection" in html_body
    assert "not bound to a customer business" in html_body


def test_support_oauth_rejects_non_operator_with_explicit_code():
    from adapters.api.v1.ai.mcp_oauth import _require_support_operator

    ctx = _ctx(operator=False, superadmin=False)
    with pytest.raises(ApiError) as raised:
        _require_support_operator(ctx)
    assert raised.value.code == "MCP_OAUTH_NOT_OPERATOR"
    assert raised.value.status_code == 403


_PNG_1PX = __import__("base64").b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _attachment_row(**overrides):
    data = dict(
        id=3,
        ticket_id=12,
        message_id=8,
        original_name="shot.png",
        mime_type="image/png",
        size_bytes=len(_PNG_1PX),
        created_at=None,
        file_storage_id="11111111-1111-1111-1111-111111111111",
    )
    data.update(overrides)
    return SimpleNamespace(**data)


def test_get_support_ticket_attachment_returns_image_content():
    from app.services.ai.ai_function_extensions_mcp_support import (
        MCP_CONTENT_KEY,
        get_support_ticket_attachment_handler,
    )

    attachment = _attachment_row()
    storage = MagicMock()
    storage.download_file = AsyncMock(
        return_value={"content": _PNG_1PX, "filename": "shot.png", "mime_type": "image/png"}
    )
    service = MagicMock()
    service.get_download_for_operator.return_value = (attachment, storage)
    with patch(
        "app.services.support.support_attachment_service.SupportAttachmentService",
        return_value=service,
    ):
        result = get_support_ticket_attachment_handler(
            {"attachment_id": 3},
            {"db": MagicMock(), "user_context": _ctx()},
        )
    assert result["preview_kind"] == "image"
    assert result[MCP_CONTENT_KEY][0]["type"] == "image"
    assert result[MCP_CONTENT_KEY][0]["mimeType"].startswith("image/")


def test_get_support_ticket_attachment_extracts_plain_text():
    from app.services.ai.ai_function_extensions_mcp_support import (
        MCP_CONTENT_KEY,
        get_support_ticket_attachment_handler,
    )

    attachment = _attachment_row(original_name="note.txt", mime_type="text/plain", size_bytes=5)
    storage = MagicMock()
    storage.download_file = AsyncMock(
        return_value={"content": b"hello", "filename": "note.txt", "mime_type": "text/plain"}
    )
    service = MagicMock()
    service.get_download_for_operator.return_value = (attachment, storage)
    with patch(
        "app.services.support.support_attachment_service.SupportAttachmentService",
        return_value=service,
    ):
        result = get_support_ticket_attachment_handler(
            {"attachment_id": 3},
            {"db": MagicMock(), "user_context": _ctx()},
        )
    assert result["preview_kind"] == "text"
    assert "hello" in result[MCP_CONTENT_KEY][0]["text"]


def test_support_mcp_tool_result_passes_image_blocks():
    from app.services.ai.ai_function_extensions_mcp_support import MCP_CONTENT_KEY
    from app.services.ai.ai_mcp_support_service import _tool_result_payload

    payload = _tool_result_payload(
        {
            "id": 3,
            "preview_kind": "image",
            MCP_CONTENT_KEY: [{"type": "image", "data": "abc", "mimeType": "image/png"}],
        },
        modern=False,
    )
    types = [block["type"] for block in payload["content"]]
    assert types == ["text", "image"]
    assert payload["content"][1]["data"] == "abc"


def test_upload_support_ticket_attachment_uses_operator_bytes_api():
    from app.services.ai.ai_function_extensions_mcp_support import (
        upload_support_ticket_attachment_handler,
    )

    saved = _attachment_row(original_name="error.log", mime_type="text/plain")
    service = MagicMock()
    service.upload_bytes_for_operator = AsyncMock(return_value=saved)
    with patch(
        "app.services.support.support_attachment_service.SupportAttachmentService",
        return_value=service,
    ):
        result = upload_support_ticket_attachment_handler(
            {
                "ticket_id": 12,
                "filename": "error.log",
                "mime_type": "text/plain",
                "content_base64": "aGVsbG8=",
            },
            {"db": MagicMock(), "user_context": _ctx()},
        )
    assert result["id"] == 3
    assert result["attached"] is False
    service.upload_bytes_for_operator.assert_awaited_once()
