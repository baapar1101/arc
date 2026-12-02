"""Supervised gateway tests with dedicated disposable TLS Redis."""
import asyncio
import os
import time
import uuid

import pytest

from app.services.telephony.distributed_gateway import MediaGateway, GatewayUnavailable
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


async def eventually(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        await asyncio.sleep(0.01)
    raise AssertionError("Expected gateway transition not observed")


def test_supervisor_renews_and_pumps_bidirectional_media():
    async def scenario():
        a, b = await ready_client(), await ready_client()
        first = GatewaySupervisor(MediaGateway(a, ttl_ms=5000))
        second = GatewaySupervisor(MediaGateway(b, ttl_ms=5000))
        tenant, sid = uuid.uuid4().int % (2**30) + 1, str(uuid.uuid4())
        frame = b"\x01\x00" * 160
        try:
            await first.start()
            await second.start()
            client = await first.bind(tenant, 1, "client", object(), sid)
            tunnel = await second.bind(tenant, 1, "tunnel", object())
            assert client and tunnel
            # Survive beyond the original TTL without manual renewal.
            await asyncio.sleep(5.2)
            assert first.is_current(client) and second.is_current(tunnel)
            assert await a.get(client.lease.key) == client.lease.owner
            assert await b.get(tunnel.lease.key) == tunnel.lease.owner
            for source, binding, target, expected, direction in (
                (first,client,second,tunnel,"client_to_tunnel"),
                (second,tunnel,first,client,"tunnel_to_client"),
            ):
                assert await source.publish(binding,business_id=tenant,pbx_id=1,
                    session_id=sid,direction=direction,kind="pcm",payload=frame)
                delivery = await eventually(target.take)
                assert delivery.binding is expected and delivery.packet.payload == frame
            await first.close()
            assert not first.ready and not first.is_current(client)
            assert await a.get(client.lease.key) is None
            await second.close()
            assert await b.get(tunnel.lease.key) is None
            with pytest.raises(GatewayUnavailable):
                await first.start()
        finally:
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_lost_lease_stops_generation_and_preserves_replacement():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        supervisor = GatewaySupervisor(MediaGateway(a,ttl_ms=5000))
        other = MediaGateway(b,ttl_ms=10000)
        tenant,sid = uuid.uuid4().int % (2**30)+1,str(uuid.uuid4())
        try:
            await supervisor.start()
            await other.start()
            original = await supervisor.bind(tenant,1,"client",object(),sid)
            tunnel = await supervisor.bind(tenant,1,"tunnel",object())
            assert original and tunnel
            await b.delete(original.lease.key)
            replacement = await other.bind(tenant,1,"client",object(),sid)
            assert replacement
            await asyncio.wait_for(supervisor.wait_closed(),timeout=5)
            assert not supervisor.ready and not supervisor.is_current(tunnel)
            assert supervisor.take() is None
            assert await b.get(replacement.lease.key) == replacement.lease.owner
            assert await b.get(tunnel.lease.key) is None
            with pytest.raises(GatewayUnavailable):
                await supervisor.bind(tenant,2,"tunnel",object())
        finally:
            await supervisor.close()
            await other.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_bounded_queue_drops_old_or_unbound_deliveries():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first = MediaGateway(a)
        second = GatewaySupervisor(MediaGateway(b),queue_limit=2,max_age=0.25)
        tenant,sid = uuid.uuid4().int % (2**30)+1,str(uuid.uuid4())
        try:
            await first.start()
            await second.start()
            source = await first.bind(tenant,1,"client",object(),sid)
            target = await second.bind(tenant,1,"tunnel",object())
            assert source and target
            async def send(n):
                assert await first.publish(source,business_id=tenant,pbx_id=1,
                    session_id=sid,direction="client_to_tunnel",kind="pcm",payload=bytes([n,0]))
            for n in (1,2,3):
                await send(n)
            await eventually(lambda: second.dropped >= 1)
            assert len(second._queue) == 2
            await asyncio.sleep(0.3)
            assert second.take() is None
            await send(4)
            await eventually(lambda: len(second._queue) == 1)
            assert await second.unbind(target)
            assert second.take() is None
        finally:
            await second.close()
            await first.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_receive_failure_stops_supervisor(monkeypatch):
    async def scenario():
        redis = await ready_client()
        gateway = MediaGateway(redis)
        supervisor = GatewaySupervisor(gateway)
        ready = asyncio.Event()
        async def broken():
            await ready.wait()
            raise GatewayUnavailable("synthetic receive failure")
        monkeypatch.setattr(gateway,"receive",broken)
        try:
            await supervisor.start()
            binding = await supervisor.bind(1,1,"client",object(),str(uuid.uuid4()))
            assert binding
            ready.set()
            await asyncio.wait_for(supervisor.wait_closed(),timeout=5)
            assert not supervisor.ready and not supervisor.is_current(binding)
            assert supervisor.take() is None
            assert await redis.get(binding.lease.key) is None
        finally:
            ready.set()
            await supervisor.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_immediate_shutdown_has_no_orphan_worker():
    async def scenario():
        redis = await ready_client()
        supervisor = GatewaySupervisor(MediaGateway(redis))
        try:
            await supervisor.start()
            await supervisor.close()
            await asyncio.wait_for(supervisor.wait_closed(),timeout=5)
            assert not supervisor.ready and supervisor._task.done()
        finally:
            await supervisor.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_final_delivery_rejects_replaced_source_and_preserves_other_queue():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first = MediaGateway(a)
        second = GatewaySupervisor(MediaGateway(b),max_age=0.5)
        tenant = uuid.uuid4().int % (2**30)+1
        sid1,sid2,bridge = [str(uuid.uuid4()) for _ in range(3)]
        try:
            await first.start()
            await second.start()
            source = await first.bind(tenant,1,"tunnel",object())
            one = await second.bind(tenant,1,"client",object(),sid1)
            two = await second.bind(tenant,1,"client",object(),sid2)
            assert source and one and two
            for sid in (sid1,sid2):
                assert await first.publish(source,business_id=tenant,pbx_id=1,session_id=sid,
                    direction="tunnel_to_client",kind="pcm",payload=b"\x01\x00",bridge_id=bridge)
            await eventually(lambda: len(second._queue) == 2)
            delivery = second.take_for(two)
            assert delivery and delivery.binding is two
            assert len(second._queue) == 1
            assert await second.revalidate(delivery)
            assert await first.unbind(source)
            replacement = await first.bind(tenant,1,"tunnel",object())
            assert replacement
            old = second.take_for(one)
            assert old and old.binding is one
            assert not await second.revalidate(old)
        finally:
            await second.close()
            await first.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())
