"""Static single-PBX multiplex rehearsal against disposable TLS Redis."""
import asyncio
import os
import uuid

import pytest
from starlette.websockets import WebSocket

from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import TunnelBundleStore
from app.services.telephony.gateway_multiplex import pack_frame, unpack_frame, serve_multiplex_tunnel
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from tests.test_arc_gateway_websocket import Peer
from tests.test_arc_media_gateway import ready_client


def test_strict_multiplex_frame():
    sid,bid = str(uuid.uuid4()),str(uuid.uuid4())
    pcm = b"\x01\x00"*160
    frame = pack_frame(sid,bid,pcm)
    assert unpack_frame(frame) == (sid,bid,pcm)
    for bad in (b"",frame[:36],frame[:-1],b"HSXM"+frame[4:],
                frame[:36]+bytes(4098),"not binary"):
        with pytest.raises(ValueError):
            unpack_frame(bad)
    for bad in (b"",b"x",bytes(4098)):
        with pytest.raises(ValueError):
            pack_frame(sid,bid,bad)


class Tunnel:
    def __init__(self, supervisor, store, token):
        self.incoming,self.outgoing = asyncio.Queue(),asyncio.Queue()
        self.incoming.put_nowait({"type":"websocket.connect"})
        ws = WebSocket({"type":"websocket","path":"/synthetic-multiplex","headers":[]},
                       self.incoming.get,self.outgoing.put)
        self.task = asyncio.create_task(serve_multiplex_tunnel(ws,supervisor,store))
        self.token = token

    async def connect(self):
        assert (await self.receive())["type"] == "websocket.accept"
        await self.incoming.put({"type":"websocket.receive","text":self.token})
        return await self.receive()

    async def receive(self):
        return await asyncio.wait_for(self.outgoing.get(),3)

    async def send(self, fence, pcm, *, bridge_id=None):
        await self.incoming.put({"type":"websocket.receive","bytes":
            pack_frame(fence.session_id,bridge_id or fence.bridge_id,pcm)})

    async def dispose(self):
        if not self.task.done():
            self.task.cancel()
        await asyncio.gather(self.task,return_exceptions=True)


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",reason="disposable TLS Redis only")
def test_atomic_bundle_scope_one_use_and_revoked_member():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = TunnelBundleStore(a),TunnelBundleStore(b)
        tenant = uuid.uuid4().int % (2**30)+1
        fences = []
        try:
            for biz,pbx in ((tenant,1),(tenant,1),(tenant+1,1),(tenant,2)):
                fence = await first.open_bridge(business_id=biz,pbx_id=pbx,
                    session_id=str(uuid.uuid4()),call_id=1,user_id=1)
                assert fence
                fences.append(fence)
            for bad in ([],[fences[0],fences[0]],[fences[0],fences[2]],[fences[0],fences[3]],
                        [fences[0]]*5):
                with pytest.raises(ValueError):
                    await first.issue_bundle(bad)
            token = await first.issue_bundle(fences[:2])
            results = await asyncio.gather(first.consume_bundle(token),second.consume_bundle(token))
            winners = [result for result in results if result is not None]
            assert len(winners)==1 and len(winners[0])==2
            assert {g.session_id for g in winners[0]}=={f.session_id for f in fences[:2]}
            token = await first.issue_bundle(fences[:2])
            assert await first.consume(token) is None
            assert await first.consume_bundle(token) is None
            single = await first.issue(fences[0],role="client")
            assert await first.consume_bundle(single) is None
            pending = await first.issue_bundle(fences[:2])
            assert await first.revoke(fences[0])
            assert await second.consume_bundle(pending) is None
            assert await second.issue_bundle(fences[:2]) is None
        finally:
            for fence in fences:
                await first.revoke(fence)
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",reason="disposable TLS Redis only")
def test_one_tunnel_two_sessions_and_selective_revocation():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = GatewaySupervisor(MediaGateway(a)),GatewaySupervisor(MediaGateway(b))
        grants,remote = TunnelBundleStore(a),TunnelBundleStore(b)
        tenant = uuid.uuid4().int % (2**30)+1
        fences,clients,tunnels = [],[],[]
        try:
            await first.start()
            await second.start()
            # Third live session is not included in the connector's bundle.
            for i in range(3):
                fence = await grants.open_bridge(business_id=tenant,pbx_id=1,
                    session_id=str(uuid.uuid4()),call_id=i+1,user_id=i+1)
                assert fence
                fences.append(fence)
                client = Peer(first,{},await grants.issue(fence,role="client"),store=grants)
                clients.append(client)
                assert (await client.connect())["type"]=="websocket.send"
            token = await grants.issue_bundle(fences[:2])
            tunnel = Tunnel(second,remote,token)
            tunnels.append(tunnel)
            ready = await tunnel.connect()
            assert "arc-media-multiplex-v2" in ready["text"]
            assert len(second.gateway._bindings)==1
            replay = Tunnel(second,remote,token)
            tunnels.append(replay)
            assert (await replay.connect())["code"]==1008
            await replay.task
            duplicate = Tunnel(second,remote,await grants.issue_bundle(fences[:2]))
            tunnels.append(duplicate)
            assert (await duplicate.connect())["code"]==1013
            await duplicate.task

            async def exchange(indices):
                for i in indices:
                    await clients[i].pcm(bytes([i+1,0])*160)
                received = {}
                for _ in indices:
                    message = await tunnel.receive()
                    sid,bid,pcm = unpack_frame(message["bytes"])
                    assert sid not in received
                    received[sid] = (bid,pcm)
                assert received == {fences[i].session_id:
                    (fences[i].bridge_id,bytes([i+1,0])*160) for i in indices}
                for i in indices:
                    await tunnel.send(fences[i],bytes([i+5,0])*160)
                for i in indices:
                    assert (await clients[i].receive())["bytes"]==bytes([i+5,0])*160
            await exchange([0,1])
            # Unauthorized live session and stale generation cannot transit.
            await clients[2].pcm(b"\x09\x00")
            await tunnel.send(fences[2],b"\x09\x00")
            await tunnel.send(fences[1],b"\x09\x00",bridge_id=str(uuid.uuid4()))
            await asyncio.sleep(0.3)
            assert tunnel.outgoing.empty() and all(c.outgoing.empty() for c in clients)

            assert await grants.revoke(fences[0])
            assert (await clients[0].receive())["code"]==1008
            await clients[0].task
            event = await tunnel.receive()
            assert "session.revoked" in event["text"] and fences[0].session_id in event["text"]
            assert first.ready and second.ready and len(second.gateway._bindings)==1
            await tunnel.send(fences[0],b"\x09\x00")
            await exchange([1])
            assert await grants.revoke(fences[1])
            assert (await clients[1].receive())["code"]==1008
            await clients[1].task
            assert "session.revoked" in (await tunnel.receive())["text"]
            assert (await tunnel.receive())["code"]==1008
            await tunnel.task
            assert not second.gateway._bindings
            assert first.ready and second.ready
            assert not clients[2].task.done()
            await clients[2].disconnect()
            assert not first.gateway._bindings
        finally:
            for peer in clients+tunnels:
                await peer.dispose()
            for fence in fences:
                await grants.revoke(fence)
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())
