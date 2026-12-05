"""Read-only, explicit staging dependency probes; never a migration or PBX call.

No secrets, DSNs, raw exception messages, Redis keys, or customer rows in
results. A successful report is point-in-time and is not production readiness.
"""
import asyncio
from hmac import compare_digest
import http.client
import json
import re
import secrets
import socket
import ssl
import time
from urllib.parse import urlsplit

from app.services.telephony.gateway_revocation_events import CHANNEL,WATCHED


def connect_listener(url):
    import psycopg2
    from sqlalchemy.dialects.postgresql.psycopg2 import PGDialect_psycopg2
    args,kwargs=PGDialect_psycopg2().create_connect_args(url)
    kwargs.update(connect_timeout=3,options="-c statement_timeout=2000 -c lock_timeout=500",
                  keepalives=1,keepalives_idle=15,keepalives_interval=5,keepalives_count=3)
    connection=psycopg2.connect(*args,**kwargs)
    try:
        connection.autocommit=True
        if not connection.info.ssl_in_use:
            raise RuntimeError("Verified TLS PostgreSQL required")
        return connection
    except BaseException:
        connection.close()
        raise


# Exact reviewed migration head for this image. CI checks it against Alembic.
EXPECTED_EDGE_REVISION = "20261201_000001_ai_skills_repair"


def probe_release_identity(connection,*,expected_database):
    """Read-only exact revision and database identity gate; no migrations."""
    if (connection.closed or not connection.autocommit or not connection.info.ssl_in_use
            or not isinstance(expected_database,str) or not expected_database):
        raise ValueError("Explicit TLS database identity required")
    with connection.cursor() as cur:
        cur.execute("BEGIN READ ONLY")
        try:
            cur.execute("SELECT current_database()")
            if cur.fetchone()!=(expected_database,):
                raise RuntimeError("Database identity mismatch")
            cur.execute("SELECT version_num FROM public.alembic_version")
            if cur.fetchall()!=[(EXPECTED_EDGE_REVISION,)]:
                raise RuntimeError("Database revision mismatch")
        finally:
            cur.execute("ROLLBACK")
    return {"database_identity_verified":True,"migration_revision_verified":True,
            "revision":EXPECTED_EDGE_REVISION}


def probe_postgres(connection,*,business_id,pbx_id,token_digest):
    """Use a fresh dedicated autocommit connection, not an active listener.

    Check required authorization columns, active scoped PBX/credential,
    visible nondeleted business and direct LISTEN continuity. No NOTIFY,
    row locks, DDL, updates or persistent trigger installation.
    """
    from psycopg2 import sql
    if (connection.closed or not connection.autocommit or not connection.info.ssl_in_use
            or type(business_id) is not int or business_id<1
            or type(pbx_id) is not int or pbx_id<1
            or not isinstance(token_digest,str) or not token_digest.isascii()
            or len(token_digest)!=64):
        raise ValueError("Invalid PostgreSQL preflight scope")
    with connection.cursor() as cur:
        cur.execute("SELECT pg_backend_pid(),pg_is_in_recovery()")
        pid,recovery=cur.fetchone()
        if recovery:
            raise RuntimeError("Direct primary PostgreSQL required")
        cur.execute("BEGIN READ ONLY")
        try:
            for table,columns in WATCHED.items():
                cur.execute(sql.SQL("SELECT {} FROM {} LIMIT 0").format(
                    sql.SQL(",").join(map(sql.Identifier,columns)),sql.Identifier(table)))
            cur.execute("""SELECT p.connector_token_hash
                FROM telephony_pbx_connections p
                JOIN businesses b ON b.id=p.business_id
                WHERE p.id=%s AND p.business_id=%s AND p.is_active IS TRUE
                  AND b.deleted_at IS NULL""",(pbx_id,business_id))
            row=cur.fetchone()
            if (not row or not isinstance(row[0],str) or not row[0].isascii()
                    or not compare_digest(row[0],token_digest)):
                raise RuntimeError("Scoped connector credential not authorized")
            # Report installed notification trigger names, not their function
            # integrity. Periodic revalidation remains mandatory regardless.
            cur.execute("""SELECT count(*) FROM pg_trigger t
                JOIN pg_class c ON c.oid=t.tgrelid
                WHERE c.oid=ANY(ARRAY(SELECT to_regclass(n) FROM unnest(%s::text[]) AS n))
                  AND NOT t.tgisinternal AND t.tgenabled IN ('O','A')
                  AND t.tgname IN ('arc_media_notify_update','arc_media_notify_delete','arc_media_notify_insert')""",
                (list(WATCHED),))
            triggers=cur.fetchone()[0]
        finally:
            cur.execute("ROLLBACK")
        cur.execute("SELECT pg_listening_channels()")
        if cur.fetchall():
            raise RuntimeError("Fresh PostgreSQL listener required")
        cur.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))
        try:
            cur.execute("SELECT pg_backend_pid(),ARRAY(SELECT pg_listening_channels())")
            checked,channels=cur.fetchone()
            if checked!=pid or CHANNEL not in channels:
                raise RuntimeError("PostgreSQL LISTEN continuity not verified")
        finally:
            cur.execute(sql.SQL("UNLISTEN {}").format(sql.Identifier(CHANNEL)))
    return {"tls":True,"primary":True,"authorization_columns":True,
            "connector_scope_verified":True,"listen_verified":True,
            "notification_trigger_name_count":triggers}


