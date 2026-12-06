"""Narrow staging route contract, with synthetic dependency probes."""
import pytest
from fastapi.testclient import TestClient

import arc_staging_connector_readonly as entry
from tests.test_arc_staging_api_preflight import fixture


def config():
    settings, env = fixture()
    env.update(ARC_STAGING_HTTP_ONLY="1", ARC_STAGING_CONNECTOR_READONLY="1",
               ARC_STAGING_BUSINESS_ID="201", ARC_STAGING_PBX_ID="101")
    return settings, env


def test_readonly_route_allowlist_and_connector_scope(monkeypatch):
    settings, env = config()
    async def startup(*args, **kwargs):
        return True
    monkeypatch.setattr(entry, "isolate_startup", startup)
    monkeypatch.setattr(entry, "_verify_reader_target", lambda url: None)
    calls = []
    def authorize(url, settings, business, pbx, token):
        calls.append((business, pbx))
        return token == "fixture-only"
    monkeypatch.setattr(entry, "_authorized", authorize)
    headers = {"Authorization": "Bearer fixture-only",
               "X-Hesabix-Business-Id": "201", "X-Hesabix-Pbx-Id": "101"}
    path = "/api/v1/telephony/connector/preflight"
    nonce = "a" * 32
    with TestClient(entry.create_app(settings, env)) as client:
        assert client.get("/__arc/staging").json()["production_ready"] is False
        for method, denied in [
            ("POST", "/api/v1/auth/login"), ("GET", "/api/v1/businesses"),
            ("POST", "/api/v1/telephony/connector/events"),
            ("GET", "/api/v1/telephony/connector/commands/poll"),
            ("POST", "/api/v1/wallet/webhook"), ("GET", "/docs"),
            ("GET", "/openapi.json"), ("GET", path + "/"),
        ]:
            assert client.request(method, denied, follow_redirects=False).status_code == 404
        assert client.post(path).status_code == 405
        assert client.get(path, params={"nonce": nonce}).status_code == 401
        assert client.get(path, params={"nonce": nonce},
                          headers={**headers, "X-Hesabix-Pbx-Id": "102"}).status_code == 401
        assert client.get(path, params=[("nonce", nonce), ("nonce", nonce)],
                          headers=headers).status_code == 400
        assert not calls
        assert client.get(path, params={"nonce": nonce},
                          headers={**headers, "Authorization": "Bearer incorrect"}).status_code == 401
        reply = client.get(path, params={"nonce": nonce}, headers=headers)
        assert reply.status_code == 200 and reply.headers["cache-control"] == "no-store"
        assert reply.json() == {"success": True, "data": {
            "protocol": "arc-connector-preflight-v1", "nonce": nonce,
            "business_id": 201, "pbx_id": 101, "authorized": True}}
        assert calls == [(201, 101), (201, 101)]


@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_CONNECTOR_READONLY": "0"}, {"ARC_STAGING_HTTP_ONLY": "0"},
    {"ARC_STAGING_BUSINESS_ID": "0"}, {"ARC_STAGING_PBX_ID": "101.0"},
    {"VERCEL_ENV": "production"},
])
def test_explicit_scope_and_staging_only(patch):
    settings, env = config()
    with pytest.raises(ValueError):
        entry.create_app(settings, env | patch)


def test_failed_startup_does_not_serve(monkeypatch):
    settings, env = config()
    async def startup(*args, **kwargs):
        return False
    monkeypatch.setattr(entry, "isolate_startup", startup)
    with pytest.raises(RuntimeError):
        with TestClient(entry.create_app(settings, env)):
            pytest.fail("unexpected startup")


def test_elevated_role_prevents_startup(monkeypatch):
    settings, env = config()
    async def startup(*args, **kwargs):
        return True
    def deny(url):
        raise RuntimeError("Dedicated unprivileged connector role required")
    monkeypatch.setattr(entry, "isolate_startup", startup)
    monkeypatch.setattr(entry, "_verify_reader_target", deny)
    with pytest.raises(RuntimeError, match="Dedicated unprivileged"):
        with TestClient(entry.create_app(settings, env)):
            pytest.fail("Unexpected startup with elevated role")
