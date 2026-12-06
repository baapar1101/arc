"""SMTP fan-out for support tickets that originated from email."""

from __future__ import annotations

import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from sqlalchemy.orm import Session

from adapters.db.models.email_config import EmailConfig
from adapters.db.models.support.email_thread import SupportEmailMessage, SupportEmailThread
from adapters.db.models.support.message import Message
from adapters.db.models.support.ticket import Ticket
from adapters.db.models.user import User
from app.services.mail_secrets import assert_mail_host_allowed, smtp_password_plain
from app.services.support.support_mail_parse import normalize_email, sanitize_header

logger = logging.getLogger(__name__)


def _ssl_context(verify: bool) -> ssl.SSLContext:
    if verify:
        return ssl.create_default_context()
    return ssl._create_unverified_context()


def _reply_subject(subject: str) -> str:
    text = sanitize_header(subject) or ""
    if text.lower().startswith("re:"):
        return text or "Re:"
    return f"Re: {text}" if text else "Re:"


def send_support_smtp(config: EmailConfig, outgoing: EmailMessage) -> str:
    raw = outgoing.as_bytes()
    recipient = parseaddr(outgoing.get("To") or "")[1]
    if not recipient:
        raise RuntimeError("outgoing support mail has no recipient")
    assert_mail_host_allowed(config.smtp_host)
    context = _ssl_context(bool(config.verify_tls))
    if config.use_ssl:
        smtp = smtplib.SMTP_SSL(config.smtp_host, config.smtp_port, timeout=30, context=context)
    else:
        smtp = smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=30)
    try:
        smtp.ehlo()
        if config.use_tls and not config.use_ssl:
            smtp.starttls(context=context)
            smtp.ehlo()
        smtp.login(config.smtp_username, smtp_password_plain(config))
        smtp.sendmail(config.from_email, [recipient], raw)
    finally:
        try:
            smtp.quit()
        except Exception:
            pass
    return recipient


def build_thread_reply(
    *,
    config: EmailConfig,
    thread: SupportEmailThread,
    body: str,
    in_reply_to: str | None,
    references: str | None,
    auto_reply: bool,
) -> EmailMessage:
    outgoing = EmailMessage()
    outgoing["From"] = f"{sanitize_header(config.from_name)} <{config.from_email}>"
    outgoing["To"] = sanitize_header(thread.peer_email)
    outgoing["Subject"] = _reply_subject(thread.subject)
    outgoing["Date"] = formatdate(localtime=True)
    domain = (config.from_email or "hesabix.ir").split("@")[-1]
    outgoing["Message-ID"] = make_msgid(domain=domain)
    if in_reply_to:
        outgoing["In-Reply-To"] = sanitize_header(in_reply_to)
    if references:
        outgoing["References"] = sanitize_header(references)
    if auto_reply:
        outgoing["Auto-Submitted"] = "auto-replied"
        outgoing["X-Auto-Response-Suppress"] = "All"
        outgoing["X-Hesabix-Auto-Reply"] = "ticket-engine"
    outgoing.set_content(body)
    return outgoing


def latest_inbound_headers(db: Session, thread_id: int) -> tuple[str | None, str | None]:
    inbound = (
        db.query(SupportEmailMessage)
        .filter(
            SupportEmailMessage.thread_id == thread_id,
            SupportEmailMessage.direction == "in",
        )
        .order_by(SupportEmailMessage.id.desc())
        .first()
    )
    if inbound is None:
        return None, None
    refs = inbound.references or ""
    if inbound.message_id:
        refs = f"{refs} {inbound.message_id}".strip()
    return inbound.message_id, refs or None


def fanout_ticket_message(
    db: Session,
    ticket: Ticket,
    message: Message,
    *,
    auto_reply: bool,
) -> bool:
    """Send the ticket message over the original email thread. Returns True if SMTP ran."""
    thread_id = getattr(ticket, "email_thread_id", None)
    if not thread_id:
        return False
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        return False
    user_email = ""
    if getattr(ticket, "user", None) is not None and getattr(ticket.user, "email", None):
        user_email = normalize_email(ticket.user.email)
    elif ticket.user_id:
        owner = db.query(User).filter(User.id == ticket.user_id).first()
        user_email = normalize_email(owner.email if owner else "")
    if not user_email or normalize_email(thread.peer_email) != user_email:
        logger.warning(
            "refusing support SMTP fan-out identity mismatch ticket=%s thread=%s peer=%s user=%s",
            ticket.id,
            thread.id,
            thread.peer_email,
            user_email,
        )
        return False
    config = db.query(EmailConfig).filter(EmailConfig.id == thread.mailbox_config_id).first()
    if config is None:
        logger.warning("support mailbox missing for thread %s", thread_id)
        return False
    in_reply_to, references = latest_inbound_headers(db, thread.id)
    outgoing = build_thread_reply(
        config=config,
        thread=thread,
        body=message.content or "",
        in_reply_to=in_reply_to,
        references=references,
        auto_reply=auto_reply,
    )
    message_id = sanitize_header(outgoing.get("Message-ID"))
    existing = db.query(SupportEmailMessage).filter(SupportEmailMessage.message_id == message_id).first()
    if existing:
        return True
    try:
        send_support_smtp(config, outgoing)
        status = "replied"
        error = None
    except Exception as exc:
        logger.exception("support SMTP fan-out failed ticket=%s thread=%s", ticket.id, thread.id)
        status = "failed"
        error = str(exc)[:2000]
    row = SupportEmailMessage(
        thread_id=thread.id,
        mailbox_config_id=config.id,
        direction="out",
        message_id=message_id,
        in_reply_to=in_reply_to,
        references=references,
        from_email=config.from_email,
        to_email=thread.peer_email,
        subject=_reply_subject(thread.subject),
        body_text=message.content or "",
        ticket_message_id=message.id,
        process_status=status,
        last_error=error,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    thread.last_message_at = row.created_at
    if auto_reply and status == "replied":
        thread.auto_reply_count = int(thread.auto_reply_count or 0) + 1
    db.commit()
    return status == "replied"
