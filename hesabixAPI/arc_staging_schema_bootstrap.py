"""Operator-only schema bootstrap for an independently reviewed EMPTY staging database.

No customer data restore, no automatic migration, no credential in argv.
A failed or interrupted bootstrap must be discarded and recreated, not retried.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

from app.core.managed_database import managed_postgres_url
from app.services.telephony.gateway_edge_preflight import connect_listener

ROOT = Path(__file__).resolve().parent
SEED_SQL = ROOT / "scripts" / "arc_staging_reference_seed.sql"


def validate(env, archive):
    if (env.get("ARC_STAGING_SCHEMA_BOOTSTRAP") != "1"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"
            or env.get("VERCEL_ENV", "preview") != "preview"
            or env.get("ARC_DATABASE_URL")
            or not env.get("ARC_MIGRATION_DATABASE_URL")):
        raise ValueError("Explicit isolated operator migration environment required")
    url = managed_postgres_url(env["ARC_MIGRATION_DATABASE_URL"],
        root_cert=env.get("ARC_DB_SSL_ROOT_CERT", "/etc/ssl/certs/ca-certificates.crt"))
    if (url.host, url.database, str(url.port if url.port is not None else 5432)) != (
            env.get("ARC_STAGING_EXPECTED_DB_HOST"), env.get("ARC_STAGING_EXPECTED_DB_NAME"),
            env.get("ARC_STAGING_EXPECTED_DB_PORT")):
        raise ValueError("Migration target mismatch")
    if url.port == 0:
        raise ValueError("Invalid migration port")
    if not re.fullmatch(r"[0-9a-f]{64}", env.get("ARC_STAGING_SEED_SHA256", "")):
        raise ValueError("Explicit reviewed archive digest required")
    if not archive.is_file() or archive.is_symlink():
        raise ValueError("Regular seed archive required")
    with archive.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != env["ARC_STAGING_SEED_SHA256"]:
            raise ValueError("Seed archive digest mismatch")
    return url


def empty_database(conn, url):
    with conn.cursor() as cur:
        cur.execute("""SELECT current_database(), current_user,
                   pg_get_userbyid(datdba), pg_is_in_recovery()
                   FROM pg_database WHERE datname=current_database()""")
        if cur.fetchone() != (url.database, url.username, url.username, False):
            raise RuntimeError("Dedicated primary database owner required")
        cur.execute("""SELECT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
            AND c.relkind IN ('r','p','v','m','f','S')
        ), EXISTS (
            SELECT 1 FROM pg_namespace n
            WHERE n.nspname !~ '^pg_' AND n.nspname NOT IN ('public','information_schema')
        ), EXISTS (
            SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='public'
        )""")
        if cur.fetchone() != (False, False, False):
            raise RuntimeError("Nonempty database refused; never overwrite")


def child_env(url):
    # Deliberately do not inherit arbitrary PG* or application settings.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "SYSTEMROOT", "LANG", "LC_ALL")
           if k in os.environ}
    env.update(PGHOST=url.host, PGPORT=str(url.port or 5432),
               PGDATABASE=url.database, PGUSER=url.username,
               PGPASSWORD=url.password, PGSSLMODE="verify-full",
               PGSSLROOTCERT=url.query["sslrootcert"],
               PGCHANNELBINDING=url.query.get("channel_binding", "prefer"),
               PGCONNECT_TIMEOUT="5")
    return env


def restore(archive, url):
    common = ["pg_restore", "--no-owner", "--no-acl", "--exit-on-error",
              "--single-transaction", "--no-password", "--dbname", url.database]
    env = child_env(url)
    for options in (["--schema-only"],
                    ["--data-only", "--schema=public", "--table=alembic_version"]):
        subprocess.run([*common, *options, str(archive.resolve())], env=env,
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=300)
    subprocess.run(["psql", "-X", "-w", "-v", "ON_ERROR_STOP=1", "-f", str(SEED_SQL)],
                   env=env, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=120)


def bootstrap(env, archive):
    url = validate(env, archive)
    conn = connect_listener(url)
    try:
        with conn.cursor() as cur:
            # Cooperative guard against a second invocation of this tool.
            cur.execute("SELECT pg_try_advisory_lock(916202612060001)")
            if cur.fetchone() != (True,):
                raise RuntimeError("Concurrent staging bootstrap refused")
        empty_database(conn, url)
        restore(archive, url)
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.alembic_version') IS NOT NULL")
            if cur.fetchone() != (True,):
                raise RuntimeError("Schema restoration not confirmed")
        return {"schema_bootstrap_verified": True, "migration_complete": False,
                "customer_data_restored": False, "production_ready": False}
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    try:
        import json
        print(json.dumps(bootstrap(dict(os.environ), args.archive), sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_SCHEMA_BOOTSTRAP_REFUSED_OR_FAILED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
