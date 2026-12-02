"""Opt-in in-process routing for already authenticated legacy Softphone sockets.

The exact credential-bound lifecycle capture is the only admission source.
No new client ticket, second WebSocket, automatic rebind or legacy fallback.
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
        self._attempted = set()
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

    async def _remove(self,sid):
        item = self._bindings.pop(sid,None)
        if item and self.runtime.supervisor.ready:
            await self.runtime.supervisor.unbind(item[2])

    async def run(self):
        try:
            while self.runtime.ready and not self._closed:
                for sid,(host,handle,binding) in list(self._bindings.items()):
                    if not self._current(host,handle) or not self.runtime.supervisor.is_current(binding):
                        await self._remove(sid)
                for host,handle in tuple(self.runtime._handles.values()):
                    fence = handle.fence
                    if (fence.value in self._attempted or fence.session_id in self._bindings
                            or not self._current(host,handle)):
                        continue
                    self._attempted.add(fence.value)
                    grant = SocketGrant(fence.business_id,fence.pbx_id,fence.session_id,
                        fence.bridge_id,"client",time.monotonic()+host.coordinator.remaining_ms(handle)/1000,
                        fence.value)
                    if not await self.runtime._authorize(grant) or not self._current(host,handle):
                        continue
                    binding = await self.runtime.supervisor.bind(fence.business_id,fence.pbx_id,
                        "client",host.capture[1].websocket,fence.session_id)
                    if binding is None:
                        continue
                    if not self._current(host,handle):
                        await self.runtime.supervisor.unbind(binding)
                        continue
                    self._bindings[fence.session_id] = (host,handle,binding)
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
