"""Persist one-time identity-only legacy lot remediation events."""
import sqlalchemy as sa
from alembic import op

revision = "20261130_000003_van_remediation"
down_revision = "20261130_000002_van_approval"
branch_labels = None
depends_on = None

TABLE = "distribution_van_lot_remediations"


def upgrade():
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("approval_id", sa.Integer(), nullable=False),
        sa.Column("van_id", sa.Integer(), nullable=False),
        sa.Column("legacy_row_id", sa.Integer(), nullable=False),
        sa.Column("native_lot_id", sa.BigInteger(), nullable=False),
        sa.Column("applied_by_user_id", sa.Integer(), nullable=False),
        sa.Column("before_snapshot", sa.JSON(), nullable=False),
        sa.Column("after_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["approval_id"], ["distribution_van_lot_approvals.id"],
            name="fk_dist_van_lot_remediation_approval", ondelete="NO ACTION",
        ),
        sa.UniqueConstraint("approval_id", name="uq_dist_van_lot_remediation_approval"),
        sa.UniqueConstraint("business_id", "legacy_row_id", name="uq_dist_van_lot_remediation_row"),
    )
    op.create_index("ix_distribution_van_lot_remediations_business_id", TABLE, ["business_id"])


def downgrade():
    table = sa.table(TABLE, sa.column("id"))
    if op.get_bind().execute(sa.select(sa.func.count()).select_from(table)).scalar_one():
        raise RuntimeError("Cannot downgrade: legacy lot remediation audit history exists")
    op.drop_index("ix_distribution_van_lot_remediations_business_id", table_name=TABLE)
    op.drop_table(TABLE)
