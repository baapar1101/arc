"""Multi-session synthetic tunnel. Not mounted in live API or container.

The trusted host authenticates a single-use bundle; each member is separately
fenced. Dynamic mode is explicitly enabled by the trusted host.
No call control or legacy HSXM support.
"""
import asyncio
import json
import time
import uuid

from app.services.telephony.distributed_gateway import GatewayUnavailable
from app.services.telephony.distributed_routing import MAX_PCM_BYTES
from app.services.telephony.gateway_websocket import SocketGrant

MAGIC = b"AMX2"
HEADER = 36


class ControlBudget:
    """Constant-space lifetime membership budget and rolling control rate.

    Renewal cannot introduce a new identity, so it spends rate credit only.
    All received validly shaped controls, including denied ones, spend rate
    credit. Add/remove attempts also spend the bounded tombstone budget.
    """
    def __init__(self):
        self.membership_attempts = 0
        self._credit = 8.0
        self._at = time.monotonic()

    def take(self, action):
        if action not in ("add","remove","renew"):
            return False
        now = time.monotonic()
        self._credit = min(8.0,self._credit+max(0.0,now-self._at)*8.0)
        self._at = now
        if self._credit<1 or (action!="renew" and self.membership_attempts>=64):
            return False
        self._credit -= 1
        if action!="renew":
            self.membership_attempts += 1
        return True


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


def parse_control(raw):
    """Strict bounded JSON; never echo the bearer ticket."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate control field")
        return result
    if not isinstance(raw,str) or len(raw)>512:
        raise ValueError("Invalid control")
    try:
        data = json.loads(raw,object_pairs_hook=unique)
        if not isinstance(data,dict):
            raise ValueError
        kind = data.get("type")
        if kind in ("session.add","session.renew") and set(data)=={"type","ticket"}:
            token = data["ticket"]
            if isinstance(token,str) and len(token)==43 and token.isascii():
                return data
        if kind=="session.remove" and set(data)=={"type","session_id","bridge_id"}:
            if all(isinstance(data[key],str) and str(uuid.UUID(data[key]))==data[key]
                   for key in ("session_id","bridge_id")):
                return data
    except (TypeError,ValueError,AttributeError,RecursionError):
        pass
    raise ValueError("Invalid control")


async def serve_multiplex_tunnel(websocket, supervisor, store, *, dynamic=False,
                                 on_ready=None, on_close=None):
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
        retired = set()  # bounded tombstones: no same-generation rejoin
        budget = ControlBudget()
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
        ready = {"type":"ready","protocol":"arc-media-multiplex-v3" if dynamic else "arc-media-multiplex-v2",
                 "sessions":[{"session_id":g.session_id,"bridge_id":g.bridge_id} for g in grants]}
        if on_ready is not None:
            ready["tunnel_id"] = on_ready(binding,active,retired)
        async with asyncio.timeout(0.25):
            await websocket.send_json(ready)
        reader = asyncio.create_task(websocket.receive())
        next_check = time.monotonic()
        while active and supervisor.is_current(binding):
            if time.monotonic() >= next_check:
                for sid, grant in list(active.items()):
                    if not grant.valid() or not await store.authorize(grant):
                        active.pop(sid)
                        retired.add((sid,grant.bridge_id))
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
                if dynamic and frame.get("type")=="websocket.receive" and frame.get("text") is not None:
                    try:
                        if frame.get("bytes") is not None:
                            raise ValueError
                        control = parse_control(frame["text"])
                    except ValueError:
                        close_code = 1008
                        return
                    kind = control["type"]
                    if not budget.take(kind.split(".",1)[1]):
                        close_code = 1008
                        return
                    event = {"type":"session.denied"}
                    if kind=="session.remove":
                        sid = control["session_id"]
                        existing = active.get(sid)
                        if existing and existing.bridge_id == control["bridge_id"]:
                            active.pop(sid)
                            retired.add((sid,existing.bridge_id))
                            event = {"type":"session.removed","session_id":sid,
                                     "bridge_id":existing.bridge_id}
                        elif existing is None and (sid,control["bridge_id"]) in retired:
                            # Exact revoke/remove crossing: an idempotent ACK
                            # changes no grant, fence, or live membership.
                            # It still consumes the normal control budget.
                            event = {"type":"session.removed","session_id":sid,
                                     "bridge_id":control["bridge_id"]}
                    else:
                        action = "add" if kind=="session.add" else "renew"
                        grant = await store.consume_update(control["ticket"],binding.lease,action=action)
                        if not supervisor.is_current(binding):
                            return
                        if (isinstance(grant,SocketGrant) and grant.role=="tunnel"
                                and grant.fence_value and grant.valid()
                                and (grant.business_id,grant.pbx_id)==(business,pbx)
                                and (grant.session_id,grant.bridge_id) not in retired):
                            existing = active.get(grant.session_id)
                            allowed = (action=="add" and existing is None and len(active)<4
                                or action=="renew" and existing is not None and existing.valid()
                                and existing.fence_value==grant.fence_value
                                and grant.expires_at>existing.expires_at)
                            if allowed and await store.authorize(grant) and supervisor.is_current(binding):
                                if action=="renew" and not existing.valid():
                                    allowed = False
                                if allowed:
                                    active[grant.session_id] = grant
                                    event = {"type":"session.added" if action=="add" else "session.renewed",
                                             "session_id":grant.session_id,"bridge_id":grant.bridge_id}
                    async with asyncio.timeout(0.25):
                        await websocket.send_json(event)
                    if not active:
                        close_code = 1008
                        return
                    reader = asyncio.create_task(websocket.receive())
                    continue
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
        if on_close is not None:
            on_close()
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
