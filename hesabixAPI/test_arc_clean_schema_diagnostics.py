import unittest

from sqlalchemy import Column, ForeignKey, Index, Integer, MetaData, Table
from arc_clean_schema_rehearsal import foreign_key_issues, index_diff_details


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


if __name__ == "__main__":
    unittest.main()
