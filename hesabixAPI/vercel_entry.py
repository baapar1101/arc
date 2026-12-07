"""Isolated Vercel platform preview. Business traffic stays disabled."""
import asyncio
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import re

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

_blob_status = "not_requested"
_logger = logging.getLogger(__name__)


def _preview_target():
    return os.getenv("VERCEL_ENV") in {"preview", "staging"}


def _ws_probe_enabled():
    return _preview_target() and os.getenv("ARC_PREVIEW_WS_SMOKE") == "1"


@asynccontextmanager
async def lifespan(app):
    global _blob_status
    _blob_status = "not_requested"
    if os.getenv("ARC_PREVIEW_BLOB_SMOKE") == "1":
        # The old ambient-token roundtrip is intentionally retired. Keep the
        # dedicated gate's stricter Preview-only contract, including its
        # independent expected/forbidden store inventory and explicit token.
        if os.getenv("VERCEL_ENV") != "preview":
            _blob_status = "target_refused"
        else:
            try:
                from arc_staging_blob_preflight import validate, preflight
                env = dict(os.environ)
                validate(env)
            except Exception:
                _blob_status = "configuration_refused"
            else:
                try:
                    receipt = await preflight(env)
                    _blob_status = ("verified" if receipt == {
                        "configured_store_verified": True,
                        "private_roundtrip_verified": True,
                        "cleanup_request_verified": True,
                        "production_ready": False,
                    } else "failed")
                except Exception:
                    _logger.warning("Dedicated synthetic Blob roundtrip failed")
                    _blob_status = "failed"
    yield


app = FastAPI(title="ARC Vercel platform preview", docs_url=None, redoc_url=None,
              openapi_url=None, lifespan=lifespan)


# The platform status endpoint is deliberately the only cross-origin API.
# This does not enable CORS for the business API or WebSocket.
_STAGING_UI_ORIGIN = "https://arc-staging-crm-baapar1101s-projects.vercel.app"


_SOURCE_FILE = Path(__file__).with_name("arc_platform_source.sha")
_SHA = re.compile(r"[0-9a-f]{40}")


def _source_identity():
    """Report a baked release SHA, or validated Git metadata, never arbitrary text.

    The deployment packager must pin and verify the receipt before building.
    A SHA alone is an identity label, not a cryptographic deployment attestation.
    """
    git = os.getenv("VERCEL_GIT_COMMIT_SHA", "")
    try:
        # Read at most a full SHA plus a newline, and reject extra content.
        with _SOURCE_FILE.open("rb") as handle:
            raw = handle.read(42)
    except FileNotFoundError:
        return (git, "git_metadata") if _SHA.fullmatch(git) else ("unavailable", "unavailable")
    except OSError:
        return "unavailable", "invalid_receipt"
    try:
        baked = raw.decode("ascii").removesuffix("\n")
    except UnicodeError:
        return "unavailable", "invalid_receipt"
    if not _SHA.fullmatch(baked):
        return "unavailable", "invalid_receipt"
    if git and git != baked:
        return "unavailable", "conflict"
    return baked, "build_receipt"


def _no_store_headers():
    # Vercel CDN directives and browser directives are independent.
    return {"Cache-Control": "no-store", "CDN-Cache-Control": "no-store",
            "Vercel-CDN-Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}


def _platform_headers(request: Request):
    headers = {**_no_store_headers(), "Vary": "Origin"}
    configured = os.getenv("ARC_PREVIEW_UI_ORIGIN", "")
    if (_preview_target()
            and configured == _STAGING_UI_ORIGIN
            and request.headers.get("origin") == configured):
        headers["Access-Control-Allow-Origin"] = configured
    return headers


@app.get("/__arc/platform")
def platform(request: Request):
    source, source_origin = _source_identity()
    return JSONResponse({"service": "arc-api", "mode": "isolated-platform-preview",
            "runtime": "python-container", "business_api_enabled": False,
            "database_verified": False, "blob_roundtrip": _blob_status,
            "ws_probe_enabled": _ws_probe_enabled(),
            "production_ready": False,
            "source": source, "source_origin": source_origin}, headers=_platform_headers(request))


@app.websocket("/__arc/ws-probe")
async def ws_probe(websocket: WebSocket):
    """Bounded, synthetic transport probe. Never accepts business credentials."""
    if not _ws_probe_enabled():
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        async with asyncio.timeout(15):
            await websocket.send_json({"type": "ready", "mode": "synthetic"})
            if await websocket.receive_text() != "arc-ping-v1":
                await websocket.close(code=1008)
                return
            await websocket.send_text("arc-pong-v1")
            if await websocket.receive_bytes() != bytes(range(16)):
                await websocket.close(code=1008)
                return
            await websocket.send_bytes(bytes(range(16)))
            await websocket.close(code=1000)
    except WebSocketDisconnect:
        return
    except (TimeoutError, KeyError, RuntimeError):
        try:
            await websocket.close(code=1008)
        except (WebSocketDisconnect, RuntimeError):
            pass


@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def not_ready(request: Request, path: str):
    return JSONResponse(status_code=503, content={"success": False,
        "code": "ARC_PLATFORM_PREVIEW_ONLY",
        "message": "Business API disabled pending datastore, storage and worker validation."},
        headers={**_no_store_headers(), "Retry-After": "3600"})
