"""Explicit private TLS rehearsal launcher; not a production service entrypoint.

The trusted caller owns creation of the Redis client, direct LISTEN connection,
MediaHub and independently authenticated host resolver. No PBX credentials
are inferred from evidence; no process is spawned by importing this module.
"""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
import os
from pathlib import Path
import socket
import ssl
import sys

from app.services.telephony.gateway_ami_observer import AmiLifecycleObserver,run_dispatch_evidence
from app.services.telephony.gateway_private_app import build_private_multiplex_app


async def run_private_launcher(runtime, *, business_id, pbx_id, resolve_host,
                               connector_entry, connector_env, cert_file,key_file,
                               port, stop, on_ready=None, credential_registry=None,
                               unified_ca_file=None, allow_turnover=False,browser_origin=None):
    """Own one HTTPS/WSS server, one child and one inherited evidence socket.

    Return True only for explicit stop with confirmed cleanup. Any unexpected
    worker or child exit stops the whole rehearsal. Never auto-restart.
    on_ready reports the listening port, not authentication or media readiness.
    """
    import uvicorn

    entry,cert,key = map(Path,(connector_entry,cert_file,key_file))
    if (any(not p.is_absolute() or not p.is_file() for p in (entry,cert,key))
            or type(port) is not int or not 0<=port<=65535
            or not isinstance(connector_env,dict)
            or any(not isinstance(k,str) or not isinstance(v,str) for k,v in connector_env.items())
            or not isinstance(stop,asyncio.Event)
            or (credential_registry is None and not callable(resolve_host))
            or connector_env.get("ARC_MULTIPLEX_REHEARSAL","0")!="0"
            or "ARC_AMI_EVIDENCE_FD" in connector_env):
        raise ValueError("Explicit local launcher configuration required")
    if any(connector_env.get(k)!=str(v) for k,v in
           (("HESABIX_BUSINESS_ID",business_id),("HESABIX_PBX_ID",pbx_id))):
        raise ValueError("Connector scope mismatch")

    # Unified mode is explicitly scoped to the same hub, store and owner
    # loop. No arbitrary externally supplied authentication resolver.
    unified = credential_registry is not None
    if (type(allow_turnover) is not bool
            or "ARC_UNIFIED_TURNOVER" in connector_env
            or runtime._recycle_hosts!=allow_turnover
            or (allow_turnover and not unified)):
        raise ValueError("Turnover requires coordinated runtime and registry opt-in")
    if unified:
        from app.services.telephony.gateway_credential_registry import CredentialHostRegistry
        if (not isinstance(credential_registry,CredentialHostRegistry)
                or credential_registry.hub is not runtime.hub
                or credential_registry.store is not runtime.store
                or credential_registry.scope!=(business_id,pbx_id)
                or credential_registry._limit!=(64 if allow_turnover else 4)
                or runtime.client_router is None
                or runtime.client_router.scope!=(business_id,pbx_id)
                or resolve_host is not None):
            raise ValueError("Unified launcher requires exact credential registry and client scope")
        ca = Path(unified_ca_file or "")
        if (not ca.is_absolute() or not ca.is_file()
                or any(k in connector_env for k in ("ARC_UNIFIED_MULTIPLEX_URL",
                    "ARC_UNIFIED_MULTIPLEX_CA","ARC_UNIFIED_MULTIPLEX"))
                or connector_env.get("AUDIOSOCKET_HOST","127.0.0.1")!="127.0.0.1"
                or connector_env.get("MEDIA_TUNNEL_ENABLED","1")=="0"
                or connector_env.get("HESABIX_MEDIA_INSECURE_SSL")=="1"):
            raise ValueError("Unified launcher requires verified local configuration")
        ssl.create_default_context(cafile=str(ca))
        resolve_host = credential_registry.resolve
    elif unified_ca_file is not None:
        raise ValueError("Unexpected unified CA")
    # Validate cert/key before starting workers or spawning a child.
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(str(cert),str(key))

    class OwnedServer(uvicorn.Server):
        def install_signal_handlers(self):
            pass
        def capture_signals(self):
            return nullcontext()

    app = build_private_multiplex_app(runtime,credential_registry=credential_registry,
        browser_origin=browser_origin)
    observer = AmiLifecycleObserver(runtime,business_id=business_id,pbx_id=pbx_id,
        recycle=allow_turnover)
    listener = socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    local = child_socket = None
    server = server_task = relay_task = spawn_task = child = child_wait = stop_task = None
    clean = False
    async def cleanup():
        nonlocal child
        # Revoke first, before waiting for a cooperative child to exit.
        try:
            await runtime.close()
        finally:
            if server is not None:
                server.should_exit = True
            # Preserve the inherited descriptor until shielded spawn settles.
            # Closing it early risks FD reuse while the child is being created.
            if spawn_task is not None and child is None:
                result = await asyncio.gather(spawn_task,return_exceptions=True)
                if not isinstance(result[0],BaseException):
                    child = result[0]
            if child_socket is not None:
                child_socket.close()
            if child is not None and child.returncode is None:
                try:
                    child.terminate()
                except ProcessLookupError:
                    pass
                try:
                    await asyncio.wait_for(child.wait(),3)
                except asyncio.TimeoutError:
                    try:
                        child.kill()
                    except ProcessLookupError:
                        pass
                    await child.wait()
            for task in (relay_task,child_wait,stop_task):
                if task is not None and not task.done():
                    task.cancel()
            await asyncio.gather(*(t for t in (relay_task,child_wait,stop_task) if t is not None),
                                 return_exceptions=True)
            if local is not None:
                local.close()
            if server_task is not None:
                try:
                    await asyncio.wait_for(asyncio.shield(server_task),5)
                except asyncio.TimeoutError:
                    server_task.cancel()
                    await asyncio.gather(server_task,return_exceptions=True)
                    raise RuntimeError("Private TLS shutdown not confirmed")
                finally:
                    listener.close()
            else:
                listener.close()

    try:
        listener.bind(("127.0.0.1",port))
        listener.listen(16)
        bound_port = listener.getsockname()[1]
        server = OwnedServer(uvicorn.Config(app,host="127.0.0.1",port=bound_port,
            ssl_certfile=str(cert),ssl_keyfile=str(key),lifespan="on",proxy_headers=False,
            access_log=False,log_level="error",ws="websockets",ws_max_size=4132,
            ws_max_queue=8,ws_per_message_deflate=False,timeout_graceful_shutdown=2))
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        async with asyncio.timeout(5):
            while not server.started:
                if server_task.done() or stop.is_set():
                    return False
                await asyncio.sleep(0.01)
        if not runtime.ready:
            return False
        local,child_socket = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        relay_task = asyncio.create_task(run_dispatch_evidence(observer,local,resolve_host,
            begin_join=credential_registry.begin_evidence_join if unified else None))
        env = dict(connector_env,ARC_BRIDGE_JOURNAL_ENABLED="1",
                   ARC_MULTIPLEX_REHEARSAL="0",ARC_AMI_EVIDENCE_FD=str(child_socket.fileno()))
        if unified:
            env.update(ARC_UNIFIED_MULTIPLEX="1",ARC_UNIFIED_MULTIPLEX_CA=str(ca),
                ARC_UNIFIED_TURNOVER="1" if allow_turnover else "0",
                ARC_UNIFIED_MULTIPLEX_URL="wss://127.0.0.1:%d/media/multiplex"%bound_port,
                HESABIX_MEDIA_WS_URL="wss://127.0.0.1:%d/ws/telephony/connector/media"%bound_port,
                HESABIX_MEDIA_CA_FILE=str(ca))
        # Explicit child environment; never inherit the parent's DB/Redis secrets.
        spawn_task = asyncio.create_task(asyncio.create_subprocess_exec(
            sys.executable,str(entry),env=env,cwd=str(entry.parent),
            pass_fds=(child_socket.fileno(),),stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL))
        child = await asyncio.shield(spawn_task)
        child_socket.close()
        child_wait = asyncio.create_task(child.wait())
        stop_task = asyncio.create_task(stop.wait())
        if on_ready is not None:
            on_ready(bound_port)
        while runtime.ready:
            done,_ = await asyncio.wait({server_task,relay_task,child_wait,stop_task},timeout=0.05,
                                         return_when=asyncio.FIRST_COMPLETED)
            if done:
                clean = (done=={stop_task} and runtime.ready and not relay_task.done()
                         and child.returncode is None and not server_task.done())
                break
    finally:
        cleanup_task = asyncio.create_task(cleanup())
        try:
            await asyncio.shield(cleanup_task)
        except asyncio.CancelledError:
            await cleanup_task
            raise
    return clean and runtime.health()["cleanup_errors"]==0
