"""Durable local command journal for one connector per API/business/PBX scope.

At-most-once local dispatch, not proof of AMI/PBX execution. A crash after
claim but before durable outcome is quarantined, never replayed automatically.
Requires a persistent local Linux filesystem outside the installation tree.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import time

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


def _fingerprint(command):
    raw = json.dumps(command, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _open_private(path):
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        os.close(fd)
        raise RuntimeError("Unsafe connector journal file")
    return fd


def journal_scope(base_url,business_id,pbx_id):
    """Shared stable filename derivation; no credentials or data access."""
    return hashlib.sha256(json.dumps([base_url.rstrip("/"), int(business_id), int(pbx_id)],
                                     separators=(",", ":")).encode()).hexdigest()


class CommandJournal:
    def __init__(self, directory, *, base_url, business_id, pbx_id):
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise RuntimeError("Unsafe connector journal directory")
        scope = journal_scope(base_url,business_id,pbx_id)
        self.lock_fd = _open_private(path / (scope + ".lock"))
        self.db = None
        try:
            fcntl.flock(self.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            db_path = path / (scope + ".sqlite3")
            fd = _open_private(db_path)
            os.close(fd)
            self.db = sqlite3.connect(str(db_path), timeout=5)
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA journal_mode=DELETE")
            with self.db:
                self.db.execute("""CREATE TABLE IF NOT EXISTS command_journal (
                    command_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
                    state TEXT NOT NULL CHECK (state IN ('executing','uncertain','completed')),
                    accepted INTEGER, reason TEXT, acked INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                )""")
                # Exclusive process lock is held for the lifetime of the connector.
                self.db.execute("UPDATE command_journal SET state='uncertain', updated_at=? WHERE state='executing'",
                                (time.time(),))
        except BaseException:
            self.close()
            raise

    def claim(self, command):
        """Return execute, replay_ack, uncertain, or conflict; never replay effects."""
        cid = command.get("command_id")
        if not isinstance(cid, str) or not _ID.fullmatch(cid):
            return "conflict"
        fingerprint = _fingerprint(command)
        with self.db:
            row = self.db.execute("SELECT fingerprint, state FROM command_journal WHERE command_id=?",
                                  (cid,)).fetchone()
            if row is not None:
                if row[0] != fingerprint:
                    return "conflict"
                return "replay_ack" if row[1] == "completed" else "uncertain"
            self.db.execute("INSERT INTO command_journal (command_id,fingerprint,state,updated_at) VALUES (?,?,'executing',?)",
                            (cid, fingerprint, time.time()))
        return "execute"

    def complete(self, command_id, *, accepted, reason):
        if type(accepted) is not bool or reason not in ("submitted_to_ami", "unsupported_or_invalid", "session_cancelled", "ami_confirmed", "ami_rejected"):
            raise ValueError("Invalid local dispatch result")
        with self.db:
            cursor = self.db.execute("""UPDATE command_journal SET state='completed', accepted=?, reason=?, updated_at=?
                WHERE command_id=? AND state='executing'""", (int(accepted), reason, time.time(), command_id))
            if cursor.rowcount != 1:
                raise RuntimeError("Command is not owned for completion")

    def uncertain(self, command_id):
        with self.db:
            self.db.execute("UPDATE command_journal SET state='uncertain', updated_at=? WHERE command_id=? AND state='executing'",
                            (time.time(), command_id))

    def pending_acks(self, limit=10):
        rows = self.db.execute("""SELECT command_id,accepted,reason FROM command_journal
            WHERE state='completed' AND acked=0 ORDER BY updated_at,command_id LIMIT ?""", (max(1, min(int(limit), 50)),))
        return [(cid, bool(accepted), reason) for cid, accepted, reason in rows.fetchall()]

    def outcome(self, command_id):
        row = self.db.execute("SELECT accepted,reason FROM command_journal WHERE command_id=? AND state='completed'",
                              (command_id,)).fetchone()
        return (bool(row[0]), row[1]) if row else None

    def mark_acked(self, command_id):
        with self.db:
            self.db.execute("UPDATE command_journal SET acked=1 WHERE command_id=? AND state='completed'",
                            (command_id,))

    def defer_ack(self, command_id):
        # Move a temporarily unconfirmed ACK behind other outstanding results.
        with self.db:
            self.db.execute("UPDATE command_journal SET updated_at=? WHERE command_id=? AND state='completed' AND acked=0",
                            (time.time(), command_id))

    def uncertain_count(self):
        return self.db.execute("SELECT count(*) FROM command_journal WHERE state='uncertain'").fetchone()[0]

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
        if self.lock_fd is not None:
            os.close(self.lock_fd)
            self.lock_fd = None
