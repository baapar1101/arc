"""Opt-in staging-only Blob roundtrip; never use ambient project credentials."""
import asyncio
import hashlib
import json
import os
import re
import sys
import uuid
from urllib.parse import urlsplit

from vercel import blob

_STORE = re.compile(r"[a-z0-9]{4,64}")
_TOKEN = re.compile(r"vercel_blob_rw_([A-Za-z0-9]{4,64})_[A-Za-z0-9_-]{8,256}")
_PAYLOAD = b"ARC dedicated staging storage rehearsal v1"


def validate(env):
    if (env.get("ARC_STAGING_BLOB_PREFLIGHT") != "1"
            or env.get("VERCEL_ENV") != "preview"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"):
        raise ValueError("Explicit isolated Blob preview required")
    # Do not rely on the SDK's ambient credential precedence.
    if any(env.get(k) for k in ("BLOB_READ_WRITE_TOKEN", "BLOB_STORE_ID",
                                 "VERCEL_OIDC_TOKEN")):
        raise ValueError("Ambient Blob credentials prohibited")
    expected = env.get("ARC_STAGING_EXPECTED_BLOB_STORE_ID", "")
    forbidden = env.get("ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS", "").split(",")
    token = env.get("ARC_STAGING_BLOB_READ_WRITE_TOKEN", "")
    match = _TOKEN.fullmatch(token)
    if (not _STORE.fullmatch(expected) or not all(_STORE.fullmatch(v) for v in forbidden)
            or len(forbidden) != len(set(forbidden))
            or expected in forbidden or match is None
            or match.group(1).lower() != expected):
        raise ValueError("Approved dedicated Blob store identity required")
    return expected, token


def checked_result(result, store, key):
    expected_url = f"https://{store}.private.blob.vercel-storage.com/{key}"
    if result.pathname != key or result.url != expected_url:
        raise RuntimeError("Unexpected private Blob object identity")


async def preflight(env):
    store, token = validate(env)
    key = "arc/staging-probe/" + uuid.uuid4().hex
    attempted = False
    verified = False
    cleanup = False
    try:
        attempted = True
        result = await asyncio.wait_for(blob.put_blob(
            key, _PAYLOAD, access="private", token=token,
            content_type="application/octet-stream", add_random_suffix=False,
            allow_overwrite=False), timeout=15)
        checked_result(result, store, key)

        async def read():
            data = bytearray()
            async with blob.stream_blob(key, access="private", token=token) as download:
                async for chunk in download:
                    if len(data) + len(chunk) > len(_PAYLOAD):
                        raise RuntimeError("Unexpected synthetic object size")
                    data.extend(chunk)
            if (len(data) != len(_PAYLOAD)
                    or hashlib.sha256(data).digest() != hashlib.sha256(_PAYLOAD).digest()):
                raise RuntimeError("Unexpected synthetic object digest")

        await asyncio.wait_for(read(), timeout=15)
        verified = True
    finally:
        if attempted:
            # Only this invocation's unique probe key, never a returned URL,
            # business object, prefix deletion or store-wide listing.
            try:
                await asyncio.wait_for(blob.delete_blob(key, token=token), timeout=15)
                cleanup = True
            except Exception:
                pass
    if not verified or not cleanup:
        raise RuntimeError("Dedicated Blob rehearsal not confirmed")
    return {"configured_store_verified": True, "private_roundtrip_verified": True,
            "cleanup_request_verified": True, "production_ready": False}


def main():
    try:
        print(json.dumps(asyncio.run(preflight(os.environ)), sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_BLOB_PREFLIGHT_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
