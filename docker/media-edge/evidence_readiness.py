"""Offline checklist evidence consistency gate; never authorizes deployment.

Inputs are manually reviewed evidence indexes, not authenticated attestations.
No network access, credential reads, subprocesses, or deployment actions.
"""
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import stat
import sys

GATES = {
    "release_ci": 86400,
    "host_inventory": 900,
    "host_pbx_isolation": 900,
    "postgresql_runtime": 3600,
    "redis_isolation": 3600,
    "business_api": 900,
    "container_config": 900,
    "journal_review": 300,
    "connected_preflight": 300,
}
KEYS = {"schema", "target", "source_sha", "scope_id", "image_id", "gates"}
ROW_KEYS = {"gate", "source_sha", "scope_id", "image_id", "observed_at",
            "receipt_sha256", "passed"}
MAX_BYTES = 65536


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def strict_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate JSON key")
        out[key] = value
    return out


def read_index(path):
    path = Path(path)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size > MAX_BYTES):
        raise ValueError("Unsafe evidence index")
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Oversized evidence index")
    return json.loads(data, object_pairs_hook=strict_object)


def evaluate(index, *, source_sha, scope_id, image_id, now=None):
    if (not matches(source_sha, r"[0-9a-f]{40}")
            or not matches(scope_id, r"[0-9a-f]{32}")
            or not matches(image_id, r"sha256:[0-9a-f]{64}")):
        raise ValueError("Independent expected identity required")
    now = datetime.now(timezone.utc) if now is None else now
    if now.tzinfo is None:
        raise ValueError("Timezone-aware reference time required")
    if (not isinstance(index, dict) or set(index) != KEYS
            or index["schema"] != "arc-edge-evidence-v1"
            or index["target"] != "staging"
            or index["source_sha"] != source_sha
            or index["scope_id"] != scope_id
            or index["image_id"] != image_id
            or not isinstance(index["gates"], list)):
        raise ValueError("Unexpected index scope or schema")
    rows = {}
    receipts = set()
    for row in index["gates"]:
        if not isinstance(row, dict) or set(row) != ROW_KEYS:
            raise ValueError("Unexpected evidence record")
        gate = row["gate"]
        if not isinstance(gate, str) or gate not in GATES or gate in rows:
            raise ValueError("Unknown or duplicate gate")
        if (row["source_sha"] != source_sha or row["scope_id"] != scope_id
                or row["image_id"] != image_id or type(row["passed"]) is not bool
                or not matches(row["receipt_sha256"], r"[0-9a-f]{64}")
                or row["receipt_sha256"] == "0" * 64
                or row["receipt_sha256"] in receipts
                or not matches(row["observed_at"], r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")):
            raise ValueError("Invalid evidence identity or field")
        observed = datetime.strptime(row["observed_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        receipts.add(row["receipt_sha256"])
        age = now - observed
        if age < timedelta(0):
            raise ValueError("Future evidence refused")
        rows[gate] = "failed" if not row["passed"] else (
            "expired" if age > timedelta(seconds=GATES[gate]) else "recorded_pass")
    checks = {gate: rows.get(gate, "missing") for gate in GATES}
    return {"schema": "arc-edge-evidence-review-v1", "checks": checks,
            "evidence_index_complete": all(v == "recorded_pass" for v in checks.values()),
            "receipt_contents_verified": False, "attestation_verified": False,
            "live_infrastructure_verified": False, "deployment_authorized": False,
            "production_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--image-id", required=True)
    args = parser.parse_args()
    try:
        result = evaluate(read_index(args.index), source_sha=args.sha,
                          scope_id=args.scope, image_id=args.image_id)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["evidence_index_complete"] else 2
    except Exception:
        print("ARC_EDGE_EVIDENCE_INDEX_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
