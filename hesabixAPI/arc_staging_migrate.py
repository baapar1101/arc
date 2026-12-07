"""Operator-only Alembic upgrade for an independently approved synthetic database."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from alembic.script import ScriptDirectory
from app.core.managed_database import managed_postgres_url
from app.services.telephony.gateway_edge_preflight import (
    EXPECTED_EDGE_REVISION, connect_listener, probe_release_identity,
)

ROOT = Path(__file__).resolve().parent


def validate(env):
    if (env.get("ARC_STAGING_MIGRATE") != "1"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"
            or env.get("VERCEL_ENV") is not None
            or env.get("ARC_DATABASE_URL")
            or not env.get("ARC_MIGRATION_DATABASE_URL")):
        raise ValueError("Explicit isolated migration runner required")
    url = managed_postgres_url(env["ARC_MIGRATION_DATABASE_URL"],
        root_cert=env.get("ARC_DB_SSL_ROOT_CERT", "/etc/ssl/certs/ca-certificates.crt"))
    if url.port == 0 or (url.host, url.database, str(url.port or 5432)) != (
            env.get("ARC_STAGING_EXPECTED_DB_HOST"), env.get("ARC_STAGING_EXPECTED_DB_NAME"),
            env.get("ARC_STAGING_EXPECTED_DB_PORT")):
        raise ValueError("Migration target mismatch")
    baseline = env.get("ARC_STAGING_EXPECTED_BASE_REVISION", "")
    if baseline != "base" and not re.fullmatch(r"[A-Za-z0-9_]{1,255}", baseline):
        raise ValueError("Explicit baseline revision required")
    if baseline == EXPECTED_EDGE_REVISION:
        raise ValueError("Already at reviewed head; upgrade refused")
    return url, baseline


def check_baseline(conn, url, baseline):
    with conn.cursor() as cur:
        cur.execute("""SELECT current_database(), current_user,
                       pg_get_userbyid(datdba), pg_is_in_recovery()
                       FROM pg_database WHERE datname=current_database()""")
        if cur.fetchone() != (url.database, url.username, url.username, False):
            raise RuntimeError("Dedicated primary database owner required")
        cur.execute("SELECT version_num FROM public.alembic_version")
        if cur.fetchall() != ([] if baseline == "base" else [(baseline,)]):
            raise RuntimeError("Database baseline revision mismatch")
        # Necessary, not sufficient, proof of a synthetic database.
        cur.execute("SELECT EXISTS (SELECT 1 FROM public.businesses)")
        if cur.fetchone() != (False,):
            raise RuntimeError("Nonempty business table refused")


def upgrade(url, original_dsn):
    # Alembic model imports create an application engine. Both DSNs point
    # to the same approved target in this temporary child only.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "SYSTEMROOT", "LANG", "LC_ALL")
           if k in os.environ}
    env.update(HESABIX_ENV_FILE="/dev/null", ENVIRONMENT="development",
               DEBUG="false", SQLALCHEMY_ECHO="false", REDIS_ENABLED="false",
               HESABIX_BACKGROUND_JOBS_ENABLED="false",
               HESABIX_RUN_NOTIFICATION_MODERATION_IN_API="false",
               ARC_DATABASE_URL=original_dsn, ARC_MIGRATION_DATABASE_URL=original_dsn,
               ARC_DB_SSL_ROOT_CERT=url.query["sslrootcert"])
    subprocess.run([sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"),
                    "upgrade", EXPECTED_EDGE_REVISION], cwd=ROOT, env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   check=True, timeout=600)


def migrate(env):
    url, baseline = validate(env)
    scripts = ScriptDirectory(str(ROOT / "migrations"))
    if scripts.get_heads() != [EXPECTED_EDGE_REVISION]:
        raise RuntimeError("Reviewed migration head mismatch")
    if baseline != "base":
        scripts.get_revision(baseline)
    conn = connect_listener(url)
    try:
        with conn.cursor() as cur:
            # Cooperative lock shared with bootstrap, not other SQL clients.
            cur.execute("SELECT pg_try_advisory_lock(916202612060001)")
            if cur.fetchone() != (True,):
                raise RuntimeError("Concurrent staging migration refused")
        check_baseline(conn, url, baseline)
        upgrade(url, env["ARC_MIGRATION_DATABASE_URL"])
        evidence = probe_release_identity(conn, expected_database=url.database)
        if evidence.get("migration_revision_verified") is not True:
            raise RuntimeError("Migration revision not confirmed")
        return {"migration_complete": True, "revision": EXPECTED_EDGE_REVISION,
                "database_identity_verified": True, "production_ready": False}
    finally:
        conn.close()


def main():
    try:
        print(json.dumps(migrate(dict(os.environ)), sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_MIGRATION_REFUSED_OR_FAILED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