async def probe_media_redis(client):
    """Read-only Redis checks, no CONFIG SET, test keys, locks or FLUSH."""
    if await client.ping() is not True:
        raise RuntimeError("Media Redis unavailable")
    memory=await client.info("memory")
    replication=await client.info("replication")
    if memory.get("maxmemory_policy")!="noeviction" or replication.get("role")!="master":
        raise RuntimeError("Dedicated noeviction primary Redis required")
    return {"ping":True,"primary":True,"noeviction":True}


def _redis_identity(server):
    identity = server.get("run_id")
    if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{40}", identity):
        raise RuntimeError("Redis runtime identity unavailable")
    return identity


def _probe_sync_redis_role(settings, *, queue):
    from app.core.managed_redis import managed_redis_client
    client = managed_redis_client(settings, queue=queue)
    try:
        if client.ping() is not True or client.info("replication").get("role") != "master":
            raise RuntimeError("Redis primary unavailable")
        if queue and client.info("memory").get("maxmemory_policy") != "noeviction":
            raise RuntimeError("Dedicated noeviction queue Redis required")
        return _redis_identity(client.info("server"))
    finally:
        client.close()


async def probe_redis_isolation(settings, media_client):
    """Verify point-in-time identities and policy, never expose run IDs.

    Uses verified TLS clients only; no test keys, writes or CONFIG changes.
    Providers that do not expose INFO or a standard Redis run_id are
    unqualified until their isolation can be verified by a reviewed adapter.
    Distinct runtime IDs do not prove long-term physical or account isolation.
    """
    # The sync clients have explicit connect/read timeouts. Run them off
    # the event loop and close each client even on an error.
    cache_id = await asyncio.to_thread(_probe_sync_redis_role, settings, queue=False)
    queue_id = await asyncio.to_thread(_probe_sync_redis_role, settings, queue=True)
    await probe_media_redis(media_client)
    media_id = _redis_identity(await media_client.info("server"))
    if len({cache_id, queue_id, media_id}) != 3:
        raise RuntimeError("Redis roles resolve to a shared runtime")
    return {"cache_primary": True, "queue_primary": True,
            "queue_noeviction": True, "media_primary": True,
            "media_noeviction": True, "distinct_runtime_identities": True}


def probe_local(config):
    """Check loopback listener availability and verified certificate locally.

    Memory BIO TLS handshake proves server key/cert, configured CA and IP
    hostname verification without opening an external listener.
    Port checks are advisory: actual bind is repeated at launch.
    """
    server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.minimum_version=ssl.TLSVersion.TLSv1_2
    server.load_cert_chain(str(config.cert),str(config.key))
    client=ssl.create_default_context(cafile=str(config.ca))
    client.minimum_version=ssl.TLSVersion.TLSv1_2
    # Verify the loopback IP for the child Connector and the separate DNS
    # identity used by Nginx when browser ingress is explicitly configured.
    hostnames=["127.0.0.1"]
    if getattr(config,"browser_origin",None) is not None:
        hostnames.append("arc-edge.internal")
    for hostname in hostnames:
        ci,co,si,so=(ssl.MemoryBIO() for _ in range(4))
        c=client.wrap_bio(ci,co,server_hostname=hostname)
        s=server.wrap_bio(si,so,server_side=True)
        done=[False,False]
        for _ in range(32):
            for i,peer in enumerate((c,s)):
                if not done[i]:
                    try:
                        peer.do_handshake()
                        done[i]=True
                    except (ssl.SSLWantReadError,ssl.SSLWantWriteError):
                        pass
            if co.pending:
                si.write(co.read())
            if so.pending:
                ci.write(so.read())
            if all(done):
                break
        if not all(done):
            raise RuntimeError("Local TLS verification failed")
    ports=(config.port,int(config.child_env["AUDIOSOCKET_PORT"]))
    probes=[]
    try:
        for port in ports:
            sock=socket.socket()
            probes.append(sock)
            sock.bind(("127.0.0.1",port))
    finally:
        for sock in probes:
            sock.close()
    ami=probe_ami(config.child_env)
    return {"tls_hostname_verified":True,"ingress_upstream_hostname_verified":
            "arc-edge.internal" in hostnames,"loopback_ports_available":True,**ami}


