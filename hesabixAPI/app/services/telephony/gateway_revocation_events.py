"""Transactional notification rehearsal for bridge authorization changes.

The installer is deliberately limited to disposable PostgreSQL CI schemas.
No application migration, production trigger or PBX action is installed.
Notifications contain a constant wake-up marker, never credentials or IDs.
"""
import re

from sqlalchemy import text

CHANNEL = "arc_media_auth_changed_v1"
MARKER = "revalidate"

# A change to any of these fields warrants a fresh authorization check.
# Exclude hot heartbeat, last_used_at, updated_at and call duration fields.
WATCHED = {
    "api_keys": ("id", "user_id", "key_type", "key_hash", "expires_at", "revoked_at"),
    "telephony_pbx_connections": ("id", "business_id", "connector_token_hash", "is_active"),
    "telephony_softphone_sessions": ("session_id", "business_id", "pbx_id", "user_id",
        "call_id", "state", "mode", "expires_at", "ended_at", "media_ticket_hash"),
    "telephony_calls": ("id", "business_id", "pbx_id", "assigned_user_id", "status", "ended_at"),
    "business_permissions": ("business_id", "user_id", "business_permissions", "membership_expires_at"),
    "users": ("id", "is_active", "app_permissions"),
    "businesses": ("id", "owner_id", "deleted_at"),
}


def install_rehearsal_notifications(conn, schema):
    """Only the isolated migration rehearsal may install these triggers."""
    url = conn.engine.url
    if (conn.dialect.name != "postgresql" or url.host != "127.0.0.1"
            or url.database != "rehearsal"
            or not re.fullmatch(r"arc_tel_ci_[0-9a-f]{32}", schema)):
        raise ValueError("Disposable PostgreSQL rehearsal schema required")
    conn.execute(text(f"""
        CREATE FUNCTION {schema}.arc_media_notify() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('{CHANNEL}', '{MARKER}');
            RETURN NULL;
        END;
        $$
    """))
    for table, columns in WATCHED.items():
        # to_jsonb handles the legacy JSON permission fields as well as scalar
        # columns. A heartbeat touching only updated_at must not emit a wakeup.
        changed = " OR ".join(f"to_jsonb(OLD.{name}) IS DISTINCT FROM to_jsonb(NEW.{name})"
                              for name in columns)
        conn.execute(text(f"""
            CREATE TRIGGER arc_media_notify_update
            AFTER UPDATE ON {schema}.{table}
            FOR EACH ROW WHEN ({changed})
            EXECUTE FUNCTION {schema}.arc_media_notify()
        """))
        conn.execute(text(f"""
            CREATE TRIGGER arc_media_notify_delete
            AFTER DELETE ON {schema}.{table}
            FOR EACH ROW EXECUTE FUNCTION {schema}.arc_media_notify()
        """))
    # A new membership row can replace the effective permission set.
    conn.execute(text(f"""
        CREATE TRIGGER arc_media_notify_insert
        AFTER INSERT ON {schema}.business_permissions
        FOR EACH ROW EXECUTE FUNCTION {schema}.arc_media_notify()
    """))
