"""Orchestration contract only: no live provider calls."""
import pytest
import arc_staging_release_preflight as gate
from tests.test_arc_staging_api_preflight import fixture as api_fixture
from tests.test_arc_staging_blob_preflight import fixture as blob_fixture


def fixture():
    settings, env = api_fixture()
    del env["BLOB_READ_WRITE_TOKEN"]
    env.update(blob_fixture(), ARC_STAGING_RELEASE_PREFLIGHT="1")
    return settings, env


def api_report():
    return {"configuration_verified": True,
            "database": {"database_identity_verified": True,
                         "migration_revision_verified": True},
            "redis": {"distinct_runtime_identities": True, "queue_noeviction": True,
                      "media_noeviction": True},
            "business_api_enabled": False, "production_ready": False}


def storage_report():
    return {"configured_store_verified": True, "private_roundtrip_verified": True,
            "cleanup_request_verified": True, "production_ready": False}


@pytest.mark.asyncio
@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_RELEASE_PREFLIGHT": "0"},
    {"ARC_STAGING_BLOB_PREFLIGHT": "0"},
    {"VERCEL_ENV": "production"},
    {"BLOB_READ_WRITE_TOKEN": "ambient"},
    {"ARC_STAGING_EXPECTED_DB_HOST": "different.invalid"},
    {"ARC_STAGING_EXPECTED_BLOB_STORE_ID": "prodstore1"},
])
async def test_local_guards_before_network(monkeypatch, patch):
    settings, env = fixture()
    async def forbidden(*args, **kwargs):
        pytest.fail("Network probe called on invalid local config")
    monkeypatch.setattr(gate.api_gate, "preflight", forbidden)
    monkeypatch.setattr(gate.blob_gate, "preflight", forbidden)
    with pytest.raises(ValueError):
        await gate.qualify(settings, env | patch)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [None, "db", "redis", "blob", "cleanup"])
async def test_dependency_sequence_and_fail_closed(monkeypatch, failure):
    settings, env = fixture()
    calls = []
    async def api(*args):
        calls.append("api")
        report = api_report()
        if failure == "db":
            report["database"]["migration_revision_verified"] = False
        if failure == "redis":
            report["redis"]["distinct_runtime_identities"] = False
        return report

    async def blob(*args):
        calls.append("blob")
        report = storage_report()
        if failure == "blob":
            report["private_roundtrip_verified"] = False
        if failure == "cleanup":
            report["cleanup_request_verified"] = False
        return report

    monkeypatch.setattr(gate.api_gate, "preflight", api)
    monkeypatch.setattr(gate.blob_gate, "preflight", blob)
    if failure:
        with pytest.raises(RuntimeError):
            await gate.qualify(settings, env)
    else:
        report = await gate.qualify(settings, env)
        assert report["dependency_rehearsal_verified"] is True
        for key in ("deployment_authorized", "production_ready",
                    "provider_inventory_verified", "backend_egress_verified"):
            assert report[key] is False
    assert calls == (["api"] if failure in ("db", "redis") else ["api", "blob"])
