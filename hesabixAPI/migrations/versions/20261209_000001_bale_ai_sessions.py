"""Bale AI chat sessions (parity with telegram_ai_sessions)."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261209_000001_bale_ai_sessions"
down_revision = "20261207_000001_support_email_channel"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.create_table(
		"bale_ai_sessions",
		sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
		sa.Column("user_id", sa.Integer(), nullable=False),
		sa.Column("chat_id", sa.BigInteger(), nullable=False),
		sa.Column("session_id", sa.Integer(), nullable=True),
		sa.Column("business_id", sa.Integer(), nullable=True),
		sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
		sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
		sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
		sa.ForeignKeyConstraint(["session_id"], ["ai_chat_sessions.id"], ondelete="SET NULL"),
		sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
		sa.PrimaryKeyConstraint("id"),
	)
	op.create_index("ix_bale_ai_sessions_user_id", "bale_ai_sessions", ["user_id"], unique=False)
	op.create_index("ix_bale_ai_sessions_chat_id", "bale_ai_sessions", ["chat_id"], unique=False)
	op.create_index("ix_bale_ai_sessions_session_id", "bale_ai_sessions", ["session_id"], unique=False)
	op.create_index("ix_bale_ai_sessions_business_id", "bale_ai_sessions", ["business_id"], unique=False)
	op.create_index(
		"ix_bale_ai_sessions_user_chat_active",
		"bale_ai_sessions",
		["user_id", "chat_id", "is_active"],
		unique=False,
	)


def downgrade() -> None:
	op.drop_index("ix_bale_ai_sessions_user_chat_active", table_name="bale_ai_sessions")
	op.drop_index("ix_bale_ai_sessions_business_id", table_name="bale_ai_sessions")
	op.drop_index("ix_bale_ai_sessions_session_id", table_name="bale_ai_sessions")
	op.drop_index("ix_bale_ai_sessions_chat_id", table_name="bale_ai_sessions")
	op.drop_index("ix_bale_ai_sessions_user_id", table_name="bale_ai_sessions")
	op.drop_table("bale_ai_sessions")
