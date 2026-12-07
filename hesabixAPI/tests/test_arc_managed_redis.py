"""Managed Redis contract tests (no external connection for unit cases)."""
import os
import operator

import pytest

from app.core.settings import Settings
from app.core.managed_redis import managed_redis_client, managed_redis_endpoints


def settings(cache="rediss://default:ci-password@cache.example.invalid:6379",
             queue="rediss://default:ci-password@queue.example.invalid:6379"):
    return Settings(_env_file=None, arc_cache_redis_url=cache, arc_queue_redis_url=queue)


def test_separate_verified_cache_and_queue():
    config = settings()
    cache = managed_redis_client(config)
    queue = managed_redis_client(config, queue=True)
    try:
        a = cache.connection_pool.connection_kwargs
        b = queue.connection_pool.connection_kwargs
        assert a["host"] != b["host"]
        assert a["decode_responses"] is True
        assert b["decode_responses"] is False
        for kwargs in (a, b):
            assert kwargs["ssl_cert_reqs"] == "required"
            assert kwargs["ssl_check_hostname"] is True
            assert kwargs["db"] == 0
    finally:
        cache.close()
        queue.close()


@pytest.mark.parametrize("cache", [
    None,
    "redis://default:DO_NOT_LOG@cache.example.invalid",
    "rediss://default:DO_NOT_LOG@cache.example.invalid/1",
    "rediss://default:DO_NOT_LOG@cache.example.invalid?ssl_cert_reqs=none",
    "rediss://cache.example.invalid",
    "rediss://default:DO_NOT_LOG@cache.example.invalid:99999",
    "rediss://default:DO_NOT_LOG@queue.example.invalid",
])
def test_invalid_settings_fail_without_secret(cache):
    with pytest.raises(ValueError) as exc:
        managed_redis_endpoints(settings(cache=cache))
    assert "DO_NOT_LOG" not in str(exc.value)


def test_invalid_managed_config_never_falls_back(monkeypatch):
    from app.core import cache, queue
    config = settings(queue=None)
    cache.invalidate_redis_configuration_cache()
    monkeypatch.setattr(cache, "get_settings", lambda: config)
    monkeypatch.setattr(queue, "get_settings", lambda: config)
    monkeypatch.setattr(queue, "get_redis_client", lambda: pytest.fail("legacy cache called"))
    try:
        assert cache.get_redis_client(force_reconnect=True) is None
        assert queue.is_redis_enabled_in_configuration() is True
        assert queue.get_redis_connection() is None
    finally:
        cache.invalidate_redis_configuration_cache()


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="isolated TLS Redis fixtures required")
def test_real_tls_cache_and_rq(monkeypatch):
    from app.core import cache, queue
    from rq import SimpleWorker
    config = Settings(_env_file=None)
    endpoints = managed_redis_endpoints(config)
    assert endpoints[0][:2] == ("127.0.0.1", 16379)
    assert endpoints[1][:2] == ("127.0.0.1", 16380)
    cache.invalidate_redis_configuration_cache()
    monkeypatch.setattr(cache, "get_settings", lambda: config)
    monkeypatch.setattr(queue, "get_settings", lambda: config)
    c = cache.get_redis_client(force_reconnect=True)
    q = queue.get_redis_connection()
    assert c is not None and q is not None
    try:
        assert c.set("arc:ci:marker", "cache-only", ex=60)
        assert c.get("arc:ci:marker") == "cache-only"
        assert q.get("arc:ci:marker") is None
        job_queue = queue.get_queue("arc-tls-ci")
        assert job_queue is not None
        try:
            job = job_queue.enqueue(operator.add, 19, 23)
            worker = SimpleWorker([job_queue], connection=job_queue.connection)
            worker.work(burst=True)
            job.refresh()
            assert job.is_finished
            assert job.result == 42
        finally:
            job_queue.connection.close()
    finally:
        cache.invalidate_redis_configuration_cache()
        q.close()


