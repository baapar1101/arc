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


def test_daily_window_key_changes_after_tehran_midnight():
    before = datetime(2026, 12, 18, 23, 50, tzinfo=ZoneInfo("Asia/Tehran"))
    after = datetime(2026, 12, 19, 0, 5, tzinfo=ZoneInfo("Asia/Tehran"))
    _, _, key_before = daily_window(before)
    _, _, key_after = daily_window(after)
    assert key_before == "2026-12-18"
    assert key_after == "2026-12-19"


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


def test_admin_unlimited_access_defaults_off_and_requires_setting():
    from app.services.ai.ai_entitlement import has_ai_system_unlimited_access

    admin = SimpleNamespace(
        can_access_support_operator=lambda: False,
        is_superadmin=lambda: True,
    )
    user = SimpleNamespace(
        can_access_support_operator=lambda: False,
        is_superadmin=lambda: False,
    )
    db = MagicMock()
    with patch("app.services.system_settings_service.is_ai_admin_unlimited_access", return_value=False):
        assert has_ai_system_unlimited_access(admin, db) is False
        assert has_ai_system_unlimited_access(user, db) is False
    with patch("app.services.system_settings_service.is_ai_admin_unlimited_access", return_value=True):
        assert has_ai_system_unlimited_access(admin, db) is True
        assert has_ai_system_unlimited_access(user, db) is False


def test_superadmin_usage_is_metered_when_unlimited_setting_is_off():
    from app.services.ai.ai_service import AIService

    db = MagicMock()
    ctx = MagicMock()
    ctx.can_access_support_operator.return_value = False
    ctx.is_superadmin.return_value = True
    ctx.get_user_id.return_value = 1

    plan = MagicMock()
    plan.plan_type = "free"
    plan.is_system_free = True
    plan.daily_credits = 200
    plan.weekly_credits = 500
    plan.monthly_credits = 1000

    subscription = MagicMock()
    subscription.id = 701
    subscription.is_active = True
    subscription.tokens_used = 0
    subscription.tokens_limit = None
    subscription.plan = plan

    repo = MagicMock()
    repo.get_by_id_for_update.return_value = subscription

    with patch(
        "app.services.ai.ai_entitlement.resolve_ai_subscription",
        return_value=subscription,
    ), patch(
        "app.services.ai.ai_entitlement.has_ai_system_unlimited_access",
        return_value=False,
    ), patch(
        "adapters.db.repositories.ai_subscription_repository.AISubscriptionRepository",
        return_value=repo,
    ), patch(
        "adapters.db.repositories.ai_config_repository.AIConfigRepository"
    ) as config_repo_cls, patch(
        "app.services.ai.ai_credit_meter.model_credit_rates",
        return_value=(Decimal("1"), Decimal("1")),
    ), patch(
        "app.services.ai.ai_credit_meter.assert_credit_available",
        return_value={},
    ):
        config_repo_cls.return_value.get_active_config.return_value = MagicMock(is_active=True)
        service = AIService(db, ctx, business_id=6262)
        service.get_effective_model_code = MagicMock(return_value="composer-2.5")
        result = service.check_quota_and_charge(1500, 500)

    assert result["credits"] == 2.0
    assert result["payment_method"] == "free"
    assert service._pending_usage_credits["credits"] == 2.0


def test_superadmin_usage_stays_unmetered_when_unlimited_setting_is_on():
    from app.services.ai.ai_service import AIService

    db = MagicMock()
    ctx = MagicMock()
    ctx.can_access_support_operator.return_value = False
    ctx.is_superadmin.return_value = True
    ctx.get_user_id.return_value = 1

    subscription = MagicMock()
    subscription.id = 701
    subscription.is_active = True
    subscription.plan = MagicMock(plan_type="free", is_system_free=True)

    with patch(
        "app.services.ai.ai_entitlement.resolve_ai_subscription",
        return_value=subscription,
    ), patch(
        "app.services.ai.ai_entitlement.has_ai_system_unlimited_access",
        return_value=True,
    ), patch(
        "adapters.db.repositories.ai_config_repository.AIConfigRepository"
    ) as config_repo_cls:
        config_repo_cls.return_value.get_active_config.return_value = MagicMock(is_active=True)
        service = AIService(db, ctx, business_id=6262)
        result = service.check_quota_and_charge(1500, 500)

    assert result == {
        "payment_method": "free",
        "cost": 0,
        "wallet_transaction_id": None,
        "document_id": None,
    }
    assert getattr(service, "_pending_usage_credits", None) in (None, {})
