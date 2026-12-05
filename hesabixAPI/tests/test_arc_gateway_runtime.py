"""Integrated runtime with real TLS Redis/ASGI, synthetic LISTEN and call evidence."""
import asyncio
import os
import socket
import uuid
from types import SimpleNamespace

import pytest
from starlette.websockets import WebSocket

from app.services.telephony.distributed_gateway import MediaGateway, GatewayUnavailable
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from app.services.telephony.gateway_grants import BridgeGrantStore
from app.services.telephony.gateway_lifecycle import BridgeLifecycleCoordinator, BridgeObservation
from app.services.telephony.gateway_revocation_events import CHANNEL, MARKER
from app.services.telephony.gateway_runtime import IntegratedMediaRuntime, build_rehearsal_app
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


class Listener:
    """Socketpair drives real asyncio FD readiness; NOT a PostgreSQL connection."""
    autocommit = True

    def __init__(self):
        self.read, self.write = socket.socketpair()
        self.read.setblocking(False)
        self.notifies = []
        self.closed = False
        self.broken = False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, statement):
        assert statement == "LISTEN " + CHANNEL

    def fileno(self):
        return self.read.fileno()

    def poll(self):
        if self.broken:
            raise ConnectionError("synthetic listener loss")
        try:
            if self.read.recv(4096):
                self.notifies.append(SimpleNamespace(channel=CHANNEL,payload=MARKER))
        except BlockingIOError:
            pass

    def signal(self):
        self.write.sendall(b"x")

    def close(self):
        self.closed = True
        self.read.close()
        self.write.close()


class Hub:
    callback = None
    def attach_authorization_wakeup(self, callback):
        assert self.callback is None
        self.callback = callback
    def detach_authorization_wakeup(self, callback):
        assert self.callback is callback
        self.callback = None


class Host:
    def __init__(self, hub, store, *, valid=True):
        self.hub = hub
        self.valid = valid
        self.observation = BridgeObservation(uuid.uuid4().int % (2**30)+1,1,
            str(uuid.uuid4()),123,45,str(uuid.uuid4()),str(uuid.uuid4()))
        async def check(obs,fence):
            return self.valid
        self.coordinator = BridgeLifecycleCoordinator(store,check,capacity=1)
    async def activate(self):
        return await self.coordinator.activate(self.observation)
    async def close(self):
        await self.coordinator.close()


class Peer:
    def __init__(self,runtime,token):
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()
        self.incoming.put_nowait({"type":"websocket.connect"})
        ws = WebSocket({"type":"websocket","path":"/media/rehearsal","headers":[]},
                        self.incoming.get,self.outgoing.put)
        self.task = asyncio.create_task(runtime.serve(ws))
        self.token = token

    async def receive(self):
        return await asyncio.wait_for(self.outgoing.get(),timeout=5)

    async def connect(self):
        assert (await self.receive())["type"] == "websocket.accept"
        await self.incoming.put({"type":"websocket.receive","text":self.token})
        return await self.receive()

    async def dispose(self):
        if not self.task.done():
            self.task.cancel()
        await asyncio.gather(self.task,return_exceptions=True)


async def wait_until(predicate):
    for _ in range(300):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Expected runtime transition not observed")


def test_runtime_revokes_grants_and_closes_sockets_on_listener_failure():
    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),Hub(),Listener()
        host = Host(hub,store)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[host],listener_connection=listener)
        peers = []
        try:
            # Factory has no issuer endpoint or global app singleton.
            app = build_rehearsal_app(runtime)
            assert {route.path for route in app.routes} == {"/healthz","/media/rehearsal"}
            assert not runtime.health()["ready"]
            await runtime.start()
            assert runtime.health()["ready"]
            assert runtime.health()["active_bridges"] == 1
            assert runtime.health()["production_ready"] is False
            with pytest.raises(GatewayUnavailable):
                await runtime.start()
            assert runtime.ready
            handle = runtime.handle_for(host)
            assert handle
            async def client_role(fence):
                return "client"
            async def tunnel_role(fence):
                return "tunnel"
            token = await runtime.issue(handle,authorize=client_role)
            tunnel_token = await runtime.issue(handle,authorize=tunnel_role)
            assert token and tunnel_token
            client,tunnel = Peer(runtime,token),Peer(runtime,tunnel_token)
            peers.extend([client,tunnel])
            assert (await client.connect())["type"] == "websocket.send"
            assert (await tunnel.connect())["type"] == "websocket.send"
            frame = b"\x01\x00"*160
            await client.incoming.put({"type":"websocket.receive","bytes":frame})
            assert (await tunnel.receive())["bytes"] == frame
            # Failure of the listener ends the runtime, not just its own loop.
            listener.broken = True
            listener.signal()
            await wait_until(lambda: not runtime.ready)
            await wait_until(lambda: runtime.health()["state"] == "failed")
            assert hub.callback is None and listener.closed
            assert await redis.get(handle.fence.key) is None
            assert runtime.health()["active_sockets"] == 0
            assert runtime.handle_for(host) is None
            assert await runtime.issue(handle,authorize=client_role) is None
        finally:
            await runtime.close()
            for peer in peers:
                await peer.dispose()
            await redis.aclose()
    asyncio.run(scenario())


