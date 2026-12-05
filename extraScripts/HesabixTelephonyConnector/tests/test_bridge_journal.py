"""Isolated bridge journal and AudioSocket identity tests."""
from pathlib import Path
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from bridge_journal import BridgeJournal
from media_audiosocket import AudioSocketServer, AS_UUID, AS_PCM, AS_HANGUP, _write_frame


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "ci.sqlite3")
        self.sid, self.audio, self.bridge = [str(uuid.uuid4()) for _ in range(3)]

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_identity_replay_and_collision(self):
        j = BridgeJournal(self.path)
        try:
            self.assertTrue(j.prepare(self.sid, self.audio, call_id=1))
            self.assertTrue(j.prepare(self.sid, self.audio, call_id=1, bridge_id=self.bridge))
            self.assertFalse(j.prepare(self.sid, self.audio, call_id=2))
            self.assertFalse(j.prepare(self.sid, self.audio, bridge_id=str(uuid.uuid4())))
            self.assertFalse(j.prepare(str(uuid.uuid4()), self.audio))
            self.assertFalse(j.prepare(str(uuid.uuid4()), str(uuid.uuid4()), bridge_id=self.bridge))
            self.assertFalse(j.prepare(self.sid, str(uuid.uuid4())))
            self.assertTrue(j.activate(self.sid, self.audio))
            self.assertFalse(j.activate(str(uuid.uuid4()), self.audio))
        finally:
            j.close()

    def test_restart_never_restores_active_bridge(self):
        j = BridgeJournal(self.path)
        j.prepare(self.sid, self.audio)
        j.activate(self.sid, self.audio)
        j.close()
        j = BridgeJournal(self.path)
        try:
            self.assertEqual(j.state(self.audio), "uncertain")
            self.assertEqual(j.uncertain_count(), 1)
            self.assertFalse(j.prepare(self.sid, self.audio))
            self.assertFalse(j.activate(self.sid, self.audio))
            self.assertFalse(j.prepare(self.sid, str(uuid.uuid4())))
            self.assertTrue(j.prepare(str(uuid.uuid4()), str(uuid.uuid4())))
        finally:
            j.close()

    def test_abrupt_exit_quarantines_prepared_bridge(self):
        script = """
import os
from bridge_journal import BridgeJournal
j = BridgeJournal(os.environ["CI_DB"])
assert j.prepare(os.environ["CI_SID"], os.environ["CI_AUDIO"])
os._exit(72)
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=str(APP),
                                env={**os.environ, "CI_DB":self.path, "CI_SID":self.sid, "CI_AUDIO":self.audio}, timeout=10)
        self.assertEqual(result.returncode, 72)
        j = BridgeJournal(self.path)
        try:
            self.assertEqual(j.state(self.audio), "uncertain")
            self.assertFalse(j.prepare(self.sid, self.audio))
        finally:
            j.close()

    def test_ended_uuid_cannot_be_reused(self):
        j = BridgeJournal(self.path)
        try:
            self.assertTrue(j.prepare(self.sid, self.audio))
            self.assertTrue(j.terminate(self.sid, self.audio))
            self.assertFalse(j.prepare(self.sid, self.audio))
            self.assertFalse(j.activate(self.sid, self.audio))
            self.assertTrue(j.prepare(self.sid, str(uuid.uuid4())))
        finally:
            j.close()

    def test_audio_admission_duplicate_and_cleanup(self):
        ready = threading.Event()
        received = threading.Event()
        hangups = []
        frames = []
        def pcm(sid, payload):
            frames.append((sid, payload))
            received.set()
        server = AudioSocketServer(admit=lambda value: value == self.audio,
                                  on_connect=lambda _: ready.set(),
                                  on_pcm=pcm, on_hangup=hangups.append)
        pairs = [socket.socketpair() for _ in range(3)]
        threads = []
        try:
            for conn, peer in pairs:
                peer.settimeout(2)
                t = threading.Thread(target=server._handle_conn, args=(conn, "synthetic"), daemon=True)
                t.start()
                threads.append(t)
            _write_frame(pairs[0][1], AS_UUID, uuid.UUID(self.audio).bytes)
            self.assertTrue(ready.wait(2))
            _write_frame(pairs[1][1], AS_UUID, uuid.UUID(self.audio).bytes)
            threads[1].join(2)
            self.assertFalse(threads[1].is_alive())
            _write_frame(pairs[2][1], AS_UUID, uuid.uuid4().bytes)
            threads[2].join(2)
            self.assertFalse(threads[2].is_alive())
            self.assertEqual(hangups, [])
            self.assertTrue(server.has_connection(self.audio))
            _write_frame(pairs[0][1], AS_PCM, b"\x01\x00")
            self.assertTrue(received.wait(2))
            self.assertEqual(frames, [(self.audio, b"\x01\x00")])
            _write_frame(pairs[0][1], AS_HANGUP)
            threads[0].join(2)
            self.assertFalse(threads[0].is_alive())
            self.assertEqual(hangups, [self.audio])
            self.assertFalse(server.has_connection(self.audio))
        finally:
            for conn, peer in pairs:
                conn.close()
                peer.close()
            for t in threads:
                t.join(2)


if __name__ == "__main__":
    unittest.main()
