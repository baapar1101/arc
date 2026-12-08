import unittest

from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table
from arc_clean_schema_rehearsal import foreign_key_issues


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


if __name__ == "__main__":
    unittest.main()
