"""Double free AI credits and raise paid plan credits 6x.

Revision ID: 20261219_000002_ai_quota_free_double_paid_6x
Revises: 20261219_000001_ai_chat_web_search
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261219_000002_ai_quota_free_double_paid_6x"
down_revision = "20261219_000001_ai_chat_web_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
	conn = op.get_bind()
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET daily_credits = CASE WHEN daily_credits IS NULL THEN NULL ELSE daily_credits * 2 END,
		    weekly_credits = CASE WHEN weekly_credits IS NULL THEN NULL ELSE weekly_credits * 2 END,
		    monthly_credits = CASE WHEN monthly_credits IS NULL THEN NULL ELSE monthly_credits * 2 END,
		    tokens_limit = CASE WHEN tokens_limit IS NULL THEN NULL ELSE tokens_limit * 2 END,
		    monthly_tokens_limit = CASE WHEN monthly_tokens_limit IS NULL THEN NULL ELSE monthly_tokens_limit * 2 END,
		    updated_at = NOW()
		WHERE plan_type = 'free' OR is_system_free = TRUE
	"""))
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET daily_credits = CASE WHEN daily_credits IS NULL THEN NULL ELSE daily_credits * 6 END,
		    weekly_credits = CASE WHEN weekly_credits IS NULL THEN NULL ELSE weekly_credits * 6 END,
		    monthly_credits = CASE WHEN monthly_credits IS NULL THEN NULL ELSE monthly_credits * 6 END,
		    tokens_limit = CASE WHEN tokens_limit IS NULL THEN NULL ELSE tokens_limit * 6 END,
		    monthly_tokens_limit = CASE WHEN monthly_tokens_limit IS NULL THEN NULL ELSE monthly_tokens_limit * 6 END,
		    updated_at = NOW()
		WHERE plan_type <> 'free'
		  AND COALESCE(is_system_free, FALSE) = FALSE
		  AND plan_type <> 'byok'
	"""))


def downgrade() -> None:
	conn = op.get_bind()
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET daily_credits = CASE WHEN daily_credits IS NULL THEN NULL ELSE GREATEST(1, daily_credits / 2) END,
		    weekly_credits = CASE WHEN weekly_credits IS NULL THEN NULL ELSE GREATEST(1, weekly_credits / 2) END,
		    monthly_credits = CASE WHEN monthly_credits IS NULL THEN NULL ELSE GREATEST(1, monthly_credits / 2) END,
		    tokens_limit = CASE WHEN tokens_limit IS NULL THEN NULL ELSE GREATEST(1, tokens_limit / 2) END,
		    monthly_tokens_limit = CASE WHEN monthly_tokens_limit IS NULL THEN NULL ELSE GREATEST(1, monthly_tokens_limit / 2) END,
		    updated_at = NOW()
		WHERE plan_type = 'free' OR is_system_free = TRUE
	"""))
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET daily_credits = CASE WHEN daily_credits IS NULL THEN NULL ELSE GREATEST(1, daily_credits / 6) END,
		    weekly_credits = CASE WHEN weekly_credits IS NULL THEN NULL ELSE GREATEST(1, weekly_credits / 6) END,
		    monthly_credits = CASE WHEN monthly_credits IS NULL THEN NULL ELSE GREATEST(1, monthly_credits / 6) END,
		    tokens_limit = CASE WHEN tokens_limit IS NULL THEN NULL ELSE GREATEST(1, tokens_limit / 6) END,
		    monthly_tokens_limit = CASE WHEN monthly_tokens_limit IS NULL THEN NULL ELSE GREATEST(1, monthly_tokens_limit / 6) END,
		    updated_at = NOW()
		WHERE plan_type <> 'free'
		  AND COALESCE(is_system_free, FALSE) = FALSE
		  AND plan_type <> 'byok'
	"""))
