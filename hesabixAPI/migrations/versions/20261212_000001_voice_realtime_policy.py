"""Admin switch for pipeline voice vs ChatGPT/GPT realtime."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261212_000001_voice_realtime_policy"
down_revision = "20261209_000002_user_messenger_locale"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column(
		"ai_voice_policy",
		sa.Column(
			"conversation_mode",
			sa.String(length=20),
			nullable=False,
			server_default="pipeline",
		),
	)
	op.add_column(
		"ai_voice_policy",
		sa.Column(
			"realtime_upstream",
			sa.String(length=20),
			nullable=False,
			server_default="auto",
		),
	)
	op.add_column(
		"ai_voice_policy",
		sa.Column("realtime_model_code", sa.String(length=80), nullable=True),
	)


def downgrade() -> None:
	op.drop_column("ai_voice_policy", "realtime_model_code")
	op.drop_column("ai_voice_policy", "realtime_upstream")
	op.drop_column("ai_voice_policy", "conversation_mode")
