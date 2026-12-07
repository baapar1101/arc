"""Single-generation, dependency-injected media runtime for isolated rehearsal.

Not mounted by ARC business API, not an automatic production startup service.
All hosts, credentials and direct LISTEN connection come from trusted callers.
"""
from __future__ import annotations

import asyncio
import time
import uuid

from app.services.telephony.distributed_gateway import GatewayUnavailable
from app.services.telephony.gateway_revocation_events import AuthorizationWakeup, NotificationPump
from app.services.telephony.gateway_websocket import serve_rehearsal_socket


class IntegratedMediaRuntime:
    def __init__(self, *, supervisor, store, hub, hosts, listener_connection, allow_empty=False,
                 distributed_client_scope=None, recycle_hosts=False):
        self.hosts = tuple(hosts)
        if type(recycle_hosts) is not bool or (recycle_hosts and (self.hosts or not allow_empty)):
            raise ValueError("Host recycling requires an initially empty explicit runtime")
        self._recycle_hosts = recycle_hosts
        self._admitted_audio = set()
        self._admitted_bridges = set()
        self._host_workers = {}
        if not (0 if allow_empty is True else 1) <= len(self.hosts) <= 4 or len({id(h) for h in self.hosts}) != len(self.hosts):
            raise ValueError("One to four distinct trusted lifecycle hosts required")
        if any(h.hub is not hub or h.coordinator.store is not store for h in self.hosts):
            raise ValueError("Hosts must share runtime hub and authorization store")
        if supervisor.gateway.redis is not store.redis:
            raise ValueError("Gateway and grants must share the same Redis client")
        self.supervisor = supervisor
        self.store = store
        self.hub = hub
        self.pump = NotificationPump(listener_connection,
            AuthorizationWakeup([host.coordinator for host in self.hosts],allow_empty=allow_empty))
        self._callback = self.pump.local_changed
        self._attached = False
        self._state = "new"
        self._transition = asyncio.Lock()
        self._workers = []
        self._monitor = None
        self._shutdown_task = None
        self._handles = {}
        self._sockets = set()
        self._cleanup_errors = 0
        self._failed = False
        self._bundle_issuing = False
        self._discovering = False
        self._tunnels = {}
        self._update_issuing = False
        self.client_router = None
        if distributed_client_scope is not None:
            from app.services.telephony.gateway_client_router import DistributedClientRouter
            self.client_router = DistributedClientRouter(self,distributed_client_scope)
            self.hub.attach_distributed_client_router(self.client_router)

    @property
    def ready(self):
        return (self._state == "running" and self.supervisor.ready and self.pump.ready
                and bool(self._workers) and all(not task.done() for task in self._workers))

    def health(self):
        # No identities, credentials, URLs, or raw exception strings.
        return {"mode":"isolated-media-rehearsal", "ready":self.ready,
                "state":self._state, "active_bridges":sum(
                    host.coordinator.current(handle) for host,handle in self._handles.values()),
                "active_sockets":len(self._sockets),
                "host_recycling_enabled":self._recycle_hosts,
                "host_slots_used":len(self.hosts),
                "lifetime_admissions":len(self._admitted_audio) if self._recycle_hosts else len(self.hosts),
                "lifetime_admission_limit":64 if self._recycle_hosts else 4,
                "backend_identity_capacity_remaining":max(0,64-len(self._admitted_audio)) if self._recycle_hosts else max(0,4-len(self.hosts)),
                "cleanup_errors":self._cleanup_errors, "production_ready":False}

    async def start(self):
        owns_start = False
        try:
            async with self._transition:
                if self._state != "new":
                    raise GatewayUnavailable("Runtime cannot restart")
                self._state = "starting"
                owns_start = True
                # Direct autocommit LISTEN must be established before activation.
                # Caller supplies a preconnected listener with bounded setup.
                self.pump.start()
                self._workers.append(asyncio.create_task(self.pump.run(), name="arc-media-revocation"))
                waiter = asyncio.create_task(self.pump.wait_ready())
                try:
                    done,_ = await asyncio.wait({waiter,self._workers[0]},timeout=3,
                                               return_when=asyncio.FIRST_COMPLETED)
                    if waiter not in done or not self.pump.ready or self._workers[0].done():
                        raise GatewayUnavailable("Authorization listener not ready")
                finally:
                    waiter.cancel()
                    await asyncio.gather(waiter,return_exceptions=True)
                self.hub.attach_authorization_wakeup(self._callback)
                self._attached = True
                await self.supervisor.start()
                for host in self.hosts:
                    handle = await host.activate()
                    if handle is None:
                        raise GatewayUnavailable("Bridge activation not validated")
                    self._handles[handle.fence.value] = (host,handle)
                    self._workers.append(asyncio.create_task(
                        host.coordinator.run(),name="arc-media-lifecycle"))
                self._workers.append(asyncio.create_task(self.supervisor.wait_closed(),
                                                        name="arc-media-gateway-watch"))
                if self._state != "starting" or not self.pump.ready or not self.supervisor.ready:
                    raise GatewayUnavailable("Runtime stopped during startup")
                self._state = "running"
                if self.client_router is not None:
                    self._workers.append(asyncio.create_task(self.client_router.run(),name="arc-client-routing"))
                self._monitor = asyncio.create_task(self._watch(),name="arc-media-runtime-watch")
                if not self.ready:
                    raise GatewayUnavailable("Runtime worker exited during startup")
        except BaseException:
            if owns_start:
                self._failed = True
                await self.close()
            raise

    async def _reap_retired_hosts(self):
        """Transition lock held. Reclaim only after serialized revocation."""
        for host in tuple(self.hosts):
            items = [(value,handle) for value,(owner,handle) in self._handles.items() if owner is host]
            if any(host.coordinator.current(handle) for _,handle in items):
                continue
            worker = self._host_workers.get(id(host))
            if worker is not None and worker.done():
                self._failed = True
                self._request_stop()
                raise GatewayUnavailable("Unexpected lifecycle worker exit")
            # A concurrent DB tick may be revoking this fence; wait for the
            # coordinator lock and confirmed worker exit before freeing a slot.
            if worker is not None:
                self._workers.remove(worker)
            try:
                await host.close()
                if worker is not None:
                    await asyncio.wait_for(asyncio.shield(worker),2)
            except BaseException:
                if worker is not None:
                    self._workers.append(worker)
                self._failed = True
                self._request_stop()
                raise
            self._host_workers.pop(id(host),None)
            self.pump.wakeup.remove_coordinator(host.coordinator)
            self.hosts = tuple(h for h in self.hosts if h is not host)
            for value,_ in items:
                self._handles.pop(value,None)

    async def register_host(self, host):
        """Trusted in-process enrollment only; never accepts client-created observations.

        Default rehearsals retain four lifetime hosts. Explicit recycling
        allows four concurrent hosts and at most 64 distinct observed
        audio/bridge identities, without forgetting replay tombstones.
        """
        async with self._transition:
            if self._recycle_hosts and self.ready:
                await self._reap_retired_hosts()
            if (not self.ready or len(self.hosts)>=4 or any(h is host for h in self.hosts)
                    or host.hub is not self.hub or host.coordinator.store is not self.store
                    or any(h.coordinator is host.coordinator for h in self.hosts)):
                return None
            if self._recycle_hosts:
                capture = getattr(host,"capture",None)
                if not capture or not self.hub.active_bridge_capture_is_current(capture):
                    return None
                obs = capture[0]
                audio_key = (obs.business_id,obs.pbx_id,obs.audio_uuid)
                bridge_key = (obs.business_id,obs.pbx_id,obs.bridge_id)
                if (len(self._admitted_audio)>=64 or audio_key in self._admitted_audio
                        or bridge_key in self._admitted_bridges):
                    return None
                self._admitted_audio.add(audio_key)
                self._admitted_bridges.add(bridge_key)
            self.hosts += (host,)
            self.pump.wakeup.add_coordinator(host.coordinator)
            try:
                handle = await host.activate()
                if handle is None or not self.ready:
                    await host.close()
                    return None
                self._handles[handle.fence.value] = (host,handle)
                task = asyncio.create_task(host.coordinator.run(),name="arc-media-lifecycle")
                self._workers.append(task)
                if self._recycle_hosts:
                    self._host_workers[id(host)] = task
                def stopped(worker):
                    if self._state=="running" and worker in self._workers:
                        self._failed = True
                        self._request_stop()
                task.add_done_callback(stopped)
                return handle
            except BaseException:
                await host.close()
                raise

    async def _watch(self):
        # Poll the live owned worker set, not a stale snapshot.
        while self._state=="running":
            if any(task.done() for task in self._workers):
                self._failed = True
                self._request_stop()
                return
            await asyncio.sleep(.05)

    def _current(self, fence_value):
        item = self._handles.get(fence_value)
        return bool(self.ready and item and item[0].coordinator.current(item[1]))

    def handle_for(self, host):
        """Return only an exact registered host's locally current handle."""
        for registered,handle in self._handles.values():
            if registered is host and self._current(handle.fence.value):
                return handle
        return None

    async def issue(self, handle, *, authorize):
        """Trusted issuer callback only; no public ticket-issuance endpoint."""
        item = self._handles.get(handle.fence.value)
        if not self._current(handle.fence.value) or not item or item[1] is not handle:
            return None
        token = await item[0].coordinator.issue(handle,authorize=authorize)
        return token if self._current(handle.fence.value) else None

    async def discover_connector_members(self, *, business_id, pbx_id, connector_token):
        """Read-only private discovery of existing, credential-bound handles."""
        from hmac import compare_digest
        from app.core.security import hash_api_key
        from app.services.telephony.gateway_grants import TunnelBundleStore
        if (not self.ready or self._discovering or self._bundle_issuing or self._update_issuing
                or not isinstance(self.store, TunnelBundleStore)
                or any(type(v) is not int or not 1 <= v <= 2**63-1
                       for v in (business_id, pbx_id))
                or not isinstance(connector_token, str) or not connector_token.isascii()
                or not 1 <= len(connector_token) <= 512):
            return None
        self._discovering = True
        try:
            digest = hash_api_key(connector_token)
            matches = [(host, handle) for host, handle in self._handles.values()
                       if (handle.fence.business_id, handle.fence.pbx_id) == (business_id,pbx_id)
                       and self._current(handle.fence.value)
                       and compare_digest(host.connector.token_hash, digest)]
            if not matches:
                return None
            async with asyncio.timeout(2):
                results = await asyncio.gather(*(host.validate(h.observation,h.fence)
                                                for host,h in matches))
            if not all(result is True for result in results):
                return None
            ttl = await self.store.remaining_bundle_ms([h.fence for _,h in matches])
            if ttl is None or not all(self._current(h.fence.value) for _,h in matches):
                return None
            members = []
            for (host,handle), remote_ms in zip(matches,ttl):
                local_ms = host.coordinator.remaining_ms(handle)
                remaining = min(local_ms,remote_ms,15000) - 100
                if remaining < 1000:
                    return None
                members.append({"session_id":handle.fence.session_id,
                    "generation":handle.fence.bridge_id,"audio_uuid":handle.observation.audio_uuid,
                    "ttl_ms":remaining})
            return sorted(members,key=lambda item:item["session_id"])
        finally:
            self._discovering = False

    async def issue_connector_bundle(self, members, *, connector_token):
        """Private host only: resolve exact server-owned handles; no client-created fences."""
        from hmac import compare_digest
        from app.core.security import hash_api_key
        from app.services.telephony.gateway_grants import TunnelBundleStore
        if (not self.ready or self._bundle_issuing or self._discovering or self._update_issuing
                or not isinstance(self.store, TunnelBundleStore)
                or not isinstance(connector_token, str)
                or not 1 <= len(connector_token) <= 512 or not connector_token.isascii()
                or not 1 <= len(members) <= 4 or len(set(members)) != len(members)):
            return None
        self._bundle_issuing = True
        try:
            digest = hash_api_key(connector_token)
            matches = []
            for sid, generation, audio_uuid in members:
                eligible = [(host, handle) for host, handle in self._handles.values()
                    if (handle.fence.session_id, handle.fence.bridge_id,
                        handle.observation.audio_uuid) == (sid, generation, audio_uuid)
                    and self._current(handle.fence.value)]
                if len(eligible) != 1:
                    return None
                host, handle = eligible[0]
                if not compare_digest(host.connector.token_hash, digest):
                    return None
                matches.append((host, handle))
            if len({(h.fence.business_id, h.fence.pbx_id) for _, h in matches}) != 1:
                return None
            # Each validator checks the fresh DB credential generations and
            # exact media capture. Do not mint on timeout or partial success.
            async with asyncio.timeout(2):
                results = await asyncio.gather(*(host.validate(h.observation, h.fence)
                                                for host, h in matches))
            if not all(result is True for result in results):
                return None
            if not all(self._current(h.fence.value) for _, h in matches):
                return None
            ticket = await self.store.issue_bundle([h.fence for _, h in matches])
            return ticket if all(self._current(h.fence.value) for _, h in matches) else None
        finally:
            self._bundle_issuing = False

    async def issue_connector_update(self, tunnel_id, member, *, action, connector_token):
        """Issue only against the exact locally registered WSS generation."""
        from hmac import compare_digest
        from app.core.security import hash_api_key
        from app.services.telephony.distributed_ownership import ownership_key
        from app.services.telephony.gateway_grants import TunnelSessionStore
        if (not self.ready or self._update_issuing or self._bundle_issuing or self._discovering
                or not isinstance(self.store,TunnelSessionStore)
                or action not in ("add","renew")
                or not isinstance(connector_token,str) or not connector_token.isascii()
                or not 1 <= len(connector_token) <= 512):
            return None
        entry = self._tunnels.get(tunnel_id)
        if entry is None:
            return None
        binding, active, retired = entry
        sid,generation,audio_uuid = member
        digest = hash_api_key(connector_token)
        matches = [(host,h) for host,h in self._handles.values()
                   if (h.fence.session_id,h.fence.bridge_id,h.observation.audio_uuid)==member
                   and self._current(h.fence.value)]
        if len(matches)!=1:
            return None
        host,handle = matches[0]
        fence = handle.fence
        if (binding.lease.key != ownership_key(fence.business_id,fence.pbx_id,"tunnel")
                or not compare_digest(host.connector.token_hash,digest)):
            return None

        def current():
            if (not self.ready or self._tunnels.get(tunnel_id) is not entry
                    or not self.supervisor.is_current(binding)
                    or not self._current(fence.value) or not active
                    or (sid,generation) in retired):
                return False
            # Prove that the credential also owns at least one current member
            # of this tunnel, rather than only the requested addition.
            if not any(g.valid() and self._current(g.fence_value)
                    and compare_digest(self._handles[g.fence_value][0].connector.token_hash,digest)
                    for g in active.values()):
                return False
            existing = active.get(sid)
            if action=="add":
                return existing is None and len(active)<4
            return bool(existing and existing.valid() and existing.fence_value==fence.value)

        if not current():
            return None
        self._update_issuing = True
        try:
            async with asyncio.timeout(2):
                valid = await host.validate(handle.observation,fence)
            if valid is not True or not current():
                return None
            started = time.monotonic()
            ttl = await self.store.remaining_bundle_ms([fence])
            if ttl is None or not current():
                return None
            remaining = min(ttl[0],host.coordinator.remaining_ms(handle),15000)-100
            if remaining < 1000:
                return None
            ticket = await self.store.issue_update(fence,binding.lease,action=action,
                ttl_ms=min(15000,remaining))
            remaining -= int((time.monotonic()-started)*1000)+1
            if not ticket or not current() or remaining<1000:
                return None
            return {"ticket":ticket,"ttl_ms":remaining}
        finally:
            self._update_issuing = False

    async def _authorize(self, grant):
        return (self._current(grant.fence_value) and await self.store.authorize(grant)
                and self._current(grant.fence_value))

    async def _consume(self, token):
        if not self.ready:
            return None
        grant = await self.store.consume(token)
        if grant is None or not await self._authorize(grant):
            return None
        return grant

    async def serve(self, websocket):
        if not self.ready or len(self._sockets) >= 8:
            await websocket.close(code=1013)
            return
        task = asyncio.current_task()
        self._sockets.add(task)
        try:
            await serve_rehearsal_socket(websocket,self.supervisor,self._consume,
                                         authorize=self._authorize)
        finally:
            self._sockets.discard(task)

    async def serve_multiplex(self, websocket):
        from app.services.telephony.gateway_grants import TunnelSessionStore
        from app.services.telephony.gateway_multiplex import serve_multiplex_tunnel
        if (not self.ready or len(self._sockets) >= 8
                or not isinstance(self.store, TunnelSessionStore)):
            await websocket.close(code=1013)
            return
        task = asyncio.current_task()
        self._sockets.add(task)
        runtime = self

        class ScopedStore:
            async def consume_bundle(self, token):
                grants = await runtime.store.consume_bundle(token)
                if not grants or not all(runtime._current(g.fence_value) for g in grants):
                    return None
                return grants

            async def consume_update(self, token, lease, *, action):
                grant = await runtime.store.consume_update(token, lease, action=action)
                return grant if grant and runtime._current(grant.fence_value) else None

            async def authorize(self, grant):
                return await runtime._authorize(grant)

        tunnel_id = str(uuid.uuid4())

        def registered(binding,active,retired):
            self._tunnels[tunnel_id] = (binding,active,retired)
            return tunnel_id

        def unregister():
            self._tunnels.pop(tunnel_id,None)

        try:
            await serve_multiplex_tunnel(websocket,self.supervisor,ScopedStore(),dynamic=True,
                on_ready=registered,on_close=unregister)
        finally:
            unregister()
            self._sockets.discard(task)

    def _request_stop(self):
        if self._shutdown_task is None:
            self._state = "stopping"
            self._shutdown_task = asyncio.create_task(self._shutdown(),name="arc-media-runtime-stop")
        return self._shutdown_task

    async def close(self):
        # Caller cancellation must not cancel the owned cleanup task.
        await asyncio.shield(self._request_stop())

    async def _shutdown(self):
        async with self._transition:
            if self._attached:
                self.hub.detach_authorization_wakeup(self._callback)
                self._attached = False
            self.pump.stop()
            if self.client_router is not None:
                self.client_router.stop()
            for task in list(self._sockets):
                task.cancel()
            results = await asyncio.gather(
                self.supervisor.close(), *(host.close() for host in self.hosts),
                return_exceptions=True)
            self._cleanup_errors += sum(isinstance(result,BaseException) for result in results)
            # Listener and coordinator loops have been asked to stop. Collect
            # their exceptions and cancel those that missed the grace window.
            if self._workers:
                _,pending = await asyncio.wait(self._workers,timeout=5)
                for task in pending:
                    task.cancel()
                results = await asyncio.gather(*self._workers,return_exceptions=True)
                self._cleanup_errors += sum(isinstance(r,BaseException) and
                    not isinstance(r,asyncio.CancelledError) for r in results)
            if self._monitor is not None:
                self._monitor.cancel()
                await asyncio.gather(self._monitor,return_exceptions=True)
            if self._sockets:
                await asyncio.gather(*list(self._sockets),return_exceptions=True)
            if not self.pump.connection.closed:
                self.pump.connection.close()
            self._tunnels.clear()
            self._handles.clear()
            self._state = "failed" if self._failed or self._cleanup_errors else "closed"


def build_rehearsal_app(runtime):
    """Explicit factory for a private test host; no global or business API mount.

    The supplied runtime contains trusted pre-established observations. This
    factory has no issuer, credential upload, or publicly accessible default.
    The deployer must enforce network access restrictions separately.
    """
    from contextlib import asynccontextmanager
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route, WebSocketRoute

    @asynccontextmanager
    async def lifespan(app):
        try:
            await runtime.start()
            yield
        finally:
            await runtime.close()

    async def health(request):
        result = runtime.health()
        return JSONResponse(result,status_code=200 if result["ready"] else 503,
                            headers={"Cache-Control":"no-store"})

    async def socket(websocket):
        await runtime.serve(websocket)

    return Starlette(lifespan=lifespan, routes=[
        Route("/healthz",health,methods=["GET"]),
        WebSocketRoute("/media/rehearsal",socket),
    ])
