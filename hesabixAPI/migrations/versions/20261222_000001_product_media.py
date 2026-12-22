"""Product photo gallery with per-channel destinations.

Revision ID: 20261222_000001_product_media
Revises: 20261220_000005_report_currency_and_number_skill
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_000001_product_media"
down_revision = "20261220_000005_report_currency_and_number_skill"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column(
		"products",
		sa.Column(
			"product_media",
			sa.JSON(),
			nullable=True,
			comment="گالری عکس کالا با مقصد انتشار هر تصویر",
		),
	)


def downgrade() -> None:
	op.drop_column("products", "product_media")
