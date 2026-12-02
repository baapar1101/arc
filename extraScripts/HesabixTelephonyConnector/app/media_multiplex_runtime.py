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


async def run_bundle(plan, *, listener_ready=None, acquire_ticket=None):
    """Run one bundle; end on any lost physical member, never reconnect."""
    if plan.discovery_scope is not None or not 1 <= len(plan.members) <= 4:
        raise ValueError("Resolved authorized bundle required")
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
        was_ready = False
        while not worker.done():
            if not all(bridge.is_audio_current(m) for m in members):
                return False
            if transport.ready:
                was_ready = True
            elif was_ready:
                # Authorization is gone. No retry or legacy fallback.
                return False
            if was_ready and not all(transport.member_current(m) for m in members):
                return False
            await asyncio.sleep(0.01)
        await worker
        return was_ready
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
            if plan.bundle_token is None:
                try:
                    from .media_multiplex_issuer import acquire_ticket, discover_members
                except ImportError:
                    from media_multiplex_issuer import acquire_ticket, discover_members
                acquire = acquire_ticket
                if plan.discovery_scope is not None:
                    resolved = await resolve_discovery(plan,discover_members)
            return await run_bundle(resolved,acquire_ticket=acquire)
        return 0 if asyncio.run(execute()) else 1
    except KeyboardInterrupt:
        return 130
    except Exception:
        LOG.error("Multiplex rehearsal failed; fresh authorization required")
        return 1
