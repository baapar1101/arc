"""Receipt integrity tests using disposable private directories and synthetic data."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

import receipt_integrity as gate
from test_evidence_readiness import fixture, SHA, SCOPE, IMAGE, NOW


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.index = fixture()
        for row in self.index["gates"]:
            self.write_receipt(row)
        self.write_index()

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        path.chmod(0o600)
        return hashlib.sha256(data).hexdigest()

    def write_receipt(self, row, **changes):
        value = {k: v for k, v in row.items() if k != "receipt_sha256"}
        value.update(schema=gate.RECEIPT_SCHEMA, target="staging")
        value.update(changes)
        row["receipt_sha256"] = self.write(row["gate"] + ".json", json.dumps(value).encode())

    def write_index(self):
        self.index_digest = self.write("index.json", json.dumps(self.index).encode())

    def verify(self, **changes):
        args = dict(expected_index_sha256=self.index_digest, source_sha=SHA,
                    scope_id=SCOPE, image_id=IMAGE, now=NOW)
        return gate.verify(self.root, **(args | changes))

    def test_complete_files_do_not_authorize_start(self):
        result = self.verify()
        for key in ("receipt_file_integrity_verified", "receipt_envelope_verified",
                    "independent_index_digest_matched", "evidence_index_complete"):
            self.assertIs(result[key], True)
        for key in ("receipt_contents_verified", "attestation_verified",
                    "live_infrastructure_verified", "deployment_authorized", "production_ready"):
            self.assertIs(result[key], False)

    def test_changed_receipt_refused(self):
        self.write("release_ci.json", b"tampered")
        with self.assertRaises(ValueError):
            self.verify()

    def test_independent_index_digest_required(self):
        self.write_receipt(self.index["gates"][0], passed=False)
        self.write("index.json", json.dumps(self.index).encode())
        with self.assertRaises(ValueError):
            self.verify()

    def test_matching_digest_but_wrong_envelope_refused(self):
        for change in ({"passed": 1}, {"source_sha": "e"*40},
                       {"target": "production"}, {"extra": "unexpected"}):
            with self.subTest(change=change):
                self.write_receipt(self.index["gates"][0], **change)
                self.write_index()
                with self.assertRaises(ValueError):
                    self.verify()

    def test_expired_and_failed_receipts_remain_incomplete(self):
        row = self.index["gates"][0]
        row["observed_at"] = "2026-12-05T12:00:00Z"
        row2 = self.index["gates"][1]
        row2["passed"] = False
        self.write_receipt(row)
        self.write_receipt(row2)
        self.write_index()
        result = self.verify()
        self.assertTrue(result["receipt_file_integrity_verified"])
        self.assertFalse(result["evidence_index_complete"])
        self.assertEqual(result["checks"]["release_ci"], "expired")
        self.assertEqual(result["checks"]["host_inventory"], "failed")

    def test_extra_and_missing_files_refused(self):
        self.write("unexpected", b"unexpected")
        with self.assertRaises(ValueError):
            self.verify()
        (self.root / "unexpected").unlink()
        (self.root / "release_ci.json").unlink()
        with self.assertRaises(ValueError):
            self.verify()

    def test_symlink_hardlink_fifo_and_public_mode_refused(self):
        path = self.root / "release_ci.json"
        original = path.read_bytes()
        for kind in ("symlink", "hardlink", "fifo", "public"):
            with self.subTest(kind=kind):
                path.unlink()
                if kind == "symlink":
                    path.symlink_to(self.root / "host_inventory.json")
                elif kind == "hardlink":
                    os.link(self.root / "host_inventory.json", path)
                elif kind == "fifo":
                    os.mkfifo(path)
                else:
                    self.write(path.name, original)
                    path.chmod(0o644)
                with self.assertRaises((ValueError, OSError)):
                    self.verify()
                path.unlink()
                self.write(path.name, original)

    def test_oversized_receipt_refused(self):
        self.write("release_ci.json", b"x" * (gate.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            self.verify()

    def test_public_directory_refused(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
