"""Explicit, Linux-only single-scope staging Media Edge entrypoint.

Never starts on import, migrates a database, or silently falls back to legacy
media. Deploy separately from Vercel. Explicit turnover opt-in allows a
bounded 64-identity rehearsal; not a production service or restart target.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass,field
import http.client
import json
import os
from pathlib import Path
import signal
import ssl
import sys
from urllib.parse import urlsplit


@dataclass(frozen=True)
class EdgeConfig:
    business_id: int
    pbx_id: int
    port: int
    connector_entry: Path
    cert: Path
    key: Path
    ca: Path
    child_env: dict = field(repr=False)
    turnover: bool = False
    browser_origin: str | None = None
    expected_db_host: str = ""
    expected_db_name: str = ""
    expected_cache_target: str = ""
    expected_queue_target: str = ""
    expected_media_target: str = ""


def load_config(env):
    def required(name):
        value = env.get(name,"")
        if not isinstance(value,str) or not value or value!=value.strip() or any(ord(c)<32 or ord(c)==127 for c in value):
            raise ValueError("Missing or invalid "+name)
        return value

    def number(name,maximum):
        raw = required(name)
        if not raw.isascii() or not raw.isdecimal() or not 1<=int(raw)<=maximum:
            raise ValueError("Invalid "+name)
        return int(raw)

    def path(name,*,directory=False):
        p = Path(required(name))
        if not p.is_absolute() or not (p.is_dir() if directory else p.is_file()):
            raise ValueError("Invalid path for "+name)
        if directory:
            if p.stat().st_mode & 0o077 or not os.access(p,os.W_OK|os.X_OK):
                raise ValueError("Private writable journal directory required")
        elif not os.access(p,os.R_OK):
            raise ValueError("Unreadable "+name)
        return p

    if (sys.platform!="linux" or env.get("ARC_EDGE_STAGING_ENABLE")!="1"
            or env.get("HESABIX_PROCESS_ROLE")!="media_edge"
            or env.get("HESABIX_ENV_FILE")!="/dev/null"):
        raise ValueError("Explicit Linux staging role and disabled dotenv required")
    turnover = env.get("ARC_EDGE_TURNOVER_ENABLE","0")
    if turnover not in ("0","1"):
        raise ValueError("Invalid explicit turnover setting")
    business_id = number("HESABIX_BUSINESS_ID",2**31-1)
    pbx_id = number("HESABIX_PBX_ID",2**31-1)
    port = number("ARC_EDGE_PORT",65535)
    audio_port = number("AUDIOSOCKET_PORT",65535)
    ami_port = number("AMI_PORT",65535)
    if len({port,audio_port,ami_port})!=3 or env.get("AMI_HOST")!="127.0.0.1" or env.get("AUDIOSOCKET_HOST")!="127.0.0.1":
        raise ValueError("Distinct loopback listener ports required")
    # Explicitly require managed stores; settings must never fall back to
    # the legacy local DB/Redis environment. No migration credential is read.
    for name in ("ARC_DATABASE_URL","ARC_CACHE_REDIS_URL","ARC_QUEUE_REDIS_URL",
                 "ARC_MEDIA_REDIS_URL","API_KEY_PEPPER"):
        required(name)
    path("ARC_DB_SSL_ROOT_CERT")
    path("ARC_REDIS_SSL_ROOT_CERT")
    cert,key,ca = (path(n) for n in ("ARC_EDGE_CERT_FILE","ARC_EDGE_KEY_FILE","ARC_EDGE_CA_FILE"))
    if key.stat().st_mode & 0o077:
        raise ValueError("TLS private key must not be group/world accessible")
    entry = path("ARC_EDGE_CONNECTOR_ENTRY")
    state = path("HESABIX_COMMAND_STATE_DIR",directory=True)
    origin = required("HESABIX_API_URL")
    try:
        url = urlsplit(origin)
        valid = (url.scheme=="https" and bool(url.hostname) and url.username is None
            and url.password is None and url.path in ("","/") and not url.query and not url.fragment)
        if url.port is not None and not 1<=url.port<=65535:
            valid = False
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("HTTPS business API origin required")
    # Explicit allowlist. No parent database credentials, API key pepper,
    # proxy configuration or migration secrets reach the child.
    child = {n:required(n) for n in ("HESABIX_CONNECTOR_TOKEN","AMI_USER","AMI_SECRET")}
    child.update(HESABIX_API_URL=origin.rstrip("/"),HESABIX_BUSINESS_ID=str(business_id),
        HESABIX_PBX_ID=str(pbx_id),AMI_HOST="127.0.0.1",AMI_PORT=str(ami_port),
        AUDIOSOCKET_HOST="127.0.0.1",AUDIOSOCKET_PORT=str(audio_port),
        HESABIX_COMMAND_STATE_DIR=str(state),HESABIX_PBX_ENV="/dev/null",
        MEDIA_TUNNEL_ENABLED="1",HESABIX_MEDIA_INSECURE_SSL="0",
        PYTHONUNBUFFERED="1",PYTHONDONTWRITEBYTECODE="1")
    from app.services.telephony.gateway_browser_origin import validate_browser_origin
    browser_origin=validate_browser_origin(env.get("ARC_EDGE_BROWSER_ORIGIN") or None)
    expected_host=required("ARC_EDGE_EXPECTED_DB_HOST")
    expected_name=required("ARC_EDGE_EXPECTED_DB_NAME")
    return EdgeConfig(business_id,pbx_id,port,entry,cert,key,ca,child,turnover=="1",
        browser_origin,expected_host,expected_name,
        required("ARC_EDGE_EXPECTED_CACHE_TARGET"),
        required("ARC_EDGE_EXPECTED_QUEUE_TARGET"),
        required("ARC_EDGE_EXPECTED_MEDIA_TARGET"))


def validate(config):
    from app.core.settings import get_settings
    from app.core.managed_database import managed_postgres_url
    from app.core.managed_redis import verify_staging_redis_targets
    settings = get_settings()
    if settings.arc_database_url is None or settings.sqlalchemy_echo or not 1<=settings.db_pool_timeout<=2:
        raise ValueError("Managed database and bounded quiet pool required")
    url = managed_postgres_url(settings.arc_database_url.get_secret_value(),root_cert=settings.arc_db_ssl_root_cert)
    if url.host!=config.expected_db_host or url.database!=config.expected_db_name:
        raise ValueError("Managed database does not match approved staging target")
    verify_staging_redis_targets(settings,expected_cache=config.expected_cache_target,
        expected_queue=config.expected_queue_target,expected_media=config.expected_media_target)
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(str(config.cert),str(config.key))
    ssl.create_default_context(cafile=str(config.ca))
    ssl.create_default_context(cafile=settings.arc_db_ssl_root_cert)
    ssl.create_default_context(cafile=settings.arc_redis_ssl_root_cert)
    return settings,url


async def serve(config,settings,url):
    from adapters.db.session import SessionLocal,engine
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_edge_preflight import connect_listener,probe_postgres,probe_redis_isolation,probe_release_identity
    from app.core.managed_redis import managed_media_redis_client
    from app.services.telephony.distributed_gateway import MediaGateway
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_supervisor import GatewaySupervisor
    from app.services.telephony.gateway_runtime import IntegratedMediaRuntime
    from app.services.telephony.gateway_credential_registry import CredentialHostRegistry
    from app.services.telephony.gateway_private_launcher import run_private_launcher
    from app.services.telephony.media_hub import media_hub

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM,signal.SIGINT):
        loop.add_signal_handler(sig,stop.set)
    redis = listener = runtime = registry = None
    try:
        redis = managed_media_redis_client(settings)
        await probe_redis_isolation(settings,redis)
        listener = connect_listener(url)
        probe_release_identity(listener,expected_database=config.expected_db_name)
        probe_postgres(listener,business_id=config.business_id,pbx_id=config.pbx_id,
            token_digest=hash_api_key(config.child_env["HESABIX_CONNECTOR_TOKEN"]))
        if stop.is_set():
            return False
        store = TunnelSessionStore(redis)
        scope = (config.business_id,config.pbx_id)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=media_hub,hosts=[],listener_connection=listener,
            allow_empty=True,distributed_client_scope=scope,recycle_hosts=config.turnover)
        registry = CredentialHostRegistry(hub=media_hub,store=store,
            session_factory=SessionLocal,business_id=scope[0],pbx_id=scope[1],recycle=config.turnover)
        return await run_private_launcher(runtime,business_id=scope[0],pbx_id=scope[1],
            resolve_host=None,connector_entry=str(config.connector_entry),connector_env=config.child_env,
            cert_file=str(config.cert),key_file=str(config.key),port=config.port,
            stop=stop,credential_registry=registry,unified_ca_file=str(config.ca),
            allow_turnover=config.turnover,browser_origin=config.browser_origin,
            on_ready=lambda _:print("ARC_EDGE_PRIVATE_LISTENER_STARTED",flush=True))
    finally:
        try:
            if runtime is not None:
                await runtime.close()
            if registry is not None:
                registry.close()
        finally:
            if listener is not None and not listener.closed:
                listener.close()
            if redis is not None:
                await redis.aclose()
            engine.dispose()
            for sig in (signal.SIGTERM,signal.SIGINT):
                loop.remove_signal_handler(sig)


async def preflight(config,settings,url):
    from app.core.security import hash_api_key
    from app.core.managed_redis import managed_media_redis_client
    from app.services.telephony.gateway_edge_preflight import connect_listener,probe_postgres,probe_redis_isolation,probe_local,probe_business_api,probe_release_identity
    local=probe_local(config)
    listener=connect_listener(url)
    try:
        revision=probe_release_identity(listener,expected_database=config.expected_db_name)
        postgres=probe_postgres(listener,business_id=config.business_id,pbx_id=config.pbx_id,
            token_digest=hash_api_key(config.child_env["HESABIX_CONNECTOR_TOKEN"]))
    finally:
        listener.close()
    client=managed_media_redis_client(settings)
    try:
        redis_roles=await probe_redis_isolation(settings,client)
    finally:
        await client.aclose()
    api=probe_business_api(config)
    return {"status":"preflight_passed","local":local,"postgresql":postgres,
            "redis_roles":redis_roles,"business_api":api,"release_identity":revision,
            "redis_targets_verified":True,"journal_review_required":True,
            "production_ready":False}


def healthcheck(config):
    """Direct loopback HTTPS, hostname verification; no proxies or redirects."""
    conn = http.client.HTTPSConnection("127.0.0.1",config.port,timeout=2,
        context=ssl.create_default_context(cafile=str(config.ca)))
    try:
        conn.request("GET","/healthz")
        reply = conn.getresponse()
        data = json.loads(reply.read(2049))
        return (reply.status==200 and data.get("ready") is True
            and data.get("connector_authenticated") is True
            and data.get("production_ready") is False)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="ARC private staging edge")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-config",action="store_true")
    mode.add_argument("--healthcheck",action="store_true")
    mode.add_argument("--preflight",action="store_true")
    args = parser.parse_args()
    try:
        config = load_config(os.environ)
        if args.healthcheck:
            return 0 if healthcheck(config) else 1
        settings,url = validate(config)
        if args.check_config:
            print("ARC_EDGE_CONFIG_VALID (no connections opened)",flush=True)
            return 0
        if args.preflight:
            print(json.dumps(asyncio.run(preflight(config,settings,url)),sort_keys=True),flush=True)
            return 0
        return 0 if asyncio.run(serve(config,settings,url)) else 1
    except Exception as exc:
        # Never echo DSN, token, path contents, TLS exception or raw DB error.
        print("ARC_EDGE_REFUSED: "+type(exc).__name__,file=sys.stderr,flush=True)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
