"""Provision only a fresh dedicated connector reader on a reviewed staging database."""
import json
import os
import re
import sys

from psycopg2 import sql
from app.core.managed_database import managed_postgres_url
from app.services.telephony.gateway_edge_preflight import connect_listener, probe_release_identity
from arc_staging_connector_readonly import verify_reader

ROLE = "arc_connector_reader"
TABLES = ("alembic_version", "businesses", "telephony_pbx_connections")


def validate(env):
    if (env.get("ARC_STAGING_PROVISION_READER") != "1"
            or env.get("HESABIX_ENV_FILE") != "/dev/null"
            or env.get("VERCEL_ENV") is not None
            or env.get("ARC_DATABASE_URL")
            or not env.get("ARC_MIGRATION_DATABASE_URL")
            or not env.get("ARC_STAGING_READER_DATABASE_URL")):
        raise ValueError("Explicit isolated reader provisioning required")
    ca = env.get("ARC_DB_SSL_ROOT_CERT", "/etc/ssl/certs/ca-certificates.crt")
    owner = managed_postgres_url(env["ARC_MIGRATION_DATABASE_URL"], root_cert=ca)
    reader = managed_postgres_url(env["ARC_STAGING_READER_DATABASE_URL"], root_cert=ca)
    def target(url):
        return url.host, url.database, str(url.port if url.port is not None else 5432)
    if (target(owner) != (env.get("ARC_STAGING_EXPECTED_DB_HOST"),
                          env.get("ARC_STAGING_EXPECTED_DB_NAME"),
                          env.get("ARC_STAGING_EXPECTED_DB_PORT"))
            or owner.port == 0 or target(owner) != target(reader)
            or owner.username == reader.username or reader.username != ROLE
            or owner.password == reader.password
            or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", reader.password or "")):
        raise ValueError("Dedicated target, reader role and fresh strong password required")
    return owner, reader


def provision(env):
    owner, reader = validate(env)
    conn = connect_listener(owner)
    try:
        probe_release_identity(conn, expected_database=owner.database)
        with conn.cursor() as cur:
            cur.execute("BEGIN")
            try:
                cur.execute("SELECT pg_try_advisory_xact_lock(916202612060001)")
                if cur.fetchone() != (True,):
                    raise RuntimeError("Concurrent provisioning refused")
                cur.execute("""SELECT current_database(),current_user,
                    pg_get_userbyid(datdba),pg_is_in_recovery()
                    FROM pg_database WHERE datname=current_database()""")
                if cur.fetchone() != (owner.database, owner.username, owner.username, False):
                    raise RuntimeError("Dedicated primary database owner required")
                cur.execute("SELECT EXISTS (SELECT 1 FROM public.businesses)")
                if cur.fetchone() != (False,):
                    raise RuntimeError("Nonempty business table refused")
                cur.execute("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname=%s)", (ROLE,))
                if cur.fetchone() != (False,):
                    raise RuntimeError("Existing reader role refused")
                role, db = sql.Identifier(ROLE), sql.Identifier(owner.database)
                cur.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %s").format(role), (reader.password,))
                cur.execute(sql.SQL("REVOKE CONNECT,TEMPORARY ON DATABASE {} FROM PUBLIC").format(db))
                cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(db, role))
                cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
                cur.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(
                    sql.SQL(",").join(sql.Identifier("public", name) for name in TABLES), role))
                cur.execute("COMMIT")
            except BaseException:
                cur.execute("ROLLBACK")
                raise
        # Verify the actual fresh login; a failed post-commit probe is an
        # operator repair condition, not permission to retry role creation.
        check = connect_listener(reader)
        try:
            verify_reader(check, expected_role=ROLE)
            probe_release_identity(check, expected_database=reader.database)
            with check.cursor() as cur:
                for name in TABLES:
                    cur.execute(sql.SQL("SELECT 1 FROM {} LIMIT 0").format(sql.Identifier("public", name)))
        finally:
            check.close()
        return {"reader_provisioned": True, "reader_login_verified": True,
                "migration_revision_verified": True, "production_ready": False}
    finally:
        conn.close()


def main():
    try:
        print(json.dumps(provision(dict(os.environ)), sort_keys=True))
        return 0
    except Exception:
        print("ARC_STAGING_READER_PROVISION_REFUSED_OR_FAILED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
