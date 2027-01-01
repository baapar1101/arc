"""Store platform database backup history.

Revision ID: 20270101_000001_platform_database_backups
Revises: 20261223_000002_voice_cursor_grok_agent
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270101_000001_platform_database_backups"
down_revision = "20261223_000002_voice_cursor_grok_agent"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.create_table(
		"platform_database_backups",
		sa.Column("id", sa.String(length=36), primary_key=True),
		sa.Column("status", sa.String(length=20), nullable=False),
		sa.Column("trigger", sa.String(length=20), nullable=False),
		sa.Column("destination_type", sa.String(length=20), nullable=False),
		sa.Column("storage_config_id", sa.String(length=36), nullable=True),
		sa.Column("filename", sa.String(length=255), nullable=False),
		sa.Column("size_bytes", sa.BigInteger(), nullable=True),
		sa.Column("local_path", sa.Text(), nullable=True),
		sa.Column("remote_key", sa.Text(), nullable=True),
		sa.Column("error_message", sa.Text(), nullable=True),
		sa.Column("job_id", sa.String(length=64), nullable=True),
		sa.Column("created_by", sa.Integer(), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False),
		sa.Column("started_at", sa.DateTime(), nullable=True),
		sa.Column("finished_at", sa.DateTime(), nullable=True),
	)
	op.create_index("ix_platform_database_backups_created_at", "platform_database_backups", ["created_at"])
	op.create_index("ix_platform_database_backups_status", "platform_database_backups", ["status"])


def downgrade() -> None:
	op.drop_index("ix_platform_database_backups_status", table_name="platform_database_backups")
	op.drop_index("ix_platform_database_backups_created_at", table_name="platform_database_backups")
	op.drop_table("platform_database_backups")
