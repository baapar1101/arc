"""Synthetic media only. No live sockets, real calls, or PBX commands."""
from dataclasses import replace
import json
import os
import uuid

import pytest

from app.services.telephony.distributed_ownership import MediaOwnershipRegistry
from app.services.telephony.distributed_routing import MediaPacket, MediaRouter, MAX_PCM_BYTES, MAX_ENVELOPE_BYTES


def owner():
    return str(uuid.uuid4()) + ":" + uuid.uuid4().hex


def packet():
    return MediaPacket(101, 201, str(uuid.uuid4()), "client_to_tunnel",
                       owner(), owner(), "pcm", b"\x00\x01" * 160)


def test_media_codec_roundtrip():
    p = packet()
    assert MediaPacket.decode(p.encode()) == p
    assert MediaPacket.decode(p.encode().encode("ascii")) == p
    ping = replace(p, kind="control", payload="ping")
    assert MediaPacket.decode(ping.encode()) == ping


@pytest.mark.parametrize("change", [
    {"business_id": True}, {"business_id": 0}, {"pbx_id": -1},
    {"session_id": "bad"}, {"direction": "invalid"}, {"source_owner": "wrong"},
    {"payload": b""}, {"payload": b"x"}, {"payload": b"x" * (MAX_PCM_BYTES + 2)},
    {"kind": "control", "payload": "bridge.stop"},
    {"kind": "control", "payload": "dtmf"},
])
def test_invalid_packet_rejected(change):
    with pytest.raises(ValueError):
        replace(packet(), **change).encode()


@pytest.mark.parametrize("raw", [b"x" * (MAX_ENVELOPE_BYTES + 1), "null", "[]", "{}", "not-json"])
def test_invalid_envelope_rejected(raw):
    with pytest.raises(ValueError):
        MediaPacket.decode(raw)


def test_unknown_fields_and_invalid_base64_rejected():
    p = json.loads(packet().encode())
    for change in ({"extra": "x"}, {"payload": "!!!"}, {"v": True}, {"v": 2}):
        with pytest.raises(ValueError):
            MediaPacket.decode(json.dumps({**p, **change}))


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
def test_real_bidirectional_media_and_replaced_owners():
    from app.core.managed_redis import managed_redis_client, managed_redis_endpoints
    from app.core.settings import Settings
    settings = Settings(_env_file=None)
    assert managed_redis_endpoints(settings)[0][:2] == ("127.0.0.1", 16379)
    first, second = managed_redis_client(settings), managed_redis_client(settings)
    a = MediaOwnershipRegistry(first, str(uuid.uuid4()), ttl_ms=30000)
    b = MediaOwnershipRegistry(second, str(uuid.uuid4()), ttl_ms=30000)
    ra, rb = MediaRouter(a), MediaRouter(b)
    business = uuid.uuid4().int % (2**30) + 1
    sid = str(uuid.uuid4())
    pcm = b"\x00\x01" * 160
    def route(router, lease, direction, **changes):
        args = dict(business_id=business, pbx_id=1, session_id=sid,
                    direction=direction, kind="pcm", payload=pcm)
        args.update(changes)
        return router.publish(lease, **args)
    try:
        client = a.claim(business, 1, "client", sid)
        tunnel = b.claim(business, 1, "tunnel")
        assert client and tunnel
        # No subscriber, no delivery claim.
        assert not route(ra, client, "client_to_tunnel")
        with first.pubsub() as inbound, second.pubsub() as outbound:
            inbound.subscribe(ra.channel)
            outbound.subscribe(rb.channel)
            assert inbound.get_message(timeout=2)["type"] == "subscribe"
            assert outbound.get_message(timeout=2)["type"] == "subscribe"
            assert route(ra, client, "client_to_tunnel")
            raw = outbound.get_message(timeout=2)["data"]
            p = rb.accept(raw, tunnel)
            assert p and p.payload == pcm and p.direction == "client_to_tunnel"
            assert ra.accept(raw, client) is None
            assert inbound.get_message(timeout=0.1) is None
            assert route(rb, tunnel, "tunnel_to_client")
            back = inbound.get_message(timeout=2)["data"]
            assert ra.accept(back, client).payload == pcm
            assert not route(ra, client, "client_to_tunnel", business_id=business+1)
            assert not route(ra, client, "client_to_tunnel", pbx_id=2)
            assert not route(ra, client, "client_to_tunnel", session_id=str(uuid.uuid4()))
            assert b.release(tunnel)
            new = b.claim(business, 1, "tunnel")
            assert new and new.owner != tunnel.owner
            assert rb.accept(raw, new) is None
            assert rb.accept(raw, tunnel) is None
            assert not route(rb, tunnel, "tunnel_to_client")
            assert route(ra, client, "client_to_tunnel")
            updated = outbound.get_message(timeout=2)["data"]
            assert rb.accept(updated, new).payload == pcm
            assert a.release(client)
            replacement = a.claim(business, 1, "client", sid)
            assert replacement and rb.accept(updated, new) is None
            assert not route(ra, client, "client_to_tunnel")
            assert route(rb, new, "tunnel_to_client")
            assert ra.accept(inbound.get_message(timeout=2)["data"], replacement).payload == pcm
            assert a.release(replacement) and b.release(new)
    finally:
        first.close()
        second.close()


def test_bridge_generation_v2_and_duplicate_field_rejection():
    original = packet()
    assert MediaPacket.decode(original.encode()).bridge_id is None
    scoped = replace(original, bridge_id=str(uuid.uuid4()))
    assert json.loads(scoped.encode())["v"] == 2
    assert MediaPacket.decode(scoped.encode()) == scoped
    for bad in (None,"bad",""):
        raw = json.loads(scoped.encode())
        raw["bridge_id"] = bad
        with pytest.raises(ValueError):
            MediaPacket.decode(json.dumps(raw))
    with pytest.raises(ValueError):
        MediaPacket.decode(scoped.encode()[:-1] + ',"bridge_id":"duplicate"}')
    with pytest.raises(ValueError):
        MediaPacket.decode(original.encode()[:-1] + ',"v":1}')
