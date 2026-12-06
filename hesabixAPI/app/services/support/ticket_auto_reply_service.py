"""Automatic replies for support tickets.

The active chat provider stays in charge of the product chat. Ticket replies
use the source chosen in system settings: that same provider, another saved
credential, or Grok Build. A ticket that has been handed to a human is left
alone.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from adapters.db.models.support.message import Message, SenderType
from adapters.db.models.support.ticket import Ticket
from adapters.db.models.user import User
from adapters.db.repositories.ai_config_repository import AIConfigRepository
from adapters.db.repositories.support.message_repository import MessageRepository
from app.services.ai.ai_provider import create_provider
from app.services.ai.ai_provider_service import resolve_provider_connection

logger = logging.getLogger(__name__)

REPLY_SOURCES = ("active", "openai", "anthropic", "local", "custom", "grok_build")
HUMAN_REQUEST_PHRASES = (
    "پشتیبان انسانی",
    "اپراتور انسانی",
    "انسان واقعی",
    "با پشتیبان حرف",
    "با انسان حرف",
    "وصلم کن به پشتیبان",
    "talk to a human",
    "talk to human",
    "human agent",
    "real person",
)
HANDOFF_NOTICE = (
    "درخواست شما برای صحبت با پشتیبان انسانی ثبت شد. "
    "همکاران پشتیبانی به‌زودی همین‌جا پاسخ می‌دهند."
)


def user_requests_human(text: str) -> bool:
    folded = (text or "").strip().lower()
    if not folded:
        return False
    return any(phrase in folded for phrase in HUMAN_REQUEST_PHRASES)


def schedule_ticket_auto_reply(ticket_id: int) -> None:
    """Run after the user message is committed. Failures stay in the log."""

    def _run() -> None:
        from adapters.db.session import get_db_session

        try:
            with get_db_session() as db:
                TicketAutoReplyService(db).handle_user_turn(ticket_id)
        except Exception:
            logger.exception("ticket auto-reply failed for ticket %s", ticket_id)

    threading.Thread(
        target=_run,
        name=f"ticket-auto-reply-{ticket_id}",
        daemon=True,
    ).start()


class TicketAutoReplyService:
    def __init__(self, db: Session):
        self.db = db

    def handle_user_turn(self, ticket_id: int) -> None:
        ticket = self._lock_ticket(ticket_id)
        if ticket is None or not self._can_answer(ticket):
            return
        latest = self._latest_public_message(ticket)
        if latest is None or not self._is_user(latest):
            return
        if ticket.human_requested or user_requests_human(latest.content):
            self._handoff_locked(ticket)
            return
        snapshot_id = latest.id
        history = self._history(ticket)
        title = ticket.title
        description = ticket.description
        self.db.commit()

        try:
            reply = self._generate(title, description, history)
        except Exception:
            logger.exception("ticket %s reply generation failed", ticket_id)
            return
        reply = (reply or "").strip()
        if not reply:
            logger.warning("ticket %s reply was empty", ticket_id)
            return

        self.db.expire_all()
        ticket = self._lock_ticket(ticket_id)
        if ticket is None or not self._can_answer(ticket):
            return
        latest = self._latest_public_message(ticket)
        if latest is None or latest.id != snapshot_id or not self._is_user(latest):
            return
        message = self._post_system_message(ticket, reply, notify_user=True)
        if ticket.first_responded_at is None:
            ticket.first_responded_at = datetime.utcnow()
        self._broadcast_public_message(ticket, message)

    def handoff(self, ticket_id: int, actor_user_id: int) -> Ticket:
        ticket = self._lock_ticket(ticket_id)
        if ticket is None or ticket.user_id != actor_user_id:
            from app.core.responses import ApiError

            raise ApiError("TICKET_NOT_FOUND", "TICKET_NOT_FOUND", http_status=404)
        if ticket.status and ticket.status.is_final:
            from app.core.responses import ApiError

            raise ApiError("TICKET_CLOSED", "TICKET_CLOSED", http_status=400)
        self._handoff_locked(ticket)
        return ticket

    def test_reply(self, source: Optional[str] = None, model: Optional[str] = None) -> str:
        return self._generate(
            "آزمایش پاسخ تیکت",
            "این یک آزمایش تنظیمات است. فقط بنویس: ارتباط برقرار است.",
            [],
            source=source,
            model=model,
        )

    def _handoff_locked(self, ticket: Ticket) -> None:
        if ticket.human_requested:
            return
        ticket.human_requested = True
        message = self._post_system_message(ticket, HANDOFF_NOTICE, notify_user=True)
        self._broadcast_public_message(ticket, message)
        self._notify_operators(ticket)

    def _can_answer(self, ticket: Ticket) -> bool:
        from app.services.system_settings_service import (
            is_support_ticket_auto_reply_enabled,
            is_support_tickets_enabled_for_users,
        )

        if not is_support_tickets_enabled_for_users(self.db):
            return False
        if not is_support_ticket_auto_reply_enabled(self.db):
            return False
        if ticket.human_requested:
            return False
        if ticket.status and ticket.status.is_final:
            return False
        return True

    def _generate(
        self,
        title: str,
        description: str,
        history: list[dict],
        *,
        source: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        from app.services.system_settings_service import support_ticket_reply_settings

        settings = support_ticket_reply_settings(self.db)
        chosen_source = (source or settings["source"] or "active").strip().lower()
        chosen_model = (model if model is not None else settings["model"] or "").strip()
        provider_type, api_key, api_base_url, resolved_model = self._connection(
            chosen_source, chosen_model
        )
        provider = create_provider(provider_type, api_key, api_base_url)
        messages = [
            {"role": "system", "content": self._system_prompt(title)},
            *history,
            {
                "role": "user",
                "content": (
                    "به این تیکت فقط متن پاسخ را بنویس.\n\n"
                    f"شرح اولیه:\n{description or ''}"
                ),
            },
        ]
        result = provider.chat_completion(
            messages=messages,
            model=resolved_model,
            max_tokens=1200,
            temperature=0.4,
        )
        return str((result.get("message") or {}).get("content") or "")

    def _connection(self, source: str, model: str) -> tuple[str, str, Optional[str], str]:
        config = AIConfigRepository(self.db).get_active_config()
        provider_type = config.provider if source == "active" and config else source
        if provider_type == "active":
            provider_type = "openai"
        if provider_type == "grok_build":
            from app.services.ai.grok_build_login import ensure_grok_api_key

            ensure_grok_api_key(self.db)
        _, api_key, api_base_url, _enabled = resolve_provider_connection(
            self.db,
            provider_type,
            legacy_config=config,
        )
        if model:
            resolved = model
        elif provider_type == "grok_build":
            resolved = "composer-2.5"
        elif config and (source == "active" or config.provider == provider_type):
            resolved = config.model_name
        else:
            resolved = "gpt-4o-mini"
        return provider_type, api_key, api_base_url, resolved

    def _system_prompt(self, title: str) -> str:
        return (
            "تو پاسخ‌گوی پشتیبانی حسابیکس هستی و مستقیم برای کاربر می‌نویسی.\n"
            f"موضوع تیکت: {title}\n"
            "پاسخ را به زبان همان پیام کاربر، کوتاه، محترمانه و قابل اجرا بنویس. "
            "جزئیات حساب، قیمت یا اقدامی را که در متن تیکت نیست اختراع نکن. "
            "اگر اطلاعات کم است یک سؤال مشخص بپرس. "
            "از مارک‌داون ساده استفاده کن: **برجسته**، فهرست، و لینک. HTML یا جدول نفرست. "
            "فقط متن پاسخ را بنویس."
        )

    def _broadcast_public_message(self, ticket: Ticket, message: Message) -> None:
        try:
            from app.services.support.support_broadcast import broadcast_message_created

            sender = message.sender_type
            sender_type = sender.value if isinstance(sender, SenderType) else str(sender)
            broadcast_message_created(
                self.db,
                ticket,
                sender_type=sender_type or "system",
                message_id=message.id,
                preview=message.content or "",
            )
        except Exception:
            logger.exception("failed to broadcast ticket %s system message", ticket.id)

    def _post_system_message(self, ticket: Ticket, content: str, *, notify_user: bool) -> Message:
        actor_id = self._system_actor_id(ticket)
        message = MessageRepository(self.db).create_message(
            ticket_id=ticket.id,
            sender_id=actor_id,
            sender_type=SenderType.SYSTEM,
            content=content,
            is_internal=False,
        )
        if notify_user:
            self._notify_user(ticket, content)
        return message

    def _system_actor_id(self, ticket: Ticket) -> int:
        admin = (
            self.db.query(User)
            .filter(User.is_active.is_(True))
            .order_by(User.id.asc())
            .limit(200)
        )
        for user in admin:
            permissions = user.app_permissions or {}
            if isinstance(permissions, dict) and permissions.get("superadmin"):
                return user.id
        return ticket.user_id

    def _notify_user(self, ticket: Ticket, content: str) -> None:
        try:
            from app.services.notification_service import NotificationService
            from app.services.support.notification_helpers import support_notification_context

            preview = content[:200] + ("..." if len(content) > 200 else "")
            NotificationService(self.db).send(
                user_id=ticket.user_id,
                event_key="support.operator_reply",
                context=support_notification_context(
                    {
                        "subject": f"پاسخ جدید به تیکت #{ticket.id}",
                        "message": f"پشتیبانی هوشمند به تیکت شما پاسخ داد:\n\n{preview}",
                        "ticket_title": ticket.title,
                        "operator_name": "پشتیبانی هوشمند",
                        "message_preview": preview,
                        "user_id": ticket.user_id,
                    },
                    ticket.id,
                ),
                preferred_channels=["inapp", "email", "telegram", "sms"],
                broadcast_mode=False,
            )
        except Exception:
            logger.exception("failed to notify ticket %s user about the automatic reply", ticket.id)

    def _notify_operators(self, ticket: Ticket) -> None:
        try:
            from app.services.notification_service import NotificationService
            from app.services.support.notification_helpers import (
                support_operator_notification_context,
            )

            NotificationService(self.db).notify_support_operators(
                event_key="support.user_reply",
                context=support_operator_notification_context(
                    {
                        "subject": f"درخواست پشتیبان انسانی برای تیکت #{ticket.id}",
                        "message": "کاربر خواسته این تیکت را یک پشتیبان انسانی ادامه بدهد.",
                        "ticket_id": ticket.id,
                        "ticket_title": ticket.title,
                        "user_name": "کاربر",
                        "message_preview": HANDOFF_NOTICE,
                    },
                    ticket.id,
                ),
                assigned_operator_id=ticket.assigned_operator_id,
            )
        except Exception:
            logger.exception("failed to notify operators about ticket %s handoff", ticket.id)

    def _lock_ticket(self, ticket_id: int) -> Optional[Ticket]:
        return (
            self.db.query(Ticket)
            .options(joinedload(Ticket.status), joinedload(Ticket.messages))
            .filter(Ticket.id == ticket_id)
            .with_for_update(of=Ticket)
            .populate_existing()
            .first()
        )

    def _latest_public_message(self, ticket: Ticket) -> Optional[Message]:
        public = [message for message in (ticket.messages or []) if not message.is_internal]
        if not public:
            return None
        return max(public, key=lambda message: (message.created_at, message.id))

    def _history(self, ticket: Ticket) -> list[dict]:
        items = []
        for message in sorted(ticket.messages or [], key=lambda item: (item.created_at, item.id)):
            if message.is_internal:
                continue
            role = "user" if self._is_user(message) else "assistant"
            content = (message.content or "").strip()
            if content:
                items.append({"role": role, "content": content})
        return items[-12:]

    @staticmethod
    def _is_user(message: Message) -> bool:
        sender = message.sender_type
        value = sender.value if isinstance(sender, SenderType) else str(sender)
        return value == SenderType.USER.value
