"""Isolated Vercel platform preview. Business traffic stays disabled until cutover gates pass."""
import os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="ARC Vercel platform preview", docs_url=None, redoc_url=None, openapi_url=None)

@app.get("/__arc/platform")
def platform():
    return {"service": "arc-api", "mode": "isolated-platform-preview",
            "runtime": "python-container", "business_api_enabled": False,
            "database_verified": False, "production_ready": False,
            "source": os.getenv("VERCEL_GIT_COMMIT_SHA", "unavailable")}

@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def not_ready(request: Request, path: str):
    return JSONResponse(status_code=503, content={"success": False,
        "code": "ARC_PLATFORM_PREVIEW_ONLY",
        "message": "Business API disabled pending datastore, storage and worker validation."},
        headers={"Cache-Control": "no-store", "Retry-After": "3600"})
