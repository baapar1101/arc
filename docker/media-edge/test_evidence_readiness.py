"""Synthetic evidence indexes only; no real infrastructure or credentials."""
import copy
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest

import evidence_readiness as gate

SHA = "a" * 40
SCOPE = "b" * 32
IMAGE = "sha256:" + "c" * 64
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def fixture():
    identity = dict(source_sha=SHA, scope_id=SCOPE, image_id=IMAGE)
    return dict(schema="arc-edge-evidence-v1", target="staging", **identity,
                gates=[dict(gate=name, **identity, observed_at="2026-12-07T12:00:00Z",
                            receipt_sha256=f"{i:064x}", passed=True)
                       for i, name in enumerate(gate.GATES, 1)])


def evaluate(index, **kwargs):
    args = dict(source_sha=SHA, scope_id=SCOPE, image_id=IMAGE, now=NOW)
    return gate.evaluate(index, **(args | kwargs))


class EvidenceTests(unittest.TestCase):
    def test_complete_index_is_not_authorization(self):
        result = evaluate(fixture())
        self.assertTrue(result["evidence_index_complete"])
        for key in ("receipt_contents_verified", "attestation_verified",
                    "live_infrastructure_verified", "deployment_authorized",
                    "production_ready"):
            self.assertIs(result[key], False)
        self.assertNotIn(SCOPE, json.dumps(result))

    def test_each_gate_required(self):
        for i, name in enumerate(gate.GATES):
            with self.subTest(name=name):
                data = fixture()
                data["gates"].pop(i)
                result = evaluate(data)
                self.assertFalse(result["evidence_index_complete"])
                self.assertEqual(result["checks"][name], "missing")

    def test_failed_gate(self):
        data = fixture()
        data["gates"][0]["passed"] = False
        self.assertEqual(evaluate(data)["checks"]["release_ci"], "failed")
        self.assertFalse(evaluate(data)["evidence_index_complete"])

    def test_freshness_each_gate_boundary(self):
        for i, (name, seconds) in enumerate(gate.GATES.items()):
            with self.subTest(name=name):
                data = fixture()
                row = data["gates"][i]
                row["observed_at"] = (NOW - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
                self.assertTrue(evaluate(data)["evidence_index_complete"])
                row["observed_at"] = (NOW - timedelta(seconds=seconds+1)).strftime("%Y-%m-%dT%H:%M:%SZ")
                self.assertEqual(evaluate(data)["checks"][name], "expired")
                self.assertFalse(evaluate(data)["evidence_index_complete"])

    def test_future_evidence_refused(self):
        data = fixture()
        data["gates"][0]["observed_at"] = "2026-12-07T12:00:01Z"
        with self.assertRaises(ValueError):
            evaluate(data)

    def test_wrong_target_or_expected_identity(self):
        for name, value in (("target", "production"), ("source_sha", "f"*40),
                            ("scope_id", "f"*32), ("image_id", "sha256:"+"f"*64)):
            data = fixture()
            data[name] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                evaluate(data)
        with self.assertRaises(ValueError):
            evaluate(fixture(), source_sha="HEAD")

    def test_row_binding_and_strict_fields(self):
        for name, value in (("source_sha", "d"*40), ("scope_id", "d"*32),
                            ("image_id", "sha256:"+"d"*64), ("passed", 1),
                            ("receipt_sha256", "0"*64), ("receipt_sha256", "invalid"),
                            ("observed_at", "2026-12-07T12:00:00+00:00"),
                            ("gate", "unknown"), ("extra", "never-report")):
            data = fixture()
            data["gates"][0][name] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                evaluate(data)

    def test_duplicate_gate_and_receipt(self):
        data = fixture()
        data["gates"].append(copy.deepcopy(data["gates"][0]))
        with self.assertRaises(ValueError):
            evaluate(data)
        data = fixture()
        data["gates"][1]["receipt_sha256"] = data["gates"][0]["receipt_sha256"]
        with self.assertRaises(ValueError):
            evaluate(data)

    def test_strict_json_and_bounded_regular_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.json"
            path.write_text(json.dumps(fixture()))
            self.assertTrue(evaluate(gate.read_index(path))["evidence_index_complete"])
            path.write_text('{"target":"staging","target":"production"}')
            with self.assertRaises(ValueError):
                gate.read_index(path)
            path.write_bytes(b"x" * (gate.MAX_BYTES + 1))
            with self.assertRaises(ValueError):
                gate.read_index(path)
            path.write_text("{}")
            alias = Path(tmp) / "alias"
            alias.symlink_to(path)
            with self.assertRaises(ValueError):
                gate.read_index(alias)
            alias.unlink()
            os.link(path, alias)
            with self.assertRaises(ValueError):
                gate.read_index(path)


if __name__ == "__main__":
    unittest.main()
