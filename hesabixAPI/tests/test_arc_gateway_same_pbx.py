"""Four same-PBX calls over one real WSS tunnel and four real TCP AudioSockets.

All credentials and PCM are synthetic. Softphone ASGI peers and DB authorization
are test doubles; real TLS Redis, Connector transport and client router are used.
No customer calls, production PBX actions or external networking.
"""
import asyncio
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import socket
import struct
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
import uuid

import pytest
import uvicorn

from app.core.security import hash_api_key
from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import TunnelSessionStore
from app.services.telephony.gateway_ami_observer import AmiLifecycleObserver,run_dispatch_evidence
from app.services.telephony.gateway_private_app import build_private_multiplex_app
from app.services.telephony.gateway_runtime import IntegratedMediaRuntime
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from app.services.telephony.media_hub import TelephonyMediaHub, SoftphoneClientLink
from tests.test_arc_gateway_runtime import Host, Listener
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(
    os.getenv("ARC_REDIS_TLS_CI") != "1" or not os.getenv("ARC_MEDIA_WSS_CERT"),
    reason="disposable TLS Redis and loopback WSS only")


class LocalSocket:
    def __init__(self):
        self.frames = asyncio.Queue(maxsize=256)

    async def send_json(self, payload):
        pass

    async def send_bytes(self, payload):
        self.frames.put_nowait(payload)

    async def close(self, **kwargs):
        pass


