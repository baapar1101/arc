"""Remember when a support ticket was handed to a human agent."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_000001_support_ticket_human_requested"
down_revision = "20261204_000001_mcp_oauth_support_nullable_business"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "support_tickets",
        sa.Column(
            "human_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("support_tickets", "human_requested")
