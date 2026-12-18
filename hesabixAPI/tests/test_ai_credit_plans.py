from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from app.core.responses import ApiError
from app.services.ai.ai_credit_meter import (
    assert_credit_available,
    plan_credit_caps,
    tokens_to_credits,
)
from app.services.ai.ai_credit_windows import daily_window, monthly_window, weekly_window
from app.services.ai.ai_entitlement import resolve_ai_subscription
from app.services.parsian_gateway import AI_ORDER_BASE, decode_order_id, make_order_id


def test_tokens_to_credits_uses_model_multipliers():
    credits = tokens_to_credits(1500, 500, Decimal("2"), Decimal("4"))
    assert credits == Decimal("5.0000")


def test_plan_credit_caps_treat_zero_as_unlimited():
    plan = SimpleNamespace(daily_credits=0, weekly_credits=None, monthly_credits=120)
    assert plan_credit_caps(plan) == {"daily": None, "weekly": None, "monthly": 120}


def test_tehran_windows_start_on_local_boundaries():
    now = datetime(2026, 12, 18, 10, 30, tzinfo=ZoneInfo("Asia/Tehran"))
    daily_start, daily_end, daily_key = daily_window(now)
    weekly_start, weekly_end, weekly_key = weekly_window(now)
    monthly_start, monthly_end, monthly_key = monthly_window(now)

    assert daily_start.hour == 0
    assert daily_key == "2026-12-18"
    assert (daily_end - daily_start).days == 1
    # 18 Dec 2026 is Friday; week starts Saturday 12 Dec.
    assert weekly_key == "2026-12-12"
    assert weekly_start.weekday() == 5
    assert (weekly_end - weekly_start).days == 7
    assert monthly_key.startswith("1405-")
    assert monthly_start < now < monthly_end


def test_paid_plan_does_not_fall_back_to_free_when_limited():
    plan = SimpleNamespace(daily_credits=10, weekly_credits=20, monthly_credits=30)
    db = MagicMock()
    progress = {
        "windows": {
            "daily": {
                "used": 10,
                "limit": 10,
                "remaining": 0,
                "capped": True,
                "reset_at": "2026-12-19T00:00:00+03:30",
            },
            "weekly": {"used": 10, "limit": 20, "remaining": 10, "capped": True, "reset_at": ""},
            "monthly": {"used": 10, "limit": 30, "remaining": 20, "capped": True, "reset_at": ""},
        },
        "blocked_window": "daily",
        "timezone": "Asia/Tehran",
    }
    with patch("app.services.ai.ai_credit_meter.credit_progress", return_value=progress):
        try:
            assert_credit_available(db, user_id=1, plan=plan, needed=Decimal("1"))
            raised = False
        except ApiError as exc:
            raised = True
            details = exc.detail["error"]["details"] if isinstance(exc.detail, dict) else {}
            assert details.get("window") == "daily"
    assert raised


def test_entitlement_prefers_paid_over_free():
    paid_plan = SimpleNamespace(plan_type="subscription", is_system_free=False)
    paid = SimpleNamespace(plan=paid_plan, is_active=True)
    db = MagicMock()
    with patch("app.services.ai.ai_entitlement.get_business_byok_subscription", return_value=None), patch(
        "app.services.ai.ai_entitlement.get_user_paid_subscription", return_value=paid
    ), patch("app.services.ai.ai_entitlement.get_or_create_free_subscription") as free:
        result = resolve_ai_subscription(db, user_id=7, business_id=3, create_free=True)
    assert result is paid
    free.assert_not_called()


def test_entitlement_uses_implicit_free_when_no_paid_plan():
    free_sub = SimpleNamespace(plan=SimpleNamespace(plan_type="free", is_system_free=True))
    db = MagicMock()
    with patch("app.services.ai.ai_entitlement.get_business_byok_subscription", return_value=None), patch(
        "app.services.ai.ai_entitlement.get_user_paid_subscription", return_value=None
    ), patch(
        "app.services.ai.ai_entitlement.get_or_create_free_subscription", return_value=free_sub
    ):
        result = resolve_ai_subscription(db, user_id=7, business_id=3, create_free=True)
    assert result is free_sub


def test_parsian_ai_order_namespace():
    oid = make_order_id("ai", 42)
    assert oid == AI_ORDER_BASE + 42
    assert decode_order_id(oid) == ("ai", 42)
