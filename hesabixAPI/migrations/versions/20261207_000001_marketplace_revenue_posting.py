"""Queue accounting for marketplace revenue paid into a business wallet."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_000001_marketplace_revenue_posting"
down_revision = "20261201_000001_studio_decouple"
branch_labels = None
depends_on = None

_ACTOR_REFERRAL = "sys-marketplace-revenue-ledger"


def upgrade():
    op.create_table(
        "marketplace_revenue_postings",
        sa.Column("wallet_transaction_id", sa.Integer(), sa.ForeignKey("wallet_transactions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("order_id", sa.Integer(), nullable=False, unique=True),
        sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency_id", sa.Integer(), sa.ForeignKey("currencies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plugin_name", sa.String(255), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(80)),
    )
    op.create_index("ix_marketplace_revenue_postings_due", "marketplace_revenue_postings", ["status", "available_at"])
    op.create_index("ix_marketplace_revenue_postings_recipient", "marketplace_revenue_postings", ["business_id", "paid_at"])
    op.execute(
        sa.text("""
            INSERT INTO users (first_name, password_hash, is_active, email_verified, mobile_verified,
                               referral_code, created_at, updated_at)
            VALUES ('Hesabix', '!', false, false, false, :referral, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """).bindparams(referral=_ACTOR_REFERRAL)
    )


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM marketplace_revenue_postings LIMIT 1")).first():
        raise RuntimeError("Marketplace revenue postings exist. Roll back application code without dropping accounting data.")
    op.drop_table("marketplace_revenue_postings")
    op.execute(sa.text("DELETE FROM users WHERE referral_code = :referral").bindparams(referral=_ACTOR_REFERRAL))
