"""Bounded four-bridge synthetic load on two independently owned gateway nodes.

Each bridge has its own tenant/PBX scope. The rehearsal adapter is deliberately
not a multiplexed PBX tunnel; this does not measure multiple calls on one PBX.
"""
import asyncio
import json
import math
import os
import struct
import time
import uuid

import pytest

from app.services.telephony.distributed_gateway import MediaGateway
from app.services.telephony.gateway_grants import BridgeGrantStore
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from tests.test_arc_gateway_websocket import Peer
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


async def measure(pairs, *, rate, stage):
    """Pace two directions per bridge, reject any foreign or duplicate frame."""
    count = rate * 2
    start = time.monotonic() + 0.1
    records = []
    stop = asyncio.Event()
    tasks = []
    readers = []

    async def sender(peer, index, direction, sent):
        for seq in range(count):
            await asyncio.sleep(max(0, start + seq / rate - time.monotonic()))
            frame = struct.pack("!IIII", stage, index, direction, seq) + bytes(304)
            sent[seq] = time.monotonic()
            await peer.pcm(frame)

    async def receiver(peer, index, direction, sent, seen):
        while not stop.is_set():
            try:
                message = await asyncio.wait_for(peer.outgoing.get(), timeout=0.1)
            except TimeoutError:
                continue
            frame = message.get("bytes")
            assert message["type"] == "websocket.send" and isinstance(frame, bytes)
            assert len(frame) == 320 and frame[16:] == bytes(304)
            actual_stage, actual_index, actual_direction, seq = struct.unpack("!IIII", frame[:16])
            assert (actual_stage, actual_index, actual_direction) == (stage, index, direction)
            assert seq in sent and seq not in seen, "Unknown or duplicate frame"
            if seen:
                assert seq > next(reversed(seen)), "Out-of-order frame"
            seen[seq] = (time.monotonic() - sent[seq]) * 1000

    try:
        for index, one, two in pairs:
            for direction, source, target in ((0, one, two), (1, two, one)):
                sent, seen = {}, {}
                records.append((index, direction, sent, seen))
                tasks.append(asyncio.create_task(sender(source, index, direction, sent)))
                readers.append(asyncio.create_task(receiver(target, index, direction, sent, seen)))
        await asyncio.wait_for(asyncio.gather(*tasks), timeout=5)
        await asyncio.sleep(0.75)
    finally:
        stop.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*readers)
    result = []
    for index, direction, sent, seen in records:
        assert len(sent) == count
        latencies = sorted(seen.values())
        result.append({"bridge": index, "direction": direction,
                       "offered": count, "delivered": len(seen),
                       "loss_pct": round(100 * (count - len(seen)) / count, 2),
                       "p95_ms": round(latencies[math.ceil(0.95 * len(latencies)) - 1], 3)
                           if latencies else None})
    print("ARC_MULTI_BRIDGE " + json.dumps({"stage": stage, "fps_per_direction": rate,
          "bridges": len(pairs), "streams": result, "production_capacity_verified": False}),
          flush=True)
    # Require all streams to carry traffic. Low-rate exact delivery is tested
    # separately in the single-frame cross-tenant and revocation checks below.
    assert all(row["delivered"] > 0 for row in result)
    return result


def test_four_bridges_across_two_nodes_load_and_selective_revocation():
    async def scenario():
        a, b = await ready_client(), await ready_client()
        first, second = GatewaySupervisor(MediaGateway(a)), GatewaySupervisor(MediaGateway(b))
        grants, remote = BridgeGrantStore(a), BridgeGrantStore(b)
        tenant = uuid.uuid4().int % (2**30) + 1
        # Same PBX ID across different tenants, and two PBXs per tenant.
        # Reuse a session UUID across tenants to test composite key isolation.
        sid = str(uuid.uuid4())
        scopes = [(tenant, 1, sid), (tenant, 2, str(uuid.uuid4())),
                  (tenant + 1, 1, sid), (tenant + 1, 2, str(uuid.uuid4()))]
        fences, pairs, peers = [], [], []
        try:
            await first.start()
            await second.start()
            for index, (biz, pbx, session) in enumerate(scopes):
                fence = await grants.open_bridge(business_id=biz, pbx_id=pbx,
                    session_id=session, call_id=index + 1, user_id=index + 1)
                assert fence
                fences.append(fence)
                client_node, tunnel_node = (first, second) if index % 2 == 0 else (second, first)
                client_store, tunnel_store = (grants, remote) if index % 2 == 0 else (remote, grants)
                one = Peer(client_node, {}, await grants.issue(fence, role="client"), store=client_store)
                two = Peer(tunnel_node, {}, await grants.issue(fence, role="tunnel"), store=tunnel_store)
                peers.extend([one, two])
                pairs.append((index, one, two))
                for peer in (one, two):
                    ready = await peer.connect()
                    assert ready["type"] == "websocket.send" and "arc-media-rehearsal-v2" in ready["text"]
            assert len(first.gateway._bindings) == len(second.gateway._bindings) == 4
            # Exact isolation at light load, including the reused session UUID.
            for index, one, two in pairs:
                frame = struct.pack("!I", index) + bytes(316)
                await one.pcm(frame)
                assert (await two.receive())["bytes"] == frame
                await two.pcm(frame)
                assert (await one.receive())["bytes"] == frame
            assert all(peer.outgoing.empty() for peer in peers)
            await measure(pairs, rate=15, stage=1)
            await measure(pairs, rate=50, stage=2)
            # Revoke just one fence while the remaining three grants stay live.
            assert await grants.revoke(fences[0])
            for peer in pairs[0][1:]:
                message = await peer.receive()
                assert message["type"] == "websocket.close" and message["code"] == 1008
                await asyncio.wait_for(peer.task, timeout=5)
            assert first.ready and second.ready
            assert len(first.gateway._bindings) == len(second.gateway._bindings) == 3
            for index, one, two in pairs[1:]:
                frame = struct.pack("!I", index) + bytes(316)
                await one.pcm(frame)
                assert (await two.receive())["bytes"] == frame
                await two.pcm(frame)
                assert (await one.receive())["bytes"] == frame
            await measure(pairs[1:], rate=50, stage=3)
            for _, one, two in pairs[1:]:
                await one.disconnect()
                await two.disconnect()
            assert not first.gateway._bindings and not second.gateway._bindings
        finally:
            for peer in peers:
                await peer.dispose()
            for fence in fences:
                await grants.revoke(fence)
            await first.close()
            await second.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())
