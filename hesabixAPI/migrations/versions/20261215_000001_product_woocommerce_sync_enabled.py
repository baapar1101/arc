"""Per-product flag for WooCommerce catalog and stock sync."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261215_000001_product_woocommerce_sync_enabled"
down_revision = (
    "20261209_000003_merge_revenue_posting",
    "20261212_000001_voice_realtime_policy",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column(
            "woocommerce_sync_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("1"),
            comment="اجازهٔ همگام‌سازی این کالا با فروشگاه ووکامرس (کاتالوگ و موجودی)",
        ),
    )


def downgrade() -> None:
    op.drop_column("products", "woocommerce_sync_enabled")
