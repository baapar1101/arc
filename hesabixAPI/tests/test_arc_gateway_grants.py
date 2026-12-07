"""Bridge authority rehearsal on a disposable, dedicated TLS Redis primary."""
import asyncio
from dataclasses import replace
import hashlib
import os
import uuid

import pytest

from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import BridgeGrantStore
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


def test_single_use_ticket_cross_node_race_and_stale_generation():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = BridgeGrantStore(a),BridgeGrantStore(b)
        scope = dict(business_id=uuid.uuid4().int % (2**30)+1,pbx_id=1,
                     session_id=str(uuid.uuid4()),call_id=123,user_id=45)
        try:
            fence = await first.open_bridge(**scope)
            assert fence and await second.open_bridge(**scope) is None
            token = await first.issue(fence,role="client")
            assert token and len(token)==43
            key = "arc:media:ticket:v1:" + hashlib.sha256(token.encode()).hexdigest()
            assert token not in await a.get(key)
            results = await asyncio.gather(first.consume(token),second.consume(token))
            grants = [grant for grant in results if grant is not None]
            assert len(grants)==1
            grant = grants[0]
            assert await second.authorize(grant)
            assert not await second.authorize(replace(grant,pbx_id=2))
            assert not await second.authorize(replace(grant,bridge_id=str(uuid.uuid4())))
            assert await a.get(key) is None
            assert await first.consume(token) is None
            expiring = await first.issue(fence,role="tunnel",ttl_ms=100)
            await asyncio.sleep(0.2)
            assert await second.consume(expiring) is None
            stale = await first.issue(fence,role="tunnel")
            assert await first.revoke(fence)
            successor = await second.open_bridge(**scope)
            assert successor and successor.bridge_id != fence.bridge_id
            assert not await first.renew(fence)
            assert not await first.revoke(fence)
            assert await first.issue(fence,role="client") is None
            assert await first.consume(stale) is None
            assert not await first.authorize(grant)
            assert await a.get(successor.key)==successor.value
            assert await second.revoke(successor)
        finally:
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_revocation_blocks_atomic_publish_and_queued_delivery():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = MediaGateway(a),MediaGateway(b)
        store = BridgeGrantStore(a)
        scope = dict(business_id=uuid.uuid4().int % (2**30)+1,pbx_id=1,
                     session_id=str(uuid.uuid4()),call_id=123,user_id=45)
        try:
            await first.start()
            await second.start()
            fence = await store.open_bridge(**scope)
            assert fence
            client = await first.bind(fence.business_id,1,"client",object(),fence.session_id)
            tunnel = await second.bind(fence.business_id,1,"tunnel",object())
            assert client and tunnel
            args = dict(business_id=fence.business_id,pbx_id=1,session_id=fence.session_id,
                        direction="client_to_tunnel",kind="pcm",payload=b"\x01\x00",
                        bridge_id=fence.bridge_id,fence_value=fence.value)
            assert await first.publish(client,**args)
            delivery = await second.receive()
            assert delivery and delivery.binding is tunnel
            assert await second.revalidate(delivery,fence_value=fence.value)
            assert await store.revoke(fence)
            assert not await first.publish(client,**args)
            assert not await second.revalidate(delivery,fence_value=fence.value)
            successor = await store.open_bridge(**scope)
            assert successor
            assert not await first.publish(client,**args)
            assert await first.publish(client,**{**args,"bridge_id":successor.bridge_id,"fence_value":successor.value})
            fresh = await second.receive()
            assert fresh and fresh.packet.bridge_id == successor.bridge_id
            assert await second.revalidate(fresh,fence_value=successor.value)
            assert await store.revoke(successor)
        finally:
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())
