"""Session-scoped PostgreSQL advisory lock on a dedicated direct connection.

A lock coordinates healthy sessions across hosts. It is NOT a fencing token
for business writes after a network partition; jobs need individual idempotency
and recovery validation before being enabled in managed deployments.
"""
import sqlalchemy as sa
from sqlalchemy.pool import NullPool

LOCK_KEY = 0x4152435343484544  # ARC SCHED, fixed namespace across deployments


class SchedulerLock:
    def __init__(self, url):
        self.engine = sa.create_engine(
            url, poolclass=NullPool, isolation_level="AUTOCOMMIT",
            connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000",
                          "keepalives": 1, "keepalives_idle": 5, "keepalives_interval": 2,
                          "keepalives_count": 3, "tcp_user_timeout": 10000},
        )
        self.connection = None
        self.backend_pid = None

    def acquire(self):
        if self.connection is not None:
            raise RuntimeError("Lock already initialized")
        connection = self.engine.connect()
        try:
            if not connection.scalar(sa.text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}):
                connection.close()
                return False
            self.backend_pid = connection.scalar(sa.text("SELECT pg_backend_pid()"))
            self.connection = connection
            return True
        except BaseException:
            connection.close()
            raise

    def healthy(self):
        connection = self.connection
        if connection is None or connection.closed or connection.invalidated:
            return False
        try:
            # Never reconnect or reacquire a lost lock. Verify the original
            # backend session still owns the specific two-part bigint key.
            return connection.scalar(sa.text("""
                SELECT pg_backend_pid() = :pid AND EXISTS (
                    SELECT 1 FROM pg_locks
                    WHERE locktype = 'advisory' AND pid = pg_backend_pid()
                      AND classid::bigint = :high AND objid::bigint = :low
                      AND objsubid = 1 AND mode = 'ExclusiveLock' AND granted
                )
            """), {"pid": self.backend_pid, "high": LOCK_KEY >> 32,
                   "low": LOCK_KEY & 0xffffffff}) is True
        except Exception:
            return False

    def close(self):
        connection, self.connection = self.connection, None
        try:
            if connection is not None:
                # NullPool closes the physical session, releasing all locks.
                connection.close()
        finally:
            self.engine.dispose()
