"""Checkout must start a gateway session when the client omits gateway_id."""
from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.ai.ai_user_billing import checkout_ai_user_plan


def _plan():
    return SimpleNamespace(
        id=4,
        name="Go",
        is_active=True,
        is_system_free=False,
        plan_type="subscription",
        purchasable=True,
        period_months=1,
        price=Decimal("2500000"),
        pricing_config="{}",
    )


def test_checkout_uses_default_gateway_when_omitted():
    db = MagicMock()
    plan = _plan()
    db.query.return_value.filter.return_value.first.side_effect = [plan, None]
    invoice = SimpleNamespace(
        id=31,
        code="AI-1",
        user_id=9,
        plan_id=4,
        plan=plan,
        invoice_type="purchase",
        amount=Decimal("2500000"),
        status="awaiting_payment",
        period="monthly",
        issued_at=None,
        paid_at=None,
        coverage_starts_at=None,
        coverage_ends_at=None,
        payment_session_id=None,
        gateway_id=None,
        gateway_provider=None,
        gateway_ref=None,
    )
    gateway = SimpleNamespace(id=3, provider="bitpay")
    init = SimpleNamespace(payment_url="https://pay.example/start", external_ref="ref-1")

    with patch("app.services.ai.ai_user_billing.plan_period_amount", return_value=Decimal("2500000")), patch(
        "app.services.ai.ai_user_billing.get_user_paid_subscription", return_value=None
    ), patch("app.services.ai.ai_user_billing._cancel_open_sessions"), patch(
        "app.services.ai.ai_user_billing.get_wallet_settings",
        return_value={"wallet_base_currency_id": 1, "wallet_base_currency_code": "IRR"},
    ), patch(
        "app.services.ai.ai_user_billing._next_invoice_code", return_value="AI-1"
    ), patch(
        "app.services.ai.ai_user_billing.AIUserInvoice", return_value=invoice
    ), patch(
        "app.services.ai.ai_user_billing.get_ai_default_gateway_id", return_value=3
    ) as default_gateway, patch(
        "app.services.ai.ai_user_billing.resolve_ai_gateway", return_value=gateway
    ) as resolve_gateway, patch(
        "app.services.ai.ai_user_billing.AIUserPaymentSession",
        return_value=SimpleNamespace(id=8),
    ), patch(
        "app.services.ai.ai_user_billing.initiate_ai_gateway_payment", return_value=init
    ):
        result = checkout_ai_user_plan(db, user_id=9, plan_id=4, period="monthly")

    default_gateway.assert_called_once_with(db)
    resolve_gateway.assert_called_once_with(db, 3)
    assert result["payment_url"] == "https://pay.example/start"
    assert result["requires_payment"] is True
    assert result["session_id"] == 8
