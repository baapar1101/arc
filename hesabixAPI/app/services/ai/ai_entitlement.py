"""تعیین پلن مؤثر هوش مصنوعی: BYOK کسب‌وکار، پلن خریداری‌شده کاربر، یا رایگان ضمنی."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session, joinedload

from adapters.db.models.ai_plan import AIPlan
from adapters.db.models.ai_subscription import UserAISubscription
from app.services.ai.ai_credit_meter import credit_progress


def _now() -> datetime:
    return datetime.utcnow()


def _is_period_valid(sub: UserAISubscription, now: Optional[datetime] = None) -> bool:
    now = now or _now()
    if not sub.is_active:
        return False
    if sub.period_start and sub.period_start > now:
        return False
    end = sub.period_end or sub.expires_at
    if end and end < now:
        return False
    return True


def has_ai_system_unlimited_access(ctx: Any, db: Session) -> bool:
    """مدیر سیستم و اپراتور پشتیبانی فقط وقتی تنظیم معافیت روشن باشد از سقف کردیت معاف‌اند."""
    try:
        is_admin = bool(ctx.can_access_support_operator() or ctx.is_superadmin())
    except Exception:
        is_admin = False
    if not is_admin:
        return False
    from app.services.system_settings_service import is_ai_admin_unlimited_access

    return is_ai_admin_unlimited_access(db)


def get_system_free_plan(db: Session) -> Optional[AIPlan]:
    return (
        db.query(AIPlan)
        .filter(AIPlan.is_system_free.is_(True), AIPlan.is_active.is_(True))
        .order_by(AIPlan.id.asc())
        .first()
    )


def get_business_byok_subscription(
    db: Session, user_id: int, business_id: Optional[int]
) -> Optional[UserAISubscription]:
    if not business_id:
        return None
    rows = (
        db.query(UserAISubscription)
        .options(joinedload(UserAISubscription.plan))
        .filter(
            UserAISubscription.user_id == int(user_id),
            UserAISubscription.business_id == int(business_id),
            UserAISubscription.is_active.is_(True),
        )
        .all()
    )
    now = _now()
    for sub in rows:
        plan = sub.plan
        if plan and plan.plan_type == "byok" and _is_period_valid(sub, now):
            return sub
    return None


def get_user_paid_subscription(db: Session, user_id: int) -> Optional[UserAISubscription]:
    rows = (
        db.query(UserAISubscription)
        .options(joinedload(UserAISubscription.plan))
        .filter(
            UserAISubscription.user_id == int(user_id),
            UserAISubscription.business_id.is_(None),
            UserAISubscription.is_active.is_(True),
        )
        .order_by(UserAISubscription.id.desc())
        .all()
    )
    now = _now()
    expired: list[UserAISubscription] = []
    paid: Optional[UserAISubscription] = None
    for sub in rows:
        plan = sub.plan
        if not plan or plan.plan_type in ("free", "byok") or plan.is_system_free:
            continue
        if _is_period_valid(sub, now):
            paid = sub
            break
        expired.append(sub)
    if expired:
        for sub in expired:
            sub.is_active = False
            sub.updated_at = now
        db.flush()
    return paid


def get_or_create_free_subscription(db: Session, user_id: int) -> Optional[UserAISubscription]:
    plan = get_system_free_plan(db)
    if not plan:
        return None
    existing = (
        db.query(UserAISubscription)
        .options(joinedload(UserAISubscription.plan))
        .filter(
            UserAISubscription.user_id == int(user_id),
            UserAISubscription.business_id.is_(None),
            UserAISubscription.plan_id == plan.id,
            UserAISubscription.is_active.is_(True),
        )
        .order_by(UserAISubscription.id.desc())
        .first()
    )
    if existing:
        return existing
    now = _now()
    sub = UserAISubscription(
        user_id=int(user_id),
        business_id=None,
        plan_id=plan.id,
        subscription_type="free",
        tokens_used=0,
        tokens_limit=None,
        period_start=now,
        period_end=None,
        expires_at=None,
        is_active=True,
        auto_renew=False,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    sub.plan = plan
    return sub


def resolve_ai_subscription(
    db: Session,
    user_id: int,
    business_id: Optional[int] = None,
    *,
    create_free: bool = True,
) -> Optional[UserAISubscription]:
    """اولویت: BYOK همین کسب‌وکار، سپس پلن خریداری‌شده کاربر، سپس رایگان ضمنی."""
    byok = get_business_byok_subscription(db, user_id, business_id)
    if byok:
        return byok
    paid = get_user_paid_subscription(db, user_id)
    if paid:
        return paid
    if create_free:
        return get_or_create_free_subscription(db, user_id)
    return None


def serialize_entitlement(
    db: Session,
    user_id: int,
    subscription: Optional[UserAISubscription],
) -> Dict[str, Any]:
    if not subscription:
        return {
            "has_access": False,
            "source": None,
            "subscription": None,
            "credits": None,
        }
    plan = subscription.plan
    source = "free"
    if plan and plan.plan_type == "byok":
        source = "byok"
    elif plan and not plan.is_system_free and plan.plan_type != "free":
        source = "paid"
    credits = None
    if source != "byok":
        credits = credit_progress(db, user_id, plan)
    blocked = bool(credits and credits.get("blocked_window"))
    return {
        "has_access": True,
        "source": source,
        "blocked": blocked,
        "subscription": subscription,
        "plan": plan,
        "credits": credits,
    }
