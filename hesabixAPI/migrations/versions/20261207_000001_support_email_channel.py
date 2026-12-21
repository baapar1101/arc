"""Support mailbox as a ticket channel."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_000001_support_email_channel"
down_revision = "20261206_000001_support_ticket_human_requested"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "email_configs",
        sa.Column("purpose", sa.String(length=32), nullable=False, server_default="transactional"),
    )
    op.add_column("email_configs", sa.Column("imap_host", sa.String(length=255), nullable=True))
    op.add_column("email_configs", sa.Column("imap_port", sa.Integer(), nullable=True))
    op.add_column("email_configs", sa.Column("imap_username", sa.String(length=255), nullable=True))
    op.alter_column(
        "email_configs",
        "smtp_password",
        existing_type=sa.String(length=255),
        type_=sa.Text(),
        existing_nullable=False,
    )
    op.add_column("email_configs", sa.Column("imap_password", sa.Text(), nullable=True))
    op.add_column(
        "email_configs",
        sa.Column("imap_use_ssl", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "email_configs",
        sa.Column("imap_folder", sa.String(length=100), nullable=False, server_default="INBOX"),
    )
    op.add_column(
        "email_configs",
        sa.Column("imap_sent_folder", sa.String(length=100), nullable=False, server_default="Sent"),
    )
    op.add_column(
        "email_configs",
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "email_configs",
        sa.Column("support_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("email_configs", sa.Column("support_category_id", sa.Integer(), nullable=True))
    op.add_column("email_configs", sa.Column("support_priority_id", sa.Integer(), nullable=True))
    op.add_column("email_configs", sa.Column("skip_localparts", sa.Text(), nullable=True))
    op.add_column("email_configs", sa.Column("skip_addresses", sa.Text(), nullable=True))
    op.add_column(
        "email_configs",
        sa.Column("max_auto_replies_per_thread", sa.Integer(), nullable=False, server_default="3"),
    )
    op.add_column(
        "email_configs",
        sa.Column("max_inbound_per_sender_day", sa.Integer(), nullable=False, server_default="10"),
    )
    op.add_column(
        "email_configs",
        sa.Column("max_new_threads_per_day", sa.Integer(), nullable=False, server_default="25"),
    )
    op.add_column(
        "email_configs",
        sa.Column("poll_seconds", sa.Integer(), nullable=False, server_default="60"),
    )
    op.add_column("email_configs", sa.Column("imap_uidvalidity", sa.String(length=64), nullable=True))
    op.add_column(
        "email_configs",
        sa.Column("imap_last_uid", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("email_configs", sa.Column("last_poll_at", sa.DateTime(), nullable=True))
    op.add_column("email_configs", sa.Column("last_poll_error", sa.Text(), nullable=True))

    op.create_table(
        "support_email_threads",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mailbox_config_id", sa.Integer(), nullable=False),
        sa.Column("peer_email", sa.String(length=255), nullable=False),
        sa.Column("peer_name", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("message_id_root", sa.String(length=255), nullable=True),
        sa.Column("last_message_at", sa.DateTime(), nullable=True),
        sa.Column("auto_reply_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("inbound_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["mailbox_config_id"], ["email_configs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_support_email_threads_peer_email", "support_email_threads", ["peer_email"])
    op.create_index(
        "ix_support_email_threads_mailbox_config_id",
        "support_email_threads",
        ["mailbox_config_id"],
    )
    op.create_index("ix_support_email_threads_user_id", "support_email_threads", ["user_id"])
    op.create_index("ix_support_email_threads_status", "support_email_threads", ["status"])

    op.create_table(
        "support_email_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("thread_id", sa.Integer(), nullable=True),
        sa.Column("mailbox_config_id", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("message_id", sa.String(length=255), nullable=False),
        sa.Column("in_reply_to", sa.String(length=255), nullable=True),
        sa.Column("references", sa.Text(), nullable=True),
        sa.Column("from_email", sa.String(length=255), nullable=False),
        sa.Column("to_email", sa.String(length=255), nullable=False),
        sa.Column("reply_to_email", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("ticket_message_id", sa.Integer(), nullable=True),
        sa.Column("skip_reason", sa.String(length=120), nullable=True),
        sa.Column("process_status", sa.String(length=32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("imap_uid", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["thread_id"], ["support_email_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mailbox_config_id"], ["email_configs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_message_id"], ["support_messages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", name="uq_support_email_messages_message_id"),
    )
    op.create_index("ix_support_email_messages_thread_id", "support_email_messages", ["thread_id"])
    op.create_index(
        "ix_support_email_messages_process_status",
        "support_email_messages",
        ["process_status"],
    )

    op.create_table(
        "support_email_suppressions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("peer_email", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False, server_default="spam"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="heuristic"),
        sa.Column("detail", sa.String(length=255), nullable=True),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_hit_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("peer_email", name="uq_support_email_suppressions_peer_email"),
    )

    op.add_column(
        "support_tickets",
        sa.Column("source", sa.String(length=16), nullable=False, server_default="app"),
    )
    op.add_column("support_tickets", sa.Column("email_thread_id", sa.Integer(), nullable=True))
    op.create_unique_constraint(
        "uq_support_tickets_email_thread_id", "support_tickets", ["email_thread_id"]
    )
    op.create_foreign_key(
        "fk_support_tickets_email_thread_id",
        "support_tickets",
        "support_email_threads",
        ["email_thread_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_support_tickets_email_thread_id", "support_tickets", type_="foreignkey")
    op.drop_constraint("uq_support_tickets_email_thread_id", "support_tickets", type_="unique")
    op.drop_column("support_tickets", "email_thread_id")
    op.drop_column("support_tickets", "source")
    op.drop_index("ix_support_email_messages_process_status", table_name="support_email_messages")
    op.drop_index("ix_support_email_messages_thread_id", table_name="support_email_messages")
    op.drop_table("support_email_messages")
    op.drop_table("support_email_suppressions")
    op.drop_index("ix_support_email_threads_status", table_name="support_email_threads")
    op.drop_index("ix_support_email_threads_user_id", table_name="support_email_threads")
    op.drop_index("ix_support_email_threads_mailbox_config_id", table_name="support_email_threads")
    op.drop_index("ix_support_email_threads_peer_email", table_name="support_email_threads")
    op.drop_table("support_email_threads")
    for col in (
        "last_poll_error",
        "last_poll_at",
        "imap_last_uid",
        "imap_uidvalidity",
        "poll_seconds",
        "max_new_threads_per_day",
        "max_inbound_per_sender_day",
        "max_auto_replies_per_thread",
        "skip_addresses",
        "skip_localparts",
        "support_priority_id",
        "support_category_id",
        "support_enabled",
        "verify_tls",
        "imap_sent_folder",
        "imap_folder",
        "imap_use_ssl",
        "imap_password",
        "imap_username",
        "imap_port",
        "imap_host",
        "purpose",
    ):
        op.drop_column("email_configs", col)
    op.alter_column(
        "email_configs",
        "smtp_password",
        existing_type=sa.Text(),
        type_=sa.String(length=255),
        existing_nullable=False,
    )
