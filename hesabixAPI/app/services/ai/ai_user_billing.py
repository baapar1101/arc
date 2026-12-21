"""خرید پلن هوش مصنوعی در سطح کاربر، مستقل از کیف پول کسب‌وکار."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session, joinedload

from adapters.db.models.ai_plan import AIPlan
from adapters.db.models.ai_subscription import UserAISubscription
from adapters.db.models.ai_user_billing import AIUserInvoice, AIUserPaymentSession
from adapters.db.models.user import User
from app.core.responses import ApiError
from app.services.ai.ai_entitlement import get_user_paid_subscription
from app.services.ai.ai_payment_gateway import (
    initiate_ai_gateway_payment,
    list_active_system_gateways,
    resolve_ai_gateway,
)
from app.services.system_settings_service import get_wallet_settings

logger = logging.getLogger(__name__)

SESSION_TTL_MINUTES = 30


def get_ai_default_gateway_id(db: Session) -> Optional[int]:
    items = list_active_system_gateways(db)
    if not items:
        return None
    return int(items[0]["id"])


def _next_invoice_code(db: Session) -> str:
    day = datetime.utcnow().strftime("%Y%m%d")
    like = f"AI-{day}-%"
    count = db.query(AIUserInvoice).filter(AIUserInvoice.code.like(like)).count()
    return f"AI-{day}-{count + 1:06d}"


def plan_period_amount(plan: AIPlan, period: str) -> Decimal:
    period = "yearly" if period == "yearly" else "monthly"
    try:
        pricing = json.loads(plan.pricing_config or "{}")
    except Exception:
        pricing = {}
    sub = pricing.get("subscription") or {}
    if period == "yearly":
        raw = sub.get("yearly_price")
        if raw not in (None, ""):
            return Decimal(str(raw))
        monthly = plan.price if plan.price is not None else sub.get("monthly_price") or 0
        return Decimal(str(monthly)) * Decimal(12)
    if plan.price is not None:
        return Decimal(str(plan.price))
    return Decimal(str(sub.get("monthly_price") or 0))


def _serialize_invoice(inv: AIUserInvoice) -> Dict[str, Any]:
    return {
        "id": inv.id,
        "code": inv.code,
        "user_id": inv.user_id,
        "plan_id": inv.plan_id,
        "plan_name": inv.plan.name if inv.plan else None,
        "invoice_type": inv.invoice_type,
        "amount": float(inv.amount or 0),
        "status": inv.status,
        "period": inv.period,
        "issued_at": inv.issued_at.isoformat() if inv.issued_at else None,
        "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
        "coverage_starts_at": inv.coverage_starts_at.isoformat() if inv.coverage_starts_at else None,
        "coverage_ends_at": inv.coverage_ends_at.isoformat() if inv.coverage_ends_at else None,
        "payment_session_id": inv.payment_session_id,
    }


def _cancel_open_sessions(db: Session, user_id: int) -> None:
    now = datetime.utcnow()
    rows = (
        db.query(AIUserPaymentSession)
        .filter(
            AIUserPaymentSession.user_id == int(user_id),
            AIUserPaymentSession.status.in_(("created", "redirected")),
        )
        .all()
    )
    for session in rows:
        session.status = "cancelled"
        session.updated_at = now
        inv = db.query(AIUserInvoice).filter(AIUserInvoice.id == session.invoice_id).first()
        if inv and inv.status == "awaiting_payment":
            inv.status = "expired"
            inv.updated_at = now


def _activate_user_plan(
    db: Session,
    *,
    user_id: int,
    plan: AIPlan,
    invoice: AIUserInvoice,
) -> UserAISubscription:
    now = datetime.utcnow()
    days = 365 if invoice.period == "yearly" else max(30, int(plan.period_months or 1) * 30)
    current = get_user_paid_subscription(db, user_id)
    starts = now
    invoice_type = "purchase"
    if current and current.plan_id == plan.id and current.period_end and current.period_end > now:
        starts = current.period_end
        invoice_type = "renewal"
        current.period_end = starts + timedelta(days=days)
        current.expires_at = current.period_end
        current.updated_at = now
        current.is_active = True
        sub = current
    else:
        if current:
            current.is_active = False
            current.updated_at = now
        # پلن رایگان ضمنی اگر فعال باشد برای اولویت پلن خریداری‌شده کنار می‌رود
        free_rows = (
            db.query(UserAISubscription)
            .join(AIPlan, AIPlan.id == UserAISubscription.plan_id)
            .filter(
                UserAISubscription.user_id == int(user_id),
                UserAISubscription.business_id.is_(None),
                UserAISubscription.is_active.is_(True),
                AIPlan.is_system_free.is_(True),
            )
            .all()
        )
        for row in free_rows:
            row.is_active = False
            row.updated_at = now
        sub = UserAISubscription(
            user_id=int(user_id),
            business_id=None,
            plan_id=plan.id,
            subscription_type="subscription",
            tokens_used=0,
            tokens_limit=None,
            period_start=now,
            period_end=now + timedelta(days=days),
            expires_at=now + timedelta(days=days),
            is_active=True,
            auto_renew=False,
            preferred_model_code=current.preferred_model_code if current else None,
        )
        db.add(sub)
        db.flush()
    invoice.invoice_type = invoice_type
    invoice.coverage_starts_at = starts if invoice_type == "renewal" else now
    invoice.coverage_ends_at = sub.period_end
    db.flush()
    return sub


def checkout_ai_user_plan(
    db: Session,
    *,
    user_id: int,
    plan_id: int,
    period: str = "monthly",
    gateway_id: Optional[int] = None,
    client_return_path: Optional[str] = None,
    source: str = "app",
) -> Dict[str, Any]:
    period = "yearly" if period == "yearly" else "monthly"
    plan = db.query(AIPlan).filter(AIPlan.id == int(plan_id)).first()
    if not plan or not plan.is_active:
        raise ApiError("PLAN_NOT_FOUND", "PLAN_NOT_FOUND", http_status=404)
    if plan.is_system_free or plan.plan_type in ("free", "byok") or not plan.purchasable:
        raise ApiError("PLAN_NOT_PURCHASABLE", "PLAN_NOT_PURCHASABLE", http_status=400)

    amount = plan_period_amount(plan, period)
    current = get_user_paid_subscription(db, user_id)
    if current and int(current.plan_id) == int(plan.id) and amount <= 0:
        return {
            "status": "active",
            "plan_id": plan.id,
            "plan_name": plan.name,
            "subscription_id": current.id,
            "amount": 0,
            "shortfall": 0,
            "available_balance": 0,
            "payment_url": None,
            "requires_payment": False,
            "currency": None,
        }

    _cancel_open_sessions(db, user_id)
    now = datetime.utcnow()
    wallet_settings = get_wallet_settings(db)
    currency_id = wallet_settings.get("wallet_base_currency_id")
    invoice = AIUserInvoice(
        user_id=int(user_id),
        plan_id=plan.id,
        code=_next_invoice_code(db),
        invoice_type="purchase",
        amount=amount,
        currency_id=currency_id,
        status="awaiting_payment",
        period=period,
        issued_at=now,
        due_at=now + timedelta(minutes=SESSION_TTL_MINUTES),
    )
    db.add(invoice)
    db.flush()

    if amount <= 0:
        invoice.status = "paid"
        invoice.paid_at = now
        sub = _activate_user_plan(db, user_id=user_id, plan=plan, invoice=invoice)
        db.commit()
        db.refresh(invoice)
        return {
            "status": "active",
            "plan_id": plan.id,
            "plan_name": plan.name,
            "subscription_id": sub.id,
            "invoice": _serialize_invoice(invoice),
            "amount": 0,
            "shortfall": 0,
            "available_balance": 0,
            "payment_url": None,
            "requires_payment": False,
            "currency": wallet_settings.get("wallet_base_currency_code"),
        }

    if gateway_id is None:
        gateway_id = get_ai_default_gateway_id(db)

    if gateway_id is None:
        db.commit()
        return {
            "status": "payment_required",
            "plan_id": plan.id,
            "plan_name": plan.name,
            "invoice": _serialize_invoice(invoice),
            "amount": float(amount),
            "shortfall": float(amount),
            "available_balance": 0,
            "payment_url": None,
            "requires_payment": True,
            "gateways": list_active_system_gateways(db),
            "currency": wallet_settings.get("wallet_base_currency_code"),
        }

    gateway = resolve_ai_gateway(db, gateway_id)
    session = AIUserPaymentSession(
        user_id=int(user_id),
        invoice_id=invoice.id,
        gateway_id=gateway.id,
        amount=amount,
        status="created",
        client_return_path=client_return_path,
        expires_at=now + timedelta(minutes=SESSION_TTL_MINUTES),
    )
    db.add(session)
    db.flush()
    invoice.payment_session_id = session.id
    invoice.gateway_id = gateway.id
    invoice.gateway_provider = gateway.provider

    user = db.query(User).filter(User.id == int(user_id)).first()
    user_name = None
    user_email = None
    if user:
        user_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or None
        user_email = user.email
    try:
        init = initiate_ai_gateway_payment(
            db,
            session=session,
            gateway=gateway,
            description=f"پلن هوش مصنوعی: {plan.name}",
            source=source,
            user_name=user_name,
            user_email=user_email,
        )
    except Exception:
        invoice.status = "failed"
        session.status = "failed"
        db.commit()
        raise

    invoice.gateway_ref = init.external_ref
    db.commit()
    db.refresh(invoice)
    return {
        "status": "payment_required",
        "plan_id": plan.id,
        "plan_name": plan.name,
        "invoice": _serialize_invoice(invoice),
        "session_id": session.id,
        "amount": float(amount),
        "shortfall": float(amount),
        "available_balance": 0,
        "payment_url": init.payment_url,
        "requires_payment": True,
        "currency": wallet_settings.get("wallet_base_currency_code"),
    }


def confirm_ai_payment(
    db: Session,
    *,
    session: AIUserPaymentSession,
    success: bool,
    external_ref: Optional[str] = None,
    gateway_trace: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.utcnow()
    if session.status == "paid":
        return {"success": True, "already_paid": True, "invoice_id": session.invoice_id}

    invoice = (
        db.query(AIUserInvoice)
        .options(joinedload(AIUserInvoice.plan))
        .filter(AIUserInvoice.id == session.invoice_id)
        .first()
    )
    if not invoice:
        session.status = "failed"
        db.commit()
        raise ApiError("INVOICE_NOT_FOUND", "INVOICE_NOT_FOUND", http_status=404)

    if not success:
        session.status = "failed"
        invoice.status = "failed"
        if external_ref:
            session.external_ref = external_ref
            invoice.gateway_ref = external_ref
        db.commit()
        return {"success": False, "already_paid": False, "invoice_id": invoice.id}

    plan = invoice.plan or db.query(AIPlan).filter(AIPlan.id == invoice.plan_id).first()
    if not plan:
        session.status = "failed"
        invoice.status = "failed"
        db.commit()
        raise ApiError("PLAN_NOT_FOUND", "PLAN_NOT_FOUND", http_status=404)

    session.status = "paid"
    session.paid_at = now
    if external_ref:
        session.external_ref = external_ref
    session.updated_at = now
    invoice.status = "paid"
    invoice.paid_at = now
    invoice.gateway_ref = external_ref or invoice.gateway_ref
    invoice.gateway_trace = gateway_trace
    invoice.payment_session_id = session.id
    invoice.updated_at = now
    _activate_user_plan(db, user_id=int(session.user_id), plan=plan, invoice=invoice)
    db.commit()
    return {"success": True, "already_paid": False, "invoice_id": invoice.id}
