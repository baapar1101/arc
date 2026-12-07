"""Offline package contract tests with disposable local Git fixtures."""
import json
import subprocess

import pytest

from arc_platform_backend_package import (
    FILES, MANIFEST, build, verify,
)


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()
    git("init")
    git("config", "user.email", "arc-ci@example.invalid")
    git("config", "user.name", "ARC synthetic fixture")
    api = root / "hesabixAPI"
    api.mkdir()
    (api / "vercel_entry.py").write_text("# synthetic entry\n")
    (api / "arc_staging_blob_preflight.py").write_text("# synthetic probe\n")
    (api / ".env").write_text("SYNTHETIC_SECRET=never-package\n")
    git("add", ".")
    git("commit", "-m", "synthetic fixture")
    return root, git("rev-parse", "HEAD")


def test_package_uses_exact_git_bytes_and_is_deterministic(source, tmp_path):
    root, sha = source
    (root / "hesabixAPI/vercel_entry.py").write_text("# dirty worktree\n")
    first, second = tmp_path / "first", tmp_path / "second"
    a, b = build(root, first, sha), build(root, second, sha)
    assert a == b == verify(root, first, sha)
    assert {p.name for p in first.iterdir()} == FILES | {MANIFEST}
    assert (first / "vercel_entry.py").read_bytes() == b"# synthetic entry\n"
    assert (first / "arc_platform_source.sha").read_text() == sha + "\n"
    assert all((first / p.name).read_bytes() == p.read_bytes() for p in second.iterdir())
    assert not a["business_api_enabled"] and not a["production_ready"]
    assert a["target"] == "staging-preview"
    assert "never-package" not in json.dumps(a)
    docker = (first / "Dockerfile").read_text()
    assert "USER 10001" in docker
    assert "ARC_PREVIEW_BLOB_SMOKE=0 ARC_PREVIEW_WS_SMOKE=0" in docker


@pytest.mark.parametrize("sha", ["a" * 40, "abc", "HEAD", "A" * 40])
def test_wrong_source_refused_before_package_creation(source, tmp_path, sha):
    root, _ = source
    out = tmp_path / "out"
    with pytest.raises(ValueError):
        build(root, out, sha)
    assert not out.exists()


@pytest.mark.parametrize("mutation", ["tamper", "extra", "missing", "manifest",
                                      "symlink", "hardlink", "directory"])
def test_package_rejects_mutation(source, tmp_path, mutation):
    root, sha = source
    out = tmp_path / "out"
    build(root, out, sha)
    file = out / "vercel_entry.py"
    if mutation == "tamper":
        file.write_text("changed")
    elif mutation == "extra":
        (out / ".env").write_text("not allowed")
    elif mutation == "missing":
        file.unlink()
    elif mutation == "manifest":
        (out / MANIFEST).write_text("{}")
    elif mutation == "symlink":
        file.unlink()
        file.symlink_to(root / "hesabixAPI/vercel_entry.py")
    elif mutation == "hardlink":
        file.unlink()
        import os
        os.link(root / "hesabixAPI/vercel_entry.py", file)
    else:
        file.unlink()
        file.mkdir()
    with pytest.raises(ValueError):
        verify(root, out, sha)


def test_existing_destination_refused(source, tmp_path):
    root, sha = source
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(FileExistsError):
        build(root, out, sha)
