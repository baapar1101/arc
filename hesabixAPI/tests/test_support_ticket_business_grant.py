from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.responses import ApiError
from app.services.ai.ai_channel_policy import CHANNEL_TICKET_READ_TOOLS
from app.services.ai.ticket_business_ai_access import (
    GRANT_PROMPT_MISSING,
    resolve_ticket_suggest_business_tools,
    run_granted_read_tool,
)
from app.services.support.ticket_business_grant_service import (
    GRANT_STATUS_ACTIVE,
    default_scopes,
    grant_to_dict,
)


def test_default_scopes_are_ticket_read_allowlist():
    scopes = default_scopes()
    assert set(scopes) == set(CHANNEL_TICKET_READ_TOOLS)
    assert "create_invoice" not in scopes


def test_grant_to_dict_without_grant():
    payload = grant_to_dict(None, include_candidates=True, candidates=[{"id": 1, "name": "الف"}])
    assert payload["can_read"] is False
    assert payload["grant"] is None
    assert payload["candidate_businesses"] == [{"id": 1, "name": "الف"}]


def test_grant_to_dict_active_does_not_include_documents():
    grant = SimpleNamespace(
        id=3,
        ticket_id=9,
        business_id=12,
        status=GRANT_STATUS_ACTIVE,
        requested_by_operator_id=8,
        granted_by_user_id=4,
        scopes=["search_invoices"],
        created_at=None,
        decided_at=None,
        revoked_at=None,
        expires_at=None,
        business=SimpleNamespace(name="فروشگاه تست"),
    )
    payload = grant_to_dict(grant)
    assert payload["can_read"] is True
    assert payload["business_name"] == "فروشگاه تست"
    assert "items" not in payload
    assert "invoices" not in payload


def test_run_granted_read_tool_rejects_write_and_unlisted_tools():
    with pytest.raises(ApiError) as write_exc:
        run_granted_read_tool(MagicMock(), 1, "create_invoice", {}, MagicMock())
    assert write_exc.value.code == "BUSINESS_ACCESS_DENIED"
    with pytest.raises(ApiError) as other_exc:
        run_granted_read_tool(MagicMock(), 1, "search_support_tickets", {}, MagicMock())
    assert other_exc.value.code == "BUSINESS_ACCESS_DENIED"


def test_run_granted_read_tool_requires_active_grant_even_for_superadmin_operator():
    operator = MagicMock()
    operator.is_superadmin.return_value = True
    operator.get_user_id.return_value = 1
    with patch(
        "app.services.ai.ticket_business_ai_access.TicketBusinessGrantService"
    ) as svc_cls:
        svc_cls.return_value.require_active_grant.side_effect = ApiError(
            "BUSINESS_GRANT_REQUIRED",
            "BUSINESS_GRANT_REQUIRED",
            http_status=403,
        )
        with pytest.raises(ApiError) as exc:
            run_granted_read_tool(
                MagicMock(),
                44,
                "search_invoices",
                {"search": "فاکتور"},
                {"user_context": operator},
            )
    assert exc.value.code == "BUSINESS_GRANT_REQUIRED"


def test_run_granted_read_tool_pins_owner_and_grant_business():
    grant = SimpleNamespace(
        id=5,
        business_id=42,
        scopes=list(CHANNEL_TICKET_READ_TOOLS),
        status=GRANT_STATUS_ACTIVE,
    )
    owner_ctx = MagicMock()
    owner_ctx.get_calendar_type.return_value = "jalali"
    owner_ctx.get_user_id.return_value = 7
    owner_ctx.is_superadmin.return_value = False
    operator = MagicMock()
    operator.get_user_id.return_value = 99
    ticket = SimpleNamespace(id=9, user_id=7)
    captured = {}

    def fake_call(name, args, context):
        captured["name"] = name
        captured["args"] = args
        captured["context"] = context
        return {"items": [{"id": 1, "business_id": 42}]}

    with patch(
        "app.services.ai.ticket_business_ai_access.TicketBusinessGrantService"
    ) as svc_cls, patch(
        "app.services.ai.ticket_business_ai_access.build_owner_auth_context",
        return_value=owner_ctx,
    ), patch(
        "app.services.ai.function_registry.registry"
    ) as registry:
        registry.get_function.return_value = SimpleNamespace(requires_approval=False, is_readonly=True)
        registry.call_function.side_effect = fake_call
        svc = svc_cls.return_value
        svc.require_active_grant.return_value = grant
        svc.access.get_operator_ticket.return_value = ticket
        result = run_granted_read_tool(
            MagicMock(),
            9,
            "search_invoices",
            {"ticket_id": 9, "business_id": 77, "search": "الف"},
            {"user_context": operator},
        )
    assert result["items"][0]["business_id"] == 42
    assert captured["name"] == "search_invoices"
    assert captured["args"]["business_id"] == 42
    assert "ticket_id" not in captured["args"]
    assert captured["context"]["user_context"] is owner_ctx
    assert captured["context"]["session_business_id"] == 42
    assert captured["context"]["support_operator_id"] == 99


