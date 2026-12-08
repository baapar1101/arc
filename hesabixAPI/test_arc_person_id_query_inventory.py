import tempfile
import unittest
from pathlib import Path
from arc_person_id_query_inventory import classify_source, scan_backend


class PersonIdInventoryTests(unittest.TestCase):
    def categories(self, source):
        return {hit["category"] for hit in classify_source(source)}

    def test_raw_sql_and_multiline(self):
        source = """query = '''SELECT CAST(extra_info::jsonb->>'person_id'
        AS integer) FROM documents'''"""
        self.assertIn("raw_sql_json_cast", self.categories(source))

    def test_orm_conversion_and_python_conversion(self):
        source = """
a = cast(Document.extra_info["person_id"].astext, Integer)
b = int(document.extra_info.get("person_id"))
c = Document.extra_info["person_id"].as_integer()
"""
        categories = self.categories(source)
        self.assertTrue({"orm_conversion_candidate", "python_int_candidate",
                         "json_subscript", "json_get_candidate"} <= categories)

    def test_unrelated_columns_not_classified_as_json(self):
        self.assertEqual(classify_source("value = int(document.person_id)"), [])

    def test_alias_jsonb_cast_matches_real_consumer_pattern(self):
        source = """
def search():
    _jb = cast(Document.extra_info, JSONB)
    alias = _jb
    pid_expr = cast(alias["person_id"].astext, Integer)
"""
        self.assertIn("alias_orm_conversion_candidate", self.categories(source))

    def test_alias_python_conversion_and_fixed_point(self):
        source = """
def read():
    pid = extra.get("person_id")
    extra = document.extra_info
    value = int(pid)
"""
        self.assertIn("alias_python_int_candidate", self.categories(source))

    def test_alias_does_not_leak_between_functions(self):
        source = """
def first():
    payload = Document.extra_info
def second(payload):
    return cast(payload["person_id"].astext, Integer)
"""
        self.assertNotIn("alias_orm_conversion_candidate", self.categories(source))

    def test_scope_and_unparsed_reporting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/"app").mkdir()
            (root/"adapters").mkdir()
            (root/"app"/"sample.py").write_text('v = int(extra_info["person_id"])')
            (root/"adapters"/"broken.py").write_text("def :")
            (root/"outside.py").write_text('v = int(extra_info["person_id"])')
            result = scan_backend(root)
            self.assertEqual(result["source_files"], 2)
            self.assertEqual(result["parsed_files"], 1)
            self.assertEqual(result["candidate_files"], 1)
            self.assertEqual(result["unparsed_files"], [{"file":"adapters/broken.py","reason":"SyntaxError"}])


if __name__ == "__main__":
    unittest.main()
