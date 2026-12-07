"""Network smoke for private synthetic container, run only on disposable Linux CI."""
import asyncio
import os
from pathlib import Path

import httpx
import psycopg2
import websockets
from websockets.exceptions import ConnectionClosed


async def main():
    if os.environ.get("ARC_MEDIA_CONTAINER_CI") != "1":
        raise RuntimeError("Disposable CI only")
    token = Path(os.environ["ARC_MEDIA_REHEARSAL_ACCESS_TOKEN_FILE"]).read_text().strip()
    base = "http://127.0.0.1:18080"
    ws = "ws://127.0.0.1:18080/media/rehearsal"
    async with httpx.AsyncClient(base_url=base, timeout=3, trust_env=False) as client:
        for _ in range(60):
            try:
                health = await client.get("/healthz")
                if health.status_code == 200:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(0.5)
        else:
            raise AssertionError("Private runtime never became ready")
        assert health.json()["production_ready"] is False
        assert health.json()["active_bridges"] == 1
        assert (await client.post("/ticket/client")).status_code == 403
        assert (await client.post("/ticket/client",headers={"Authorization":"Bearer invalid"})).status_code == 403
        auth = {"Authorization":"Bearer "+token}
        a = await client.post("/ticket/client",headers=auth)
        b = await client.post("/ticket/tunnel",headers=auth)
        assert a.status_code == b.status_code == 200
        assert a.headers["cache-control"] == b.headers["cache-control"] == "no-store"
        assert (await client.post("/ticket/client",headers=auth)).status_code == 409
        async with websockets.connect(ws,open_timeout=3) as one, websockets.connect(ws,open_timeout=3) as two:
            await one.send(a.json()["ticket"])
            await two.send(b.json()["ticket"])
            assert "arc-media-rehearsal-v2" in await asyncio.wait_for(one.recv(),3)
            assert "arc-media-rehearsal-v2" in await asyncio.wait_for(two.recv(),3)
            for source,target,frame in ((one,two,b"\x01\x00"*160),(two,one,b"\x02\x00"*160)):
                await source.send(frame)
                assert await asyncio.wait_for(target.recv(),3) == frame
            # Only the disposable gate, never an ARC business table.
            def revoke():
                with psycopg2.connect(host="127.0.0.1",port=5432,dbname="arc_media_rehearsal",
                        user="rehearsal",password="local-ci-only",sslmode="verify-full",
                        sslrootcert=os.environ["ARC_DB_SSL_ROOT_CERT"],connect_timeout=3) as db:
                    with db.cursor() as cur:
                        cur.execute("UPDATE public.arc_media_rehearsal_gate SET enabled=false WHERE id=1")
                        assert cur.rowcount == 1
                        cur.execute("SELECT pg_notify('arc_media_auth_changed_v1','revalidate')")
            await asyncio.to_thread(revoke)
            for peer in (one,two):
                try:
                    await asyncio.wait_for(peer.recv(),5)
                except ConnectionClosed as error:
                    assert error.rcvd is not None and error.rcvd.code == 1008
                else:
                    raise AssertionError("Revoked socket remained open")
        assert (await client.post("/ticket/tunnel",headers=auth)).status_code == 503
        health = await client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["active_bridges"] == 0
        assert health.json()["active_sockets"] == 0
        print("Private loopback container: network HTTP/WS, synthetic PCM, ticket protection and committed revocation verified.")


if __name__ == "__main__":
    asyncio.run(main())
