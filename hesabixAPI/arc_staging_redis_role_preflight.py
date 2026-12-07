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


def probe(role, env, *, client_factory=Redis):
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
        return {"role": role, "target_verified": True, "tls_verified": True,
                "authenticated_primary": True, "runtime_identity_available": True,
                "noeviction_verified": role != "cache",
                "cross_role_isolation_verified": False,
                "business_api_enabled": False, "production_ready": False}
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=ROLES)
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.role, os.environ), sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_REDIS_ROLE_PREFLIGHT_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
