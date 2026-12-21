"""ابزارهای پیوست گفت‌وگو و ارسال فایل به کانال‌های کاربر."""
from __future__ import annotations

import json
from pathlib import Path

from app.services.ai.ai_mcp_tool_util import mcp_schema

LIST_SCHEMA = mcp_schema({})
CREATE_SCHEMA = mcp_schema(
    {
        "filename": {"type": "string", "minLength": 1, "maxLength": 180},
        "format": {
            "type": "string",
            "enum": ["xlsx", "docx", "pdf", "csv", "txt", "md", "json", "html", "xml"],
        },
        "title": {"type": ["string", "null"], "maxLength": 200},
        "content": {"type": ["string", "null"], "maxLength": 200000},
        "sheets": {
            "type": ["array", "null"],
            "maxItems": 8,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "maxLength": 31},
                    "rows": {
                        "type": "array",
                        "maxItems": 5000,
                        "items": {
                            "type": "array",
                            "maxItems": 40,
                            "items": {"type": ["string", "number", "boolean", "null"]},
                        },
                    },
                },
                "required": ["name", "rows"],
                "additionalProperties": False,
            },
        },
    },
    ["filename", "format"],
)
RENDER_PDF_SCHEMA = mcp_schema(
    {
        "html_filename": {"type": "string", "minLength": 1, "maxLength": 180},
        "pdf_filename": {"type": ["string", "null"], "maxLength": 180},
    },
    ["html_filename"],
)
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


def create_chat_file_handler(args, context):
    from app.services.ai.ai_chat_file_builder import (
        MIME_BY_FORMAT,
        build_chat_file,
        filename_for_format,
        normalize_chat_file_format,
    )
    from app.services.ai.ai_chat_workspace_files import safe_output_filename
    from app.services.ai.grok_build_runtime import catalog_workspace_root

    session_id = context.get("session_id")
    if not session_id:
        return {"ok": False, "error": "SESSION_REQUIRED"}
    try:
        fmt = normalize_chat_file_format(args.get("format"))
        filename = safe_output_filename(filename_for_format(str(args.get("filename") or ""), fmt))
        if not filename:
            return {"ok": False, "error": "INVALID_FILENAME"}
        data = build_chat_file(
            fmt=fmt,
            sheets=args.get("sheets"),
            content=args.get("content"),
            title=args.get("title"),
        )
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    except json.JSONDecodeError:
        return {"ok": False, "error": "INVALID_JSON"}

    workspace = catalog_workspace_root(int(session_id))
    out_dir = workspace / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    path.write_bytes(data)
    return {
        "ok": True,
        "filename": filename,
        "format": fmt,
        "mime_type": MIME_BY_FORMAT[fmt],
        "size_bytes": len(data),
        "path": f"out/{filename}",
        "message": "فایل ساخته شد و بعد از این پاسخ در گفت‌وگو قابل دانلود است.",
    }


def render_chat_pdf_handler(args, context):
    from app.services.ai.ai_chat_html_pdf import (
        ChatPdfError,
        render_html_file_to_pdf_with_timeout,
        resolve_report_html,
    )
    from app.services.ai.ai_chat_workspace_files import safe_output_filename
    from app.services.ai.grok_build_runtime import catalog_workspace_root

    session_id = context.get("session_id")
    if not session_id:
        return {"ok": False, "error": "SESSION_REQUIRED"}
    workspace = catalog_workspace_root(int(session_id))
    out_dir = workspace / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        html_path = resolve_report_html(out_dir, str(args.get("html_filename") or ""))
        requested = str(args.get("pdf_filename") or "").strip() or (html_path.stem + ".pdf")
        pdf_name = safe_output_filename(requested)
        if not pdf_name.lower().endswith(".pdf"):
            pdf_name = safe_output_filename(Path(pdf_name).stem + ".pdf")
        if not pdf_name:
            return {"ok": False, "error": "INVALID_FILENAME"}
        pdf_path = out_dir / pdf_name
        data = render_html_file_to_pdf_with_timeout(html_path, pdf_path, out_dir)
    except ChatPdfError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "filename": pdf_name,
        "format": "pdf",
        "mime_type": "application/pdf",
        "size_bytes": len(data),
        "path": f"out/{pdf_name}",
        "source_html": f"out/{html_path.name}",
        "message": "PDF گزارش ساخته شد و بعد از این پاسخ در گفت‌وگو قابل دانلود است.",
    }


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
            name="create_chat_file",
            description=(
                "ساخت فایل قابل دانلود در همین گفت‌وگو با فرمت درخواستی کاربر. "
                "برای اکسل format=xlsx و sheets را بده؛ هر شیت name و rows دارد. "
                "برای ورد format=docx و برای PDF ساده format=pdf مقدار content را بده. "
                "csv، txt، md، json، html و xml هم با content ساخته می‌شوند. "
                "برای گزارش طراحی‌شده با جدول و نمودار، HTML را در out بنویس و render_chat_pdf را صدا بزن. "
                "ظاهر گزارش را خود مدل طراحی می‌کند. "
                "فرمت فایل‌های دیگر را عوض نکن و به‌جای اکسل فایل xml نساز."
            ),
            parameters_schema=CREATE_SCHEMA,
            handler=create_chat_file_handler,
            allowed_roles=roles,
            required_permissions=[],
            category="business",
            is_readonly=True,
            keywords=("excel", "xlsx", "word", "docx", "pdf", "csv", "فایل", "اکسل"),
            examples=("یک فایل اکسل با دو شیت بساز",),
        )
    )
    registry.register(
        AIFunction(
            name="render_chat_pdf",
            description=(
                "تبدیل فایل HTML همین گفت‌وگو به PDF قابل دانلود. "
                "html_filename نام فایل داخل out است، مثل گزارش.html. "
                "pdf_filename اختیاری است. فونت فارسی را سرور اضافه می‌کند و ظاهر را از HTML مدل می‌خواند. "
                "برای گزارش جدولی و نموداری اول HTML را در out بنویس، بعد این ابزار را صدا بزن. "
                "نام حسابیکس و لوگو اجباری نیست. شبکه و فایل بیرون از همین گزارش خوانده نمی‌شود."
            ),
            parameters_schema=RENDER_PDF_SCHEMA,
            handler=render_chat_pdf_handler,
            allowed_roles=roles,
            required_permissions=[],
            category="business",
            is_readonly=True,
            keywords=("pdf", "html", "گزارش", "خروجی", "نمودار", "جدول"),
            examples=("گزارش سه ماه اخیر را به صورت PDF طراحی‌شده بده",),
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
