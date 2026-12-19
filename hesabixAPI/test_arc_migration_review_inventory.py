import unittest
from arc_migration_review_inventory import scan_source, reference_review
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from hashlib import sha1


class MigrationInventoryTests(unittest.TestCase):
    def test_candidates_and_downgrade_exclusion(self):
        result = scan_source('''
def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index("ix_test", "items", ["id"])
def downgrade():
    op.execute("DROP VIEW old_view")
''')
        self.assertEqual(result["categories"], ["extension", "index"])
        self.assertEqual(result["alembic_operations"], {"create_index":1, "execute":1})

    def test_helpers_and_dynamic_sql(self):
        result = scan_source('''
SQL = "INSERT INTO accounts VALUES (1)"
def helper(conn):
    conn.execute(sa.text(SQL))
def upgrade():
    helper(op.get_bind())
''')
        self.assertIn("data_change", result["categories"])
        self.assertIn("dynamic_sql_or_data_call", result["categories"])

    def test_missing_upgrade_refused(self):
        with self.assertRaises(ValueError):
            scan_source("def downgrade(): pass")


    def test_reference_review_source_drift_and_coverage(self):
        data = b"def upgrade(): pass\n"
        fingerprint = sha1(b"blob " + str(len(data)).encode("ascii") + b"\x00" + data).hexdigest()
        mapping = {"reviewed.py":("global_candidate","accounts",fingerprint)}
        candidates = [{"file":"reviewed.py","categories":["data_change"]}]
        with TemporaryDirectory() as directory, patch(
            "arc_migration_review_inventory.REFERENCE_REVIEW", mapping
        ):
            root = Path(directory)
            file = root / "reviewed.py"
            file.write_bytes(data)
            result = reference_review(root,candidates)
            self.assertTrue(result["triage_current"])
            self.assertEqual(result["disposition_counts"], {"global_candidate":1})
            self.assertFalse(result["reference_data_complete"])
            self.assertFalse(result["live_bootstrap_authorized"])
            file.write_bytes(data+b"# drift")
            result = reference_review(root,candidates)
            self.assertFalse(result["triage_current"])
            self.assertEqual(result["changed_sources"], ["reviewed.py"])
            result = reference_review(root,[{"file":"unknown.py","categories":["data_change"]}])
            self.assertFalse(result["triage_current"])
            self.assertEqual(result["missing_sources"], ["reviewed.py"])
            self.assertEqual(result["unreviewed_sources"], ["unknown.py"])


if __name__ == "__main__":
    unittest.main()
