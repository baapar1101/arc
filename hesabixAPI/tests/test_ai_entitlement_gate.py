"""گیت پکیج/BYOK روی اجرای پرامپت هوش مصنوعی."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.responses import ApiError
from app.services.ai.ai_service import AIService
from app.services.workflow.actions.ai_agent_action import AIAgentAction


def _bare_service(*, subagent_depth: int = 0) -> AIService:
    service = AIService.__new__(AIService)
    service._subagent_depth = subagent_depth
    service._turn_entitlement_ok = False
    service.ensure_availability_or_raise = MagicMock(
        return_value={"can_use": True, "reason": None, "details": {}}
    )
    return service


def test_turn_entitlement_requires_active_package():
    service = _bare_service()
    service.ensure_availability_or_raise.side_effect = ApiError(
        "NO_ACTIVE_SUBSCRIPTION",
        "اشتراک فعالی وجود ندارد",
        http_status=400,
    )
    with pytest.raises(ApiError) as exc:
        service._ensure_turn_entitlement(
            messages=[{"role": "user", "content": "فروش دیروز"}],
            user_query="فروش دیروز",
        )
    assert exc.value.detail["error"]["code"] == "NO_ACTIVE_SUBSCRIPTION"
    service.ensure_availability_or_raise.assert_called_once()
    assert service.ensure_availability_or_raise.call_args.kwargs["reserve"] is True


def test_turn_entitlement_blocks_unready_byok():
    service = _bare_service()
    service.ensure_availability_or_raise.side_effect = ApiError(
        "BYOK_NOT_CONFIGURED",
        "ارائه‌دهنده اختصاصی هنوز پیکربندی نشده است",
        http_status=400,
    )
    with pytest.raises(ApiError) as exc:
        service._ensure_turn_entitlement(
            messages=[{"role": "user", "content": "گزارش"}],
            user_query="گزارش",
        )
    assert exc.value.detail["error"]["code"] == "BYOK_NOT_CONFIGURED"


def test_subagent_rechecks_package_without_extra_reservation():
    service = _bare_service(subagent_depth=1)
    service._ensure_turn_entitlement(
        messages=[{"role": "user", "content": "ادامه"}],
        user_query="ادامه",
    )
    assert service.ensure_availability_or_raise.call_args.kwargs["reserve"] is False


def test_turn_entitlement_is_idempotent_on_same_instance():
    service = _bare_service()
    service._ensure_turn_entitlement(user_query="یک")
    service._ensure_turn_entitlement(user_query="دو")
    service.ensure_availability_or_raise.assert_called_once()


def _availability_service(*, plan_type: str, business_id=3, byok_ready: bool = False):
    service = AIService.__new__(AIService)
    service.db = MagicMock()
    service.ctx = MagicMock()
    service.ctx.can_access_support_operator.return_value = False
    service.ctx.is_superadmin.return_value = False
    service.ctx.get_user_id.return_value = 1
    service.business_id = business_id
    service.config = SimpleNamespace(is_active=True, function_calling_enabled=True)
    plan = SimpleNamespace(
        name="پلن تست",
        plan_type=plan_type,
        is_system_free=plan_type == "free",
        daily_credits=None,
        weekly_credits=None,
        monthly_credits=None,
    )
    service.subscription = SimpleNamespace(
        is_active=True,
        expires_at=None,
        plan=plan,
        tokens_used=0,
        tokens_limit=None,
    )
    service.get_requested_model_code = MagicMock(return_value="composer-2.5")
    service.get_effective_model_code = MagicMock(return_value="composer-2.5")
    service.get_effective_provider_type = MagicMock(return_value="openai")
    service.set_request_model = MagicMock()
    service.set_routing_context = MagicMock()
    service._validate_request_model_if_set = MagicMock()
    service._routing_needs_tools = MagicMock(return_value=False)
    service._get_byok_config = MagicMock(
        return_value=SimpleNamespace(
            api_key="k" if byok_ready else None,
            last_test_ok=True if byok_ready else False,
            models_json='[{"code":"composer-2.5"}]' if byok_ready else "[]",
            is_active=True,
            provider="openai",
            api_base_url=None,
            function_calling_enabled=True,
        )
    )
    service._is_byok_subscription = MagicMock(return_value=plan_type == "byok")
    service._provider_supports_tools = MagicMock(return_value=True)
    service._credit_reservation_id = None
    return service


def test_check_availability_requires_subscription():
    service = _availability_service(plan_type="free")
    service.subscription = None
    with patch(
        "app.services.ai.ai_entitlement.has_ai_system_unlimited_access",
        return_value=False,
    ), patch(
        "adapters.db.repositories.ai_plan_repository.AIPlanRepository"
    ) as plan_repo:
        plan_repo.return_value.get_active_plans.return_value = []
        result = service.check_availability(estimated_tokens=200, reserve=False)
    assert result["can_use"] is False
    assert result["reason"] == "NO_ACTIVE_SUBSCRIPTION"


def test_check_availability_blocks_unready_byok():
    service = _availability_service(plan_type="byok", byok_ready=False)
    with patch(
        "app.services.ai.ai_entitlement.has_ai_system_unlimited_access",
        return_value=False,
    ), patch(
        "app.services.ai.business_ai_provider_service.require_byok_connection_test",
        return_value=True,
    ):
        result = service.check_availability(estimated_tokens=200, reserve=False)
    assert result["can_use"] is False
    assert result["reason"] in {
        "BYOK_NOT_CONFIGURED",
        "BYOK_TEST_REQUIRED",
        "BYOK_NO_MODELS",
    }


def test_check_availability_allows_ready_byok_without_platform_quota():
    service = _availability_service(plan_type="byok", byok_ready=True)
    with patch(
        "app.services.ai.ai_entitlement.has_ai_system_unlimited_access",
        return_value=False,
    ), patch(
        "app.services.ai.business_ai_provider_service.require_byok_connection_test",
        return_value=True,
    ), patch(
        "app.services.ai.business_ai_provider_service.parse_models_json",
        return_value=[{"code": "composer-2.5", "supports_tools": True}],
    ), patch(
        "app.services.ai.ai_quota_helpers.subscription_quota_info",
        return_value={
            "tokens_used": 0,
            "tokens_limit": None,
            "tokens_remaining": None,
            "usage_percentage": 0,
            "has_token_cap": False,
        },
    ), patch(
        "app.services.ai.ai_model_service.model_supports_tools",
        return_value=True,
    ), patch(
        "app.services.ai.ai_credit_meter.reserve_credits",
    ) as reserve:
        result = service.check_availability(estimated_tokens=200, reserve=True)
    assert result["can_use"] is True
    assert result["details"]["subscription"]["source"] == "byok"
    reserve.assert_not_called()


def test_ensure_availability_passes_reserve_flag():
    service = AIService.__new__(AIService)
    service.check_availability = MagicMock(
        return_value={"can_use": True, "reason": None, "details": {}}
    )
    service.ensure_availability_or_raise(estimated_tokens=200, reserve=False)
    service.check_availability.assert_called_once_with(
        estimated_tokens=200,
        model=None,
        user_query=None,
        history_messages=None,
        reserve=False,
    )


def test_workflow_ai_agent_stops_without_package():
    db = MagicMock()
    user = SimpleNamespace(id=7)
    db.get.return_value = user
    action = AIAgentAction()
    fake_service = MagicMock()
    fake_service.ensure_availability_or_raise.side_effect = ApiError(
        "NO_ACTIVE_SUBSCRIPTION",
        "اشتراک فعالی وجود ندارد",
        http_status=400,
    )

    with patch(
        "app.services.workflow.unattended_runtime.resolve_workflow_actor_user_id",
        return_value=7,
    ), patch(
        "app.core.auth_dependency.AuthContext",
        return_value=MagicMock(),
    ), patch(
        "app.services.ai.ai_service.AIService",
        return_value=fake_service,
    ):
        with pytest.raises(ApiError) as exc:
            action.execute(
                {
                    "db": db,
                    "business_id": 3,
                    "user_id": 7,
                    "trigger_data": {},
                },
                {
                    "system_prompt": "گزارش بده",
                    "user_prompt": "فروش دیروز",
                    "tools_mode": "none",
                },
                {},
            )
    assert exc.value.detail["error"]["code"] == "NO_ACTIVE_SUBSCRIPTION"
    fake_service.chat_completion_sync.assert_not_called()


def test_workflow_ai_agent_stops_when_byok_is_not_ready():
    db = MagicMock()
    user = SimpleNamespace(id=7)
    db.get.return_value = user
    action = AIAgentAction()
    fake_service = MagicMock()
    fake_service.ensure_availability_or_raise.side_effect = ApiError(
        "BYOK_TEST_REQUIRED",
        "اتصال ارائه‌دهنده اختصاصی هنوز با موفقیت تست نشده است",
        http_status=400,
    )

    with patch(
        "app.services.workflow.unattended_runtime.resolve_workflow_actor_user_id",
        return_value=7,
    ), patch(
        "app.core.auth_dependency.AuthContext",
        return_value=MagicMock(),
    ), patch(
        "app.services.ai.ai_service.AIService",
        return_value=fake_service,
    ):
        with pytest.raises(ApiError) as exc:
            action.execute(
                {
                    "db": db,
                    "business_id": 3,
                    "user_id": 7,
                    "trigger_data": {},
                },
                {
                    "system_prompt": "گزارش بده",
                    "user_prompt": "فروش دیروز",
                    "tools_mode": "none",
                },
                {},
            )
    assert exc.value.detail["error"]["code"] == "BYOK_TEST_REQUIRED"
    fake_service.chat_completion_sync.assert_not_called()


def test_workflow_ai_agent_does_not_deliver_when_charge_fails():
    db = MagicMock()
    user = SimpleNamespace(id=7)
    db.get.return_value = user
    action = AIAgentAction()
    fake_service = MagicMock()
    fake_service.ensure_availability_or_raise.return_value = {"can_use": True}
    fake_service.chat_completion_sync.return_value = {
        "message": {"content": "گزارش آماده است"},
        "usage": {"input_tokens": 12, "output_tokens": 8},
    }
    fake_service.check_quota_and_charge.side_effect = ApiError(
        "QUOTA_EXCEEDED",
        "سقف کردیت این پلن پر شده است",
        http_status=400,
    )
    fake_service.config = SimpleNamespace(provider="openai", model_name="gpt-4")

    with patch(
        "app.services.workflow.unattended_runtime.resolve_workflow_actor_user_id",
        return_value=7,
    ), patch(
        "app.core.auth_dependency.AuthContext",
        return_value=MagicMock(),
    ), patch(
        "app.services.ai.ai_service.AIService",
        return_value=fake_service,
    ):
        with pytest.raises(ApiError) as exc:
            action.execute(
                {
                    "db": db,
                    "business_id": 3,
                    "user_id": 7,
                    "trigger_data": {},
                    "workflow_id": 1,
                    "execution_id": 2,
                },
                {
                    "system_prompt": "گزارش بده",
                    "user_prompt": "فروش دیروز",
                    "tools_mode": "none",
                    "inject_runtime_context": False,
                    "inject_trigger_data": False,
                    "inject_node_results": False,
                },
                {},
            )
    assert exc.value.detail["error"]["code"] == "AI_CHARGE_FAILED"
