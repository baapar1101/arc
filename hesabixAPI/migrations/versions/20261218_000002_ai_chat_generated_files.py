"""Mark chat attachments created by the assistant and bind them to a message.

Revision ID: 20261218_000002_ai_chat_generated_files
Revises: 20261218_000001_ai_chat_attachment_files
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261218_000002_ai_chat_generated_files"
down_revision = "20261218_000001_ai_chat_attachment_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_chat_attachments",
        sa.Column("source", sa.String(length=16), nullable=False, server_default="user"),
    )
    op.add_column(
        "ai_chat_attachments",
        sa.Column("message_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_ai_chat_attachments_message_id",
        "ai_chat_attachments",
        ["message_id"],
    )
    op.create_foreign_key(
        "fk_ai_chat_attachments_message_id",
        "ai_chat_attachments",
        "ai_chat_messages",
        ["message_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_ai_chat_attachments_message_id", "ai_chat_attachments", type_="foreignkey")
    op.drop_index("ix_ai_chat_attachments_message_id", table_name="ai_chat_attachments")
    op.drop_column("ai_chat_attachments", "message_id")
    op.drop_column("ai_chat_attachments", "source")
