"""Compose exact local media observation and fresh DB credentials for rehearsal.

The host owns one instance per observed bridge; no live route constructs this
adapter yet. Database work is read-only and bounded to one outstanding worker.
A timed-out thread cannot renew a fence or perform a PBX action.
"""
from __future__ import annotations

import asyncio

from sqlalchemy import text

from app.services.telephony.gateway_credentials import validate_credentials
from app.services.telephony.gateway_lifecycle import BridgeLifecycleCoordinator


class CredentialBoundLifecycle:
    def __init__(self, hub, capture, client, connector, store, session_factory,
                 *, ttl_ms=15000, check_timeout=1.0):
        observation = capture[0]
        if client.observation != observation or connector.observation != observation:
            raise ValueError("Credential scope differs from media observation")
        self.hub = hub
        self.capture = capture
        self.client = client
        self.connector = connector
        self.session_factory = session_factory
        self._pending = None
        self._closed = False
        self.coordinator = BridgeLifecycleCoordinator(
            store, self.validate, ttl_ms=ttl_ms, check_timeout=check_timeout, capacity=1)

    def _db_check(self, observation, fence):
        # Each invocation owns a fresh session, no ORM objects escape the worker.
        with self.session_factory() as db:
            if db.get_bind().dialect.name != "postgresql":
                return False
            db.execute(text("SET TRANSACTION READ ONLY"))
            db.execute(text("SET LOCAL statement_timeout = '750ms'"))
            db.execute(text("SET LOCAL lock_timeout = '250ms'"))
            return validate_credentials(db, observation, fence, self.client, self.connector)

    @staticmethod
    def _consume_result(task):
        if not task.cancelled():
            task.exception()

    async def validate(self, observation, fence):
        if (self._closed or observation != self.capture[0]
                or not self.hub.active_bridge_capture_is_current(self.capture)):
            return False
        if self._pending is not None and not self._pending.done():
            # Do not launch unlimited threads after an asyncio timeout.
            return False
        task = asyncio.create_task(asyncio.to_thread(self._db_check, observation, fence))
        self._pending = task
        task.add_done_callback(self._consume_result)
        result = await asyncio.shield(task)
        return (result is True and not self._closed
                and self.hub.active_bridge_capture_is_current(self.capture))

    async def activate(self):
        return await self.coordinator.activate(self.capture[0])

    async def on_media_change(self, handle):
        """Optional explicit post-mutation callback; no PBX command is sent."""
        if not self.hub.active_bridge_capture_is_current(self.capture):
            return await self.coordinator.end(handle)
        return False

    async def close(self):
        self._closed = True
        await self.coordinator.close()
        # A read-only DB worker may outlive cancellation, but its result will
        # not authorize anything; the host must ensure bounded DB pool/driver.
