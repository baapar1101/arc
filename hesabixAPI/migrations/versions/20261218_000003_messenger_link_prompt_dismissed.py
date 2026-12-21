"""Persist user opt-out for the messenger link prompt.

Revision ID: 20261218_000003_messenger_link_prompt_dismissed
Revises: 20261218_000002_ai_chat_generated_files
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261218_000003_messenger_link_prompt_dismissed"
down_revision = "20261218_000002_ai_chat_generated_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column(
		"users",
		sa.Column(
			"messenger_link_prompt_dismissed",
			sa.Boolean(),
			nullable=False,
			server_default=sa.false(),
		),
	)


def downgrade() -> None:
	op.drop_column("users", "messenger_link_prompt_dismissed")