def test_runtime_partial_start_revokes_already_claimed_bridge():
    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),Hub(),Listener()
        first,second = Host(hub,store),Host(hub,store,valid=False)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[first,second],listener_connection=listener)
        try:
            with pytest.raises(GatewayUnavailable):
                await runtime.start()
            assert runtime.health()["state"] == "failed"
            assert not runtime.ready and hub.callback is None and listener.closed
            assert await redis.get(first.observation.new_fence().key) is None
            assert await redis.get(second.observation.new_fence().key) is None
        finally:
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_local_event_rechecks_current_authorization_without_runtime_restart():
    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),Hub(),Listener()
        host = Host(hub,store)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[host],listener_connection=listener)
        try:
            await runtime.start()
            handle = runtime.handle_for(host)
            async def client_role(fence):
                return "client"
            token = await runtime.issue(handle,authorize=client_role)
            assert token
            host.valid = False
            hub.callback()
            await wait_until(lambda: runtime.handle_for(host) is None)
            # Local authority is invalidated before compare-delete completes.
            for _ in range(200):
                if await redis.get(handle.fence.key) is None:
                    break
                await asyncio.sleep(0.01)
            else:
                raise AssertionError("Remote fence was not revoked")
            assert await store.consume(token) is None
            host.valid = True
            assert runtime.handle_for(host) is None
            assert runtime.ready
            await runtime.close()
            assert runtime.health()["state"] == "closed"
        finally:
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_private_connector_bundle_issuer_rejects_stale_scope_and_replay():
    import httpx
    from starlette.applications import Starlette
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_bundle_issuer import build_bundle_issuer_route

    async def scenario():
        redis = await ready_client()
        store, hub, listener = TunnelSessionStore(redis), Hub(), Listener()
        first, second = Host(hub, store), Host(hub, store)
        from dataclasses import replace
        second.observation = replace(second.observation,
            business_id=first.observation.business_id, pbx_id=first.observation.pbx_id)
        secret = "hsx_tel_synthetic_credential"
        for host in (first, second):
            host.connector = SimpleNamespace(token_hash=hash_api_key(secret))
            host.validate = host.coordinator.validate
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store, hub=hub, hosts=[first, second], listener_connection=listener)
        try:
            await runtime.start()
            handles = [runtime.handle_for(h) for h in (first, second)]
            assert all(handles)
            members = [{"session_id": h.fence.session_id, "generation": h.fence.bridge_id,
                        "audio_uuid": h.observation.audio_uuid} for h in handles]
            app = Starlette(routes=[build_bundle_issuer_route(runtime)])
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="https://127.0.0.1") as client:
                async def request(items, token=secret):
                    return await client.post("/media/bundle-ticket", json={"members":items},
                        headers={"Authorization":"Bearer "+token})
                assert (await request(members, "hsx_tel_wrong")).status_code == 403
                stale = [dict(m) for m in members]
                stale[0]["generation"] = str(uuid.uuid4())
                assert (await request(stale)).status_code == 403
                assert (await request([members[0], members[0]])).status_code == 403
                response = await request(members)
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
                ticket = response.json()["ticket"]
                consumed = await store.consume_bundle(ticket)
                assert consumed and {g.session_id for g in consumed} == {h.fence.session_id for h in handles}
                assert await store.consume_bundle(ticket) is None
                second.valid = False
                await second.coordinator.tick()
                assert runtime.handle_for(second) is None
                assert (await request(members)).status_code == 403
                second.valid = True
                assert (await request(members)).status_code == 403
                await first.coordinator.end(handles[0])
                assert (await request(members)).status_code == 403
        finally:
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_private_gateway_real_https_wss_and_two_physical_audio_peers():
    import json
    import struct
    import sys
    import time
    from dataclasses import replace
    from pathlib import Path
    from unittest.mock import patch

    import httpx
    import uvicorn
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_private_app import build_private_multiplex_app

    connector = Path(__file__).resolve().parents[2] / "extraScripts/HesabixTelephonyConnector/app"
    sys.path.insert(0, str(connector))
    try:
        from media_multiplex_runtime import parse_plan, run_bundle, resolve_discovery
        from media_multiplex_issuer import acquire_ticket, discover_members, acquire_update
    finally:
        sys.path.remove(str(connector))

    async def scenario():
        redis = await ready_client()
        store, hub, listener = TunnelSessionStore(redis), Hub(), Listener()
        first, second, third = Host(hub, store), Host(hub, store), Host(hub, store)
        second.observation = replace(second.observation, business_id=first.observation.business_id)
        third.observation = replace(third.observation, business_id=first.observation.business_id)
        secret = "hsx_tel_disposable_gateway_ci"
        for host in (first, second, third):
            host.connector = SimpleNamespace(token_hash=hash_api_key(secret))
            host.validate = host.coordinator.validate
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[first,second],listener_connection=listener)
        peers, audio = [], []
        server_task = connector_task = None
        server = None
        sock = socket.socket()
        sock.bind(("127.0.0.1",0))
        sock.listen(16)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0))
            audio_port = probe.getsockname()[1]

        def frame(kind, data):
            return bytes([kind]) + struct.pack(">H",len(data)) + data

        try:
            app = build_private_multiplex_app(runtime)
            # Neither forwarded headers nor a plaintext scope bypass the gate.
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,
                client=("192.0.2.10",1234)),base_url="https://127.0.0.1") as http:
                assert (await http.get("/healthz",headers={"X-Forwarded-For":"127.0.0.1"})).status_code == 403
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                    base_url="http://127.0.0.1") as http:
                assert (await http.get("/healthz")).status_code == 403
            server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",
                port=sock.getsockname()[1],ssl_certfile=os.environ["ARC_MEDIA_WSS_CERT"],
                ssl_keyfile=os.environ["ARC_MEDIA_WSS_KEY"],lifespan="on",
                proxy_headers=False,access_log=False,log_level="error",ws="websockets",
                ws_max_size=4132,ws_max_queue=8,ws_per_message_deflate=False))
            server_task = asyncio.create_task(server.serve(sockets=[sock]))
            await wait_until(lambda: server.started and runtime.ready)
            handles = [runtime.handle_for(host) for host in (first,second)]
            assert all(handles)
            async def client_role(fence):
                return "client"
            for handle in handles:
                token = await runtime.issue(handle, authorize=client_role)
                assert token
                peer = Peer(runtime, token)
                peers.append(peer)
                assert (await peer.connect())["type"] == "websocket.send"
            plan = parse_plan(json.dumps({
                "url":"wss://127.0.0.1:%d/media/multiplex" % sock.getsockname()[1],
                "ca_file":os.environ["ARC_REDIS_SSL_ROOT_CERT"],"audio_port":audio_port,
                "bundle_token":None,"members":None,
                "discovery":{"business_id":first.observation.business_id,"pbx_id":1}
            }).encode("ascii"))
            listener_ready = asyncio.Event()
            with patch.dict(os.environ, {"HESABIX_CONNECTOR_TOKEN":secret}):
                async with httpx.AsyncClient(verify=__import__("ssl").create_default_context(
                        cafile=os.environ["ARC_REDIS_SSL_ROOT_CERT"]),
                        base_url="https://127.0.0.1:%d" % sock.getsockname()[1],trust_env=False) as http:
                    for scope,credential in (({"business_id":first.observation.business_id,"pbx_id":2},secret),
                            ({"business_id":first.observation.business_id,"pbx_id":1},"hsx_tel_wrong")):
                        response = await http.post("/media/session-discovery",json=scope,
                            headers={"Authorization":"Bearer "+credential})
                        assert response.status_code == 403
                discovery_plan = plan
                plan = await resolve_discovery(plan,discover_members)
                assert {g.session_id for g in plan.members} == {h.fence.session_id for h in handles}
                # Discovery order is canonical UUID order, not host registration.
                peers = [peers[next(i for i,h in enumerate(handles) if h.fence.session_id==g.session_id)]
                         for g in plan.members]
                # Shorten local grants only: server-issued fences remain real.
                initial_deadline = time.monotonic()+8
                plan = replace(plan,members=tuple(replace(g,expires_at=min(g.expires_at,initial_deadline))
                                                   for g in plan.members))
                renewal_requests = []
                async def renew(p,tunnel_id,member,action):
                    result = await acquire_update(p,tunnel_id,member,action)
                    if action == "renew":
                        renewal_requests.append((member.session_id,tunnel_id))
                    return result
                discovered_third = asyncio.Event()
                async def poll(p):
                    result = await discover_members(p)
                    if any(m["session_id"]==third.observation.session_id for m in result):
                        discovered_third.set()
                    return result
                connector_task = asyncio.create_task(run_bundle(plan,
                    listener_ready=listener_ready,acquire_ticket=acquire_ticket,
                    independent=True,acquire_update=renew,discovery_plan=discovery_plan,discover=poll))
                await asyncio.wait_for(listener_ready.wait(),3)
                for grant in plan.members:
                    reader, writer = await asyncio.open_connection("127.0.0.1",audio_port)
                    audio.append((reader,writer))
                    writer.write(frame(1,uuid.UUID(grant.audio_uuid).bytes))
                    await writer.drain()

                # Media transmission itself proves the real HTTPS issuer,
                # consumed Redis ticket and actual WSS route worked.
                for i,(reader,writer) in enumerate(audio):
                    pcm = bytes([i+1,0])*160
                    async def send_audio():
                        while True:
                            writer.write(frame(16,pcm))
                            await writer.drain()
                            await asyncio.sleep(0.03)
                    sender = asyncio.create_task(send_audio())
                    try:
                        message = await peers[i].receive()
                        assert message["bytes"] == pcm
                    finally:
                        sender.cancel()
                        await asyncio.gather(sender,return_exceptions=True)
                    reply = bytes([i+10,0])*160
                    await peers[i].incoming.put({"type":"websocket.receive","bytes":reply})
                    assert await asyncio.wait_for(reader.readexactly(3+len(reply)),3) == frame(16,reply)
                    assert not peers[1-i].outgoing.qsize() or i == 1
                # Both sockets must survive their initial local deadline, with
                # confirmed renewal on the same WSS generation.
                await asyncio.sleep(max(0,initial_deadline-time.monotonic())+0.2)
                assert not connector_task.done()
                assert {sid for sid,_ in renewal_requests} == {g.session_id for g in plan.members}
                assert len({tid for _,tid in renewal_requests}) == 1
                assert len(runtime._tunnels) == 1
                for i,(reader,writer) in enumerate(audio):
                    while not peers[i].outgoing.empty():
                        peers[i].outgoing.get_nowait()
                    pcm = bytes([i+20,0])*160
                    writer.write(frame(16,pcm))
                    await writer.drain()
                    assert (await peers[i].receive())["bytes"] == pcm
                    await peers[i].incoming.put({"type":"websocket.receive","bytes":pcm})
                    assert await asyncio.wait_for(reader.readexactly(3+len(pcm)),3)==frame(16,pcm)
                # A newly trusted host joins after WSS startup, not in the first bundle.
                tid = next(iter(runtime._tunnels))
                third_handle = await runtime.register_host(third)
                assert third_handle
                token = await runtime.issue(third_handle,authorize=client_role)
                third_peer = Peer(runtime,token)
                peers.append(third_peer)
                assert (await third_peer.connect())["type"]=="websocket.send"
                await asyncio.wait_for(discovered_third.wait(),5)
                await asyncio.sleep(0.1)
                new_reader,new_writer = await asyncio.open_connection("127.0.0.1",audio_port)
                audio.append((new_reader,new_writer))
                new_writer.write(frame(1,uuid.UUID(third.observation.audio_uuid).bytes))
                await new_writer.drain()
                await wait_until(lambda: tid in runtime._tunnels and
                    third_handle.fence.session_id in runtime._tunnels[tid][1])
                pcm = b"\x37\x00"*160
                new_writer.write(frame(16,pcm))
                await new_writer.drain()
                assert (await third_peer.receive())["bytes"]==pcm
                await third_peer.incoming.put({"type":"websocket.receive","bytes":pcm})
                assert await asyncio.wait_for(new_reader.readexactly(3+len(pcm)),3)==frame(16,pcm)
                assert list(runtime._tunnels)==[tid]
                # Remove the newly added socket; original sessions stay active.
                new_writer.close()
                await new_writer.wait_closed()
                await wait_until(lambda: tid in runtime._tunnels and
                    third_handle.fence.session_id not in runtime._tunnels[tid][1])
                audio[0][1].close()
                await audio[0][1].wait_closed()
                await asyncio.sleep(0.25)
                assert not connector_task.done()
                # The surviving physical socket still carries both directions.
                reader, writer = audio[1]
                # Drain any residual media from the earlier synthetic burst.
                while not peers[1].outgoing.empty():
                    peers[1].outgoing.get_nowait()
                pcm = b"\x45\x00"*160
                writer.write(frame(16,pcm))
                await writer.drain()
                assert (await peers[1].receive())["bytes"] == pcm
                reply = b"\x46\x00"*160
                await peers[1].incoming.put({"type":"websocket.receive","bytes":reply})
                assert await asyncio.wait_for(reader.readexactly(3+len(reply)),3) == frame(16,reply)
                # Media for the detached session must not interrupt the survivor.
                await peers[0].incoming.put({"type":"websocket.receive","bytes":b"\x09\x00"})
                await asyncio.sleep(0.1)
                assert not connector_task.done()
                # A remote revoke closes the remaining physical socket.
                survivor = next(h for h in handles if h.fence.session_id == plan.members[1].session_id)
                host = next(h for h in (first,second) if h.observation.session_id == survivor.fence.session_id)
                await host.coordinator.end(survivor)
                assert await asyncio.wait_for(reader.read(),5) == b""
                await asyncio.wait_for(connector_task,5)
            await runtime.close()
            assert not runtime.ready and not runtime.supervisor.gateway._bindings
        finally:
            for _,writer in audio:
                writer.close()
                await asyncio.gather(writer.wait_closed(),return_exceptions=True)
            if connector_task:
                connector_task.cancel()
                await asyncio.gather(connector_task,return_exceptions=True)
            for peer in peers:
                await peer.dispose()
            if server:
                server.should_exit = True
            if server_task:
                await asyncio.wait_for(server_task,5)
            await runtime.close()
            sock.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_private_update_issuer_exact_tunnel_and_action():
    import json
    import httpx
    from dataclasses import replace
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_private_app import build_private_multiplex_app

    class Tunnel(Peer):
        def __init__(self,runtime,token):
            self.incoming,self.outgoing = asyncio.Queue(),asyncio.Queue()
            self.incoming.put_nowait({"type":"websocket.connect"})
            ws = WebSocket({"type":"websocket","path":"/media/multiplex","headers":[]},
                           self.incoming.get,self.outgoing.put)
            self.task = asyncio.create_task(runtime.serve_multiplex(ws))
            self.token = token
        async def control(self,action,token):
            await self.incoming.put({"type":"websocket.receive","text":
                json.dumps({"type":"session."+action,"ticket":token})})
            return json.loads((await self.receive())["text"])

    async def scenario():
        redis = await ready_client()
        store,hub,listener = TunnelSessionStore(redis),Hub(),Listener()
        first,second,other = Host(hub,store),Host(hub,store),Host(hub,store)
        second.observation = replace(second.observation,business_id=first.observation.business_id)
        secret = "hsx_tel_private_update_ci"
        for host in (first,second,other):
            host.connector = SimpleNamespace(token_hash=hash_api_key(secret))
            host.validate = host.coordinator.validate
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[first,second,other],listener_connection=listener)
        tunnels = []
        try:
            await runtime.start()
            a,b,c = [runtime.handle_for(h) for h in (first,second,other)]
            async def connect():
                token = await store.issue_bundle([a.fence])
                tunnel = Tunnel(runtime,token)
                tunnels.append(tunnel)
                ready = json.loads((await tunnel.connect())["text"])
                assert ready["protocol"]=="arc-media-multiplex-v3"
                return tunnel,ready["tunnel_id"]
            tunnel,tid = await connect()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(
                    app=build_private_multiplex_app(runtime)),base_url="https://127.0.0.1") as client:
                async def request(h,action="add",identity=tid,credential=secret):
                    return await client.post("/media/update-ticket",json={
                        "tunnel_id":identity,"action":action,"session_id":h.fence.session_id,
                        "generation":h.fence.bridge_id,"audio_uuid":h.observation.audio_uuid},
                        headers={"Authorization":"Bearer "+credential})
                assert (await request(b,credential="hsx_tel_wrong")).status_code==403
                assert (await request(c)).status_code==403
                assert (await request(b,identity=str(uuid.uuid4()))).status_code==403
                assert (await request(a)).status_code==403
                assert (await request(b,action="renew")).status_code==403
                response = await request(b)
                assert response.status_code==200 and response.headers["cache-control"]=="no-store"
                token = response.json()["ticket"]
                assert 1000<=response.json()["ttl_ms"]<=15000
                assert (await tunnel.control("add",token))["type"]=="session.added"
                assert (await tunnel.control("add",token))["type"]=="session.denied"
                renew = await request(a,action="renew")
                assert renew.status_code==200
                # A ticket for renew must not be consumed as add.
                assert (await tunnel.control("add",renew.json()["ticket"]))["type"]=="session.denied"
                stale = (await request(a,action="renew")).json()["ticket"]
                await tunnel.incoming.put({"type":"websocket.disconnect","code":1000})
                await asyncio.wait_for(tunnel.task,3)
                replacement,newid = await connect()
                assert newid!=tid
                assert (await request(b)).status_code==403
                assert (await replacement.control("renew",stale))["type"]=="session.denied"
                fresh = await request(b,identity=newid)
                assert fresh.status_code==200
                assert (await replacement.control("add",fresh.json()["ticket"]))["type"]=="session.added"
        finally:
            for tunnel in tunnels:
                await tunnel.dispose()
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_private_ami_observer_exact_originate_hangup_and_disconnect():
    from dataclasses import replace
    from app.services.telephony.gateway_ami_observer import (
        AmiLifecycleObserver, PreparedBridge, run_ami_observer)

    class CaptureHub(Hub):
        def __init__(self):
            self.captures = {}
        def active_bridge_capture_is_current(self,capture):
            return self.captures.get(capture[0].session_id) is capture

    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),CaptureHub(),Listener()
        initial,first,second = Host(hub,store),Host(hub,store),Host(hub,store)
        for host in (first,second):
            host.observation = replace(host.observation,business_id=initial.observation.business_id)
            host.capture = (host.observation,object(),object(),object())
            hub.captures[host.observation.session_id] = host.capture
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[initial],listener_connection=listener)
        observer = AmiLifecycleObserver(runtime,business_id=initial.observation.business_id,pbx_id=1)
        connected = asyncio.Future()
        disconnected = asyncio.Event()
        async def fake_ami(reader,writer):
            try:
                writer.write(b"Asterisk Call Manager/9.0.0\r\n")
                await writer.drain()
                login = (await reader.readuntil(b"\r\n\r\n")).decode()
                fields = dict(line.split(": ",1) for line in login.strip().split("\r\n"))
                assert fields["Action"]=="Login" and fields["Username"]=="ci-read-only"
                assert fields["Secret"]=="disposable-ci-only"
                writer.write(("Response: Success\r\nActionID: "+fields["ActionID"]+
                    "\r\nMessage: Authentication accepted\r\n\r\n").encode())
                await writer.drain()
                connected.set_result(writer)
                assert await reader.read()==b""
            finally:
                writer.close()
                await writer.wait_closed()
                disconnected.set()

        task = server = None
        try:
            await runtime.start()
            assert observer.prepare(PreparedBridge(first,"action-1","uid-1"))
            assert observer.prepare(PreparedBridge(second,"action-2","uid-2"))
            assert not observer.prepare(PreparedBridge(first,"action-1","uid-3"))
            server = await asyncio.start_server(fake_ami,"127.0.0.1",0)
            task = asyncio.create_task(run_ami_observer(observer,
                port=server.sockets[0].getsockname()[1],username="ci-read-only",
                secret="disposable-ci-only"))
            writer = await asyncio.wait_for(connected,3)
            async def send(**fields):
                writer.write(("".join(k+": "+v+"\r\n" for k,v in fields.items())+"\r\n").encode())
                await writer.drain()
            await send(Event="OriginateResponse",Response="Success",ActionID="action-1",Uniqueid="wrong")
            await send(Event="BridgeEnter",Uniqueid="uid-1",Linkedid="uid-1")
            await asyncio.sleep(0.05)
            assert runtime.handle_for(first) is None
            await send(Event="OriginateResponse",Response="Success",ActionID="action-1",Uniqueid="uid-1")
            await wait_until(lambda: runtime.handle_for(first) is not None)
            handle1 = runtime.handle_for(first)
            await send(Event="OriginateResponse",Response="Success",ActionID="action-2",Uniqueid="uid-2")
            await wait_until(lambda: runtime.handle_for(second) is not None)
            handle2 = runtime.handle_for(second)
            assert runtime.health()["active_bridges"]==3
            await send(Event="Hangup",Uniqueid="other",Linkedid="uid-1")
            await asyncio.sleep(0.05)
            assert runtime.handle_for(first) is handle1
            await send(Event="Hangup",Uniqueid="uid-1")
            await wait_until(lambda: runtime.handle_for(first) is None)
            assert runtime.handle_for(second) is handle2
            await send(Event="OriginateResponse",Response="Success",ActionID="action-1",Uniqueid="uid-1")
            await asyncio.sleep(0.05)
            assert runtime.handle_for(first) is None
            writer.close()
            await writer.wait_closed()
            await asyncio.wait_for(task,3)
            assert runtime.handle_for(second) is None
            assert runtime.handle_for(initial) is not None and runtime.ready
            await asyncio.wait_for(disconnected.wait(),3)
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
            if server:
                server.close()
                await server.wait_closed()
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_dispatch_evidence_socketpair_enrolls_only_exact_trusted_capture():
    import json
    from dataclasses import replace
    from app.services.telephony.gateway_ami_observer import AmiLifecycleObserver,run_dispatch_evidence

    class CaptureHub(Hub):
        def __init__(self):
            self.captures = {}
        def active_bridge_capture_is_current(self,capture):
            return self.captures.get(capture[0].session_id) is capture

    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),CaptureHub(),Listener()
        initial,first,second = Host(hub,store),Host(hub,store),Host(hub,store)
        for host in (first,second):
            host.observation = replace(host.observation,business_id=initial.observation.business_id)
            host.capture = (host.observation,object(),object(),object())
            hub.captures[host.observation.session_id] = host.capture
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[initial],listener_connection=listener)
        observer = AmiLifecycleObserver(runtime,business_id=initial.observation.business_id,pbx_id=1)
        local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        task = None
        def body(host,aid,uid):
            obs = host.observation
            return {"type":"confirmed","business_id":obs.business_id,"pbx_id":obs.pbx_id,
                "command_id":"ci-command","action_id":aid,"unique_id":uid,
                "session_id":obs.session_id,"audio_uuid":obs.audio_uuid,"call_id":obs.call_id}
        def resolve(data):
            return next((h for h in (first,second) if h.observation.session_id==data["session_id"]),None)
        def send(data):
            peer.send(json.dumps(data).encode("ascii"))
        try:
            await runtime.start()
            task = asyncio.create_task(run_dispatch_evidence(observer,local,resolve))
            a,b = body(first,"arc-a","uid-a"),body(second,"arc-b","uid-b")
            send(dict(a,audio_uuid=str(uuid.uuid4())))
            await asyncio.sleep(0.05)
            assert runtime.handle_for(first) is None
            send(a)
            send(b)
            await wait_until(lambda: runtime.handle_for(first) and runtime.handle_for(second))
            h2 = runtime.handle_for(second)
            send(dict(a,type="ended",unique_id="wrong"))
            await asyncio.sleep(0.05)
            assert runtime.handle_for(first)
            send(dict(a,type="ended"))
            await wait_until(lambda: runtime.handle_for(first) is None)
            send(a)
            await asyncio.sleep(0.05)
            assert runtime.handle_for(first) is None and runtime.handle_for(second) is h2
            peer.close()
            await asyncio.wait_for(task,3)
            assert runtime.handle_for(second) is None
            assert runtime.handle_for(initial) and runtime.ready
        finally:
            peer.close()
            if task:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
            else:
                local.close()
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_trusted_private_launcher_empty_runtime_child_evidence_and_shutdown():
    import json
    import sys
    from dataclasses import replace
    from pathlib import Path
    import tempfile
    import httpx
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_private_launcher import run_private_launcher

    class CaptureHub(Hub):
        def active_bridge_capture_is_current(self,capture):
            return True

    async def scenario():
        redis = await ready_client()
        store,hub,listener = TunnelSessionStore(redis),CaptureHub(),Listener()
        host = Host(hub,store)
        host.capture = (host.observation,object(),object(),object())
        obs = host.observation
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True)
        stop,ready = asyncio.Event(),asyncio.Queue()
        task = None
        with tempfile.TemporaryDirectory() as directory:
            entry = Path(directory)/"child.py"
            pidfile = Path(directory)/"pid"
            evidence = {"type":"confirmed","business_id":obs.business_id,"pbx_id":obs.pbx_id,
                "command_id":"ci-launcher","action_id":"arc-ci","unique_id":"ci-1",
                "session_id":obs.session_id,"audio_uuid":obs.audio_uuid,"call_id":obs.call_id}
            entry.write_text("import os,socket,time\nfrom pathlib import Path\n"
                "assert 'CI_PARENT_ONLY' not in os.environ\n"
                "Path("+repr(str(pidfile))+").write_text(str(os.getpid()))\n"
                "s=socket.socket(fileno=int(os.environ['ARC_AMI_EVIDENCE_FD']))\n"
                "s.send("+repr(json.dumps(evidence).encode("ascii"))+")\n"
                "while True: time.sleep(.1)\n")
            def resolve(data):
                assert runtime.ready
                return host if data==evidence else None
            try:
                task = asyncio.create_task(run_private_launcher(runtime,
                    business_id=obs.business_id,pbx_id=obs.pbx_id,resolve_host=resolve,
                    connector_entry=str(entry),connector_env={
                        "HESABIX_BUSINESS_ID":str(obs.business_id),"HESABIX_PBX_ID":str(obs.pbx_id)},
                    cert_file=os.environ["ARC_MEDIA_WSS_CERT"],key_file=os.environ["ARC_MEDIA_WSS_KEY"],
                    port=0,stop=stop,on_ready=ready.put_nowait))
                port = await asyncio.wait_for(ready.get(),5)
                await wait_until(lambda: runtime.handle_for(host) is not None)
                import ssl
                async with httpx.AsyncClient(verify=ssl.create_default_context(
                        cafile=os.environ["ARC_REDIS_SSL_ROOT_CERT"]),trust_env=False) as client:
                    response = await client.get("https://127.0.0.1:%d/healthz"%port)
                    assert response.status_code==200 and response.json()["active_bridges"]==1
                pid = int(pidfile.read_text())
                stop.set()
                assert await asyncio.wait_for(task,10) is True
                assert not runtime.ready and runtime.handle_for(host) is None
                assert listener.closed and not runtime.supervisor.gateway._bindings
                with pytest.raises(ProcessLookupError):
                    os.kill(pid,0)
            finally:
                stop.set()
                if task:
                    await asyncio.gather(task,return_exceptions=True)
                await runtime.close()
                await redis.aclose()
    from unittest.mock import patch
    with patch.dict(os.environ,{"CI_PARENT_ONLY":"not-for-child"}):
        asyncio.run(scenario())


