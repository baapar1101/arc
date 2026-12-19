"""Keep the user's Grok web-search choice on each chat session.

Revision ID: 20261219_000001_ai_chat_web_search
Revises: 20261218_000004_ai_credit_plans
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261219_000001_ai_chat_web_search"
down_revision = "20261218_000004_ai_credit_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_chat_sessions",
        sa.Column(
            "web_search_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_chat_sessions", "web_search_enabled")
