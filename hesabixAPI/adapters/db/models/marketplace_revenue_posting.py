from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from adapters.db.session import Base


class MarketplaceRevenuePosting(Base):
    __tablename__ = "marketplace_revenue_postings"
    __table_args__ = (
        Index("ix_marketplace_revenue_postings_due", "status", "available_at"),
        Index("ix_marketplace_revenue_postings_recipient", "business_id", "paid_at"),
    )

    wallet_transaction_id: Mapped[int] = mapped_column(
        ForeignKey("wallet_transactions.id", ondelete="CASCADE"), primary_key=True
    )
    order_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    currency_id: Mapped[int] = mapped_column(ForeignKey("currencies.id", ondelete="RESTRICT"))
    plugin_name: Mapped[str] = mapped_column(String(255))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))
