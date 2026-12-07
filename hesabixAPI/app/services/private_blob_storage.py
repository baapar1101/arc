"""Private Blob adapter for ARC's immutable file records.

Only internal opaque keys are accepted. The SDK resolves credentials from the
Vercel environment. User-supplied URLs and storage credentials in DB config
are never accepted by this adapter.
"""
import hashlib
import re
import uuid

from fastapi import HTTPException

_KEY = re.compile(r"arc/files/[0-9a-f]{32}\Z")
_MAX_BYTES = 64 * 1024 * 1024


def new_blob_key() -> str:
    return f"arc/files/{uuid.uuid4().hex}"


def checked_key(key: str) -> str:
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise HTTPException(400, "Invalid private file object key")
    return key


async def put_private_file(key: str, content: bytes) -> None:
    key = checked_key(key)
    if len(content) > _MAX_BYTES:
        raise HTTPException(413, "Private file exceeds preview size limit")
    try:
        from vercel import blob
        result = await blob.put_blob(key, content, access="private",
                                     content_type="application/octet-stream",
                                     add_random_suffix=False, allow_overwrite=False)
        if result.pathname != key:
            raise RuntimeError("Unexpected object pathname")
    except Exception:
        raise HTTPException(503, "Private file storage unavailable") from None


async def read_private_file(key: str, *, expected_size: int | None = None,
                            checksum: str | None = None) -> bytes:
    key = checked_key(key)
    if expected_size is not None and not 0 <= expected_size <= _MAX_BYTES:
        raise HTTPException(413, "Private file exceeds preview size limit")
    try:
        from vercel import blob
        limit = expected_size if expected_size is not None else _MAX_BYTES
        data = bytearray()
        async with blob.stream_blob(key, access="private") as download:
            async for chunk in download:
                if len(data) + len(chunk) > limit:
                    raise ValueError("Unexpected object size")
                data.extend(chunk)
        if expected_size is not None and len(data) != expected_size:
            raise ValueError("Unexpected object size")
        if checksum and hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError("Unexpected object checksum")
        return bytes(data)
    except Exception:
        raise HTTPException(503, "Private file unavailable or integrity check failed") from None
