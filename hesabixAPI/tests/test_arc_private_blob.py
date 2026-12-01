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