def test_managed_subscriber_never_uses_legacy_configuration(monkeypatch):
    from app.core import realtime_redis, queue
    config = settings()
    monkeypatch.setattr(realtime_redis, "get_settings", lambda: config)
    monkeypatch.setattr(queue, "load_redis_settings_from_configuration",
                        lambda: pytest.fail("legacy Redis settings called"))
    assert realtime_redis.realtime_redis_enabled()
    subscriber = realtime_redis.realtime_subscriber_client()
    try:
        kwargs = subscriber.connection_pool.connection_kwargs
        assert kwargs["host"] == "cache.example.invalid"
        assert kwargs["ssl_cert_reqs"] == "required"
        assert kwargs["ssl_check_hostname"] is True
        assert kwargs["socket_timeout"] is None
    finally:
        subscriber.close()
    monkeypatch.setattr(realtime_redis, "get_settings", lambda: settings(queue=None))
    with pytest.raises(ValueError):
        realtime_redis.realtime_subscriber_client()


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="isolated Redis TLS fixtures required")
def test_real_tls_pubsub_between_independent_clients(monkeypatch):
    from app.core import realtime_redis
    config = Settings(_env_file=None)
    monkeypatch.setattr(realtime_redis, "get_settings", lambda: config)
    publisher = managed_redis_client(config)
    subscriber = realtime_redis.realtime_subscriber_client()
    queue = managed_redis_client(config, queue=True)
    channel = "arc:ci:realtime"
    with subscriber.pubsub() as subscription, queue.pubsub() as isolated:
        try:
            subscription.subscribe(channel)
            isolated.subscribe(channel)
            assert subscription.get_message(timeout=2)["type"] == "subscribe"
            assert isolated.get_message(timeout=2)["type"] == "subscribe"
            assert publisher.publish(channel, "synthetic-event") == 1
            received = subscription.get_message(timeout=2)
            assert received["data"] == "synthetic-event"
            assert isolated.get_message(timeout=0.2) is None
        finally:
            publisher.close()
            subscriber.close()
            queue.close()


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI")!="1",reason="disposable Redis TLS only")
def test_edge_preflight_real_media_redis_is_read_only():
    import asyncio
    from app.core.managed_redis import managed_media_redis_client
    from app.services.telephony.gateway_edge_preflight import probe_media_redis
    async def scenario():
        client=managed_media_redis_client(Settings(_env_file=None))
        try:
            assert await probe_media_redis(client)=={"ping":True,"primary":True,"noeviction":True}
            class BadPolicy:
                async def ping(self):
                    return True
                async def info(self,section):
                    return {"maxmemory_policy":"allkeys-lru","role":"master"}
            with pytest.raises(RuntimeError):
                await probe_media_redis(BadPolicy())
        finally:
            await client.aclose()
    asyncio.run(scenario())


def test_edge_redis_target_inventory_is_independent_and_role_scoped():
    from app.core.managed_redis import verify_staging_redis_targets
    config = Settings(_env_file=None,
        arc_cache_redis_url="rediss://default:DO_NOT_LOG@cache.example.invalid:6379",
        arc_queue_redis_url="rediss://default:DO_NOT_LOG@queue.example.invalid:6380",
        arc_media_redis_url="rediss://default:DO_NOT_LOG@media.example.invalid:6381")
    approved = dict(expected_cache="cache.example.invalid:6379",
                    expected_queue="queue.example.invalid:6380",
                    expected_media="media.example.invalid:6381")
    assert verify_staging_redis_targets(config, **approved) == {
        "cache_target_verified": True, "queue_target_verified": True,
        "media_target_verified": True}
    invalid = [
        dict(expected_cache="queue.example.invalid:6380",
             expected_queue="cache.example.invalid:6379"),
        dict(expected_media="prod.example.invalid:6381"),
        dict(expected_media="media.example.invalid:6379"),
        dict(expected_media=approved["expected_queue"]),
        dict(expected_media=""),
        dict(expected_media="rediss://default:DO_NOT_LOG@media.example.invalid:6381"),
        dict(expected_media="media.example.invalid:06381"),
        dict(expected_media="media.example.invalid:65536"),
        dict(expected_media="media.example.invalid.:6381"),
    ]
    for patch in invalid:
        with pytest.raises(ValueError) as exc:
            verify_staging_redis_targets(config, **(approved | patch))
        assert "DO_NOT_LOG" not in str(exc.value)


def test_redis_isolation_rejects_shared_runtime_or_unavailable_identity(monkeypatch):
    import asyncio
    from app.services.telephony import gateway_edge_preflight as preflight

    class Media:
        identity = "c" * 40
        async def ping(self):
            return True
        async def info(self, section):
            return {"run_id": self.identity, "role": "master", "maxmemory_policy": "noeviction"}

    def sync_role(config, *, queue):
        return ("b" if queue else "a") * 40

    monkeypatch.setattr(preflight, "_probe_sync_redis_role", sync_role)
    media = Media()
    result = asyncio.run(preflight.probe_redis_isolation(None, media))
    assert result["distinct_runtime_identities"] and result["queue_noeviction"]
    assert "a" * 40 not in repr(result)
    for identity in ("a" * 40, "b" * 40, None, "invalid"):
        media.identity = identity
        with pytest.raises(RuntimeError):
            asyncio.run(preflight.probe_redis_isolation(None, media))


