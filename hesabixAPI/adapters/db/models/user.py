from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, DateTime, Boolean, Integer, BigInteger, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from adapters.db.session import Base


class User(Base):
	__tablename__ = "users"

	id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
	email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
	mobile: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
	first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
	last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
	password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
	is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
	email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
	mobile_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
	# Marketing/Referral fields
	referral_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
	referred_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
	# App permissions
	app_permissions: Mapped[dict | None] = mapped_column(JSON, nullable=True)
	# Telegram linking
	# استفاده از BigInteger به جای Integer چون chat_id تلگرام می‌تواند بزرگ‌تر از INT max باشد
	telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
	telegram_connected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
	# Bale messenger linking
	bale_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
	bale_connected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
	# زبان انتخاب‌شده در ربات تلگرام/بله (fa, en, …)
	messenger_locale: Mapped[str | None] = mapped_column(String(16), nullable=True)
	# اگر True باشد دیالوگ اتصال تلگرام/بله بعد از باز شدن برنامه نشان داده نمی‌شود
	messenger_link_prompt_dismissed: Mapped[bool] = mapped_column(
		Boolean, default=False, nullable=False, server_default="false"
	)
	created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
	updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
	# آخرین فعالیت اپ (ضربان از کلاینت؛ برای نمایش آنلاین/اخیر بدون Redis)
	last_activity_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
	# شناسه فایل ذخیره‌سازی شده برای امضای کاربر (ارجاع به جدول file_storage)
	signature_file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
	# شناسه فایل تصویر پروفایل کاربر (جدا از امضای اسناد)
	avatar_file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
	
	# Support relationships
	tickets = relationship("Ticket", foreign_keys="Ticket.user_id", back_populates="user")
	
	# Business relationships - using business_permissions instead
	# businesses = relationship("BusinessUser", back_populates="user", cascade="all, delete-orphan")


