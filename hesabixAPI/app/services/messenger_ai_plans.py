"""فهرست و خرید پلن هوش مصنوعی از ربات پیام‌رسان."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from adapters.db.models.ai_plan import AIPlan, AIPlanType
from adapters.db.repositories.ai_plan_repository import AIPlanRepository
from adapters.db.repositories.ai_subscription_repository import AISubscriptionRepository
from app.core.auth_dependency import AuthContext
from app.core.responses import ApiError
from app.services.ai.ai_model_service import serialize_plan_for_user
from app.services.ai.ai_permission_map import has_any_ai_tool_permission
from app.services.ai_plan_service import subscribe_to_plan

PLAN_PERIODS = frozenset({"monthly", "yearly"})
PLAN_PERIOD_SHORT = {"m": "monthly", "y": "yearly", "monthly": "monthly", "yearly": "yearly"}


def can_subscribe_ai_plan(user_context: AuthContext, business_id: int) -> bool:
	return has_any_ai_tool_permission(
		user_context,
		["settings.join"],
		business_id=int(business_id),
	)


def list_plans_for_user(db: Session, user_id: int, business_id: int) -> dict[str, Any]:
	plans = [serialize_plan_for_user(p) for p in AIPlanRepository(db).get_purchasable_plans()]
	from app.services.ai.ai_entitlement import resolve_ai_subscription

	sub = resolve_ai_subscription(db, user_id, business_id, create_free=True)
	return {
		"plans": plans,
		"current_plan_id": sub.plan_id if sub else None,
	}


def period_from_token(token: str | None) -> str:
	return PLAN_PERIOD_SHORT.get((token or "").strip().lower(), "")


def plan_period_amount(plan: AIPlan, period: str) -> Decimal:
	if period not in PLAN_PERIODS:
		raise ApiError("INVALID_PERIOD", "INVALID_PERIOD", http_status=400)
	if plan.plan_type == AIPlanType.BYOK.value:
		from app.services.ai.business_ai_provider_service import get_byok_platform_fee

		fee = get_byok_platform_fee(plan)
		key = "yearly_price" if period == "yearly" else "monthly_price"
		return Decimal(str(fee.get(key, 0) or 0))
	if plan.plan_type in (AIPlanType.FREE.value, AIPlanType.PAY_AS_GO.value):
		if plan.plan_type == AIPlanType.PAY_AS_GO.value:
			return Decimal("0")
		return Decimal("0")
	import json

	try:
		pricing = json.loads(plan.pricing_config or "{}")
	except Exception:
		pricing = {}
	sub = pricing.get("subscription") or {}
	key = "yearly_price" if period == "yearly" else "monthly_price"
	return Decimal(str(sub.get(key, 0) or 0))


def format_plan_line(plan: dict[str, Any], *, current_id: Optional[int] = None) -> str:
	name = str(plan.get("name") or plan.get("code") or f"#{plan.get('id')}")
	mark = " ✅" if current_id is not None and plan.get("id") == current_id else ""
	ptype = str(plan.get("plan_type") or "")
	pricing = plan.get("pricing_config") or {}
	sub = pricing.get("subscription") or {}
	monthly = sub.get("monthly_price")
	yearly = sub.get("yearly_price")
	parts = [f"• {name}{mark}"]
	if ptype:
		parts.append(f"  {ptype}")
	if monthly not in (None, "", 0, "0"):
		parts.append(f"  ماهانه: {monthly}")
	if yearly not in (None, "", 0, "0"):
		parts.append(f"  سالانه: {yearly}")
	desc = (plan.get("description") or "").strip()
	if desc:
		parts.append(f"  {desc[:120]}")
	return "\n".join(parts)


def subscribe_plan_for_messenger(
	db: Session,
	*,
	user_id: int,
	business_id: int,
	plan_id: int,
	period: str,
) -> dict[str, Any]:
	if period not in PLAN_PERIODS:
		raise ApiError("INVALID_PERIOD", "INVALID_PERIOD", http_status=400)
	plan_repo = AIPlanRepository(db)
	plan = plan_repo.get_by_id(int(plan_id))
	if plan and plan.plan_type != "byok":
		from app.services.ai.ai_user_billing import checkout_ai_user_plan

		result = checkout_ai_user_plan(
			db,
			user_id=user_id,
			plan_id=int(plan_id),
			period=period,
		)
		return {
			"ok": result.get("status") == "active",
			"plan_id": int(plan_id),
			"plan_name": plan.name if plan else str(plan_id),
			"period": period,
			"subscription_id": result.get("subscription_id"),
			"payment_url": result.get("payment_url"),
			"status": result.get("status"),
		}
	result = subscribe_to_plan(db, user_id, business_id, int(plan_id), period)
	return {
		"ok": True,
		"plan_id": int(plan_id),
		"plan_name": plan.name if plan else str(plan_id),
		"period": period,
		"subscription_id": getattr(result.get("subscription"), "id", None),
	}
