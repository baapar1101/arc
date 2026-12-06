"""Synthetic preflight tests; no real credentials or external connection."""
import asyncio

import pytest

import arc_staging_api_preflight as gate
from app.core.settings import Settings


def fixture():
    api = "https://api.example.invalid"
    ui = "https://ui.example.invalid"
    settings = Settings(_env_file=None, environment="production", debug=False,
        sqlalchemy_echo=False, api_key_pepper="synthetic-pepper",
        captcha_secret="synthetic-captcha", share_link_secret="synthetic-share",
        encryption_key="synthetic-encryption", wallet_webhook_secret="synthetic-wallet",
        mcp_public_base_url=api, cors_allowed_origins=[ui], db_pool_timeout=2,
        arc_private_blob_required=True,
        arc_database_url="postgresql://arc:DO_NOT_LOG@db.example.invalid/arc_staging",
        arc_cache_redis_url="rediss://default:DO_NOT_LOG@cache.example.invalid",
        arc_queue_redis_url="rediss://default:DO_NOT_LOG@queue.example.invalid",
        arc_media_redis_url="rediss://default:DO_NOT_LOG@media.example.invalid")
    env = dict(ARC_STAGING_API_PREFLIGHT="1", HESABIX_ENV_FILE="/dev/null",
        HESABIX_BACKGROUND_JOBS_ENABLED="false", VERCEL_ENV="preview",
        BLOB_READ_WRITE_TOKEN="synthetic-only",
        ARC_STAGING_UI_ORIGIN=ui, ARC_STAGING_API_ORIGIN=api,
        ARC_STAGING_EDGE_ORIGIN="https://edge.example.invalid",
        ARC_STAGING_EXPECTED_DB_HOST="db.example.invalid",
        ARC_STAGING_EXPECTED_DB_NAME="arc_staging",
        ARC_STAGING_EXPECTED_DB_PORT="5432",
        ARC_STAGING_EXPECTED_CACHE_TARGET="cache.example.invalid:6379",
        ARC_STAGING_EXPECTED_QUEUE_TARGET="queue.example.invalid:6379",
        ARC_STAGING_EXPECTED_MEDIA_TARGET="media.example.invalid:6379")
    return settings, env


@pytest.mark.parametrize("patch", [
    {"VERCEL_ENV": "production"}, {"ARC_STAGING_API_PREFLIGHT": "0"},
    {"HESABIX_ENV_FILE": ".env"}, {"HESABIX_BACKGROUND_JOBS_ENABLED": "true"},
    {"HESABIX_RUN_NOTIFICATION_MODERATION_IN_API": "true"},
    {"ARC_STAGING_EXPECTED_DB_HOST": "other.example.invalid"},
    {"ARC_STAGING_EXPECTED_DB_PORT": "5433"},
    {"ARC_STAGING_EXPECTED_MEDIA_TARGET": "cache.example.invalid:6379"},
    {"ARC_STAGING_EDGE_ORIGIN": "https://tamastore.ir"},
    {"ARC_STAGING_EDGE_ORIGIN": "https://api.example.invalid"},
    {"BLOB_READ_WRITE_TOKEN": ""},
])
def test_invalid_environment_never_connects(monkeypatch, patch):
    settings, env = fixture()
    monkeypatch.setattr(gate, "connect_listener", lambda *a: pytest.fail("connection opened"))
    with pytest.raises(ValueError) as exc:
        asyncio.run(gate.preflight(settings, env | patch))
    assert "DO_NOT_LOG" not in str(exc.value)


@pytest.mark.parametrize("patch", [
    {"debug": True}, {"environment": "development"}, {"sqlalchemy_echo": True},
    {"cors_allowed_origins": ["*"]}, {"arc_private_blob_required": False},
    {"arc_migration_database_url": "postgresql://migrate:secret@db.example.invalid/arc_staging"},
])
def test_invalid_settings(patch):
    settings, env = fixture()
    with pytest.raises(ValueError):
        gate.validate_config(settings.model_copy(update=patch), env)


