from __future__ import annotations

from typing import Dict, Any, Optional
from decimal import Decimal
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import json
import logging

from app.core.responses import ApiError
from adapters.db.models.ai_plan import AIPlan, AIPlanType
from adapters.db.models.ai_subscription import UserAISubscription, SubscriptionType
from adapters.db.repositories.ai_plan_repository import AIPlanRepository
from adapters.db.repositories.ai_subscription_repository import AISubscriptionRepository
from app.services.ai.ai_invoice_service import create_subscription_invoice, pay_ai_invoice_from_wallet
from app.services.system_settings_service import get_wallet_settings

logger = logging.getLogger(__name__)


def _monthly_tokens_cap_from_plan(plan: AIPlan) -> Optional[int]:
    """سقف توکن ماهانه برای اشتراک: اولویت با usage_limits سپس ستون‌های پلن.
    None یعنی بدون سقف معین."""
    try:
        ul = json.loads(plan.usage_limits or "{}")
    except Exception:
        ul = {}
    v = ul.get("monthly_tokens")
    if v is not None:
        try:
            n = int(v)
            return n if n > 0 else None
        except (TypeError, ValueError):
            pass
    if plan.monthly_tokens_limit is not None:
        n = int(plan.monthly_tokens_limit)
        return n if n > 0 else None
    if plan.tokens_limit is not None:
        n = int(plan.tokens_limit)
        return n if n > 0 else None
    return None


def _merge_usage_limits_for_save(
    usage_limits: Optional[Dict[str, Any]],
    tokens_limit: Optional[int],
    monthly_tokens_limit: Optional[int],
) -> Dict[str, Any]:
    ul = dict(usage_limits or {})
    if monthly_tokens_limit is not None:
        ul["monthly_tokens"] = int(monthly_tokens_limit)
    elif tokens_limit is not None and "monthly_tokens" not in ul:
        ul["monthly_tokens"] = int(tokens_limit)
    return ul


def _sync_usage_limits_monthly_tokens_from_columns(plan: AIPlan) -> None:
    try:
        ul = json.loads(plan.usage_limits or "{}")
    except Exception:
        ul = {}
    if plan.monthly_tokens_limit is not None:
        ul["monthly_tokens"] = int(plan.monthly_tokens_limit)
    elif plan.tokens_limit is not None:
        ul["monthly_tokens"] = int(plan.tokens_limit)
    plan.usage_limits = json.dumps(ul, ensure_ascii=False)


def create_plan(
    db: Session,
    code: str,
    name: str,
    plan_type: str,
    pricing_config: Dict[str, Any],
    usage_limits: Dict[str, Any],
    features: Dict[str, Any],
    description: Optional[str] = None,
    *,
    tokens_limit: Optional[int] = None,
    monthly_tokens_limit: Optional[int] = None,
    auto_renew: bool = False,
    is_active: bool = True,
    daily_credits: Optional[int] = None,
    weekly_credits: Optional[int] = None,
    monthly_credits: Optional[int] = None,
    price: Optional[float] = None,
    purchasable: Optional[bool] = None,
    is_system_free: Optional[bool] = None,
    scope: Optional[str] = None,
    period_months: Optional[int] = None,
) -> AIPlan:
    """ایجاد پلن جدید"""
    repo = AIPlanRepository(db)

    existing = repo.get_by_code(code)
    if existing:
        raise ApiError("DUPLICATE_PLAN_CODE", "DUPLICATE_PLAN_CODE", http_status=400)

    merged_limits = _merge_usage_limits_for_save(usage_limits, tokens_limit, monthly_tokens_limit)

    plan = AIPlan(
        code=code,
        name=name,
        description=description,
        plan_type=plan_type,
        pricing_config=json.dumps(pricing_config or {}, ensure_ascii=False),
        usage_limits=json.dumps(merged_limits, ensure_ascii=False),
        features=json.dumps(features or {}, ensure_ascii=False),
        tokens_limit=tokens_limit,
        monthly_tokens_limit=monthly_tokens_limit,
        daily_credits=daily_credits,
        weekly_credits=weekly_credits,
        monthly_credits=monthly_credits,
        price=price,
        purchasable=False if plan_type in ("free", "byok") else (True if purchasable is None else bool(purchasable)),
        is_system_free=bool(is_system_free) if is_system_free is not None else plan_type == "free",
        scope=scope or ("business" if plan_type == "byok" else "user"),
        period_months=int(period_months or 1),
        is_active=is_active,
        auto_renew=auto_renew,
    )

    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


