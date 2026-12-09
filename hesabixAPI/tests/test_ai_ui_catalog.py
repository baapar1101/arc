from app.services.ai.ai_ui_catalog import (
    build_guide_plan,
    get_ui_location,
    search_ui_locations,
)


def test_profit_query_finds_pnl_or_settings():
    matches = search_ui_locations("محاسبه سود")
    ids = [item.id for item in matches]
    assert "report.pnl_period" in ids
    assert "settings.invoice_profit_method" in ids
    assert matches[0].id in {
        "report.pnl_period",
        "settings.invoice_profit_method",
        "report.pnl_cumulative",
    }


def test_guide_plan_has_navigate_and_highlight():
    plan = build_guide_plan(query="گزارش سود و زیان", mode="guide")
    assert plan["ok"] is True
    assert plan["client_action"] == "ui_coach"
    steps = plan["plan"]["steps"]
    actions = [step["action"] for step in steps]
    assert "open_menu" in actions
    assert "navigate" in actions
    assert "highlight" in actions
    assert plan["plan"]["location"]["path"] == "reports/pnl-period"
    nav_paths = [step.get("path") for step in steps if step.get("action") == "navigate"]
    assert "reports" in nav_paths
    highlight_targets = [
        step.get("target_id")
        for step in steps
        if step.get("action") == "highlight"
    ]
    assert highlight_targets.count("report.pnl_period") == 1


def test_exact_target_id():
    loc = get_ui_location("settings.invoice_profit_method")
    assert loc is not None
    assert loc.path == "settings/business"
    plan = build_guide_plan(query="", target_id="settings.invoice_profit_method")
    assert plan["plan"]["target_id"] == "settings.invoice_profit_method"
