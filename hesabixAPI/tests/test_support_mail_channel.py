"""Support mailbox ingest: skip, member tickets, guest threads, one AI scheduler."""

from __future__ import annotations

from email.message import EmailMessage
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from adapters.db.models.email_config import EmailConfig
from adapters.db.models.support.category import Category
from adapters.db.models.support.email_thread import (
    SupportEmailMessage,
    SupportEmailSuppression,
    SupportEmailThread,
)
from adapters.db.models.support.message import Message
from adapters.db.models.support.priority import Priority
from adapters.db.models.support.status import Status
from adapters.db.models.support.ticket import Ticket
from adapters.db.models.user import User
from app.services.support.support_mail_parse import parse_rfc822
from app.services.support.support_mail_policy import (
    append_assistant_footer,
    auto_reply_skip_reason,
    heuristic_spam_reason,
    ticket_user_notify_channels,
)
from app.services.support.support_mail_outbound import build_thread_reply
from app.services.support.support_mail_service import ingest_raw_message, release_peer


def _raw(
    *,
    from_addr: str,
    to_addr: str = "hi@hesabix.ir",
    subject: str = "Help",
    body: str = "I need help with an invoice",
    message_id: str = "<one@test>",
    extra: dict[str, str] | None = None,
) -> bytes:
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    if extra:
        for key, value in extra.items():
            msg[key] = value
    msg.set_content(body)
    return msg.as_bytes()


def test_skip_auto_submitted_and_noreply():
    mailbox = "hi@hesabix.ir"
    auto = parse_rfc822(
        _raw(from_addr="user@example.com", extra={"Auto-Submitted": "auto-replied"}),
        mailbox=mailbox,
    )
    assert auto.skip_reason and auto.skip_reason.startswith("auto-submitted")

    own = parse_rfc822(
        _raw(from_addr="user@example.com", extra={"X-Hesabix-Auto-Reply": "ticket-engine"}),
        mailbox=mailbox,
    )
    assert own.skip_reason == "own-auto-reply"

    noreply = parse_rfc822(_raw(from_addr="noreply@example.com"), mailbox=mailbox)
    assert noreply.skip_reason and "automated-sender" in noreply.skip_reason

    list_mail = parse_rfc822(
        _raw(from_addr="list@example.com", extra={"List-Unsubscribe": "<mailto:x>"}),
        mailbox=mailbox,
    )
    assert list_mail.skip_reason == "mailing-list"

    ok = parse_rfc822(_raw(from_addr="member@example.com"), mailbox=mailbox)
    assert ok.skip_reason is None
    assert ok.peer_email == "member@example.com"


def test_notify_channels_omit_email_when_thread_exists():
    with_thread = SimpleNamespace(email_thread_id=9)
    without = SimpleNamespace(email_thread_id=None)
    assert "email" not in ticket_user_notify_channels(with_thread)
    assert "email" in ticket_user_notify_channels(without)
    assert "inapp" in ticket_user_notify_channels(with_thread)


def test_assistant_footer_once():
    text = append_assistant_footer("سلام")
    assert "پشتیبان انسانی" in text
    assert append_assistant_footer(text) == text


@pytest.fixture
def mailbox_db():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    with engine.begin() as connection:
        for model in (
            User,
            EmailConfig,
            Category,
            Priority,
            Status,
            SupportEmailThread,
            Ticket,
            Message,
            SupportEmailMessage,
            SupportEmailSuppression,
        ):
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine) as db:
        db.add(
            EmailConfig(
                name="support",
                smtp_host="smtp.example",
                smtp_port=587,
                smtp_username="hi@hesabix.ir",
                smtp_password="x",
                from_email="hi@hesabix.ir",
                from_name="Hesabix",
                purpose="support",
                support_enabled=True,
                imap_host="imap.example",
                max_auto_replies_per_thread=3,
                max_inbound_per_sender_day=10,
            )
        )
        db.add(Category(name="general", is_active=True))
        db.add(Priority(name="normal", order=1))
        db.add(Status(name="open", is_final=False))
        db.add(
            User(
                email="member@example.com",
                password_hash="x",
                referral_code="mem1",
                is_active=True,
                email_verified=True,
            )
        )
        db.commit()
        yield db


