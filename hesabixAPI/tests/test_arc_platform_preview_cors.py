"""Isolated preview CORS contract, without a database or Blob credentials."""
import asyncio
import json

import pytest
from starlette.requests import Request

from vercel_entry import _platform_headers, platform, not_ready

UI = "https://arc-staging-crm-baapar1101s-projects.vercel.app"


def request(origin=None, method="GET", path="/__arc/platform"):
    headers = [] if origin is None else [(b"origin", origin.encode("ascii"))]
    return Request({"type": "http", "method": method, "path": path,
                    "headers": headers, "query_string": b""})


@pytest.mark.parametrize("env,configured,origin,allowed", [
    ("preview", UI, UI, True),
    ("staging", UI, UI, True),
    ("production", UI, UI, False),
    ("development", UI, UI, False),
    ("", UI, UI, False),
    ("preview", "", UI, False),
    ("preview", "*", UI, False),
    ("preview", UI, None, False),
    ("preview", UI, "null", False),
    ("preview", UI, "https://tamastore.ir", False),
    ("preview", UI, UI + ".example.invalid", False),
    ("preview", "https://tamastore.ir", "https://tamastore.ir", False),
])
def test_exact_origin(monkeypatch, env, configured, origin, allowed):
    monkeypatch.setenv("VERCEL_ENV", env)
    monkeypatch.setenv("ARC_PREVIEW_UI_ORIGIN", configured)
    response = platform(request(origin))
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == (UI if allowed else None)
    assert "access-control-allow-credentials" not in response.headers
    assert response.headers["vary"] == "Origin"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["cdn-cache-control"] == "no-store"
    assert response.headers["vercel-cdn-cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex, nofollow"
    body = json.loads(response.body)
    assert body["business_api_enabled"] is False
    assert body["database_verified"] is False
    assert body["production_ready"] is False


@pytest.mark.parametrize("method", ["GET", "OPTIONS", "POST"])
def test_business_api_remains_blocked(monkeypatch, method):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("ARC_PREVIEW_UI_ORIGIN", UI)
    response = not_ready(request(UI, method, "/api/v1/businesses"), "api/v1/businesses")
    assert response.status_code == 503
    for name in ("cache-control", "cdn-cache-control", "vercel-cdn-cache-control"):
        assert response.headers[name] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex, nofollow"
    assert "access-control-allow-origin" not in response.headers
    assert json.loads(response.body)["code"] == "ARC_PLATFORM_PREVIEW_ONLY"

@pytest.mark.parametrize("target", ["preview", "staging", "production", "development", ""])
def test_ws_probe_target_guard(monkeypatch, target):
    from types import SimpleNamespace
    from vercel_entry import ws_probe
    monkeypatch.setenv("VERCEL_ENV", target)
    monkeypatch.setenv("ARC_PREVIEW_WS_SMOKE", "1")
    body = json.loads(platform(request()).body)
    assert body["ws_probe_enabled"] is (target in ("preview", "staging"))
    if target not in ("preview", "staging"):
        closed = []
        async def close(code):
            closed.append(code)
        asyncio.run(ws_probe(SimpleNamespace(close=close)))
        assert closed == [1008]


@pytest.mark.parametrize("case,expected", [
    ("disabled", "not_requested"),
    ("production", "target_refused"),
    ("staging", "target_refused"),
    ("ambient", "configuration_refused"),
    ("missing", "configuration_refused"),
    ("wrong_store", "configuration_refused"),
    ("verified", "verified"),
    ("incomplete_receipt", "failed"),
    ("provider_failure", "failed"),
])
def test_platform_blob_gate(monkeypatch, case, expected):
    import arc_staging_blob_preflight as gate
    import vercel_entry as entry
    for key in ("BLOB_READ_WRITE_TOKEN", "BLOB_STORE_ID", "VERCEL_OIDC_TOKEN",
                "ARC_STAGING_BLOB_PREFLIGHT", "ARC_STAGING_BLOB_READ_WRITE_TOKEN",
                "ARC_STAGING_EXPECTED_BLOB_STORE_ID", "ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS"):
        monkeypatch.delenv(key, raising=False)
    env = {
        "VERCEL_ENV": "preview", "HESABIX_ENV_FILE": "/dev/null",
        "ARC_PREVIEW_BLOB_SMOKE": "1", "ARC_STAGING_BLOB_PREFLIGHT": "1",
        "ARC_STAGING_EXPECTED_BLOB_STORE_ID": "staging123",
        "ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS": "prodstore1",
        "ARC_STAGING_BLOB_READ_WRITE_TOKEN": "vercel_blob_rw_staging123_synthetic-only",
    }
    if case == "disabled":
        env["ARC_PREVIEW_BLOB_SMOKE"] = "0"
    elif case in ("production", "staging"):
        env["VERCEL_ENV"] = case
    elif case == "ambient":
        env["BLOB_READ_WRITE_TOKEN"] = "synthetic-ambient"
    elif case == "missing":
        env.pop("ARC_STAGING_BLOB_READ_WRITE_TOKEN")
    elif case == "wrong_store":
        env["ARC_STAGING_BLOB_READ_WRITE_TOKEN"] = "vercel_blob_rw_prodstore1_synthetic-only"
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    calls = []
    async def preflight(actual):
        calls.append(True)
        gate.validate(actual)
        if case == "provider_failure":
            raise RuntimeError("synthetic provider error")
        return {"configured_store_verified": True, "private_roundtrip_verified": True,
                "cleanup_request_verified": case != "incomplete_receipt",
                "production_ready": False}
    monkeypatch.setattr(gate, "preflight", preflight)
    async def scenario():
        async with entry.lifespan(entry.app):
            body = json.loads(platform(request()).body)
            assert body["blob_roundtrip"] == expected
            assert body["business_api_enabled"] is False
            assert body["production_ready"] is False
            assert "synthetic-only" not in json.dumps(body)
    asyncio.run(scenario())
    assert len(calls) == int(case in ("verified", "incomplete_receipt", "provider_failure"))
    # No stale verified status on the next lifespan.
    monkeypatch.setenv("ARC_PREVIEW_BLOB_SMOKE", "0")
    async def reset():
        async with entry.lifespan(entry.app):
            assert json.loads(platform(request()).body)["blob_roundtrip"] == "not_requested"
    asyncio.run(reset())

def _inventory_fixture():
    from arc_staging_runtime_inventory import GROUPS, REQUIRED_FLAGS
    env = {key: "synthetic-value-not-for-output" for keys in GROUPS.values() for key in keys}
    return env | REQUIRED_FLAGS | {"VERCEL_ENV": "preview", "ARC_STAGING_RUNTIME_INVENTORY": "1"}


def test_runtime_inventory_complete_is_not_readiness():
    from arc_staging_runtime_inventory import inventory
    result = inventory(_inventory_fixture())
    assert result["configuration_presence_complete"] is True
    for key in ("database_verified", "redis_isolation_verified", "blob_isolation_verified",
                "business_api_enabled", "production_ready"):
        assert result[key] is False
    assert "synthetic-value-not-for-output" not in json.dumps(result)


@pytest.mark.parametrize("key,group", [
    ("ARC_DATABASE_URL", "database"), ("ARC_CACHE_REDIS_URL", "redis_cache"),
    ("ARC_QUEUE_REDIS_URL", "redis_queue"), ("ARC_MEDIA_REDIS_URL", "redis_media"),
    ("ARC_STAGING_BLOB_READ_WRITE_TOKEN", "blob"), ("ARC_STAGING_EDGE_ORIGIN", "origins"),
    ("API_KEY_PEPPER", "security"),
])
def test_runtime_inventory_missing_group(key, group):
    from arc_staging_runtime_inventory import inventory
    env = _inventory_fixture()
    env[key] = "  "
    result = inventory(env)
    assert result["groups"][group]["missing"] == [key]
    assert result["configuration_presence_complete"] is False


@pytest.mark.parametrize("key", ["ARC_MIGRATION_DATABASE_URL", "BLOB_READ_WRITE_TOKEN",
                                  "BLOB_STORE_ID", "VERCEL_OIDC_TOKEN"])
def test_runtime_inventory_forbidden_values_redacted(key):
    from arc_staging_runtime_inventory import inventory
    result = inventory(_inventory_fixture() | {key: "never-print-this"})
    assert result["forbidden_present"] == [key]
    assert result["configuration_presence_complete"] is False
    assert "never-print-this" not in json.dumps(result)


@pytest.mark.parametrize("patch", [{"VERCEL_ENV": "production"},
                                   {"VERCEL_ENV": "staging"},
                                   {"ARC_STAGING_RUNTIME_INVENTORY": "0"},
                                   {"HESABIX_ENV_FILE": ".env"}])
def test_runtime_inventory_scope_refused(patch):
    from arc_staging_runtime_inventory import inventory
    with pytest.raises(ValueError):
        inventory(_inventory_fixture() | patch)


def test_runtime_inventory_invalid_safety_flag():
    from arc_staging_runtime_inventory import inventory
    result = inventory(_inventory_fixture() | {"HESABIX_BACKGROUND_JOBS_ENABLED": "true"})
    assert result["invalid_flags"] == ["HESABIX_BACKGROUND_JOBS_ENABLED"]
    assert result["configuration_presence_complete"] is False

@pytest.mark.parametrize("receipt,git,origin,source", [
    (None, "", "unavailable", "unavailable"),
    (None, "a" * 40, "git_metadata", "a" * 40),
    (None, "DO_NOT_LOG", "unavailable", "unavailable"),
    (b"b" * 40, "", "build_receipt", "b" * 40),
    (b"b" * 40 + b"\n", "b" * 40, "build_receipt", "b" * 40),
    (b"b" * 40, "a" * 40, "conflict", "unavailable"),
    (b"b" * 40, "DO_NOT_LOG", "conflict", "unavailable"),
    (b"DO_NOT_LOG", "a" * 40, "invalid_receipt", "unavailable"),
    (b"b" * 40 + b"\nextra", "", "invalid_receipt", "unavailable"),
    (b"\xff" * 40, "", "invalid_receipt", "unavailable"),
    (b"A" * 40, "", "invalid_receipt", "unavailable"),
])
def test_source_identity_never_leaks_unvalidated_text(monkeypatch, tmp_path, receipt, git, origin, source):
    import vercel_entry as entry
    path = tmp_path / "arc_platform_source.sha"
    if receipt is not None:
        path.write_bytes(receipt)
    monkeypatch.setattr(entry, "_SOURCE_FILE", path)
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", git)
    body = json.loads(platform(request()).body)
    assert body["source"] == source and body["source_origin"] == origin
    assert "DO_NOT_LOG" not in json.dumps(body)
    assert not body["business_api_enabled"] and not body["production_ready"]


def test_source_receipt_read_failure_does_not_fall_back(monkeypatch, tmp_path):
    import vercel_entry as entry
    monkeypatch.setattr(entry, "_SOURCE_FILE", tmp_path)
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "a" * 40)
    assert entry._source_identity() == ("unavailable", "invalid_receipt")
