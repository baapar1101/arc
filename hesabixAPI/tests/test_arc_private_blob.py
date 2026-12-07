import hashlib
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from vercel import blob

from app.services import private_blob_storage as storage


@pytest.mark.parametrize("key", ["", "../file", "https://example.invalid/file",
                                 "arc/files/../secret", "arc/files/a?x=1",
                                 "arc/files/" + "a" * 32 + "/"])
def test_invalid_path_rejected(key):
    with pytest.raises(HTTPException) as error:
        storage.checked_key(key)
    assert error.value.status_code == 400


@pytest.mark.asyncio
async def test_immutable_private_upload(monkeypatch):
    key = storage.new_blob_key()
    async def put(pathname, body, **kwargs):
        assert pathname == key and body == b"synthetic"
        assert kwargs == {"access": "private", "content_type": "application/octet-stream",
                          "add_random_suffix": False, "allow_overwrite": False}
        return SimpleNamespace(pathname=key)
    monkeypatch.setattr(blob, "put_blob", put)
    await storage.put_private_file(key, b"synthetic")


@pytest.mark.asyncio
@pytest.mark.parametrize("expected_size, checksum, succeeds", [
    (9, hashlib.sha256(b"synthetic").hexdigest(), True),
    (8, None, False), (10, None, False), (9, "0" * 64, False),
])
async def test_verified_bounded_read(monkeypatch, expected_size, checksum, succeeds):
    key = storage.new_blob_key()
    closed = []
    @asynccontextmanager
    async def stream(path, *, access):
        assert path == key and access == "private"
        async def chunks():
            yield b"syn"
            yield b"thetic"
        try:
            yield chunks()
        finally:
            closed.append(True)
    monkeypatch.setattr(blob, "stream_blob", stream)
    if succeeds:
        assert await storage.read_private_file(key, expected_size=expected_size, checksum=checksum) == b"synthetic"
    else:
        with pytest.raises(HTTPException) as error:
            await storage.read_private_file(key, expected_size=expected_size, checksum=checksum)
        assert error.value.status_code == 503
    assert closed == [True]


@pytest.mark.asyncio
async def test_provider_error_redacted(monkeypatch):
    async def put(*args, **kwargs):
        raise RuntimeError("DO_NOT_LOG_TOKEN")
    monkeypatch.setattr(blob, "put_blob", put)
    with pytest.raises(HTTPException) as error:
        await storage.put_private_file(storage.new_blob_key(), b"x")
    assert error.value.status_code == 503
    assert "DO_NOT_LOG_TOKEN" not in str(error.value)


@pytest.mark.asyncio
async def test_oversized_upload_never_contacts_provider(monkeypatch):
    monkeypatch.setattr(storage, "_MAX_BYTES", 3)
    async def put(*args, **kwargs):
        pytest.fail("oversized upload contacted provider")
    monkeypatch.setattr(blob, "put_blob", put)
    with pytest.raises(HTTPException) as error:
        await storage.put_private_file(storage.new_blob_key(), b"four")
    assert error.value.status_code == 413


@pytest.mark.asyncio
@pytest.mark.parametrize("failure, expected", [
    (None, "verified"), ("upload", "failed"), ("read", "failed"),
    ("cleanup", "failed"),
])
async def test_synthetic_startup_roundtrip_cleanup(monkeypatch, failure, expected):
    import arc_staging_blob_preflight as gate
    from vercel_entry import app, lifespan, platform
    from starlette.requests import Request
    import json
    token = "vercel_blob_rw_staging123_synthetic-only"
    for key in ("BLOB_READ_WRITE_TOKEN", "BLOB_STORE_ID", "VERCEL_OIDC_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    for key, value in {
        "VERCEL_ENV": "preview", "HESABIX_ENV_FILE": "/dev/null",
        "ARC_PREVIEW_BLOB_SMOKE": "1", "ARC_STAGING_BLOB_PREFLIGHT": "1",
        "ARC_STAGING_EXPECTED_BLOB_STORE_ID": "staging123",
        "ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS": "prodstore1",
        "ARC_STAGING_BLOB_READ_WRITE_TOKEN": token,
    }.items():
        monkeypatch.setenv(key, value)
    created = []
    deleted = []

    async def put(key, content, **kwargs):
        assert key.startswith("arc/staging-probe/")
        assert content == gate._PAYLOAD and kwargs["token"] == token
        assert kwargs["access"] == "private" and kwargs["allow_overwrite"] is False
        created.append((key, content))
        if failure == "upload":
            raise RuntimeError("provider detail")
        return SimpleNamespace(pathname=key,
            url=f"https://staging123.private.blob.vercel-storage.com/{key}")

    @asynccontextmanager
    async def stream(key, **kwargs):
        assert key == created[0][0]
        assert kwargs == {"access": "private", "token": token}
        async def chunks():
            if failure == "read":
                raise RuntimeError("provider detail")
            yield created[0][1]
        yield chunks()

    async def delete(key, **kwargs):
        assert key == created[0][0] and kwargs == {"token": token}
        deleted.append(key)
        if failure == "cleanup":
            raise RuntimeError("provider detail")

    monkeypatch.setattr(blob, "put_blob", put)
    monkeypatch.setattr(blob, "stream_blob", stream)
    monkeypatch.setattr(blob, "delete_blob", delete)
    async with lifespan(app):
        request = Request({"type": "http", "method": "GET", "path": "/__arc/platform",
                           "headers": [], "query_string": b""})
        assert json.loads(platform(request).body)["blob_roundtrip"] == expected
    assert deleted == [created[0][0]]


def test_platform_never_enables_business_api():
    from fastapi.testclient import TestClient
    from vercel_entry import app
    with TestClient(app) as client:
        response = client.get("/__arc/platform")
        assert response.status_code == 200
        assert response.json()["business_api_enabled"] is False
        assert response.json()["production_ready"] is False
        assert client.get("/api/v1/health").status_code == 503


def test_preview_websocket_text_binary_and_reconnect(monkeypatch):
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect
    from vercel_entry import app
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("ARC_PREVIEW_WS_SMOKE", "1")
    with TestClient(app) as client:
        for _ in range(2):
            with client.websocket_connect("/__arc/ws-probe") as ws:
                assert ws.receive_json() == {"type": "ready", "mode": "synthetic"}
                ws.send_text("arc-ping-v1")
                assert ws.receive_text() == "arc-pong-v1"
                ws.send_bytes(bytes(range(16)))
                assert ws.receive_bytes() == bytes(range(16))
                with pytest.raises(WebSocketDisconnect) as exc:
                    ws.receive_text()
                assert exc.value.code == 1000
        with client.websocket_connect("/__arc/ws-probe") as ws:
            ws.receive_json()
            ws.send_text("unexpected")
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_text()
            assert exc.value.code == 1008
        monkeypatch.setenv("ARC_PREVIEW_WS_SMOKE", "0")
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/__arc/ws-probe"):
                pytest.fail("disabled probe accepted")
