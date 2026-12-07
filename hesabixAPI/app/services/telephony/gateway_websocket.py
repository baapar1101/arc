"""Opt-in rehearsal WebSocket adapter; never mounted in the business API.

The hosting route must supply an authenticator that returns an immutable grant
from trusted server-side state, not from client-provided scope fields. One
grant binds one session/bridge generation for the entire socket lifetime.
There are no call-control commands, production tickets, or reconnect replay.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import time
import uuid

from app.services.telephony.distributed_ownership import ownership_key
from app.services.telephony.distributed_routing import MAX_PCM_BYTES
from app.services.telephony.distributed_gateway import GatewayUnavailable


@dataclass(frozen=True)
class SocketGrant:
    business_id: int
    pbx_id: int
    session_id: str
    bridge_id: str
    role: str
    expires_at: float  # monotonic deadline in this process
    fence_value: str | None = None

    def valid(self):
        try:
            if self.role not in ("client", "tunnel"):
                return False
            ownership_key(self.business_id, self.pbx_id, "client", self.session_id)
            return (str(uuid.UUID(self.session_id)) == self.session_id
                    and str(uuid.UUID(self.bridge_id)) == self.bridge_id
                    and time.monotonic() < self.expires_at)
        except (TypeError, ValueError, AttributeError):
            return False

    @property
    def outgoing(self):
        return "client_to_tunnel" if self.role == "client" else "tunnel_to_client"

    @property
    def incoming(self):
        return "tunnel_to_client" if self.role == "client" else "client_to_tunnel"

    def matches(self, packet):
        return (packet.business_id, packet.pbx_id, packet.session_id, packet.bridge_id,
                packet.direction, packet.kind) == (self.business_id, self.pbx_id,
                self.session_id, self.bridge_id, self.incoming, "pcm")


async def serve_rehearsal_socket(websocket, supervisor, authenticate, *, authorize=None):
    """ASGI WebSocket API. Authentication callback consumes a short-lived token.

    Raw binary PCM is deliberately scoped to a single bridge; this is not the
    legacy HSXM multiplexed connector protocol. One writer per socket.
    """
    binding = None
    reader = None
    close_code = 1011
    disconnected = False
    try:
        await websocket.accept()
        async with asyncio.timeout(3):
            auth = await websocket.receive()
            if auth.get("type") == "websocket.disconnect":
                disconnected = True
                return
            token = auth.get("text")
            if not isinstance(token, str) or not 1 <= len(token) <= 1024 or auth.get("bytes") is not None:
                close_code = 1008
                return
            grant = await authenticate(token)
        if not isinstance(grant, SocketGrant) or not grant.valid():
            close_code = 1008
            return
        if grant.fence_value is not None and (authorize is None or not await authorize(grant)):
            close_code = 1008
            return
        binding = await supervisor.bind(grant.business_id, grant.pbx_id, grant.role,
            websocket, grant.session_id if grant.role == "client" else None)
        if binding is None:
            close_code = 1013
            return
        if not grant.valid() or not supervisor.is_current(binding):
            return
        async with asyncio.timeout(0.25):
            await websocket.send_json({"type": "ready", "protocol": "arc-media-rehearsal-v2"})
        reader = asyncio.create_task(websocket.receive())
        next_check = time.monotonic()
        while grant.valid() and supervisor.is_current(binding):
            # Check revoked authority even on an idle socket. The atomic
            # fenced publish and final receive checks cover media traffic.
            if grant.fence_value is not None and time.monotonic() >= next_check:
                if not await authorize(grant):
                    close_code = 1008
                    return
                next_check = time.monotonic() + 0.25
            # Never repeatedly cancel the ASGI receive operation when idle.
            done, _ = await asyncio.wait({reader}, timeout=0.02)
            if done:
                frame = reader.result()
                reader = None
                if frame.get("type") == "websocket.disconnect":
                    disconnected = True
                    return
                pcm = frame.get("bytes")
                if (frame.get("type") != "websocket.receive" or frame.get("text") is not None
                        or not isinstance(pcm, bytes) or not 0 < len(pcm) <= MAX_PCM_BYTES
                        or len(pcm) % 2):
                    close_code = 1008
                    return
                if not grant.valid() or not supervisor.is_current(binding):
                    return
                await supervisor.publish(binding, business_id=grant.business_id,
                    pbx_id=grant.pbx_id, session_id=grant.session_id,
                    direction=grant.outgoing, kind="pcm", payload=pcm, bridge_id=grant.bridge_id,
                    fence_value=grant.fence_value)
                reader = asyncio.create_task(websocket.receive())
            delivery = supervisor.take_for(binding)
            if delivery is None or not grant.matches(delivery.packet):
                continue
            if not await supervisor.revalidate(delivery, fence_value=grant.fence_value):
                continue
            if not grant.valid() or not supervisor.is_current(binding):
                return
            async with asyncio.timeout(0.25):
                await websocket.send_bytes(delivery.packet.payload)
        close_code = 1008 if not grant.valid() else 1011
    except asyncio.CancelledError:
        raise
    except (TimeoutError, GatewayUnavailable):
        pass
    finally:
        if reader is not None:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        try:
            if binding is not None and supervisor.ready:
                await supervisor.unbind(binding)
        except GatewayUnavailable:
            pass
        finally:
            if not disconnected:
                try:
                    async with asyncio.timeout(0.25):
                        await websocket.close(code=close_code)
                except Exception:
                    pass
