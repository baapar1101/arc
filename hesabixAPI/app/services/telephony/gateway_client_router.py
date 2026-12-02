"""Opt-in in-process routing for already authenticated legacy Softphone sockets.

The exact credential-bound lifecycle capture is the only admission source.
No new client ticket, second WebSocket or legacy fallback. Only confirmed
client-lease contention/loss allows bounded fresh-authorization rebind.
JSON signaling is unchanged. Redis verifies source/target leases and bridge
generation for every publish and final delivery.
"""
from __future__ import annotations

import asyncio
import time

from app.services.telephony.distributed_gateway import GatewayUnavailable
from app.services.telephony.distributed_routing import MAX_PCM_BYTES
from app.services.telephony.gateway_websocket import SocketGrant


class DistributedClientRouter:
    def __init__(self,runtime,scope):
        if (not isinstance(scope,tuple) or len(scope)!=2
                or any(type(v) is not int or v<1 for v in scope)):
            raise ValueError("Explicit distributed client scope required")
        self.runtime,self.scope = runtime,scope
        self._bindings = {}
        self._attempts = {}
        self._retry_after = {}
        self._terminal = set()
        self._closed = False

    def applies(self,business_id,pbx_id):
        # Sticky scope: failure or shutdown must not enable legacy PCM.
        return self.scope==(business_id,pbx_id)

    def _current(self,host,handle):
        return (not self._closed and self.runtime._current(handle.fence.value)
                and self.runtime._handles.get(handle.fence.value)==(host,handle)
                and self.applies(handle.fence.business_id,handle.fence.pbx_id)
                and getattr(host,"capture",None) is not None
                and host.capture[0]==handle.observation
                and self.runtime.hub.active_bridge_capture_is_current(host.capture))

    async def publish(self,link,pcm,*,expected_socket):
        if (expected_socket is not link.websocket or link.muted
                or not isinstance(pcm,bytes) or not 0<len(pcm)<=MAX_PCM_BYTES or len(pcm)%2):
            return False
        item = self._bindings.get(link.session_id)
        if item is None:
            return False
        host,handle,binding = item
        if (host.capture[1] is not link or not self._current(host,handle)
                or not self.runtime.supervisor.is_current(binding)):
            return False
        fence = handle.fence
        try:
            return await self.runtime.supervisor.publish(binding,
                business_id=fence.business_id,pbx_id=fence.pbx_id,session_id=fence.session_id,
                direction="client_to_tunnel",kind="pcm",payload=pcm,
                bridge_id=fence.bridge_id,fence_value=fence.value)
        except GatewayUnavailable:
            return False

    async def _remove(self,sid, *, recover=False):
        item = self._bindings.pop(sid,None)
        if item:
            host,handle,binding = item
            fence = handle.fence.value
            if not recover:
                self._terminal.add(fence)
            else:
                self._retry_after[fence] = time.monotonic()+0.25
            if self.runtime.supervisor.ready:
                await self.runtime.supervisor.unbind(binding)

    async def _admit(self,host,handle):
        fence = handle.fence
        value = fence.value
        attempts = self._attempts.get(value,0)
        if (value in self._terminal or attempts>=3
                or time.monotonic()<self._retry_after.get(value,0)
                or fence.session_id in self._bindings or not self._current(host,handle)):
            return
        self._attempts[value] = attempts+1
        # Recovery may never recreate a bridge or reuse a lease. Check fresh
        # credentials, serialized with the lifecycle's revoke/renew path.
        if attempts and not await host.coordinator.confirm_current(handle):
            self._terminal.add(value)
            return
        grant = SocketGrant(fence.business_id,fence.pbx_id,fence.session_id,
            fence.bridge_id,"client",time.monotonic()+host.coordinator.remaining_ms(handle)/1000,
            value)
        if not await self.runtime._authorize(grant) or not self._current(host,handle):
            self._terminal.add(value)
            return
        binding = await self.runtime.supervisor.bind(fence.business_id,fence.pbx_id,
            "client",host.capture[1].websocket,fence.session_id,recoverable=True)
        if binding is None:
            self._retry_after[value] = time.monotonic()+0.25*(attempts+1)
            return
        if not self._current(host,handle):
            self._terminal.add(value)
            await self.runtime.supervisor.unbind(binding)
            return
        self._bindings[fence.session_id] = (host,handle,binding)

    async def run(self):
        try:
            while self.runtime.ready and not self._closed:
                for sid,(host,handle,binding) in list(self._bindings.items()):
                    if not self._current(host,handle):
                        await self._remove(sid)
                    elif not self.runtime.supervisor.is_current(binding):
                        await self._remove(sid,recover=True)
                for host,handle in tuple(self.runtime._handles.values()):
                    await self._admit(host,handle)
                if self.runtime._recycle_hosts:
                    retained = set(self.runtime._handles)
                    retained.update(h.fence.value for _,h,_ in self._bindings.values())
                    self._attempts = {k:v for k,v in self._attempts.items() if k in retained}
                    self._retry_after = {k:v for k,v in self._retry_after.items() if k in retained}
                    self._terminal.intersection_update(retained)
                # Bounded fanout and one writer per exact client media binding.
                for sid,(host,handle,binding) in list(self._bindings.items()):
                    fence = handle.fence
                    for _ in range(4):
                        delivery = self.runtime.supervisor.take_for(binding)
                        if delivery is None:
                            break
                        packet = delivery.packet
                        if (packet.business_id,packet.pbx_id,packet.session_id,packet.bridge_id,
                            packet.direction,packet.kind)!=(fence.business_id,fence.pbx_id,
                            sid,fence.bridge_id,"tunnel_to_client","pcm"):
                            continue
                        if not self._current(host,handle):
                            break
                        if not await self.runtime.supervisor.revalidate(delivery,fence_value=fence.value):
                            continue
                        if not self._current(host,handle) or not self.runtime.supervisor.is_current(binding):
                            break
                        try:
                            async with asyncio.timeout(0.25):
                                await host.capture[1].websocket.send_bytes(
                                    self.runtime.hub.pack_pcm_frame(sid,packet.payload,direction_type=2))
                        except Exception:
                            await self._remove(sid)
                            break
                await asyncio.sleep(0.01)
        finally:
            self._closed = True
            for sid in tuple(self._bindings):
                try:
                    await self._remove(sid)
                except GatewayUnavailable:
                    pass

    def stop(self):
        self._closed = True
