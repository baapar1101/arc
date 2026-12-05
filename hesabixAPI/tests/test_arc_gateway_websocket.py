"""Real ASGI WebSocket state machines with disposable TLS Redis and synthetic grants."""
import asyncio
import os
import time
import uuid

import pytest
from starlette.websockets import WebSocket

from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from app.services.telephony.gateway_websocket import SocketGrant, serve_rehearsal_socket
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


class Peer:
    def __init__(self, supervisor, grants, token, *, store=None):
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()
        self.incoming.put_nowait({"type":"websocket.connect"})
        socket = WebSocket({"type":"websocket","path":"/synthetic","headers":[]},
                           self.incoming.get, self.outgoing.put)
        async def authenticate(value):
            return await store.consume(value) if store is not None else grants.pop(value, None)
        self.task = asyncio.create_task(serve_rehearsal_socket(socket, supervisor, authenticate,
            authorize=store.authorize if store is not None else None))
        self.token = token

    async def receive(self):
        return await asyncio.wait_for(self.outgoing.get(), timeout=3)

    async def connect(self):
        assert (await self.receive())["type"] == "websocket.accept"
        await self.incoming.put({"type":"websocket.receive","text":self.token})
        return await self.receive()

    async def pcm(self, data):
        await self.incoming.put({"type":"websocket.receive","bytes":data})

    async def disconnect(self):
        if not self.task.done():
            await self.incoming.put({"type":"websocket.disconnect","code":1000})
        await asyncio.wait_for(self.task, timeout=5)

    async def dispose(self):
        if not self.task.done():
            self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)


def test_authenticated_websocket_two_nodes_and_exact_generation():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = GatewaySupervisor(MediaGateway(a)),GatewaySupervisor(MediaGateway(b))
        tenant = uuid.uuid4().int % (2**30) + 1
        sid,bridge = str(uuid.uuid4()),str(uuid.uuid4())
        def grant(role, bridge_id=bridge):
            return SocketGrant(tenant,1,sid,bridge_id,role,time.monotonic()+30)
        peers = []
        try:
            await first.start()
            await second.start()
            # Invalid token must not bind a connection.
            denied = Peer(first,{}, "invalid")
            peers.append(denied)
            assert (await denied.connect()) == {"type":"websocket.close","code":1008,"reason":""}
            await denied.task
            assert not first.gateway._bindings

            client = Peer(first,{"client-token":grant("client")}, "client-token")
            tunnel = Peer(second,{"tunnel-token":grant("tunnel")}, "tunnel-token")
            peers.extend([client,tunnel])
            for peer in (client,tunnel):
                ready = await peer.connect()
                assert ready["type"] == "websocket.send"
                assert "arc-media-rehearsal-v2" in ready["text"]

            # A second connection cannot replace an already bound generation.
            duplicate = Peer(second,{"duplicate-token":grant("client")}, "duplicate-token")
            peers.append(duplicate)
            assert (await duplicate.connect())["code"] == 1013
            await duplicate.task

            for source,target,data in ((client,tunnel,b"\x01\x00"*160),
                                       (tunnel,client,b"\x02\x00"*160)):
                await source.pcm(data)
                message = await target.receive()
                assert message["type"] == "websocket.send" and message["bytes"] == data

            # No text/AMI controls are accepted after authentication.
            await client.incoming.put({"type":"websocket.receive","text":'{"type":"hangup"}'})
            assert (await client.receive())["code"] == 1008
            await client.task

            # New bridge generation on the same session cannot receive old
            # bridge media even though the Redis session ownership is valid.
            replacement = Peer(first,{"new-token":grant("client",str(uuid.uuid4()))},"new-token")
            peers.append(replacement)
            assert (await replacement.connect())["type"] == "websocket.send"
            await tunnel.pcm(b"\x03\x00"*160)
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(replacement.outgoing.get(),timeout=0.6)
            await replacement.pcm(b"\x04\x00"*160)
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(tunnel.outgoing.get(),timeout=0.6)
            await replacement.disconnect()
            await tunnel.disconnect()
        finally:
            for peer in peers:
                await peer.dispose()
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_websocket_closes_when_lease_lost():
    async def scenario():
        a = await ready_client()
        supervisor = GatewaySupervisor(MediaGateway(a,ttl_ms=5000))
        tenant,sid,bridge = uuid.uuid4().int % (2**30)+1,str(uuid.uuid4()),str(uuid.uuid4())
        peer = None
        try:
            await supervisor.start()
            grant = SocketGrant(tenant,1,sid,bridge,"client",time.monotonic()+15)
            peer = Peer(supervisor,{"token":grant},"token")
            assert (await peer.connect())["type"] == "websocket.send"
            binding = next(iter(supervisor.gateway._bindings.values()))[0]
            await a.delete(binding.lease.key)
            assert (await peer.receive())["code"] == 1011
            await peer.task
            assert not supervisor.is_current(binding)
        finally:
            if peer:
                await peer.dispose()
            await supervisor.close()
            await a.aclose()
    asyncio.run(scenario())


def test_single_use_fenced_websocket_closes_on_revocation():
    from app.services.telephony.gateway_grants import BridgeGrantStore
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = GatewaySupervisor(MediaGateway(a)),GatewaySupervisor(MediaGateway(b))
        grants = BridgeGrantStore(a)
        other = BridgeGrantStore(b)
        peers = []
        try:
            fence = await grants.open_bridge(business_id=uuid.uuid4().int % (2**30)+1,
                pbx_id=1,session_id=str(uuid.uuid4()),call_id=123,user_id=45)
            assert fence
            client_token = await grants.issue(fence,role="client")
            tunnel_token = await grants.issue(fence,role="tunnel")
            await first.start()
            await second.start()
            client = Peer(first,{},client_token,store=grants)
            tunnel = Peer(second,{},tunnel_token,store=other)
            peers.extend([client,tunnel])
            assert (await client.connect())["type"] == "websocket.send"
            assert (await tunnel.connect())["type"] == "websocket.send"
            replay = Peer(second,{},client_token,store=other)
            peers.append(replay)
            assert (await replay.connect())["code"] == 1008
            await replay.task
            await client.pcm(b"\x01\x00"*160)
            assert (await tunnel.receive())["bytes"] == b"\x01\x00"*160
            assert await grants.revoke(fence)
            assert (await client.receive())["code"] == 1008
            assert (await tunnel.receive())["code"] == 1008
            await asyncio.gather(client.task,tunnel.task)
            assert not first.gateway._bindings and not second.gateway._bindings
        finally:
            for peer in peers:
                await peer.dispose()
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())