def update_plan(db: Session, plan_id: int, **kwargs: Any) -> AIPlan:
    """به‌روزرسانی پلن؛ فقط کلیدهای ارسال‌شده اعمال می‌شوند."""
    repo = AIPlanRepository(db)
    plan = repo.get_by_id(plan_id)

    if not plan:
        raise ApiError("PLAN_NOT_FOUND", "PLAN_NOT_FOUND", http_status=404)

    if "name" in kwargs:
        plan.name = str(kwargs["name"] or "")
    if "description" in kwargs:
        plan.description = kwargs["description"]

    if "pricing_config" in kwargs:
        plan.pricing_config = json.dumps(kwargs["pricing_config"] or {}, ensure_ascii=False)

    if "usage_limits" in kwargs and kwargs["usage_limits"] is not None:
        ul = json.loads(plan.usage_limits or "{}")
        ul.update(kwargs["usage_limits"] or {})
        plan.usage_limits = json.dumps(ul, ensure_ascii=False)

    if "features" in kwargs and kwargs["features"] is not None:
        plan.features = json.dumps(kwargs["features"] or {}, ensure_ascii=False)

    if "is_active" in kwargs:
        plan.is_active = bool(kwargs["is_active"])

    if "plan_type" in kwargs and kwargs["plan_type"] is not None:
        plan.plan_type = str(kwargs["plan_type"])

    if "tokens_limit" in kwargs:
        plan.tokens_limit = kwargs["tokens_limit"]
    if "monthly_tokens_limit" in kwargs:
        plan.monthly_tokens_limit = kwargs["monthly_tokens_limit"]

    if "auto_renew" in kwargs:
        plan.auto_renew = bool(kwargs["auto_renew"])

    for field in (
        "daily_credits",
        "weekly_credits",
        "monthly_credits",
        "price",
        "period_months",
        "scope",
    ):
        if field in kwargs:
            setattr(plan, field, kwargs[field])
    if "purchasable" in kwargs:
        plan.purchasable = bool(kwargs["purchasable"])
    if "is_system_free" in kwargs:
        plan.is_system_free = bool(kwargs["is_system_free"])
    if plan.plan_type in ("free", "byok"):
        plan.purchasable = False
    if plan.plan_type == "byok":
        plan.scope = "business"
    elif not plan.scope:
        plan.scope = "user"

    if any(k in kwargs for k in ("tokens_limit", "monthly_tokens_limit")):
        _sync_usage_limits_monthly_tokens_from_columns(plan)

    db.commit()
    db.refresh(plan)
    return plan


