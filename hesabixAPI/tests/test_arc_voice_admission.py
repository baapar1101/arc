"""Distributed voice admission tests against disposable TLS PostgreSQL."""
import os
import uuid

import pytest
import sqlalchemy as sa

from app.core.settings import get_settings
from app.services.voice.distributed_admission import VoiceAdmissionLock, slot_key


def test_slot_identity_is_stable_and_user_scoped():
    assert slot_key(12, 0) == slot_key(12, 0)
    assert len({slot_key(user, slot) for user in (12, 13) for slot in range(16)}) == 32
    assert -(1 << 63) <= slot_key(12, 0) < (1 << 63)


@pytest.mark.parametrize("limit", [0, -1, 17])
def test_invalid_limit_rejected(limit):
    with pytest.raises(ValueError):
        VoiceAdmissionLock("postgresql://unused:unused@localhost/unused", 1, limit)


@pytest.mark.skipif(os.getenv("ARC_VOICE_ADMISSION_CI") != "1",
                    reason="requires disposable TLS PostgreSQL")
def test_real_cross_session_voice_admission():
    url = sa.engine.make_url(get_settings().postgresql_dsn)
    assert url.host == "127.0.0.1" and url.database == "rehearsal"
    user = uuid.uuid4().int % (2**30)
    a, b, c, other = [VoiceAdmissionLock(url, uid, 2) for uid in
                       (user, user, user, user + 1)]
    try:
        assert a.acquire() and b.acquire()
        assert a.healthy() and b.healthy()
        assert not c.acquire()
        assert other.acquire() and other.healthy()
        a.close()
        assert c.acquire() and c.healthy()
        b.connection.execute(sa.text("SELECT pg_advisory_unlock_all()"))
        assert not b.healthy()
        assert c.healthy()
    finally:
        for lock in (a, b, c, other):
            lock.close()
