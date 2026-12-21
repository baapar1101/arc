from types import SimpleNamespace
from unittest.mock import MagicMock

from adapters.db.models.project import Project
from adapters.db.models.quick_sales_settings import QuickSalesSetting
from app.core.responses import ApiError
from app.services.invoice_service import resolve_invoice_project_id
import pytest


def test_explicit_project_id_is_validated():
    db = MagicMock()
    project_query = MagicMock()
    project_query.filter.return_value.first.return_value = SimpleNamespace(id=4)

    def _query_side(model):
        if model is Project:
            return project_query
        return MagicMock()

    db.query.side_effect = _query_side
    assert resolve_invoice_project_id(db, 1, {"project_id": 4}, {}) == 4


def test_explicit_missing_project_raises():
    db = MagicMock()
    project_query = MagicMock()
    project_query.filter.return_value.first.return_value = None
    db.query.return_value = project_query
    with pytest.raises(ApiError) as exc:
        resolve_invoice_project_id(db, 1, {"project_id": 4}, {})
    assert exc.value.code == "PROJECT_NOT_FOUND"


def test_quick_sale_uses_settings_default_project():
    db = MagicMock()
    settings_query = MagicMock()
    settings_query.filter.return_value.first.return_value = SimpleNamespace(default_project_id=11)
    project_query = MagicMock()
    project_query.filter.return_value.first.return_value = SimpleNamespace(id=11)

    def _query_side(model):
        if model is QuickSalesSetting:
            return settings_query
        if model is Project:
            return project_query
        return MagicMock()

    db.query.side_effect = _query_side
    assert resolve_invoice_project_id(db, 2, {}, {"quick_sale": True}) == 11


def test_woocommerce_uses_saved_default_project(monkeypatch):
    monkeypatch.setattr(
        "app.services.woocommerce_integration_service.get_saved_default_project_id",
        lambda _db, _bid: 22,
    )
    db = MagicMock()
    project_query = MagicMock()
    project_query.filter.return_value.first.return_value = SimpleNamespace(id=22)
    db.query.return_value = project_query
    assert resolve_invoice_project_id(db, 3, {}, {"source": "woocommerce"}) == 22


def test_stale_channel_default_is_ignored():
    db = MagicMock()
    settings_query = MagicMock()
    settings_query.filter.return_value.first.return_value = SimpleNamespace(default_project_id=11)
    project_query = MagicMock()
    project_query.filter.return_value.first.return_value = None

    def _query_side(model):
        if model is QuickSalesSetting:
            return settings_query
        if model is Project:
            return project_query
        return MagicMock()

    db.query.side_effect = _query_side
    assert resolve_invoice_project_id(db, 2, {}, {"quick_sale": True}) is None
