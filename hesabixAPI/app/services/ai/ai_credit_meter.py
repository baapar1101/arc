"""محاسبه و کنترل کردیت هوش مصنوعی."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from adapters.db.models.ai_credit import AICreditReservation
from adapters.db.models.ai_model import AIModel
from adapters.db.models.ai_plan import AIPlan
from adapters.db.models.ai_usage_log import AIUsageLog
from app.core.responses import ApiError
from app.services.ai.ai_credit_windows import window_bounds_utc

DEFAULT_CREDIT_PER_1K = Decimal("1")
RESERVATION_TTL_MINUTES = 20
GROK_MIN_RESERVE_CREDITS = Decimal("40")


def _dec(value: Any, default: Decimal = DEFAULT_CREDIT_PER_1K) -> Decimal:
    try:
        if value is None:
            return default
        n = Decimal(str(value))
        return n if n > 0 else default
    except Exception:
        return default


def model_credit_rates(db: Session, model_code: Optional[str]) -> tuple[Decimal, Decimal]:
    if not model_code:
        return DEFAULT_CREDIT_PER_1K, DEFAULT_CREDIT_PER_1K
    row = db.query(AIModel).filter(AIModel.code == str(model_code)).first()
    if not row:
        return DEFAULT_CREDIT_PER_1K, DEFAULT_CREDIT_PER_1K
    return _dec(getattr(row, "input_credit_per_1k", None)), _dec(getattr(row, "output_credit_per_1k", None))


def tokens_to_credits(
    input_tokens: int,
    output_tokens: int,
    input_rate: Decimal,
    output_rate: Decimal,
) -> Decimal:
    raw = (Decimal(max(0, int(input_tokens))) / Decimal(1000) * input_rate) + (
        Decimal(max(0, int(output_tokens))) / Decimal(1000) * output_rate
    )
    if raw <= 0:
        return Decimal("0")
    return Decimal(str(math.ceil(float(raw) * 10000) / 10000))


def plan_credit_caps(plan: Optional[AIPlan]) -> Dict[str, Optional[int]]:
    if not plan:
        return {"daily": None, "weekly": None, "monthly": None}

    def cap(value: Any) -> Optional[int]:
        try:
            n = int(value)
        except (TypeError, ValueError):
            return None
        return n if n > 0 else None

    return {
        "daily": cap(getattr(plan, "daily_credits", None)),
        "weekly": cap(getattr(plan, "weekly_credits", None)),
        "monthly": cap(getattr(plan, "monthly_credits", None)),
    }


def _used_credits(db: Session, user_id: int, start: datetime, end: datetime) -> Decimal:
    total = (
        db.query(func.coalesce(func.sum(AIUsageLog.credits), 0))
        .filter(
            AIUsageLog.user_id == int(user_id),
            AIUsageLog.created_at >= start,
            AIUsageLog.created_at < end,
            AIUsageLog.payment_method != "byok",
        )
        .scalar()
    )
    held = (
        db.query(func.coalesce(func.sum(AICreditReservation.reserved_credits), 0))
        .filter(
            AICreditReservation.user_id == int(user_id),
            AICreditReservation.status == "held",
            AICreditReservation.expires_at > datetime.utcnow(),
            AICreditReservation.created_at >= start,
            AICreditReservation.created_at < end,
        )
        .scalar()
    )
    return Decimal(str(total or 0)) + Decimal(str(held or 0))


def credit_progress(db: Session, user_id: int, plan: Optional[AIPlan]) -> Dict[str, Any]:
    caps = plan_credit_caps(plan)
    bounds = window_bounds_utc()
    windows: Dict[str, Any] = {}
    blocked_window = None
    for name in ("daily", "weekly", "monthly"):
        used = _used_credits(db, user_id, bounds[name]["start"], bounds[name]["end"])
        cap = caps[name]
        remaining = None if cap is None else max(Decimal("0"), Decimal(cap) - used)
        percent = 0.0
        if cap:
            percent = min(100.0, float(used) / float(cap) * 100.0)
        windows[name] = {
            "used": float(used),
            "limit": cap,
            "remaining": None if remaining is None else float(remaining),
            "percent": round(percent, 1),
            "reset_at": bounds[name]["reset_at"],
            "key": bounds[name]["key"],
            "capped": cap is not None,
        }
        if cap is not None and remaining is not None and remaining <= 0 and blocked_window is None:
            blocked_window = name
    return {
        "windows": windows,
        "blocked_window": blocked_window,
        "timezone": "Asia/Tehran",
    }


def estimate_reserve_credits(
    db: Session,
    *,
    estimated_tokens: int,
    model_code: Optional[str],
    provider_type: Optional[str] = None,
) -> Decimal:
    in_rate, out_rate = model_credit_rates(db, model_code)
    half = max(0, int(estimated_tokens or 0))
    credits = tokens_to_credits(half, 0, in_rate, out_rate)
    if (provider_type or "").strip().lower() == "grok_build":
        credits = max(credits, GROK_MIN_RESERVE_CREDITS)
    return max(credits, Decimal("1"))


def assert_credit_available(
    db: Session,
    *,
    user_id: int,
    plan: AIPlan,
    needed: Decimal,
) -> Dict[str, Any]:
    progress = credit_progress(db, user_id, plan)
    for name, window in progress["windows"].items():
        if not window["capped"]:
            continue
        remaining = Decimal(str(window["remaining"] or 0))
        if needed > remaining:
            remaining_value = window["remaining"]
            raise ApiError(
                "QUOTA_EXCEEDED",
                "QUOTA_EXCEEDED",
                http_status=400,
                details={
                    "window": name,
                    "credits_used": window["used"],
                    "credits_limit": window["limit"],
                    "credits_remaining": remaining_value,
                    "credits_required": float(needed),
                    "reset_at": window["reset_at"],
                    "timezone": "Asia/Tehran",
                    "detail": remaining_value,
                    "suggestion": "باید تا رفع لیمیت همین پلن منتظر بمانید",
                },
            )
    return progress


def reserve_credits(
    db: Session,
    *,
    user_id: int,
    business_id: Optional[int],
    plan: AIPlan,
    credits: Decimal,
) -> AICreditReservation:
    assert_credit_available(db, user_id=user_id, plan=plan, needed=credits)
    row = AICreditReservation(
        user_id=int(user_id),
        business_id=int(business_id) if business_id else None,
        plan_id=plan.id,
        reserved_credits=credits,
        status="held",
        expires_at=datetime.utcnow() + timedelta(minutes=RESERVATION_TTL_MINUTES),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def release_reservation(db: Session, reservation_id: Optional[int]) -> None:
    if not reservation_id:
        return
    row = db.query(AICreditReservation).filter(AICreditReservation.id == int(reservation_id)).first()
    if row and row.status == "held":
        row.status = "released"
        db.commit()


def settle_reservation(db: Session, reservation_id: Optional[int]) -> None:
    if not reservation_id:
        return
    row = db.query(AICreditReservation).filter(AICreditReservation.id == int(reservation_id)).first()
    if row and row.status == "held":
        row.status = "settled"
        db.flush()
