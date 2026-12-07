"""Offline staging runtime inventory. Presence is not connection qualification.

No imports of application settings, dotenv, network clients or app.main.
No environment values, DSNs, tokens, hostnames or exception details are emitted.
Run only in the explicitly approved preview runtime/operator environment.
"""
import json
import os
import sys

GROUPS = {
    "database": (
        "ARC_DATABASE_URL", "ARC_STAGING_EXPECTED_DB_HOST",
        "ARC_STAGING_EXPECTED_DB_NAME", "ARC_STAGING_EXPECTED_DB_PORT",
    ),
    "redis_cache": ("ARC_CACHE_REDIS_URL", "ARC_STAGING_EXPECTED_CACHE_TARGET"),
    "redis_queue": ("ARC_QUEUE_REDIS_URL", "ARC_STAGING_EXPECTED_QUEUE_TARGET"),
    "redis_media": ("ARC_MEDIA_REDIS_URL", "ARC_STAGING_EXPECTED_MEDIA_TARGET"),
    "blob": (
        "ARC_STAGING_BLOB_READ_WRITE_TOKEN", "ARC_STAGING_EXPECTED_BLOB_STORE_ID",
        "ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS",
    ),
    "origins": (
        "ARC_STAGING_UI_ORIGIN", "ARC_STAGING_API_ORIGIN", "ARC_STAGING_EDGE_ORIGIN",
        "CORS_ALLOWED_ORIGINS", "MCP_PUBLIC_BASE_URL",
    ),
    "security": (
        "API_KEY_PEPPER", "CAPTCHA_SECRET", "SHARE_LINK_SECRET",
        "ENCRYPTION_KEY", "WALLET_WEBHOOK_SECRET", "DB_POOL_TIMEOUT",
    ),
}
REQUIRED_FLAGS = {
    "ARC_STAGING_API_PREFLIGHT": "1",
    "ARC_STAGING_HTTP_ONLY": "1",
    "ARC_STAGING_BLOB_PREFLIGHT": "1",
    "HESABIX_ENV_FILE": "/dev/null",
    "HESABIX_BACKGROUND_JOBS_ENABLED": "false",
    "HESABIX_RUN_NOTIFICATION_MODERATION_IN_API": "false",
    "ENVIRONMENT": "production",
    "DEBUG": "false",
    "SQLALCHEMY_ECHO": "false",
    "ARC_PRIVATE_BLOB_REQUIRED": "true",
}
FORBIDDEN = (
    "ARC_MIGRATION_DATABASE_URL", "BLOB_READ_WRITE_TOKEN", "BLOB_STORE_ID",
    "VERCEL_OIDC_TOKEN",
)


def _present(env, key):
    value = env.get(key)
    return isinstance(value, str) and bool(value.strip())


def inventory(env):
    if (env.get("ARC_STAGING_RUNTIME_INVENTORY") != "1"
            or env.get("VERCEL_ENV", "preview") != "preview"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"):
        raise ValueError("Explicit offline staging inventory required")
    groups = {
        name: {"missing": [key for key in keys if not _present(env, key)]}
        for name, keys in GROUPS.items()
    }
    invalid_flags = [key for key, value in REQUIRED_FLAGS.items() if env.get(key) != value]
    forbidden_present = [key for key in FORBIDDEN if _present(env, key)]
    complete = not (invalid_flags or forbidden_present or any(g["missing"] for g in groups.values()))
    return {
        "schema_version": 1,
        "mode": "offline_configuration_presence",
        "groups": groups,
        "invalid_flags": invalid_flags,
        "forbidden_present": forbidden_present,
        "configuration_presence_complete": complete,
        "database_verified": False,
        "redis_isolation_verified": False,
        "blob_isolation_verified": False,
        "business_api_enabled": False,
        "production_ready": False,
    }


def main():
    try:
        result = inventory(os.environ)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["configuration_presence_complete"] else 2
    except Exception:
        print("ARC_STAGING_RUNTIME_INVENTORY_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
