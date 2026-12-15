from app.services.woocommerce_integration_service import (
    _normalize_settings,
    get_saved_default_project_id,
)


def test_normalize_settings_keeps_default_project_id():
    out = _normalize_settings({"default_project_id": 15}, {"store_base_url": "", "bridge_token": ""})
    assert out["default_project_id"] == 15


def test_normalize_settings_can_clear_default_project_id():
    out = _normalize_settings(
        {"default_project_id": None},
        {"store_base_url": "", "bridge_token": "", "default_project_id": 15},
    )
    assert out["default_project_id"] is None


def test_mcp_woo_update_schema_includes_default_project_id():
    from app.services.ai.ai_function_extensions_mcp_connectors import WOO_UPDATE

    props = WOO_UPDATE["properties"]
    assert "default_project_id" in props
    assert props["default_project_id"]["type"] == ["integer", "null"]


def test_get_saved_default_project_id_reads_plugin_extra(monkeypatch):
    from unittest.mock import MagicMock
    from adapters.db.models.marketplace import MarketplacePlugin
    from app.services import woocommerce_integration_service as svc

    db = MagicMock()
    plugin = MagicMock()
    plugin.id = 3
    plugin_query = MagicMock()
    plugin_query.filter.return_value.first.return_value = plugin

    def _query_side(model):
        if model is MarketplacePlugin:
            return plugin_query
        return MagicMock()

    db.query.side_effect = _query_side
    row = MagicMock()
    row.extra_info = '{"woocommerce_hesabix": {"default_project_id": 8}}'
    monkeypatch.setattr(svc, "get_business_plugin_row", lambda *_args, **_kwargs: row)
    assert get_saved_default_project_id(db, 1) == 8