def test_member_mail_creates_ticket_and_schedules_once(mailbox_db, monkeypatch):
    scheduled = []
    guest = []
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: scheduled.append(ticket_id),
    )
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: guest.append(thread_id),
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_ticket",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    config = mailbox_db.query(EmailConfig).first()
    first = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="Member@example.com", message_id="<m1@test>", body="موجودی فاکتور"),
        config,
        imap_uid="1",
    )
    assert first["status"] == "ingested"
    assert first["ticket_id"]
    assert first["schedule_auto_reply"] is True
    assert first["guest_auto_reply"] is False
    assert scheduled == [first["ticket_id"]]
    assert guest == []
    assert mailbox_db.query(Ticket).count() == 1
    ticket = mailbox_db.query(Ticket).one()
    assert ticket.source == "email"
    assert ticket.email_thread_id == first["thread_id"]
    assert mailbox_db.query(Message).count() == 1

    dup = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="Member@example.com", message_id="<m1@test>", body="موجودی فاکتور"),
        config,
        imap_uid="1",
    )
    assert dup["status"] == "duplicate"
    assert scheduled == [first["ticket_id"]]
    assert mailbox_db.query(Ticket).count() == 1
    assert mailbox_db.query(Message).count() == 1


def test_guest_mail_stays_thread_and_does_not_schedule_ticket_ai(mailbox_db, monkeypatch):
    scheduled = []
    guest = []
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: scheduled.append(ticket_id),
    )
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: guest.append(thread_id),
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_ticket",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.system_settings_service.is_support_ticket_auto_reply_enabled",
        lambda db: True,
    )
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="guest@example.com", message_id="<g1@test>"),
        config,
        imap_uid="2",
    )
    assert result["ticket_id"] is None
    assert result["user_id"] is None
    assert result["guest_auto_reply"] is True
    assert result["schedule_auto_reply"] is False
    assert scheduled == []
    assert guest == [result["thread_id"]]
    assert mailbox_db.query(Ticket).count() == 0
    thread = mailbox_db.query(SupportEmailThread).one()
    assert thread.peer_email == "guest@example.com"
    assert thread.user_id is None


def test_member_human_request_does_not_schedule_auto_reply(mailbox_db, monkeypatch):
    scheduled = []
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: scheduled.append(ticket_id),
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_ticket",
        lambda *args, **kwargs: None,
    )

    class _FakeService:
        def __init__(self, db):
            self.db = db

        def handoff(self, ticket_id, actor_user_id):
            ticket = self.db.query(Ticket).filter(Ticket.id == ticket_id).first()
            ticket.human_requested = True

    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.TicketAutoReplyService",
        _FakeService,
    )
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="member@example.com",
            message_id="<h1@test>",
            body="لطفاً پشتیبان انسانی",
        ),
        config,
        imap_uid="3",
    )
    assert result["schedule_auto_reply"] is False
    assert scheduled == []
    ticket = mailbox_db.query(Ticket).one()
    assert ticket.human_requested is True


def test_auto_reply_headers_on_outbound():
    config = SimpleNamespace(
        from_name="Hesabix",
        from_email="hi@hesabix.ir",
        verify_tls=True,
    )
    thread = SimpleNamespace(peer_email="guest@example.com", subject="Help")
    outgoing = build_thread_reply(
        config=config,
        thread=thread,
        body="ok",
        in_reply_to="<in@test>",
        references="<in@test>",
        auto_reply=True,
    )
    assert outgoing["Auto-Submitted"] == "auto-replied"
    assert outgoing["X-Hesabix-Auto-Reply"] == "ticket-engine"
    human = build_thread_reply(
        config=config,
        thread=thread,
        body="ok",
        in_reply_to=None,
        references=None,
        auto_reply=False,
    )
    assert human.get("Auto-Submitted") is None


def test_skipped_mail_is_stored_without_ticket(mailbox_db):
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="noreply@example.com",
            message_id="<skip@test>",
            extra={"Auto-Submitted": "auto-generated"},
        ),
        config,
        imap_uid="9",
    )
    assert result["status"] == "skipped"
    assert mailbox_db.query(Ticket).count() == 0
    row = mailbox_db.query(SupportEmailMessage).one()
    assert row.process_status == "skipped"
    assert row.thread_id is None


def test_reply_to_does_not_override_third_party_from():
    hijack = parse_rfc822(
        _raw(
            from_addr="attacker@evil.com",
            extra={"Reply-To": "member@example.com"},
        ),
        mailbox="hi@hesabix.ir",
    )
    assert hijack.skip_reason is None
    assert hijack.peer_email == "attacker@evil.com"

    mailbox_bounce = parse_rfc822(
        _raw(
            from_addr="hi@hesabix.ir",
            extra={"Reply-To": "guest@example.com"},
        ),
        mailbox="hi@hesabix.ir",
    )
    assert mailbox_bounce.skip_reason is None
    assert mailbox_bounce.peer_email == "guest@example.com"

    noreply = parse_rfc822(
        _raw(
            from_addr="noreply@evil.com",
            extra={"Reply-To": "member@example.com"},
        ),
        mailbox="hi@hesabix.ir",
    )
    assert noreply.skip_reason and "automated-sender" in noreply.skip_reason
    assert noreply.peer_email == "noreply@evil.com"


