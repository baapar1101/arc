"""اطلاع پایان کار چت وقتی کاربر روی صفحهٔ ION نیست."""
from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

EVENT_KEY = "ai.chat_completed"
CHANNELS = ("telegram", "bale", "email")


def _channel_enabled(db: Session, user_id: int, channel: str) -> bool:
    from adapters.db.repositories.notification_repo import UserNotificationSettingRepository

    repo = UserNotificationSettingRepository(db)
    event_row = repo.get(user_id=user_id, channel=channel, event_key=EVENT_KEY)
    if event_row is not None and not event_row.enabled:
        return False
    global_row = repo.get(user_id=user_id, channel=channel, event_key=None)
    if global_row is not None and not global_row.enabled:
        return False
    return True


def completion_notify_settings(db: Session, user: Any) -> dict[str, Any]:
    user_id = int(user.id)
    email_verified = bool(getattr(user, "email_verified", False))
    email = str(getattr(user, "email", None) or "").strip()
    telegram_linked = bool(getattr(user, "telegram_chat_id", None))
    bale_linked = bool(getattr(user, "bale_chat_id", None))
    return {
        "telegram_enabled": _channel_enabled(db, user_id, "telegram"),
        "bale_enabled": _channel_enabled(db, user_id, "bale"),
        "email_enabled": _channel_enabled(db, user_id, "email") and email_verified,
        "telegram_linked": telegram_linked,
        "bale_linked": bale_linked,
        "email_verified": email_verified,
        "email": email,
    }


def update_completion_notify_settings(
    db: Session,
    user: Any,
    *,
    telegram_enabled: Optional[bool] = None,
    bale_enabled: Optional[bool] = None,
    email_enabled: Optional[bool] = None,
) -> dict[str, Any]:
    from adapters.db.repositories.notification_repo import UserNotificationSettingRepository
    from app.core.responses import ApiError

    repo = UserNotificationSettingRepository(db)
    user_id = int(user.id)
    if telegram_enabled is not None:
        repo.upsert(
            user_id=user_id,
            channel="telegram",
            event_key=EVENT_KEY,
            enabled=bool(telegram_enabled),
        )
    if bale_enabled is not None:
        repo.upsert(
            user_id=user_id,
            channel="bale",
            event_key=EVENT_KEY,
            enabled=bool(bale_enabled),
        )
    if email_enabled is not None:
        if email_enabled and not bool(getattr(user, "email_verified", False)):
            raise ApiError("VERIFICATION_REQUIRED", "VERIFICATION_REQUIRED", http_status=400)
        repo.upsert(
            user_id=user_id,
            channel="email",
            event_key=EVENT_KEY,
            enabled=bool(email_enabled),
        )
    return completion_notify_settings(db, user)


def _message_for(kind: str, title: str) -> tuple[str, str]:
    chat_title = (title or "").strip() or "گفت‌وگو"
    if kind == "approval":
        subject = "آیون منتظر تأیید شماست"
        body = f"کار آیون برای ادامه نیاز به تأیید شما دارد.\nگفت‌وگو: {chat_title}"
    elif kind == "error":
        subject = "کار آیون تمام شد"
        body = f"کار آیون تمام شد، ولی پاسخ کامل نشد.\nگفت‌وگو: {chat_title}"
    else:
        subject = "پاسخ آیون آماده است"
        body = f"پاسخ آیون آماده است.\nگفت‌وگو: {chat_title}"
    return subject, body


def enqueue_chat_completion_notify(payload: dict[str, Any]) -> bool:
    from app.core.queue import QUEUE_DEFAULT, get_queue_service

    queue = get_queue_service()
    if queue and queue.enabled:
        job = queue.enqueue(
            deliver_chat_completion_notify,
            payload,
            queue_name=QUEUE_DEFAULT,
            timeout=120,
            result_ttl=3600,
        )
        if job is not None:
            return True
    deliver_chat_completion_notify(payload)
    return True


def deliver_chat_completion_notify(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        return
    user_id = int(payload.get("user_id") or 0)
    session_id = int(payload.get("session_id") or 0)
    if user_id <= 0 or session_id <= 0:
        return
    kind = str(payload.get("kind") or "ready")
    from adapters.db.models.ai_chat_session import AIChatSession
    from adapters.db.models.user import User
    from adapters.db.session import get_db_session
    from app.services.email_service import EmailService
    from app.services.messenger_ai_format import send_formatted_ai_text
    from app.services.providers.bale_provider import BaleProvider
    from app.services.providers.telegram_provider import TelegramProvider
    from app.services.system_settings_service import get_effective_notifications_settings

    with get_db_session() as db:
        user = db.get(User, user_id)
        session = db.get(AIChatSession, session_id)
        if user is None or session is None or int(session.user_id) != user_id:
            logger.warning("chat_completion_notify_missing user=%s session=%s", user_id, session_id)
            return
        subject, body = _message_for(kind, session.title or "")
        notify = get_effective_notifications_settings(db)
        if _channel_enabled(db, user_id, "telegram"):
            chat_id = getattr(user, "telegram_chat_id", None)
            provider = TelegramProvider(
                bot_token=notify.get("telegram_bot_token"),
                proxy_config=notify.get("telegram_proxy"),
            )
            if chat_id and provider.is_configured():
                try:
                    send_formatted_ai_text(provider, int(chat_id), body)
                except Exception:
                    logger.exception("chat_completion_notify_telegram_failed user=%s", user_id)
        if _channel_enabled(db, user_id, "bale"):
            chat_id = getattr(user, "bale_chat_id", None)
            provider = BaleProvider(bot_token=notify.get("bale_bot_token"))
            if chat_id and provider.is_configured():
                try:
                    send_formatted_ai_text(provider, int(chat_id), body)
                except Exception:
                    logger.exception("chat_completion_notify_bale_failed user=%s", user_id)
        if (
            _channel_enabled(db, user_id, "email")
            and bool(getattr(user, "email_verified", False))
        ):
            email = str(getattr(user, "email", None) or "").strip()
            if "@" in email:
                try:
                    EmailService(db).send_email(to=email, subject=subject, body=body)
                except Exception:
                    logger.exception("chat_completion_notify_email_failed user=%s", user_id)


def maybe_notify_chat_completion(live: Any) -> None:
    if live is None:
        return
    if bool(getattr(live, "cancel_requested", False)):
        return
    if str(getattr(live, "notify_kind", "") or "") == "cancelled":
        return
    if not bool(getattr(live, "watch_presence", False)):
        return
    session_id = int(getattr(live, "session_id", 0) or 0)
    user_id = int(getattr(live, "user_id", 0) or 0)
    if session_id <= 0 or user_id <= 0:
        return
    from app.services.ai.ai_chat_presence import is_user_present

    if is_user_present(session_id, user_id):
        return
    kind = str(getattr(live, "notify_kind", "") or "ready")
    try:
        enqueue_chat_completion_notify(
            {
                "user_id": user_id,
                "session_id": session_id,
                "run_id": str(getattr(live, "run_id", "") or ""),
                "kind": kind,
            }
        )
    except Exception:
        logger.exception(
            "chat_completion_notify_enqueue_failed session=%s run=%s",
            session_id,
            getattr(live, "run_id", ""),
        )
