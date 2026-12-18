"""AI credit limits, user-level plans, and independent checkout.

Revision ID: 20261218_000004_ai_credit_plans
Revises: 20261218_000003_messenger_link_prompt_dismissed
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261218_000004_ai_credit_plans"
down_revision = "20261218_000003_messenger_link_prompt_dismissed"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column("ai_plans", sa.Column("daily_credits", sa.Integer(), nullable=True))
	op.add_column("ai_plans", sa.Column("weekly_credits", sa.Integer(), nullable=True))
	op.add_column("ai_plans", sa.Column("monthly_credits", sa.Integer(), nullable=True))
	op.add_column("ai_plans", sa.Column("scope", sa.String(length=20), nullable=False, server_default="user"))
	op.add_column("ai_plans", sa.Column("is_system_free", sa.Boolean(), nullable=False, server_default=sa.false()))
	op.add_column("ai_plans", sa.Column("purchasable", sa.Boolean(), nullable=False, server_default=sa.true()))
	op.add_column("ai_plans", sa.Column("price", sa.Numeric(18, 2), nullable=True))
	op.add_column("ai_plans", sa.Column("period_months", sa.Integer(), nullable=False, server_default="1"))

	op.add_column("ai_models", sa.Column("input_credit_per_1k", sa.Numeric(18, 4), nullable=False, server_default="1"))
	op.add_column("ai_models", sa.Column("output_credit_per_1k", sa.Numeric(18, 4), nullable=False, server_default="1"))

	op.add_column("ai_usage_logs", sa.Column("credits", sa.Numeric(18, 4), nullable=True))
	op.add_column("ai_usage_logs", sa.Column("input_credit_per_1k", sa.Numeric(18, 4), nullable=True))
	op.add_column("ai_usage_logs", sa.Column("output_credit_per_1k", sa.Numeric(18, 4), nullable=True))

	op.create_table(
		"ai_credit_reservations",
		sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
		sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True, index=True),
		sa.Column("plan_id", sa.Integer(), sa.ForeignKey("ai_plans.id", ondelete="SET NULL"), nullable=True),
		sa.Column("reserved_credits", sa.Numeric(18, 4), nullable=False, server_default="0"),
		sa.Column("status", sa.String(length=20), nullable=False, server_default="held", index=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
		sa.Column("expires_at", sa.DateTime(), nullable=False),
	)

	op.create_table(
		"ai_user_invoices",
		sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
		sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("plan_id", sa.Integer(), sa.ForeignKey("ai_plans.id", ondelete="RESTRICT"), nullable=False, index=True),
		sa.Column("code", sa.String(length=50), nullable=False, unique=True),
		sa.Column("invoice_type", sa.String(length=20), nullable=False, server_default="purchase"),
		sa.Column("amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
		sa.Column("currency_id", sa.Integer(), sa.ForeignKey("currencies.id", ondelete="RESTRICT"), nullable=True),
		sa.Column("status", sa.String(length=30), nullable=False, server_default="awaiting_payment", index=True),
		sa.Column("period", sa.String(length=20), nullable=False, server_default="monthly"),
		sa.Column("issued_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
		sa.Column("due_at", sa.DateTime(), nullable=True),
		sa.Column("paid_at", sa.DateTime(), nullable=True),
		sa.Column("payment_session_id", sa.Integer(), nullable=True),
		sa.Column("gateway_id", sa.Integer(), nullable=True),
		sa.Column("gateway_provider", sa.String(length=40), nullable=True),
		sa.Column("gateway_ref", sa.String(length=120), nullable=True),
		sa.Column("gateway_trace", sa.String(length=120), nullable=True),
		sa.Column("coverage_starts_at", sa.DateTime(), nullable=True),
		sa.Column("coverage_ends_at", sa.DateTime(), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
		sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
	)

	op.create_table(
		"ai_user_payment_sessions",
		sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
		sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("ai_user_invoices.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("gateway_id", sa.Integer(), sa.ForeignKey("payment_gateways.id", ondelete="RESTRICT"), nullable=False),
		sa.Column("amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
		sa.Column("status", sa.String(length=20), nullable=False, server_default="created", index=True),
		sa.Column("external_ref", sa.String(length=120), nullable=True),
		sa.Column("provider_payload", sa.JSON(), nullable=True),
		sa.Column("verify_payload", sa.JSON(), nullable=True),
		sa.Column("client_return_path", sa.String(length=300), nullable=True),
		sa.Column("expires_at", sa.DateTime(), nullable=False),
		sa.Column("paid_at", sa.DateTime(), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
		sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
	)

	conn = op.get_bind()
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET scope = CASE WHEN plan_type = 'byok' THEN 'business' ELSE 'user' END,
		    is_system_free = CASE WHEN plan_type = 'free' THEN TRUE ELSE FALSE END,
		    purchasable = CASE WHEN plan_type IN ('free', 'byok') THEN FALSE ELSE TRUE END
	"""))
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET monthly_credits = GREATEST(1, CEIL(COALESCE(NULLIF(monthly_tokens_limit, 0), NULLIF(tokens_limit, 0), 0) / 1000.0)),
		    daily_credits = GREATEST(1, CEIL(COALESCE(NULLIF(monthly_tokens_limit, 0), NULLIF(tokens_limit, 0), 0) / 5000.0)),
		    weekly_credits = GREATEST(1, CEIL(COALESCE(NULLIF(monthly_tokens_limit, 0), NULLIF(tokens_limit, 0), 0) / 2000.0))
		WHERE plan_type <> 'byok'
		  AND COALESCE(NULLIF(monthly_tokens_limit, 0), NULLIF(tokens_limit, 0), 0) > 0
	"""))
	conn.execute(sa.text("""
		UPDATE ai_plans
		SET price = COALESCE(
			NULLIF((NULLIF(pricing_config, '')::json -> 'subscription' ->> 'monthly_price'), '')::numeric,
			NULLIF((NULLIF(pricing_config, '')::json -> 'platform_fee' ->> 'monthly_price'), '')::numeric,
			0
		)
		WHERE price IS NULL
		  AND pricing_config IS NOT NULL
		  AND pricing_config <> ''
	"""))
	conn.execute(sa.text("""
		UPDATE ai_usage_logs
		SET credits = CEIL((COALESCE(input_tokens, 0) + COALESCE(output_tokens, 0)) / 1000.0),
		    input_credit_per_1k = 1,
		    output_credit_per_1k = 1
		WHERE credits IS NULL
	"""))

	# Convert active paid business subscriptions into one user-level subscription.
	conn.execute(sa.text("""
		INSERT INTO user_ai_subscriptions (
			user_id, business_id, plan_id, subscription_type, tokens_used, tokens_limit,
			period_start, period_end, expires_at, is_active, auto_renew, last_reset_at,
			preferred_model_code, created_at, updated_at
		)
		SELECT DISTINCT ON (s.user_id)
			s.user_id, NULL, s.plan_id, s.subscription_type, 0, s.tokens_limit,
			s.period_start, s.period_end, s.expires_at, TRUE, s.auto_renew, s.last_reset_at,
			s.preferred_model_code, NOW(), NOW()
		FROM user_ai_subscriptions s
		JOIN ai_plans p ON p.id = s.plan_id
		WHERE s.is_active = TRUE
		  AND p.plan_type NOT IN ('free', 'byok')
		  AND s.business_id IS NOT NULL
		  AND NOT EXISTS (
			SELECT 1 FROM user_ai_subscriptions u
			WHERE u.user_id = s.user_id AND u.business_id IS NULL AND u.is_active = TRUE
		  )
		ORDER BY s.user_id, COALESCE(s.period_end, s.expires_at, s.period_start) DESC, s.id DESC
	"""))
	conn.execute(sa.text("""
		UPDATE user_ai_subscriptions s
		SET is_active = FALSE, updated_at = NOW()
		FROM ai_plans p
		WHERE p.id = s.plan_id
		  AND s.is_active = TRUE
		  AND s.business_id IS NOT NULL
		  AND p.plan_type <> 'byok'
	"""))


def downgrade() -> None:
	op.drop_table("ai_user_payment_sessions")
	op.drop_table("ai_user_invoices")
	op.drop_table("ai_credit_reservations")
	op.drop_column("ai_usage_logs", "output_credit_per_1k")
	op.drop_column("ai_usage_logs", "input_credit_per_1k")
	op.drop_column("ai_usage_logs", "credits")
	op.drop_column("ai_models", "output_credit_per_1k")
	op.drop_column("ai_models", "input_credit_per_1k")
	op.drop_column("ai_plans", "period_months")
	op.drop_column("ai_plans", "price")
	op.drop_column("ai_plans", "purchasable")
	op.drop_column("ai_plans", "is_system_free")
	op.drop_column("ai_plans", "scope")
	op.drop_column("ai_plans", "monthly_credits")
	op.drop_column("ai_plans", "weekly_credits")
	op.drop_column("ai_plans", "daily_credits")
