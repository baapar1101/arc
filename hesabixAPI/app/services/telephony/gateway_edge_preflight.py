"""Read-only, explicit staging dependency probes; never a migration or PBX call.

No secrets, DSNs, raw exception messages, Redis keys, or customer rows in
results. A successful report is point-in-time and is not production readiness.
"""
from hmac import compare_digest
import socket
import ssl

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
    ci,co,si,so=(ssl.MemoryBIO() for _ in range(4))
    c=client.wrap_bio(ci,co,server_hostname="127.0.0.1")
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
    # TCP reachability only. No AMI login or action is sent by preflight.
    with socket.create_connection(("127.0.0.1",int(config.child_env["AMI_PORT"])),timeout=2):
        pass
    return {"tls_hostname_verified":True,"loopback_ports_available":True,
            "ami_tcp_reachable":True,"ami_authentication_verified":False}
