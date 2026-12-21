"""گزارش سریع دکمه‌ای برای ربات پیام‌رسان."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.auth_dependency import AuthContext
from app.core.business_calendar import business_today
from app.services.ai.ai_reports_service import execute_ai_report

REPORT_PERIODS = ("today", "week", "month", "year")


def report_period_range(period: str, business_id: int) -> tuple[str, str]:
	"""بازهٔ ISO از/تا برای دورهٔ گزارش."""
	today = business_today(int(business_id))
	key = (period or "").strip().lower()
	if key == "week":
		start = today - timedelta(days=6)
	elif key == "month":
		start = today.replace(day=1)
	elif key == "year":
		start = today.replace(month=1, day=1)
	else:
		start = today
	return start.isoformat(), today.isoformat()


def _money(value: Any) -> str:
	try:
		return f"{float(value):,.0f}"
	except (TypeError, ValueError):
		return "0"


def _safe_report(
	db: Session,
	business_id: int,
	report_type: str,
	args: dict[str, Any],
	user_context: AuthContext,
) -> dict[str, Any] | None:
	try:
		data = execute_ai_report(
			db,
			business_id,
			report_type,
			args,
			user_context=user_context,
		)
	except Exception:
		return None
	return data if isinstance(data, dict) else None


def build_quick_report(
	db: Session,
	business_id: int,
	period: str,
	user_context: AuthContext,
) -> dict[str, Any]:
	from_date, to_date = report_period_range(period, business_id)
	args = {"from_date": from_date, "to_date": to_date, "take": 8, "skip": 0}
	sales = _safe_report(db, business_id, "daily_sales", args, user_context)
	purchases = _safe_report(db, business_id, "daily_purchases", args, user_context)
	customers = _safe_report(db, business_id, "top_customers", {**args, "take": 5}, user_context)
	return {
		"period": period if period in REPORT_PERIODS else "today",
		"from_date": from_date,
		"to_date": to_date,
		"sales": sales,
		"purchases": purchases,
		"customers": customers,
		"has_any": bool(sales or purchases or customers),
	}


def format_quick_report(data: dict[str, Any], *, title: str) -> str:
	lines = [title, f"{data.get('from_date')} → {data.get('to_date')}", ""]
	sales = data.get("sales") or {}
	ss = sales.get("summary") or {}
	if sales:
		lines.append("💰 فروش")
		lines.append(f"  فاکتور: {ss.get('total_invoice_count', 0)}")
		lines.append(f"  خالص: {_money(ss.get('total_net'))}")
		lines.append("")
	purchases = data.get("purchases") or {}
	ps = purchases.get("summary") or {}
	if purchases:
		lines.append("🛒 خرید")
		lines.append(f"  فاکتور: {ps.get('total_invoice_count', 0)}")
		lines.append(f"  خالص: {_money(ps.get('total_net'))}")
		lines.append("")
	customers = data.get("customers") or {}
	items = customers.get("items") or []
	if items:
		lines.append("👥 مشتریان برتر")
		for row in items[:5]:
			name = row.get("person_name") or f"#{row.get('person_id')}"
			lines.append(f"  {name}: {_money(row.get('total_sales'))}")
		lines.append("")
	if not data.get("has_any"):
		return title + "\n\n—"
	return "\n".join(lines).strip()
