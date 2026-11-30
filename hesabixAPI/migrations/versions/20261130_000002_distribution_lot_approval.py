"""Persist manager review decisions without modifying inventory."""
import sqlalchemy as sa
from alembic import op

revision = "20261130_000002_van_approval"
down_revision = "20261130_000001_van_identity"
branch_labels = None
depends_on = None

TABLE = "distribution_van_lot_approvals"


def upgrade():
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("van_id", sa.Integer(), nullable=False),
        sa.Column("legacy_row_id", sa.Integer(), nullable=False),
        sa.Column("native_lot_id", sa.BigInteger(), nullable=False),
        sa.Column("approved_by_user_id", sa.Integer(), nullable=False),
        sa.Column("review_hash", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("evidence_allocation_ids", sa.JSON(), nullable=False),
        sa.Column("review_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("business_id", "legacy_row_id", "review_hash",
                            name="uq_dist_van_lot_approval_review"),
    )
    op.create_index("ix_distribution_van_lot_approvals_business_id", TABLE, ["business_id"])


def downgrade():
    table = sa.table(TABLE, sa.column("id"))
    if op.get_bind().execute(sa.select(sa.func.count()).select_from(table)).scalar_one():
        raise RuntimeError("Cannot downgrade: legacy lot approval audit history exists")
    op.drop_index("ix_distribution_van_lot_approvals_business_id", table_name=TABLE)
    op.drop_table(TABLE)