def test_unified_audio_uses_single_command_socket_and_no_legacy_pcm():
    import json
    import math
    import time
    import resource
    import struct
    import sys
    from pathlib import Path
    from unittest.mock import patch
    import threading
    import uvicorn
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_private_app import build_private_multiplex_app
    from app.services.telephony.media_hub import TelephonyMediaHub,SoftphoneClientLink
    connector = Path(__file__).resolve().parents[2]/"extraScripts/HesabixTelephonyConnector/app"
    sys.path.insert(0,str(connector))
    try:
        from media_unified_runtime import UnifiedAudioRuntime
    finally:
        sys.path.remove(str(connector))

    async def scenario():
        redis = await ready_client()
        store,hub,listener = TunnelSessionStore(redis),TelephonyMediaHub(),Listener()
        host = Host(hub,store)
        obs = host.observation
        class LegacySocket:
            def __init__(self):
                self.frames = asyncio.Queue()
            async def send_json(self,payload):
                pass
            async def send_bytes(self,payload):
                self.frames.put_nowait(payload)
            async def close(self,**kwargs):
                pass
        client_socket,tunnel_socket = LegacySocket(),LegacySocket()
        await hub.register_tunnel(business_id=obs.business_id,pbx_id=obs.pbx_id,websocket=tunnel_socket)
        link = SoftphoneClientLink(obs.session_id,obs.business_id,obs.pbx_id,obs.user_id,"100",client_socket)
        await hub.register_client(link)
        assert await hub.ensure_bridge_active(session_id=obs.session_id,call_id=obs.call_id,
            bridge_id=obs.bridge_id,audiosocket_uuid=obs.audio_uuid)
        host.capture = hub.capture_active_bridge(obs.session_id)
        assert host.capture
        secret = "hsx_tel_unified_ci"
        duration = int(os.getenv("ARC_MEDIA_SOAK_SECONDS","35"))
        assert 35<=duration<=300, "Soak duration outside disposable CI budget"
        host.connector = SimpleNamespace(token_hash=hash_api_key(secret))
        host.validate = host.coordinator.validate
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True,
            distributed_client_scope=(obs.business_id,obs.pbx_id))
        tls = socket.socket()
        tls.bind(("127.0.0.1",0))
        tls.listen(16)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0))
            audio_port = probe.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(build_private_multiplex_app(runtime),
            host="127.0.0.1",port=tls.getsockname()[1],ssl_certfile=os.environ["ARC_MEDIA_WSS_CERT"],
            ssl_keyfile=os.environ["ARC_MEDIA_WSS_KEY"],proxy_headers=False,lifespan="on",
            access_log=False,log_level="error",ws="websockets",ws_max_size=4132))
        server_task = asyncio.create_task(server.serve(sockets=[tls]))
        unified = peer = writer = None
        connected = threading.Event()
        detached = threading.Event()
        obs = host.observation
        def frame(kind,data):
            return bytes([kind])+struct.pack(">H",len(data))+data
        try:
            await wait_until(lambda: server.started and runtime.ready)
            with patch.dict(os.environ,{"HESABIX_CONNECTOR_TOKEN":secret}):
                unified = UnifiedAudioRuntime(
                    url="wss://127.0.0.1:%d/media/multiplex"%tls.getsockname()[1],
                    ca_file=os.environ["ARC_REDIS_SSL_ROOT_CERT"],port=audio_port,
                    business_id=obs.business_id,pbx_id=obs.pbx_id,
                    on_connect=lambda _:connected.set(),on_hangup=lambda _:detached.set())
                await asyncio.to_thread(unified.start)
                assert unified.reserve(obs.session_id,obs.audio_uuid)
                reader,writer = await asyncio.open_connection("127.0.0.1",audio_port)
                writer.write(frame(1,uuid.UUID(obs.audio_uuid).bytes))
                await writer.drain()
                assert await asyncio.to_thread(connected.wait,2)
                assert runtime.health()["active_bridges"]==0
                assert not unified.send_pcm(obs.audio_uuid,b"\x01\x00")
                with pytest.raises(asyncio.TimeoutError):
                    await asyncio.wait_for(reader.read(1),0.1)
                # Trusted dispatcher evidence can now enroll the host. No
                # second AudioSocket connection is created or accepted.
                handle = await runtime.register_host(host)
                assert handle
                await wait_until(lambda: bool(runtime._tunnels)
                    and obs.session_id in runtime.client_router._bindings)
                # Control tunnel is incapable of injecting or receiving PCM.
                await hub.forward_media_tunnel_to_client(obs.session_id,b"\x01\x00")
                assert client_socket.frames.empty()
                await hub.forward_media_client_to_tunnel(obs.session_id,b"\x01\x00",expected_socket=object())
                assert tunnel_socket.frames.empty()
                with pytest.raises(asyncio.TimeoutError):
                    await asyncio.wait_for(reader.read(1),0.1)
                # A paced real-time soak on one unchanged TCP AudioSocket and
                # one WSS tunnel. Allow bounded loss at renewal boundaries;
                # duplicates, foreign frames and reordering are hard failures.
                tunnel_id = next(iter(runtime._tunnels))
                binding,active,_ = runtime._tunnels[tunnel_id]
                initial_grant = active[obs.session_id]
                initial_client = runtime.client_router._bindings[obs.session_id][2]
                initial_audio = unified._bridge.server.connection_identity(obs.audio_uuid)
                initial_tasks = len(asyncio.all_tasks())
                rss_start = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                started = time.monotonic()
                offered = [{},{}]
                received = [{},{}]
                renewals = 0
                last_grant = initial_grant
                stop = asyncio.Event()
                maximum_queue = 0
                renewal_times = []
                def payload(direction,seq):
                    return struct.pack("!II",direction,seq)+bytes(312)
                async def source(direction):
                    count = duration*10
                    for seq in range(count):
                        await asyncio.sleep(max(0,started+seq/10-time.monotonic()))
                        offered[direction][seq] = time.monotonic()
                        pcm = payload(direction,seq)
                        if direction==0:
                            writer.write(frame(16,pcm))
                            await writer.drain()
                        else:
                            await hub.forward_media_client_to_tunnel(obs.session_id,pcm,
                                expected_socket=client_socket)
                async def consume(direction):
                    while not stop.is_set():
                        if direction==0:
                            # Single queue consumer, bounded lifetime by task cancellation.
                            raw = await client_socket.frames.get()
                            kind,sid,pcm = hub.unpack_pcm_frame(raw)
                            assert (kind,sid)==(2,obs.session_id)
                        else:
                            header = await reader.readexactly(3)
                            assert header==bytes([16])+struct.pack(">H",320)
                            pcm = await reader.readexactly(320)
                        actual,seq = struct.unpack("!II",pcm[:8])
                        assert actual==direction and pcm==payload(direction,seq)
                        assert seq in offered[direction] and seq not in received[direction]
                        if received[direction]:
                            assert seq>next(reversed(received[direction]))
                        received[direction][seq] = (time.monotonic()-offered[direction][seq])*1000
                async def monitor():
                    nonlocal renewals,last_grant,maximum_queue
                    while not stop.is_set():
                        assert runtime.ready and not unified.failed
                        assert runtime.handle_for(host) is handle
                        assert runtime.client_router._bindings[obs.session_id][2] is initial_client
                        assert set(runtime._tunnels)=={tunnel_id}
                        assert runtime._tunnels[tunnel_id][0] is binding
                        assert unified._bridge.server.connection_identity(obs.audio_uuid) is initial_audio
                        assert len(runtime.supervisor.gateway._bindings)==2
                        assert len(runtime.client_router._bindings)==1
                        current = active[obs.session_id]
                        if current is not last_grant:
                            assert current.expires_at>last_grant.expires_at
                            assert current.fence_value==last_grant.fence_value
                            renewals += 1
                            renewal_times.append(time.monotonic()-started)
                            last_grant = current
                        maximum_queue = max(maximum_queue,len(runtime.supervisor._queue))
                        assert maximum_queue<=runtime.supervisor.queue_limit
                        assert tunnel_socket.frames.empty()
                        await hub.touch_tunnel(obs.pbx_id)
                        await asyncio.sleep(.1)
                readers = [asyncio.create_task(consume(i)) for i in range(2)]
                senders = [asyncio.create_task(source(i)) for i in range(2)]
                watching = asyncio.create_task(monitor())
                try:
                    # Propagate reader/monitor failure immediately rather than
                    # waiting the full soak duration after loss of authority.
                    sending = asyncio.gather(*senders)
                    done,_ = await asyncio.wait({sending,watching,*readers},
                        timeout=duration+5,return_when=asyncio.FIRST_COMPLETED)
                    assert done, "Soak timed out"
                    for task in done:
                        await task
                    assert sending in done and watching not in done and not any(t in done for t in readers)
                    await asyncio.sleep(.4)
                    for task in (watching,*readers):
                        if task.done():
                            await task
                            raise AssertionError("Soak worker stopped prematurely")
                finally:
                    stop.set()
                    for task in (*senders,*readers,watching):
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*senders,*readers,watching,return_exceptions=True)
                    await asyncio.gather(sending,return_exceptions=True)
                metrics = []
                windows = []
                for i in range(2):
                    values = sorted(received[i].values())
                    count = duration*10
                    assert len(offered[i])==count
                    metrics.append({"direction":"pbx_to_client" if i==0 else "client_to_pbx",
                        "offered":count,"delivered":len(values),
                        "loss_pct":round(100*(count-len(values))/count,3),
                        "p95_ms":round(values[math.ceil(.95*len(values))-1],3) if values else None,
                        "max_ms":round(values[-1],3) if values else None})
                    # Aggregate success cannot conceal a localized outage.
                    # Each 30-second interval must independently meet the
                    # delivery and latency targets, including the final tail.
                    for offset in range(0,duration,30):
                        lo,hi = offset*10,min(offset+30,duration)*10
                        samples = sorted(received[i][seq] for seq in range(lo,hi)
                                         if seq in received[i])
                        windows.append({"direction":metrics[-1]["direction"],
                            "start_s":offset,"end_s":min(offset+30,duration),
                            "offered":hi-lo,"delivered":len(samples),
                            "p95_ms":round(samples[math.ceil(.95*len(samples))-1],3) if samples else None})
                intervals = [later-earlier for earlier,later in zip(
                    [0.0]+renewal_times,renewal_times+[time.monotonic()-started])]
                print("ARC_MEDIA_SOAK "+json.dumps({
                    "duration_seconds":round(time.monotonic()-started,2),
                    "renewals":renewals,"streams":metrics,"max_gateway_queue":maximum_queue,
                    "max_renewal_gap_seconds":round(max(intervals),3),
                    "peak_rss_delta_kib":max(0,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss-rss_start),
                    "async_tasks_before":initial_tasks,"async_tasks_after":len(asyncio.all_tasks()),
                    "production_capacity_verified":False}),flush=True)
                print("ARC_MEDIA_SOAK_WINDOWS "+json.dumps(windows),flush=True)
                assert renewals>=max(2,duration//15-1), "Insufficient confirmed renewals"
                # No original 15-second grant may carry the entire interval
                # without renewal; a small sampling tolerance is allowed.
                assert max(intervals)<=16.0
                assert all(w["delivered"]>=.95*w["offered"] for w in windows),windows
                assert all(w["p95_ms"] is not None and w["p95_ms"]<=500 for w in windows),windows
                assert all(m["delivered"]>=.95*m["offered"] for m in metrics)
                assert all(m["p95_ms"]<=500 for m in metrics)
                assert len(asyncio.all_tasks())<=initial_tasks+4
                assert not unified.send_pcm(obs.audio_uuid,b"\x32\x00")
                reply = b"\x32\x00"*160
                unified.hangup(obs.audio_uuid)
                assert await asyncio.wait_for(reader.read(),3)==b""
                assert await asyncio.to_thread(detached.wait,2)
                assert not unified.reserve(obs.session_id,obs.audio_uuid)
                await host.coordinator.end(handle)
                await wait_until(lambda: obs.session_id not in runtime.client_router._bindings)
                await hub.forward_media_client_to_tunnel(obs.session_id,reply,expected_socket=client_socket)
                assert tunnel_socket.frames.empty()
                await asyncio.to_thread(unified.stop)
                await wait_until(lambda: not runtime._tunnels)
                assert not unified.has_connection(obs.audio_uuid)
                assert not unified._thread.is_alive()
                assert not runtime.client_router._bindings
                assert not runtime.supervisor.gateway._bindings
                assert await redis.get(handle.fence.key) is None
                assert tunnel_socket.frames.empty()
        finally:
            if writer:
                writer.close()
                await asyncio.gather(writer.wait_closed(),return_exceptions=True)
            if unified:
                await asyncio.to_thread(unified.stop)
            if peer:
                await peer.dispose()
            server.should_exit = True
            await asyncio.wait_for(server_task,5)
            await runtime.close()
            tls.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_client_lease_recovery_is_independent_bounded_and_freshly_authorized():
    from dataclasses import replace
    from app.services.telephony.media_hub import TelephonyMediaHub,SoftphoneClientLink
    from app.services.telephony.distributed_ownership import ownership_key

    class LocalSocket:
        def __init__(self):
            self.frames = asyncio.Queue()
        async def send_json(self,payload):
            pass
        async def send_bytes(self,payload):
            self.frames.put_nowait(payload)
        async def close(self,**kwargs):
            pass

    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),TelephonyMediaHub(),Listener()
        first,second = Host(hub,store),Host(hub,store)
        second.observation = replace(second.observation,business_id=first.observation.business_id)
        scope = (first.observation.business_id,first.observation.pbx_id)
        await hub.register_tunnel(business_id=scope[0],pbx_id=scope[1],websocket=LocalSocket())
        for host in (first,second):
            o = host.observation
            link = SoftphoneClientLink(o.session_id,o.business_id,o.pbx_id,o.user_id,"100",LocalSocket())
            await hub.register_client(link)
            assert await hub.ensure_bridge_active(session_id=o.session_id,bridge_id=o.bridge_id,
                audiosocket_uuid=o.audio_uuid,call_id=o.call_id)
            host.capture = hub.capture_active_bridge(o.session_id)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[first,second],listener_connection=listener,
            distributed_client_scope=scope)
        sid1,sid2 = first.observation.session_id,second.observation.session_id
        key1 = ownership_key(*scope,"client",sid1)
        # A real Redis SET NX conflict, never forcibly removed by the router.
        foreign = str(uuid.uuid4())+":"+uuid.uuid4().hex
        tunnel = None
        try:
            assert await redis.set(key1,foreign,nx=True,px=15000)
            await runtime.start()
            router = runtime.client_router
            h1,h2 = runtime.handle_for(first),runtime.handle_for(second)
            await wait_until(lambda: sid2 in router._bindings and router._attempts.get(h1.fence.value)==1)
            assert sid1 not in router._bindings
            old2 = router._bindings[sid2][2]
            existing = await redis.get(key1)
            assert existing in (foreign,foreign.encode())
            # Simulate release by the actual prior owner, not by recovery.
            from app.services.telephony.distributed_ownership import _RELEASE
            assert await redis.eval(_RELEASE,1,key1,foreign)==1
            await wait_until(lambda: sid1 in router._bindings)
            old1 = router._bindings[sid1][2]
            assert router._attempts[h1.fence.value]==2
            assert router._bindings[sid2][2] is old2
            assert old1.lease.owner!=foreign
            tunnel = await runtime.supervisor.bind(*scope,"tunnel",object())
            assert tunnel
            pcm = b"\x13\x00"*160
            async def exchange(host,handle):
                link = host.capture[1]
                await hub.forward_media_client_to_tunnel(link.session_id,pcm,expected_socket=link.websocket)
                for _ in range(100):
                    delivery = runtime.supervisor.take_for(tunnel)
                    if delivery is not None:
                        assert delivery.packet.session_id==link.session_id
                        assert delivery.packet.payload==pcm
                        break
                    await asyncio.sleep(.01)
                else:
                    raise AssertionError("Missing PCM")
                assert await runtime.supervisor.publish(tunnel,business_id=scope[0],pbx_id=scope[1],
                    session_id=link.session_id,direction="tunnel_to_client",kind="pcm",payload=pcm,
                    bridge_id=handle.fence.bridge_id,fence_value=handle.fence.value)
                assert await asyncio.wait_for(link.websocket.frames.get(),2)==hub.pack_pcm_frame(
                    link.session_id,pcm,direction_type=2)
            await exchange(first,h1)
            # Confirmed loss of a single opted-in client lease, not Redis I/O failure.
            assert await redis.eval(_RELEASE,1,key1,old1.lease.owner)==1
            assert await runtime.supervisor.gateway.renew_all()
            assert not runtime.supervisor.is_current(old1)
            await exchange(second,h2)
            await wait_until(lambda: sid1 in router._bindings and router._bindings[sid1][2] is not old1)
            new1 = router._bindings[sid1][2]
            assert new1.lease.owner!=old1.lease.owner
            assert router._attempts[h1.fence.value]==3
            assert router._bindings[sid2][2] is old2 and runtime.ready
            await exchange(first,h1)
            # Exhausted recovery budget plus revoked fence cannot rebind.
            await first.coordinator.end(h1)
            await wait_until(lambda: sid1 not in router._bindings)
            assert not await runtime.supervisor.gateway.renew(old1)
            assert router._attempts[h1.fence.value]==3
            await exchange(second,h2)
        finally:
            await runtime.close()
            await redis.eval("if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) end return 0",
                1,key1,foreign)
            await redis.aclose()
    asyncio.run(scenario())


