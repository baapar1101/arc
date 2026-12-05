"""Async, fail-closed candidate media gateway. Not connected to live endpoints.

Only a trusted dedicated non-evicting Redis primary is supported. A caller must
authenticate connections before binding, enforce current bridge identity and
check the exact local binding immediately before delivery. No PBX operations.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import time
import uuid

from app.services.telephony.distributed_ownership import MediaLease, ownership_key, bridge_fence_key, _RENEW, _RELEASE
from app.services.telephony.distributed_routing import MediaPacket, node_channel, _keys, _owner, _PUBLISH


_PUBLISH_FENCED = """
if redis.call('GET', KEYS[3]) ~= ARGV[5] then return -1 end
""" + _PUBLISH


@dataclass(frozen=True, eq=False)
class Binding:
    lease: MediaLease
    connection: object
    recoverable: bool = False


@dataclass(frozen=True)
class Delivery:
    binding: Binding
    packet: MediaPacket
    received_at: float = field(default_factory=time.monotonic)


class GatewayUnavailable(RuntimeError):
    pass


class MediaGateway:
    """A single-event-loop adapter; explicit start, pump, renewal and shutdown.

    Redis failures/cancellation invalidate every local binding. Redis may still
    have committed an interrupted command; TTL handles orphan leases. A failed
    gateway cannot be restarted with its old generation.
    """
    def __init__(self, redis_client, *, ttl_ms=30000, io_timeout=2.0):
        if type(ttl_ms) is not int or not 5000 <= ttl_ms <= 120000:
            raise ValueError("Invalid gateway lease duration")
        if not 0 < io_timeout <= 2 or ttl_ms <= 2000 * io_timeout:
            raise ValueError("Invalid gateway I/O timeout")
        self.redis = redis_client
        self.node_id = str(uuid.uuid4())
        self.channel = node_channel(self.node_id)
        self.ttl_ms = ttl_ms
        self.io_timeout = io_timeout
        self._lock = asyncio.Lock()
        self._receive_lock = asyncio.Lock()
        self._bindings = {}  # key -> (exact binding, conservative local deadline)
        self._sub = None
        self._state = "new"

    def _invalidate(self):
        self._state = "failed"
        # Preserve known lease identities for compare-delete at shutdown.
        # is_current() rejects all of them immediately.

    def _require_ready(self):
        if self._state != "ready":
            raise GatewayUnavailable("Media gateway not ready")

    def is_current(self, binding):
        if self._state != "ready":
            return False
        item = self._bindings.get(binding.lease.key)
        return bool(item and item[0] is binding and time.monotonic() < item[1])

    async def _io(self, awaitable):
        try:
            async with asyncio.timeout(self.io_timeout):
                return await awaitable
        except asyncio.CancelledError:
            self._invalidate()
            raise
        except Exception:
            self._invalidate()
            raise GatewayUnavailable("Media Redis operation failed") from None

    async def start(self):
        async with self._lock:
            if self._state != "new":
                raise GatewayUnavailable("Media gateway cannot be restarted")
            self._sub = self.redis.pubsub()
            await self._io(self._sub.subscribe(self.channel))
            ack = await self._io(self._sub.get_message(timeout=self.io_timeout))
            if not ack or ack.get("type") != "subscribe" or ack.get("channel") not in (self.channel, self.channel.encode()):
                self._invalidate()
                raise GatewayUnavailable("Media subscription not confirmed")
            self._state = "ready"

    async def bind(self, business_id, pbx_id, kind, connection, session_id=None, *, recoverable=False):
        if type(recoverable) is not bool or (recoverable and kind!="client"):
            raise ValueError("Only explicitly scoped client leases may recover")
        key = ownership_key(business_id, pbx_id, kind, session_id)
        async with self._lock:
            self._require_ready()
            # Remove locally expired handles before admitting another binding.
            for old_key, (_, deadline) in list(self._bindings.items()):
                if time.monotonic() >= deadline:
                    self._bindings.pop(old_key, None)
            if key in self._bindings or len(self._bindings) >= 64:
                return None
            owner = self.node_id + ":" + uuid.uuid4().hex
            started = time.monotonic()
            if not await self._io(self.redis.set(key, owner, nx=True, px=self.ttl_ms)):
                return None
            binding = Binding(MediaLease(key, owner), connection, recoverable)
            self._bindings[key] = (binding, started + self.ttl_ms / 1000)
            self._require_ready()  # subscription failure may race the SET reply
            return binding

    async def renew(self, binding):
        async with self._lock:
            self._require_ready()
            if not self.is_current(binding):
                return False
            started = time.monotonic()
            lease = binding.lease
            if not await self._io(self.redis.eval(_RENEW, 1, lease.key, lease.owner, self.ttl_ms)):
                self._bindings.pop(lease.key, None)
                return False
            # Do not extend a locally expired generation even if Redis replied late.
            if not self.is_current(binding):
                if self.ready:
                    self._bindings.pop(lease.key, None)
                return False
            self._bindings[lease.key] = (binding, started + self.ttl_ms / 1000)
            return True

    @property
    def ready(self):
        return self._state == "ready"

    async def renew_all(self):
        """Renew a bounded set in one Redis roundtrip, never resurrect expired handles."""
        async with self._lock:
            self._require_ready()
            started = time.monotonic()
            items = list(self._bindings.values())
            if any(deadline <= started and not b.recoverable for b,deadline in items):
                self._state = "failed"
                return False
            # Never renew an expired local generation. Opt-in client bindings
            # may be isolated, but their old remote owner expires naturally.
            for b,deadline in items:
                if deadline<=started:
                    self._bindings.pop(b.lease.key,None)
            items = [(b,deadline) for b,deadline in items if deadline>started]
            if not items:
                # Also check command-side connectivity when no socket is bound.
                if not await self._io(self.redis.ping()):
                    self._state = "failed"
                    return False
                return self.ready
            async with self.redis.pipeline(transaction=False) as pipe:
                for binding, _ in items:
                    pipe.eval(_RENEW, 1, binding.lease.key, binding.lease.owner, self.ttl_ms)
                results = await self._io(pipe.execute())
            if (not self.ready or len(results)!=len(items)
                    or any(result not in (0,1) for result in results)):
                self._state = "failed"
                return False
            now = time.monotonic()
            for (binding,deadline),result in zip(items,results):
                if result!=1 or deadline<=now:
                    if not binding.recoverable:
                        self._state = "failed"
                        return False
                    # Confirmed owner mismatch or expired local authority.
                    # No overwrite, compare-delete of a replacement, or reuse.
                    self._bindings.pop(binding.lease.key,None)
                    continue
                self._bindings[binding.lease.key] = (binding,started+self.ttl_ms/1000)
            return True

    async def unbind(self, binding):
        async with self._lock:
            self._require_ready()
            item = self._bindings.get(binding.lease.key)
            if not item or item[0] is not binding:
                return False
            self._bindings.pop(binding.lease.key, None)
            return bool(await self._io(self.redis.eval(
                _RELEASE, 1, binding.lease.key, binding.lease.owner)))

    async def publish(self, binding, *, business_id, pbx_id, session_id,
                      direction, kind, payload, bridge_id=None, fence_value=None):
        source_key, target_key = _keys(business_id, pbx_id, session_id, direction)
        async with self._lock:
            self._require_ready()
            if not self.is_current(binding) or binding.lease.key != source_key:
                return False
            target = await self._io(self.redis.get(target_key))
            if target is None:
                return False
            try:
                if isinstance(target, bytes):
                    target = target.decode("ascii")
                _owner(target)
            except (ValueError, UnicodeError):
                self._invalidate()
                raise GatewayUnavailable("Invalid media owner in Redis") from None
            packet = MediaPacket(business_id, pbx_id, session_id, direction,
                                 binding.lease.owner, _owner(target), kind, payload, bridge_id)
            raw = packet.encode()
            if not self.is_current(binding):
                return False
            if fence_value is not None:
                if bridge_id is None:
                    return False
                # Same Redis primary: check both socket leases and the exact
                # bridge authority in the same operation that publishes.
                count = await self._io(self.redis.eval(_PUBLISH_FENCED, 3,
                    source_key, target_key, bridge_fence_key(business_id, pbx_id, session_id),
                    binding.lease.owner, target, node_channel(target.split(":")[0]), raw, fence_value))
            else:
                count = await self._io(self.redis.eval(_PUBLISH, 2, source_key, target_key,
                    binding.lease.owner, target, node_channel(target.split(":")[0]), raw))
            return count > 0 and self.is_current(binding)

    async def receive(self):
        """Pump one bounded message. Return a validated binding, not a socket write."""
        # Pub/Sub owns its connection. Idle reads must not block publication,
        # admission or renewal. Only one poll may access the subscription.
        async with self._receive_lock:
            self._require_ready()
            message = await self._io(self._sub.get_message(timeout=0.1))
            self._require_ready()
            received_at = time.monotonic()
            if message is None:
                return None
            if message.get("type") != "message" or message.get("channel") not in (self.channel, self.channel.encode()):
                # A second subscription ACK may indicate a disconnected stream.
                self._invalidate()
                raise GatewayUnavailable("Unexpected media subscription event")
            async with self._lock:
                self._require_ready()
                try:
                    packet = MediaPacket.decode(message.get("data"))
                    source_key, target_key = packet.keys()
                except ValueError:
                    return None
                item = self._bindings.get(target_key)
                if not item:
                    return None
                binding = item[0]
                if not self.is_current(binding) or packet.target_owner != binding.lease.owner:
                    return None
                owners = await self._io(self.redis.mget([source_key, target_key]))
                owners = [v.decode("ascii") if isinstance(v, bytes) else v for v in owners]
                if owners != [packet.source_owner, packet.target_owner] or not self.is_current(binding):
                    return None
                return Delivery(binding, packet, received_at)

    async def revalidate(self, delivery, *, fence_value=None):
        """Recheck both lease generations immediately before a consumer write."""
        async with self._lock:
            self._require_ready()
            binding, packet = delivery.binding, delivery.packet
            source_key, target_key = packet.keys()
            if (not self.is_current(binding) or binding.lease.key != target_key
                    or binding.lease.owner != packet.target_owner):
                return False
            keys = [source_key, target_key]
            expected = [packet.source_owner, packet.target_owner]
            if fence_value is not None:
                if packet.bridge_id is None:
                    return False
                keys.append(bridge_fence_key(packet.business_id, packet.pbx_id, packet.session_id))
                expected.append(fence_value)
            owners = await self._io(self.redis.mget(keys))
            owners = [v.decode("ascii") if isinstance(v, bytes) else v for v in owners]
            return owners == expected and self.is_current(binding)

    async def close(self):
        """Stop admission first; best-effort bounded compare-and-delete."""
        # Lock order matches receive(): subscription, then ownership.
        # Never close a Pub/Sub connection while another task is reading it.
        async with self._receive_lock, self._lock:
            bindings = [item[0] for item in self._bindings.values()]
            self._bindings.clear()
            self._state = "closed"
            try:
                if bindings:
                    async with asyncio.timeout(self.io_timeout):
                        async with self.redis.pipeline(transaction=False) as pipe:
                            for binding in bindings:
                                pipe.eval(_RELEASE, 1, binding.lease.key, binding.lease.owner)
                            await pipe.execute()
            except Exception:
                pass  # Orphan leases expire; never delete another generation.
            finally:
                if self._sub is not None:
                    try:
                        async with asyncio.timeout(self.io_timeout):
                            await self._sub.aclose()
                    except Exception:
                        pass
                    self._sub = None
