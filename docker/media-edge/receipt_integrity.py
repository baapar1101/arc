"""Offline integrity check of reviewed Media Edge evidence records.

Checks actual bytes and strict receipt envelopes against an independently
reviewed index digest. Not authentication of an observer or of live services.
Never starts a service or reads operational configuration/credentials.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

from evidence_readiness import GATES, MAX_BYTES, evaluate, matches, strict_object

INDEX_NAME = "index.json"
RECEIPT_SCHEMA = "arc-edge-reviewed-receipt-v1"


def _read_at(directory_fd, name):
    # No symlink following, FIFO blocking, or check-then-open pathname race.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = os.open(name, flags, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(handle.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_uid != os.geteuid() or before.st_mode & 0o077
                or not 0 < before.st_size <= MAX_BYTES):
            raise ValueError("Unsafe private evidence file")
        data = handle.read(MAX_BYTES + 1)
        after = os.fstat(handle.fileno())
        if (len(data) != before.st_size or len(data) > MAX_BYTES
                or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                or after.st_nlink != 1):
            raise ValueError("Evidence file changed during read")
        return data


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(directory, *, expected_index_sha256, source_sha, scope_id, image_id, now=None):
    if not matches(expected_index_sha256, r"[0-9a-f]{64}"):
        raise ValueError("Independently reviewed index digest required")
    directory = Path(directory)
    if not directory.is_absolute() or directory.resolve() != directory:
        raise ValueError("Canonical absolute evidence directory required")
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("Private evidence directory required")
        expected_names = {INDEX_NAME} | {gate + ".json" for gate in GATES}
        if set(os.listdir(fd)) != expected_names:
            raise ValueError("Exact evidence file inventory required")
        raw = _read_at(fd, INDEX_NAME)
        if _digest(raw) != expected_index_sha256:
            raise ValueError("Index digest mismatch")
        index = json.loads(raw, object_pairs_hook=strict_object)
        result = evaluate(index, source_sha=source_sha, scope_id=scope_id,
                          image_id=image_id, now=now)
        rows = {row["gate"]: row for row in index["gates"]}
        if set(rows) != set(GATES):
            raise ValueError("Missing indexed receipt")
        for gate, row in rows.items():
            raw = _read_at(fd, gate + ".json")
            if _digest(raw) != row["receipt_sha256"]:
                raise ValueError("Receipt digest mismatch")
            actual = json.loads(raw, object_pairs_hook=strict_object)
            expected = {k: v for k, v in row.items() if k != "receipt_sha256"}
            expected.update(schema=RECEIPT_SCHEMA, target="staging")
            if (not isinstance(actual, dict) or set(actual) != set(expected)
                    or type(actual["passed"]) is not bool or actual != expected):
                raise ValueError("Receipt envelope mismatch")
        if set(os.listdir(fd)) != expected_names:
            raise ValueError("Evidence inventory changed during review")
        result.update(receipt_file_integrity_verified=True,
                      receipt_envelope_verified=True,
                      independent_index_digest_matched=True)
        # This checks reviewed envelopes only, not underlying observations.
        return result
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--index-sha256", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--image-id", required=True)
    args = parser.parse_args()
    try:
        result = verify(args.directory, expected_index_sha256=args.index_sha256,
                        source_sha=args.sha, scope_id=args.scope, image_id=args.image_id)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["evidence_index_complete"] else 2
    except Exception:
        print("ARC_EDGE_RECEIPT_INTEGRITY_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
