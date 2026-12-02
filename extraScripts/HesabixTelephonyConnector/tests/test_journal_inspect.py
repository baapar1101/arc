"""Offline journal inspection must never create files or change recovery state."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
import uuid

APP=Path(__file__).resolve().parents[1]/"app"
sys.path.insert(0,str(APP))
from command_journal import CommandJournal,journal_scope
from bridge_journal import BridgeJournal
from journal_inspect import inspect


class OfflineInspectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.scope=dict(base_url="https://ci.example.invalid",business_id=1,pbx_id=2)
        self.db=self.root/(journal_scope(**self.scope)+".sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self):
        return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()}

    def ledgers(self):
        cmd=CommandJournal(self.root,**self.scope)
        try:
            bridge=BridgeJournal(str(self.db))
        except BaseException:
            cmd.close()
            raise
        return cmd,bridge

    def test_uninitialized_never_creates_files(self):
        self.assertEqual(inspect(self.root,**self.scope)["status"],"uninitialized")
        self.assertEqual(self.snapshot(),{})

    def test_crash_leftovers_remain_byte_identical_and_ids_opt_in(self):
        cmd,bridge=self.ledgers()
        sid,audio=str(uuid.uuid4()),str(uuid.uuid4())
        try:
            self.assertEqual(cmd.claim({"command_id":"uncertain-1"}),"execute")
            self.assertEqual(cmd.claim({"command_id":"complete-1"}),"execute")
            cmd.complete("complete-1",accepted=True,reason="ami_confirmed")
            self.assertTrue(bridge.prepare(sid,audio,call_id=123))
            self.assertTrue(bridge.activate(sid,audio))
            with self.assertRaises(OSError):
                inspect(self.root,**self.scope)
        finally:
            bridge.close()
            cmd.close()
        before=self.snapshot()
        report=inspect(self.root,**self.scope)
        self.assertEqual(report["status"],"review_required")
        self.assertEqual(report["commands"]["executing"],1)
        self.assertEqual(report["bridges"]["active"],1)
        self.assertEqual(report["completed_ack_pending"],1)
        self.assertNotIn("command_review_sample",report)
        detailed=inspect(self.root,**self.scope,show_identities=True,limit=1)
        self.assertEqual(detailed["command_review_sample"][0]["command_id"],"uncertain-1")
        self.assertEqual(detailed["bridge_review_sample"][0]["audio_uuid"],audio)
        self.assertEqual(before,self.snapshot())
        cmd,bridge=self.ledgers()
        try:
            self.assertEqual(cmd.uncertain_count(),1)
            self.assertEqual(bridge.uncertain_count(),1)
            self.assertEqual(cmd.claim({"command_id":"uncertain-1"}),"uncertain")
        finally:
            bridge.close()
            cmd.close()

    def test_clean_ended_and_completed_pending_ack_not_uncertain(self):
        cmd,bridge=self.ledgers()
        sid,audio=str(uuid.uuid4()),str(uuid.uuid4())
        try:
            cmd.claim({"command_id":"ci"})
            cmd.complete("ci",accepted=True,reason="ami_confirmed")
            self.assertTrue(bridge.prepare(sid,audio))
            self.assertTrue(bridge.terminate(sid,audio))
        finally:
            bridge.close()
            cmd.close()
        before=self.snapshot()
        report=inspect(self.root,**self.scope)
        self.assertEqual(report["status"],"no_unresolved_effects")
        self.assertEqual(report["completed_ack_pending"],1)
        self.assertFalse(report["production_ready"])
        self.assertEqual(before,self.snapshot())

    def test_refuse_partial_schema_unsafe_permissions_symlink_and_sidecar(self):
        cmd=CommandJournal(self.root,**self.scope)
        cmd.close()
        with self.assertRaises(Exception):
            inspect(self.root,**self.scope)
        cmd,bridge=self.ledgers()
        bridge.close()
        cmd.close()
        hot=Path(str(self.db)+"-journal")
        hot.write_bytes(b"do not recover")
        with self.assertRaises(RuntimeError):
            inspect(self.root,**self.scope)
        self.assertEqual(hot.read_bytes(),b"do not recover")
        hot.unlink()
        os.chmod(self.db,0o644)
        with self.assertRaises(RuntimeError):
            inspect(self.root,**self.scope)
        os.chmod(self.db,0o600)
        actual=self.root/"renamed.sqlite3"
        self.db.rename(actual)
        self.db.symlink_to(actual)
        with self.assertRaises(RuntimeError):
            inspect(self.root,**self.scope)


if __name__=="__main__":
    unittest.main()
