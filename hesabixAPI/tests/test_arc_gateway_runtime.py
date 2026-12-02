"""Integrated runtime with real TLS Redis/ASGI, synthetic LISTEN and call evidence."""
import asyncio
import os
import socket
import uuid
from types import SimpleNamespace

import pytest
from starlette.websockets import WebSocket

from app.services.telephony.distributed_gateway import MediaGateway, GatewayUnavailable
from app.services.telephony.gateway_supervisor import GatewaySupervisor
from app.services.telephony.gateway_grants import BridgeGrantStore
from app.services.telephony.gateway_lifecycle import BridgeLifecycleCoordinator, BridgeObservation
from app.services.telephony.gateway_revocation_events import CHANNEL, MARKER
from app.services.telephony.gateway_runtime import IntegratedMediaRuntime, build_rehearsal_app
from tests.test_arc_media_gateway import ready_client

pytestmark = pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1",
                                reason="disposable TLS Redis only")


class Listener:
    """Socketpair drives real asyncio FD readiness; NOT a PostgreSQL connection."""
    autocommit = True

    def __init__(self):
        self.read, self.write = socket.socketpair()
        self.read.setblocking(False)
        self.notifies = []
        self.closed = False
        self.broken = False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, statement):
        assert statement == "LISTEN " + CHANNEL

    def fileno(self):
        return self.read.fileno()

    def poll(self):
        if self.broken:
            raise ConnectionError("synthetic listener loss")
        try:
            if self.read.recv(4096):
                self.notifies.append(SimpleNamespace(channel=CHANNEL,payload=MARKER))
        except BlockingIOError:
            pass

    def signal(self):
        self.write.sendall(b"x")

    def close(self):
        self.closed = True
        self.read.close()
        self.write.close()


class Hub:
    callback = None
    def attach_authorization_wakeup(self, callback):
        assert self.callback is None
        self.callback = callback
    def detach_authorization_wakeup(self, callback):
        assert self.callback is callback
        self.callback = None


class Host:
    def __init__(self, hub, store, *, valid=True):
        self.hub = hub
        self.valid = valid
        self.observation = BridgeObservation(uuid.uuid4().int % (2**30)+1,1,
            str(uuid.uuid4()),123,45,str(uuid.uuid4()),str(uuid.uuid4()))
        async def check(obs,fence):
            return self.valid
        self.coordinator = BridgeLifecycleCoordinator(store,check,capacity=1)
    async def activate(self):
        return await self.coordinator.activate(self.observation)
    async def close(self):
        await self.coordinator.close()


class Peer:
    def __init__(self,runtime,token):
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()
        self.incoming.put_nowait({"type":"websocket.connect"})
        ws = WebSocket({"type":"websocket","path":"/media/rehearsal","headers":[]},
                        self.incoming.get,self.outgoing.put)
        self.task = asyncio.create_task(runtime.serve(ws))
        self.token = token

    async def receive(self):
        return await asyncio.wait_for(self.outgoing.get(),timeout=5)

    async def connect(self):
        assert (await self.receive())["type"] == "websocket.accept"
        await self.incoming.put({"type":"websocket.receive","text":self.token})
        return await self.receive()

    async def dispose(self):
        if not self.task.done():
            self.task.cancel()
        await asyncio.gather(self.task,return_exceptions=True)


async def wait_until(predicate):
    for _ in range(300):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Expected runtime transition not observed")


def test_runtime_revokes_grants_and_closes_sockets_on_listener_failure():
    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),Hub(),Listener()
        host = Host(hub,store)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[host],listener_connection=listener)
        peers = []
        try:
            # Factory has no issuer endpoint or global app singleton.
            app = build_rehearsal_app(runtime)
            assert {route.path for route in app.routes} == {"/healthz","/media/rehearsal"}
            assert not runtime.health()["ready"]
            await runtime.start()
            assert runtime.health()["ready"]
            assert runtime.health()["active_bridges"] == 1
            assert runtime.health()["production_ready"] is False
            with pytest.raises(GatewayUnavailable):
                await runtime.start()
            assert runtime.ready
            handle = runtime.handle_for(host)
            assert handle
            async def client_role(fence):
                return "client"
            async def tunnel_role(fence):
                return "tunnel"
            token = await runtime.issue(handle,authorize=client_role)
            tunnel_token = await runtime.issue(handle,authorize=tunnel_role)
            assert token and tunnel_token
            client,tunnel = Peer(runtime,token),Peer(runtime,tunnel_token)
            peers.extend([client,tunnel])
            assert (await client.connect())["type"] == "websocket.send"
            assert (await tunnel.connect())["type"] == "websocket.send"
            frame = b"\x01\x00"*160
            await client.incoming.put({"type":"websocket.receive","bytes":frame})
            assert (await tunnel.receive())["bytes"] == frame
            # Failure of the listener ends the runtime, not just its own loop.
            listener.broken = True
            listener.signal()
            await wait_until(lambda: not runtime.ready)
            await wait_until(lambda: runtime.health()["state"] == "failed")
            assert hub.callback is None and listener.closed
            assert await redis.get(handle.fence.key) is None
            assert runtime.health()["active_sockets"] == 0
            assert runtime.handle_for(host) is None
            assert await runtime.issue(handle,authorize=client_role) is None
        finally:
            await runtime.close()
            for peer in peers:
                await peer.dispose()
            await redis.aclose()
    asyncio.run(scenario())


def test_runtime_partial_start_revokes_already_claimed_bridge():
    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),Hub(),Listener()
        first,second = Host(hub,store),Host(hub,store,valid=False)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[first,second],listener_connection=listener)
        try:
            with pytest.raises(GatewayUnavailable):
                await runtime.start()
            assert runtime.health()["state"] == "failed"
            assert not runtime.ready and hub.callback is None and listener.closed
            assert await redis.get(first.observation.new_fence().key) is None
            assert await redis.get(second.observation.new_fence().key) is None
        finally:
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())


def test_local_event_rechecks_current_authorization_without_runtime_restart():
    async def scenario():
        redis = await ready_client()
        store,hub,listener = BridgeGrantStore(redis),Hub(),Listener()
        host = Host(hub,store)
        runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
            store=store,hub=hub,hosts=[host],listener_connection=listener)
        try:
            await runtime.start()
            handle = runtime.handle_for(host)
            async def client_role(fence):
                return "client"
            token = await runtime.issue(handle,authorize=client_role)
            assert token
            host.valid = False
            hub.callback()
            await wait_until(lambda: runtime.handle_for(host) is None)
            # Local authority is invalidated before compare-delete completes.
            for _ in range(200):
                if await redis.get(handle.fence.key) is None:
                    break
                await asyncio.sleep(0.01)
            else:
                raise AssertionError("Remote fence was not revoked")
            assert await store.consume(token) is None
            host.valid = True
            assert runtime.handle_for(host) is None
            assert runtime.ready
            await runtime.close()
            assert runtime.health()["state"] == "closed"
        finally:
            await runtime.close()
            await redis.aclose()
    asyncio.run(scenario())
