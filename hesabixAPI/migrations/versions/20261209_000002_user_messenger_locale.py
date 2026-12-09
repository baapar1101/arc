"""Persist messenger bot language on users."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261209_000002_user_messenger_locale"
down_revision = "20261209_000001_bale_ai_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column("users", sa.Column("messenger_locale", sa.String(length=16), nullable=True))


def downgrade() -> None:
	op.drop_column("users", "messenger_locale")
