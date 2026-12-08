#!/usr/bin/env python3
"""Offline comparison of ARC fixture manifests; never authorizes deployment."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

SCHEMA_CATEGORIES = frozenset({
    "relations", "columns", "constraints", "indexes", "sequences", "enums",
    "routines", "triggers", "views", "policies", "extensions",
})
SECURITY_CATEGORIES = frozenset({
    "database_owners", "schema_owners", "relation_owners", "routine_owners",
    "type_owners", "database_acl", "schema_acl", "relation_acl", "column_acl",
    "routine_acl", "type_acl", "default_acl", "roles", "memberships",
})
REFERENCE_TABLES = frozenset({
    "accounts", "currencies", "notification_event_types", "notification_templates",
    "ai_prompts", "ai_eval_schedule", "ai_skill_packages", "ai_models",
    "support_priorities", "support_sla_policies", "support_plans",
    "marketplace_plugins", "marketplace_plugin_plans", "firewall_rate_policies",
    "fx_rate_providers",
})


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode("utf-8")).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def load(path):
    require(Path(path).stat().st_size <= 32 * 1024 * 1024, "Manifest too large")
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=unique_object)


def validate(manifest):
    require(isinstance(manifest, dict), "Expected manifest object")
    require(isinstance(manifest.get("source_sha"), str)
            and re.fullmatch(r"[0-9a-f]{40}", manifest["source_sha"]) is not None,
            "Invalid source commit")
    for key in ("historical_schema_equivalence_verified", "reference_data_complete",
                "live_bootstrap_authorized"):
        require(manifest.get(key) is False, "Unexpected release assertion")
    schema = manifest["schema"]
    require(schema["format"] == "arc-public-structural-manifest-v1", "Unsupported schema format")
    require(type(schema["postgres_major"]) is int and schema["postgres_major"] >= 16,
            "Unsupported PostgreSQL version")
    objects = schema["objects"]
    require(set(objects) == SCHEMA_CATEGORIES, "Incomplete structural inventory")
    for name, rows in objects.items():
        require(isinstance(rows, list) and all(isinstance(row, list) for row in rows),
                "Invalid structural rows")
        require(rows == sorted(rows, key=canonical), "Noncanonical structural rows")
    require(schema["counts"] == {k: len(v) for k, v in objects.items()}, "Structural count mismatch")
    require(schema["category_sha256"] == {k: digest(v) for k, v in objects.items()},
            "Structural category digest mismatch")
    payload = {k: schema[k] for k in ("format", "postgres_major", "objects")}
    require(schema["sha256"] == digest(payload), "Structural digest mismatch")
    ref = manifest["reference_values"]
    require(ref["format"] == "arc-fixture-reference-values-v1", "Unsupported reference format")
    tables = ref["tables"]
    require(set(tables) == REFERENCE_TABLES, "Incomplete reference inventory")
    for row in tables.values():
        require(isinstance(row, dict) and set(row) == {"count", "sha256"}
                and type(row["count"]) is int and row["count"] >= 0
                and isinstance(row["sha256"], str)
                and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is not None,
                "Invalid reference table summary")
    require(ref["sha256"] == digest({"format": ref["format"], "tables": tables}),
            "Reference summary digest mismatch")
    counts = {k: v["count"] for k, v in tables.items()}
    require(manifest["unified_reference_table_counts"] == counts, "Reference count mismatch")
    candidate = manifest["unified_reference_candidate_rows"]
    synthetic = manifest["unified_reference_synthetic_dependency_rows"]
    require(type(candidate) is int and candidate >= 0 and type(synthetic) is int
            and synthetic >= 0 and candidate + synthetic == sum(counts.values()),
            "Reference totals mismatch")
    if "security" in manifest:
        security = manifest["security"]
        require(security["format"] == "arc-fixture-security-manifest-v1", "Unsupported security format")
        objects = security["objects"]
        require(set(objects) == SECURITY_CATEGORIES, "Incomplete security inventory")
        for rows in objects.values():
            require(isinstance(rows, list) and all(isinstance(row, list) for row in rows),
                    "Invalid security rows")
            require(rows == sorted(rows, key=canonical), "Noncanonical security rows")
        require(security["counts"] == {k:len(v) for k,v in objects.items()},
                "Security count mismatch")
        require(security["category_sha256"] == {k:digest(v) for k,v in objects.items()},
                "Security category digest mismatch")
        require(security["sha256"] == digest({"format":security["format"],"objects":objects}),
                "Security digest mismatch")
    return manifest


def compare(left, right):
    validate(left)
    validate(right)
    a, b = left["schema"], right["schema"]
    require(a["postgres_major"] == b["postgres_major"], "PostgreSQL major mismatch")
    structural = {}
    for name in sorted(SCHEMA_CATEGORIES):
        if a["category_sha256"][name] != b["category_sha256"][name]:
            old = Counter(map(canonical, a["objects"][name]))
            new = Counter(map(canonical, b["objects"][name]))
            structural[name] = {"before": a["counts"][name], "after": b["counts"][name],
                                "removed_rows": sum((old-new).values()),
                                "added_rows": sum((new-old).values())}
    require(("security" in left) == ("security" in right), "Security scope mismatch")
    security_compared = "security" in left
    security = {}
    if security_compared:
        sa, sb = left["security"], right["security"]
        for name in sorted(SECURITY_CATEGORIES):
            if sa["category_sha256"][name] != sb["category_sha256"][name]:
                old = Counter(map(canonical, sa["objects"][name]))
                new = Counter(map(canonical, sb["objects"][name]))
                security[name] = {"before":sa["counts"][name],"after":sb["counts"][name],
                                  "removed_rows":sum((old-new).values()),
                                  "added_rows":sum((new-old).values())}
    reference = {}
    for name in sorted(REFERENCE_TABLES):
        old = left["reference_values"]["tables"][name]
        new = right["reference_values"]["tables"][name]
        if old != new:
            reference[name] = {"before": old["count"], "after": new["count"],
                               "digest_changed": old["sha256"] != new["sha256"]}
    composition = {
        key: {"before": left[key], "after": right[key]}
        for key in ("unified_reference_candidate_rows", "unified_reference_synthetic_dependency_rows")
        if left[key] != right[key]
    }
    return {
        "format": "arc-fixture-manifest-comparison-v1",
        "left_source_sha": left["source_sha"], "right_source_sha": right["source_sha"],
        "postgres_major": a["postgres_major"],
        "structural_differences": structural, "reference_differences": reference,
        "composition_differences": composition,
        "security_scope_compared": security_compared,
        "security_differences": security,
        "matching_reviewed_scope": not (structural or reference or composition or security),
        "effective_runtime_access_verified": False,
        "historical_schema_equivalence_verified": False,
        "reference_data_complete": False, "live_bootstrap_authorized": False,
        "reference_leaf_digests_independently_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left")
    parser.add_argument("right")
    args = parser.parse_args()
    try:
        result = compare(load(args.left), load(args.right))
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        print(json.dumps({"error": "invalid or incompatible manifest",
                          "live_bootstrap_authorized": False}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["matching_reviewed_scope"] else 1


if __name__ == "__main__":
    sys.exit(main())
