"""Ingest inbound support mail into threads and member tickets.

AI text is never generated here. Matched members go through
``schedule_ticket_auto_reply`` so the ticket engine stays the only brain.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from adapters.db.models.email_config import EmailConfig
from adapters.db.models.support.category import Category
from adapters.db.models.support.email_thread import (
    SupportEmailMessage,
    SupportEmailSuppression,
    SupportEmailThread,
)
from adapters.db.models.support.message import SenderType
from adapters.db.models.support.priority import Priority
from adapters.db.models.support.status import Status
from adapters.db.models.support.ticket import Ticket
from adapters.db.models.user import User
from adapters.db.repositories.support.message_repository import MessageRepository
from adapters.db.repositories.support.ticket_repository import TicketRepository
from app.services.support.support_mail_parse import (
    MAX_RAW_MESSAGE,
    ParsedMail,
    normalize_email,
    parse_rfc822,
    strip_subject_re,
)
from app.services.support.support_mail_policy import (
    heuristic_spam_reason,
    neutralize_inbound_markdown,
    skip_addresses_for,
    skip_localparts_for,
    user_requests_callback,
)

logger = logging.getLogger(__name__)


def active_support_mailbox(db: Session) -> Optional[EmailConfig]:
    return (
        db.query(EmailConfig)
        .filter(
            EmailConfig.purpose == "support",
            EmailConfig.support_enabled.is_(True),
            EmailConfig.imap_host.isnot(None),
        )
        .order_by(EmailConfig.id.asc())
        .first()
    )


def find_user_by_email(db: Session, address: str) -> Optional[User]:
    email = (address or "").strip().lower()
    if not email or "@" not in email:
        return None
    return (
        db.query(User)
        .filter(
            func.lower(User.email) == email,
            User.is_active.is_(True),
            User.email_verified.is_(True),
        )
        .first()
    )


def _active_user_by_email(db: Session, address: str) -> Optional[User]:
    email = (address or "").strip().lower()
    if not email or "@" not in email:
        return None
    return db.query(User).filter(func.lower(User.email) == email, User.is_active.is_(True)).first()


def _open_status_id(db: Session) -> Optional[int]:
    row = db.query(Status).filter(Status.is_final.is_(False)).order_by(Status.id.asc()).first()
    return row.id if row else None


def _default_category_id(db: Session, config: EmailConfig) -> Optional[int]:
    if config.support_category_id:
        return config.support_category_id
    row = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.id.asc()).first()
    return row.id if row else None


def _default_priority_id(db: Session, config: EmailConfig) -> Optional[int]:
    if config.support_priority_id:
        return config.support_priority_id
    row = db.query(Priority).order_by(Priority.order.asc(), Priority.id.asc()).first()
    return row.id if row else None


def _find_thread_by_headers(db: Session, parsed: ParsedMail, config_id: int) -> Optional[SupportEmailThread]:
    tokens = [item for item in [parsed.in_reply_to, *parsed.references] if item]
    if not tokens:
        return None
    hit = (
        db.query(SupportEmailMessage)
        .filter(
            SupportEmailMessage.mailbox_config_id == config_id,
            SupportEmailMessage.message_id.in_(tokens),
            SupportEmailMessage.thread_id.isnot(None),
        )
        .order_by(SupportEmailMessage.id.desc())
        .first()
    )
    if hit is None:
        return None
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == hit.thread_id).first()
    if thread is None:
        return None
    if normalize_email(thread.peer_email) != normalize_email(parsed.peer_email):
        logger.warning(
            "refusing header thread join: peer mismatch thread=%s expected=%s got=%s",
            thread.id,
            thread.peer_email,
            parsed.peer_email,
        )
        return None
    return thread


def _find_open_thread_by_peer(
    db: Session, config_id: int, peer_email: str, subject: str
) -> Optional[SupportEmailThread]:
    stripped = strip_subject_re(subject)
    query = db.query(SupportEmailThread).filter(
        SupportEmailThread.mailbox_config_id == config_id,
        SupportEmailThread.peer_email == peer_email,
        SupportEmailThread.status.in_(("open", "waiting_human")),
    )
    if stripped:
        query = query.filter(SupportEmailThread.subject == stripped)
    return query.order_by(SupportEmailThread.id.desc()).first()


def _find_latest_thread_by_peer(
    db: Session, config_id: int, peer_email: str
) -> Optional[SupportEmailThread]:
    return (
        db.query(SupportEmailThread)
        .filter(
            SupportEmailThread.mailbox_config_id == config_id,
            SupportEmailThread.peer_email == peer_email,
        )
        .order_by(SupportEmailThread.id.desc())
        .first()
    )


def _sender_over_daily_cap(db: Session, config: EmailConfig, peer_email: str) -> bool:
    cap = int(config.max_inbound_per_sender_day or 0)
    if cap <= 0:
        return False
    since = datetime.utcnow() - timedelta(hours=24)
    count = (
        db.query(func.count(SupportEmailMessage.id))
        .join(SupportEmailThread, SupportEmailMessage.thread_id == SupportEmailThread.id)
        .filter(
            SupportEmailThread.peer_email == peer_email,
            SupportEmailMessage.direction == "in",
            SupportEmailMessage.created_at >= since,
            SupportEmailMessage.skip_reason.is_(None),
        )
        .scalar()
        or 0
    )
    return int(count) >= cap


def _from_over_daily_cap(db: Session, config: EmailConfig, from_email: str) -> bool:
    cap = int(config.max_inbound_per_sender_day or 0)
    if cap <= 0:
        return False
    since = datetime.utcnow() - timedelta(hours=24)
    count = (
        db.query(func.count(SupportEmailMessage.id))
        .filter(
            SupportEmailMessage.from_email == from_email,
            SupportEmailMessage.direction == "in",
            SupportEmailMessage.created_at >= since,
            SupportEmailMessage.skip_reason.is_(None),
        )
        .scalar()
        or 0
    )
    return int(count) >= cap


def _new_threads_over_cap(db: Session, config: EmailConfig) -> bool:
    cap = int(getattr(config, "max_new_threads_per_day", None) or 0)
    if cap <= 0:
        return False
    since = datetime.utcnow() - timedelta(hours=24)
    count = (
        db.query(func.count(SupportEmailThread.id))
        .filter(
            SupportEmailThread.mailbox_config_id == config.id,
            SupportEmailThread.created_at >= since,
        )
        .scalar()
        or 0
    )
    return int(count) >= cap


def get_suppression(db: Session, address: str) -> Optional[SupportEmailSuppression]:
    email = normalize_email(address)
    if not email:
        return None
    return (
        db.query(SupportEmailSuppression)
        .filter(SupportEmailSuppression.peer_email == email)
        .first()
    )


def suppress_peer(
    db: Session,
    address: str,
    *,
    reason: str = "spam",
    source: str = "heuristic",
    detail: str | None = None,
    actor_id: int | None = None,
) -> Optional[SupportEmailSuppression]:
    email = normalize_email(address)
    if not email or "@" not in email:
        return None
    row = get_suppression(db, email)
    if row is None:
        row = SupportEmailSuppression(
            peer_email=email,
            reason=(reason or "spam")[:32],
            source=(source or "heuristic")[:32],
            detail=(detail or "")[:255] or None,
            created_by_user_id=actor_id,
            hit_count=0,
        )
        db.add(row)
        db.flush()
        return row
    row.reason = (reason or row.reason)[:32]
    row.source = (source or row.source)[:32]
    if detail:
        row.detail = detail[:255]
    if actor_id:
        row.created_by_user_id = actor_id
    db.flush()
    return row


def note_suppression_hit(db: Session, row: SupportEmailSuppression) -> None:
    row.hit_count = int(row.hit_count or 0) + 1
    row.last_hit_at = datetime.utcnow()


def release_peer(db: Session, address: str) -> bool:
    row = get_suppression(db, address)
    if row is None:
        return False
    email = row.peer_email
    db.delete(row)
    db.query(SupportEmailThread).filter(
        SupportEmailThread.peer_email == email,
        SupportEmailThread.status == "spam",
    ).update({"status": "open"}, synchronize_session=False)
    db.flush()
    return True


def mark_thread_suppressed(
    thread: SupportEmailThread,
    inbound: SupportEmailMessage | None,
    reason: str,
) -> None:
    thread.status = "spam"
    if inbound is not None:
        inbound.process_status = "suppressed"
        inbound.skip_reason = f"suppressed:{reason}"[:120]


def _skip_row(db: Session, parsed: ParsedMail, config: EmailConfig, reason: str, *, imap_uid, mailbox) -> dict:
    row = SupportEmailMessage(
        thread_id=None,
        mailbox_config_id=config.id,
        direction="in",
        message_id=parsed.message_id,
        in_reply_to=parsed.in_reply_to or None,
        references=" ".join(parsed.references) or None,
        from_email=parsed.from_email,
        to_email=mailbox or config.from_email,
        reply_to_email=parsed.reply_to_email or None,
        subject=(parsed.subject or "")[:255],
        body_text=parsed.body,
        skip_reason=reason,
        process_status="skipped",
        imap_uid=imap_uid,
    )
    db.add(row)
    db.commit()
    return {"status": "skipped", "reason": reason, "message_id": parsed.message_id}


def _notify_operators_ticket(db: Session, ticket: Ticket, preview: str, *, created: bool) -> None:
    try:
        from app.services.notification_service import NotificationService
        from app.services.support.notification_helpers import support_operator_notification_context

        event = "support.ticket_created" if created else "support.user_reply"
        NotificationService(db).notify_support_operators(
            event_key=event,
            context=support_operator_notification_context(
                {
                    "subject": f"{'تیکت جدید' if created else 'پاسخ جدید'} #{ticket.id}: {ticket.title}",
                    "message": preview[:400],
                    "ticket_id": ticket.id,
                    "ticket_title": ticket.title,
                    "user_name": ticket.user.email if ticket.user else "",
                },
                ticket.id,
            ),
            assigned_operator_id=ticket.assigned_operator_id,
        )
    except Exception:
        logger.exception("failed to notify operators for email ticket %s", ticket.id)


def _notify_operators_guest(db: Session, thread: SupportEmailThread, preview: str) -> None:
    try:
        from app.services.notification_service import NotificationService
        from app.services.support.notification_helpers import OPERATOR_INBOX_PATH

        NotificationService(db).notify_support_operators(
            event_key="support.user_reply",
            context={
                "subject": f"ایمیل پشتیبانی از {thread.peer_email}",
                "message": preview[:400],
                "thread_id": thread.id,
                "deep_link": f"{OPERATOR_INBOX_PATH}/email",
                "action_url": f"{OPERATOR_INBOX_PATH}/email",
            },
        )
    except Exception:
        logger.exception("failed to notify operators for guest thread %s", thread.id)


def _attach_or_create_ticket(
    db: Session, thread: SupportEmailThread, parsed: ParsedMail, config: EmailConfig, user: User
) -> tuple[Ticket, bool]:
    existing = (
        db.query(Ticket)
        .options(joinedload(Ticket.status))
        .filter(Ticket.email_thread_id == thread.id)
        .first()
    )
    if existing is not None:
        if existing.user_id != user.id:
            raise RuntimeError("email thread ticket belongs to a different user")
        if existing.status and existing.status.is_final:
            existing.closed_at = None
            open_id = _open_status_id(db)
            if open_id:
                existing.status_id = open_id
        thread.user_id = user.id
        return existing, False
    category_id = _default_category_id(db, config)
    priority_id = _default_priority_id(db, config)
    status_id = _open_status_id(db)
    if not category_id or not priority_id or not status_id:
        raise RuntimeError("support metadata (category/priority/status) is missing")
    title = (parsed.subject or thread.subject or "پیام ایمیل").strip()[:255] or "پیام ایمیل"
    ticket = TicketRepository(db).create(
        {
            "title": title,
            "description": parsed.body or title,
            "user_id": user.id,
            "category_id": category_id,
            "priority_id": priority_id,
            "status_id": status_id,
            "source": "email",
            "email_thread_id": thread.id,
        }
    )
    thread.user_id = user.id
    db.commit()
    return ticket, True


def ingest_parsed_mail(
    db: Session,
    parsed: ParsedMail,
    config: EmailConfig,
    *,
    imap_uid: str | None = None,
    mailbox: str | None = None,
) -> dict:
    existing = (
        db.query(SupportEmailMessage).filter(SupportEmailMessage.message_id == parsed.message_id).first()
    )
    if existing:
        return {"status": "duplicate", "message_id": parsed.message_id, "id": existing.id}

    if parsed.skip_reason:
        return _skip_row(db, parsed, config, parsed.skip_reason, imap_uid=imap_uid, mailbox=mailbox)

    if parsed.auth_failed and _active_user_by_email(db, parsed.peer_email):
        return _skip_row(db, parsed, config, "auth-failed", imap_uid=imap_uid, mailbox=mailbox)

    if _sender_over_daily_cap(db, config, parsed.peer_email) or _from_over_daily_cap(
        db, config, parsed.from_email
    ):
        return _skip_row(db, parsed, config, "rate-limit", imap_uid=imap_uid, mailbox=mailbox)

    safe_body = neutralize_inbound_markdown(parsed.body)
    parsed = replace(parsed, body=safe_body)

    thread = _find_thread_by_headers(db, parsed, config.id)
    if thread is None:
        thread = _find_open_thread_by_peer(
            db, config.id, parsed.peer_email, parsed.subject
        )
    if thread is None:
        latest = _find_latest_thread_by_peer(db, config.id, parsed.peer_email)
        if latest is not None and (
            latest.status == "spam" or get_suppression(db, parsed.peer_email) is not None
        ):
            thread = latest
    created_thread = False
    if thread is None:
        if _new_threads_over_cap(db, config):
            return _skip_row(
                db, parsed, config, "rate-limit-global", imap_uid=imap_uid, mailbox=mailbox
            )
        thread = SupportEmailThread(
            mailbox_config_id=config.id,
            peer_email=parsed.peer_email,
            peer_name=parsed.from_name or parsed.peer_name,
            subject=strip_subject_re(parsed.subject)[:255] or "(no subject)",
            status="open",
            message_id_root=parsed.message_id,
            last_message_at=datetime.utcnow(),
        )
        db.add(thread)
        db.flush()
        created_thread = True

    inbound = SupportEmailMessage(
        thread_id=thread.id,
        mailbox_config_id=config.id,
        direction="in",
        message_id=parsed.message_id,
        in_reply_to=parsed.in_reply_to or None,
        references=" ".join(parsed.references) or None,
        from_email=parsed.from_email,
        to_email=mailbox or config.from_email,
        reply_to_email=parsed.reply_to_email or None,
        subject=(parsed.subject or "")[:255],
        body_text=parsed.body,
        process_status="received",
        imap_uid=imap_uid,
    )
    db.add(inbound)
    thread.inbound_count = int(thread.inbound_count or 0) + 1
    thread.last_message_at = datetime.utcnow()
    db.flush()

    user = find_user_by_email(db, parsed.peer_email)
    if user and normalize_email(thread.peer_email) != normalize_email(user.email):
        user = None
    result = {
        "status": "ingested",
        "message_id": parsed.message_id,
        "thread_id": thread.id,
        "ticket_id": None,
        "user_id": user.id if user else None,
        "created_thread": created_thread,
        "schedule_auto_reply": False,
        "guest_auto_reply": False,
        "auth_failed": bool(parsed.auth_failed),
        "suppressed": False,
    }
    existing_suppression = get_suppression(db, parsed.peer_email)
    heuristic_reason = None if user else heuristic_spam_reason(parsed.subject, parsed.body)
    if existing_suppression is not None:
        note_suppression_hit(db, existing_suppression)
        mark_thread_suppressed(thread, inbound, existing_suppression.reason)
        result["suppressed"] = True
    elif heuristic_reason:
        suppress_peer(
            db,
            parsed.peer_email,
            reason=heuristic_reason,
            source="heuristic",
            detail=(parsed.subject or "")[:255],
        )
        mark_thread_suppressed(thread, inbound, heuristic_reason)
        result["suppressed"] = True
    if user:
        ticket, created = _attach_or_create_ticket(db, thread, parsed, config, user)
        actor_id = user.id
        message = MessageRepository(db).create_message(
            ticket_id=ticket.id,
            sender_id=actor_id,
            sender_type=SenderType.USER,
            content=parsed.body,
            is_internal=False,
        )
        inbound.ticket_message_id = message.id
        inbound.process_status = "received"
        result["ticket_id"] = ticket.id
        db.commit()
        _notify_operators_ticket(db, ticket, parsed.body, created=created)
        from app.services.support.ticket_auto_reply_service import (
            user_requests_human,
            schedule_ticket_auto_reply,
        )

        if ticket.human_requested or user_requests_human(parsed.body) or user_requests_callback(parsed.body):
            if not ticket.human_requested:
                from app.services.support.ticket_auto_reply_service import TicketAutoReplyService

                TicketAutoReplyService(db).handoff(ticket.id, user.id)
            inbound.process_status = "needs_human"
            thread.status = "waiting_human"
            db.commit()
        elif parsed.auth_failed:
            inbound.process_status = "needs_human"
            thread.status = "waiting_human"
            db.commit()
        elif result["suppressed"]:
            inbound.process_status = "suppressed"
            db.commit()
        else:
            result["schedule_auto_reply"] = True
            schedule_ticket_auto_reply(ticket.id)
        return result

    inbound.process_status = inbound.process_status or "received"
    db.commit()
    if not result["suppressed"] or created_thread:
        _notify_operators_guest(db, thread, parsed.body)
    from app.services.support.ticket_auto_reply_service import user_requests_human
    from app.services.system_settings_service import is_support_ticket_auto_reply_enabled

    if result["suppressed"]:
        return result
    if parsed.auth_failed or user_requests_human(parsed.body) or user_requests_callback(parsed.body):
        thread.status = "waiting_human"
        inbound.process_status = "needs_human"
        db.commit()
    elif is_support_ticket_auto_reply_enabled(db) and thread.status == "open":
        if int(thread.auto_reply_count or 0) < int(config.max_auto_replies_per_thread or 3):
            result["guest_auto_reply"] = True
            from app.services.support.ticket_auto_reply_service import schedule_guest_auto_reply

            schedule_guest_auto_reply(thread.id)
    return result


def ingest_raw_message(
    db: Session,
    raw: bytes,
    config: EmailConfig,
    *,
    imap_uid: str | None = None,
) -> dict:
    too_large = len(raw) > MAX_RAW_MESSAGE
    parsed = parse_rfc822(
        raw[:MAX_RAW_MESSAGE] if too_large else raw,
        mailbox=config.from_email,
        skip_localparts=skip_localparts_for(config),
        skip_addresses=skip_addresses_for(config),
    )
    if too_large:
        parsed = replace(parsed, skip_reason="too-large", body="")
    return ingest_parsed_mail(db, parsed, config, imap_uid=imap_uid, mailbox=config.from_email)


def reply_guest_thread(db: Session, thread_id: int, content: str, *, auto_reply: bool) -> SupportEmailMessage:
    from app.services.support.support_mail_outbound import (
        build_thread_reply,
        latest_inbound_headers,
        send_support_smtp,
    )
    from app.services.support.support_mail_policy import append_assistant_footer

    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        raise RuntimeError("thread not found")
    config = db.query(EmailConfig).filter(EmailConfig.id == thread.mailbox_config_id).first()
    if config is None:
        raise RuntimeError("mailbox missing")
    body = append_assistant_footer(content) if auto_reply else content
    in_reply_to, references = latest_inbound_headers(db, thread.id)
    outgoing = build_thread_reply(
        config=config,
        thread=thread,
        body=body,
        in_reply_to=in_reply_to,
        references=references,
        auto_reply=auto_reply,
    )
    send_support_smtp(config, outgoing)
    row = SupportEmailMessage(
        thread_id=thread.id,
        mailbox_config_id=config.id,
        direction="out",
        message_id=(outgoing.get("Message-ID") or "").strip(),
        in_reply_to=in_reply_to,
        references=references,
        from_email=config.from_email,
        to_email=thread.peer_email,
        subject=thread.subject,
        body_text=body,
        process_status="replied",
    )
    db.add(row)
    thread.last_message_at = datetime.utcnow()
    if auto_reply:
        thread.auto_reply_count = int(thread.auto_reply_count or 0) + 1
    db.commit()
    db.refresh(row)
    return row
