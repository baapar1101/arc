"""Explicit staging-only startup profile. Legacy execution is the default."""
from collections.abc import Mapping


def reject_full_api_staging(env: Mapping[str, str]) -> None:
    """Never expose the business application under a rehearsal profile."""
    for name in ("ARC_STAGING_HTTP_ONLY", "ARC_STAGING_CONNECTOR_READONLY",
                 "ARC_STAGING_API_PREFLIGHT", "ARC_STAGING_RELEASE_PREFLIGHT"):
        if env.get(name, "0") != "0":
            raise RuntimeError("Restricted staging requires the isolated entrypoint; app.main refused")


def http_only_staging(settings, env: Mapping[str, str]) -> bool:
    value = env.get("ARC_STAGING_HTTP_ONLY", "0")
    if value == "0":
        return False
    if value != "1":
        raise ValueError("Invalid ARC_STAGING_HTTP_ONLY")
    # No implicit opt-in and no production target. Validate without connecting.
    from arc_staging_api_preflight import validate_config
    validate_config(settings, env)
    return True


async def isolate_startup(settings, env: Mapping[str, str], *, expected: bool) -> bool:
    """Return True only after a successful dependency preflight.

    The caller must skip all normal subscriber/worker initialization on True.
    Never fall back to normal startup after an opt-in preflight failure.
    """
    if http_only_staging(settings, env) != expected:
        raise ValueError("API startup profile changed")
    if not expected:
        return False
    from arc_staging_api_preflight import preflight
    report = await preflight(settings, env)
    if (report.get("configuration_verified") is not True
            or report.get("database", {}).get("migration_revision_verified") is not True
            or report.get("redis", {}).get("distinct_runtime_identities") is not True
            or report.get("business_api_enabled") is not False
            or report.get("production_ready") is not False):
        raise RuntimeError("Staging API dependency preflight not confirmed")
    return True
