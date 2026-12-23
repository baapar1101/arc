"""Bind each chat session to a Grok agent so Cursor voice can mint against it.

Revision ID: 20261223_000002_voice_cursor_grok_agent
Revises: 20261223_000001_workflow_automation_skill
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261223_000002_voice_cursor_grok_agent"
down_revision = "20261223_000001_workflow_automation_skill"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column(
		"ai_chat_sessions",
		sa.Column("grok_agent_id", sa.String(length=128), nullable=True),
	)


def downgrade() -> None:
	op.drop_column("ai_chat_sessions", "grok_agent_id")
