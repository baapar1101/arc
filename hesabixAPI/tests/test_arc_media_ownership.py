import os
import time
import uuid

import pytest

from app.services.telephony.distributed_ownership import MediaOwnershipRegistry, ownership_key


def test_ownership_scope():
    sid = str(uuid.uuid4())
    assert len({ownership_key(b, p, "client", sid) for b in (1, 2) for p in (3, 4)}) == 4
    assert ownership_key(1, 3, "tunnel") != ownership_key(1, 3, "client", sid)


@pytest.mark.parametrize("args", [(0, 1, "tunnel"), (1, 1, "other"),
    (1, 1, "client", "invalid"), (1, 1, "tunnel", "unexpected")])
def test_invalid_scope(args):
    with pytest.raises(ValueError):
        ownership_key(*args)


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_cross_node_ownership_and_stale_generation():
    from app.core.managed_redis import managed_redis_client, managed_redis_endpoints
    from app.core.settings import Settings
    settings = Settings(_env_file=None)
    assert managed_redis_endpoints(settings)[0][:2] == ("127.0.0.1", 16379)
    # Reuse only the disposable CI cache instance, not a production cache.
    first, second = managed_redis_client(settings), managed_redis_client(settings)
    a = MediaOwnershipRegistry(first, str(uuid.uuid4()), ttl_ms=500)
    b = MediaOwnershipRegistry(second, str(uuid.uuid4()), ttl_ms=10000)
    business = uuid.uuid4().int % (2**30) + 1
    try:
        old = a.claim(business, 1, "tunnel")
        assert old and a.owns(old)
        assert b.claim(business, 1, "tunnel") is None
        assert a.renew(old)
        deadline = time.monotonic() + 3
        while a.owns(old) and time.monotonic() < deadline:
            time.sleep(0.05)
        new = b.claim(business, 1, "tunnel")
        assert new and new.owner != old.owner
        assert not a.renew(old) and not a.release(old)
        assert b.owns(new)
        sid = str(uuid.uuid4())
        client = a.claim(business, 1, "client", sid)
        other = b.claim(business + 1, 1, "client", sid)
        assert client and other and client.key != other.key
        assert b.current_owner(business, 1, "tunnel") == new.owner
        assert b.release(new)
        assert b.current_owner(business, 1, "tunnel") is None
        a.release(client)
        b.release(other)
    finally:
        first.close()
        second.close()
