"""Explicit operator-only rehearsal of dependencies; no deployment or promotion."""
import asyncio
import json
import os
import sys

from app.core.settings import Settings
import arc_staging_api_preflight as api_gate
import arc_staging_blob_preflight as blob_gate


async def qualify(settings, env):
    # Snapshot operator configuration, reject both credential sets and all
    # local config errors before making any network or storage requests.
    env = dict(env)
    if (env.get("ARC_STAGING_RELEASE_PREFLIGHT") != "1"
            or env.get("ARC_STAGING_BLOB_PREFLIGHT") != "1"
            or env.get("VERCEL_ENV") != "preview"):
        raise ValueError("Explicit staging release preflight required")
    blob_gate.validate(env)
    api_gate.validate_config(settings, env)
    report = await api_gate.preflight(settings, env)
    if (report.get("configuration_verified") is not True
            or report.get("database", {}).get("database_identity_verified") is not True
            or report.get("database", {}).get("migration_revision_verified") is not True
            or report.get("redis", {}).get("distinct_runtime_identities") is not True
            or report.get("redis", {}).get("queue_noeviction") is not True
            or report.get("redis", {}).get("media_noeviction") is not True
            or report.get("business_api_enabled") is not False
            or report.get("production_ready") is not False):
        raise RuntimeError("Read-only dependency checks not confirmed")
    storage = await blob_gate.preflight(env)
    if (storage.get("configured_store_verified") is not True
            or storage.get("private_roundtrip_verified") is not True
            or storage.get("cleanup_request_verified") is not True
            or storage.get("production_ready") is not False):
        raise RuntimeError("Dedicated storage checks not confirmed")
    # Do not include provider identifiers, credentials, raw responses or
    # exception details. This is point-in-time evidence, not approval.
    return {"database_verified": True, "redis_isolation_verified": True,
            "blob_roundtrip_verified": True, "blob_cleanup_request_verified": True,
            "dependency_rehearsal_verified": True,
            "provider_inventory_verified": False,
            "backend_egress_verified": False,
            "deployment_authorized": False, "production_ready": False}


def main():
    try:
        if os.environ.get("HESABIX_ENV_FILE") != "/dev/null":
            raise ValueError("Disable dotenv")
        settings = Settings(_env_file=None)
        print(json.dumps(asyncio.run(qualify(settings, os.environ)), sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_RELEASE_PREFLIGHT_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
