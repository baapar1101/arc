"""Register Quick Sales and allow its trial before commercial plans exist."""

import sqlalchemy as sa
from alembic import op

revision = "20261128_000001_quick_sales_marketplace"
down_revision = "20261123_000002_product_measurement_units"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("business_plugins", "plan_id", existing_type=sa.Integer(), nullable=True)
    op.execute("""
        INSERT INTO marketplace_plugins (
            code, name, description, category, is_active, listed_in_marketplace,
            enabled_for_all_businesses, trial_days, trial_allowed, created_at, updated_at
        ) VALUES (
            'quick_sales', 'فروش سریع', 'ثبت سریع فروش، دریافت و حوالهٔ انبار از یک صفحه.',
            'operations', true, true, false, 14, true, now(), now()
        ) ON CONFLICT (code) DO NOTHING
    """)


def downgrade() -> None:
    # PostgreSQL refuses the downgrade if a planless license would lose its history.
    op.alter_column("business_plugins", "plan_id", existing_type=sa.Integer(), nullable=False)
