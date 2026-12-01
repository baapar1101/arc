"""Isolated Vercel platform preview. Business traffic stays disabled."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

_blob_status = "not_requested"
_logger = logging.getLogger(__name__)


async def blob_roundtrip():
    from vercel import blob
    from app.services.private_blob_storage import new_blob_key, put_private_file, read_private_file

    payload = b"ARC isolated synthetic Blob smoke v1"
    key = new_blob_key()
    verified = False
    cleaned = False
    try:
        await asyncio.wait_for(put_private_file(key, payload), timeout=15)
        received = await asyncio.wait_for(
            read_private_file(key, expected_size=len(payload),
                              checksum=hashlib.sha256(payload).hexdigest()), timeout=15)
        verified = received == payload
    except Exception:
        _logger.warning("Synthetic Blob roundtrip failed")
    finally:
        # Delete only this invocation's unique synthetic key, never list/delete other objects.
        try:
            await asyncio.wait_for(blob.delete_blob(key), timeout=15)
            cleaned = True
        except Exception:
            _logger.warning("Synthetic Blob cleanup failed")
    return "verified" if verified and cleaned else "failed"


@asynccontextmanager
async def lifespan(app):
    global _blob_status
    if os.getenv("ARC_PREVIEW_BLOB_SMOKE") == "1":
        if not os.getenv("BLOB_READ_WRITE_TOKEN"):
            _blob_status = "credentials_missing"
        else:
            try:
                _blob_status = await blob_roundtrip()
            except Exception:
                _blob_status = "failed"
    yield


app = FastAPI(title="ARC Vercel platform preview", docs_url=None, redoc_url=None,
              openapi_url=None, lifespan=lifespan)


@app.get("/__arc/platform")
def platform():
    return {"service": "arc-api", "mode": "isolated-platform-preview",
            "runtime": "python-container", "business_api_enabled": False,
            "database_verified": False, "blob_roundtrip": _blob_status,
            "production_ready": False,
            "source": os.getenv("VERCEL_GIT_COMMIT_SHA", "unavailable")}


@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def not_ready(request: Request, path: str):
    return JSONResponse(status_code=503, content={"success": False,
        "code": "ARC_PLATFORM_PREVIEW_ONLY",
        "message": "Business API disabled pending datastore, storage and worker validation."},
        headers={"Cache-Control": "no-store", "Retry-After": "3600"})