async def until(predicate, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        await asyncio.sleep(.02)
    raise AssertionError("Same-PBX transition not observed")


def frame(kind, payload):
    return bytes([kind]) + struct.pack(">H", len(payload)) + payload


async def measure(hub, calls, *, rate, seconds, stage, current):
    """Paced concurrent PCM, exact sequence and stream identity checks.

    Count delivery loss per stream (not just aggregate). Receiver failure is
    surfaced immediately; no unbounded worker or queue in the harness.
    """
    count = rate * seconds
    started = time.monotonic() + .15
    offered = {(i, d): {} for i in calls for d in (0, 1)}
    delivered = {(i, d): {} for i in calls for d in (0, 1)}
    stop = asyncio.Event()
    worst_queue = 0

    def payload(i, d, seq):
        return struct.pack("!IIII", stage, i, d, seq) + bytes(304)

    async def send(i, d):
        _, link, _, writer = calls[i]
        sent = offered[i, d]
        for seq in range(count):
            # Stagger streams over the 20ms interval instead of batching all
            # eight at a single scheduler tick.
            due = started + (seq + (2*i+d)/8) / rate
            await asyncio.sleep(max(0, due-time.monotonic()))
            pcm = payload(i, d, seq)
            sent[seq] = time.monotonic()
            if d == 0:
                writer.write(frame(16, pcm))
                await writer.drain()
            else:
                await hub.forward_media_client_to_tunnel(link.session_id, pcm,
                    expected_socket=link.websocket)

    async def receive(i, d):
        _, link, reader, _ = calls[i]
        seen = delivered[i, d]
        while not stop.is_set():
            if d == 0:
                raw = await link.websocket.frames.get()
                kind, sid, pcm = hub.unpack_pcm_frame(raw)
                assert (kind, sid) == (2, link.session_id), "Cross-session HSXM"
            else:
                assert await reader.readexactly(3) == frame(16, bytes(320))[:3]
                pcm = await reader.readexactly(320)
            actual_stage, actual_i, actual_d, seq = struct.unpack("!IIII", pcm[:16])
            assert (actual_stage, actual_i, actual_d) == (stage, i, d), "Foreign PCM"
            assert pcm == payload(i, d, seq)
            assert seq in offered[i, d] and seq not in seen, "Unknown/duplicate PCM"
            if seen:
                assert seq > next(reversed(seen)), "Out-of-order PCM"
            seen[seq] = (time.monotonic()-offered[i, d][seq])*1000

    async def monitor():
        nonlocal worst_queue
        while not stop.is_set():
            worst_queue = max(worst_queue, current())
            await asyncio.sleep(.05)

    readers = [asyncio.create_task(receive(i, d)) for i in calls for d in (0, 1)]
    writers = [asyncio.create_task(send(i, d)) for i in calls for d in (0, 1)]
    watching = asyncio.create_task(monitor())
    sending = asyncio.gather(*writers)
    try:
        done, _ = await asyncio.wait({sending, watching, *readers},
            timeout=seconds+5, return_when=asyncio.FIRST_COMPLETED)
        assert done, "Load stage exceeded time budget"
        for task in done:
            await task
        assert sending in done and watching not in done and not any(t in done for t in readers)
        # More than twice the gateway's maximum media delivery age; any
        # remaining frame from this stage must not enter the next one.
        await asyncio.sleep(.6)
        for task in (watching, *readers):
            if task.done():
                await task
                raise AssertionError("Load worker ended unexpectedly")
    finally:
        stop.set()
        for task in (*writers, *readers, watching):
            if not task.done():
                task.cancel()
        await asyncio.gather(*writers, *readers, watching, return_exceptions=True)
        await asyncio.gather(sending, return_exceptions=True)

    rows = []
    for (i, d), seen in delivered.items():
        values = sorted(seen.values())
        assert len(offered[i, d]) == count
        rows.append({"call": i+1, "direction": "pbx_to_client" if d==0 else "client_to_pbx",
            "offered": count, "delivered": len(values),
            "loss_pct": round(100*(count-len(values))/count, 3),
            "p95_ms": round(values[math.ceil(.95*len(values))-1], 3) if values else None,
            "max_ms": round(values[-1], 3) if values else None})
    print("ARC_SAME_PBX "+json.dumps({"stage": stage, "calls": len(calls),
        "fps_per_direction": rate, "target_total_fps": len(calls)*rate*2,
        "duration_seconds": seconds, "max_sampled_gateway_queue": worst_queue,
        "streams": rows, "production_capacity_verified": False}), flush=True)
    # Explicit preliminary performance gate, separate from identity/security
    # assertions. No averaging away a starved call.
    assert all(r["delivered"] >= .95*r["offered"] for r in rows), rows
    assert all(r["p95_ms"] <= 250 for r in rows), rows


def test_same_pbx_four_calls_one_tunnel_at_400_fps_and_selective_revocation():
    connector = Path(__file__).resolve().parents[2]/"extraScripts/HesabixTelephonyConnector/app"
    sys.path.insert(0, str(connector))
    try:
        from media_unified_runtime import UnifiedAudioRuntime
        from media_multiplex_issuer import discover_members
        from ami_dispatch_evidence import DispatchEvidenceSink
        from ami_response_tracker import Action
    finally:
        sys.path.remove(str(connector))

    async def scenario():
        redis = await ready_client()
        store, hub, listener = TunnelSessionStore(redis), TelephonyMediaHub(), Listener()
        hosts = [Host(hub, store) for _ in range(4)]
        scope = (hosts[0].observation.business_id, hosts[0].observation.pbx_id)
        secret = "hsx_tel_same_pbx_ci"
        control = LocalSocket()
        await hub.register_tunnel(business_id=scope[0], pbx_id=scope[1], websocket=control)
        links = []
        for i, host in enumerate(hosts):
            host.observation = replace(host.observation, business_id=scope[0],
                pbx_id=scope[1], call_id=100+i, user_id=200+i)
            obs = host.observation
            link = SoftphoneClientLink(obs.session_id, *scope, obs.user_id, str(100+i), LocalSocket())
            links.append(link)
            await hub.register_client(link)
            assert await hub.ensure_bridge_active(session_id=obs.session_id,
                bridge_id=obs.bridge_id, audiosocket_uuid=obs.audio_uuid, call_id=obs.call_id)
            host.capture = hub.capture_active_bridge(obs.session_id)
            assert host.capture
            host.connector = SimpleNamespace(token_hash=hash_api_key(secret))
            host.validate = host.coordinator.validate
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store, hub=hub, hosts=[], listener_connection=listener, allow_empty=True,
            distributed_client_scope=scope)
        tls = socket.socket()
        tls.bind(("127.0.0.1",0))
        tls.listen(16)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0))
            audio_port = probe.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(build_private_multiplex_app(runtime),
            host="127.0.0.1",port=tls.getsockname()[1],
            ssl_certfile=os.environ["ARC_MEDIA_WSS_CERT"],ssl_keyfile=os.environ["ARC_MEDIA_WSS_KEY"],
            proxy_headers=False,lifespan="on",access_log=False,log_level="error",
            ws="websockets",ws_max_size=4132))
        server_task = asyncio.create_task(server.serve(sockets=[tls]))
        unified = None
        observer = AmiLifecycleObserver(runtime,business_id=scope[0],pbx_id=scope[1])
        evidence_local,evidence_peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        evidence_task = None
        by_audio = {h.observation.audio_uuid:h for h in hosts}
        def lookup(audio,require_active):
            host = by_audio.get(audio)
            if host is None or (require_active and (unified is None or not unified.has_connection(audio))):
                return None
            return host.observation.session_id,host.observation.call_id
        evidence = DispatchEvidenceSink(evidence_peer,business_id=scope[0],pbx_id=scope[1],lookup=lookup)
        calls = {}
        writers = []
        enrolled = threading.Event()
        # Test-only barrier: initial discovery cannot claim a partial bundle
        # before all four provisional sockets and lifecycle handles exist.
        async def discover(plan):
            if not enrolled.is_set():
                raise ValueError("Synthetic setup not ready")
            return await discover_members(plan)
        try:
            await until(lambda: server.started and runtime.ready)
            evidence_task = asyncio.create_task(run_dispatch_evidence(observer,evidence_local,
                lambda data:by_audio.get(data["audio_uuid"])))
            with patch.dict(os.environ,{"HESABIX_CONNECTOR_TOKEN":secret}):
                unified = UnifiedAudioRuntime(
                    url="wss://127.0.0.1:%d/media/multiplex"%tls.getsockname()[1],
                    ca_file=os.environ["ARC_REDIS_SSL_ROOT_CERT"],port=audio_port,
                    business_id=scope[0],pbx_id=scope[1],on_connect=lambda _:None,
                    on_hangup=evidence.audio_detached,discover=discover)
                await asyncio.to_thread(unified.start)
                handles = []
                for i, (host, link) in enumerate(zip(hosts, links)):
                    obs = host.observation
                    assert unified.reserve(obs.session_id,obs.audio_uuid)
                    reader, writer = await asyncio.open_connection("127.0.0.1",audio_port)
                    writers.append(writer)
                    writer.write(frame(1, uuid.UUID(obs.audio_uuid).bytes))
                    await writer.drain()
                    await until(lambda: unified.has_connection(obs.audio_uuid))
                    # Synthetic journal-confirmed action; actual evidence
                    # relay and observer own enrollment and retirement.
                    action = Action("Originate",original_id=obs.audio_uuid,
                        response="success",originate_result="success",originate_uniqueid="ci-leg-%d"%i)
                    evidence.confirmed("ci-command-%d"%i,[action])
                    evidence.flush()
                    await until(lambda: runtime.handle_for(host) is not None)
                    handles.append(runtime.handle_for(host))
                    calls[i] = (host, link, reader, writer)
                enrolled.set()
                await until(lambda: len(runtime._tunnels)==1
                    and len(next(iter(runtime._tunnels.values()))[1])==4
                    and len(runtime.client_router._bindings)==4, seconds=8)
                tunnel_id = next(iter(runtime._tunnels))
                binding, active, _ = runtime._tunnels[tunnel_id]
                initial = {i:(runtime.client_router._bindings[link.session_id][2],
                    unified._bridge.server.connection_identity(host.observation.audio_uuid))
                    for i,(host,link,_,_) in calls.items()}
                async def heartbeat():
                    while True:
                        await hub.touch_tunnel(scope[1])
                        await asyncio.sleep(.5)
                beat = asyncio.create_task(heartbeat())
                try:
                    def current():
                        assert runtime.ready and not unified.failed
                        assert set(runtime._tunnels)=={tunnel_id}
                        assert runtime._tunnels[tunnel_id][0] is binding
                        assert len(active)==len(calls)
                        assert len(runtime.supervisor.gateway._bindings)==len(calls)+1
                        for i,(host,link,_,_) in calls.items():
                            assert runtime.handle_for(host) is handles[i]
                            assert runtime.client_router._bindings[link.session_id][2] is initial[i][0]
                            assert unified._bridge.server.connection_identity(host.observation.audio_uuid) is initial[i][1]
                        assert control.frames.empty()
                        return len(runtime.supervisor._queue)

                    # Wait for Connector-side ready before starting paced media.
                    await until(lambda: unified._bridge._transport is not None
                        and unified._bridge._transport.ready)
                    await measure(hub,calls,rate=15,seconds=2,stage=1,current=current)
                    await measure(hub,calls,rate=50,seconds=12,stage=2,current=current)
                    # Pick a non-ambiguous control boundary; a revoke racing
                    # its own pending ACK is a separate fail-closed test.
                    await until(lambda: not unified._bridge._transport.update_pending
                        and all(g.expires_at-time.monotonic()>6 for g in active.values()),
                        seconds=15)
                    retired = calls.pop(0)
                    # PBX TCP EOF without AMI Hangup or manual fence revoke.
                    retired[3].close()
                    await retired[3].wait_closed()
                    await until(lambda: len(active)==3 and links[0].session_id not in runtime.client_router._bindings
                        and not unified.has_connection(hosts[0].observation.audio_uuid))
                    assert runtime.handle_for(hosts[0]) is None
                    assert not await redis.exists(handles[0].fence.key)
                    assert not unified.reserve(links[0].session_id,hosts[0].observation.audio_uuid)
                    replay_reader,replay_writer = await asyncio.open_connection("127.0.0.1",audio_port)
                    writers.append(replay_writer)
                    replay_writer.write(frame(1,uuid.UUID(hosts[0].observation.audio_uuid).bytes))
                    await replay_writer.drain()
                    assert await asyncio.wait_for(replay_reader.read(),3)==b""
                    assert not unified.has_connection(hosts[0].observation.audio_uuid)
                    assert runtime.handle_for(hosts[0]) is None
                    await hub.forward_media_client_to_tunnel(links[0].session_id,b"\x09\x00",
                        expected_socket=links[0].websocket)
                    assert links[0].websocket.frames.empty()
                    await measure(hub,calls,rate=50,seconds=3,stage=3,current=current)
                    assert links[0].websocket.frames.empty()
                finally:
                    beat.cancel()
                    await asyncio.gather(beat,return_exceptions=True)
                for host,handle in zip(hosts[1:],handles[1:]):
                    await host.coordinator.end(handle)
                await until(lambda: not runtime._tunnels and not runtime.client_router._bindings)
                await asyncio.to_thread(unified.stop)
                assert not unified._thread.is_alive()
                assert not runtime.supervisor.gateway._bindings
                assert not any(await asyncio.gather(*(redis.exists(h.fence.key) for h in handles)))
                assert all(not unified.has_connection(h.observation.audio_uuid) for h in hosts)
        finally:
            for writer in writers:
                writer.close()
            await asyncio.gather(*(writer.wait_closed() for writer in writers),return_exceptions=True)
            if unified:
                await asyncio.to_thread(unified.stop)
            evidence.close()
            if evidence_task:
                await asyncio.wait_for(evidence_task,5)
            else:
                evidence_local.close()
            server.should_exit = True
            await asyncio.wait_for(server_task,5)
            await runtime.close()
            tls.close()
            await redis.aclose()
    asyncio.run(scenario())
