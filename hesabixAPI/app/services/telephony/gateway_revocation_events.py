"""Transactional notification rehearsal for bridge authorization changes.

The installer is deliberately limited to disposable PostgreSQL CI schemas.
No application migration, production trigger or PBX action is installed.
Notifications contain a constant wake-up marker, never credentials or IDs.
"""
import asyncio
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


class AuthorizationWakeup:
    """Revalidate a small explicitly registered set, never trust an event as proof."""
    def __init__(self, coordinators, *, allow_empty=False):
        self.coordinators = tuple(coordinators)
        if not (0 if allow_empty is True else 1) <= len(self.coordinators) <= 4:
            raise ValueError("Invalid rehearsal coordinator count")

    def add_coordinator(self, coordinator):
        if len(self.coordinators)>=4 or any(c is coordinator for c in self.coordinators):
            raise ValueError("Invalid additional coordinator")
        self.coordinators += (coordinator,)

    def remove_coordinator(self, coordinator):
        if not any(c is coordinator for c in self.coordinators):
            raise ValueError("Unknown coordinator")
        self.coordinators = tuple(c for c in self.coordinators if c is not coordinator)

    async def revalidate(self):
        results = await asyncio.gather(
            *(coordinator.tick() for coordinator in self.coordinators),
            return_exceptions=True,
        )
        if any(isinstance(result, BaseException) for result in results):
            await self.fail_closed()
            raise RuntimeError("Authorization event revalidation failed")

    async def fail_closed(self):
        results = await asyncio.gather(
            *(coordinator.close() for coordinator in self.coordinators),
            return_exceptions=True,
        )
        if any(isinstance(result, BaseException) for result in results):
            raise RuntimeError("Authorization revocation unconfirmed")


class NotificationPump:
    """Linux asyncio LISTEN consumer on a caller-supplied direct psycopg2 connection.

    A dedicated autocommit connection is required (not a pooled transaction
    connection). The caller starts LISTEN before establishing any grants and
    runs the normal periodic validation in parallel. No reconnect/replay.
    The pump owns the supplied connection and closes it on exit.
    """
    def __init__(self, connection, wakeup):
        if not connection.autocommit or connection.closed:
            raise ValueError("Dedicated autocommit listener required")
        self.connection = connection
        self.wakeup = wakeup
        self._stop = False
        self._started = False
        self._running = False
        self._signal = asyncio.Event()
        self._ready = asyncio.Event()
        self._local_changed = False

    def start(self):
        if self._started or self._stop:
            raise RuntimeError("Notification listener cannot restart")
        try:
            with self.connection.cursor() as cursor:
                cursor.execute("LISTEN " + CHANNEL)
            self._started = True
        except BaseException:
            self.connection.close()
            raise

    @property
    def ready(self):
        return self._ready.is_set() and not self._stop and not self.connection.closed

    async def wait_ready(self):
        await self._ready.wait()

    def local_changed(self):
        """Nonblocking same-loop signal from an explicitly attached MediaHub."""
        if not self._stop:
            self._local_changed = True
            self._signal.set()

    def stop(self):
        self._stop = True
        self._signal.set()

    async def run(self):
        if not self._started or self._running:
            raise RuntimeError("Notification listener is not initialized")
        self._running = True
        loop = asyncio.get_running_loop()
        fd = None
        registered = False
        try:
            fd = self.connection.fileno()
            loop.add_reader(fd, self._signal.set)
            registered = True
            # Reconcile the subscription establishment window.
            await self.wakeup.revalidate()
            self._ready.set()
            while not self._stop:
                if not self.connection.notifies:
                    await self._signal.wait()
                if self._stop:
                    break
                self._signal.clear()
                # Pause readiness notifications while draining and validating.
                loop.remove_reader(fd)
                registered = False
                self.connection.poll()
                notices = self.connection.notifies
                if len(notices) > 256:
                    raise RuntimeError("Authorization notification backlog exceeded")
                changed = self._local_changed or any(n.channel == CHANNEL and n.payload == MARKER for n in notices)
                self._local_changed = False
                notices.clear()
                if changed:
                    await self.wakeup.revalidate()
                loop.add_reader(fd, self._signal.set)
                registered = True
        finally:
            if registered:
                loop.remove_reader(fd)
            self._stop = True
            self._ready.clear()
            try:
                # Also on normal shutdown; no grant remains owned by this host.
                await self.wakeup.fail_closed()
            finally:
                self.connection.close()
