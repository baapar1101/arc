"""Build/verify a deterministic, platform-only backend source package.

No credentials, network calls, Docker execution or deployment. The caller
must qualify the exact source commit and review the resulting manifest.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess

SOURCE_FILES = ("vercel_entry.py", "arc_staging_blob_preflight.py")
MANIFEST = "arc-platform-release.json"
REQUIREMENTS = """fastapi==0.165.2
uvicorn==0.55.0
pydantic==2.14.4
vercel-blob==0.6.2
"""
DOCKERFILE = """FROM python:3.11-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 --create-home arc
COPY vercel_entry.py arc_staging_blob_preflight.py arc_platform_source.sha /app/
USER 10001
EXPOSE 80
CMD ["sh","-c","export ARC_PREVIEW_BLOB_SMOKE=0 ARC_PREVIEW_WS_SMOKE=0; exec uvicorn vercel_entry:app --host 0.0.0.0 --port ${PORT:-80} --workers 1"]
"""
CONFIG = {"git": {"deploymentEnabled": False}}
FILES = frozenset((*SOURCE_FILES, "Dockerfile", "requirements.txt", "vercel.json",
                   "arc_platform_source.sha"))


def _sha(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Full lowercase source commit required")
    return value


def _json(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)


def expected_files(root, sha):
    sha = _sha(sha)
    if _git(root, "rev-parse", "HEAD").decode().strip() != sha:
        raise ValueError("Checkout source identity mismatch")
    files = {name: _git(root, "show", f"{sha}:hesabixAPI/{name}") for name in SOURCE_FILES}
    files.update({"Dockerfile": DOCKERFILE.encode(),
                  "requirements.txt": REQUIREMENTS.encode(),
                  "vercel.json": _json(CONFIG),
                  "arc_platform_source.sha": (sha + "\n").encode()})
    return files


def receipt(files, sha):
    return {"schema": "arc-platform-backend-v1", "source_sha": _sha(sha),
            "profile": "platform-only", "target": "staging-preview",
            "business_api_enabled": False, "production_ready": False,
            "files_sha256": {name: hashlib.sha256(data).hexdigest()
                             for name, data in sorted(files.items())}}


def read_package(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Regular package directory required")
    entries = list(directory.iterdir())
    if {p.name for p in entries} != FILES | {MANIFEST}:
        raise ValueError("Package inventory mismatch")
    files = {}
    for p in entries:
        info = p.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024 * 1024:
            raise ValueError("Unsafe package file")
        files[p.name] = p.read_bytes()
    return files


def verify(root, directory, sha):
    actual = read_package(directory)
    manifest = actual.pop(MANIFEST)
    expected = expected_files(root, sha)
    if actual != expected or manifest != _json(receipt(expected, sha)):
        raise ValueError("Package differs from pinned source or policy")
    return receipt(expected, sha)


def build(root, directory, sha):
    files = expected_files(root, sha)
    directory.mkdir(parents=False, exist_ok=False)
    for name, data in files.items():
        (directory / name).write_bytes(data)
    (directory / MANIFEST).write_bytes(_json(receipt(files, sha)))
    return verify(root, directory, sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    result = {"build": build, "verify": verify}[args.mode](args.repo, args.directory, args.sha)
    print("ARC_PLATFORM_BACKEND_PACKAGE_VERIFIED", result["source_sha"], len(result["files_sha256"]))


if __name__ == "__main__":
    main()