def probe_ami(env):
    """Strict correlated Login/Events-off, Ping and Logoff on loopback only."""
    if env.get("AMI_HOST")!="127.0.0.1":
        raise ValueError("Loopback AMI required")
    user,secret=env["AMI_USER"],env["AMI_SECRET"]
    if any(not isinstance(v,str) or not v or len(v)>256
           or not v.isascii() or any(ord(c)<32 or ord(c)==127 for c in v)
           for v in (user,secret)):
        raise ValueError("Invalid AMI credentials")
    deadline=time.monotonic()+5
    buf=bytearray()
    with socket.create_connection(("127.0.0.1",int(env["AMI_PORT"])),timeout=2) as sock:
        def receive_until(delimiter,limit):
            while True:
                index=buf.find(delimiter)
                if index>=0:
                    if index>limit:
                        raise RuntimeError("AMI frame exceeded limit")
                    raw=bytes(buf[:index])
                    del buf[:index+len(delimiter)]
                    return raw.decode("ascii")
                remaining=deadline-time.monotonic()
                if len(buf)>limit or remaining<=0:
                    raise RuntimeError("AMI probe deadline or frame limit")
                sock.settimeout(remaining)
                chunk=sock.recv(1024)
                if not chunk:
                    raise RuntimeError("AMI probe connection ended")
                buf.extend(chunk)
        banner=receive_until(b"\r\n",256)
        if not banner.startswith("Asterisk Call Manager/"):
            raise RuntimeError("Unexpected AMI banner")
        def exchange(action,extra):
            aid="arc-preflight-"+secrets.token_hex(16)
            fields={"Action":action,"ActionID":aid,**extra}
            payload="".join(f"{k}: {v}\r\n" for k,v in fields.items())+"\r\n"
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise RuntimeError("AMI probe deadline")
            sock.settimeout(remaining)
            sock.sendall(payload.encode("ascii"))
            # No asynchronous events were requested. Reject duplicates,
            # wrong action identifiers, malformed frames and error responses.
            headers={}
            for line in receive_until(b"\r\n\r\n",4096).split("\r\n"):
                key,sep,value=line.partition(":")
                key=key.lower()
                if not sep or not key or key in headers:
                    raise RuntimeError("Invalid AMI response")
                headers[key]=value.strip()
            if headers.get("actionid")!=aid or headers.get("response")!="Success":
                raise RuntimeError("AMI probe action not confirmed")
            return headers
        exchange("Login",{"Username":user,"Secret":secret,"Events":"off"})
        if exchange("Ping",{}).get("ping")!="Pong":
            raise RuntimeError("AMI Ping not confirmed")
        # Socket close also terminates this independent manager session;
        # do not require a particular server-specific Logoff response.
        aid="arc-preflight-"+secrets.token_hex(16)
        sock.sendall(("Action: Logoff\r\nActionID: "+aid+"\r\n\r\n").encode("ascii"))
    return {"ami_tcp_reachable":True,"ami_authentication_verified":True,"ami_ping_verified":True}


def probe_business_api(config):
    """Authenticated read-only request; never heartbeat, poll or follow redirects."""
    origin=urlsplit(config.child_env["HESABIX_API_URL"])
    if (origin.scheme!="https" or not origin.hostname or origin.username is not None
            or origin.password is not None or origin.path not in ("","/")
            or origin.query or origin.fragment):
        raise ValueError("HTTPS API origin required")
    nonce=secrets.token_hex(16)
    conn=http.client.HTTPSConnection(origin.hostname,origin.port or 443,
        timeout=3,context=ssl.create_default_context())
    try:
        conn.request("GET","/api/v1/telephony/connector/preflight?nonce="+nonce,
            headers={"Authorization":"Bearer "+config.child_env["HESABIX_CONNECTOR_TOKEN"],
                "X-Hesabix-Business-Id":str(config.business_id),
                "X-Hesabix-Pbx-Id":str(config.pbx_id),"Cache-Control":"no-store",
                "Accept":"application/json","Connection":"close"})
        response=conn.getresponse()
        if (response.status!=200 or response.getheader("Content-Type","").split(";")[0].strip()!="application/json"
                or "no-store" not in response.getheader("Cache-Control","").lower()):
            raise RuntimeError("API preflight response not verified")
        raw=response.read(4097)
        if len(raw)>4096:
            raise RuntimeError("API preflight response too large")
        def unique(pairs):
            result=dict(pairs)
            if len(result)!=len(pairs):
                raise ValueError("Duplicate API field")
            return result
        data=json.loads(raw,object_pairs_hook=unique)
        expected={"protocol":"arc-connector-preflight-v1","nonce":nonce,
                  "business_id":config.business_id,"pbx_id":config.pbx_id,"authorized":True}
        if not isinstance(data,dict) or data.get("success") is not True or data.get("data")!=expected:
            raise RuntimeError("API preflight scope or freshness mismatch")
        if any(type(data["data"][k]) is not int for k in ("business_id","pbx_id")) or data["data"]["authorized"] is not True:
            raise RuntimeError("Invalid API preflight response types")
    finally:
        conn.close()
    return {"https_verified":True,"connector_authentication_verified":True,
            "scope_verified":True,"fresh_response_verified":True}
