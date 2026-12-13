"""Merge marketplace revenue accounting with the messenger migrations."""

revision = "20261209_000003_merge_revenue_posting"
down_revision = (
    "20261207_000002_merge_revenue_posting",
    "20261209_000002_user_messenger_locale",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
