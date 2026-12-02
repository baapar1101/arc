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


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_idle_subscription_does_not_block_ownership_or_publish(monkeypatch):
    async def scenario():
        redis = await ready_client()
        gateway = MediaGateway(redis)
        tenant,sid = uuid.uuid4().int % (2**30)+1,str(uuid.uuid4())
        entered,release = asyncio.Event(),asyncio.Event()
        poll = None
        try:
            await gateway.start()
            original = gateway._sub.get_message
            async def idle(*args, **kwargs):
                entered.set()
                await release.wait()
                return await original(*args, **kwargs)
            monkeypatch.setattr(gateway._sub,"get_message",idle)
            poll = asyncio.create_task(gateway.receive())
            await asyncio.wait_for(entered.wait(),1)
            async def operations():
                source = await gateway.bind(tenant,1,"client",object(),sid)
                target = await gateway.bind(tenant,1,"tunnel",object())
                assert source and target
                assert await gateway.renew_all()
                assert await gateway.publish(source,business_id=tenant,pbx_id=1,
                    session_id=sid,direction="client_to_tunnel",kind="pcm",payload=b"\x01\x00")
                return target
            target = await asyncio.wait_for(operations(),1)
            assert not poll.done()
            release.set()
            delivery = await asyncio.wait_for(poll,1)
            assert delivery and delivery.binding is target
        finally:
            release.set()
            if poll:
                await asyncio.gather(poll,return_exceptions=True)
            await gateway.close()
            await redis.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_subscription_failure_racing_successful_bind_never_admits_socket(monkeypatch):
    async def scenario():
        redis = await ready_client()
        gateway = MediaGateway(redis)
        tenant,sid = uuid.uuid4().int % (2**30)+1,str(uuid.uuid4())
        committed,release = asyncio.Event(),asyncio.Event()
        bind = None
        key = None
        try:
            await gateway.start()
            old = await gateway.bind(tenant,1,"tunnel",object())
            assert old
            original_set = redis.set
            async def delayed_set(*args, **kwargs):
                nonlocal key
                key = args[0]
                result = await original_set(*args, **kwargs)
                committed.set()
                await release.wait()
                return result
            async def broken_poll(*args, **kwargs):
                await committed.wait()
                raise ConnectionError("synthetic subscription disconnect")
            monkeypatch.setattr(redis,"set",delayed_set)
            monkeypatch.setattr(gateway._sub,"get_message",broken_poll)
            bind = asyncio.create_task(gateway.bind(tenant,1,"client",object(),sid))
            await asyncio.wait_for(committed.wait(),1)
            with pytest.raises(GatewayUnavailable):
                await gateway.receive()
            assert not gateway.ready and not gateway.is_current(old)
            release.set()
            with pytest.raises(GatewayUnavailable):
                await bind
            assert not gateway.ready
            await gateway.close()
            assert await redis.get(old.lease.key) is None
            assert key and await redis.get(key) is None
        finally:
            release.set()
            if bind:
                await asyncio.gather(bind,return_exceptions=True)
            await gateway.close()
            await redis.aclose()
    asyncio.run(scenario())
