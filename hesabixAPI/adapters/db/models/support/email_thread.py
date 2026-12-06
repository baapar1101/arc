from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from adapters.db.session import Base


class SupportEmailThread(Base):
    __tablename__ = "support_email_threads"
    __table_args__ = (
        Index("ix_support_email_threads_peer_email", "peer_email"),
        Index("ix_support_email_threads_mailbox_config_id", "mailbox_config_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    mailbox_config_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_configs.id", ondelete="CASCADE"), nullable=False
    )
    peer_email: Mapped[str] = mapped_column(String(255), nullable=False)
    peer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    message_id_root: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    auto_reply_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inbound_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    messages = relationship(
        "SupportEmailMessage",
        back_populates="thread",
        cascade="all, delete-orphan",
        order_by="SupportEmailMessage.created_at",
    )


class SupportEmailMessage(Base):
    __tablename__ = "support_email_messages"
    __table_args__ = (
        UniqueConstraint("message_id", name="uq_support_email_messages_message_id"),
        Index("ix_support_email_messages_thread_id", "thread_id"),
        Index("ix_support_email_messages_process_status", "process_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    thread_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("support_email_threads.id", ondelete="CASCADE"), nullable=True
    )
    mailbox_config_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_configs.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    in_reply_to: Mapped[str | None] = mapped_column(String(255), nullable=True)
    references: Mapped[str | None] = mapped_column(Text, nullable=True)
    from_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    to_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    reply_to_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ticket_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("support_messages.id", ondelete="SET NULL"), nullable=True
    )
    skip_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    process_status: Mapped[str] = mapped_column(String(32), nullable=False, default="received")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    imap_uid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    thread = relationship("SupportEmailThread", back_populates="messages")


class SupportEmailSuppression(Base):
    """Senders whose later mail must not consume the ticket AI."""

    __tablename__ = "support_email_suppressions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    peer_email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    reason: Mapped[str] = mapped_column(String(32), nullable=False, default="spam")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="heuristic")
    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_hit_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
