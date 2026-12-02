"""Persistent local bridge identity ledger, not automatic live-call recovery.

Run under the exclusive CommandJournal process lock. Existing live/prepared
identities become uncertain on restart; do not restore sockets or AMI mappings.
Only opaque IDs are persisted. Ended and uncertain UUIDs cannot be reused.
"""
from __future__ import annotations

import sqlite3
import threading
import time
import uuid


def _uuid(value):
    return str(uuid.UUID(value))


class BridgeJournal:
    def __init__(self, db_path):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(db_path, timeout=5, check_same_thread=False)
        self.db.execute("PRAGMA synchronous=FULL")
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS bridge_journal (
                audio_uuid TEXT PRIMARY KEY, session_id TEXT NOT NULL,
                call_id INTEGER, bridge_id TEXT,
                state TEXT NOT NULL CHECK(state IN ('prepared','active','ended','uncertain')),
                updated_at REAL NOT NULL
            )""")
            self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS bridge_journal_bridge_id ON bridge_journal(bridge_id) WHERE bridge_id IS NOT NULL")
            self.db.execute("UPDATE bridge_journal SET state='uncertain',updated_at=? WHERE state IN ('prepared','active')",
                            (time.time(),))

    def prepare(self, session_id, audio_uuid, *, call_id=None, bridge_id=None):
        session_id, audio_uuid = _uuid(session_id), _uuid(audio_uuid)
        bridge_id = _uuid(bridge_id) if bridge_id else None
        if call_id is not None and (type(call_id) is not int or call_id < 1):
            raise ValueError("Invalid call identity")
        with self.lock, self.db:
            if bridge_id and self.db.execute("SELECT 1 FROM bridge_journal WHERE bridge_id=? AND audio_uuid<>?", (bridge_id, audio_uuid)).fetchone():
                return False
            row = self.db.execute("SELECT session_id,call_id,bridge_id,state FROM bridge_journal WHERE audio_uuid=?",
                                  (audio_uuid,)).fetchone()
            if row:
                sid, cid, bid, state = row
                if (sid != session_id or state not in ("prepared","active")
                        or (cid is not None and call_id is not None and cid != call_id)
                        or (bid is not None and bridge_id is not None and bid != bridge_id)):
                    return False
                self.db.execute("UPDATE bridge_journal SET call_id=COALESCE(call_id,?),bridge_id=COALESCE(bridge_id,?),updated_at=? WHERE audio_uuid=?",
                                (call_id, bridge_id, time.time(), audio_uuid))
                return True
            # Do not silently replace a currently live or unresolved call on a session.
            if self.db.execute("SELECT 1 FROM bridge_journal WHERE session_id=? AND state IN ('prepared','active','uncertain') LIMIT 1",
                               (session_id,)).fetchone():
                return False
            self.db.execute("INSERT INTO bridge_journal VALUES (?,?,?,?,'prepared',?)",
                            (audio_uuid, session_id, call_id, bridge_id, time.time()))
            return True

    def activate(self, session_id, audio_uuid):
        with self.lock, self.db:
            return self.db.execute("UPDATE bridge_journal SET state='active',updated_at=? WHERE audio_uuid=? AND session_id=? AND state IN ('prepared','active')",
                                   (time.time(), _uuid(audio_uuid), _uuid(session_id))).rowcount == 1

    def terminate(self, session_id, audio_uuid, *, uncertain=False):
        with self.lock, self.db:
            return self.db.execute("UPDATE bridge_journal SET state=?,updated_at=? WHERE audio_uuid=? AND session_id=? AND state IN ('prepared','active')",
                                   ("uncertain" if uncertain else "ended", time.time(), _uuid(audio_uuid), _uuid(session_id))).rowcount == 1

    def state(self, audio_uuid):
        with self.lock:
            row = self.db.execute("SELECT state FROM bridge_journal WHERE audio_uuid=?", (_uuid(audio_uuid),)).fetchone()
            return row[0] if row else None

    def uncertain_count(self):
        with self.lock:
            return self.db.execute("SELECT count(*) FROM bridge_journal WHERE state='uncertain'").fetchone()[0]

    def close(self):
        with self.lock:
            self.db.close()
