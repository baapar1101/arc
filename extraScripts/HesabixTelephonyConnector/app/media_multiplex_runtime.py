"""Single-use, isolated Multiplex V3 runtime selected explicitly by main.py.

Trust boundary: a local launcher supplies independently authorized member
identities and a fresh gateway ticket via a private stdin pipe. No AMI, legacy
fallback, credential acquisition, or automatic reconnect.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
import json
import logging
import os
import sys
import threading
import time
from urllib.parse import urlsplit

try:
    from .media_multiplex import LocalMember, TOKEN, canonical
    from .media_multiplex_audio import AudioSocketMultiplexBridge
    from .media_multiplex_transport import MultiplexTransport
except ImportError:
    from media_multiplex import LocalMember, TOKEN, canonical
    from media_multiplex_audio import AudioSocketMultiplexBridge
    from media_multiplex_transport import MultiplexTransport

LOG = logging.getLogger("hesabix.telephony.multiplex")
MAX_PLAN_BYTES = 8192


@dataclass(frozen=True)
class Grant:
    session_id: str
    generation: str
    audio_uuid: str
    expires_at: float


@dataclass(frozen=True)
class Plan:
    url: str
    ca_file: str
    audio_port: int
    members: tuple
    bundle_token: str = field(repr=False)
    discovery_scope: tuple = None


def parse_plan(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate field")
        return result
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_PLAN_BYTES:
        raise ValueError("Invalid plan size")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    required = {"url", "ca_file", "audio_port", "members", "bundle_token"}
    if not isinstance(data, dict) or set(data) not in (required, required | {"discovery"}):
        raise ValueError("Invalid plan")
    url = data["url"]
    if not isinstance(url, str):
        raise ValueError("Invalid endpoint")
    parsed = urlsplit(url)
    if (parsed.scheme != "wss" or parsed.hostname != "127.0.0.1"
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.path != "/media/multiplex"
            or not parsed.port):
        raise ValueError("Loopback WSS required")
    ca = data["ca_file"]
    if not isinstance(ca, str) or not os.path.isabs(ca) or not os.path.isfile(ca):
        raise ValueError("Explicit CA required")
    port = data["audio_port"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid audio port")
    token = data["bundle_token"]
    if token is not None and (not isinstance(token, str) or not TOKEN.fullmatch(token)):
        raise ValueError("Invalid ticket")
    items = data["members"]
    if "discovery" in data:
        scope = data["discovery"]
        if (items is not None or token is not None or not isinstance(scope,dict)
                or set(scope)!={"business_id","pbx_id"}
                or any(type(v) is not int or not 1 <= v <= 2**63-1 for v in scope.values())):
            raise ValueError("Invalid discovery plan")
        return Plan(url,ca,port,(),None,(scope["business_id"],scope["pbx_id"]))
    if not isinstance(items, list) or not 1 <= len(items) <= 4:
        raise ValueError("Invalid member count")
    now = time.monotonic()
    grants = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {
                "session_id", "generation", "audio_uuid", "ttl_seconds"}:
            raise ValueError("Invalid member")
        ttl = item["ttl_seconds"]
        if type(ttl) is not int or not 1 <= ttl <= 60:
            raise ValueError("Invalid grant deadline")
        grants.append(Grant(canonical(item["session_id"]), canonical(item["generation"]),
                            canonical(item["audio_uuid"]), now + ttl))
    if len({g.session_id for g in grants}) != len(grants) or len({
            g.audio_uuid for g in grants}) != len(grants):
        raise ValueError("Duplicate member")
    return Plan(url, ca, port, tuple(grants), token)


async def resolve_discovery(plan, discover):
    if plan.discovery_scope is None or plan.members or plan.bundle_token is not None:
        raise ValueError("Discovery plan required")
    started = time.monotonic()
    items = await asyncio.wait_for(discover(plan),3)
    if not isinstance(items,list) or not 1 <= len(items) <= 4:
        raise ValueError("No authorized members")
    grants = []
    for item in items:
        if not isinstance(item,dict) or set(item)!={"session_id","generation","audio_uuid","ttl_ms"}:
            raise ValueError("Invalid discovery member")
        ttl = item["ttl_ms"]
        if type(ttl) is not int or not 1000 <= ttl <= 15000:
            raise ValueError("Invalid discovery deadline")
        expires = started + ttl/1000
        if expires <= time.monotonic():
            raise ValueError("Discovery expired")
        grants.append(Grant(canonical(item["session_id"]),canonical(item["generation"]),
                            canonical(item["audio_uuid"]),expires))
    if len({m.session_id for m in grants}) != len(grants) or len({
            m.audio_uuid for m in grants}) != len(grants):
        raise ValueError("Duplicate discovery members")
    return replace(plan,members=tuple(grants),discovery_scope=None)


class AdmissionWindow:
    """Bounded, single-use UUID admission shared with AudioSocket reader threads."""
    def __init__(self, grants):
        self._lock = threading.Lock()
        self._permits = {g.audio_uuid:g.expires_at for g in grants}
        self._seen = set(self._permits)

    def allow(self, grant, deadline):
        with self._lock:
            if (grant.audio_uuid in self._seen or len(self._seen)>=68
                    or len(self._permits)>=4 or deadline<=time.monotonic()):
                return False
            self._seen.add(grant.audio_uuid)
            self._permits[grant.audio_uuid] = min(grant.expires_at,deadline)
            return True

    def admit(self, audio_uuid):
        with self._lock:
            deadline = self._permits.pop(audio_uuid,None)
            return deadline is not None and time.monotonic()<deadline

    def discard(self, audio_uuid):
        with self._lock:
            self._permits.pop(audio_uuid,None)

    def seen(self):
        with self._lock:
            return tuple(self._seen)


def detach(bridge, member):
    bridge.unbind(member)
    bridge.server.shutdown_exact(member.audio_uuid,member.audio_connection)


async def maintain_members(bridge, transport, members, worker, *, independent=False,
                           plan=None, acquire_update=None, admission=None,
                           discovery_plan=None, discover=None):
    """Poll exact physical membership on the owner loop, serialize removals.

    An expired or detached member is locally muted immediately. Only a
    confirmed removal or revocation frees its slot; never retry a control.
    """
    active = {m.session_id:m for m in members}
    removing = None
    renewal = None
    adding = None
    pending = {}
    next_discovery = 0.0
    was_ready = False
    while not worker.done():
        if not was_ready:
            if not all(bridge.is_audio_current(m) for m in active.values()):
                return False
            was_ready = transport.ready
        elif not transport.ready:
            return False
        if was_ready:
            if not independent:
                if not all(transport.member_current(m) for m in active.values()):
                    return False
            else:
                if adding is not None and not transport.update_pending:
                    new = adding
                    adding = None
                    if transport.contains_member(new):
                        active[new.session_id] = new
                    else:
                        detach(bridge,new)
                if renewal is not None and not transport.update_pending:
                    old,new = renewal
                    renewal = None
                    if transport.contains_member(new) and bridge.is_audio_current(new):
                        active[old.session_id] = new
                    else:
                        # Denied renewal is not retried; detach the old member.
                        bridge.unbind(old)
                        bridge.server.shutdown_exact(old.audio_uuid,old.audio_connection)
                # Remote revoke is distinguishable from expired local authority.
                for sid, member in list(active.items()):
                    if not transport.contains_member(member):
                        bridge.unbind(member)
                        bridge.server.shutdown_exact(member.audio_uuid,member.audio_connection)
                        active.pop(sid)
                        if removing is member:
                            removing = None
                if not active:
                    return False
                for member in tuple(active.values()):
                    if bridge.is_audio_current(member):
                        continue
                    bridge.unbind(member)
                    bridge.server.shutdown_exact(member.audio_uuid,member.audio_connection)
                    if removing is member:
                        if not transport.update_pending:
                            # No acknowledgement and still registered: ambiguous.
                            return False
                        continue
                    if transport.update_pending:
                        continue
                    if not transport.offer_update("remove",member):
                        return False
                    removing = member
                if (acquire_update is not None and not transport.update_pending
                        and removing is None and renewal is None and adding is None):
                    # One HTTPS request and one WSS control at a time.
                    due = sorted((m for m in active.values()
                                  if transport.member_current(m)
                                  and m.expires_at-time.monotonic() <= 5),
                                 key=lambda m:m.expires_at)
                    if due:
                        old = due[0]
                        tunnel_id = transport.tunnel_id
                        started = time.monotonic()
                        try:
                            if tunnel_id is None:
                                raise ValueError("Tunnel identity required")
                            result = await asyncio.wait_for(
                                acquire_update(plan,tunnel_id,old,"renew"),3)
                            if (not isinstance(result,dict) or set(result)!={"ticket","ttl_ms"}
                                    or not isinstance(result["ticket"],str)
                                    or not TOKEN.fullmatch(result["ticket"])
                                    or type(result["ttl_ms"]) is not int
                                    or not 1000<=result["ttl_ms"]<=15000
                                    or transport.tunnel_id != tunnel_id
                                    or not transport.member_current(old)):
                                raise ValueError("Invalid or stale renewal")
                            new = replace(old,expires_at=started+result["ttl_ms"]/1000)
                            if not transport.offer_renewal(old,new,ticket=result["ticket"],
                                                           commit=bridge.commit_renewal):
                                raise ValueError("Renewal not admitted")
                            renewal = (old,new)
                        except Exception:
                            # No retries or resurrection. Other sessions may survive.
                            bridge.unbind(old)
                            bridge.server.shutdown_exact(old.audio_uuid,old.audio_connection)
                if discover is not None:
                    # Only authorized candidates may open one physical socket.
                    now = time.monotonic()
                    for sid,(grant,deadline) in list(pending.items()):
                        if now>=deadline or now>=grant.expires_at:
                            admission.discard(grant.audio_uuid)
                            pending.pop(sid)
                    # Also close a late registration that raced an expired permit.
                    keep = {m.audio_uuid for m in active.values()}
                    keep.update(g.audio_uuid for g,_ in pending.values())
                    if adding is not None:
                        keep.add(adding.audio_uuid)
                    for audio_uuid in admission.seen():
                        if audio_uuid not in keep:
                            conn = bridge.server.connection_identity(audio_uuid)
                            if conn is not None:
                                bridge.server.shutdown_exact(audio_uuid,conn)
                    idle = (not transport.update_pending and removing is None
                            and renewal is None and adding is None)
                    if idle and len(active)<4:
                        for sid,(grant,deadline) in list(pending.items()):
                            conn = bridge.server.connection_identity(grant.audio_uuid)
                            if conn is None:
                                continue
                            pending.pop(sid)
                            admission.discard(grant.audio_uuid)
                            tunnel_id = transport.tunnel_id
                            started = time.monotonic()
                            try:
                                if tunnel_id is None or started>=deadline or started>=grant.expires_at:
                                    raise ValueError("Expired admission")
                                candidate = LocalMember(sid,grant.generation,grant.audio_uuid,conn,grant.expires_at)
                                result = await asyncio.wait_for(
                                    acquire_update(plan,tunnel_id,candidate,"add"),3)
                                if (not isinstance(result,dict) or set(result)!={"ticket","ttl_ms"}
                                        or not isinstance(result["ticket"],str)
                                        or not TOKEN.fullmatch(result["ticket"])
                                        or type(result["ttl_ms"]) is not int
                                        or not 1000<=result["ttl_ms"]<=15000
                                        or transport.tunnel_id!=tunnel_id
                                        or time.monotonic()>=deadline
                                        or time.monotonic()>=candidate.expires_at
                                        or not bridge.server.is_connection_current(grant.audio_uuid,conn)):
                                    raise ValueError("Invalid or stale addition")
                                new = replace(candidate,expires_at=started+result["ttl_ms"]/1000)
                                bridge.bind(new)
                                if not transport.offer_update("add",new,ticket=result["ticket"]):
                                    bridge.unbind(new)
                                    raise ValueError("Addition not admitted")
                                adding = new
                            except Exception:
                                bridge.server.shutdown_exact(grant.audio_uuid,conn)
                            break
                        # Discovery is read-only; failed polls never extend a
                        # current grant, or cause retry of a spent admission.
                        if (adding is None and not transport.update_pending
                                and len(active)+len(pending)<4 and now>=next_discovery):
                            next_discovery = now+1
                            try:
                                snapshot = await resolve_discovery(discovery_plan,discover)
                            except Exception:
                                snapshot = None
                            if snapshot is not None and transport.ready:
                                for grant in snapshot.members:
                                    if len(active)+len(pending)>=4:
                                        break
                                    if grant.session_id in active or grant.session_id in pending:
                                        continue
                                    deadline = min(grant.expires_at,time.monotonic()+5)
                                    if admission.allow(grant,deadline):
                                        pending[grant.session_id] = (grant,deadline)
        await asyncio.sleep(0.01)
    await worker
    return was_ready


async def run_bundle(plan, *, listener_ready=None, acquire_ticket=None, independent=False,
                     acquire_update=None, discovery_plan=None, discover=None,
                     existing_bridge=None, existing_admission=None, allow_turnover=False):
    """Run one bundle; optionally detach members independently, never reconnect."""
    if plan.discovery_scope is not None or not 1 <= len(plan.members) <= 4:
        raise ValueError("Resolved authorized bundle required")
    if acquire_update is not None and not independent:
        raise ValueError("Renewal requires independent lifecycle mode")
    if discover is not None and (not independent or acquire_update is None
                                 or discovery_plan is None or discovery_plan.discovery_scope is None):
        raise ValueError("Dynamic discovery requires authenticated lifecycle mode")
    if (existing_bridge is None)!=(existing_admission is None):
        raise ValueError("Exact external audio owner and admission required")
    if allow_turnover and (existing_bridge is None or not independent or discover is None):
        raise ValueError("Turnover requires a trusted external discovery owner")
    admission = existing_admission if existing_bridge is not None else AdmissionWindow(plan.members)
    bridge = existing_bridge if existing_bridge is not None else AudioSocketMultiplexBridge(
        admit=admission.admit,port=plan.audio_port)
    worker = transport = None
    drained = False
    try:
        if existing_bridge is None:
            bridge.server.start()
        if listener_ready is not None:
            listener_ready.set()
        deadline = min(time.monotonic() + 3, *(g.expires_at for g in plan.members))
        # Capture exact socket identities before consuming the bundle ticket.
        bound = {}
        while time.monotonic() < deadline:
            for grant in plan.members:
                if grant.audio_uuid not in bound:
                    conn = bridge.server.connection_identity(grant.audio_uuid)
                    if conn is not None:
                        member = LocalMember(grant.session_id, grant.generation,
                                             grant.audio_uuid, conn, grant.expires_at)
                        bridge.bind(member)
                        bound[grant.audio_uuid] = member
            if any(not bridge.is_audio_current(m) for m in bound.values()):
                return False
            if len(bound) == len(plan.members):
                break
            await asyncio.sleep(0.01)
        if len(bound) != len(plan.members) or time.monotonic() >= deadline:
            return False
        members = tuple(bound[g.audio_uuid] for g in plan.members)
        # The ticket is minted only after exact local socket bindings exist.
        token = plan.bundle_token
        if acquire_ticket is None and token is None:
            raise ValueError("Missing ticket source")
        if acquire_ticket is not None:
            if token is not None:
                raise ValueError("Ambiguous ticket source")
            token = await asyncio.wait_for(acquire_ticket(plan), 3)
        if (not isinstance(token, str) or not TOKEN.fullmatch(token)
                or not all(bridge.is_audio_current(m) for m in members)):
            return False
        transport = MultiplexTransport(plan.url, ca_file=plan.ca_file, members=members,
            is_audio_current=bridge.is_audio_current, on_pcm=bridge.on_pcm)
        bridge.attach_transport(transport)
        worker = asyncio.create_task(transport.run(token))
        token = None
        result = await maintain_members(bridge,transport,members,worker,independent=independent,
                                      plan=plan,acquire_update=acquire_update,
                                      admission=admission,discovery_plan=discovery_plan,discover=discover)
        if allow_turnover:
            # A terminal ACK makes adapter.ready false before the close
            # handshake finishes. Wait for actual clean worker completion;
            # a network exception or missing ACK is never a clean drain.
            await asyncio.wait_for(asyncio.shield(worker),2)
            if transport.drained:
                # All discovered permits belong to the ended generation.
                # Never reissue them, including an unacknowledged addition.
                bridge.release_drained_transport(transport)
                for audio in admission.seen():
                    admission.retire(audio)
                    conn = bridge.server.connection_identity(audio)
                    if conn is not None:
                        bridge.server.shutdown_exact(audio,conn)
                drained = True
                return True
            return False
        return result
    finally:
        if not drained:
            bridge.close()
            if worker is not None:
                if not worker.done():
                    worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
            await asyncio.get_running_loop().run_in_executor(None, bridge.server.stop)


def rehearsal_main():
    # No grant details in logs, even when input or TLS setup is malformed.
    try:
        raw = sys.stdin.buffer.readline(MAX_PLAN_BYTES + 1)
        plan = parse_plan(raw)
        raw = None
        async def execute():
            resolved = plan
            acquire = None
            renew = None
            poll = None
            if plan.bundle_token is None:
                try:
                    from .media_multiplex_issuer import acquire_ticket, discover_members, acquire_update
                except ImportError:
                    from media_multiplex_issuer import acquire_ticket, discover_members
                acquire = acquire_ticket
                if plan.discovery_scope is not None:
                    resolved = await resolve_discovery(plan,discover_members)
                    renew = acquire_update
                    poll = discover_members
            return await run_bundle(resolved,acquire_ticket=acquire,
                independent=plan.discovery_scope is not None,acquire_update=renew,
                discovery_plan=plan if poll else None,discover=poll)
        return 0 if asyncio.run(execute()) else 1
    except KeyboardInterrupt:
        return 130
    except Exception:
        LOG.error("Multiplex rehearsal failed; fresh authorization required")
        return 1
