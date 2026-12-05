"""Bounded loopback benchmark and fault injection on disposable CI services only.

Reports offered/delivered frame rates, loss and one-way local elapsed latency.
No production load, credentials, traffic, external hosts or audio recordings.
"""
import asyncio
from contextlib import closing
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import time

import httpx
import psycopg2
import websockets
from websockets.exceptions import ConnectionClosed

BASE = "http://127.0.0.1:18080"
WS = "ws://127.0.0.1:18080/media/rehearsal"


async def wait_health(http, status, *, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = await http.get("/healthz")
            if response.status_code == status:
                return response.json()
        except httpx.TransportError:
            pass
        await asyncio.sleep(0.05)
    raise AssertionError("Expected runtime health transition not observed")


def percentile(values, quantile):
    ordered = sorted(values)
    return round(ordered[max(0,math.ceil(len(ordered)*quantile)-1)],3) if ordered else None


async def load_stage(one, two, rate, stage, seconds=2):
    count = rate * seconds
    sent = [{},{}]
    seen = [{},{}]
    stop = asyncio.Event()
    start = time.monotonic()+0.05

    async def sender(peer, direction):
        for seq in range(count):
            await asyncio.sleep(max(0,start+seq/rate-time.monotonic()))
            # 320-byte PCM-shaped synthetic sequence, no recorded audio.
            frame = struct.pack("!III",stage,direction,seq)+bytes(308)
            sent[direction][seq] = time.monotonic()
            await asyncio.wait_for(peer.send(frame),timeout=2)

    async def receiver(peer, direction):
        while not stop.is_set():
            try:
                frame = await asyncio.wait_for(peer.recv(),timeout=0.1)
            except TimeoutError:
                continue
            if not isinstance(frame,bytes) or len(frame)!=320:
                raise AssertionError("Unexpected frame shape")
            observed_stage,observed_direction,seq = struct.unpack("!III",frame[:12])
            if (observed_stage != stage or observed_direction != direction
                    or seq not in sent[direction] or seq in seen[direction]
                    or frame[12:] != bytes(308)):
                raise AssertionError("Foreign, late, duplicate or corrupt media")
            seen[direction][seq] = (time.monotonic()-sent[direction][seq])*1000

    readers = [asyncio.create_task(receiver(two,0)),asyncio.create_task(receiver(one,1))]
    try:
        await asyncio.gather(sender(one,0),sender(two,1))
        elapsed = max(time.monotonic()-start,0.001)
        # Fixed drain window; late frames remain losses for this stage.
        await asyncio.sleep(0.75)
    finally:
        stop.set()
        await asyncio.gather(*readers)
    observation_seconds = max(time.monotonic()-start,0.001)
    result = []
    for direction in (0,1):
        order = list(seen[direction])
        assert order == sorted(order), "Out-of-order media"
        values = list(seen[direction].values())
        result.append({
            "direction": "client_to_tunnel" if direction==0 else "tunnel_to_client",
            "target_fps":rate,"offered_frames":len(sent[direction]),
            "received_frames":len(values),"lost_frames":len(sent[direction])-len(values),
            "loss_pct":round(100*(1-len(values)/len(sent[direction])),2),
            "observed_send_fps":round(len(sent[direction])/elapsed,2),
            "delivered_fps_including_drain":round(len(values)/observation_seconds,2),
            "observation_seconds":round(observation_seconds,3),
            "latency_ms_p50":percentile(values,0.50),
            "latency_ms_p95":percentile(values,0.95),
            "latency_ms_max":round(max(values),3) if values else None,
        })
    return result


def pg_access(restore=False):
    # Only the synthetic SELECT-only service role in the dedicated test DB.
    with closing(psycopg2.connect(host="127.0.0.1",port=5432,
        dbname="arc_media_rehearsal",user="rehearsal",password="local-ci-only",
        sslmode="verify-full",sslrootcert=os.environ["ARC_DB_SSL_ROOT_CERT"],
        connect_timeout=3)) as db:
        db.autocommit=True
        with db.cursor() as cur:
            if restore:
                cur.execute("GRANT CONNECT ON DATABASE arc_media_rehearsal TO arc_media_probe")
            else:
                cur.execute("REVOKE CONNECT ON DATABASE arc_media_rehearsal FROM arc_media_probe")
                cur.execute("""SELECT pg_terminate_backend(pid) FROM pg_stat_activity
                    WHERE datname='arc_media_rehearsal' AND usename='arc_media_probe'""")
                results=cur.fetchall()
                assert results and all(row[0] for row in results)


async def fault(kind,restore=False):
    if kind=="postgres":
        await asyncio.to_thread(pg_access,restore)
        if restore:
            def verify():
                with closing(psycopg2.connect(host="127.0.0.1",port=5432,
                        dbname="arc_media_rehearsal",user="arc_media_probe",
                        password="local-ci-probe-only",sslmode="verify-full",
                        sslrootcert=os.environ["ARC_DB_SSL_ROOT_CERT"],connect_timeout=3)) as db:
                    with db.cursor() as cur:
                        cur.execute("SELECT enabled FROM public.arc_media_rehearsal_gate WHERE id=1")
                        assert cur.fetchone()==(True,)
            await asyncio.to_thread(verify)
    else:
        # The exact disposable service name is created by this CI step.
        await asyncio.to_thread(subprocess.run,
            ["docker","start" if restore else "stop","arc-combined-media"],
            check=True,timeout=20,stdout=subprocess.DEVNULL)
        if restore:
            for _ in range(20):
                result=await asyncio.to_thread(subprocess.run,
                    ["docker","exec","-e","REDISCLI_AUTH=local-ci-only","arc-combined-media",
                     "redis-cli","--tls","--cacert","/tls/ca.crt","-p","6379","PING"],
                    capture_output=True,text=True,timeout=3)
                if result.returncode==0 and result.stdout.strip()=="PONG":
                    break
                await asyncio.sleep(0.25)
            else:
                raise AssertionError("Disposable Redis did not recover")


async def main():
    if os.getenv("ARC_MEDIA_CONTAINER_CI") != "1" or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Disposable GitHub Actions rehearsal only")
    kind=os.environ["ARC_MEDIA_FAULT"]
    if kind not in ("postgres","redis"):
        raise ValueError("Unknown rehearsal fault")
    target=Path(os.environ["RUNNER_TEMP"])/("arc-media-load-"+kind+".json")
    report={"mode":"synthetic-loopback-single-bridge","fault":kind,"stages":[],
            "passed":False,"production_capacity_verified":False}
    token=Path(os.environ["ARC_MEDIA_REHEARSAL_ACCESS_TOKEN_FILE"]).read_text().strip()
    try:
        async with httpx.AsyncClient(base_url=BASE,timeout=3,trust_env=False) as http:
            health=await wait_health(http,200,timeout=30)
            assert health["active_bridges"]==1 and health["production_ready"] is False
            auth={"Authorization":"Bearer "+token}
            async def ticket(role):
                response=await http.post("/ticket/"+role,headers=auth)
                assert response.status_code==200
                return response.json()["ticket"]
            first,second=await ticket("client"),await ticket("tunnel")
            async with websockets.connect(WS,open_timeout=3) as one, websockets.connect(WS,open_timeout=3) as two:
                await one.send(first)
                await two.send(second)
                for peer in (one,two):
                    assert "arc-media-rehearsal-v2" in await asyncio.wait_for(peer.recv(),3)
                for stage,rate in enumerate((5,15,50) if kind=="postgres" else (5,),start=1):
                    result=await load_stage(one,two,rate,stage)
                    report["stages"].extend(result)
                    # Smoke gate only: require traffic both ways at low load.
                    # Higher-load loss/latency is recorded, not hidden by an arbitrary SLA.
                    if rate==5:
                        assert all(row["received_frames"]>0 for row in result)
                t0=time.monotonic()
                try:
                    await fault(kind)
                    async def expect_closed(peer):
                        # Do not treat a timeout or arbitrary data as closure.
                        try:
                            await asyncio.wait_for(peer.recv(),timeout=8)
                        except ConnectionClosed as error:
                            return {"elapsed_ms":round((time.monotonic()-t0)*1000,3),
                                    "close_code":error.rcvd.code if error.rcvd else None}
                        raise AssertionError("Media arrived after fault with drained queues")
                    report["socket_closures"]=await asyncio.gather(expect_closed(one),expect_closed(two))
                    health=await wait_health(http,503)
                    report["not_ready_ms"]=round((time.monotonic()-t0)*1000,3)
                    assert health["production_ready"] is False
                    assert (await http.post("/ticket/client",headers=auth)).status_code==503
                finally:
                    await fault(kind,restore=True)
                # Restoration never resurrects the same runtime or tickets.
                await asyncio.sleep(1)
                assert (await http.get("/healthz")).status_code==503
                assert (await http.post("/ticket/tunnel",headers=auth)).status_code==503
                report["no_automatic_recovery"]=True
        report["passed"]=True
    finally:
        target.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report),flush=True)


if __name__=="__main__":
    asyncio.run(main())
