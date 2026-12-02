"""Static multi-session synthetic tunnel. Not mounted in live API or container.

The trusted host authenticates a single-use bundle; each member is separately
fenced. No dynamically added sessions, call control, or legacy HSXM support.
"""
import asyncio
import time
import uuid

from app.services.telephony.distributed_gateway import GatewayUnavailable
from app.services.telephony.distributed_routing import MAX_PCM_BYTES
from app.services.telephony.gateway_websocket import SocketGrant

MAGIC = b"AMX2"
HEADER = 36


def pack_frame(session_id, bridge_id, pcm):
    if not isinstance(pcm, bytes) or not 0 < len(pcm) <= MAX_PCM_BYTES or len(pcm) % 2:
        raise ValueError("Invalid PCM")
    session, bridge = uuid.UUID(session_id), uuid.UUID(bridge_id)
    if str(session) != session_id or str(bridge) != bridge_id:
        raise ValueError("Noncanonical identity")
    return MAGIC + session.bytes + bridge.bytes + pcm


def unpack_frame(raw):
    if (not isinstance(raw, bytes) or not HEADER < len(raw) <= HEADER + MAX_PCM_BYTES
            or len(raw) % 2 or raw[:4] != MAGIC):
        raise ValueError("Invalid multiplexed media")
    return str(uuid.UUID(bytes=raw[4:20])), str(uuid.UUID(bytes=raw[20:36])), raw[36:]


async def serve_multiplex_tunnel(websocket, supervisor, store):
    binding = reader = None
    disconnected = False
    close_code = 1011
    try:
        await websocket.accept()
        async with asyncio.timeout(3):
            auth = await websocket.receive()
            if auth.get("type") == "websocket.disconnect":
                disconnected = True
                return
            token = auth.get("text")
            if not isinstance(token, str) or len(token) != 43 or auth.get("bytes") is not None:
                close_code = 1008
                return
            grants = await store.consume_bundle(token)
        if (not isinstance(grants, tuple) or not 1 <= len(grants) <= 4
                or any(not isinstance(g, SocketGrant) or g.role != "tunnel"
                       or not g.fence_value or not g.valid() for g in grants)
                or len({(g.business_id,g.pbx_id) for g in grants}) != 1
                or len({g.session_id for g in grants}) != len(grants)):
            close_code = 1008
            return
        active = {g.session_id: g for g in grants}
        business, pbx = grants[0].business_id, grants[0].pbx_id
        for grant in grants:
            if not await store.authorize(grant):
                close_code = 1008
                return
        binding = await supervisor.bind(business, pbx, "tunnel", websocket)
        if binding is None:
            close_code = 1013
            return
        if not supervisor.is_current(binding) or not all(g.valid() for g in grants):
            return
        # Verify again after admission I/O before reporting ready.
        for grant in grants:
            if not await store.authorize(grant):
                close_code = 1008
                return
        async with asyncio.timeout(0.25):
            await websocket.send_json({"type":"ready","protocol":"arc-media-multiplex-v2",
                "sessions":[{"session_id":g.session_id,"bridge_id":g.bridge_id} for g in grants]})
        reader = asyncio.create_task(websocket.receive())
        next_check = time.monotonic()
        while active and supervisor.is_current(binding):
            if time.monotonic() >= next_check:
                for sid, grant in list(active.items()):
                    if not grant.valid() or not await store.authorize(grant):
                        active.pop(sid)
                        async with asyncio.timeout(0.25):
                            await websocket.send_json({"type":"session.revoked",
                                "session_id":sid,"bridge_id":grant.bridge_id})
                next_check = time.monotonic() + 0.25
                if not active:
                    close_code = 1008
                    return
            done,_ = await asyncio.wait({reader},timeout=0.02)
            if done:
                frame = reader.result()
                reader = None
                if frame.get("type") == "websocket.disconnect":
                    disconnected = True
                    return
                try:
                    if frame.get("type") != "websocket.receive" or frame.get("text") is not None:
                        raise ValueError
                    sid,bridge,pcm = unpack_frame(frame.get("bytes"))
                except ValueError:
                    close_code = 1008
                    return
                grant = active.get(sid)
                # Well-formed unknown/revoked generation is dropped without
                # interrupting the other authorized sessions on this socket.
                if grant and grant.valid() and grant.bridge_id == bridge and supervisor.is_current(binding):
                    await supervisor.publish(binding,business_id=business,pbx_id=pbx,
                        session_id=sid,direction="tunnel_to_client",kind="pcm",
                        payload=pcm,bridge_id=bridge,fence_value=grant.fence_value)
                reader = asyncio.create_task(websocket.receive())
            # Bounded burst so one shared tunnel can serve several streams.
            for _ in range(8):
                delivery = supervisor.take_for(binding)
                if delivery is None:
                    break
                grant = active.get(delivery.packet.session_id)
                if not grant or not grant.valid() or not grant.matches(delivery.packet):
                    continue
                if not await supervisor.revalidate(delivery,fence_value=grant.fence_value):
                    continue
                if not grant.valid() or not supervisor.is_current(binding):
                    continue
                async with asyncio.timeout(0.25):
                    await websocket.send_bytes(pack_frame(grant.session_id,grant.bridge_id,
                                                          delivery.packet.payload))
        close_code = 1008 if not active else 1011
    except asyncio.CancelledError:
        raise
    except (TimeoutError, GatewayUnavailable):
        pass
    finally:
        if reader is not None:
            reader.cancel()
            await asyncio.gather(reader,return_exceptions=True)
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