def subscribe_to_plan(
    db: Session,
    user_id: int,
    business_id: Optional[int],
    plan_id: int,
    period: str = "monthly"  # monthly, yearly
) -> Dict[str, Any]:
    """
    اشتراک به پلن
    - اگر subscription / hybrid و مبلد دوره > 0: ایجاد فاکتور و پرداخت فوری از کیف پول (سند + تراکنش)؛ ناکافی = خطا
    - اگر free: فعال‌سازی مستقیم
    - اگر pay_as_go: فقط ثبت subscription
    """
    plan_repo = AIPlanRepository(db)
    plan = plan_repo.get_by_id(plan_id)

    if not plan or not plan.is_active:
        raise ApiError("PLAN_NOT_FOUND", "PLAN_NOT_FOUND", http_status=404)

    sub_repo = AISubscriptionRepository(db)
    existing = sub_repo.get_active_subscription(user_id, business_id)
    if existing:
        existing.is_active = False
        db.flush()

    if plan.plan_type == AIPlanType.FREE.value:
        subscription_type = SubscriptionType.FREE.value
        tokens_limit_val = _monthly_tokens_cap_from_plan(plan)
        period_start = datetime.utcnow()
        period_end = None
    elif plan.plan_type == AIPlanType.SUBSCRIPTION.value:
        subscription_type = SubscriptionType.SUBSCRIPTION.value
        tokens_limit_val = _monthly_tokens_cap_from_plan(plan)
        period_start = datetime.utcnow()
        if period == "monthly":
            period_end = period_start + timedelta(days=30)
        else:
            period_end = period_start + timedelta(days=365)
    elif plan.plan_type == AIPlanType.PAY_AS_GO.value:
        subscription_type = SubscriptionType.PAY_AS_GO.value
        tokens_limit_val = None
        period_start = datetime.utcnow()
        period_end = None
    elif plan.plan_type == AIPlanType.HYBRID.value:
        subscription_type = SubscriptionType.SUBSCRIPTION.value
        tokens_limit_val = _monthly_tokens_cap_from_plan(plan)
        period_start = datetime.utcnow()
        if period == "monthly":
            period_end = period_start + timedelta(days=30)
        else:
            period_end = period_start + timedelta(days=365)
    elif plan.plan_type == AIPlanType.BYOK.value:
        # ارائه‌دهنده اختصاصی: بدون سقف توکن پلتفرم؛ کارمزد اختیاری پلتفرم
        from app.services.ai.business_ai_provider_service import get_byok_platform_fee

        fee = get_byok_platform_fee(plan)
        period_start = datetime.utcnow()
        fee_amount = fee["monthly_price"] if period == "monthly" else fee["yearly_price"]
        if fee_amount > 0:
            subscription_type = SubscriptionType.SUBSCRIPTION.value
            if period == "monthly":
                period_end = period_start + timedelta(days=30)
            else:
                period_end = period_start + timedelta(days=365)
        else:
            subscription_type = SubscriptionType.PAY_AS_GO.value
            period_end = None
        tokens_limit_val = None
    else:
        raise ApiError("INVALID_PLAN_TYPE", "INVALID_PLAN_TYPE", http_status=400)

    subscription = UserAISubscription(
        user_id=user_id,
        business_id=business_id,
        plan_id=plan_id,
        subscription_type=subscription_type,
        tokens_used=0,
        tokens_limit=tokens_limit_val,
        period_start=period_start,
        period_end=period_end,
        expires_at=period_end,
        is_active=True,
        auto_renew=bool(getattr(plan, "auto_renew", False)),
    )
    db.add(subscription)
    db.flush()

    invoice = None
    payment_info: Optional[Dict[str, Any]] = None
    if plan.plan_type in [
        AIPlanType.SUBSCRIPTION.value,
        AIPlanType.HYBRID.value,
        AIPlanType.BYOK.value,
    ]:
        if plan.plan_type == AIPlanType.BYOK.value:
            from app.services.ai.business_ai_provider_service import get_byok_platform_fee

            fee = get_byok_platform_fee(plan)
            amount = Decimal(str(fee["monthly_price"] if period == "monthly" else fee["yearly_price"]))
        else:
            pricing_config = json.loads(plan.pricing_config or "{}")
            subscription_config = pricing_config.get("subscription", {})
            if period == "monthly":
                amount = Decimal(str(subscription_config.get("monthly_price", 0)))
            else:
                amount = Decimal(str(subscription_config.get("yearly_price", 0)))

        if amount > 0:
            if not business_id:
                raise ApiError("BUSINESS_ID_REQUIRED", "BUSINESS_ID_REQUIRED",
                    http_status=400,
                )
            wallet_settings = get_wallet_settings(db)
            currency_id = wallet_settings.get("wallet_base_currency_id")
            if not currency_id:
                raise ApiError("CURRENCY_NOT_SET", "CURRENCY_NOT_SET", http_status=400)

            invoice = create_subscription_invoice(
                db=db,
                subscription_id=subscription.id,
                business_id=int(business_id),
                amount=amount,
                period=period,
                currency_id=currency_id,
            )
            payment_info = pay_ai_invoice_from_wallet(
                db=db,
                business_id=int(business_id),
                invoice_id=invoice.id,
                user_id=int(user_id),
            )
            db.refresh(invoice)
            db.refresh(subscription)

    if not payment_info:
        db.commit()
    return {
        "subscription": subscription,
        "invoice": invoice,
        "payment": payment_info,
    }


def detect_billing_period(subscription: UserAISubscription) -> str:
    """تشخیص دوره صورتحساب از طول دوره فعلی."""
    if subscription.period_start and subscription.period_end:
        days = (subscription.period_end - subscription.period_start).days
        if days > 60:
            return "yearly"
    return "monthly"


