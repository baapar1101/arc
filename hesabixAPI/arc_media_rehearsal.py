"""Private, synthetic-only media runtime bootstrap. Linux loopback deployment.

No business schema, production PBX, real credentials, or automatic migrations.
A separate disposable PostgreSQL database and dedicated Redis primary must
already exist. The only database record consumed is a synthetic Boolean gate.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, closing
import hmac
import os
from pathlib import Path
import re
from types import SimpleNamespace
from urllib.parse import urlsplit, unquote
import uuid

import psycopg2
from pydantic import SecretStr
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route, WebSocketRoute

from app.core.managed_redis import managed_media_redis_client, managed_media_redis_endpoint
from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import BridgeGrantStore
from app.services.telephony.gateway_lifecycle import BridgeLifecycleCoordinator, BridgeObservation
from app.services.telephony.gateway_runtime import IntegratedMediaRuntime
from app.services.telephony.gateway_supervisor import GatewaySupervisor


def _read_config(env):
    if env.get("ARC_MEDIA_REHEARSAL_ENABLED") != "1":
        raise ValueError("Synthetic media rehearsal is disabled")
    try:
        url = urlsplit(env["ARC_MEDIA_REHEARSAL_DATABASE_URL"])
        if (url.scheme != "postgresql" or url.hostname != "127.0.0.1"
                or url.path != "/arc_media_rehearsal" or not url.username or not url.password
                or url.query or url.fragment):
            raise ValueError
        db_ca = env["ARC_MEDIA_REHEARSAL_DB_CA"]
        redis_ca = env["ARC_REDIS_SSL_ROOT_CERT"]
        if not Path(db_ca).is_file() or not Path(redis_ca).is_file():
            raise ValueError
        with open(env["ARC_MEDIA_REHEARSAL_ACCESS_TOKEN_FILE"], "rb") as token_file:
            token = token_file.read(128).strip()
        if not re.fullmatch(rb"[0-9a-f]{64}", token):
            raise ValueError
        settings = SimpleNamespace(
            arc_cache_redis_url=SecretStr(env["ARC_CACHE_REDIS_URL"]),
            arc_queue_redis_url=SecretStr(env["ARC_QUEUE_REDIS_URL"]),
            arc_media_redis_url=SecretStr(env["ARC_MEDIA_REDIS_URL"]),
            arc_redis_ssl_root_cert=redis_ca,
        )
        if managed_media_redis_endpoint(settings)[:2] != ("127.0.0.1", 16381):
            raise ValueError
        # The existing managed Redis parser also checks distinct endpoints.
        # The cache and queue URLs are configuration placeholders, never used.
        from app.core.managed_redis import managed_redis_endpoints
        if [item[:2] for item in managed_redis_endpoints(settings)] != [
                ("127.0.0.1", 16379), ("127.0.0.1", 16380)]:
            raise ValueError
        kwargs = dict(host="127.0.0.1", port=url.port or 5432,
                      dbname="arc_media_rehearsal", user=unquote(url.username),
                      password=unquote(url.password), sslmode="verify-full",
                      sslrootcert=db_ca, connect_timeout=3,
                      options="-c default_transaction_read_only=on -c statement_timeout=750 -c lock_timeout=250")
        return kwargs, settings, token
    except Exception:
        raise ValueError("Invalid isolated media rehearsal configuration") from None


def _connect(kwargs):
    connection = psycopg2.connect(**kwargs)
    try:
        connection.autocommit = True
        if not connection.info.ssl_in_use:
            raise ValueError("TLS required")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone() != ("arc_media_rehearsal",):
                raise ValueError("Unexpected database")
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone() != ("on",):
                raise ValueError("Read-only connection required")
        return connection
    except BaseException:
        connection.close()
        raise


class _SyntheticHub:
    callback = None

    def attach_authorization_wakeup(self, callback):
        if self.callback is not None:
            raise ValueError("Already attached")
        self.callback = callback

    def detach_authorization_wakeup(self, callback):
        if self.callback is callback:
            self.callback = None


class _SyntheticHost:
    def __init__(self, hub, store, kwargs):
        self.hub = hub
        self.kwargs = kwargs
        self.observation = BridgeObservation(uuid.uuid4().int % (2**30)+1, 1,
            str(uuid.uuid4()), 1, 1, str(uuid.uuid4()), str(uuid.uuid4()))
        self.pending = None
        self.closed = False
        self.coordinator = BridgeLifecycleCoordinator(store, self.validate, capacity=1)

    def check(self):
        with closing(_connect(self.kwargs)) as connection, connection.cursor() as cursor:
            cursor.execute("SELECT enabled FROM public.arc_media_rehearsal_gate WHERE id=1")
            return cursor.fetchone() == (True,)

    async def validate(self, observation, fence):
        if self.closed or observation != self.observation:
            return False
        if self.pending is not None and not self.pending.done():
            return False
        self.pending = asyncio.create_task(asyncio.to_thread(self.check))
        self.pending.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
        return await asyncio.shield(self.pending) is True and not self.closed

    async def activate(self):
        return await self.coordinator.activate(self.observation)

    async def close(self):
        self.closed = True
        await self.coordinator.close()


def create_app(env=None):
    """Uvicorn factory. All configuration is validated before connecting."""
    kwargs, settings, token = _read_config(os.environ if env is None else env)
    state = SimpleNamespace(runtime=None, host=None, issued=set(), lock=asyncio.Lock())

    @asynccontextmanager
    async def lifespan(app):
        redis = managed_media_redis_client(settings)
        listener = None
        try:
            # This synchronous setup is bounded by the driver connect timeout.
            listener = _connect(kwargs)
            grants = BridgeGrantStore(redis)
            hub = _SyntheticHub()
            host = _SyntheticHost(hub,grants,kwargs)
            runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
                store=grants,hub=hub,hosts=[host],listener_connection=listener)
            state.host, state.runtime = host, runtime
            await runtime.start()
            yield
        finally:
            try:
                if state.runtime is not None:
                    await state.runtime.close()
                elif listener is not None:
                    listener.close()
            finally:
                await redis.aclose()

    def response(data, status):
        return JSONResponse(data,status_code=status,headers={"Cache-Control":"no-store"})

    def local(connection):
        return connection.client is not None and connection.client.host == "127.0.0.1"

    async def health(request):
        if not local(request):
            return response({"error":"denied"},403)
        runtime = state.runtime
        result = runtime.health() if runtime else {"ready":False,"production_ready":False}
        return response(result,200 if result["ready"] else 503)

    async def issue(request):
        if not local(request):
            return response({"error":"denied"},403)
        # This is a loopback-only synthetic operator endpoint, not ARC auth.
        # Never use query parameters, request bodies or logs for credentials.
        try:
            supplied = request.headers.get("authorization","").encode("ascii")
        except UnicodeError:
            supplied = b""
        if not hmac.compare_digest(supplied,b"Bearer "+token):
            return response({"error":"denied"},403)
        role = request.path_params["role"]
        if role not in ("client","tunnel"):
            return response({"error":"denied"},403)
        async with state.lock:
            runtime = state.runtime
            handle = runtime.handle_for(state.host) if runtime else None
            if handle is None:
                return response({"error":"unavailable"},503)
            if role in state.issued:
                return response({"error":"already_issued"},409)
            # Only one ticket per role per synthetic process, even on ambiguity.
            state.issued.add(role)
            async def authorize(fence):
                return role
            ticket = await runtime.issue(handle,authorize=authorize)
            if ticket is None:
                return response({"error":"unavailable"},503)
            return response({"ticket":ticket},200)

    async def media(websocket):
        if not local(websocket):
            await websocket.close(code=1008)
            return
        if state.runtime is None:
            await websocket.close(code=1013)
            return
        await state.runtime.serve(websocket)

    return Starlette(lifespan=lifespan,routes=[
        Route("/healthz",health,methods=["GET"]),
        Route("/ticket/{role}",issue,methods=["POST"]),
        WebSocketRoute("/media/rehearsal",media),
    ])
