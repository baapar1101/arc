"""Lifecycle coordinator tests on disposable TLS Redis; synthetic media only."""
import asyncio
from dataclasses import replace
import os
import uuid

import pytest

from app.services.telephony.gateway_grants import BridgeGrantStore
from app.services.telephony.gateway_lifecycle import BridgeLifecycleCoordinator, BridgeObservation
from app.services.telephony.distributed_gateway import GatewayUnavailable
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


def observation():
    return BridgeObservation(uuid.uuid4().int % (2**30)+1,1,str(uuid.uuid4()),
        123,45,str(uuid.uuid4()),str(uuid.uuid4()))


async def allow(obs, fence):
    return True


async def client_role(fence):
    return "client"


def test_lifecycle_revalidates_and_revokes_without_reopening():
    async def scenario():
        redis = await ready_client()
        store = BridgeGrantStore(redis)
        valid = True
        async def validate(obs, fence):
            return valid
        coordinator = BridgeLifecycleCoordinator(store,validate,ttl_ms=5000)
        obs = observation()
        try:
            handle = await coordinator.activate(obs)
            assert handle and coordinator.current(handle)
            assert handle.fence.bridge_id != obs.bridge_id
            assert await coordinator.activate(obs) is None
            token = await coordinator.issue(handle,authorize=client_role)
            grant = await store.consume(token)
            assert grant and await store.authorize(grant)
            worker = asyncio.create_task(coordinator.run())
            try:
                await asyncio.sleep(5.2)
                assert coordinator.current(handle)
                assert await redis.get(handle.fence.key)==handle.fence.value
                pending = await coordinator.issue(handle,authorize=client_role)
                valid = False
                for _ in range(40):
                    if not coordinator.current(handle):
                        break
                    await asyncio.sleep(0.05)
                assert not coordinator.current(handle)
                assert await redis.get(handle.fence.key) is None
                assert not await store.authorize(grant)
                assert await store.consume(pending) is None
                assert await coordinator.issue(handle,authorize=client_role) is None
                valid = True
                await asyncio.sleep(1.1)
                assert await redis.get(handle.fence.key) is None
            finally:
                await coordinator.close()
                await asyncio.wait_for(worker,timeout=5)
        finally:
            await coordinator.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_stale_handle_cannot_revoke_replacement_and_failed_claim_is_quarantined():
    async def scenario():
        a,b = await ready_client(),await ready_client()
        first,second = BridgeGrantStore(a),BridgeGrantStore(b)
        obs = observation()
        coordinator = BridgeLifecycleCoordinator(first,allow)
        try:
            handle = await coordinator.activate(obs)
            assert handle
            assert await second.revoke(handle.fence)
            replacement = obs.new_fence()
            assert await second.claim(replacement)
            await coordinator.tick()
            assert not coordinator.current(handle)
            assert not await coordinator.end(handle)
            assert await a.get(replacement.key) == replacement.value
            assert await coordinator.activate(obs) is None
            assert await second.revoke(replacement)

            checks = 0
            async def changed(obs, fence):
                nonlocal checks
                checks += 1
                return checks == 1
            other = BridgeLifecycleCoordinator(first,changed)
            try:
                assert await other.activate(obs) is None
                assert await a.get(replacement.key) is None
            finally:
                await other.close()
        finally:
            await coordinator.close()
            await a.aclose()
            await b.aclose()
    asyncio.run(scenario())


def test_validator_error_and_shutdown_fail_closed():
    async def scenario():
        redis = await ready_client()
        broken = False
        async def validate(obs, fence):
            if broken:
                raise RuntimeError("synthetic DB outage")
            return True
        coordinator = BridgeLifecycleCoordinator(BridgeGrantStore(redis),validate)
        try:
            first = await coordinator.activate(observation())
            second = await coordinator.activate(observation())
            assert first and second
            broken = True
            await coordinator.tick()
            for handle in (first,second):
                assert not coordinator.current(handle)
                assert await redis.get(handle.fence.key) is None
            broken = False
            third = await coordinator.activate(observation())
            assert third
            await coordinator.close()
            assert not coordinator.current(third)
            assert await redis.get(third.fence.key) is None
            with pytest.raises(GatewayUnavailable):
                await coordinator.activate(observation())
        finally:
            await coordinator.close()
            await redis.aclose()
    asyncio.run(scenario())
