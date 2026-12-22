"""Users: avatar_file_id for the profile photo.

Revision ID: 20261222_000002_users_avatar_file_id
Revises: 20261222_000001_product_media
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "20261222_000002_users_avatar_file_id"
down_revision = "20261222_000001_product_media"
branch_labels = None
depends_on = None


def upgrade() -> None:
	bind = op.get_bind()
	insp = inspect(bind)
	col_names = {c["name"] for c in insp.get_columns("users")}
	if "avatar_file_id" not in col_names:
		op.add_column(
			"users",
			sa.Column("avatar_file_id", sa.String(length=36), nullable=True),
		)


def downgrade() -> None:
	bind = op.get_bind()
	insp = inspect(bind)
	col_names = {c["name"] for c in insp.get_columns("users")}
	if "avatar_file_id" in col_names:
		op.drop_column("users", "avatar_file_id")
