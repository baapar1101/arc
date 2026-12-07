"""Synthetic SDK contract tests; do not contact Vercel."""
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

import arc_staging_blob_preflight as gate


def fixture():
    return {"ARC_STAGING_BLOB_PREFLIGHT": "1", "VERCEL_ENV": "preview",
            "HESABIX_ENV_FILE": "/dev/null",
            "ARC_STAGING_EXPECTED_BLOB_STORE_ID": "staging123",
            "ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS": "prodstore1,sharedstore2",
            "ARC_STAGING_BLOB_READ_WRITE_TOKEN": "vercel_blob_rw_staging123_synthetic-only"}


@pytest.mark.asyncio
@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_BLOB_PREFLIGHT": "0"},
    {"VERCEL_ENV": "production"},
    {"HESABIX_ENV_FILE": ".env"},
    {"BLOB_READ_WRITE_TOKEN": "ambient-secret"},
    {"VERCEL_OIDC_TOKEN": "ambient-oidc"},
    {"BLOB_STORE_ID": "prodstore1"},
    {"ARC_STAGING_EXPECTED_BLOB_STORE_ID": "prodstore1"},
    {"ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS": ""},
    {"ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS": "staging123,prodstore1"},
    {"ARC_STAGING_BLOB_READ_WRITE_TOKEN": "vercel_blob_rw_prodstore1_synthetic-only"},
])
async def test_refuses_before_provider_calls(monkeypatch, patch):
    async def forbidden(*args, **kwargs):
        pytest.fail("Unexpected provider call")
    monkeypatch.setattr(gate.blob, "put_blob", forbidden)
    monkeypatch.setattr(gate.blob, "delete_blob", forbidden)
    with pytest.raises(ValueError) as exc:
        await gate.preflight(fixture() | patch)
    assert "synthetic-only" not in str(exc.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [None, "put", "url", "pathname", "read", "oversize", "cleanup"])
async def test_roundtrip_scoped_token_key_and_cleanup(monkeypatch, failure):
    env = fixture()
    token = env["ARC_STAGING_BLOB_READ_WRITE_TOKEN"]
    keys, deleted = [], []

    async def put(key, data, **kwargs):
        keys.append(key)
        assert key.startswith("arc/staging-probe/") and len(key.split("/")[-1]) == 32
        assert kwargs["token"] == token and kwargs["access"] == "private"
        assert kwargs["allow_overwrite"] is False
        assert kwargs["add_random_suffix"] is False
        assert data == gate._PAYLOAD
        if failure == "put":
            raise RuntimeError("synthetic provider failure")
        host = "prodstore1" if failure == "url" else "staging123"
        return SimpleNamespace(pathname="other" if failure == "pathname" else key,
            url=f"https://{host}.private.blob.vercel-storage.com/{key}")

    @asynccontextmanager
    async def stream(key, **kwargs):
        assert key == keys[0] and kwargs == {"access": "private", "token": token}
        async def chunks():
            yield b"x" if failure == "read" else gate._PAYLOAD
            if failure == "oversize":
                yield b"x"
        yield chunks()

    async def delete(key, **kwargs):
        assert key == keys[0] and kwargs == {"token": token}
        deleted.append(key)
        if failure == "cleanup":
            raise RuntimeError("synthetic cleanup failure")

    monkeypatch.setattr(gate.blob, "put_blob", put)
    monkeypatch.setattr(gate.blob, "stream_blob", stream)
    monkeypatch.setattr(gate.blob, "delete_blob", delete)
    if failure is None:
        assert await gate.preflight(env) == {
            "configured_store_verified": True, "private_roundtrip_verified": True,
            "cleanup_request_verified": True, "production_ready": False}
    else:
        with pytest.raises(RuntimeError):
            await gate.preflight(env)
    assert deleted == keys and len(keys) == 1