def test_private_launcher_rejects_unscoped_registry_before_spawn():
    """Invalid scope/CA fails before opening sockets or importing real routes."""
    from app.services.telephony.gateway_private_launcher import run_private_launcher
    from app.services.telephony.gateway_credential_registry import CredentialHostRegistry
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from pathlib import Path

    async def scenario():
        redis = await ready_client()
        store,hub,listener = TunnelSessionStore(redis),Hub(),Listener()
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True)
        registry = CredentialHostRegistry(hub=hub,store=store,session_factory=lambda:None,
            business_id=1,pbx_id=2)
        try:
            with pytest.raises(ValueError,match="exact credential registry"):
                await run_private_launcher(runtime,business_id=1,pbx_id=2,
                    resolve_host=None,connector_entry=str(Path(__file__).resolve()),
                    connector_env={"HESABIX_BUSINESS_ID":"1","HESABIX_PBX_ID":"2"},
                    cert_file=os.environ["ARC_MEDIA_WSS_CERT"],key_file=os.environ["ARC_MEDIA_WSS_KEY"],
                    port=0,stop=asyncio.Event(),credential_registry=registry,
                    unified_ca_file=os.environ["ARC_REDIS_SSL_ROOT_CERT"])
            assert not runtime.ready and not registry._attached
        finally:
            registry.close()
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_opt_in_host_recycling_reclaims_workers_without_replaying_old_identity():
    from dataclasses import replace
    from app.services.telephony.gateway_grants import TunnelSessionStore
    class CaptureHub(Hub):
        def active_bridge_capture_is_current(self,capture):
            return True

    async def scenario():
        redis = await ready_client()
        store,hub,listener = TunnelSessionStore(redis),CaptureHub(),Listener()
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True,
            recycle_hosts=True)
        retired = []
        def new_host(obs=None):
            host = Host(hub,store)
            if obs is not None:
                host.observation = obs
            host.capture = (host.observation,object(),object(),object())
            return host
        try:
            await runtime.start()
            baseline = len(runtime._workers)
            for _ in range(8):
                host = new_host()
                handle = await runtime.register_host(host)
                assert handle and await redis.exists(handle.fence.key)
                assert len(runtime.hosts)==1
                assert len(runtime._workers)==baseline+1
                assert len(runtime.pump.wakeup.coordinators)==1
                await host.coordinator.end(handle)
                assert not await redis.exists(handle.fence.key)
                retired.append(host.observation)
                assert runtime.ready
            assert await runtime.register_host(new_host(retired[0])) is None
            assert await runtime.register_host(new_host(replace(retired[0],
                bridge_id=str(uuid.uuid4())))) is None
            assert await runtime.register_host(new_host(replace(retired[0],
                audio_uuid=str(uuid.uuid4())))) is None
            hosts = [new_host() for _ in range(4)]
            handles = [await runtime.register_host(h) for h in hosts]
            assert all(handles)
            assert await runtime.register_host(new_host()) is None
            assert len(runtime._workers)==baseline+4
            assert len(runtime.pump.wakeup.coordinators)==4
            await hosts[0].coordinator.end(handles[0])
            replacement = new_host()
            h5 = await runtime.register_host(replacement)
            assert h5 and runtime.ready
            assert len(runtime.hosts)==4
            assert len(runtime._workers)==baseline+4
            assert all(runtime.handle_for(h) is handle for h,handle in zip(hosts[1:],handles[1:]))
            assert runtime.health()["lifetime_admissions"]==13
            assert hosts[0].coordinator not in runtime.pump.wakeup.coordinators
            listener.signal()
            await asyncio.sleep(.1)
            assert runtime.ready
            await runtime.close()
            assert not any(await asyncio.gather(*(redis.exists(h.fence.key) for h in [*handles,h5])))
            assert listener.closed
        finally:
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_unified_turnover_keeps_listener_and_uses_fresh_tunnels():
    import struct
    import sys
    import uvicorn
    from dataclasses import replace
    from pathlib import Path
    from unittest.mock import patch
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_private_app import build_private_multiplex_app
    from app.services.telephony.media_hub import TelephonyMediaHub,SoftphoneClientLink
    connector = Path(__file__).resolve().parents[2]/"extraScripts/HesabixTelephonyConnector/app"
    sys.path.insert(0,str(connector))
    try:
        from media_unified_runtime import UnifiedAudioRuntime
    finally:
        sys.path.remove(str(connector))
    class Peer:
        def __init__(self):
            self.frames = asyncio.Queue()
        async def send_json(self,payload):
            pass
        async def send_bytes(self,payload):
            self.frames.put_nowait(payload)
        async def close(self,**kwargs):
            pass

    async def scenario():
        redis = await ready_client()
        store,hub,listener = TunnelSessionStore(redis),TelephonyMediaHub(),Listener()
        first = Host(hub,store)
        scope = (first.observation.business_id,first.observation.pbx_id)
        secret = "hsx_tel_turnover_ci"
        control = Peer()
        await hub.register_tunnel(business_id=scope[0],pbx_id=scope[1],websocket=control)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True,
            distributed_client_scope=scope,recycle_hosts=True)
        tls = socket.socket()
        tls.bind(("127.0.0.1",0))
        tls.listen(16)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0))
            port=probe.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(build_private_multiplex_app(runtime),
            host="127.0.0.1",port=tls.getsockname()[1],ssl_certfile=os.environ["ARC_MEDIA_WSS_CERT"],
            ssl_keyfile=os.environ["ARC_MEDIA_WSS_KEY"],proxy_headers=False,lifespan="on",
            access_log=False,log_level="error",ws="websockets",ws_max_size=4132))
        server_task=asyncio.create_task(server.serve(sockets=[tls]))
        unified=None
        writers=[]
        tunnel_ids=set()
        def frame(kind,data):
            return bytes([kind])+struct.pack(">H",len(data))+data
        try:
            await wait_until(lambda:server.started and runtime.ready)
            with patch.dict(os.environ,{"HESABIX_CONNECTOR_TOKEN":secret}):
                unified=UnifiedAudioRuntime(url="wss://127.0.0.1:%d/media/multiplex"%tls.getsockname()[1],
                    ca_file=os.environ["ARC_REDIS_SSL_ROOT_CERT"],port=port,business_id=scope[0],
                    pbx_id=scope[1],on_connect=lambda _:None,on_hangup=lambda _:None,allow_turnover=True)
                await asyncio.to_thread(unified.start)
                thread=unified._thread
                audio_server=unified._bridge.server
                for i in range(6):
                    host=Host(hub,store)
                    host.observation=replace(host.observation,business_id=scope[0],pbx_id=scope[1],call_id=100+i)
                    obs=host.observation
                    await hub.touch_tunnel(scope[1])
                    peer=Peer()
                    link=SoftphoneClientLink(obs.session_id,*scope,obs.user_id,"100",peer)
                    await hub.register_client(link)
                    assert await hub.ensure_bridge_active(session_id=obs.session_id,bridge_id=obs.bridge_id,
                        audiosocket_uuid=obs.audio_uuid,call_id=obs.call_id)
                    host.capture=hub.capture_active_bridge(obs.session_id)
                    host.connector=SimpleNamespace(token_hash=hash_api_key(secret))
                    host.validate=host.coordinator.validate
                    assert unified.reserve(obs.session_id,obs.audio_uuid)
                    reader,writer=await asyncio.open_connection("127.0.0.1",port)
                    writers.append(writer)
                    writer.write(frame(1,uuid.UUID(obs.audio_uuid).bytes))
                    await writer.drain()
                    await wait_until(lambda:unified.has_connection(obs.audio_uuid))
                    handle=await runtime.register_host(host)
                    assert handle
                    try:
                        await wait_until(lambda:len(runtime._tunnels)==1 and unified._bridge._transport is not None
                            and unified._bridge._transport.ready and obs.session_id in runtime.client_router._bindings)
                    except AssertionError:
                        pytest.fail("Turnover generation %d failed to join: runtime_ready=%s connector_failed=%s tunnel_count=%d client_bound=%s" %
                            (i+1,runtime.ready,unified.failed,len(runtime._tunnels),
                             obs.session_id in runtime.client_router._bindings))
                    tid=next(iter(runtime._tunnels))
                    assert tid not in tunnel_ids
                    tunnel_ids.add(tid)
                    pcm=struct.pack("<160h",*([100+i]*160))
                    writer.write(frame(16,pcm))
                    await writer.drain()
                    assert hub.unpack_pcm_frame(await asyncio.wait_for(peer.frames.get(),2))==(2,obs.session_id,pcm)
                    await hub.forward_media_client_to_tunnel(obs.session_id,pcm,expected_socket=peer)
                    assert await asyncio.wait_for(reader.readexactly(323),2)==frame(16,pcm)
                    await host.coordinator.end(handle)
                    await wait_until(lambda:unified._generations==i+1 and not runtime._tunnels
                        and obs.session_id not in runtime.client_router._bindings)
                    assert not unified.failed and thread.is_alive() and unified._bridge.server is audio_server
                    assert not unified.reserve(obs.session_id,obs.audio_uuid)
                    assert not await redis.exists(handle.fence.key)
                    writer.close()
                    await writer.wait_closed()
                    await hub.unregister_client(obs.session_id,websocket=peer)
                    assert runtime.ready and control.frames.empty()
                assert len(tunnel_ids)==6
                assert runtime.health()["lifetime_admissions"]==6
                print("ARC_TUNNEL_TURNOVER verified six generations on one physical listener",flush=True)
        finally:
            for writer in writers:
                writer.close()
            await asyncio.gather(*(w.wait_closed() for w in writers),return_exceptions=True)
            if unified:
                await asyncio.to_thread(unified.stop)
            server.should_exit=True
            await asyncio.wait_for(server_task,5)
            await runtime.close()
            tls.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_recycled_dispatcher_admits_sequential_hosts_and_consumes_replayed_evidence():
    import json
    from dataclasses import replace
    from app.services.telephony.gateway_ami_observer import AmiLifecycleObserver,run_dispatch_evidence
    from app.services.telephony.gateway_grants import TunnelSessionStore

    class CaptureHub(Hub):
        def active_bridge_capture_is_current(self,capture):
            return True

    async def scenario():
        redis=await ready_client()
        hub,store,listener=CaptureHub(),TunnelSessionStore(redis),Listener()
        runtime=IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True,recycle_hosts=True)
        observer=AmiLifecycleObserver(runtime,business_id=1,pbx_id=1,recycle=True)
        local,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        hosts={}
        relay=None
        def send(data):
            peer.send(json.dumps(data).encode("ascii"))
        def candidate(i):
            host=Host(hub,store)
            host.observation=replace(host.observation,business_id=1,pbx_id=1,call_id=i+1)
            host.capture=(host.observation,object(),object(),object())
            o=host.observation
            hosts[o.audio_uuid]=host
            return host,dict(type="confirmed",business_id=1,pbx_id=1,session_id=o.session_id,
                audio_uuid=o.audio_uuid,call_id=o.call_id,command_id="cmd-%d"%i,
                action_id="action-%d"%i,unique_id="leg-%d"%i)
        try:
            await runtime.start()
            relay=asyncio.create_task(run_dispatch_evidence(observer,local,
                lambda data:hosts.get(data["audio_uuid"])))
            retired=[]
            for i in range(8):
                host,body=candidate(i)
                send(body)
                await wait_until(lambda:runtime.handle_for(host) is not None)
                h=runtime.handle_for(host)
                assert len(observer._active)==1 and await redis.exists(h.fence.key)
                send(dict(body,type="detached"))
                await wait_until(lambda:runtime.handle_for(host) is None)
                assert not await redis.exists(h.fence.key)
                assert not observer._active and runtime.ready
                retired.append(body)
            send(retired[0])
            send(dict(retired[0],action_id="fresh-action",unique_id="fresh-leg"))
            host,body=candidate(8)
            send(dict(body,unique_id=retired[0]["unique_id"]))
            await asyncio.sleep(.1)
            assert not observer._active and runtime.handle_for(host) is None
            assert len(observer._seen)==8
            send(body)
            await wait_until(lambda:runtime.handle_for(host) is not None)
            h=runtime.handle_for(host)
            peer.close()
            await asyncio.wait_for(relay,3)
            assert not await redis.exists(h.fence.key)
            assert runtime.ready
        finally:
            peer.close()
            if relay:
                relay.cancel()
                await asyncio.gather(relay,return_exceptions=True)
            else:
                local.close()
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())
