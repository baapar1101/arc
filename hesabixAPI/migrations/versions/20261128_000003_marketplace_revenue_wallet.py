"""Store the configured marketplace recipient and the credit for each paid order."""

import sqlalchemy as sa
from alembic import op

revision = "20261128_000003_marketplace_revenue_wallet"
down_revision = "20261128_000002_quick_sales_pricing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("marketplace_plugins", sa.Column("revenue_business_id", sa.Integer()))
    op.add_column("marketplace_orders", sa.Column("revenue_business_id", sa.Integer()))
    op.add_column("marketplace_orders", sa.Column("revenue_wallet_transaction_id", sa.Integer()))
    op.create_foreign_key(
        "fk_marketplace_order_revenue_tx",
        "marketplace_orders",
        "wallet_transactions",
        ["revenue_wallet_transaction_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_marketplace_order_revenue_tx", "marketplace_orders", ["revenue_wallet_transaction_id"]
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE marketplace_plugins, marketplace_orders IN ACCESS EXCLUSIVE MODE"))
    if connection.execute(sa.text(
        "SELECT 1 FROM marketplace_orders WHERE revenue_business_id IS NOT NULL LIMIT 1"
    )).first():
        raise RuntimeError("Marketplace revenue has been posted. Downgrade would remove its audit trail.")
    op.drop_constraint("uq_marketplace_order_revenue_tx", "marketplace_orders", type_="unique")
    op.drop_constraint("fk_marketplace_order_revenue_tx", "marketplace_orders", type_="foreignkey")
    op.drop_column("marketplace_orders", "revenue_wallet_transaction_id")
    op.drop_column("marketplace_orders", "revenue_business_id")
    op.drop_column("marketplace_plugins", "revenue_business_id")