def test_success_is_dependency_evidence_only(monkeypatch):
    settings, env = fixture()
    class DB:
        closed = False
        def close(self):
            self.closed = True
    class Redis:
        closed = False
        async def aclose(self):
            self.closed = True
    db, redis = DB(), Redis()
    monkeypatch.setattr(gate, "connect_listener", lambda url: db)
    monkeypatch.setattr(gate, "probe_release_identity",
                        lambda conn, **kw: {"migration_revision_verified": True})
    monkeypatch.setattr(gate, "managed_media_redis_client", lambda config: redis)
    async def probe(config, client):
        return {"distinct_runtime_identities": True}
    monkeypatch.setattr(gate, "probe_redis_isolation", probe)
    result = asyncio.run(gate.preflight(settings, env))
    assert db.closed and redis.closed
    assert result["configuration_verified"]
    assert not result["business_api_enabled"]
    assert not result["blob_isolation_verified"]
    assert not result["production_ready"]


def test_legacy_startup_profile_does_not_probe(monkeypatch):
    from app.core.api_startup_profile import http_only_staging, isolate_startup
    monkeypatch.setattr(gate, "validate_config", lambda *a: pytest.fail("unexpected validation"))
    assert http_only_staging(None, {}) is False
    assert asyncio.run(isolate_startup(None, {}, expected=False)) is False


@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_HTTP_ONLY": "yes"},
    {"VERCEL_ENV": "production"},
    {"ARC_STAGING_API_PREFLIGHT": "0"},
    {"HESABIX_BACKGROUND_JOBS_ENABLED": "true"},
])
def test_http_only_rejects_invalid_configuration(patch):
    from app.core.api_startup_profile import http_only_staging
    settings, env = fixture()
    with pytest.raises(ValueError):
        http_only_staging(settings, env | {"ARC_STAGING_HTTP_ONLY": "1"} | patch)


def test_http_only_requires_confirmed_preflight_and_never_falls_back(monkeypatch):
    from app.core.api_startup_profile import http_only_staging, isolate_startup
    settings, env = fixture()
    env["ARC_STAGING_HTTP_ONLY"] = "1"
    assert http_only_staging(settings, env) is True

    async def good(*args):
        return {"configuration_verified": True,
                "database": {"migration_revision_verified": True},
                "redis": {"distinct_runtime_identities": True},
                "business_api_enabled": False, "production_ready": False}

    monkeypatch.setattr(gate, "preflight", good)
    assert asyncio.run(isolate_startup(settings, env, expected=True)) is True
    with pytest.raises(ValueError):
        asyncio.run(isolate_startup(settings, env | {"ARC_STAGING_HTTP_ONLY": "0"}, expected=True))

    async def bad(*args):
        return {"configuration_verified": True}

    monkeypatch.setattr(gate, "preflight", bad)
    with pytest.raises(RuntimeError):
        asyncio.run(isolate_startup(settings, env, expected=True))


@pytest.mark.parametrize("flag", [
    "ARC_STAGING_HTTP_ONLY", "ARC_STAGING_CONNECTOR_READONLY",
    "ARC_STAGING_API_PREFLIGHT", "ARC_STAGING_RELEASE_PREFLIGHT",
])
def test_full_application_refuses_restricted_profile_before_router_import(flag):
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = dict(os.environ)
    env[flag] = "1"
    code = """
import sys
try:
    import app.main
except RuntimeError as exc:
    assert 'app.main refused' in str(exc)
    assert 'adapters.db.session' not in sys.modules
    assert not any(x.startswith('adapters.api.v1') for x in sys.modules)
else:
    raise AssertionError('Full business API imported under a restricted profile')
"""
    subprocess.run([sys.executable, "-c", code], env=env,
                   cwd=Path(__file__).resolve().parents[1], check=True, timeout=20)


def test_full_application_profile_default_and_invalid_flags():
    from app.core.api_startup_profile import reject_full_api_staging
    reject_full_api_staging({})
    reject_full_api_staging({"ARC_STAGING_HTTP_ONLY": "0"})
    with pytest.raises(RuntimeError, match="app.main refused"):
        reject_full_api_staging({"ARC_STAGING_HTTP_ONLY": "yes"})
