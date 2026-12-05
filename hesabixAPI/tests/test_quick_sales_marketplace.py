from contextlib import nullcontext
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from adapters.api.v1 import quick_sales
from adapters.db import session
from adapters.db.repositories.business_permission_repo import BusinessPermissionRepository
from app.core import permissions, quick_sales_plugin_dependency
from app.core.auth_dependency import get_current_user
from app.core.responses import ApiError
from app.services import digipay_service
from app.services.ai.ai_function_extensions_mcp_quick_sales import (
    create_quick_sales_stock_correction_handler,
    enqueue_quick_sale_handler,
)

invoices = import_module("adapters.api.v1.invoices")


@pytest.fixture
def http(monkeypatch):
    db = Mock()
    access = Mock(side_effect=lambda _, business_id, _code: business_id == 7)
    monkeypatch.setattr(quick_sales_plugin_dependency, "is_plugin_active", access)
    ctx = SimpleNamespace(
        can_access_business=lambda business_id: business_id in {7, 8},
        is_superadmin=lambda: False,
        is_business_owner=lambda business_id: business_id == 7,
        get_user_id=lambda: 12,
    )
    monkeypatch.setattr(permissions, "get_current_user", lambda *_: ctx)
    monkeypatch.setattr(session, "get_db_session", lambda: nullcontext(db))
    app = FastAPI()
    app.include_router(quick_sales.router)
    app.include_router(invoices.router)
    app.dependency_overrides[get_current_user] = lambda: ctx
    app.dependency_overrides[session.get_db] = lambda: db
    with TestClient(app) as client:
        yield client, access, ctx


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/settings"),
        ("put", "/settings"),
        ("get", "/invoices/jobs"),
        ("post", "/invoices"),
        ("post", "/payment-buttons"),
        ("post", "/stock-corrections"),
        ("post", "/stock-discrepancies/1/resolve"),
    ],
)
def test_quick_sales_routes_reject_unlicensed_business(http, method, path):
    client, _, _ = http
    kwargs = {} if method == "get" else {"json": {}}
    response = client.request(method, f"/businesses/8/quick-sales{path}", **kwargs)
    assert response.status_code == 403
    assert "QUICK_SALES_PLUGIN_NOT_ACTIVE" in response.text


def test_license_does_not_grant_membership_or_settings_permission(http, monkeypatch):
    client, access, ctx = http
    settings = Mock(return_value={})
    monkeypatch.setattr(quick_sales, "get_quick_sales_settings", settings)
    assert client.get("/businesses/7/quick-sales/settings").status_code == 200
    assert client.get("/businesses/9/quick-sales/settings").status_code == 403
    assert all(call.args[1] != 9 for call in access.call_args_list)
    ctx.is_business_owner = lambda _: False
    monkeypatch.setattr(BusinessPermissionRepository, "get_by_user_and_business", lambda *_: None)
    assert client.put("/businesses/7/quick-sales/settings", json={}).status_code == 403
    settings.assert_called_once()


def test_shared_invoice_route_checks_license_only_for_quick_sale(http, monkeypatch):
    client, access, ctx = http
    ctx.is_business_owner = lambda _: True
    create = Mock(return_value={"id": 37})
    monkeypatch.setattr(invoices, "create_invoice", create)
    monkeypatch.setattr(invoices, "_user_can_select_fx_rate_for_business", lambda *_: False)
    monkeypatch.setattr(invoices, "user_can_change_invoice_unit_price", lambda *_: False)
    monkeypatch.setattr(invoices, "user_can_confirm_expired_sale", lambda *_: False)
    path = "/invoices/business/8"
    sale = {"invoice_type": "invoice_sales"}
    assert client.post(path, json=sale).status_code == 200
    access.assert_not_called()
    extra = {"quick_sale": True, "quick_sale_request_id": "test-marketplace-001"}
    response = client.post(path, json=sale | {"extra_info": extra})
    assert response.status_code == 403
    response = client.post(path, json=sale | {"extra_info": extra | {"quick_sale": "true"}})
    assert response.status_code == 400
    create.assert_called_once()


@pytest.mark.parametrize(
    "handler", [enqueue_quick_sale_handler, create_quick_sales_stock_correction_handler]
)
def test_mcp_actions_check_tenant_license_before_doing_work(monkeypatch, handler):
    access = Mock(return_value=False)
    monkeypatch.setattr(quick_sales_plugin_dependency, "is_plugin_active", access)
    db = Mock()
    with pytest.raises(ValueError, match="QUICK_SALES_PLUGIN_NOT_ACTIVE"):
        handler({"business_id": 7}, {"db": db, "business_id": 8})
    access.assert_called_once_with(db, 8, "quick_sales")
    assert not db.mock_calls


@pytest.mark.parametrize("method", ["create_ticket", "record_manual_purchase"])
def test_digipay_quick_sale_is_denied_before_creating_any_purchase(monkeypatch, method):
    monkeypatch.setattr(digipay_service, "ensure_digipay_plugin_active", Mock())
    monkeypatch.setattr(quick_sales_plugin_dependency, "is_plugin_active", lambda *_: False)
    settings = Mock()
    monkeypatch.setattr(digipay_service, "ensure_settings_row", settings)
    kwargs = {"callback_url": "https://example.test/callback"} if method == "create_ticket" else {}
    db = Mock()
    with pytest.raises(ApiError) as exc:
        getattr(digipay_service, method)(db, 8, 12, {"source": "quick_sales"}, **kwargs)
    assert exc.value.code == "QUICK_SALES_PLUGIN_NOT_ACTIVE"
    settings.assert_not_called()
    assert not db.mock_calls
