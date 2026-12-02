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
