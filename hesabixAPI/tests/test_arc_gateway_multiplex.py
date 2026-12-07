"""Static single-PBX multiplex rehearsal against disposable TLS Redis."""
import asyncio
import json
import os
import uuid

import pytest
from starlette.websockets import WebSocket

from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import TunnelBundleStore, TunnelSessionStore
from app.services.telephony.gateway_multiplex import pack_frame, unpack_frame, serve_multiplex_tunnel, parse_control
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
    def __init__(self, supervisor, store, token, *, dynamic=False):
        self.incoming,self.outgoing = asyncio.Queue(),asyncio.Queue()
        self.incoming.put_nowait({"type":"websocket.connect"})
        ws = WebSocket({"type":"websocket","path":"/synthetic-multiplex","headers":[]},
                       self.incoming.get,self.outgoing.put)
        self.task = asyncio.create_task(serve_multiplex_tunnel(ws,supervisor,store,dynamic=dynamic))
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


def test_dynamic_control_strictness():
    token = "a"*43
    assert parse_control(json.dumps({"type":"session.add","ticket":token}))["ticket"]==token
    for raw in ('{"type":"hangup"}','{"type":"session.add","ticket":"x"}',
                '{"type":"session.add","type":"session.renew","ticket":"'+token+'"}',
                json.dumps({"type":"session.add","ticket":token,"business_id":1}),
                json.dumps({"type":"session.remove","session_id":"bad","bridge_id":"bad"}),
                "x"*513):
        with pytest.raises(ValueError):
            parse_control(raw)


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",reason="disposable TLS Redis only")
def test_update_ticket_is_bound_to_exact_tunnel_owner_and_action():
    from app.services.telephony.distributed_ownership import MediaLease, ownership_key
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = TunnelSessionStore(a),TunnelSessionStore(b)
        tenant = uuid.uuid4().int % (2**30)+1
        fence = await first.open_bridge(business_id=tenant,pbx_id=1,
            session_id=str(uuid.uuid4()),call_id=1,user_id=1)
        key = ownership_key(tenant,1,"tunnel")
        lease = MediaLease(key,str(uuid.uuid4())+":"+uuid.uuid4().hex)
        successor = MediaLease(key,str(uuid.uuid4())+":"+uuid.uuid4().hex)
        try:
            assert await first.issue_update(fence,lease,action="add") is None
            assert await a.set(key,lease.owner,nx=True,px=30000)
            token = await first.issue_update(fence,lease,action="add")
            assert token
            assert await second.consume_update(token,lease,action="renew") is None
            assert await first.consume_update(token,lease,action="add") is None
            token = await first.issue_update(fence,lease,action="add")
            outcomes = await asyncio.gather(first.consume_update(token,lease,action="add"),
                second.consume_update(token,lease,action="add"))
            assert len([g for g in outcomes if g is not None])==1
            token = await first.issue_update(fence,lease,action="add")
            await b.set(key,successor.owner,px=30000)
            assert await first.consume_update(token,successor,action="add") is None
            token = await first.issue_update(fence,successor,action="renew")
            assert token
            assert await first.revoke(fence)
            assert await second.consume_update(token,successor,action="renew") is None
        finally:
            await first.revoke(fence)
            await a.delete(key)
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",reason="disposable TLS Redis only")
def test_dynamic_add_renew_remove_preserves_other_session():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = GatewaySupervisor(MediaGateway(a)),GatewaySupervisor(MediaGateway(b))
        store,remote = TunnelSessionStore(a),TunnelSessionStore(b)
        tenant = uuid.uuid4().int % (2**30)+1
        fences,clients = [],[]
        tunnel = None
        try:
            await first.start()
            await second.start()
            for i in range(2):
                fence = await store.open_bridge(business_id=tenant,pbx_id=1,
                    session_id=str(uuid.uuid4()),call_id=i+1,user_id=i+1,ttl_ms=20000)
                assert fence
                fences.append(fence)
                client = Peer(first,{},await store.issue(fence,role="client"),store=store)
                clients.append(client)
                assert (await client.connect())["type"]=="websocket.send"
            tunnel = Tunnel(second,remote,await store.issue_bundle(fences[:1]),dynamic=True)
            assert "arc-media-multiplex-v3" in (await tunnel.connect())["text"]
            binding = next(iter(second.gateway._bindings.values()))[0]
            async def command(data,expected):
                await tunnel.incoming.put({"type":"websocket.receive","text":json.dumps(data)})
                message = json.loads((await tunnel.receive())["text"])
                assert message["type"]==expected
                assert "ticket" not in message
                return message
            async def exchange(i):
                pcm = bytes([i+1,0])*160
                await clients[i].pcm(pcm)
                assert unpack_frame((await tunnel.receive())["bytes"]) == (
                    fences[i].session_id,fences[i].bridge_id,pcm)
                await tunnel.send(fences[i],pcm)
                assert (await clients[i].receive())["bytes"]==pcm
            await exchange(0)
            await tunnel.send(fences[1],b"\x09\x00")
            await asyncio.sleep(0.15)
            assert clients[1].outgoing.empty()
            token = await store.issue_update(fences[1],binding.lease,action="add")
            assert token
            assert (await command({"type":"session.add","ticket":token},"session.added"))["session_id"]==fences[1].session_id
            await command({"type":"session.add","ticket":token},"session.denied")
            await exchange(0)
            await exchange(1)
            assert await store.renew(fences[1],ttl_ms=120000)
            token = await store.issue_update(fences[1],binding.lease,action="renew")
            assert token
            await command({"type":"session.renew","ticket":token},"session.renewed")
            await command({"type":"session.remove","session_id":fences[0].session_id,
                "bridge_id":str(uuid.uuid4())},"session.denied")
            await exchange(0)
            # Local removal must not alter the shared fence or kill the call.
            await command({"type":"session.remove","session_id":fences[0].session_id,
                "bridge_id":fences[0].bridge_id},"session.removed")
            assert await a.get(fences[0].key)==fences[0].value
            assert not clients[0].task.done()
            token = await store.issue_update(fences[0],binding.lease,action="add")
            assert token
            await command({"type":"session.add","ticket":token},"session.denied")
            await clients[0].pcm(b"\x09\x00")
            await tunnel.send(fences[0],b"\x09\x00")
            await asyncio.sleep(0.3)
            assert tunnel.outgoing.empty() and clients[0].outgoing.empty()
            await exchange(1)
            assert second.is_current(binding)
            await command({"type":"session.remove","session_id":fences[1].session_id,
                "bridge_id":fences[1].bridge_id},"session.removed")
            assert (await tunnel.receive())["code"]==1008
            await tunnel.task
            assert not second.gateway._bindings
            assert all(not c.task.done() for c in clients)
            for client in clients:
                await client.disconnect()
        finally:
            if tunnel:
                await tunnel.dispose()
            for client in clients:
                await client.dispose()
            for fence in fences:
                await store.revoke(fence)
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",reason="disposable TLS Redis only")
def test_connector_adapter_interoperates_with_dynamic_gateway():
    import sys
    import time
    from pathlib import Path
    # Same checkout, actual Connector implementation rather than copied codec.
    connector_app = Path(__file__).resolve().parents[2] / "extraScripts/HesabixTelephonyConnector/app"
    sys.path.insert(0,str(connector_app))
    try:
        from media_multiplex import LocalMember, MultiplexSessionAdapter, pack_hsxm, unpack_hsxm
    finally:
        sys.path.remove(str(connector_app))

    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = GatewaySupervisor(MediaGateway(a)),GatewaySupervisor(MediaGateway(b))
        store,remote = TunnelSessionStore(a),TunnelSessionStore(b)
        tenant = uuid.uuid4().int % (2**30)+1
        fences,clients,members = [],[],[]
        tunnel,adapter = None,None
        try:
            await first.start()
            await second.start()
            for i in range(2):
                fence = await store.open_bridge(business_id=tenant,pbx_id=1,
                    session_id=str(uuid.uuid4()),call_id=i+1,user_id=i+1,ttl_ms=30000)
                assert fence
                fences.append(fence)
                # Independent local audio identity and conservative local deadline.
                members.append(LocalMember(fence.session_id,fence.bridge_id,str(uuid.uuid4()),
                    object(),time.monotonic()+20))
                peer = Peer(first,{},await store.issue(fence,role="client"),store=store)
                clients.append(peer)
                assert (await peer.connect())["type"]=="websocket.send"
            adapter = MultiplexSessionAdapter(members[:1])
            tunnel = Tunnel(second,remote,await store.issue_bundle(fences[:1]),dynamic=True)
            adapter.observe((await tunnel.connect())["text"])
            assert adapter.ready
            binding = next(iter(second.gateway._bindings.values()))[0]

            async def exchange(i):
                member = members[i]
                pcm = bytes([i+1,0])*160
                raw = adapter.from_hsxm(member,member.audio_connection,
                    pack_hsxm(member.session_id,pcm,direction=2))
                assert unpack_frame(raw)==(member.session_id,member.generation,pcm)
                await tunnel.incoming.put({"type":"websocket.receive","bytes":raw})
                assert (await clients[i].receive())["bytes"]==pcm
                await clients[i].pcm(pcm)
                returned = (await tunnel.receive())["bytes"]
                bound,legacy = adapter.to_hsxm(returned)
                assert bound is member
                assert unpack_hsxm(legacy,direction=1)==(member.session_id,pcm)

            async def update(action,member,ticket=None):
                raw = adapter.request(action,member,ticket=ticket)
                await tunnel.incoming.put({"type":"websocket.receive","text":raw})
                adapter.observe((await tunnel.receive())["text"])

            await exchange(0)
            await update("add",members[1],await store.issue_update(fences[1],binding.lease,action="add"))
            await exchange(0)
            await exchange(1)
            await store.renew(fences[1],ttl_ms=120000)
            old = members[1]
            members[1] = LocalMember(old.session_id,old.generation,old.audio_uuid,
                old.audio_connection,time.monotonic()+45)
            await update("renew",members[1],await store.issue_update(fences[1],binding.lease,action="renew"))
            assert adapter.from_audio(old,old.audio_connection,b"\x01\x00") is None
            # Exercise the actual server, real single-use Redis update tickets
            # and actual Connector state machine beyond the former 64-control
            # lifetime cap. Pace below the rolling limit; no clock mocking.
            original_connection = members[1].audio_connection
            original_generation = members[1].generation
            for n in range(70):
                await asyncio.sleep(.16)
                assert await store.renew(fences[1],ttl_ms=120000)
                old = members[1]
                members[1] = LocalMember(old.session_id,old.generation,old.audio_uuid,
                    old.audio_connection,time.monotonic()+45)
                token = await store.issue_update(fences[1],binding.lease,action="renew")
                assert token
                await update("renew",members[1],token)
                assert adapter.contains(members[1])
                assert not adapter.contains(old)
                if n%10==0:
                    await exchange(0)
                    await exchange(1)
            assert members[1].audio_connection is original_connection
            assert members[1].generation==original_generation and second.is_current(binding)
            # A consumed ticket remains unusable even when renewals are not
            # counted against the membership lifetime budget.
            current = members[1]
            candidate = LocalMember(current.session_id,current.generation,current.audio_uuid,
                current.audio_connection,time.monotonic()+46)
            await update("renew",candidate,token)
            assert adapter.contains(current) and not adapter.contains(candidate)
            assert adapter._budget.membership_attempts==1
            await update("remove",members[0])
            assert adapter.from_audio(members[0],members[0].audio_connection,b"\x01\x00") is None
            await exchange(1)
            assert await store.revoke(fences[1])
            adapter.observe((await tunnel.receive())["text"])
            assert not adapter.ready
            assert (await tunnel.receive())["code"]==1008
            await tunnel.task
            assert (await clients[1].receive())["code"]==1008
            await clients[1].task
            assert not second.gateway._bindings
            await clients[0].disconnect()
        finally:
            if adapter:
                adapter.disconnect()
            if tunnel:
                await tunnel.dispose()
            for peer in clients:
                await peer.dispose()
            for fence in fences:
                await store.revoke(fence)
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1" or not os.getenv("ARC_MEDIA_WSS_CERT"),
                    reason="disposable TLS Redis and loopback WSS only")
