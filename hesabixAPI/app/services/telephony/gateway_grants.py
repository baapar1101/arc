"""Candidate bridge authority and single-use media tickets, not mounted in ARC.

A trusted coordinator establishes a new generation from authorized call state.
Redis is a dedicated trusted primary; failover is not PBX-side fencing.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
import hashlib
import json
import re
import secrets
import time
import uuid

from app.services.telephony.distributed_ownership import bridge_fence_key, _RELEASE, _RENEW
from app.services.telephony.distributed_gateway import GatewayUnavailable
from app.services.telephony.gateway_websocket import SocketGrant

_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
_ISSUE = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
if redis.call('SET', KEYS[2], ARGV[2], 'NX', 'PX', ARGV[3]) then return 1 end
return 0
"""
_REMAINING = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return -1 end
return redis.call('PTTL', KEYS[1])
"""


@dataclass(frozen=True)
class BridgeFence:
    business_id: int
    pbx_id: int
    session_id: str
    call_id: int
    user_id: int
    bridge_id: str

    def __post_init__(self):
        if type(self.call_id) is not int or self.call_id < 1 or type(self.user_id) is not int or self.user_id < 1:
            raise ValueError("Invalid call or user identity")
        self.key
        if str(uuid.UUID(self.session_id)) != self.session_id or str(uuid.UUID(self.bridge_id)) != self.bridge_id:
            raise ValueError("Noncanonical bridge scope")

    @property
    def key(self):
        return bridge_fence_key(self.business_id, self.pbx_id, self.session_id)

    @property
    def value(self):
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, str) or len(raw) > 1024:
            raise ValueError("Invalid bridge fence")
        obj = cls(**json.loads(raw))
        if obj.value != raw:
            raise ValueError("Noncanonical bridge fence")
        return obj


def _ticket_key(token):
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        return None
    return "arc:media:ticket:v1:" + hashlib.sha256(token.encode("ascii")).hexdigest()


class BridgeGrantStore:
    def __init__(self, redis_client, *, io_timeout=2):
        if not 0 < io_timeout <= 2:
            raise ValueError("Invalid Redis timeout")
        self.redis = redis_client
        self.io_timeout = io_timeout

    async def _io(self, operation):
        try:
            async with asyncio.timeout(self.io_timeout):
                return await operation
        except Exception:
            raise GatewayUnavailable("Bridge authorization unavailable") from None

    async def open_bridge(self, *, business_id, pbx_id, session_id, call_id, user_id, ttl_ms=120000):
        """Trusted coordinator only. Never overwrite an existing generation."""
        if type(ttl_ms) is not int or not 1000 <= ttl_ms <= 120000:
            raise ValueError("Invalid bridge TTL")
        fence = BridgeFence(business_id, pbx_id, session_id, call_id, user_id, str(uuid.uuid4()))
        return fence if await self.claim(fence, ttl_ms=ttl_ms) else None

    async def claim(self, fence, *, ttl_ms=120000):
        """Trusted coordinator supplies a newly generated, never reused fence."""
        if not isinstance(fence, BridgeFence):
            raise ValueError("Invalid bridge fence")
        if type(ttl_ms) is not int or not 1000 <= ttl_ms <= 120000:
            raise ValueError("Invalid bridge TTL")
        return bool(await self._io(self.redis.set(fence.key, fence.value, nx=True, px=ttl_ms)))

    async def renew(self, fence, *, ttl_ms=120000):
        if type(ttl_ms) is not int or not 1000 <= ttl_ms <= 120000:
            raise ValueError("Invalid bridge TTL")
        return bool(await self._io(self.redis.eval(_RENEW, 1, fence.key, fence.value, ttl_ms)))

    async def revoke(self, fence):
        return bool(await self._io(self.redis.eval(_RELEASE, 1, fence.key, fence.value)))

    async def issue(self, fence, *, role, ttl_ms=15000):
        """Trusted authenticated issuer only; no raw user or connector keys stored."""
        if role not in ("client", "tunnel") or type(ttl_ms) is not int or not 100 <= ttl_ms <= 15000:
            raise ValueError("Invalid media ticket")
        token = secrets.token_urlsafe(32)
        raw = json.dumps({"fence": fence.value, "role": role}, separators=(",", ":"))
        if await self._io(self.redis.eval(_ISSUE, 2, fence.key, _ticket_key(token),
                                          fence.value, raw, ttl_ms)):
            return token
        return None

    async def consume(self, token):
        key = _ticket_key(token)
        if key is None:
            return None
        # GETDEL gives a single winner across nodes. A failed validation burns
        # the ticket. Do not replay a consume on uncertain transport outcomes.
        raw = await self._io(self.redis.getdel(key))
        if raw is None:
            return None
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("ascii")
            if len(raw) > 2048:
                return None
            data = json.loads(raw)
            if set(data) != {"fence", "role"} or data["role"] not in ("client", "tunnel"):
                return None
            fence = BridgeFence.parse(data["fence"])
        except (TypeError, ValueError, KeyError, AttributeError):
            return None
        started = time.monotonic()
        remaining = await self._io(self.redis.eval(_REMAINING, 1, fence.key, fence.value))
        if remaining <= 0:
            return None
        # Conservative local deadline; never extend a consumed grant.
        grant = SocketGrant(fence.business_id, fence.pbx_id, fence.session_id, fence.bridge_id,
                           data["role"], started + min(60, remaining / 1000), fence.value)
        return grant if grant.valid() else None

    async def authorize(self, grant):
        if not isinstance(grant, SocketGrant) or not grant.valid() or not grant.fence_value:
            return False
        try:
            fence = BridgeFence.parse(grant.fence_value)
            if (fence.business_id, fence.pbx_id, fence.session_id, fence.bridge_id) != (
                    grant.business_id, grant.pbx_id, grant.session_id, grant.bridge_id):
                return False
        except (ValueError, TypeError, AttributeError):
            return False
        current = await self._io(self.redis.get(fence.key))
        if isinstance(current, bytes):
            current = current.decode("ascii")
        return current == fence.value and grant.valid()


# Static multi-session tunnel tickets. Only trusted hosts may issue a bundle
# after authenticating the connector and each currently authorized bridge.
_ISSUE_BUNDLE = """
for i=1,#KEYS-1 do
    if redis.call('GET', KEYS[i]) ~= ARGV[i] then return 0 end
