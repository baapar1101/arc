"""Opt-in container-only actual Asterisk to distributed Softphone PCM.

Real AMI commands, journal, inherited-style local evidence, real PBX TCP,
UnifiedAudioRuntime, TLS Redis/HTTPS/WSS, client router. DB validator and
authenticated Softphone link are synthetic; no production calls or APIs.
"""
import asyncio
from dataclasses import replace
import json
import os
import queue
import socket
import struct
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

assert os.environ.get("ARC_REAL_ASTERISK_E2E") == "1"
sys.path[:0] = ["/arc/hesabixAPI", "/arc/app"]
import uvicorn
from main import AmiClient
from ami_response_tracker import AmiResponseTracker
from ami_dispatch_evidence import DispatchEvidenceSink
from command_journal import CommandJournal
from media_unified_runtime import UnifiedAudioRuntime
from app.core.security import hash_api_key
from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import TunnelSessionStore
from app.services.telephony.gateway_ami_observer import AmiLifecycleObserver, run_dispatch_evidence
from app.services.telephony.gateway_private_app import build_private_multiplex_app
from app.services.telephony.gateway_runtime import IntegratedMediaRuntime
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from app.services.telephony.media_hub import TelephonyMediaHub, SoftphoneClientLink
from tests.test_arc_gateway_runtime import Host, Listener
from tests.test_arc_media_gateway import ready_client
from tests.test_arc_gateway_same_pbx import LocalSocket, until