def test_run_granted_read_tool_rejects_scope_outside_grant():
    grant = SimpleNamespace(id=5, business_id=42, scopes=["get_business_info"], status=GRANT_STATUS_ACTIVE)
    with patch(
        "app.services.ai.ticket_business_ai_access.TicketBusinessGrantService"
    ) as svc_cls:
        svc_cls.return_value.require_active_grant.return_value = grant
        with pytest.raises(ApiError) as exc:
            run_granted_read_tool(MagicMock(), 1, "search_invoices", {}, MagicMock())
    assert exc.value.code == "BUSINESS_ACCESS_DENIED"


def test_run_granted_read_tool_stops_after_revoke():
    with patch(
        "app.services.ai.ticket_business_ai_access.TicketBusinessGrantService"
    ) as svc_cls:
        svc_cls.return_value.require_active_grant.side_effect = ApiError(
            "BUSINESS_GRANT_REQUIRED",
            "BUSINESS_GRANT_REQUIRED",
            http_status=403,
        )
        with pytest.raises(ApiError) as exc:
            run_granted_read_tool(
                MagicMock(),
                9,
                "search_invoices",
                {"search": "فاکتور"},
                {"user_context": MagicMock()},
            )
    assert exc.value.code == "BUSINESS_GRANT_REQUIRED"


def test_resolve_ticket_suggest_tools_empty_without_grant():
    ticket = SimpleNamespace(id=3, title="تیکت", description="شرح")
    ai_service = MagicMock()
    with patch(
        "app.services.ai.ticket_business_ai_access.TicketBusinessGrantService"
    ) as svc_cls:
        svc_cls.return_value.get_active_grant.return_value = None
        tools, owner_ctx, business_id, prompt = resolve_ticket_suggest_business_tools(
            MagicMock(),
            ticket,
            MagicMock(),
            use_business_info=True,
            ai_service=ai_service,
        )
    assert tools == []
    assert owner_ctx is None
    assert business_id is None
    assert prompt == GRANT_PROMPT_MISSING
    ai_service.get_available_functions.assert_not_called()


def test_resolve_ticket_suggest_tools_filters_to_grant_scopes():
    from app.services.ai.ticket_business_ai_access import GRANT_PROMPT_ACTIVE

    ticket = SimpleNamespace(id=3, title="تیکت", description="شرح", user_id=7)
    grant = SimpleNamespace(id=5, business_id=42, scopes=["search_invoices"], status=GRANT_STATUS_ACTIVE)
    owner_ctx = MagicMock()
    owner_ctx.get_calendar_type.return_value = "jalali"
    ai_service = MagicMock()
    ai_service.get_available_functions.return_value = [
        {"type": "function", "function": {"name": "search_invoices"}},
        {"type": "function", "function": {"name": "create_invoice"}},
        {"type": "function", "function": {"name": "get_business_info"}},
    ]
    with patch(
        "app.services.ai.ticket_business_ai_access.TicketBusinessGrantService"
    ) as svc_cls, patch(
        "app.services.ai.ticket_business_ai_access.build_owner_auth_context",
        return_value=owner_ctx,
    ):
        svc_cls.return_value.get_active_grant.return_value = grant
        tools, ctx, business_id, prompt = resolve_ticket_suggest_business_tools(
            MagicMock(),
            ticket,
            MagicMock(),
            use_business_info=True,
            ai_service=ai_service,
        )
    names = {(item.get("function") or {}).get("name") for item in tools}
    assert names == {"search_invoices"}
    assert ctx is owner_ctx
    assert business_id == 42
    assert prompt == GRANT_PROMPT_ACTIVE
    kwargs = ai_service.get_available_functions.call_args.kwargs
    assert kwargs["session_business_id"] == 42
    assert kwargs["tool_user_context"] is owner_ctx
    assert kwargs["channel"] == "ticket"
