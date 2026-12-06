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
    assert "access-control-allow-origin" not in response.headers
    assert json.loads(response.body)["code"] == "ARC_PLATFORM_PREVIEW_ONLY"
