import unittest
from arc_migration_review_inventory import scan_source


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


if __name__ == "__main__":
    unittest.main()
