"""Supervised synthetic gateway lifecycle. No production endpoints or PBX actions."""
from __future__ import annotations

import asyncio
from collections import deque
import time

from app.services.telephony.distributed_gateway import GatewayUnavailable


class GatewaySupervisor:
    """Owns one gateway generation and one receive/renewal task.

    The caller owns the Redis client and must close it after supervisor.close().
    Delivery is pull-based, bounded and short-lived. No detached socket writers,
    automatic rebind, or fallback. A lost lease fails the whole generation.
    """
    def __init__(self, gateway, *, queue_limit=32, max_age=0.25):
        if type(queue_limit) is not int or not 1 <= queue_limit <= 128:
            raise ValueError("Invalid media queue limit")
        if not 0 < max_age <= 0.5:
            raise ValueError("Invalid media delivery age")
        self.gateway = gateway
        self.queue_limit = queue_limit
        self.max_age = max_age
        self.renew_interval = gateway.ttl_ms / 3000
        self._queue = deque(maxlen=queue_limit)
        self._state = "new"
        self._task = None
        self._stop = asyncio.Event()
        self._closed = asyncio.Event()
        self._lifecycle = asyncio.Lock()
        self.dropped = 0

    @property
    def ready(self):
        return self._state == "running" and self.gateway.ready and self._task is not None and not self._task.done()

    def is_current(self, binding):
        return self.ready and self.gateway.is_current(binding)

    def _require_ready(self):
        if not self.ready:
            raise GatewayUnavailable("Media supervisor unavailable")

    async def start(self):
        async with self._lifecycle:
            if self._state != "new":
                raise GatewayUnavailable("Media supervisor cannot be restarted")
            try:
                await self.gateway.start()
            except BaseException:
                self._state = "failed"
                await self.gateway.close()
                self._closed.set()
                raise
            self._state = "running"
            self._task = asyncio.create_task(self._run(), name="arc-media-supervisor")

    async def bind(self, *args, **kwargs):
        self._require_ready()
        binding = await self.gateway.bind(*args, **kwargs)
        if binding is not None and not self.is_current(binding):
            return None
        return binding

    async def publish(self, binding, **kwargs):
        self._require_ready()
        if not self.is_current(binding):
            return False
        result = await self.gateway.publish(binding, **kwargs)
        return result and self.is_current(binding)

    async def unbind(self, binding):
        self._require_ready()
        return await self.gateway.unbind(binding)

    def take(self):
        """Return one locally current delivery; consumer must recheck before write."""
        if not self.ready:
            self._queue.clear()
            return None
        while self._queue:
            arrived, delivery = self._queue.popleft()
            if time.monotonic() - arrived <= self.max_age and self.is_current(delivery.binding):
                return delivery
            self.dropped += 1
        return None

    def take_for(self, binding):
        """Select one exact socket's delivery without consuming other sockets' frames."""
        if not self.is_current(binding):
            return None
        retained = deque(maxlen=self.queue_limit)
        selected = None
        now = time.monotonic()
        while self._queue:
            arrived, delivery = self._queue.popleft()
            if now - arrived > self.max_age or not self.is_current(delivery.binding):
                self.dropped += 1
            elif selected is None and delivery.binding is binding:
                selected = delivery
            else:
                retained.append((arrived, delivery))
        self._queue = retained
        return selected

    async def revalidate(self, delivery, *, fence_value=None):
        self._require_ready()
        if (not self.is_current(delivery.binding)
                or time.monotonic() - delivery.received_at > self.max_age):
            return False
        result = await self.gateway.revalidate(delivery, fence_value=fence_value)
        return (result and self.is_current(delivery.binding)
                and time.monotonic() - delivery.received_at <= self.max_age)

    async def _run(self):
        next_renew = time.monotonic() + self.renew_interval
        try:
            while not self._stop.is_set():
                if not self.gateway.ready:
                    raise GatewayUnavailable("Media gateway lost readiness")
                if time.monotonic() >= next_renew:
                    started = time.monotonic()
                    if not await self.gateway.renew_all():
                        raise GatewayUnavailable("Media lease renewal not confirmed")
                    next_renew = started + self.renew_interval
                delivery = await self.gateway.receive()
                if self._stop.is_set():
                    break
                if delivery is not None and self.is_current(delivery.binding):
                    if len(self._queue) == self.queue_limit:
                        self.dropped += 1
                    self._queue.append((time.monotonic(), delivery))
                # Give other connection tasks a chance even with a full Pub/Sub stream.
                await asyncio.sleep(0)
        except asyncio.CancelledError:
            if not self._stop.is_set():
                self._state = "failed"
            raise
        except Exception:
            self._state = "failed"
        finally:
            if self._state == "running":
                self._state = "stopping"
            self._queue.clear()
            try:
                await self.gateway.close()
            finally:
                if self._state != "failed":
                    self._state = "closed"
                self._closed.set()

    async def wait_closed(self):
        await self._closed.wait()

    async def close(self):
        """Stop admission and drain no queued media; cancel a stuck worker."""
        async with self._lifecycle:
            self._stop.set()
            self._queue.clear()
            if self._state == "running":
                self._state = "stopping"
            if self._task is None:
                try:
                    await self.gateway.close()
                finally:
                    self._state = "closed"
                    self._closed.set()
                return
            if not self._task.done():
                done, _ = await asyncio.wait({self._task}, timeout=2 * self.gateway.io_timeout + 1)
                if not done:
                    self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            # A task cancelled before its first instruction has no finally block.
            if not self._closed.is_set():
                try:
                    await self.gateway.close()
                finally:
                    self._state = "closed"
                    self._closed.set()