def test_queue_policy_refused_and_client_closed(monkeypatch):
    from app.core import managed_redis
    from app.services.telephony.gateway_edge_preflight import _probe_sync_redis_role

    class Queue:
        closed = False
        def ping(self):
            return True
        def info(self, section):
            return {"role": "master", "maxmemory_policy": "allkeys-lru"}
        def close(self):
            self.closed = True

    client = Queue()
    monkeypatch.setattr(managed_redis, "managed_redis_client", lambda *a, **kw: client)
    with pytest.raises(RuntimeError, match="noeviction"):
        _probe_sync_redis_role(None, queue=True)
    assert client.closed


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="isolated Redis TLS fixtures required")
def test_three_real_redis_runtime_identities():
    import asyncio
    from app.core.managed_redis import managed_media_redis_client
    from app.services.telephony.gateway_edge_preflight import probe_redis_isolation
    async def scenario():
        config = Settings(_env_file=None)
        media = managed_media_redis_client(config)
        try:
            result = await probe_redis_isolation(config, media)
            assert result == {"cache_primary": True, "queue_primary": True,
                              "queue_noeviction": True, "media_primary": True,
                              "media_noeviction": True, "distinct_runtime_identities": True}
        finally:
            await media.aclose()
    asyncio.run(scenario())

def _standalone_redis_env():
    env = {"ARC_STAGING_REDIS_ROLE_PREFLIGHT": "1",
           "ARC_STAGING_REDIS_INVENTORY_CONFIRMED": "1",
           "HESABIX_ENV_FILE": "/dev/null", "VERCEL_ENV": "preview"}
    for role in ("CACHE", "QUEUE", "MEDIA"):
        target = f"{role.lower()}.example.invalid:6379"
        env[f"ARC_STAGING_EXPECTED_{role}_TARGET"] = target
        env[f"ARC_{role}_REDIS_URL"] = f"rediss://default:DO_NOT_LOG@{target}/0"
    return env


@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_EXPECTED_MEDIA_TARGET": "unapproved.example.invalid:6379"},
    {"ARC_STAGING_EXPECTED_MEDIA_TARGET": "queue.example.invalid:6379",
     "ARC_MEDIA_REDIS_URL": "rediss://default:DO_NOT_LOG@queue.example.invalid:6379/0"},
    {"ARC_MEDIA_REDIS_URL": ""},
    {"VERCEL_ENV": "production"},
])
def test_standalone_redis_validates_all_before_connecting(patch):
    from arc_staging_redis_role_preflight import probe_all
    def forbidden(**kwargs):
        pytest.fail("invalid inventory contacted Redis")
    with pytest.raises(ValueError) as exc:
        probe_all(_standalone_redis_env() | patch, client_factory=forbidden)
    assert "DO_NOT_LOG" not in str(exc.value)


@pytest.mark.parametrize("failure", [None, "shared", "missing", "policy", "replica"])
def test_standalone_redis_identity_and_cleanup(failure):
    import json
    from arc_staging_redis_role_preflight import probe_all
    opened, closed = [], []
    class Client:
        def __init__(self, **kwargs):
            assert kwargs["ssl"] and kwargs["ssl_check_hostname"]
            assert kwargs["ssl_cert_reqs"] == "required" and kwargs["db"] == 0
            self.role = kwargs["host"].split(".")[0]
            opened.append(self.role)
        def ping(self):
            return True
        def info(self, section):
            identity = {"cache": "a", "queue": "b", "media": "c"}[self.role] * 40
            if self.role == "media" and failure == "shared":
                identity = "a" * 40
            if self.role == "media" and failure == "missing":
                identity = None
            return {"run_id": identity,
                    "role": "slave" if self.role == "media" and failure == "replica" else "master",
                    "maxmemory_policy": "allkeys-lru" if self.role == "media" and failure == "policy" else "noeviction"}
        def close(self):
            closed.append(self.role)
    if failure is None:
        result = probe_all(_standalone_redis_env(), client_factory=Client)
        assert result["cross_role_isolation_verified"] is True
        assert result["provider_isolation_verified"] is False
        assert result["production_ready"] is False and result["business_api_enabled"] is False
        assert set(result["roles"]) == {"cache", "queue", "media"}
        assert "a" * 40 not in json.dumps(result)
        assert "DO_NOT_LOG" not in json.dumps(result)
    else:
        with pytest.raises(RuntimeError):
            probe_all(_standalone_redis_env(), client_factory=Client)
    assert opened == closed == ["cache", "queue", "media"]


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="isolated Redis TLS fixtures required")
def test_standalone_three_role_real_tls():
    from arc_staging_redis_role_preflight import probe_all
    env = dict(os.environ)
    env.update(ARC_STAGING_REDIS_ROLE_PREFLIGHT="1",
               ARC_STAGING_REDIS_INVENTORY_CONFIRMED="1",
               HESABIX_ENV_FILE="/dev/null", VERCEL_ENV="preview",
               ARC_STAGING_EXPECTED_CACHE_TARGET="127.0.0.1:16379",
               ARC_STAGING_EXPECTED_QUEUE_TARGET="127.0.0.1:16380",
               ARC_STAGING_EXPECTED_MEDIA_TARGET="127.0.0.1:16381")
    result = probe_all(env)
    assert result["cross_role_isolation_verified"]
    assert result["roles"]["queue"]["noeviction_verified"]
    assert result["roles"]["media"]["noeviction_verified"]
    assert not result["provider_isolation_verified"]
