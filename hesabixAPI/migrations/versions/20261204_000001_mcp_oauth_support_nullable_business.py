"""Allow MCP OAuth grants without a business for the support-desk channel."""

import sqlalchemy as sa
from alembic import op

revision = "20261204_000001_mcp_oauth_support_nullable_business"
down_revision = "20261201_000001_studio_decouple"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "mcp_oauth_authorization_codes",
        "business_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.alter_column(
        "mcp_oauth_refresh_tokens",
        "business_id",
        existing_type=sa.Integer(),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "mcp_oauth_refresh_tokens",
        "business_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.alter_column(
        "mcp_oauth_authorization_codes",
        "business_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