def test_header_thread_hijack_does_not_attach_member(mailbox_db, monkeypatch):
    scheduled = []
    guest = []
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: scheduled.append(ticket_id),
    )
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: guest.append(thread_id),
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_ticket",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.system_settings_service.is_support_ticket_auto_reply_enabled",
        lambda db: True,
    )
    config = mailbox_db.query(EmailConfig).first()
    first = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="member@example.com", message_id="<m-lock@test>"),
        config,
        imap_uid="20",
    )
    hijack = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="attacker@evil.com",
            message_id="<atk@test>",
            extra={"In-Reply-To": "<m-lock@test>", "Reply-To": "member@example.com"},
        ),
        config,
        imap_uid="21",
    )
    assert hijack["status"] == "ingested"
    assert hijack["ticket_id"] is None
    assert hijack["user_id"] is None
    assert hijack["thread_id"] != first["thread_id"]
    assert mailbox_db.query(Ticket).count() == 1
    assert mailbox_db.query(SupportEmailThread).count() == 2
    member_thread = mailbox_db.query(SupportEmailThread).filter(
        SupportEmailThread.id == first["thread_id"]
    ).one()
    assert member_thread.peer_email == "member@example.com"


def test_unverified_member_stays_guest(mailbox_db, monkeypatch):
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: None,
    )
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.system_settings_service.is_support_ticket_auto_reply_enabled",
        lambda db: False,
    )
    mailbox_db.add(
        User(
            email="unverified@example.com",
            password_hash="x",
            referral_code="unv1",
            is_active=True,
            email_verified=False,
        )
    )
    mailbox_db.commit()
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="unverified@example.com", message_id="<unv@test>"),
        config,
        imap_uid="30",
    )
    assert result["ticket_id"] is None
    assert result["user_id"] is None
    assert mailbox_db.query(Ticket).count() == 0


def test_dmarc_fail_member_is_quarantined(mailbox_db):
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="member@example.com",
            message_id="<dmarc@test>",
            extra={"Authentication-Results": "mx.example; dmarc=fail"},
        ),
        config,
        imap_uid="31",
    )
    assert result["status"] == "skipped"
    assert result["reason"] == "auth-failed"
    assert mailbox_db.query(Ticket).count() == 0


def test_dmarc_fail_guest_has_no_auto_reply(mailbox_db, monkeypatch):
    guest = []
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: guest.append(thread_id),
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.system_settings_service.is_support_ticket_auto_reply_enabled",
        lambda db: True,
    )
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="guest-fail@example.com",
            message_id="<gdmarc@test>",
            extra={"Authentication-Results": "mx.example; spf=fail; dkim=fail; dmarc=fail"},
        ),
        config,
        imap_uid="32",
    )
    assert result["status"] == "ingested"
    assert result["guest_auto_reply"] is False
    assert guest == []
    thread = mailbox_db.query(SupportEmailThread).one()
    assert thread.status == "waiting_human"


def test_new_thread_daily_cap(mailbox_db, monkeypatch):
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.system_settings_service.is_support_ticket_auto_reply_enabled",
        lambda db: True,
    )
    config = mailbox_db.query(EmailConfig).first()
    config.max_new_threads_per_day = 1
    mailbox_db.commit()
    first = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="cap1@example.com", message_id="<cap1@test>"),
        config,
        imap_uid="40",
    )
    second = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="cap2@example.com", message_id="<cap2@test>"),
        config,
        imap_uid="41",
    )
    assert first["status"] == "ingested"
    assert second["status"] == "skipped"
    assert second["reason"] == "rate-limit-global"
    assert mailbox_db.query(SupportEmailThread).count() == 1


def test_inbound_markdown_links_are_neutralized(mailbox_db, monkeypatch):
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_ticket",
        lambda *args, **kwargs: None,
    )
    config = mailbox_db.query(EmailConfig).first()
    ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="member@example.com",
            message_id="<md@test>",
            body="Click [here](http://evil.example/phish) please",
        ),
        config,
        imap_uid="50",
    )
    message = mailbox_db.query(Message).one()
    assert "](" not in message.content
    assert "here (http://evil.example/phish)" in message.content


