from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, DateTime, Boolean, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from adapters.db.session import Base


class EmailConfig(Base):
    __tablename__ = "email_configs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    smtp_host: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_port: Mapped[int] = mapped_column(Integer, nullable=False)
    smtp_username: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_password: Mapped[str] = mapped_column(Text, nullable=False)
    use_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    use_ssl: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    from_email: Mapped[str] = mapped_column(String(255), nullable=False)
    from_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, default="transactional")
    imap_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    imap_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    imap_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    imap_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    imap_use_ssl: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    imap_folder: Mapped[str] = mapped_column(String(100), nullable=False, default="INBOX")
    imap_sent_folder: Mapped[str] = mapped_column(String(100), nullable=False, default="Sent")
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    support_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    support_category_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    support_priority_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skip_localparts: Mapped[str | None] = mapped_column(Text, nullable=True)
    skip_addresses: Mapped[str | None] = mapped_column(Text, nullable=True)
    max_auto_replies_per_thread: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_inbound_per_sender_day: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    max_new_threads_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    poll_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    imap_uidvalidity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imap_last_uid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_poll_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
