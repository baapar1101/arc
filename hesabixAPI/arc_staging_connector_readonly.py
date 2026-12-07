"""Narrow staging connector rehearsal. Not the business API or Vercel entrypoint."""
import asyncio
import hashlib
import os
import re
from contextlib import asynccontextmanager
from hmac import compare_digest

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.settings import Settings
from app.core.api_startup_profile import http_only_staging, isolate_startup
from app.services.telephony.gateway_edge_preflight import (
    connect_listener, probe_release_identity,
)
from arc_staging_api_preflight import validate_config


def _scope(env, name):
    value = env.get(name, "")
    if not re.fullmatch(r"[1-9][0-9]{0,9}", value) or int(value) > 2**31-1:
        raise ValueError("Explicit synthetic connector scope required")
    return int(value)


def _reply(status, data):
    return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store"})


def verify_reader(connection, *, expected_role):
    """Check effective privileges in this database; not provider-account isolation."""
    with connection.cursor() as cur:
        cur.execute("""
            SELECT current_user, session_user, r.rolsuper, r.rolcreaterole,
                   r.rolcreatedb, r.rolreplication, r.rolbypassrls,
                   has_database_privilege(current_database(), 'CREATE'),
                   has_database_privilege(current_database(), 'TEMPORARY'),
                   EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member = r.oid)
            FROM pg_roles r WHERE r.rolname = current_user
        """)
        if cur.fetchone() != (expected_role, expected_role, False, False, False,
                              False, False, False, False, False):
            raise RuntimeError("Dedicated unprivileged connector role required")
        cur.execute("""
            SELECT EXISTS (
                SELECT 1 FROM pg_namespace n
                WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                  AND has_schema_privilege(n.oid, 'CREATE')
            ), EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                  AND CASE WHEN c.relkind IN ('r','p','v','m','f') THEN
                      (has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                       OR has_any_column_privilege(c.oid, 'INSERT,UPDATE,REFERENCES'))
                      ELSE FALSE END
            ), EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                  AND CASE WHEN c.relkind='S' THEN
                      has_sequence_privilege(c.oid, 'USAGE,UPDATE')
                      ELSE FALSE END
            )
        """)
        if cur.fetchone() != (False, False, False):
            raise RuntimeError("Connector role has unsafe effective privileges")


def _verify_reader_target(url):
    conn = connect_listener(url)
    try:
        verify_reader(conn, expected_role=url.username)
    finally:
        conn.close()


def _authorized(url, settings, business, pbx, token):
    """Direct verified TLS, read-only SQL and no command dispatch."""
    digest = hashlib.sha256(f"{settings.api_key_pepper.strip()}:{token}".encode()).hexdigest()
    conn = connect_listener(url)
    try:
        verify_reader(conn, expected_role=url.username)
        probe_release_identity(conn, expected_database=url.database)
        with conn.cursor() as cur:
            cur.execute("BEGIN READ ONLY")
            try:
                cur.execute("""
                    SELECT p.connector_token_hash
                    FROM public.telephony_pbx_connections p
                    JOIN public.businesses b ON b.id=p.business_id
                    WHERE p.id=%s AND p.business_id=%s AND p.is_active IS TRUE
                      AND b.deleted_at IS NULL
                """, (pbx, business))
                row = cur.fetchone()
                return bool(row and isinstance(row[0], str) and
                            re.fullmatch(r"[0-9a-f]{64}", row[0]) and
                            compare_digest(row[0], digest))
            finally:
                cur.execute("ROLLBACK")
    finally:
        conn.close()


def create_app(settings=None, env=None):
    env = dict(os.environ if env is None else env)
    if env.get("ARC_STAGING_CONNECTOR_READONLY") != "1" or env.get("HESABIX_ENV_FILE") != "/dev/null":
        raise ValueError("Explicit isolated connector rehearsal required")
    if settings is None:
        settings = Settings(_env_file=None)
    if not http_only_staging(settings, env):
        raise ValueError("HTTP-only staging profile required")
    url = validate_config(settings, env)
    business = _scope(env, "ARC_STAGING_BUSINESS_ID")
    pbx = _scope(env, "ARC_STAGING_PBX_ID")
    hybrid = env.get("ARC_HYBRID_REHEARSAL", "0")
    if hybrid not in ("0", "1"):
        raise ValueError("Invalid hybrid rehearsal flag")
    runtime_checks = hybrid == "1"
    runtime_lock = asyncio.Lock()

    async def revalidate(app):
        """Fresh read-only evidence per hybrid request, with a failure latch.

        Caller holds runtime_lock. No automatic recovery or periodic worker.
        Run the complete preflight in a thread because its PostgreSQL
        connection is synchronous. The existing client timeouts still apply.
        """
        if not app.state.ready:
            return False
        if not runtime_checks:
            return True
        try:
            confirmed = await asyncio.to_thread(
                lambda: asyncio.run(isolate_startup(settings, env, expected=True)))
            if confirmed is not True:
                raise RuntimeError("Dependency revalidation not confirmed")
            await asyncio.to_thread(_verify_reader_target, url)
        except asyncio.CancelledError:
            app.state.ready = False
            raise
        except Exception:
            app.state.ready = False
            return False
        return app.state.ready

    @asynccontextmanager
    async def lifespan(app):
        if not await isolate_startup(settings, env, expected=True):
            raise RuntimeError("Staging preflight not confirmed")
        await asyncio.to_thread(_verify_reader_target, url)
        app.state.ready = True
        try:
            yield
        finally:
            app.state.ready = False

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False, lifespan=lifespan)
    app.state.ready = False

    @app.get("/__arc/staging")
    async def health():
        ready = False
        if not runtime_lock.locked():
            async with runtime_lock:
                ready = await revalidate(app)
        return _reply(200 if ready else 503, {
            "mode": "staging-connector-readonly", "ready": ready,
            "business_api_enabled": False, "production_ready": False,
        })

    @app.get("/api/v1/telephony/connector/preflight")
    async def connector_preflight(request: Request):
        if not app.state.ready:
            return _reply(503, {"success": False})
        nonces = request.query_params.getlist("nonce")
        if (len(nonces) != 1 or len(request.query_params) != 1
                or not re.fullmatch(r"[0-9a-f]{32}", nonces[0])):
            return _reply(400, {"success": False})
        auth = request.headers.getlist("authorization")
        if (len(auth) != 1 or not re.fullmatch(r"Bearer [!-~]{1,512}", auth[0])
                or request.headers.getlist("x-hesabix-business-id") != [str(business)]
                or request.headers.getlist("x-hesabix-pbx-id") != [str(pbx)]):
            return _reply(401, {"success": False})
        if runtime_lock.locked():
            return _reply(503, {"success": False})
        async with runtime_lock:
            if not await revalidate(app):
                return _reply(503, {"success": False})
            try:
                authorized = await asyncio.to_thread(
                    _authorized, url, settings, business, pbx, auth[0][7:])
            except asyncio.CancelledError:
                if runtime_checks:
                    app.state.ready = False
                raise
            except Exception:
                # Do not disclose connection errors or credentials.
                if runtime_checks:
                    app.state.ready = False
                return _reply(503, {"success": False})
            if not authorized:
                return _reply(401, {"success": False})
            if not app.state.ready:
                return _reply(503, {"success": False})
        return _reply(200, {"success": True, "data": {
            "protocol": "arc-connector-preflight-v1", "nonce": nonces[0],
            "business_id": business, "pbx_id": pbx, "authorized": True,
        }})

    return app
