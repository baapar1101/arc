from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from adapters.db.session import Base

GRANT_STATUS_PENDING = "pending"
GRANT_STATUS_ACTIVE = "active"
GRANT_STATUS_DENIED = "denied"
GRANT_STATUS_REVOKED = "revoked"
LIVE_GRANT_STATUSES = (GRANT_STATUS_PENDING, GRANT_STATUS_ACTIVE)


class TicketBusinessGrant(Base):
    """رضایت صاحب تیکت برای خواندن دادهٔ یک کسب‌وکار توسط AI پشتیبانی."""

    __tablename__ = "support_ticket_business_grants"
    __table_args__ = (
        Index(
            "uq_support_ticket_business_grants_live_ticket",
            "ticket_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'active')"),
        ),
        Index("ix_support_ticket_business_grants_ticket_id", "ticket_id"),
        Index("ix_support_ticket_business_grants_business_id", "business_id"),
        Index("ix_support_ticket_business_grants_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=GRANT_STATUS_PENDING)
    requested_by_operator_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    granted_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    scopes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    ticket = relationship("Ticket", foreign_keys=[ticket_id])
    business = relationship("Business", foreign_keys=[business_id])
