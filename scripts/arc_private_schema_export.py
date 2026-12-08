#!/usr/bin/env python3
"""Operator-only local candidate extraction. Never executes SQL or connects to a DB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

SOURCE_SHA = "6695d527e974f1e15223c32a049af2c99ebfd6a9"
ARCHIVE_SHA = "1e5f5033565cfd44fbce7e0c5e460a97dce3f267fb5f0958fda76a0af51fac82"


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def private_directory(path):
    if not path.is_absolute() or path.resolve() != path:
        raise ValueError("Canonical absolute directory required")
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Private operator-owned directory required")
    if any((p / ".git").exists() for p in (path, *path.parents)):
        raise ValueError("Git worktree output refused")


def export_candidate(archive, destination, *, expected_sha=ARCHIVE_SHA, restore_bin=None):
    if os.name != "posix" or os.environ.get("ARC_PRIVATE_SCHEMA_REVIEW_CONFIRMED") != "1":
        raise ValueError("Explicit private review scope required")
    if any(os.environ.get(k) for k in ("CI", "GITHUB_ACTIONS", "VERCEL", "VERCEL_ENV")):
        raise ValueError("CI or cloud runtime refused")
    private_directory(destination)
    if not archive.is_absolute() or archive.resolve() != archive:
        raise ValueError("Canonical archive path required")
    private_directory(archive.parent)
    info = archive.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Private regular archive required")
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha):
        raise ValueError("Invalid archive digest")
    executable = restore_bin or shutil.which("pg_restore")
    if not executable:
        raise ValueError("pg_restore required")
    result = Path(tempfile.mkdtemp(prefix="arc-schema-review-", dir=destination))
    try:
        # Copy privately before verifying, then derive both outputs from that copy.
        frozen = result / "source.private"
        with archive.open("rb") as src, frozen.open("xb") as dst:
            os.fchmod(dst.fileno(), 0o600)
            shutil.copyfileobj(src, dst)
        if sha256(frozen) != expected_sha:
            raise ValueError("Archive digest mismatch")
        # No database target, network options, or inherited PG environment.
        env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL") if k in os.environ}
        env["HOME"] = str(result)
        outputs = {
            "schema.review.sql": ["--schema-only"],
            "revision.review.sql": ["--data-only", "--schema=public", "--table=alembic_version"],
        }
        for name, flags in outputs.items():
            file = result / name
            with file.open("xb") as out:
                os.fchmod(out.fileno(), 0o600)
                subprocess.run([executable, "--file=-", "--no-owner", "--no-acl", *flags, str(frozen)],
                               env=env, stdin=subprocess.DEVNULL, stdout=out,
                               stderr=subprocess.DEVNULL, check=True, timeout=300)
            if file.stat().st_size == 0:
                raise ValueError("Empty export")
        frozen.unlink()
        receipt = {
            "schema": "arc-private-schema-review-v1",
            "source_sha": SOURCE_SHA,
            "archive_sha256": expected_sha,
            "files_sha256": {n: sha256(result / n) for n in outputs},
            "content_reviewed": False,
            "safe_to_publish": False,
            "migration_authorized": False,
            "production_ready": False,
        }
        with (result / "review-manifest.json").open("x") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(receipt, handle, sort_keys=True, indent=2)
            handle.write("\n")
        return result
    except BaseException:
        shutil.rmtree(result)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("private_output_directory", type=Path)
    args = parser.parse_args()
    try:
        export_candidate(args.archive, args.private_output_directory)
        print("ARC_PRIVATE_SCHEMA_CANDIDATE_CREATED_REVIEW_REQUIRED")
        return 0
    except Exception:
        print("ARC_PRIVATE_SCHEMA_EXPORT_REFUSED_OR_FAILED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
