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


async def maintain_members(bridge, transport, members, worker, *, independent=False,
                           plan=None, acquire_update=None):
    """Poll exact physical membership on the owner loop, serialize removals.

    An expired or detached member is locally muted immediately. Only a
    confirmed removal or revocation frees its slot; never retry a control.
    """
    active = {m.session_id:m for m in members}
    removing = None
    renewal = None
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
                        and removing is None and renewal is None):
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
        await asyncio.sleep(0.01)
    await worker
    return was_ready


async def run_bundle(plan, *, listener_ready=None, acquire_ticket=None, independent=False,
                     acquire_update=None):
    """Run one bundle; optionally detach members independently, never reconnect."""
    if plan.discovery_scope is not None or not 1 <= len(plan.members) <= 4:
        raise ValueError("Resolved authorized bundle required")
    if acquire_update is not None and not independent:
        raise ValueError("Renewal requires independent lifecycle mode")
    remaining = {grant.audio_uuid for grant in plan.members}
    admission_lock = threading.Lock()

    def admit(audio_uuid):
        with admission_lock:
            if audio_uuid not in remaining:
                return False
            remaining.remove(audio_uuid)
            return True

    bridge = AudioSocketMultiplexBridge(admit=admit, port=plan.audio_port)
    worker = None
    try:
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
        return await maintain_members(bridge,transport,members,worker,independent=independent,
                                      plan=plan,acquire_update=acquire_update)
    finally:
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
            if plan.bundle_token is None:
                try:
                    from .media_multiplex_issuer import acquire_ticket, discover_members, acquire_update
                except ImportError:
                    from media_multiplex_issuer import acquire_ticket, discover_members
                acquire = acquire_ticket
                if plan.discovery_scope is not None:
                    resolved = await resolve_discovery(plan,discover_members)
                    renew = acquire_update
            return await run_bundle(resolved,acquire_ticket=acquire,
                independent=plan.discovery_scope is not None,acquire_update=renew)
        return 0 if asyncio.run(execute()) else 1
    except KeyboardInterrupt:
        return 130
    except Exception:
        LOG.error("Multiplex rehearsal failed; fresh authorization required")
        return 1
