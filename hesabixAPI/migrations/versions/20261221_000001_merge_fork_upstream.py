"""Join the fork migration history to the Dec 20 upstream revisions."""

revision = "20261221_000001_fork_upstream"
down_revision = ("20261205_000001_safe_upstream", "20261220_000005_report_currency_and_number_skill")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
