from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from adapters.db.session import Base


class AIUserInvoice(Base):
    __tablename__ = "ai_user_invoices"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id: Mapped[int] = mapped_column(Integer, ForeignKey("ai_plans.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    invoice_type: Mapped[str] = mapped_column(String(20), nullable=False, default="purchase")
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    currency_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("currencies.id", ondelete="RESTRICT"), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="awaiting_payment", index=True)
    period: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payment_session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gateway_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gateway_provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    gateway_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    gateway_trace: Mapped[str | None] = mapped_column(String(120), nullable=True)
    coverage_starts_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    coverage_ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    plan = relationship("AIPlan")
    user = relationship("User")


class AIUserPaymentSession(Base):
    __tablename__ = "ai_user_payment_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id: Mapped[int] = mapped_column(Integer, ForeignKey("ai_user_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    gateway_id: Mapped[int] = mapped_column(Integer, ForeignKey("payment_gateways.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created", index=True)
    external_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    verify_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    client_return_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