end
if redis.call('SET', KEYS[#KEYS], ARGV[#KEYS], 'NX', 'PX', ARGV[#KEYS+1]) then return 1 end
return 0
"""
_BUNDLE_REMAINING = """
local result = {}
for i=1,#KEYS do
    if redis.call('GET', KEYS[i]) ~= ARGV[i] then return {} end
    local ttl = redis.call('PTTL', KEYS[i])
    if ttl <= 0 then return {} end
    result[i] = ttl
end
return result
"""


def _bundle_fences(fences):
    fences = tuple(fences)
    if not 1 <= len(fences) <= 4 or any(not isinstance(f, BridgeFence) for f in fences):
        raise ValueError("Invalid tunnel bundle")
    if len({(f.business_id, f.pbx_id) for f in fences}) != 1 or len({f.session_id for f in fences}) != len(fences):
        raise ValueError("Tunnel bundle scope mismatch")
    return fences


class TunnelBundleStore(BridgeGrantStore):
    """Separate single-use ticket type; never accepted by single-socket consume()."""
    async def issue_bundle(self, fences, *, ttl_ms=15000):
        fences = _bundle_fences(fences)
        if type(ttl_ms) is not int or not 100 <= ttl_ms <= 15000:
            raise ValueError("Invalid media ticket TTL")
        token = secrets.token_urlsafe(32)
        values = [f.value for f in fences]
        keys = [f.key for f in fences] + [_ticket_key(token)]
        raw = json.dumps({"tunnel_bundle": values}, separators=(",", ":"))
        accepted = await self._io(self.redis.eval(
            _ISSUE_BUNDLE, len(keys), *keys, *values, raw, ttl_ms))
        return token if accepted == 1 else None

    async def remaining_bundle_ms(self, fences):
        fences = _bundle_fences(fences)
        started = time.monotonic()
        values = await self._io(self.redis.eval(_BUNDLE_REMAINING, len(fences),
            *(f.key for f in fences), *(f.value for f in fences)))
        if len(values) != len(fences):
            return None
        elapsed = int((time.monotonic() - started) * 1000) + 1
        return tuple(max(0, ttl - elapsed) for ttl in values)

    async def consume_bundle(self, token):
        key = _ticket_key(token)
        if key is None:
            return None
        raw = await self._io(self.redis.getdel(key))
        if raw is None:
            return None
        try:
            if not isinstance(raw, (str, bytes)) or len(raw) > 8192:
                return None
            data = json.loads(raw)
            if not isinstance(data, dict) or set(data) != {"tunnel_bundle"}:
                return None
            values = data["tunnel_bundle"]
            if not isinstance(values, list) or not 1 <= len(values) <= 4:
                return None
            fences = _bundle_fences(BridgeFence.parse(value) for value in values)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            return None
        started = time.monotonic()
        remaining = await self._io(self.redis.eval(_BUNDLE_REMAINING, len(fences),
            *(f.key for f in fences), *(f.value for f in fences)))
        if len(remaining) != len(fences):
            return None
        grants = tuple(SocketGrant(f.business_id, f.pbx_id, f.session_id, f.bridge_id,
            "tunnel", started + min(60, ttl / 1000), f.value)
            for f, ttl in zip(fences, remaining))
        return grants if all(grant.valid() for grant in grants) else None


class TunnelSessionStore(TunnelBundleStore):
    """Trusted host issues updates for one exact existing tunnel generation.

    The host must authenticate the connector and authorize the bridge before
    issuing. Tokens cannot be used on a replacement tunnel, even on its node.
    """
    async def issue_update(self, fence, lease, *, action, ttl_ms=15000):
        from app.services.telephony.distributed_ownership import MediaLease, ownership_key
        from app.services.telephony.distributed_routing import _owner
        if not isinstance(fence, BridgeFence) or not isinstance(lease, MediaLease):
            raise ValueError("Invalid update identity")
        if action not in ("add", "renew") or type(ttl_ms) is not int or not 100 <= ttl_ms <= 15000:
            raise ValueError("Invalid update action or TTL")
        if lease.key != ownership_key(fence.business_id, fence.pbx_id, "tunnel"):
            raise ValueError("Update scope mismatch")
        _owner(lease.owner)
        token = secrets.token_urlsafe(32)
        raw = json.dumps({"tunnel_update":action,"fence":fence.value,"owner":lease.owner},
                         separators=(",", ":"))
        result = await self._io(self.redis.eval(_ISSUE_BUNDLE,3,
            fence.key,lease.key,_ticket_key(token),fence.value,lease.owner,raw,ttl_ms))
        return token if result == 1 else None

    async def consume_update(self, token, lease, *, action):
        from app.services.telephony.distributed_ownership import MediaLease, ownership_key
        key = _ticket_key(token)
        if key is None or not isinstance(lease, MediaLease) or action not in ("add","renew"):
            return None
        raw = await self._io(self.redis.getdel(key))
        if raw is None:
            return None
        try:
            if not isinstance(raw,(str,bytes)) or len(raw)>2048:
                return None
            data = json.loads(raw)
            if (not isinstance(data,dict) or set(data)!={"tunnel_update","fence","owner"}
                    or data["tunnel_update"]!=action or data["owner"]!=lease.owner):
                return None
            fence = BridgeFence.parse(data["fence"])
            if lease.key != ownership_key(fence.business_id,fence.pbx_id,"tunnel"):
                return None
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            return None
        started = time.monotonic()
        remaining = await self._io(self.redis.eval(_BUNDLE_REMAINING,2,
            fence.key,lease.key,fence.value,lease.owner))
        if len(remaining)!=2:
            return None
        # Tunnel lease is independently renewed by the supervisor. Limit the
        # grant to the bridge TTL; every media operation still checks the lease.
        grant = SocketGrant(fence.business_id,fence.pbx_id,fence.session_id,
            fence.bridge_id,"tunnel",started+min(60,remaining[0]/1000),fence.value)
        return grant if grant.valid() else None
