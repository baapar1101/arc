#!/usr/bin/env python3
"""Build deterministic, secret-free operator ZIP from exact committed Git blobs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

SOURCE = "6695d527e974f1e15223c32a049af2c99ebfd6a9"
FILES = {
    "arc_live_cors_probe.py": "scripts/arc_live_cors_probe.py",
    "test_arc_live_cors_probe.py": "scripts/test_arc_live_cors_probe.py",
    "run_arc_live_cors.py": "scripts/run_arc_live_cors.py",
    "README.md": "docs/arc-live-cors-probe.md",
}


def git(*args):
    return subprocess.check_output(["git", *args])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(commit, output):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Exact commit required")
    if git("rev-parse", "HEAD").strip().decode() != commit:
        raise ValueError("Checked-out commit mismatch")
    payload = {}
    for name, path in FILES.items():
        entries = git("ls-tree", "-z", commit, "--", path).split(b"\0")
        if len(entries) != 2 or entries[-1]:
            raise ValueError("Unexpected tree entry")
        metadata, actual = entries[0].split(b"\t", 1)
        mode, kind, oid = metadata.split()
        if mode not in (b"100644", b"100755") or kind != b"blob" or actual.decode() != path:
            raise ValueError("Regular tracked file required")
        data = git("cat-file", "blob", oid.decode())
        if not data or len(data) > 131072:
            raise ValueError("Unexpected file size")
        payload[name] = data
    manifest = {
        "schema": "arc-live-cors-operator-v2",
        "source_sha": SOURCE,
        "operator_commit": commit,
        "probe_pr": 14,
        "files_sha256": {name: digest(data) for name, data in payload.items()},
        "live_verified": False,
        "browser_verified": False,
        "alias_change_authorized": False,
        "production_ready": False,
    }
    payload["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    # Stored ZIP with fixed metadata: no timestamps or compression-version variance.
    with zipfile.ZipFile(output, "x") as archive:
        for name in sorted(payload):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, payload[name])
    with zipfile.ZipFile(output) as archive:
        if archive.namelist() != sorted(payload) or archive.testzip() is not None:
            raise ValueError("Archive inventory or CRC mismatch")
        if any(archive.read(name) != data for name, data in payload.items()):
            raise ValueError("Archive content mismatch")
    print("ARC_OPERATOR_PACKAGE_SHA256=" + digest(output.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.commit, args.output)
