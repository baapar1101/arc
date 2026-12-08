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


def alias_conversion_hits(tree):
    """Conservative scope-local alias propagation for JSON conversion candidates.

    Union assignments across branches; no cross-function flow, ordering,
    rebinding or imported helper resolution. Report candidates, not proof.
    """
    scope_types = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    result = set()

    def scope_nodes(root):
        for child in ast.iter_child_nodes(root):
            if isinstance(child, scope_types):
                visit_scope(child)
            else:
                yield child
                yield from scope_nodes(child)

    def visit_scope(root):
        nodes = list(scope_nodes(root))
        assignments = []
        for node in nodes:
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                targets = [node.target]
            else:
                continue
            for target in targets:
                if isinstance(target, ast.Name):
                    assignments.append((target.id, node.value))

        extra_aliases, person_aliases = set(), set()

        def flags(node):
            children = list(ast.walk(node))
            names = {n.id for n in children if isinstance(n, ast.Name)}
            attrs = {n.attr for n in children if isinstance(n, ast.Attribute)}
            strings = {n.value for n in children if isinstance(n, ast.Constant) and isinstance(n.value, str)}
            extra = ("extra_info" in names or "extra_info" in attrs or "extra_info" in strings
                     or bool(names & extra_aliases))
            person = (("person_id" in strings and extra) or bool(names & person_aliases))
            return extra or person, person

        # At most two flags per assigned name; fixed point terminates.
        changed = True
        while changed:
            previous = (len(extra_aliases), len(person_aliases))
            for name, value in assignments:
                extra, person = flags(value)
                if extra:
                    extra_aliases.add(name)
                if person:
                    person_aliases.add(name)
            changed = previous != (len(extra_aliases), len(person_aliases))

        for node in nodes:
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else (
                node.func.id if isinstance(node.func, ast.Name) else "")
            if name not in INTEGER_CALLS:
                continue
            if flags(node)[1]:
                category = "alias_python_int_candidate" if name == "int" else "alias_orm_conversion_candidate"
                result.add((category, node.lineno))

    visit_scope(tree)
    return result


def classify_source(source):
    tree = ast.parse(source)
    hits = alias_conversion_hits(tree)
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
