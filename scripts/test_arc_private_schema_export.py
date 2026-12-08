import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import arc_private_schema_export as export


class PrivateSchemaExportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.archive = self.root / "fixture.input"
        self.archive.write_bytes(b"synthetic test data, not a PostgreSQL archive")
        self.archive.chmod(0o600)
        self.digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.out = self.root / "review"
        self.out.mkdir(mode=0o700)
        env = patch.dict(os.environ, {"ARC_PRIVATE_SCHEMA_REVIEW_CONFIRMED": "1"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def invoke(self):
        return export.export_candidate(self.archive, self.out,
                                       expected_sha=self.digest, restore_bin="/fixture/pg_restore")

    @staticmethod
    def fake_restore(args, **kwargs):
        assert "--dbname" not in args and "-d" not in args
        assert "--file=-" in args
        assert not any(k.startswith("PG") for k in kwargs["env"])
        assert "--no-owner" in args and "--no-acl" in args
        if "--schema-only" in args:
            kwargs["stdout"].write(b"-- synthetic schema fixture\n")
        else:
            assert "--data-only" in args and "--table=alembic_version" in args
            kwargs["stdout"].write(b"-- synthetic revision fixture\n")

    def test_private_candidate_and_manifest(self):
        with patch.object(export.subprocess, "run", side_effect=self.fake_restore) as call:
            result = self.invoke()
        self.assertEqual(call.call_count, 2)
        self.assertEqual(set(p.name for p in result.iterdir()),
                         {"schema.review.sql", "revision.review.sql", "review-manifest.json"})
        receipt = json.loads((result / "review-manifest.json").read_text())
        for name, digest in receipt["files_sha256"].items():
            self.assertEqual(export.sha256(result / name), digest)
        for flag in ("content_reviewed", "safe_to_publish", "migration_authorized", "production_ready"):
            self.assertIs(receipt[flag], False)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in result.iterdir()))

    def test_missing_approval(self):
        os.environ.pop("ARC_PRIVATE_SCHEMA_REVIEW_CONFIRMED")
        with patch.object(export.subprocess, "run") as call:
            with self.assertRaises(ValueError):
                self.invoke()
            call.assert_not_called()

    def test_ci_refused(self):
        os.environ["CI"] = "true"
        with patch.object(export.subprocess, "run") as call:
            with self.assertRaises(ValueError):
                self.invoke()
            call.assert_not_called()

    def test_digest_mismatch_cleanup(self):
        self.digest = "0" * 64
        with patch.object(export.subprocess, "run") as call:
            with self.assertRaises(ValueError):
                self.invoke()
            call.assert_not_called()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_public_output_refused(self):
        self.out.chmod(0o755)
        with patch.object(export.subprocess, "run") as call:
            with self.assertRaises(ValueError):
                self.invoke()
            call.assert_not_called()

    def test_git_worktree_refused(self):
        (self.root / ".git").mkdir()
        with patch.object(export.subprocess, "run") as call:
            with self.assertRaises(ValueError):
                self.invoke()
            call.assert_not_called()

    def test_failed_export_cleanup(self):
        with patch.object(export.subprocess, "run", side_effect=RuntimeError("fixture failure")):
            with self.assertRaises(RuntimeError):
                self.invoke()
        self.assertEqual(list(self.out.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
