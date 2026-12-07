"""تست‌های واحد Softphone Media Hub و پروفایل فریم."""
from __future__ import annotations

from app.services.telephony.media_hub import TelephonyMediaHub


def test_pcm_frame_roundtrip():
	hub = TelephonyMediaHub()
	sid = "11111111-2222-3333-4444-555555555555"
	pcm = b"\x00\x01" * 160
	blob = hub.pack_pcm_frame(sid, pcm, direction_type=1)
	parsed = hub.unpack_pcm_frame(blob)
	assert parsed is not None
	ftype, out_sid, out_pcm = parsed
	assert ftype == 1
	assert out_sid == sid
	assert out_pcm == pcm


def test_pcm_frame_rejects_short():
	hub = TelephonyMediaHub()
	assert hub.unpack_pcm_frame(b"nope") is None
	assert hub.unpack_pcm_frame(b"HSXM" + b"\x00" * 10) is None


def test_media_hub_health_shape():
	hub = TelephonyMediaHub()
	h = hub.health()
	assert "node_id" in h
	assert "pcm_ws_v1" in h["supported_profiles"]
	assert h["clients"] == 0
	assert h["tunnels"] == 0


def test_authenticated_media_scope_and_socket_replacement():
    import asyncio
    from app.services.telephony.media_hub import SoftphoneClientLink

    class Socket:
        async def close(self, **kwargs):
            pass

        async def send_json(self, payload):
            pass

    async def scenario():
        hub = TelephonyMediaHub()
        old, new, unrelated, old_tunnel, new_tunnel = [Socket() for _ in range(5)]
        first = await hub.register_tunnel(business_id=1, pbx_id=10, websocket=old_tunnel)
        await hub.register_client(SoftphoneClientLink("session-a", 1, 10, 101, "100", old))
        await hub.register_client(SoftphoneClientLink("session-b", 2, 20, 201, "200", unrelated))
        assert hub.owns_client_socket("session-a", old)
        assert not hub.owns_client_socket("session-b", old)
        assert hub.tunnel_owns_session(1, 10, "session-a")
        assert not hub.tunnel_owns_session(1, 10, "session-b")
        assert not hub.tunnel_owns_session(2, 10, "session-a")
        assert hub.owns_tunnel_socket(1, 10, first.tunnel_id, old_tunnel)
        replacement = await hub.register_tunnel(business_id=1, pbx_id=10, websocket=new_tunnel)
        assert not hub.owns_tunnel_socket(1, 10, first.tunnel_id, old_tunnel)
        await hub.unregister_tunnel(10, first.tunnel_id)
        assert hub.owns_tunnel_socket(1, 10, replacement.tunnel_id, new_tunnel)
        await hub.register_client(SoftphoneClientLink("session-a", 1, 10, 101, "100", new))
        assert not hub.owns_client_socket("session-a", old)
        assert await hub.unregister_client("session-a", websocket=old) is None
        assert hub.owns_client_socket("session-a", new)
        bridge = await hub.ensure_bridge_active(session_id="session-a", bridge_id="bridge-a")
        assert bridge is not None
        assert hub.tunnel_owns_bridge(1, 10, "bridge-a")
        assert not hub.tunnel_owns_bridge(2, 20, "bridge-a")
        assert await hub.ensure_bridge_active(session_id="session-b", bridge_id="bridge-a") is None
        assert hub.tunnel_owns_bridge(1, 10, "bridge-a")

    asyncio.run(scenario())


def test_bridge_generation_rejects_late_active_and_stop():
    import asyncio
    from app.services.telephony.media_hub import SoftphoneClientLink

    class Socket:
        def __init__(self):
            self.messages = []

        async def close(self, **kwargs):
            pass

        async def send_json(self, payload):
            self.messages.append(payload)

    async def scenario():
        hub = TelephonyMediaHub()
        old, current, connector = [Socket() for _ in range(3)]
        await hub.register_tunnel(business_id=1, pbx_id=10, websocket=connector)
        await hub.register_client(SoftphoneClientLink("session-a", 1, 10, 101, "100", old))
        first = await hub.ensure_bridge_active(session_id="session-a", bridge_id="first",
                                               audiosocket_uuid="audio-first", call_id=1)
        assert first
        assert await hub.stop_bridge("session-a", require_current=True,
                                     expected_bridge_id="first", expected_audio_uuid="audio-first")
        assert not await hub.stop_bridge("session-a", require_current=True)
        await hub.register_client(SoftphoneClientLink("session-a", 1, 10, 101, "100", current))
        second = await hub.ensure_bridge_active(session_id="session-a", bridge_id="second",
                                                audiosocket_uuid="audio-second", call_id=2)
        assert second
        assert await hub.ensure_bridge_active(session_id="session-a", bridge_id="first",
                                               audiosocket_uuid="audio-first", call_id=1) is None
        assert await hub.ensure_bridge_active(session_id="session-a", bridge_id="second",
                                               audiosocket_uuid="audio-first", call_id=2) is None
        assert await hub.ensure_bridge_active(session_id="session-a", bridge_id="second",
                                               call_id=1) is None
        for constraints in ({"expected_bridge_id": "first"}, {"expected_audio_uuid": "audio-first"},
                            {"expected_call_id": 1}, {"expected_socket": old}):
            assert not await hub.stop_bridge("session-a", require_current=True, **constraints)
        assert hub.get_client("session-a").bridge_id == "second"
        assert hub.get_client("session-a").active_call_id == 2
        assert second.audiosocket_uuid == "audio-second"
        assert await hub.stop_bridge("session-a", require_current=True,
                                     expected_call_id=2, expected_socket=current)
        stops = [p for p in connector.messages if p.get("type") == "bridge.stop"]
        assert [p["bridge_id"] for p in stops] == ["first", "second"]

    asyncio.run(scenario())


