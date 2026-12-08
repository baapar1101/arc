#!/usr/bin/env python3
"""Read-only source inventory of potential JSON person_id query dependencies."""
import ast
import json
import re
from collections import Counter
from pathlib import Path

# This is deliberately a candidate finder, not data-flow analysis.
# Never output source expressions, literal values or customer data.
PERSON = re.compile(r"\bperson_id\b", re.I)
EXTRA = re.compile(r"\bextra_info\b", re.I)
SQL_CAST = re.compile(r"\bcast\s*\(|::\s*(?:integer|int4|int|bigint|smallint|numeric)\b", re.I)
JSON_SQL = re.compile(r"->>?|#>>?|jsonb?_extract_path(?:_text)?\s*\(", re.I)
INTEGER_CALLS = {"cast", "try_cast", "as_integer", "as_numeric", "int", "to_number"}


def classify_source(source):
    tree = ast.parse(source)
    hits = set()
    def add(node, category):
        hits.add((category, node.lineno))

    for node in ast.walk(tree):
        if isinstance(node, (ast.Constant, ast.JoinedStr)):
            value = node.value if isinstance(node, ast.Constant) else ast.get_source_segment(source, node)
            if isinstance(value, str) and PERSON.search(value) and EXTRA.search(value) and JSON_SQL.search(value):
                add(node, "raw_sql_json_cast" if SQL_CAST.search(value) else "raw_sql_json_access")
        elif isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and node.slice.value == "person_id":
                value = ast.unparse(node.value)
                if EXTRA.search(value):
                    add(node, "json_subscript")
        elif isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else (
                node.func.id if isinstance(node.func, ast.Name) else "")
            if name in INTEGER_CALLS or name in ("get", "json_extract_path_text", "jsonb_extract_path_text"):
                expression = ast.unparse(node)
                if PERSON.search(expression) and EXTRA.search(expression):
                    if name in INTEGER_CALLS:
                        add(node, "python_int_candidate" if name == "int" else "orm_conversion_candidate")
                    elif name == "get":
                        add(node, "json_get_candidate")
                    else:
                        add(node, "orm_json_extract_candidate")
    # Catch indirect expressions and multiline fragments within a limited
    # lexical window; this may include unrelated lines and comments.
    lines = source.splitlines()
    for i, line in enumerate(lines):
        if not PERSON.search(line):
            continue
        window = "\n".join(lines[max(0, i-3):i+4])
        if EXTRA.search(window) and (SQL_CAST.search(window) or JSON_SQL.search(window)
                                      or re.search(r"\b(?:as_integer|astext|cast|int)\s*\(", window)):
            hits.add(("nearby_conversion_review", i+1))
    return [{"category":category, "line":line} for category,line in sorted(hits)]


def scan_backend(root):
    files = sorted(file for directory in ("app", "adapters")
                   for file in (root/directory).rglob("*.py") if file.is_file())
    if not files:
        raise RuntimeError("Backend source absent")
    counts, matches, unparsed = Counter(), [], []
    for file in files:
        path = file.relative_to(root).as_posix()
        if file.is_symlink():
            unparsed.append({"file":path, "reason":"symlink"})
            continue
        try:
            hits = classify_source(file.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeError) as exc:
            unparsed.append({"file":path,"reason":type(exc).__name__})
            continue
        if hits:
            counts.update(hit["category"] for hit in hits)
            matches.append({"file":path, "hits":hits})
    return {"schema":"arc-person-id-query-inventory-v1",
            "source_files":len(files), "parsed_files":len(files)-len(unparsed),
            "candidate_files":len(matches), "category_hit_counts":dict(sorted(counts.items())),
            "unparsed_files":unparsed, "candidates":matches,
            "complete_dataflow_analysis":False, "application_queries_rewritten":False,
            "live_bootstrap_authorized":False}


if __name__ == "__main__":
    result = scan_backend(Path(__file__).resolve().parent)
    # Emit separate per-file records to avoid truncated giant log lines.
    for candidate in result.pop("candidates"):
        print(json.dumps({"schema":"arc-person-id-query-candidate-v1", **candidate}, sort_keys=True))
    print(json.dumps(result, sort_keys=True))
    if result["unparsed_files"]:
        raise SystemExit(2)