def get_renewal_amount(plan: AIPlan, period: str) -> Decimal:
    """مبلغ تمدید بر اساس پلن و دوره."""
    if plan.plan_type == AIPlanType.BYOK.value:
        from app.services.ai.business_ai_provider_service import get_byok_platform_fee

        fee = get_byok_platform_fee(plan)
        key = "yearly_price" if period == "yearly" else "monthly_price"
        return Decimal(str(fee.get(key, 0) or 0))
    if plan.plan_type not in (AIPlanType.SUBSCRIPTION.value, AIPlanType.HYBRID.value):
        return Decimal("0")
    try:
        pricing_config = json.loads(plan.pricing_config or "{}")
    except Exception:
        pricing_config = {}
    subscription_config = pricing_config.get("subscription") or {}
    key = "yearly_price" if period == "yearly" else "monthly_price"
    return Decimal(str(subscription_config.get(key, 0) or 0))


def extend_subscription_billing_period(
    subscription: UserAISubscription,
    period: str,
    *,
    now: Optional[datetime] = None,
) -> None:
    """تمدید دوره اشتراک و ریست سهمیه."""
    now = now or datetime.utcnow()
    days = 365 if period == "yearly" else 30
    subscription.tokens_used = 0
    subscription.period_start = now
    subscription.period_end = now + timedelta(days=days)
    subscription.expires_at = subscription.period_end
    subscription.last_reset_at = now
    subscription.is_active = True


def renew_ai_subscription(
    db: Session,
    subscription_id: int,
) -> Dict[str, Any]:
    """
    تمدید خودکار اشتراک AI:
    - ایجاد فاکتور و شارژ کیف پول (در صورت مبلغ > 0)
    - تمدید دوره و ریست سهمیه
    در صورت ناکافی بودن موجودی، اشتراک غیرفعال می‌شود.
    """
    sub_repo = AISubscriptionRepository(db)
    subscription = sub_repo.get_by_id_for_update(subscription_id)
    if not subscription:
        return {"renewed": False, "reason": "not_found"}

    plan = subscription.plan
    if not plan or not plan.is_active:
        subscription.is_active = False
        db.commit()
        return {"renewed": False, "reason": "plan_inactive"}

    if plan.plan_type not in (
        AIPlanType.SUBSCRIPTION.value,
        AIPlanType.HYBRID.value,
        AIPlanType.BYOK.value,
    ):
        return {"renewed": False, "reason": "not_billable_plan"}

    if not subscription.auto_renew:
        return {"renewed": False, "reason": "auto_renew_disabled"}

    now = datetime.utcnow()
    if subscription.period_end and subscription.period_end > now:
        return {"renewed": False, "reason": "not_due"}

    # BYOK بدون کارمزد دوره‌ای تمدید دوره‌ای ندارد
    if plan.plan_type == AIPlanType.BYOK.value and not subscription.period_end:
        return {"renewed": False, "reason": "not_billable_plan"}

    period = detect_billing_period(subscription)
    amount = get_renewal_amount(plan, period)

    if amount <= 0:
        extend_subscription_billing_period(subscription, period, now=now)
        db.commit()
        logger.info("AI subscription %s renewed (free)", subscription_id)
        return {
            "renewed": True,
            "subscription_id": subscription_id,
            "period": period,
            "amount": 0.0,
            "payment": None,
        }

    business_id = subscription.business_id
    if not business_id:
        subscription.is_active = False
        db.commit()
        logger.warning(
            "AI subscription %s auto-renew failed: business_id required",
            subscription_id,
        )
        return {"renewed": False, "reason": "business_id_required"}

    wallet_settings = get_wallet_settings(db)
    currency_id = wallet_settings.get("wallet_base_currency_id")
    if not currency_id:
        subscription.is_active = False
        db.commit()
        logger.warning(
            "AI subscription %s auto-renew failed: wallet currency not set",
            subscription_id,
        )
        return {"renewed": False, "reason": "currency_not_set"}

    invoice = create_subscription_invoice(
        db=db,
        subscription_id=subscription.id,
        business_id=int(business_id),
        amount=amount,
        period=period,
        currency_id=int(currency_id),
    )

    try:
        payment_info = pay_ai_invoice_from_wallet(
            db=db,
            business_id=int(business_id),
            invoice_id=invoice.id,
            user_id=int(subscription.user_id),
        )
    except ApiError as exc:
        err_code = ""
        if isinstance(exc.detail, dict):
            err_code = (exc.detail.get("error") or {}).get("code", "")
        if err_code == "INSUFFICIENT_FUNDS":
            subscription.is_active = False
            db.commit()
            logger.info(
                "AI subscription %s auto-renew failed: insufficient wallet funds",
                subscription_id,
            )
            return {"renewed": False, "reason": "insufficient_funds"}
        raise

    subscription = sub_repo.get_by_id_for_update(subscription_id)
    if not subscription:
        return {"renewed": True, "payment": payment_info, "period_extended": False}

    extend_subscription_billing_period(subscription, period, now=now)
    db.commit()
    logger.info(
        "AI subscription %s auto-renewed: period=%s amount=%s",
        subscription_id,
        period,
        amount,
    )
    return {
        "renewed": True,
        "subscription_id": subscription_id,
        "period": period,
        "amount": float(amount),
        "invoice_id": invoice.id,
        "payment": payment_info,
    }


