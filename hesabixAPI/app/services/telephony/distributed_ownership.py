"""Candidate cross-node media ownership registry, not wired into live routing.

Use only a dedicated, non-evicting control-plane Redis store. Leases prevent
stale refresh/delete of a replacement owner; they are not fencing tokens for
external PBX commands. The authenticated receiver must validate ownership
before any delivery. Never store API keys, tickets, phone numbers or audio.
"""
from dataclasses import dataclass
import uuid

_RENEW = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('PEXPIRE', KEYS[1], ARGV[2])
end
return 0
"""
_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


def ownership_key(business_id: int, pbx_id: int, kind: str, session_id: str | None = None):
    if type(business_id) is not int or type(pbx_id) is not int or min(business_id, pbx_id) < 1:
        raise ValueError("Invalid media tenant scope")
    prefix = f"arc:media:owner:v1:{business_id}:{pbx_id}"
    if kind == "tunnel" and session_id is None:
        return prefix + ":tunnel"
    if kind == "client" and session_id is not None:
        return prefix + ":client:" + str(uuid.UUID(session_id))
    raise ValueError("Invalid media ownership target")


@dataclass(frozen=True)
class MediaLease:
    key: str
    owner: str


class MediaOwnershipRegistry:
    def __init__(self, client, node_id: str, *, ttl_ms: int = 30000):
        if not 100 <= ttl_ms <= 120000:
            raise ValueError("Invalid ownership lease duration")
        self.client = client
        self.node_id = str(uuid.UUID(node_id))
        self.ttl_ms = ttl_ms

    def claim(self, business_id: int, pbx_id: int, kind: str, session_id: str | None = None):
        key = ownership_key(business_id, pbx_id, kind, session_id)
        # Each connection generation is unique, even on the same node.
        owner = self.node_id + ":" + uuid.uuid4().hex
        if self.client.set(key, owner, nx=True, px=self.ttl_ms):
            return MediaLease(key, owner)
        return None

    def current_owner(self, business_id: int, pbx_id: int, kind: str, session_id: str | None = None):
        value = self.client.get(ownership_key(business_id, pbx_id, kind, session_id))
        return value.decode("ascii") if isinstance(value, bytes) else value

    def owns(self, lease: MediaLease):
        value = self.client.get(lease.key)
        if isinstance(value, bytes):
            value = value.decode("ascii")
        return value == lease.owner

    def renew(self, lease: MediaLease):
        return bool(self.client.eval(_RENEW, 1, lease.key, lease.owner, self.ttl_ms))

    def release(self, lease: MediaLease):
        return bool(self.client.eval(_RELEASE, 1, lease.key, lease.owner))


def bridge_fence_key(business_id: int, pbx_id: int, session_id: str):
    # Separate namespace from socket ownership. The value is an immutable
    # authorization generation, not a PBX-side fencing token.
    return ownership_key(business_id, pbx_id, "client", session_id).replace(
        "arc:media:owner:v1:", "arc:media:bridge:v1:", 1
    )