def test_connector_transport_real_wss_no_restart():
    import socket
    import ssl
    import sys
    import time
    from pathlib import Path
    import uvicorn
    from starlette.applications import Starlette
    from starlette.routing import WebSocketRoute
    connector_app = Path(__file__).resolve().parents[2] / "extraScripts/HesabixTelephonyConnector/app"
    sys.path.insert(0,str(connector_app))
    try:
        from media_multiplex import LocalMember
        from media_multiplex_transport import MultiplexTransport
    finally:
        sys.path.remove(str(connector_app))

    async def until(predicate, timeout=5):
        end = time.monotonic()+timeout
        while time.monotonic()<end:
            if predicate():
                return
            await asyncio.sleep(0.01)
        raise AssertionError("Expected transport state not observed")

    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = GatewaySupervisor(MediaGateway(a)),GatewaySupervisor(MediaGateway(b))
        store,remote = TunnelSessionStore(a),TunnelSessionStore(b)
        tenant = uuid.uuid4().int%(2**30)+1
        peers,fences,members = [],[],[]
        current = {}
        delivered = asyncio.Queue()
        sock = socket.socket()
        sock.bind(("127.0.0.1",0))
        sock.listen(16)
        server = server_task = transport = transport_task = None
        try:
            await first.start()
            await second.start()
            async def route(ws):
                await serve_multiplex_tunnel(ws,second,remote,dynamic=True)
            app = Starlette(routes=[WebSocketRoute("/media/multiplex",route)])
            config = uvicorn.Config(app,host="127.0.0.1",port=sock.getsockname()[1],
                ssl_certfile=os.environ["ARC_MEDIA_WSS_CERT"],
                ssl_keyfile=os.environ["ARC_MEDIA_WSS_KEY"],
                lifespan="off",log_level="error",access_log=False,ws="websockets",
                ws_max_size=4132,ws_max_queue=8,ws_per_message_deflate=False)
            server = uvicorn.Server(config)
            server_task = asyncio.create_task(server.serve(sockets=[sock]))
            await until(lambda: server.started)
            for i in range(2):
                fence = await store.open_bridge(business_id=tenant,pbx_id=1,
                    session_id=str(uuid.uuid4()),call_id=i+1,user_id=i+1,ttl_ms=30000)
                assert fence
                fences.append(fence)
                member = LocalMember(fence.session_id,fence.bridge_id,str(uuid.uuid4()),
                    object(),time.monotonic()+20)
                members.append(member)
                current[member.audio_uuid] = member.audio_connection
                peer = Peer(first,{},await store.issue(fence,role="client"),store=store)
                peers.append(peer)
                assert (await peer.connect())["type"]=="websocket.send"
            def is_current(member):
                return current.get(member.audio_uuid) is member.audio_connection
            def on_pcm(member,pcm):
                delivered.put_nowait((member,pcm))
            url = "wss://127.0.0.1:"+str(sock.getsockname()[1])+"/media/multiplex"
            token = await store.issue_bundle(fences[:1])
            # A trusted CA is required. Default roots do not trust this CI CA;
            # failed TLS must not consume the bundle or admit a tunnel.
            bad = MultiplexTransport(url,ca_file=None,members=members[:1],
                is_audio_current=is_current,on_pcm=on_pcm)
            with pytest.raises(ssl.SSLCertVerificationError):
                await bad.run(token)
            assert not second.gateway._bindings
            transport = MultiplexTransport(url,ca_file=os.environ["ARC_REDIS_SSL_ROOT_CERT"],
                members=members[:1],is_audio_current=is_current,on_pcm=on_pcm)
            transport_task = asyncio.create_task(transport.run(token))
            await until(lambda: transport.ready)
            binding = next(iter(second.gateway._bindings.values()))[0]

            async def exchange(i):
                member = members[i]
                pcm = bytes([i+1,0])*160
                assert transport.offer_pcm(member,member.audio_connection,pcm)
                assert (await peers[i].receive())["bytes"]==pcm
                await peers[i].pcm(pcm)
                received = await asyncio.wait_for(delivered.get(),3)
                assert received==(member,pcm)

            await exchange(0)
            update = await store.issue_update(fences[1],binding.lease,action="add")
            assert transport.offer_update("add",members[1],ticket=update)
            assert not transport.offer_update("add",members[1],ticket=update)
            await until(lambda: transport.member_current(members[1]))
            await exchange(1)
            # A replaced local physical binding cannot send or receive media.
            current[members[0].audio_uuid] = object()
            assert not transport.offer_pcm(members[0],members[0].audio_connection,b"\x01\x00")
            await peers[0].pcm(b"\x01\x00")
            await asyncio.sleep(0.15)
            assert delivered.empty()
            assert transport.offer_update("remove",members[0])
            await until(lambda: not transport.update_pending)
            await exchange(1)
            assert await store.revoke(fences[1])
            await until(lambda: not transport.ready)
            # Server may close immediately after the final revoke.
            await asyncio.wait_for(transport_task,5)
            assert not transport.offer_pcm(members[1],members[1].audio_connection,b"\x01\x00")
            with pytest.raises(RuntimeError):
                await transport.run(token)
            await until(lambda: not second.gateway._bindings)
        finally:
            if transport and transport_task and not transport_task.done():
                transport.stop()
            if transport_task:
                await asyncio.gather(transport_task,return_exceptions=True)
            if server:
                server.should_exit=True
            if server_task:
                await asyncio.wait_for(server_task,5)
            sock.close()
            for peer in peers:
                await peer.dispose()
            for fence in fences:
                await store.revoke(fence)
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_control_budget_keeps_membership_limit_and_bounds_all_control_rates():
    from unittest.mock import patch
    from app.services.telephony.gateway_multiplex import ControlBudget
    with patch("app.services.telephony.gateway_multiplex.time.monotonic") as clock:
        clock.return_value = 100
        budget = ControlBudget()
        for _ in range(8):
            assert budget.take("renew")
        assert not budget.take("renew")
        assert not budget.take("add")
        for n in range(64):
            clock.return_value += .25
            assert budget.take("add" if n%2 else "remove")
        clock.return_value += .25
        assert not budget.take("add")
        assert not budget.take("remove")
        for n in range(1000):
            clock.return_value += .25
            assert budget.take("renew")
        assert budget.membership_attempts==64
        assert not budget.take("unknown")
