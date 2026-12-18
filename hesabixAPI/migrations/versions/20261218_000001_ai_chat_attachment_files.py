"""Store original chat attachment bytes for preview and model vision.

Revision ID: 20261218_000001_ai_chat_attachment_files
Revises: 20261216_000001_support_ticket_business_grants
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261218_000001_ai_chat_attachment_files"
down_revision = "20261216_000001_support_ticket_business_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_chat_attachments", sa.Column("file_bytes", sa.LargeBinary(), nullable=True))
    op.add_column(
        "ai_chat_attachments",
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ai_chat_attachments",
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="text"),
    )


def downgrade() -> None:
    op.drop_column("ai_chat_attachments", "kind")
    op.drop_column("ai_chat_attachments", "size_bytes")
    op.drop_column("ai_chat_attachments", "file_bytes")
