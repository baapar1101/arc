"""Default project (sales branch) on quick sales settings."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261215_000002_quick_sales_default_project"
down_revision = "20261215_000001_product_woocommerce_sync_enabled"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "quick_sales_settings",
        sa.Column(
            "default_project_id",
            sa.Integer(),
            nullable=True,
            comment="پروژه پیش‌فرض فاکتور فروش سریع (شعبه/کانال فروش)",
        ),
    )
    op.create_index(
        op.f("ix_quick_sales_settings_default_project_id"),
        "quick_sales_settings",
        ["default_project_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_quick_sales_settings_default_project_id",
        "quick_sales_settings",
        "projects",
        ["default_project_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_quick_sales_settings_default_project_id",
        "quick_sales_settings",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_quick_sales_settings_default_project_id"),
        table_name="quick_sales_settings",
    )
    op.drop_column("quick_sales_settings", "default_project_id")