def _checkout_payload(
    *,
    status: str,
    plan: AIPlan,
    amount: Decimal,
    shortfall: Decimal,
    available: Decimal,
    subscription_id: Optional[int] = None,
    payment_url: Optional[str] = None,
    transaction_id: Optional[int] = None,
    currency: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "plan_id": plan.id,
        "plan_name": plan.name,
        "subscription_id": subscription_id,
        "amount": float(amount),
        "shortfall": float(shortfall),
        "available_balance": float(available),
        "payment_url": payment_url,
        "transaction_id": transaction_id,
        "currency": currency,
    }


def checkout_ai_plan(
    db: Session,
    user_id: int,
    business_id: int,
    plan_id: int,
    period: str = "monthly",
    gateway_id: Optional[int] = None,
) -> Dict[str, Any]:
    """خرید پکیج. اگر کیف پول کم باشد فقط مابه‌التفاوت شارژ می‌شود و بعد از پرداخت پکیج فعال می‌شود."""
    period = "yearly" if period == "yearly" else "monthly"
    plan_repo = AIPlanRepository(db)
    plan = plan_repo.get_by_id(plan_id)
    if not plan or not plan.is_active:
        raise ApiError("PLAN_NOT_FOUND", "PLAN_NOT_FOUND", http_status=404)

    from app.services.wallet_service import create_top_up_request, get_wallet_overview

    overview = get_wallet_overview(db, int(business_id))
    available = Decimal(str(overview.get("available_balance") or 0))
    currency = overview.get("base_currency_symbol") or overview.get("base_currency_code")
    amount = get_renewal_amount(plan, period)
    if amount < 0:
        amount = Decimal("0")

    sub_repo = AISubscriptionRepository(db)
    existing = sub_repo.get_active_subscription(user_id, business_id)
    if existing and int(existing.plan_id) == int(plan_id):
        same_period = detect_billing_period(existing) == period
        free_like = plan.plan_type in (AIPlanType.FREE.value, AIPlanType.PAY_AS_GO.value)
        if same_period or free_like or amount <= 0:
            return _checkout_payload(
                status="active",
                plan=plan,
                amount=amount,
                shortfall=Decimal("0"),
                available=available,
                subscription_id=existing.id,
                currency=currency,
            )

    open_tx = _find_open_ai_checkout(db, business_id, plan_id, period)
    if open_tx is not None and (open_tx.status or "").lower() == "succeeded":
        completed = complete_ai_checkout(db, int(open_tx.id))
        if completed and completed.get("status") == "active":
            overview = get_wallet_overview(db, int(business_id))
            return _checkout_payload(
                status="active",
                plan=plan,
                amount=amount,
                shortfall=Decimal("0"),
                available=Decimal(str(overview.get("available_balance") or 0)),
                subscription_id=completed.get("subscription_id"),
                transaction_id=int(open_tx.id),
                currency=currency,
            )
    if open_tx is not None and (open_tx.status or "").lower() == "pending":
        try:
            pending_extra = json.loads(open_tx.extra_info or "{}") if open_tx.extra_info else {}
        except Exception:
            pending_extra = {}
        return _checkout_payload(
            status="payment_required",
            plan=plan,
            amount=amount,
            shortfall=Decimal(str(open_tx.amount or 0)),
            available=available,
            payment_url=pending_extra.get("payment_url"),
            transaction_id=int(open_tx.id),
            currency=currency,
        )

    if amount <= 0 or available >= amount:
        result = subscribe_to_plan(
            db=db,
            user_id=user_id,
            business_id=business_id,
            plan_id=plan_id,
            period=period,
        )
        subscription = result["subscription"]
        return _checkout_payload(
            status="active",
            plan=plan,
            amount=amount,
            shortfall=Decimal("0"),
            available=available,
            subscription_id=subscription.id,
            currency=currency,
        )

    shortfall = amount - available
    if gateway_id is None:
        return _checkout_payload(
            status="payment_required",
            plan=plan,
            amount=amount,
            shortfall=shortfall,
            available=available,
            currency=currency,
        )

    topup = create_top_up_request(
        db,
        int(business_id),
        int(user_id),
        {
            "amount": float(shortfall),
            "gateway_id": int(gateway_id),
            "description": f"خرید {plan.name}",
            "source": "ai_checkout",
            "ai_checkout": {
                "plan_id": int(plan_id),
                "period": period,
                "user_id": int(user_id),
                "business_id": int(business_id),
            },
        },
    )
    return _checkout_payload(
        status="payment_required",
        plan=plan,
        amount=amount,
        shortfall=shortfall,
        available=available,
        payment_url=topup.get("payment_url"),
        transaction_id=topup.get("transaction_id"),
        currency=currency,
    )


