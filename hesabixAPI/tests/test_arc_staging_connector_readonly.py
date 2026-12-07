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


@pytest.mark.parametrize("failure", ["dependency_false", "dependency_error", "reader_error", "authorization_error"])
def test_hybrid_revalidates_and_latches_failure_until_fresh_generation(monkeypatch, failure):
    settings, env = config()
    env["ARC_HYBRID_REHEARSAL"] = "1"
    state = {"failed": False, "checks": 0, "auth": 0}

    async def startup(*args, **kwargs):
        state["checks"] += 1
        if state["failed"] and failure == "dependency_error":
            raise RuntimeError("synthetic credential DO_NOT_LOG")
        return not (state["failed"] and failure == "dependency_false")

    def reader(url):
        if state["failed"] and failure == "reader_error":
            raise RuntimeError("synthetic reader DO_NOT_LOG")

    def authorize(*args):
        state["auth"] += 1
        if state["failed"] and failure == "authorization_error":
            raise RuntimeError("synthetic auth DO_NOT_LOG")
        return True

    monkeypatch.setattr(entry, "isolate_startup", startup)
    monkeypatch.setattr(entry, "_verify_reader_target", reader)
    monkeypatch.setattr(entry, "_authorized", authorize)
    path = "/api/v1/telephony/connector/preflight?nonce=" + "a" * 32
    headers = {"Authorization": "Bearer fixture-only",
               "X-Hesabix-Business-Id": "201", "X-Hesabix-Pbx-Id": "101"}
    app = entry.create_app(settings, env)
    with TestClient(app) as client:
        assert state["checks"] == 1
        assert client.get(path, headers=headers).status_code == 200
        assert state["checks"] == 2
        assert client.get("/__arc/staging").status_code == 200
        assert state["checks"] == 3
        state["failed"] = True
        denied = client.get(path, headers=headers)
        assert denied.status_code == 503
        assert denied.json() == {"success": False}
        assert "DO_NOT_LOG" not in denied.text
        assert app.state.ready is False
        state["failed"] = False
        checks, auth = state["checks"], state["auth"]
        assert client.get(path, headers=headers).status_code == 503
        assert client.get("/__arc/staging").json()["ready"] is False
        assert (state["checks"], state["auth"]) == (checks, auth)
    with TestClient(entry.create_app(settings, env)) as fresh:
        assert fresh.get(path, headers=headers).status_code == 200
        health = fresh.get("/__arc/staging")
        assert health.json()["ready"] is True
        assert health.json()["business_api_enabled"] is False
        assert health.json()["production_ready"] is False


def test_hybrid_invalid_flag_refused():
    settings, env = config()
    with pytest.raises(ValueError, match="Invalid hybrid rehearsal flag"):
        entry.create_app(settings, env | {"ARC_HYBRID_REHEARSAL": "yes"})


@pytest.mark.parametrize("first_route", ["health", "connector"])
def test_hybrid_concurrent_requests_shed_load_without_latching(monkeypatch, first_route):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    settings, env = config()
    env["ARC_HYBRID_REHEARSAL"] = "1"
    entered, release = Event(), Event()
    counts = {"checks": 0, "auth": 0}
    blocking = False

    async def startup(*args, **kwargs):
        counts["checks"] += 1
        if blocking:
            entered.set()
            if not release.wait(timeout=5):
                raise RuntimeError("Synthetic probe release timed out")
        return True

    def authorize(*args):
        counts["auth"] += 1
        return True

    monkeypatch.setattr(entry, "isolate_startup", startup)
    monkeypatch.setattr(entry, "_verify_reader_target", lambda url: None)
    monkeypatch.setattr(entry, "_authorized", authorize)
    path = "/api/v1/telephony/connector/preflight?nonce=" + "a" * 32
    headers = {"Authorization": "Bearer fixture-only",
               "X-Hesabix-Business-Id": "201", "X-Hesabix-Pbx-Id": "101"}
    app = entry.create_app(settings, env)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as executor:
        blocking = True
        def first_request():
            if first_route == "health":
                return client.get("/__arc/staging")
            return client.get(path, headers=headers)
        future = executor.submit(first_request)
        try:
            assert entered.wait(timeout=5)
            # Both competing routes refuse while the first fresh check is
            # outstanding, without running another check or authorization.
            assert client.get("/__arc/staging").status_code == 503
            assert client.get(path, headers=headers).status_code == 503
            assert counts == {"checks": 2, "auth": 0}
            assert app.state.ready is True
        finally:
            blocking = False
            release.set()
        assert future.result(timeout=5).status_code == 200
        assert counts["auth"] == int(first_route == "connector")
        assert client.get(path, headers=headers).status_code == 200
        assert counts["checks"] == 3
        assert app.state.ready is True
