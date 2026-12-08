import unittest

from sqlalchemy import Column, ForeignKey, ForeignKeyConstraint, Index, Integer, MetaData, Table
from arc_clean_schema_rehearsal import foreign_key_issues, index_diff_details, reviewed_seed_body, expected_fk_signatures, fk_signature_differences, server_default_diff_details


class ForeignKeyDiagnosticsTests(unittest.TestCase):
    def test_resolved_reference(self):
        metadata = MetaData()
        Table("parent", metadata, Column("id", Integer, primary_key=True))
        Table("child", metadata, Column("parent_id", Integer, ForeignKey("parent.id")))
        self.assertEqual(foreign_key_issues(metadata), [])

    def test_reports_all_missing_tables(self):
        metadata = MetaData()
        Table("child", metadata,
              Column("first_id", Integer, ForeignKey("missing_one.id")),
              Column("second_id", Integer, ForeignKey("missing_two.id")))
        self.assertEqual(foreign_key_issues(metadata), [
            {"source_table": "child", "source_column": "first_id",
             "target": "missing_one.id", "error": "NoReferencedTableError"},
            {"source_table": "child", "source_column": "second_id",
             "target": "missing_two.id", "error": "NoReferencedTableError"},
        ])

    def test_reports_missing_column(self):
        metadata = MetaData()
        Table("parent", metadata, Column("id", Integer, primary_key=True))
        Table("child", metadata, Column("parent_id", Integer, ForeignKey("parent.absent")))
        self.assertEqual(foreign_key_issues(metadata), [
            {"source_table": "child", "source_column": "parent_id",
             "target": "parent.absent", "error": "NoReferencedColumnError"},
        ])


class IndexDiagnosticsTests(unittest.TestCase):
    def test_index_details(self):
        metadata = MetaData()
        table = Table("items", metadata, Column("id", Integer))
        index = Index("ix_items_id", table.c.id, unique=True)
        self.assertEqual(index_diff_details([("add_index", index)]), [
            {"kind": "add_index", "table": "items", "index": "ix_items_id",
             "columns": ["id"], "unique": True, "expression_count": 1},
        ])

    def test_nested_diffs_and_redaction(self):
        metadata = MetaData()
        table = Table("items", metadata, Column("id", Integer))
        index = Index("not a safe identifier", table.c.id)
        result = index_diff_details([[("remove_index", index)], ("other", object())])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["index"], "<unavailable>")
        self.assertEqual(result[0]["kind"], "remove_index")


class ReferenceSeedTests(unittest.TestCase):
    def test_reviewed_seed_transaction_wrapping(self):
        from pathlib import Path
        data = (Path(__file__).resolve().parent / "scripts" / "arc_staging_reference_seed.sql").read_bytes()
        body = reviewed_seed_body(data)
        self.assertNotIn("BEGIN;", body)
        self.assertNotIn("COMMIT;", body)
        self.assertIn("INSERT INTO currencies", body)
        self.assertIn("INSERT INTO accounts", body)

    def test_modified_seed_refused(self):
        with self.assertRaisesRegex(RuntimeError, "blob mismatch"):
            reviewed_seed_body(b"BEGIN;\nSELECT 1;\nCOMMIT;\n")


class CatalogForeignKeyContractTests(unittest.TestCase):
    def signatures(self):
        metadata = MetaData()
        Table("parent", metadata, Column("a", Integer, primary_key=True),
              Column("b", Integer, primary_key=True))
        Table("child", metadata, Column("x", Integer), Column("y", Integer),
              ForeignKeyConstraint(["x", "y"], ["parent.a", "parent.b"],
                                   ondelete="CASCADE", onupdate="RESTRICT",
                                   match="FULL", deferrable=True, initially="DEFERRED"))
        return expected_fk_signatures(metadata)

    def test_composite_order_and_actions(self):
        self.assertEqual(self.signatures(), [
            ("public", "child", ("x", "y"), "public", "parent", ("a", "b"),
             "RESTRICT", "CASCADE", "FULL", True, True, True),
        ])

    def test_exact_match_and_missing_duplicate(self):
        sig = self.signatures()
        self.assertEqual(fk_signature_differences(sig, sig), ([], []))
        self.assertEqual(fk_signature_differences(sig, []), (sig, []))
        self.assertEqual(fk_signature_differences(sig, sig + sig), ([], sig))

    def test_reversed_composite_and_unvalidated_detected(self):
        sig = self.signatures()[0]
        changed = sig[:5] + (("b", "a"),) + sig[6:]
        unvalidated = sig[:-1] + (False,)
        for actual in (changed, unvalidated, sig[:7] + ("NO ACTION",) + sig[8:]):
            self.assertEqual(fk_signature_differences([sig], [actual]), ([sig], [actual]))


class ServerDefaultDiagnosticsTests(unittest.TestCase):
    def test_nested_default_diff_identifiers_only(self):
        diffs = [[("modify_default", None, "items", "created_at", {},
                   "old-expression", "new-expression")],
                 ("add_index", object())]
        self.assertEqual(server_default_diff_details(diffs), [
            {"schema": "public", "table": "items", "column": "created_at"},
        ])

    def test_redacts_non_identifier_and_empty_results(self):
        self.assertEqual(server_default_diff_details([]), [])
        diffs = [("modify_default", "public", "not safe", "value", {}, "old", "new")]
        self.assertEqual(server_default_diff_details(diffs), [
            {"schema": "public", "table": "<unavailable>", "column": "value"},
        ])


if __name__ == "__main__":
    unittest.main()