def test_fanout_refuses_peer_mismatch(mailbox_db, monkeypatch):
    from app.services.support.support_mail_outbound import fanout_ticket_message

    sent = []
    monkeypatch.setattr(
        "app.services.support.support_mail_outbound.send_support_smtp",
        lambda *args, **kwargs: sent.append(1) or "ok",
    )
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_ticket_auto_reply",
        lambda ticket_id: None,
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_ticket",
        lambda *args, **kwargs: None,
    )
    config = mailbox_db.query(EmailConfig).first()
    result = ingest_raw_message(
        mailbox_db,
        _raw(from_addr="member@example.com", message_id="<fan@test>"),
        config,
        imap_uid="60",
    )
    ticket = mailbox_db.query(Ticket).one()
    thread = mailbox_db.query(SupportEmailThread).filter(
        SupportEmailThread.id == result["thread_id"]
    ).one()
    thread.peer_email = "attacker@evil.com"
    mailbox_db.commit()
    message = mailbox_db.query(Message).one()
    assert fanout_ticket_message(mailbox_db, ticket, message, auto_reply=True) is False
    assert sent == []


def test_blocked_metadata_host_and_folder_sanitize():
    from app.services.mail_secrets import (
        assert_mail_host_allowed,
        is_blocked_mail_host,
        sanitize_imap_folder,
    )

    assert is_blocked_mail_host("169.254.169.254")
    assert is_blocked_mail_host("metadata.google.internal")
    assert not is_blocked_mail_host("127.0.0.1")
    assert not is_blocked_mail_host("imap.example.com")
    assert sanitize_imap_folder('INBOX"\nUID SEARCH') == "INBOX"
    assert sanitize_imap_folder("Sent") == "Sent"
    try:
        assert_mail_host_allowed("169.254.169.254")
        raise AssertionError("metadata host must be rejected")
    except RuntimeError:
        pass


_SPAM_BODY = (
    "تخفیف ویژه فقط امروز! click here limited time offer "
    "http://spam.example/a http://spam.example/b "
    "http://spam.example/c http://spam.example/d"
)


def test_heuristic_spam_reason_and_ai_skip_marker():
    assert heuristic_spam_reason("Help", "I need help with an invoice") is None
    assert heuristic_spam_reason("Sale", _SPAM_BODY) in {"spam", "ads"}
    assert auto_reply_skip_reason("[[HESABIX_SKIP:spam]]") == "spam"
    assert auto_reply_skip_reason("سلام، فاکتور شما ثبت شد") is None


def test_spam_sender_skips_ai_on_later_mail(mailbox_db, monkeypatch):
    guest = []
    monkeypatch.setattr(
        "app.services.support.ticket_auto_reply_service.schedule_guest_auto_reply",
        lambda thread_id: guest.append(thread_id),
    )
    monkeypatch.setattr(
        "app.services.support.support_mail_service._notify_operators_guest",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.services.system_settings_service.is_support_ticket_auto_reply_enabled",
        lambda db: True,
    )
    config = mailbox_db.query(EmailConfig).first()
    first = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="spammer@ads.example",
            message_id="<spam1@test>",
            subject="Sale",
            body=_SPAM_BODY,
        ),
        config,
        imap_uid="70",
    )
    assert first["status"] == "ingested"
    assert first["suppressed"] is True
    assert first["guest_auto_reply"] is False
    assert guest == []
    thread = mailbox_db.query(SupportEmailThread).one()
    assert thread.status == "spam"
    assert mailbox_db.query(SupportEmailSuppression).count() == 1

    second = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="spammer@ads.example",
            message_id="<spam2@test>",
            subject="Help",
            body="I need help with an invoice",
        ),
        config,
        imap_uid="71",
    )
    assert second["suppressed"] is True
    assert second["guest_auto_reply"] is False
    assert guest == []
    assert second["thread_id"] == first["thread_id"]
    suppression = mailbox_db.query(SupportEmailSuppression).one()
    assert suppression.hit_count >= 1

    assert release_peer(mailbox_db, "spammer@ads.example") is True
    mailbox_db.commit()
    assert mailbox_db.query(SupportEmailSuppression).count() == 0
    thread = mailbox_db.query(SupportEmailThread).one()
    assert thread.status == "open"

    third = ingest_raw_message(
        mailbox_db,
        _raw(
            from_addr="spammer@ads.example",
            message_id="<spam3@test>",
            subject="Help",
            body="I need help with an invoice",
        ),
        config,
        imap_uid="72",
    )
    assert third["suppressed"] is False
    assert third["guest_auto_reply"] is True
    assert guest == [third["thread_id"]]
