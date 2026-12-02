"""Local recovery tests. No AMI, network, or customer information."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from command_journal import CommandJournal


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = self.temp.name
        self.scope = dict(base_url="https://ci.example.invalid", business_id=1, pbx_id=2)
        self.command = {"command_id": "ci-001", "type": "softphone_dtmf", "digit": "1"}

    def tearDown(self):
        self.temp.cleanup()

    def open(self, **changes):
        return CommandJournal(self.directory, **{**self.scope, **changes})

    def test_completed_result_survives_restart_and_ack_loss(self):
        first = self.open()
        try:
            self.assertEqual(first.claim(self.command), "execute")
            first.complete("ci-001", accepted=True, reason="submitted_to_ami")
        finally:
            first.close()
        second = self.open()
        try:
            self.assertEqual(second.claim(self.command), "replay_ack")
            self.assertEqual(second.pending_acks(), [("ci-001", True, "submitted_to_ami")])
            second.mark_acked("ci-001")
            self.assertEqual(second.pending_acks(), [])
            self.assertEqual(second.claim(self.command), "replay_ack")
            self.assertEqual(second.claim({**self.command, "digit": "2"}), "conflict")
        finally:
            second.close()

    def test_abrupt_process_exit_after_claim(self):
        script = """
import os
from command_journal import CommandJournal
j = CommandJournal(os.environ["CI_JOURNAL"], base_url="https://ci.example.invalid", business_id=1, pbx_id=2)
assert j.claim({"command_id":"ci-001","type":"softphone_dtmf","digit":"1"}) == "execute"
os._exit(71)
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=str(APP),
                                env={**os.environ, "CI_JOURNAL": self.directory}, timeout=10)
        self.assertEqual(result.returncode, 71)
        second = self.open()
        try:
            self.assertEqual(second.uncertain_count(), 1)
            self.assertEqual(second.claim(self.command), "uncertain")
            self.assertEqual(second.pending_acks(), [])
            self.assertEqual(second.claim({**self.command, "digit": "2"}), "conflict")
        finally:
            second.close()

    def test_concurrent_local_process_lock_and_scope_isolation(self):
        first = self.open()
        try:
            self.assertEqual(first.claim(self.command), "execute")
            with self.assertRaises(OSError):
                self.open()
            other = self.open(pbx_id=3)
            try:
                self.assertEqual(other.claim(self.command), "execute")
            finally:
                other.close()
        finally:
            first.close()

    def test_uncertain_dispatch_does_not_produce_ack(self):
        j = self.open()
        try:
            self.assertEqual(j.claim(self.command), "execute")
            j.uncertain("ci-001")
            self.assertEqual(j.pending_acks(), [])
            self.assertEqual(j.claim(self.command), "uncertain")
            self.assertEqual(j.uncertain_count(), 1)
        finally:
            j.close()

    def test_rejected_result_and_retry_rotation(self):
        j = self.open()
        try:
            for cid in ("ci-001", "ci-002"):
                self.assertEqual(j.claim({**self.command, "command_id": cid}), "execute")
                j.complete(cid, accepted=False, reason="unsupported_or_invalid")
            self.assertEqual(j.pending_acks(1)[0][0], "ci-001")
            j.defer_ack("ci-001")
            self.assertEqual(j.pending_acks(1)[0][0], "ci-002")
            self.assertEqual(j.outcome("ci-001"), (False, "unsupported_or_invalid"))
        finally:
            j.close()

    def test_invalid_identifier_and_private_permissions(self):
        j = self.open()
        try:
            self.assertEqual(j.claim({**self.command, "command_id": "../bad"}), "conflict")
        finally:
            j.close()
        os.chmod(self.directory, 0o755)
        with self.assertRaises(RuntimeError):
            self.open()


if __name__ == "__main__":
    unittest.main()
