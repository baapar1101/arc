"""Explicit staging API dependency preflight; never imports app.main or serves traffic."""
import asyncio
import json
import os
import re
import sys
from urllib.parse import urlsplit

from app.core.settings import Settings
from app.core.managed_database import managed_postgres_url
from app.core.managed_redis import verify_staging_redis_targets, managed_media_redis_client
from app.core.production_security import validate_production_security
from app.services.telephony.gateway_edge_preflight import (
    connect_listener, probe_release_identity, probe_redis_isolation,
)


def _origin(value):
    if not isinstance(value, str) or not re.fullmatch(r"https://[a-z0-9.-]+", value):
        raise ValueError("Canonical staging HTTPS origin required")
    host = urlsplit(value).hostname
    if not host or any(not label or label.startswith("-") or label.endswith("-")
                       for label in host.split(".")):
        raise ValueError("Invalid staging hostname")
    if host == "tamastore.ir" or host.endswith(".tamastore.ir") or host in {
        "arc-api-black.vercel.app", "arc-api-baapar1101s-projects.vercel.app",
        "arc-crm-baapar1101s-projects.vercel.app",
    }:
        raise ValueError("Known shared or production origin refused")
    return value


def validate_config(settings, env):
    if (env.get("ARC_STAGING_API_PREFLIGHT") != "1"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"
            or env.get("HESABIX_BACKGROUND_JOBS_ENABLED") != "false"
            or env.get("VERCEL_ENV", "preview") != "preview"
            or env.get("HESABIX_RUN_NOTIFICATION_MODERATION_IN_API", "false") != "false"):
        raise ValueError("Explicit isolated preflight and disabled background jobs required")
    # Dedicated release rehearsal credentials are validated without exposing
    # them through the SDK's ambient BLOB_READ_WRITE_TOKEN.
    blob_mode = env.get("ARC_STAGING_BLOB_PREFLIGHT", "0")
    if blob_mode == "1":
        from arc_staging_blob_preflight import validate as validate_blob
        validate_blob(env)
    elif blob_mode != "0" or not env.get("BLOB_READ_WRITE_TOKEN"):
        raise ValueError("Explicit Blob credential configuration required")
    if (settings.environment.lower() not in {"production", "prod"}
            or settings.debug or settings.sqlalchemy_echo
            or not settings.api_key_pepper
            or not settings.arc_private_blob_required
            or settings.arc_database_url is None
            or settings.arc_migration_database_url is not None
            or not 1 <= settings.db_pool_timeout <= 2):
        raise ValueError("Secure runtime-only managed configuration required")
    ui = _origin(env.get("ARC_STAGING_UI_ORIGIN"))
    api = _origin(env.get("ARC_STAGING_API_ORIGIN"))
    edge = _origin(env.get("ARC_STAGING_EDGE_ORIGIN"))
    if len({ui, api, edge}) != 3 or settings.cors_allowed_origins != [ui]:
        raise ValueError("Distinct origins and exact UI CORS required")
    if settings.mcp_public_base_url != api:
        raise ValueError("MCP origin must match approved staging API")
    url = managed_postgres_url(settings.arc_database_url.get_secret_value(),
                               root_cert=settings.arc_db_ssl_root_cert)
    expected_host = env.get("ARC_STAGING_EXPECTED_DB_HOST")
    expected_name = env.get("ARC_STAGING_EXPECTED_DB_NAME")
    expected_port = env.get("ARC_STAGING_EXPECTED_DB_PORT")
    if (not expected_host or not expected_name or not expected_port
            or url.host != expected_host or url.database != expected_name
            or str(url.port or 5432) != expected_port):
        raise ValueError("Database target mismatch")
    verify_staging_redis_targets(settings,
        expected_cache=env.get("ARC_STAGING_EXPECTED_CACHE_TARGET"),
        expected_queue=env.get("ARC_STAGING_EXPECTED_QUEUE_TARGET"),
        expected_media=env.get("ARC_STAGING_EXPECTED_MEDIA_TARGET"))
    validate_production_security(settings)
    return url


async def preflight(settings, env):
    url = validate_config(settings, env)
    conn = connect_listener(url)
    try:
        database = probe_release_identity(conn, expected_database=url.database)
    finally:
        conn.close()
    media = managed_media_redis_client(settings)
    try:
        redis = await probe_redis_isolation(settings, media)
    finally:
        await media.aclose()
    return {"configuration_verified": True, "database": database,
            "redis": redis, "blob_credentials_present": True,
            "blob_isolation_verified": False, "business_api_enabled": False,
            "production_ready": False}


def main():
    try:
        # Do not read the repository dotenv, even if the guard is misconfigured.
        if os.environ.get("HESABIX_ENV_FILE") != "/dev/null":
            raise ValueError("Disable dotenv")
        settings = Settings(_env_file=None)
        print(json.dumps(asyncio.run(preflight(settings, os.environ)), sort_keys=True))
        return 0
    except Exception:
        # Never serialize configuration, SQL errors, credentials or tracebacks.
        print("ARC_STAGING_API_PREFLIGHT_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
