"""Consent grants for support AI to read a customer business."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261216_000001_support_ticket_business_grants"
down_revision = "20261215_000002_quick_sales_default_project"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "support_ticket_business_grants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticket_id", sa.Integer(), nullable=False),
        sa.Column("business_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("requested_by_operator_id", sa.Integer(), nullable=True),
        sa.Column("granted_by_user_id", sa.Integer(), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["ticket_id"], ["support_tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_operator_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_support_ticket_business_grants_ticket_id",
        "support_ticket_business_grants",
        ["ticket_id"],
        unique=False,
    )
    op.create_index(
        "ix_support_ticket_business_grants_business_id",
        "support_ticket_business_grants",
        ["business_id"],
        unique=False,
    )
    op.create_index(
        "ix_support_ticket_business_grants_status",
        "support_ticket_business_grants",
        ["status"],
        unique=False,
    )
    op.create_index(
        "uq_support_ticket_business_grants_live_ticket",
        "support_ticket_business_grants",
        ["ticket_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'active')"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_support_ticket_business_grants_live_ticket",
        table_name="support_ticket_business_grants",
    )
    op.drop_index(
        "ix_support_ticket_business_grants_status",
        table_name="support_ticket_business_grants",
    )
    op.drop_index(
        "ix_support_ticket_business_grants_business_id",
        table_name="support_ticket_business_grants",
    )
    op.drop_index(
        "ix_support_ticket_business_grants_ticket_id",
        table_name="support_ticket_business_grants",
    )
    op.drop_table("support_ticket_business_grants")
