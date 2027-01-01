from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from adapters.db.session import Base


class PlatformDatabaseBackup(Base):
	__tablename__ = "platform_database_backups"

	id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
	status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
	trigger: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
	destination_type: Mapped[str] = mapped_column(String(20), nullable=False, default="local")
	storage_config_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
	filename: Mapped[str] = mapped_column(String(255), nullable=False)
	size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
	local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
	remote_key: Mapped[str | None] = mapped_column(Text, nullable=True)
	error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
	job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
	created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
	created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
	started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
	finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
