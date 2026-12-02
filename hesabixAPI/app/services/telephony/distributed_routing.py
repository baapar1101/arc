"""Candidate inter-node media transport, deliberately disconnected from live PBX.

A trusted, dedicated non-evicting Redis control store is required. Pub/Sub is
best-effort (no replay or delivery acknowledgement). Ownership is checked at
publish and receive; this is not fencing of side effects after a network split.
Only bounded PCM and non-mutating ping/pong control are supported here.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
import json
import re
import uuid

from app.services.telephony.distributed_ownership import MediaLease, ownership_key

MAX_PCM_BYTES = 4096
MAX_ENVELOPE_BYTES = 8192
_OWNER = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:[0-9a-f]{32}\Z")
_PUBLISH = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] or redis.call('GET', KEYS[2]) ~= ARGV[2] then
    return -1
end
return redis.call('PUBLISH', ARGV[3], ARGV[4])
"""


def node_channel(node_id: str) -> str:
    return "arc:media:route:v1:" + str(uuid.UUID(node_id))


def _owner(value: str) -> str:
    if not isinstance(value, str) or not _OWNER.fullmatch(value):
        raise ValueError("Invalid media owner generation")
    return value


def _keys(business_id, pbx_id, session_id, direction):
    client = ownership_key(business_id, pbx_id, "client", session_id)
    tunnel = ownership_key(business_id, pbx_id, "tunnel")
    if direction == "client_to_tunnel":
        return client, tunnel
    if direction == "tunnel_to_client":
        return tunnel, client
    raise ValueError("Invalid media route direction")


@dataclass(frozen=True)
class MediaPacket:
    business_id: int
    pbx_id: int
    session_id: str
    direction: str
    source_owner: str
    target_owner: str
    kind: str
    payload: bytes | str
    bridge_id: str | None = None

    def keys(self):
        return _keys(self.business_id, self.pbx_id, self.session_id, self.direction)

    def encode(self) -> str:
        self.keys()
        _owner(self.source_owner)
        _owner(self.target_owner)
        if self.kind == "pcm":
            if not isinstance(self.payload, bytes) or not 0 < len(self.payload) <= MAX_PCM_BYTES or len(self.payload) % 2:
                raise ValueError("Invalid PCM16 payload size")
            payload = base64.b64encode(self.payload).decode("ascii")
        elif self.kind == "control" and self.payload in ("ping", "pong"):
            payload = self.payload
        else:
            raise ValueError("Unsupported media payload")
        data = {
            "v": 2 if self.bridge_id is not None else 1, "business_id": self.business_id, "pbx_id": self.pbx_id,
            "session_id": str(uuid.UUID(self.session_id)), "direction": self.direction,
            "source_owner": self.source_owner, "target_owner": self.target_owner,
            "kind": self.kind, "payload": payload,
        }
        if self.bridge_id is not None:
            data["bridge_id"] = str(uuid.UUID(self.bridge_id))
            if data["bridge_id"] != self.bridge_id:
                raise ValueError("Noncanonical bridge identity")
        raw = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
        if len(raw) > MAX_ENVELOPE_BYTES:
            raise ValueError("Invalid media envelope size")
        return raw

    @classmethod
    def decode(cls, raw: str | bytes):
        if not isinstance(raw, (str, bytes)) or len(raw) > MAX_ENVELOPE_BYTES:
            raise ValueError("Invalid media envelope size")
        try:
            def unique_fields(pairs):
                result = dict(pairs)
                if len(result) != len(pairs):
                    raise ValueError("Duplicate envelope field")
                return result
            data = json.loads(raw, object_pairs_hook=unique_fields)
            base_fields = {
                "v", "business_id", "pbx_id", "session_id", "direction",
                "source_owner", "target_owner", "kind", "payload"
            }
            if not isinstance(data, dict) or type(data.get("v")) is not int or data["v"] not in (1, 2):
                raise ValueError
            if set(data) != base_fields | ({"bridge_id"} if data["v"] == 2 else set()):
                raise ValueError
            if data["v"] == 2 and (not isinstance(data["bridge_id"], str) or not data["bridge_id"]):
                raise ValueError
            if data["kind"] == "pcm":
                if not isinstance(data["payload"], str):
                    raise ValueError
                payload = base64.b64decode(data["payload"], validate=True)
            else:
                payload = data["payload"]
                if not isinstance(payload, str):
                    raise ValueError
            packet = cls(data["business_id"], data["pbx_id"], str(uuid.UUID(data["session_id"])),
                         data["direction"], data["source_owner"], data["target_owner"],
                         data["kind"], payload, data.get("bridge_id"))
            packet.encode()  # identical strict validation for publisher and receiver
            return packet
        except (ValueError, TypeError, KeyError, AttributeError, binascii.Error, RecursionError):
            raise ValueError("Invalid media envelope") from None


class MediaRouter:
    def __init__(self, registry):
        self.registry = registry
        self.client = registry.client

    @property
    def channel(self):
        return node_channel(self.registry.node_id)

    def publish(self, source: MediaLease, *, business_id: int, pbx_id: int,
                session_id: str, direction: str, kind: str, payload: bytes | str) -> bool:
        source_key, target_key = _keys(business_id, pbx_id, session_id, direction)
        if source.key != source_key or _owner(source.owner).split(":")[0] != self.registry.node_id:
            return False
        target = self.client.get(target_key)
        if target is None:
            return False
        if isinstance(target, bytes):
            target = target.decode("ascii")
        packet = MediaPacket(business_id, pbx_id, session_id, direction, source.owner,
                             _owner(target), kind, payload)
        raw = packet.encode()
        # Atomic check + publish avoids sending under an already replaced lease.
        # Redis errors propagate; callers must drop/close, not use local fallback.
        result = self.client.eval(_PUBLISH, 2, source_key, target_key, source.owner,
                                  target, node_channel(target.split(":")[0]), raw)
        return int(result) > 0

    def accept(self, raw: str | bytes, local_lease: MediaLease) -> MediaPacket | None:
        try:
            packet = MediaPacket.decode(raw)
            source_key, target_key = packet.keys()
        except ValueError:
            return None
        if (local_lease.key != target_key or local_lease.owner != packet.target_owner
                or packet.target_owner.split(":")[0] != self.registry.node_id):
            return None
        owners = self.client.mget([source_key, target_key])
        owners = [v.decode("ascii") if isinstance(v, bytes) else v for v in owners]
        if owners != [packet.source_owner, packet.target_owner]:
            return None
        # Caller must bind local_lease to the exact authenticated local socket.
        return packet
