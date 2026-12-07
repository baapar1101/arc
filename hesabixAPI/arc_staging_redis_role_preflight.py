"""Operator-only single Redis role probe; never enables API or workers.

Use fresh credentials and an independently inventoried dedicated staging
resource. Success is point-in-time evidence, not cross-role isolation.
"""
import argparse
import json
import os
import re
import sys

from redis import Redis
from app.core.managed_redis import _endpoint

ROLES = ("cache", "queue", "media")


def _validated_endpoint(role, env):
    if (role not in ROLES
            or env.get("ARC_STAGING_REDIS_ROLE_PREFLIGHT") != "1"
            or env.get("ARC_STAGING_REDIS_INVENTORY_CONFIRMED") != "1"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"
            or env.get("VERCEL_ENV", "preview") != "preview"):
        raise ValueError("Explicit dedicated staging operator probe required")
    key = role.upper()
    expected = env.get(f"ARC_STAGING_EXPECTED_{key}_TARGET", "")
    host, port, username, password = _endpoint(env.get(f"ARC_{key}_REDIS_URL", ""))
    if (expected != f"{host}:{port}" or not re.fullmatch(
            r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?:[1-9][0-9]{0,4}", expected)
            or any(not part or part.startswith("-") or part.endswith("-")
                   for part in host.split("."))):
        raise ValueError("Approved Redis target mismatch")
    return host, port, username, password


def _inspect(role, env, endpoint, client_factory):
    host, port, username, password = endpoint
    client = client_factory(
        host=host, port=port, username=username or None, password=password,
        db=0, ssl=True, ssl_cert_reqs="required", ssl_check_hostname=True,
        ssl_ca_certs=env.get("ARC_REDIS_SSL_ROOT_CERT") or None,
        decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
    )
    try:
        if client.ping() is not True or client.info("replication").get("role") != "master":
            raise RuntimeError("Redis primary unavailable")
        identity = client.info("server").get("run_id")
        if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{40}", identity):
            raise RuntimeError("Redis runtime identity unavailable")
        if role != "cache" and client.info("memory").get("maxmemory_policy") != "noeviction":
            raise RuntimeError("Queue/media requires noeviction")
        return identity, {"role": role, "target_verified": True, "tls_verified": True,
                "authenticated_primary": True, "runtime_identity_available": True,
                "noeviction_verified": role != "cache",
                "cross_role_isolation_verified": False,
                "business_api_enabled": False, "production_ready": False}
    finally:
        client.close()


def probe(role, env, *, client_factory=Redis):
    _, receipt = _inspect(role, env, _validated_endpoint(role, env), client_factory)
    return receipt


def probe_all(env, *, client_factory=Redis):
    """Independent three-role point-in-time check, without a database.

    Validate every target before connecting. Keep runtime identities internal;
    no writes, CONFIG changes or provider-account isolation claims.
    """
    endpoints = {role: _validated_endpoint(role, env) for role in ROLES}
    if len({endpoint[:2] for endpoint in endpoints.values()}) != len(ROLES):
        raise ValueError("Dedicated Redis endpoints must be distinct")
    identities = set()
    receipts = {}
    for role, endpoint in endpoints.items():
        identity, receipt = _inspect(role, env, endpoint, client_factory)
        if identity in identities:
            raise RuntimeError("Redis runtime identity shared across roles")
        identities.add(identity)
        receipts[role] = receipt
    return {"mode": "redis_only_staging_preflight", "roles": receipts,
            "cross_role_isolation_verified": True, "provider_isolation_verified": False,
            "business_api_enabled": False, "production_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=(*ROLES, "all"))
    args = parser.parse_args()
    try:
        result = probe_all(os.environ) if args.role == "all" else probe(args.role, os.environ)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_REDIS_ROLE_PREFLIGHT_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
