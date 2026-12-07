"""Merge marketplace revenue accounting with the support email migration."""

revision = "20261207_000002_merge_revenue_posting"
down_revision = (
    "20261207_000001_marketplace_revenue_posting",
    "20261207_000001_support_email_channel",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
