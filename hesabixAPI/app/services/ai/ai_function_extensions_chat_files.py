"""ابزارهای پیوست گفت‌وگو و ارسال فایل به کانال‌های کاربر."""
from __future__ import annotations

from typing import Any, Dict

from app.services.ai.ai_mcp_tool_util import mcp_schema

LIST_SCHEMA = mcp_schema({})
SEND_SCHEMA = mcp_schema(
    {
        "channel": {"type": "string", "enum": ["telegram", "bale", "email"]},
        "attachment_id": {"type": ["integer", "null"], "minimum": 1},
        "export_type": {
            "type": "string",
            "enum": ["persons", "invoices", "products", "expense_income", "documents"],
        },
        "format": {"type": "string", "enum": ["excel", "pdf"]},
        "caption": {"type": ["string", "null"], "maxLength": 1000},
        "user_id": {"type": ["integer", "null"], "minimum": 1},
        "to_email": {"type": ["string", "null"], "maxLength": 255},
    },
    ["channel"],
)


def list_chat_attachments_handler(args, context):
    from app.services.ai.ai_chat_file_delivery import list_chat_attachments_for_tool

    user_id = context["user_context"].get_user_id()
    return list_chat_attachments_for_tool(context["db"], context.get("session_id"), int(user_id))


def send_chat_file_handler(args, context):
    from app.services.ai.ai_chat_file_delivery import send_chat_file

    user_id = int(context["user_context"].get_user_id())
    try:
        return send_chat_file(
            context["db"],
            session_id=context.get("session_id"),
            actor_user_id=user_id,
            business_id=int(context["business_id"]),
            channel=str(args.get("channel") or ""),
            attachment_id=args.get("attachment_id"),
            export_type=args.get("export_type"),
            export_format=args.get("format"),
            caption=args.get("caption"),
            target_user_id=args.get("user_id"),
            to_email=args.get("to_email"),
        )
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


def register_chat_file_functions(registry) -> None:
    from app.services.ai.function_registry import AIFunction, AIRole

    roles = {AIRole.USER, AIRole.BUSINESS_OWNER, AIRole.OPERATOR, AIRole.ADMIN}
    registry.register(
        AIFunction(
            name="list_chat_attachments",
            description="فهرست فایل‌های پیوست‌شده به همین گفت‌وگو؛ شناسه را برای بررسی یا ارسال بعدی برمی‌گرداند.",
            parameters_schema=LIST_SCHEMA,
            handler=list_chat_attachments_handler,
            allowed_roles=roles,
            required_permissions=[],
            category="business",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="send_chat_file",
            description=(
                "ارسال فایل پیوست گفت‌وگو یا خروجی Excel/PDF به تلگرام، بله یا ایمیل کاربر. "
                "channel یکی از telegram، bale یا email است. attachment_id یا export_type لازم است. "
                "اگر user_id نیاید برای خود کاربر فعلی ارسال می‌شود. نیازمند تأیید."
            ),
            parameters_schema=SEND_SCHEMA,
            handler=send_chat_file_handler,
            allowed_roles=roles,
            required_permissions=[],
            category="business",
            requires_approval=True,
            risk_level="high",
            is_readonly=False,
        )
    )
