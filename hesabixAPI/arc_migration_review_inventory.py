#!/usr/bin/env python3
"""Static migration review inventory; never imports or executes migrations."""
import ast
import json
import re
from collections import Counter
from pathlib import Path

# Conservative candidate search, not a SQL parser or effective-head reconstruction.
PATTERNS = {
    "extension": r"\b(?:CREATE|ALTER|DROP)\s+EXTENSION\b",
    "routine": r"\b(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER|DROP)\s+(?:FUNCTION|PROCEDURE)\b",
    "trigger": r"\b(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER|DROP)\s+(?:CONSTRAINT\s+)?TRIGGER\b",
    "view": r"\b(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER|DROP|REFRESH)\s+(?:MATERIALIZED\s+)?VIEW\b",
    "index": r"\b(?:CREATE\s+(?:UNIQUE\s+)?|ALTER\s+|DROP\s+)INDEX\b",
    "sequence": r"\b(?:CREATE|ALTER|DROP)\s+SEQUENCE\b|\bsetval\s*\(",
    "security": r"\b(?:CREATE|ALTER|DROP)\s+POLICY\b|\b(?:ENABLE|DISABLE|FORCE)\s+ROW\s+LEVEL\s+SECURITY\b|\b(?:GRANT|REVOKE)\s+",
    "data_change": r"\bINSERT\s+INTO\b|\bUPDATE\s+\S+\s+SET\b|\bDELETE\s+FROM\b|\bTRUNCATE\s+",
    "raw_alter_table": r"\bALTER\s+TABLE\b",
}


def scan_source(source):
    tree = ast.parse(source)
    upgrade = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "upgrade"]
    if len(upgrade) != 1:
        raise ValueError("Expected exactly one upgrade function")
    # Scan all executable definitions except downgrade, including helpers
    # and top-level SQL constants. This intentionally over-reports dead code.
    roots = [node for node in tree.body if not
             (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "downgrade")]
    categories = set()
    operations = Counter()
    dynamic = 0
    for root in roots:
        for node in ast.walk(root):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for category, pattern in PATTERNS.items():
                    if re.search(pattern, node.value, re.IGNORECASE):
                        categories.add(category)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "op":
                    operations[name] += 1
                    if name == "bulk_insert":
                        categories.add("data_change")
                    if name in ("create_index", "drop_index"):
                        categories.add("index")
                if name in ("execute", "exec_driver_sql", "text", "bulk_insert"):
                    if not node.args or not isinstance(node.args[0], ast.Constant):
                        dynamic += 1
    if dynamic:
        categories.add("dynamic_sql_or_data_call")
    return {"categories": sorted(categories), "alembic_operations": dict(sorted(operations.items())),
            "dynamic_call_count": dynamic}


def inventory(directory):
    files = sorted(directory.glob("*.py"))
    files = [file for file in files if file.name != "__init__.py"]
    if not files:
        raise RuntimeError("No migration source files")
    results, totals = [], Counter()
    for file in files:
        result = scan_source(file.read_text(encoding="utf-8"))
        totals.update(result["categories"])
        if result["categories"]:
            results.append({"file": file.name, **result})
    return {"schema":"arc-migration-review-inventory-v1", "source_files":len(files),
            "candidate_files":len(results), "category_file_counts":dict(sorted(totals.items())),
            "candidates":results, "historical_schema_equivalence_verified":False,
            "complete_sql_analysis":False, "live_bootstrap_authorized":False}


if __name__ == "__main__":
    print(json.dumps(inventory(Path(__file__).resolve().parent / "migrations" / "versions"),
                     ensure_ascii=True, sort_keys=True))