def test_media_detach_is_generation_scoped_and_never_sends_hangup():
    import asyncio
    from app.services.telephony.media_hub import SoftphoneClientLink

    class Socket:
        def __init__(self):
            self.messages = []

        async def close(self, **kwargs):
            pass

        async def send_json(self, payload):
            self.messages.append(payload)

    async def scenario():
        hub = TelephonyMediaHub()
        client, old, current = Socket(), Socket(), Socket()
        first = await hub.register_tunnel(business_id=1, pbx_id=10, websocket=old)
        await hub.register_client(SoftphoneClientLink("session-a", 1, 10, 101, "100", client))
        bridge = await hub.ensure_bridge_active(session_id="session-a", bridge_id="b1",
                                               audiosocket_uuid="audio1", call_id=101)
        replacement = await hub.register_tunnel(business_id=1, pbx_id=10, websocket=current)
        assert bridge
        args = dict(business_id=1, pbx_id=10, call_id=101, audio_uuid="audio1",
                    tunnel_id=replacement.tunnel_id, tunnel_socket=current)
        for changes in ({"business_id":2}, {"pbx_id":11}, {"call_id":102}, {"audio_uuid":"old-audio"},
                        {"tunnel_id":first.tunnel_id,"tunnel_socket":old}):
            assert not await hub.detach_media("session-a", **{**args, **changes})
        assert hub.get_client("session-a").bridge_id == "b1"
        assert await hub.detach_media("session-a", **args)
        assert hub.get_client("session-a").bridge_id is None
        assert hub.get_client("session-a").active_call_id == 101
        assert not await hub.detach_media("session-a", **args)
        assert await hub.ensure_bridge_active(session_id="session-a", bridge_id="b1",
                                               audiosocket_uuid="audio1", call_id=101) is None
        second = await hub.ensure_bridge_active(session_id="session-a", bridge_id="b2",
                                                audiosocket_uuid="audio2", call_id=102)
        assert second
        assert not await hub.detach_media("session-a", **args)
        assert hub.get_client("session-a").bridge_id == "b2"
        assert [m for m in client.messages if m.get("type") == "bridge.media_detached"] == [
            {"type":"bridge.media_detached","bridge_id":"b1","call_id":101}
        ]
        assert not any(m.get("type") == "bridge.stop" for m in old.messages + current.messages)

    asyncio.run(scenario())


def test_lifecycle_capture_invalidates_on_tunnel_replacement():
    import asyncio
    import uuid
    from app.services.telephony.media_hub import SoftphoneClientLink

    class Socket:
        async def close(self, **kwargs):
            pass

        async def send_json(self, payload):
            pass

    async def scenario():
        hub = TelephonyMediaHub()
        sid, bid, audio = [str(uuid.uuid4()) for _ in range(3)]
        await hub.register_tunnel(business_id=1, pbx_id=10, websocket=Socket())
        await hub.register_client(SoftphoneClientLink(sid, 1, 10, 101, "100", Socket()))
        assert hub.capture_active_bridge(sid) is None
        bridge = await hub.ensure_bridge_active(session_id=sid, bridge_id=bid,
                                               audiosocket_uuid=audio, call_id=99)
        assert bridge
        capture = hub.capture_active_bridge(sid)
        assert capture and capture[0].bridge_id == bid and capture[0].audio_uuid == audio
        assert hub.active_bridge_capture_is_current(capture)
        await hub.register_tunnel(business_id=1, pbx_id=10, websocket=Socket())
        assert not hub.active_bridge_capture_is_current(capture)

    asyncio.run(scenario())


