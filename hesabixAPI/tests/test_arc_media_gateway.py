"""Synthetic async gateway lifecycle checks. No production sockets or PBX actions."""
import asyncio
import os
import uuid

import pytest
from pydantic import SecretStr

from app.core.managed_redis import managed_media_redis_client, managed_media_redis_endpoint
from app.core.settings import Settings
from app.services.telephony.distributed_gateway import MediaGateway, GatewayUnavailable, Binding
from app.services.telephony.distributed_ownership import MediaLease


def settings_for_media():
    return Settings(_env_file=None,
        arc_cache_redis_url="rediss://default:ci@127.0.0.1:16379/0",
        arc_queue_redis_url="rediss://default:ci@127.0.0.1:16380/0",
        arc_media_redis_url="rediss://default:ci@127.0.0.1:16381/0")


@pytest.mark.parametrize("url", [None, "redis://default:ci@127.0.0.1:16381/0",
    "rediss://default:ci@127.0.0.1:16379/0",
    "rediss://default:ci@127.0.0.1:16380/0",
    "rediss://default:ci@127.0.0.1:16381/1"])
def test_media_endpoint_rejects_shared_missing_or_insecure_store(url):
    settings = settings_for_media()
    settings.arc_media_redis_url = SecretStr(url) if url else None
    with pytest.raises(ValueError):
        managed_media_redis_endpoint(settings)


def test_dedicated_media_endpoint():
    assert managed_media_redis_endpoint(settings_for_media())[:2] == ("127.0.0.1", 16381)


async def ready_client():
    settings = Settings(_env_file=None)
    assert managed_media_redis_endpoint(settings)[:2] == ("127.0.0.1", 16381)
    client = managed_media_redis_client(settings)
    for _ in range(20):
        try:
            if await client.ping():
                return client
        except Exception:
            await asyncio.sleep(0.25)
    await client.aclose()
    raise RuntimeError("Disposable media Redis unavailable")


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_two_nodes_route_and_reject_replaced_connections():
    async def scenario():
        a, b = await ready_client(), await ready_client()
        first, second = MediaGateway(a), MediaGateway(b)
        sid = str(uuid.uuid4())
        tenant = uuid.uuid4().int % (2**30) + 1
        frame = b"\x01\x00" * 160
        async def publish(gateway, binding, direction):
            return await gateway.publish(binding, business_id=tenant, pbx_id=1,
                session_id=sid, direction=direction, kind="pcm", payload=frame)
        async def next_delivery(gateway):
            for _ in range(15):
                item = await gateway.receive()
                if item:
                    return item
            raise AssertionError("Synthetic media not delivered")
        try:
            with pytest.raises(GatewayUnavailable):
                await first.bind(tenant, 1, "client", object(), sid)
            await first.start()
            await second.start()
            client = await first.bind(tenant, 1, "client", object(), sid)
            tunnel = await second.bind(tenant, 1, "tunnel", object())
            assert client and tunnel
            assert await second.bind(tenant, 1, "client", object(), sid) is None
            assert await first.renew(client)
            assert await second.renew(tunnel)
            assert await publish(first, client, "client_to_tunnel")
            received = await next_delivery(second)
            assert received.binding is tunnel and received.packet.payload == frame
            assert await publish(second, tunnel, "tunnel_to_client")
            assert (await next_delivery(first)).binding is client
            forged = Binding(MediaLease(client.lease.key, client.lease.owner), object())
            assert not first.is_current(forged)
            assert not await publish(first, forged, "client_to_tunnel")
            assert await publish(first, client, "client_to_tunnel")
            assert await second.unbind(tunnel)
            new = await second.bind(tenant, 1, "tunnel", object())
            assert new and new.lease.owner != tunnel.lease.owner
            assert await second.receive() is None  # frame for previous generation
            assert not await second.unbind(tunnel)
            assert not await publish(second, tunnel, "tunnel_to_client")
            assert await publish(first, client, "client_to_tunnel")
            assert (await next_delivery(second)).binding is new
            # Simulate loss of lease by replacing the remote value.
            await a.delete(client.lease.key)
            assert not await first.renew(client)
            assert not first.is_current(client)
            replacement = await second.bind(tenant, 1, "client", object(), sid)
            assert replacement
            await first.close()
            assert await b.get(replacement.lease.key) == replacement.lease.owner
            await second.close()
            assert await b.get(replacement.lease.key) is None
            assert await b.get(new.lease.key) is None
        finally:
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_redis_error_invalidates_every_binding(monkeypatch):
    async def scenario():
        client = await ready_client()
        gateway = MediaGateway(client, ttl_ms=5000)
        tenant = uuid.uuid4().int % (2**30) + 1
        sid = str(uuid.uuid4())
        try:
            await gateway.start()
            a = await gateway.bind(tenant, 1, "client", object(), sid)
            b = await gateway.bind(tenant, 1, "tunnel", object())
            assert a and b
            async def fail(*args, **kwargs):
                raise ConnectionError("synthetic outage")
            monkeypatch.setattr(client, "get", fail)
            with pytest.raises(GatewayUnavailable):
                await gateway.publish(a, business_id=tenant, pbx_id=1,
                    session_id=sid, direction="client_to_tunnel", kind="pcm", payload=b"\x00\x00")
            assert not gateway.is_current(a)
            assert not gateway.is_current(b)
            with pytest.raises(GatewayUnavailable):
                await gateway.renew(b)
            with pytest.raises(GatewayUnavailable):
                await gateway.start()
        finally:
            await gateway.close()
            await client.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_cancelled_io_invalidates_gateway(monkeypatch):
    async def scenario():
        client = await ready_client()
        gateway = MediaGateway(client, ttl_ms=5000)
        tenant = uuid.uuid4().int % (2**30) + 1
        sid = str(uuid.uuid4())
        try:
            await gateway.start()
            binding = await gateway.bind(tenant, 1, "client", object(), sid)
            assert binding
            started = asyncio.Event()
            async def block(*args, **kwargs):
                started.set()
                await asyncio.Event().wait()
            monkeypatch.setattr(client, "get", block)
            task = asyncio.create_task(gateway.publish(binding, business_id=tenant, pbx_id=1,
                session_id=sid, direction="client_to_tunnel", kind="pcm", payload=b"\x00\x00"))
            await asyncio.wait_for(started.wait(), timeout=1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert not gateway.is_current(binding)
        finally:
            await gateway.close()
            await client.aclose()
    asyncio.run(scenario())
