"""Exact physical identity and bounded cross-thread admission regression tests."""
import asyncio
import socket
import sys
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from media_multiplex import LocalMember
from media_multiplex_audio import AudioSocketMultiplexBridge
from media_multiplex_transport import MultiplexTransport
from media_audiosocket import AudioSocketServer, AS_PCM, _read_frame


class FakeTransport:
    def __init__(self):
        self.frames = []
        self.stopped = False

    def offer_pcm(self, member, connection, pcm):
        self.frames.append((member, connection, pcm))
        return True

    def member_current(self, member):
        return not self.stopped

    def stop(self):
        self.stopped = True


class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bridge = AudioSocketMultiplexBridge(admit=lambda _: True)
        self.transport = FakeTransport()
        self.bridge.attach_transport(self.transport)
        self.audio_uuid = str(uuid.uuid4())
        self.sockets = []

    def install(self):
        local, peer = socket.socketpair()
        local.settimeout(30)
        peer.settimeout(1)
        self.sockets.extend((local, peer))
        with self.bridge.server._lock:
            self.bridge.server._conns[self.audio_uuid] = local
        member = LocalMember(str(uuid.uuid4()), str(uuid.uuid4()), self.audio_uuid,
                             local, time.monotonic() + 20)
        self.bridge.bind(member)
        return member, peer

    async def asyncTearDown(self):
        self.bridge.close()
        self.bridge.server.stop()
        for sock in self.sockets:
            sock.close()

    async def test_replacement_rejects_queued_old_frame_and_late_hangup(self):
        old, _ = self.install()
        pcm = b"\x01\x00" * 160
        thread = threading.Thread(target=lambda: self.bridge.offer_pcm(
            old.audio_uuid, old.audio_connection, pcm))
        thread.start()
        thread.join()
        self.bridge.unbind(old)
        new, peer = self.install()
        self.bridge._on_hangup(old.audio_uuid, old.audio_connection)
        self.assertTrue(self.bridge.is_audio_current(new))
        self.assertFalse(self.bridge.offer_pcm(old.audio_uuid, old.audio_connection, pcm))
        self.assertFalse(self.bridge.on_pcm(old, pcm))
        self.assertTrue(self.bridge.on_pcm(new, pcm))
        self.assertEqual(_read_frame(peer), (AS_PCM, pcm))
        await asyncio.sleep(0)
        self.assertEqual(self.transport.frames, [])

    async def test_ack_commit_requires_unexpired_exact_socket(self):
        from dataclasses import replace
        old, peer = self.install()
        new = replace(old,expires_at=old.expires_at+10)
        self.assertTrue(self.bridge.is_audio_current(old))
        self.assertFalse(self.bridge.is_audio_current(new))
        wrong = replace(new,audio_connection=object())
        self.assertFalse(self.bridge.commit_renewal(old,wrong))
        self.assertTrue(self.bridge.commit_renewal(old,new))
        self.assertFalse(self.bridge.is_audio_current(old))
        self.assertTrue(self.bridge.is_audio_current(new))
        self.assertFalse(self.bridge.commit_renewal(old,new))
        later = replace(new,expires_at=new.expires_at+10)
        with patch("media_multiplex_audio.time.monotonic",return_value=new.expires_at+0.01):
            self.assertFalse(self.bridge.commit_renewal(new,later))
        self.bridge._on_hangup(new.audio_uuid,new.audio_connection)
        self.assertFalse(self.bridge.commit_renewal(new,later))

    async def test_thread_flood_is_bounded_and_close_drops_pending(self):
        member, _ = self.install()
        pcm = b"\x01\x00"
        def flood():
            for _ in range(100):
                self.bridge.offer_pcm(member.audio_uuid, member.audio_connection, pcm)
        t = threading.Thread(target=flood)
        t.start()
        t.join()
        self.assertEqual(len(self.bridge._queue), 32)
        self.assertEqual(self.bridge.dropped, 68)
        self.assertTrue(self.bridge._scheduled)
        self.bridge.close()
        await asyncio.sleep(0)
        self.assertFalse(self.bridge.offer_pcm(member.audio_uuid, member.audio_connection, pcm))
        self.assertEqual(self.transport.frames, [])

    async def test_thread_forwarding_and_nonblocking_write_failure(self):
        member, _ = self.install()
        pcm = b"\x01\x00"
        t = threading.Thread(target=lambda: self.bridge.offer_pcm(
            member.audio_uuid, member.audio_connection, pcm))
        t.start()
        t.join()
        await asyncio.sleep(0)
        self.assertEqual(self.transport.frames, [(member, member.audio_connection, pcm)])
        with patch("media_audiosocket.os.write", side_effect=BlockingIOError):
            self.assertFalse(self.bridge.on_pcm(member, pcm))
        self.assertTrue(self.bridge.is_audio_current(member))

    async def test_close_before_transport_run_is_permanent(self):
        member, _ = self.install()
        bridge = AudioSocketMultiplexBridge(admit=lambda _: True)
        transport = MultiplexTransport("wss://127.0.0.1:1/media/multiplex",
            ca_file=None, members=[member],
            is_audio_current=bridge.is_audio_current, on_pcm=bridge.on_pcm)
        bridge.attach_transport(transport)
        bridge.close()
        self.assertFalse(transport.ready)
        with self.assertRaises(RuntimeError):
            await transport.run("a" * 43)
        bridge.server.stop()

    async def test_partial_write_shuts_down_exact_stream(self):
        member, peer = self.install()
        with patch("media_audiosocket.os.write", return_value=1):
            self.assertFalse(self.bridge.on_pcm(member, b"\x01\x00"))
        self.assertEqual(peer.recv(1), b"")

    async def test_legacy_and_exact_callbacks_cannot_mix(self):
        with self.assertRaises(ValueError):
            AudioSocketServer(on_pcm=lambda *a: None, on_pcm_exact=lambda *a: None)


if __name__ == "__main__":
    unittest.main()
