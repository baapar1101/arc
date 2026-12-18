"""ارسال فایل گفت‌وگو یا خروجی گزارش به تلگرام، بله و ایمیل."""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from sqlalchemy.orm import Session

from adapters.db.models.user import User
from app.services.ai.ai_attachment_service import (
    attachment_kind,
    get_session_attachment,
    list_session_attachments,
)


def list_chat_attachments_for_tool(db: Session, session_id: Optional[int], user_id: int) -> Dict[str, Any]:
    if not session_id:
        return {"items": [], "total": 0}
    rows = [
        row
        for row in list_session_attachments(db, int(session_id))
        if row.user_id == user_id
    ]
    items = [
        {
            "id": row.id,
            "filename": row.filename,
            "kind": row.kind or attachment_kind(row.filename, row.mime_type),
            "mime_type": row.mime_type,
            "size_bytes": row.size_bytes or 0,
            "has_file": bool(row.file_bytes),
            "source": row.source or "user",
            "message_id": row.message_id,
        }
        for row in rows
    ]
    return {"items": items, "total": len(items)}


def _resolve_file(
    db: Session,
    *,
    session_id: Optional[int],
    user_id: int,
    business_id: int,
    attachment_id: Optional[int],
    export_type: Optional[str],
    export_format: Optional[str],
) -> Tuple[bytes, str, str]:
    if attachment_id:
        if not session_id:
            raise ValueError("SESSION_REQUIRED")
        row = get_session_attachment(db, int(session_id), int(attachment_id), user_id)
        if not row or not row.file_bytes:
            raise ValueError("ATTACHMENT_NOT_FOUND")
        return bytes(row.file_bytes), row.filename, row.mime_type or "application/octet-stream"

    if export_type:
        from app.services.ai.ai_export_service import export_business_file

        fmt = (export_format or "excel").strip().lower()
        if fmt not in ("excel", "xlsx", "pdf"):
            raise ValueError("INVALID_EXPORT_FORMAT")
        export_name = export_type.strip().lower()
        if fmt == "pdf" and export_name in {"persons", "products", "invoices"}:
            raise ValueError("INVALID_EXPORT_FORMAT")
        file_bytes, filename, mime = export_business_file(
            db, business_id, export_name, fmt, {}
        )
        if not file_bytes:
            raise ValueError("EXPORT_EMPTY")
        if len(file_bytes) > 8 * 1024 * 1024:
            raise ValueError("EXPORT_TOO_LARGE")
        return file_bytes, filename, mime

    raise ValueError("FILE_REQUIRED")


def _business_member(db: Session, business_id: int, user_id: int) -> Optional[User]:
    from adapters.db.models.business import Business
    from adapters.db.repositories.business_permission_repo import BusinessPermissionRepository

    business = db.get(Business, business_id)
    if not business:
        return None
    user = db.get(User, user_id)
    if not user:
        return None
    if business.owner_id == user_id:
        return user
    permission = BusinessPermissionRepository(db).get_by_user_and_business(user_id, business_id)
    if permission:
        return user
    return None


def send_chat_file(
    db: Session,
    *,
    session_id: Optional[int],
    actor_user_id: int,
    business_id: int,
    channel: str,
    attachment_id: Optional[int] = None,
    export_type: Optional[str] = None,
    export_format: Optional[str] = None,
    caption: Optional[str] = None,
    target_user_id: Optional[int] = None,
    to_email: Optional[str] = None,
) -> Dict[str, Any]:
    channel = (channel or "").strip().lower()
    if channel not in {"telegram", "bale", "email"}:
        raise ValueError("INVALID_CHANNEL")

    file_bytes, filename, mime = _resolve_file(
        db,
        session_id=session_id,
        user_id=actor_user_id,
        business_id=business_id,
        attachment_id=attachment_id,
        export_type=export_type,
        export_format=export_format,
    )
    target_id = int(target_user_id or actor_user_id)
    target = _business_member(db, business_id, target_id)
    if target is None:
        raise ValueError("TARGET_USER_NOT_FOUND")

    caption_text = (caption or "").strip() or None
    if channel == "email":
        from app.services.email_service import EmailService

        recipient = (to_email or "").strip() or (target.email or "").strip()
        if not recipient:
            raise ValueError("EMAIL_REQUIRED")
        ok = EmailService(db).send_email_with_attachment(
            to=recipient,
            subject=caption_text or filename,
            body=caption_text or f"فایل پیوست: {filename}",
            attachment_filename=filename,
            attachment_content=file_bytes,
        )
        if not ok:
            raise ValueError("EMAIL_SEND_FAILED")
        return {
            "ok": True,
            "channel": "email",
            "filename": filename,
            "to": recipient,
            "size_bytes": len(file_bytes),
        }

    from app.services.system_settings_service import get_effective_notifications_settings

    notify_cfg = get_effective_notifications_settings(db)
    if channel == "telegram":
        from app.services.providers.telegram_provider import TelegramProvider

        chat_id = getattr(target, "telegram_chat_id", None)
        if not chat_id:
            raise ValueError("TELEGRAM_NOT_CONNECTED")
        provider = TelegramProvider(
            bot_token=notify_cfg.get("telegram_bot_token"),
            proxy_config=notify_cfg.get("telegram_proxy"),
        )
        if not provider.is_configured():
            raise ValueError("TELEGRAM_NOT_CONFIGURED")
        as_photo = (mime or "").startswith("image/") or attachment_kind(filename, mime) == "image"
        ok = provider.send_document(
            chat_id=int(chat_id),
            file_bytes=file_bytes,
            filename=filename,
            caption=caption_text,
            as_photo=as_photo,
        )
        if not ok and as_photo:
            ok = provider.send_document(
                chat_id=int(chat_id),
                file_bytes=file_bytes,
                filename=filename,
                caption=caption_text,
                as_photo=False,
            )
        if not ok:
            raise ValueError("TELEGRAM_SEND_FAILED")
        return {
            "ok": True,
            "channel": "telegram",
            "filename": filename,
            "user_id": target.id,
            "size_bytes": len(file_bytes),
        }

    from app.services.providers.bale_provider import BaleProvider

    chat_id = getattr(target, "bale_chat_id", None)
    if not chat_id:
        raise ValueError("BALE_NOT_CONNECTED")
    provider = BaleProvider(bot_token=notify_cfg.get("bale_bot_token"))
    if not provider.is_configured():
        raise ValueError("BALE_NOT_CONFIGURED")
    ok = provider.send_document(
        chat_id=int(chat_id),
        file_bytes=file_bytes,
        filename=filename,
        caption=caption_text,
    )
    if not ok:
        raise ValueError("BALE_SEND_FAILED")
    return {
        "ok": True,
        "channel": "bale",
        "filename": filename,
        "user_id": target.id,
        "size_bytes": len(file_bytes),
    }