def _find_open_ai_checkout(db: Session, business_id: int, plan_id: int, period: str):
    from adapters.db.models.wallet import WalletTransaction

    rows = (
        db.query(WalletTransaction)
        .filter(
            WalletTransaction.business_id == int(business_id),
            WalletTransaction.type == "top_up",
            WalletTransaction.status.in_(("succeeded", "pending")),
        )
        .order_by(WalletTransaction.id.desc())
        .limit(8)
        .all()
    )
    for tx in rows:
        try:
            extra = json.loads(tx.extra_info or "{}") if tx.extra_info else {}
        except Exception:
            continue
        checkout = extra.get("ai_checkout")
        if not isinstance(checkout, dict) or extra.get("ai_checkout_done"):
            continue
        if int(checkout.get("plan_id") or 0) != int(plan_id):
            continue
        if str(checkout.get("period") or "monthly") != period:
            continue
        return tx
    return None


def complete_ai_checkout(db: Session, tx_id: int) -> Optional[Dict[str, Any]]:
    """اگر شارژ این تراکنش نشسته باشد، پکیجِ داخل extra_info را یک بار می‌خرد."""
    from adapters.db.models.wallet import WalletTransaction

    tx = (
        db.query(WalletTransaction)
        .filter(WalletTransaction.id == int(tx_id))
        .with_for_update()
        .first()
    )
    if not tx or (tx.status or "").lower() != "succeeded":
        return None
    try:
        extra = json.loads(tx.extra_info or "{}") if tx.extra_info else {}
    except Exception:
        extra = {}
    if extra.get("ai_checkout_done"):
        return {
            "status": "active",
            "subscription_id": extra.get("ai_subscription_id"),
        }
    checkout = extra.get("ai_checkout")
    if not isinstance(checkout, dict) or not checkout.get("plan_id"):
        return None
    user_id = int(checkout["user_id"])
    business_id = int(checkout.get("business_id") or tx.business_id)
    plan_id = int(checkout["plan_id"])
    period = "yearly" if str(checkout.get("period") or "") == "yearly" else "monthly"

    sub_repo = AISubscriptionRepository(db)
    existing = sub_repo.get_active_subscription(user_id, business_id)
    if existing and int(existing.plan_id) == int(plan_id) and detect_billing_period(existing) == period:
        extra["ai_checkout_done"] = True
        extra["ai_subscription_id"] = existing.id
        tx.extra_info = json.dumps(extra, ensure_ascii=False)
        db.commit()
        return {"status": "active", "subscription_id": existing.id}

    try:
        result = subscribe_to_plan(
            db=db,
            user_id=user_id,
            business_id=business_id,
            plan_id=plan_id,
            period=period,
        )
    except Exception:
        db.rollback()
        raise
    subscription = result["subscription"]
    extra["ai_checkout_done"] = True
    extra["ai_subscription_id"] = subscription.id
    tx.extra_info = json.dumps(extra, ensure_ascii=False)
    db.commit()
    return {"status": "active", "subscription_id": subscription.id}
