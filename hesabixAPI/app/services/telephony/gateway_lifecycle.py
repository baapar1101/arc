"""Candidate bridge lifecycle coordination, not mounted in production.

A trusted observer supplies an actual active bridge identity, and a trusted
validator checks current DB authorization and the exact observed media bridge.
A newly generated authorization UUID is distinct from the observed bridge ID.
No auto-recovery or PBX action. All operations are single-event-loop.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import time
import uuid

from app.services.telephony.gateway_grants import BridgeFence
from app.services.telephony.distributed_gateway import GatewayUnavailable


@dataclass(frozen=True)
class BridgeObservation:
    business_id: int
    pbx_id: int
    session_id: str
    call_id: int
    user_id: int
    bridge_id: str
    audio_uuid: str

    def __post_init__(self):
        # Also validates scope, call and user.
        BridgeFence(self.business_id, self.pbx_id, self.session_id,
                    self.call_id, self.user_id, self.bridge_id)
        if str(uuid.UUID(self.audio_uuid)) != self.audio_uuid:
            raise ValueError("Noncanonical AudioSocket identity")

    def new_fence(self):
        return BridgeFence(self.business_id, self.pbx_id, self.session_id,
                           self.call_id, self.user_id, str(uuid.uuid4()))


@dataclass(frozen=True, eq=False)
class BridgeHandle:
    observation: BridgeObservation
    fence: BridgeFence


class BridgeLifecycleCoordinator:
    """Explicit activation, periodic revalidation, generation-specific cleanup.

    The caller owns the Redis client and the validator, which must be read-only,
    cancellation-safe and use fresh authoritative state. The caller must run
    tick periodically or run() as an owned task. A timed-out validator cannot
    authorize media. Do not use this object for legacy PBX commands.
    """
    def __init__(self, store, validate, *, ttl_ms=15000, check_timeout=1.0, capacity=4):
        if type(ttl_ms) is not int or not 5000 <= ttl_ms <= 30000:
            raise ValueError("Invalid lifecycle TTL")
        if not 0 < check_timeout <= 1 or type(capacity) is not int or not 1 <= capacity <= 4:
            raise ValueError("Invalid lifecycle bounds")
        self.store = store
        self.validate = validate
        self.ttl_ms = ttl_ms
        self.check_timeout = check_timeout
        self.capacity = capacity
        self._lock = asyncio.Lock()
        self._handles = {}
        self._closed = False
        self._stop = asyncio.Event()
        self._running = False

    def current(self, handle):
        item = self._handles.get(handle.fence.key)
        return (not self._closed and item is not None and item[0] is handle
                and time.monotonic() < item[1])

    def remaining_ms(self, handle):
        if not self.current(handle):
            return 0
        return max(0, int((self._handles[handle.fence.key][1] - time.monotonic()) * 1000))

    async def _valid(self, handle):
        try:
            async with asyncio.timeout(self.check_timeout):
                return await self.validate(handle.observation, handle.fence) is True
        except Exception:
            return False

    async def _remove(self, handle):
        item = self._handles.get(handle.fence.key)
        if item is None or item[0] is not handle:
            return False
        self._handles.pop(handle.fence.key)
        # Redis errors are not a successful revoke. The short TTL is a backstop.
        return await self.store.revoke(handle.fence)

    async def activate(self, observation):
        if not isinstance(observation, BridgeObservation):
            raise ValueError("Trusted bridge observation required")
        handle = BridgeHandle(observation, observation.new_fence())
        async with self._lock:
            if self._closed:
                raise GatewayUnavailable("Lifecycle coordinator closed")
            if len(self._handles) >= self.capacity or handle.fence.key in self._handles:
                return None
            if not await self._valid(handle):
                return None
            started = time.monotonic()
            try:
                if not await self.store.claim(handle.fence, ttl_ms=self.ttl_ms):
                    return None
                self._handles[handle.fence.key] = (handle, started + self.ttl_ms / 1000)
                if not await self._valid(handle) or not self.current(handle):
                    await self._remove(handle)
                    return None
                return handle
            except BaseException:
                self._handles.pop(handle.fence.key, None)
                # The claim could have committed before a lost response.
                try:
                    await self.store.revoke(handle.fence)
                except Exception:
                    pass
                raise

    async def confirm_current(self,handle):
        """Fresh serialized check for recovery; never claims or renews a fence."""
        async with self._lock:
            return bool(self.current(handle) and await self._valid(handle) and self.current(handle))

    async def issue(self, handle, *, authorize):
        """Host supplies a fresh credential check returning the permitted role."""
        async with self._lock:
            if not self.current(handle):
                return None
            if not await self._valid(handle):
                await self._remove(handle)
                return None
            async with asyncio.timeout(self.check_timeout):
                role = await authorize(handle.fence)
            if role not in ("client", "tunnel") or not self.current(handle):
                return None
            if not await self._valid(handle) or not self.current(handle):
                await self._remove(handle)
                return None
            return await self.store.issue(handle.fence, role=role)

    async def tick(self):
        try:
            async with self._lock:
                if self._closed:
                    return
                for handle, _ in list(self._handles.values()):
                    if not self.current(handle) or not await self._valid(handle) or not self.current(handle):
                        await self._remove(handle)
                        continue
                    started = time.monotonic()
                    if not await self.store.renew(handle.fence, ttl_ms=self.ttl_ms):
                        self._handles.pop(handle.fence.key, None)
                        continue
                    if not self.current(handle):
                        await self._remove(handle)
                        continue
                    self._handles[handle.fence.key] = (handle, started + self.ttl_ms / 1000)
        except BaseException:
            # Release the lifecycle lock before closing. A failed renewal may
            # have committed remotely; do not keep a locally ready generation.
            await self.close()
            raise

    async def end(self, handle):
        async with self._lock:
            return await self._remove(handle)

    async def run(self):
        if self._running or self._closed:
            raise GatewayUnavailable("Lifecycle coordinator cannot start")
        self._running = True
        try:
            while not self._stop.is_set():
                await self.tick()
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=1)
                except TimeoutError:
                    pass
        finally:
            await self.close()

    async def close(self):
        self._stop.set()
        async with self._lock:
            self._closed = True
            handles = [item[0] for item in self._handles.values()]
            self._handles.clear()
            results = await asyncio.gather(
                *(self.store.revoke(handle.fence) for handle in handles),
                return_exceptions=True)
            if any(isinstance(result, BaseException) for result in results):
                raise GatewayUnavailable("Bridge revocation unconfirmed; wait for TTL")
