"""Synthetic AMI correlation and socket capture tests, no actual PBX."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from ami_response_tracker import Action, AmiResponseTracker
from command_journal import CommandJournal
from main import AmiClient


class CorrelationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.journal = CommandJournal(self.tmp.name, base_url="https://ci.example.invalid", business_id=1, pbx_id=2)
        self.tracker = AmiResponseTracker(self.journal)

    def tearDown(self):
        self.journal.close()
        self.tmp.cleanup()

    def register(self, *kinds, cid="ci-1"):
        self.assertEqual(self.journal.claim({"command_id": cid}), "execute")
        actions = [Action(kind) for kind in kinds]
        self.assertTrue(self.tracker.register(cid, actions))
        return actions

    def event(self, action, response="Success", event=None):
        frame = {"ActionID": action.action_id, "Response": response}
        if event:
            frame["Event"] = event
        self.tracker.observe(frame)

    def test_immediate_response_and_unrelated_events(self):
        action, = self.register("PlayDTMF")
        self.tracker.observe({"Response": "Success", "ActionID": "unknown"})
        self.event(action, event="Newchannel")
        self.assertEqual(self.journal.pending_acks(), [])
        self.tracker.observe({"actionid": action.action_id, "response": "Success"})
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))
        self.event(action, response="Error")
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))

    def test_originate_acceptance_is_not_final(self):
        action, = self.register("Originate")
        self.event(action)
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(action, response="Failure", event="OriginateResponse")
        self.assertEqual(self.journal.outcome("ci-1"), (False, "ami_rejected"))

    def test_originate_response_can_arrive_first(self):
        action, = self.register("Originate")
        self.event(action, event="OriginateResponse")
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(action)
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))

    def test_immediate_rejection(self):
        action, = self.register("Redirect")
        self.event(action, response="Error")
        self.assertEqual(self.journal.outcome("ci-1"), (False, "ami_rejected"))

    def test_partial_multi_action_is_quarantined(self):
        first, second = self.register("Setvar", "Redirect")
        self.event(first)
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(second, response="Error")
        self.assertEqual(self.journal.uncertain_count(), 1)
        self.assertEqual(self.journal.pending_acks(), [])

    def test_multi_action_all_confirmed(self):
        first, second = self.register("Hangup", "Hangup")
        self.event(second)
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(first)
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))

    def test_timeout_disconnect_and_late_response(self):
        with patch("ami_response_tracker.time.monotonic", return_value=10):
            first, = self.register("PlayDTMF")
            second, = self.register("Originate", cid="ci-2")
        with patch("ami_response_tracker.time.monotonic", return_value=191):
            self.event(first)
            self.tracker.expire()
        self.assertEqual(self.journal.uncertain_count(), 2)
        self.event(second)
        self.assertEqual(self.journal.pending_acks(), [])
        third, = self.register("Hangup", cid="ci-3")
        self.tracker.disconnect()
        self.event(third)
        self.assertEqual(self.journal.uncertain_count(), 3)

    def test_empty_capture_cannot_claim_success(self):
        self.assertEqual(self.journal.claim({"command_id": "ci-empty"}), "execute")
        self.assertFalse(self.tracker.register("ci-empty", []))
        self.assertEqual(self.journal.uncertain_count(), 1)
        self.assertEqual(self.journal.pending_acks(), [])

    def test_real_socket_capture_and_background_thread_isolation(self):
        ami = AmiClient("localhost", 1, "ci", "ci")
        local, peer = socket.socketpair()
        ami._sock = local
        peer.settimeout(2)
        try:
            ami.begin_capture()
            ami.originate_to_application("Local/100@test", "AudioSocket", "synthetic",
                                         action_id="old-bridge-id")
            worker = threading.Thread(target=lambda: ami.hangup("synthetic"))
            worker.start()
            worker.join(timeout=2)
            self.assertFalse(worker.is_alive())
            ami.play_dtmf("synthetic", "1")
            actions = ami.end_capture()
            self.assertEqual(len(actions), 2)
            self.assertEqual(actions[0].original_id, "old-bridge-id")
            self.assertNotEqual(actions[0].action_id, actions[1].action_id)
            received = b""
            while received.count(b"\r\n\r\n") < 3:
                received += peer.recv(4096)
            for action in actions:
                self.assertIn(("ActionID: " + action.action_id).encode(), received)
            self.assertNotIn(b"ActionID: old-bridge-id", received)
            self.assertEqual(received.count(b"ActionID:"), 2)
            with self.assertRaises(ValueError):
                ami.play_dtmf("synthetic\r\nAction: Hangup", "1")
        finally:
            ami.close()
            peer.close()


if __name__ == "__main__":
    unittest.main()