async def scenario():
    from app.services.telephony.gateway_edge_preflight import probe_ami
    auth = {"AMI_HOST":"127.0.0.1","AMI_PORT":"5038","AMI_USER":"arc-ci","AMI_SECRET":"arc-loopback-disposable"}
    assert await asyncio.to_thread(probe_ami,auth)=={
        "ami_tcp_reachable":True,"ami_authentication_verified":True,"ami_ping_verified":True}
    try:
        await asyncio.to_thread(probe_ami,dict(auth,AMI_SECRET="invalid-disposable-secret"))
    except RuntimeError:
        pass
    else:
        raise AssertionError("Invalid AMI credential was accepted")
    print("ARC_AMI_PREFLIGHT verified Login/Ping and wrong-credential rejection",flush=True)
    turnover = os.getenv("ARC_REAL_ASTERISK_TURNOVER","0")=="1"
    redis = await ready_client()
    store,hub,listener = TunnelSessionStore(redis),TelephonyMediaHub(),Listener()
    hosts = [Host(hub,store),Host(hub,store)]
    scope = (hosts[0].observation.business_id,hosts[0].observation.pbx_id)
    secret = "hsx_tel_real_pbx_ci"
    os.environ["HESABIX_CONNECTOR_TOKEN"] = secret
    control = LocalSocket()
    await hub.register_tunnel(business_id=scope[0],pbx_id=scope[1],websocket=control)
    links = []
    async def attach_host(i,host):
        host.observation = replace(host.observation,business_id=scope[0],
            pbx_id=scope[1],call_id=100+i,user_id=200+i)
        obs = host.observation
        link = SoftphoneClientLink(obs.session_id,*scope,obs.user_id,str(100+i),LocalSocket())
        links.append(link)
        await hub.register_client(link)
        assert await hub.ensure_bridge_active(session_id=obs.session_id,
            bridge_id=obs.bridge_id,audiosocket_uuid=obs.audio_uuid,call_id=obs.call_id)
        host.capture = hub.capture_active_bridge(obs.session_id)
        assert host.capture
        host.connector = SimpleNamespace(token_hash=hash_api_key(secret))
        host.validate = host.coordinator.validate
    for i,host in enumerate(hosts):
        await attach_host(i,host)
    runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
        store=store,hub=hub,hosts=[],listener_connection=listener,allow_empty=True,
        distributed_client_scope=scope,recycle_hosts=turnover)
    tls = socket.socket()
    tls.bind(("127.0.0.1",0))
    tls.listen(16)
    server = uvicorn.Server(uvicorn.Config(build_private_multiplex_app(runtime),
        host="127.0.0.1",port=tls.getsockname()[1],ssl_certfile=os.environ["ARC_MEDIA_WSS_CERT"],
        ssl_keyfile=os.environ["ARC_MEDIA_WSS_KEY"],proxy_headers=False,lifespan="on",
        access_log=False,log_level="error",ws="websockets",ws_max_size=4132))
    server_task = asyncio.create_task(server.serve(sockets=[tls]))
    unified = None
    local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    observer = AmiLifecycleObserver(runtime,business_id=scope[0],pbx_id=scope[1],recycle=turnover)
    by_audio = {h.observation.audio_uuid:h for h in hosts}
    def lookup(audio,require_active):
        host = by_audio.get(audio)
        if host is None or (require_active and (unified is None or not unified.has_connection(audio))):
            return None
        return host.observation.session_id,host.observation.call_id
    evidence = DispatchEvidenceSink(peer,business_id=scope[0],pbx_id=scope[1],lookup=lookup,recycle=turnover)
    ami = AmiClient("127.0.0.1",5038,"arc-ci","arc-loopback-disposable")
    stopped = threading.Event()
    events = queue.Queue(maxsize=2048)
    rings = asyncio.Queue(maxsize=4)
    reader = pump_task = relay_task = heartbeat_task = None
    beats = []
    beat_stops = []
    with tempfile.TemporaryDirectory() as directory:
        journal = CommandJournal(directory,base_url="https://ci.example.invalid",
            business_id=scope[0],pbx_id=scope[1])
        tracker = AmiResponseTracker(journal,timeout=15,on_confirmed=evidence.confirmed)
        def listen():
            try:
                for event in ami.read_events():
                    if stopped.is_set():
                        return
                    if event.get("Event")!="Idle":
                        events.put(event,timeout=1)
            finally:
                stopped.set()
        async def pump():
            while not stopped.is_set():
                for _ in range(64):
                    try:
                        event = events.get_nowait()
                    except queue.Empty:
                        break
                    evidence.observe(event)
                    tracker.observe(event)
                    if event.get("Event")=="UserEvent" and event.get("UserEvent")=="HesabixInboundSoftphone":
                        rings.put_nowait(event)
                tracker.expire()
                evidence.flush()
                await asyncio.sleep(.01)
            raise RuntimeError("AMI evidence stream ended")
        async def heartbeat():
            while True:
                await hub.touch_tunnel(scope[1])
                await asyncio.sleep(.2)
        def healthy():
            assert not pump_task.done() and not relay_task.done()
            assert runtime.ready and not unified.failed
        async def joined(i):
            sid = links[i].session_id
            await until(lambda: runtime.handle_for(hosts[i]) is not None
                and sid in runtime.client_router._bindings
                and len(runtime._tunnels)==1
                and sid in next(iter(runtime._tunnels.values()))[1]
                and unified._bridge._transport is not None
                and unified._bridge._transport.ready
                and not unified._bridge._transport.update_pending,seconds=10)
            healthy()
            return runtime.handle_for(hosts[i])
        async def keepalive(i,stop):
            # Never cancel an in-flight Redis publish during an ordinary
            # detach: ambiguous Redis I/O deliberately fails the gateway.
            link = links[i]
            while not stop.is_set():
                await hub.forward_media_client_to_tunnel(link.session_id,bytes(320),
                    expected_socket=link.websocket)
                try:
                    await asyncio.wait_for(stop.wait(),.1)
                except asyncio.TimeoutError:
                    pass

        def start_beat(i):
            stop=asyncio.Event()
            beat_stops.append(stop)
            beats.append(asyncio.create_task(keepalive(i,stop)))

        async def stop_beat(i):
            beat_stops[i].set()
            # Preserve exceptions; do not treat a failed publisher as a
            # successful stop. Shield the in-flight operation from timeout.
            await asyncio.wait_for(asyncio.shield(beats[i]),5)
            healthy()
        async def echo(i,seed):
            healthy()
            link = links[i]
            pcm = struct.pack("<160h",*([seed,-seed]*80))
            start = time.monotonic()
            deadline = start+4
            while time.monotonic()<deadline:
                await hub.forward_media_client_to_tunnel(link.session_id,pcm,
                    expected_socket=link.websocket)
                try:
                    raw = await asyncio.wait_for(link.websocket.frames.get(),.15)
                except asyncio.TimeoutError:
                    continue
                kind,sid,returned = hub.unpack_pcm_frame(raw)
                assert (kind,sid)==(2,link.session_id)
                assert returned in (pcm,bytes(320)), "Unexpected or cross-call PCM"
                if returned==pcm:
                    return round((time.monotonic()-start)*1000,3)
            raise AssertionError("Real Echo not received through distributed gateway")
        try:
            await until(lambda: server.started and runtime.ready)
            relay_task = asyncio.create_task(run_dispatch_evidence(observer,local,
                lambda data:by_audio.get(data["audio_uuid"])))
            unified = UnifiedAudioRuntime(
                url="wss://127.0.0.1:%d/media/multiplex"%tls.getsockname()[1],
                ca_file=os.environ["ARC_REDIS_SSL_ROOT_CERT"],port=9092,
                business_id=scope[0],pbx_id=scope[1],on_connect=lambda _:None,
                on_hangup=evidence.audio_detached,allow_turnover=turnover)
            await asyncio.to_thread(unified.start)
            audio_server = unified._bridge.server
            audio_thread = unified._thread
            await asyncio.to_thread(ami.connect)
            reader = threading.Thread(target=listen,daemon=True)
            reader.start()
            pump_task = asyncio.create_task(pump())
            heartbeat_task = asyncio.create_task(heartbeat())
            o1,o2 = [h.observation for h in hosts]
            assert unified.reserve(o1.session_id,o1.audio_uuid)
            assert journal.claim({"command_id":"e2e-outbound"})=="execute"
            ami.begin_capture()
            ami.originate_to_application("Local/100@arc-ci-echo/n","AudioSocket",
                o1.audio_uuid+",127.0.0.1:9092",timeout_ms=10000,action_id=o1.audio_uuid)
            assert tracker.register("e2e-outbound",ami.end_capture())
            h1 = await joined(0)
            assert journal.outcome("e2e-outbound")== (True,"ami_confirmed")
            tunnel_id = next(iter(runtime._tunnels))
            binding,active,_ = runtime._tunnels[tunnel_id]
            start_beat(0)
            samples = [await echo(0,1200)]
            assert unified.reserve(o2.session_id,o2.audio_uuid)
            ami.originate_to_application("Local/500@arc-ci-inbound/n","Echo","",timeout_ms=10000)
            ring = await asyncio.wait_for(rings.get(),5)
            cmd = dict(command_id="e2e-inbound",session_id=o2.session_id,
                audiosocket_uuid=o2.audio_uuid,call_id=o2.call_id,
                uniqueid=ring["Uniqueid"],channel=ring["Channel"])
            intent = evidence.claim_inbound(cmd)
            assert intent and journal.claim(cmd)=="execute"
            ami.begin_capture()
            ami.set_var(cmd["channel"],"HSX_UUID",o2.audio_uuid,action_id=o2.audio_uuid)
            ami.redirect(cmd["channel"],"s",context="hesabix-softphone-relay",action_id=o2.audio_uuid)
            actions = ami.end_capture()
            assert evidence.register_inbound(cmd["command_id"],actions,intent)
            assert tracker.register(cmd["command_id"],actions)
            h2 = await joined(1)
            assert journal.outcome(cmd["command_id"])==(True,"ami_confirmed")
            start_beat(1)
            assert set(runtime._tunnels)=={tunnel_id} and len(active)==2
            samples.extend(await asyncio.gather(echo(0,1200),echo(1,1700)))
            # Wait for a stable control boundary, then terminate only the
            # physical socket, never call the coordinator directly.
            await until(lambda:not unified._bridge._transport.update_pending
                and all(g.expires_at-time.monotonic()>6 for g in active.values()),seconds=15)
            await stop_beat(0)
            conn = unified._bridge.server.connection_identity(o1.audio_uuid)
            assert unified._bridge.server.shutdown_exact(o1.audio_uuid,conn)
            await until(lambda:runtime.handle_for(hosts[0]) is None
                and o1.session_id not in active
                and o1.session_id not in runtime.client_router._bindings,seconds=8)
            assert not await redis.exists(h1.fence.key)
            assert runtime.handle_for(hosts[1]) is h2
            assert runtime._tunnels[tunnel_id][0] is binding
            samples.append(await echo(1,1700))
            assert not unified.reserve(o1.session_id,o1.audio_uuid)
            assert control.frames.empty()
            await stop_beat(1)
            conn = unified._bridge.server.connection_identity(o2.audio_uuid)
            assert unified._bridge.server.shutdown_exact(o2.audio_uuid,conn)
            await until(lambda:not runtime._tunnels and not runtime.client_router._bindings,seconds=8)
            assert not any(await asyncio.gather(redis.exists(h1.fence.key),redis.exists(h2.fence.key)))
            if turnover:
                # Exercise real AMI, journal, evidence socket and PCM after
                # the original two-member tunnel has completely drained.
                await until(lambda:unified._generations==1 and not observer._active,seconds=8)
                assert not unified.failed
                tunnel_ids = {tunnel_id}
                await hub.unregister_client(o1.session_id,websocket=links[0].websocket)
                await hub.unregister_client(o2.session_id,websocket=links[1].websocket)
                for i in range(2,8):
                    host=Host(hub,store)
                    hosts.append(host)
                    await attach_host(i,host)
                    obs=host.observation
                    by_audio[obs.audio_uuid]=host
                    assert unified.reserve(obs.session_id,obs.audio_uuid)
                    cid="e2e-turnover-%d"%i
                    assert journal.claim({"command_id":cid})=="execute"
                    ami.begin_capture()
                    if i%2==0:
                        ami.originate_to_application("Local/100@arc-ci-echo/n","AudioSocket",
                            obs.audio_uuid+",127.0.0.1:9092",timeout_ms=10000,action_id=obs.audio_uuid)
                        assert tracker.register(cid,ami.end_capture())
                    else:
                        # Do not include the preparatory Local originate in
                        # the captured Setvar/Redirect dispatch.
                        ami.end_capture()
                        ami.originate_to_application("Local/500@arc-ci-inbound/n","Echo","",timeout_ms=10000)
                        ring=await asyncio.wait_for(rings.get(),5)
                        cmd=dict(command_id=cid,session_id=obs.session_id,audiosocket_uuid=obs.audio_uuid,
                            call_id=obs.call_id,uniqueid=ring["Uniqueid"],channel=ring["Channel"])
                        intent=evidence.claim_inbound(cmd)
                        assert intent
                        ami.begin_capture()
                        ami.set_var(cmd["channel"],"HSX_UUID",obs.audio_uuid,action_id=obs.audio_uuid)
                        ami.redirect(cmd["channel"],"s",context="hesabix-softphone-relay",action_id=obs.audio_uuid)
                        actions=ami.end_capture()
                        assert evidence.register_inbound(cid,actions,intent)
                        assert tracker.register(cid,actions)
                    handle=await joined(i)
                    assert journal.outcome(cid)==(True,"ami_confirmed")
                    tid=next(iter(runtime._tunnels))
                    assert tid not in tunnel_ids
                    tunnel_ids.add(tid)
                    start_beat(i)
                    samples.append(await echo(i,1200+i*100))
                    await stop_beat(i)
                    # Deliberate physical detach; no direct coordinator.end.
                    conn=audio_server.connection_identity(obs.audio_uuid)
                    assert conn is not None and audio_server.shutdown_exact(obs.audio_uuid,conn)
                    try:
                        await until(lambda:runtime.handle_for(host) is None
                            and not runtime._tunnels and not runtime.client_router._bindings
                            and not observer._active and unified._generations==i,seconds=8)
                    except AssertionError:
                        print("ARC_TURNOVER_TRANSITION_FAILED "+json.dumps({
                            "call_index":i,"expected_generation":i,
                            "actual_generation":unified._generations,
                            "runtime_ready":runtime.ready,"connector_failed":unified.failed,
                            "listener_alive":audio_thread.is_alive(),
                            "current_handle":runtime.handle_for(host) is not None,
                            "tunnels":len(runtime._tunnels),
                            "client_bindings":len(runtime.client_router._bindings),
                            "active_evidence":len(observer._active)}),flush=True)
                        raise
                    assert not await redis.exists(handle.fence.key)
                    assert not unified.reserve(obs.session_id,obs.audio_uuid)
                    await hub.unregister_client(obs.session_id,websocket=links[i].websocket)
                    assert unified._bridge.server is audio_server and unified._thread is audio_thread
                    if not (audio_thread.is_alive() and runtime.ready and not unified.failed):
                        print("ARC_TURNOVER_HEALTH_FAILED "+json.dumps({
                            "call_index":i,"runtime":runtime.health(),
                            "gateway_ready":runtime.supervisor.gateway.ready,
                            "supervisor_ready":runtime.supervisor.ready,
                            "notification_ready":runtime.pump.ready,
                            "worker_status":[{"name":t.get_name(),"done":t.done(),
                                "cancelled":t.cancelled(),
                                "error_type":type(t.exception()).__name__ if t.done() and not t.cancelled() else None}
                                for t in runtime._workers],
                            "connector_failed":unified.failed,"listener_alive":audio_thread.is_alive()}),flush=True)
                        raise AssertionError("Runtime lost health after detach")
                    assert not evidence._pending and not evidence._active
                    assert control.frames.empty()
                    print("ARC_TURNOVER_GENERATION_OK "+str(i),flush=True)
                assert len(tunnel_ids)==7 and runtime.health()["lifetime_admissions"]==8
                assert len(evidence._seen)==8 and len(observer._seen)==8
                print("ARC_REAL_ASTERISK_TURNOVER "+json.dumps({
                    "real_calls":8,"tunnel_generations":7,"same_audio_listener":True,
                    "same_ami_connection":not stopped.is_set(),"journal_confirmations":8,
                    "old_uuid_rejected":True,"legacy_pcm_frames":0,
                    "postgresql_validator":"synthetic","production_pbx_verified":False}),flush=True)
            print("ARC_REAL_ASTERISK_E2E "+json.dumps({"outbound_ami_confirmed":True,
                "inbound_redirect_confirmed":True,"real_echo_through_redis_wss":True,
                "dynamic_join_same_tunnel":True,"selective_detach":True,
                "echo_observation_ms":samples,"legacy_pcm_frames":0,
                "production_pbx_verified":False}),flush=True)
        finally:
            for stop in beat_stops:
                stop.set()
            # Teardown must also avoid invalidating shared Redis I/O by
            # cancelling a publisher. Each operation has its own deadline.
            if beats:
                await asyncio.gather(*beats,return_exceptions=True)
            for task in [pump_task,heartbeat_task]:
                if task is not None:
                    task.cancel()
            await asyncio.gather(*(t for t in [pump_task,heartbeat_task] if t is not None),
                return_exceptions=True)
            stopped.set()
            ami.close()
            if reader:
                await asyncio.to_thread(reader.join,2)
            tracker.disconnect()
            if unified:
                await asyncio.to_thread(unified.stop)
            evidence.close()
            if relay_task:
                await asyncio.wait_for(relay_task,5)
            else:
                local.close()
            server.should_exit = True
            await asyncio.wait_for(server_task,5)
            await runtime.close()
            tls.close()
            await redis.aclose()
            journal.close()


if __name__=="__main__":
    asyncio.run(scenario())
