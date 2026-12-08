"""ابزارهای راهنمای UI — جستجوی مکان و ارسال برنامهٔ مربی به کلاینت Flutter."""
from __future__ import annotations

from typing import Any, Dict, TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.ai.function_registry import AIFunctionRegistry

UI_COACH_TOOL_NAMES = frozenset({"search_ui_locations", "guide_user"})
GUIDE_USER_TOOL_NAME = "guide_user"


def register_ui_coach_functions(registry: "AIFunctionRegistry") -> None:
    from app.services.ai.function_registry import AIFunction, AIRole

    create_handler = registry._create_handler  # noqa: SLF001

    def search_ui_locations_handler(args: Dict[str, Any], context: Dict[str, Any]) -> Any:
        from app.services.ai.ai_ui_catalog import location_to_dict, search_ui_locations

        query = str(args.get("query") or "").strip()
        if not query:
            raise ValueError("عبارت جستجوی محل در برنامه خالی است.")
        limit = args.get("limit")
        matches = search_ui_locations(query, limit=int(limit) if limit else 8)
        return {
            "query": query,
            "count": len(matches),
            "locations": [location_to_dict(item) for item in matches],
            "hint": (
                "اگر کاربر می‌پرسد «کجاست»، بعد از انتخاب id مناسب guide_user را صدا بزن "
                "تا منو باز شود و روی صفحه هایلایت شود. خودت صفحه را کلیک پیکسلی نکن."
            ),
        }

    def guide_user_handler(args: Dict[str, Any], context: Dict[str, Any]) -> Any:
        from app.services.ai.ai_ui_catalog import build_guide_plan

        query = str(args.get("query") or "").strip()
        target_id = str(args.get("target_id") or "").strip()
        if not query and not target_id:
            raise ValueError("برای راهنمای صفحه query یا target_id لازم است.")
        plan = build_guide_plan(
            query=query,
            target_id=target_id,
            message=str(args.get("message") or "").strip(),
            mode=str(args.get("mode") or "guide"),
        )
        if not plan.get("ok"):
            return plan
        return plan

    registry.register(
        AIFunction(
            name="search_ui_locations",
            description=(
                "جستجوی محل یک قابلیت در رابط کاربری حسابیکس (منو، گزارش، تنظیمات). "
                "برای سوال‌هایی مثل «کجاست؟» یا «چطور بروم به». نتیجه id پایدار برمی‌گرداند؛ "
                "سپس guide_user را با همان id صدا بزن تا روی صفحه کاربر هایلایت شود."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "عبارت کاربر مثل محاسبه سود، فاکتور، بدهکاران",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 12},
                },
                "required": ["query"],
            },
            handler=create_handler(search_ui_locations_handler),
            allowed_roles={
                AIRole.USER,
                AIRole.BUSINESS_OWNER,
                AIRole.OPERATOR,
                AIRole.ADMIN,
            },
            required_permissions=[],
            category="ui",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="guide_user",
            description=(
                "راهنمای روی صفحه کاربر حسابیکس: منوی مربوط را باز می‌کند، به مسیر می‌رود، "
                "هدف را هایلایت می‌کند و متن راهنما می‌نویسد. فقط در اپ Flutter کار می‌کند. "
                "برای «محاسبه سود در کجاست؟» معمولاً report.pnl_period یا "
                "settings.invoice_profit_method. اگر چند معنی دارد، واضح‌ترین را راهنمایی کن "
                "و بقیه را در متن بگو. مختصات پیکسل نفرست."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "عبارت جستجو اگر target_id نداری",
                    },
                    "target_id": {
                        "type": "string",
                        "description": "شناسه پایدار مثل menu.reports یا report.pnl_period",
                    },
                    "message": {
                        "type": "string",
                        "description": "متن کوتاه فارسی که روی صفحه کنار هدف نوشته شود",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["guide", "demo", "do"],
                        "description": "guide هایلایت می‌کند، do فقط می‌رود، demo مسیر را نشان می‌دهد",
                    },
                },
            },
            handler=create_handler(guide_user_handler),
            allowed_roles={
                AIRole.USER,
                AIRole.BUSINESS_OWNER,
                AIRole.OPERATOR,
                AIRole.ADMIN,
            },
            required_permissions=[],
            category="ui",
            is_readonly=True,
        )
    )
