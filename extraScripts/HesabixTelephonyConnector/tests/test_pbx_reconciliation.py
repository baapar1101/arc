"""Synthetic read-only AMI status and journal reconciliation tests."""
from pathlib import Path
import json
import socket
import sys
import tempfile
import threading
import unittest
import uuid

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from bridge_journal import BridgeJournal
from pbx_reconciliation import AmiSnapshotClient, SnapshotError, read_uncertain, reconcile, journal_path, ChannelIdentity, reconcile_channel_groups


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.audio, self.sid, self.bridge = [str(uuid.uuid4()) for _ in range(3)]

    def test_read_only_snapshot_and_repeated_variables(self):
        client_sock, peer = socket.socketpair()
        peer.settimeout(2)
        actions = []
        def serve():
            try:
                buf = b""
                for expected in ("Login", "Status"):
                    while b"\r\n\r\n" not in buf:
                        part = peer.recv(4096)
                        if not part:
                            return
                        buf += part
                    frame, buf = buf.split(b"\r\n\r\n", 1)
                    fields = dict(line.split(": ", 1) for line in frame.decode().split("\r\n"))
                    actions.append(fields["Action"])
                    aid = fields["ActionID"]
                    peer.sendall(("Response: Success\r\nActionID: " + aid + "\r\n\r\n").encode())
                    if expected == "Status":
                        payload = (
                            "Event: Status\r\nActionID: unrelated\r\n\r\n"
                            "Event: Status\r\nActionID: " + aid + "\r\n"
                            "CallerIDNum: synthetic-private\r\n"
                            "Variable: HSX_UUID=" + self.audio + "\r\n"
                            "Variable: HSX_SID=" + self.sid + "\r\n\r\n"
                            "Event: StatusComplete\r\nActionID: " + aid + "\r\nItems: 1\r\n\r\n"
                        ).encode()
                        for i in range(0, len(payload), 13):
                            peer.sendall(payload[i:i+13])
            finally:
                peer.close()
        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        try:
            client = AmiSnapshotClient(client_sock, timeout=3)
            client.login("ci", "ci")
            rows = client.status()
            self.assertEqual(rows, [(self.audio, self.sid)])
            self.assertEqual(actions, ["Login", "Status"])
            self.assertNotIn("synthetic-private", json.dumps(rows))
            with self.assertRaises(SnapshotError):
                client.send({"Action":"Hangup"})
        finally:
            client_sock.close()
            worker.join(3)

    def test_detailed_status_preserves_channel_and_group_identity(self):
        a, b = socket.socketpair()
        try:
            c = AmiSnapshotClient(a, timeout=2)
            c.send = lambda fields: b.sendall((
                "Response: Success\r\nActionID: " + fields["ActionID"] + "\r\n\r\n"
                "Event: Status\r\nActionID: " + fields["ActionID"] + "\r\n"
                "Uniqueid: synthetic.1\r\nLinkedid: synthetic.0\r\n"
                "Variable: HSX_UUID=" + self.audio + "\r\n"
                "Variable: HSX_SID=" + self.sid + "\r\n\r\n"
                "Event: StatusComplete\r\nActionID: " + fields["ActionID"] + "\r\nItems: 1\r\n\r\n"
            ).encode())
            self.assertEqual(c.status(detailed=True), [
                ChannelIdentity(self.audio,self.sid,"synthetic.1","synthetic.0")
            ])
        finally:
            a.close()
            b.close()

    def test_group_report_includes_untagged_related_legs(self):
        records = [(self.audio,self.sid,123,self.bridge)]
        rows = [
            ChannelIdentity(self.audio,self.sid,"id1","group1"),
            ChannelIdentity(None,None,"id2","group1"),
            ChannelIdentity(None,None,"id3","unrelated"),
        ]
        report, = reconcile_channel_groups(records,rows)
        self.assertEqual(report["group_observation"], "related_live_legs_observed")
        self.assertEqual(report["related_channels_observed"], 2)
        self.assertEqual(report["matching_channels"], 1)
        self.assertTrue(report["channel_identity_complete"])
        self.assertFalse(report["pbx_termination_verified"])
        self.assertNotIn("group1",json.dumps(report))
        self.assertNotIn("id2",json.dumps(report))

    def test_group_report_rejects_ambiguity_and_incomplete_identity(self):
        records = [(self.audio,self.sid,123,self.bridge)]
        seed = ChannelIdentity(self.audio,self.sid,"id1","group1")
        for rows, expected in (
            ([seed,ChannelIdentity(str(uuid.uuid4()),None,"id2","group1")],"group_identity_conflict"),
            ([seed,ChannelIdentity(self.audio,self.sid,"id2","group2")],"group_identity_conflict"),
            ([seed,ChannelIdentity(None,None,"id1","group1")],"channel_identity_incomplete"),
            ([seed,ChannelIdentity(None,None,None,"group1")],"channel_identity_incomplete"),
            ([ChannelIdentity(self.audio,self.sid,"id1",None)],"channel_identity_incomplete"),
            ([],"group_not_observed"),
            ([ChannelIdentity(None,None,"id2","group1")],"group_not_observed"),
        ):
            with self.subTest(expected=expected,rows=rows):
                result, = reconcile_channel_groups(records,rows)
                self.assertEqual(result["group_observation"],expected)
                self.assertFalse(result["pbx_termination_verified"])
                self.assertEqual(result["state"],"uncertain")

    def test_mismatched_count_fails_closed(self):
        a, b = socket.socketpair()
        try:
            c = AmiSnapshotClient(a, timeout=2)
            c.send = lambda fields: b.sendall((
                "Response: Success\r\nActionID: " + fields["ActionID"] + "\r\n\r\n"
                "Event: StatusComplete\r\nActionID: " + fields["ActionID"] + "\r\nItems: 1\r\n\r\n"
            ).encode())
            with self.assertRaises(SnapshotError):
                c.status()
        finally:
            a.close()
            b.close()

    def test_incomplete_list_on_disconnect(self):
        a, b = socket.socketpair()
        try:
            c = AmiSnapshotClient(a, timeout=2)
            def send(fields):
                b.sendall(("Response: Success\r\nActionID: " + fields["ActionID"] + "\r\n\r\n").encode())
                b.close()
            c.send = send
            with self.assertRaises(SnapshotError):
                c.status()
        finally:
            a.close()
            b.close()

    def test_exact_partial_and_absent_matches_do_not_change_state(self):
        records = [(self.audio, self.sid, 123, self.bridge)]
        for rows, expected in (
            ([(self.audio,self.sid)], "matching_channels_observed"),
            ([(self.audio,None)], "identity_conflict_or_partial"),
            ([(self.audio,self.sid),(str(uuid.uuid4()),self.sid)], "identity_conflict_or_partial"),
            ([(None,None)], "no_matching_channel_observed"),
            ([], "no_matching_channel_observed"),
        ):
            result, = reconcile(records, rows)
            self.assertEqual(result["observation"], expected)
            self.assertEqual(result["state"], "uncertain")
            self.assertFalse(result["automatic_recovery"])

    def test_journal_is_read_only_and_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = journal_path(tmp, "https://ci.example.invalid", 1, 2)
            self.assertNotEqual(path, journal_path(tmp, "https://ci.example.invalid", 1, 3))
            j = BridgeJournal(str(path))
            j.prepare(self.sid,self.audio,call_id=123,bridge_id=self.bridge)
            j.close()
            j = BridgeJournal(str(path))
            j.close()
            before = path.read_bytes()
            self.assertEqual(read_uncertain(path), [(self.audio,self.sid,123,self.bridge)])
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(SnapshotError):
                read_uncertain(Path(tmp)/"missing.sqlite3")
            self.assertFalse((Path(tmp)/"missing.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
