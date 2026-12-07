"""Candidate cross-container voice admission lock (direct PostgreSQL sessions).

Locks coordinate healthy database sessions, not external audio side effects.
No production activation until cancellation, disconnect and usage accounting
have been audited. One dedicated database connection per admitted voice session.
"""
import hashlib

import sqlalchemy as sa
from sqlalchemy.pool import NullPool


def slot_key(user_id: int, slot: int) -> int:
    raw = hashlib.sha256(f"arc:voice:slot:v1:{int(user_id)}:{int(slot)}".encode()).digest()
    return int.from_bytes(raw[:8], "big", signed=True)


class VoiceAdmissionLock:
    def __init__(self, url, user_id: int, limit: int):
        if not 1 <= limit <= 16:
            raise ValueError("Managed voice limit must be between 1 and 16")
        self.user_id = int(user_id)
        self.limit = limit
        self.engine = sa.create_engine(
            url, poolclass=NullPool, isolation_level="AUTOCOMMIT",
            connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000",
                          "keepalives": 1, "keepalives_idle": 5, "keepalives_interval": 2,
                          "keepalives_count": 3, "tcp_user_timeout": 10000},
        )
        self.connection = None
        self.key = None
        self.backend_pid = None

    def acquire(self) -> bool:
        if self.connection is not None:
            raise RuntimeError("Voice admission already acquired")
        connection = self.engine.connect()
        try:
            for slot in range(self.limit):
                key = slot_key(self.user_id, slot)
                if connection.scalar(sa.text("SELECT pg_try_advisory_lock(:key)"), {"key": key}):
                    self.backend_pid = connection.scalar(sa.text("SELECT pg_backend_pid()"))
                    self.key = key
                    self.connection = connection
                    return True
            connection.close()
            return False
        except BaseException:
            connection.close()
            raise

    def healthy(self) -> bool:
        connection = self.connection
        if connection is None or connection.closed or connection.invalidated:
            return False
        try:
            key = self.key & ((1 << 64) - 1)
            return connection.scalar(sa.text("""
                SELECT pg_backend_pid() = :pid AND EXISTS (
                    SELECT 1 FROM pg_locks
                    WHERE locktype = 'advisory' AND pid = pg_backend_pid()
                      AND classid::bigint = :high AND objid::bigint = :low
                      AND objsubid = 1 AND mode = 'ExclusiveLock' AND granted
                )
            """), {"pid": self.backend_pid, "high": key >> 32, "low": key & 0xffffffff}) is True
        except Exception:
            return False

    def close(self):
        connection, self.connection = self.connection, None
        try:
            if connection is not None:
                connection.close()
        finally:
            self.engine.dispose()