def test_credential_bound_lifecycle_revokes_on_media_change_and_bounds_timed_out_worker(monkeypatch):
    import asyncio
    import threading
    import uuid
    from types import SimpleNamespace
    from app.services.telephony.media_hub import SoftphoneClientLink
    from app.services.telephony.gateway_lifecycle_host import CredentialBoundLifecycle

    class Socket:
        async def close(self, **kwargs):
            pass

        async def send_json(self, payload):
            pass

    class Store:
        def __init__(self):
            self.current = None

        async def claim(self, fence, *, ttl_ms):
            if self.current is not None:
                return False
            self.current = fence
            return True

        async def revoke(self, fence):
            if self.current != fence:
                return False
            self.current = None
            return True

    async def scenario():
        hub = TelephonyMediaHub()
        sid, bid, audio = [str(uuid.uuid4()) for _ in range(3)]
        await hub.register_tunnel(business_id=1, pbx_id=10, websocket=Socket())
        await hub.register_client(SoftphoneClientLink(sid, 1, 10, 101, "100", Socket()))
        assert await hub.ensure_bridge_active(session_id=sid, bridge_id=bid,
                                              audiosocket_uuid=audio, call_id=99)
        capture = hub.capture_active_bridge(sid)
        obs = capture[0]
        credential = SimpleNamespace(observation=obs)
        store = Store()
        host = CredentialBoundLifecycle(hub,capture,credential,credential,store,None)
        monkeypatch.setattr(host,"_db_check",lambda *args:True)
        try:
            handle = await host.activate()
            assert handle and store.current == handle.fence
            await hub.register_tunnel(business_id=1,pbx_id=10,websocket=Socket())
            assert await host.on_media_change(handle)
            assert store.current is None
            assert not host.coordinator.current(handle)
        finally:
            await host.close()

        # A timed-out read-only validator must not spawn an unbounded number
        # of workers or use the result of the abandoned validation.
        capture = hub.capture_active_bridge(sid)
        assert capture
        host = CredentialBoundLifecycle(hub,capture,credential,credential,Store(),None)
        started, release = threading.Event(), threading.Event()
        count = 0
        def slow(*args):
            nonlocal count
            count += 1
            started.set()
            release.wait(3)
            return True
        monkeypatch.setattr(host,"_db_check",slow)
        try:
            pending = asyncio.create_task(host.validate(obs,obs.new_fence()))
            for _ in range(100):
                if started.is_set():
                    break
                await asyncio.sleep(0.01)
            assert started.is_set()
            pending.cancel()
            try:
                await pending
            except asyncio.CancelledError:
                pass
            assert not await host.validate(obs,obs.new_fence())
            assert count == 1
            await host.close()
            release.set()
            await asyncio.wait_for(host._pending,timeout=3)
            assert not await host.validate(obs,obs.new_fence())
        finally:
            release.set()
            await host.close()
    asyncio.run(scenario())


def test_optional_media_authorization_wakeup_signals_only_current_teardown():
    import asyncio
    import uuid
    from app.services.telephony.media_hub import SoftphoneClientLink

    class Socket:
        async def close(self, **kwargs):
            pass

        async def send_json(self, payload):
            pass

    async def scenario():
        hub = TelephonyMediaHub()
        sid, bid, audio = [str(uuid.uuid4()) for _ in range(3)]
        signals = []
        def notify():
            signals.append(True)
        hub.attach_authorization_wakeup(notify)
        old = await hub.register_tunnel(business_id=1,pbx_id=10,websocket=Socket())
        replacement = await hub.register_tunnel(business_id=1,pbx_id=10,websocket=Socket())
        socket = Socket()
        await hub.register_client(SoftphoneClientLink(sid,1,10,101,"100",socket))
        assert await hub.ensure_bridge_active(session_id=sid,bridge_id=bid,
                                              audiosocket_uuid=audio,call_id=99)
        before = len(signals)
        await hub.unregister_tunnel(10,old.tunnel_id)
        assert await hub.unregister_client(sid,websocket=Socket()) is None
        assert not await hub.detach_media(sid,business_id=1,pbx_id=10,call_id=98,
            audio_uuid=audio,tunnel_id=replacement.tunnel_id,tunnel_socket=replacement.websocket)
        assert len(signals) == before
        assert await hub.detach_media(sid,business_id=1,pbx_id=10,call_id=99,
            audio_uuid=audio,tunnel_id=replacement.tunnel_id,tunnel_socket=replacement.websocket)
        assert len(signals) == before + 1
        hub.detach_authorization_wakeup(notify)
        await hub.unregister_tunnel(10,replacement.tunnel_id)
        assert len(signals) == before + 1

    asyncio.run(scenario())
