"""Opt-in read-only AMI evidence adapter for the private media rehearsal.

No live API mount, no PBX commands, no credential creation. A trusted local
launcher supplies a credential-bound host, exact captured media observation,
and original command ActionID/Uniqueid from its own AMI correlation. AMI
events are only additional evidence; they cannot construct a bridge or fence.
"""
from __future__ import annotations

import asyncio
import json
import socket
from dataclasses import dataclass, field
import uuid


def _header(value, *, limit=256):
    if (not isinstance(value,str) or not 1<=len(value)<=limit
            or not value.isascii() or any(ord(c)<32 or ord(c)==127 for c in value)):
        raise ValueError("Invalid AMI header")
    return value


@dataclass(frozen=True)
class PreparedBridge:
    host: object = field(repr=False)
    action_id: str
    unique_id: str

    def __post_init__(self):
        _header(self.action_id)
        _header(self.unique_id)


class AmiLifecycleObserver:
    """Single PBX, single authenticated event stream, one owner event loop."""
    def __init__(self,runtime, *, business_id,pbx_id, recycle=False):
        if any(type(v) is not int or v<1 for v in (business_id,pbx_id)):
            raise ValueError("Invalid AMI scope")
        if type(recycle) is not bool or (recycle and not runtime._recycle_hosts):
            raise ValueError("Evidence recycling requires host recycling")
        self._recycle = recycle
        self._limit = 64 if recycle else 4
        self._seen_audio = set()
        self.runtime = runtime
        self.scope = (business_id,pbx_id)
        self._loop = asyncio.get_running_loop()
        self._prepared = {}
        self._active = {}
        self._seen = set()
        self._seen_uids = set()
        self._closed = False
        self._running = False

    def _owner(self):
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("AMI observer requires owner loop")

    def prepare(self, prepared):
        """In-process only, never from untrusted event fields or HTTP."""
        self._owner()
        if (self._closed or not isinstance(prepared,PreparedBridge)
                or len(self._seen)>=self._limit or len(self._active)+len(self._prepared)>=4
                or prepared.action_id in self._seen
                or prepared.unique_id in self._seen_uids
                or prepared.unique_id.lower() in ("<null>","null","(null)")
                or any(p.unique_id==prepared.unique_id for p in self._prepared.values())
                or any(p.unique_id==prepared.unique_id for p,_ in self._active.values())):
            return False
        host = prepared.host
        obs = host.capture[0]
        if (obs.audio_uuid in self._seen_audio or host.hub is not self.runtime.hub
                or host.coordinator.store is not self.runtime.store
                or (obs.business_id,obs.pbx_id)!=self.scope
                or not host.hub.active_bridge_capture_is_current(host.capture)):
            return False
        self._seen.add(prepared.action_id)
        self._seen_uids.add(prepared.unique_id)
        self._seen_audio.add(obs.audio_uuid)
        self._prepared[prepared.action_id] = prepared
        return True

    async def observe(self,event):
        """Called serially by the owned, authenticated AMI reader."""
        self._owner()
        if self._closed:
            return False
        kind = event.get("Event")
        if kind=="OriginateResponse":
            aid = event.get("ActionID")
            prepared = self._prepared.get(aid)
            if prepared is None or event.get("Uniqueid")!=prepared.unique_id:
                return False
            self._prepared.pop(aid)
            if event.get("Response")!="Success":
                return False
            return await self._activate(prepared)
        if kind=="Hangup":
            uid = event.get("Uniqueid")
            # Never use Linkedid, extension, channel string or a session ID
            # supplied by AMI as proof of which physical leg has ended.
            for aid,prepared in list(self._prepared.items()):
                if prepared.unique_id==uid:
                    self._prepared.pop(aid)
            for aid,(prepared,_) in list(self._active.items()):
                if prepared.unique_id==uid:
                    await self._retire(aid)
                    return True
        return False

    async def reap_inactive(self):
        self._owner()
        if self._recycle:
            for aid,(prepared,handle) in tuple(self._active.items()):
                if not prepared.host.coordinator.current(handle):
                    await self._retire(aid)

    async def accept_confirmed(self,prepared):
        """Trusted local dispatcher confirmation, not a public event endpoint."""
        self._owner()
        await self.reap_inactive()
        if not self.prepare(prepared):
            return False
        self._prepared.pop(prepared.action_id,None)
        return await self._activate(prepared)

    async def _activate(self,prepared):
        aid = prepared.action_id
        host = prepared.host
        if not host.hub.active_bridge_capture_is_current(host.capture):
            return False
        handle = await self.runtime.register_host(host)
        if handle is None:
            return False
        self._active[aid] = (prepared,handle)
        if (handle.observation!=host.capture[0]
                or not host.hub.active_bridge_capture_is_current(host.capture)):
            await self._retire(aid)
            return False
        return True

    async def _retire(self,aid):
        prepared,handle = self._active.pop(aid)
        try:
            await prepared.host.coordinator.end(handle)
        except BaseException:
            # The runtime must not remain available if revocation is uncertain.
            await self.runtime.close()
            raise

    async def close(self):
        self._owner()
        self._closed = True
        self._prepared.clear()
        for aid in list(self._active):
            await self._retire(aid)


async def _message(reader, *, timeout):
    raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"),timeout)
    if len(raw)>8192:
        raise ValueError("AMI frame too large")
    result = {}
    duplicate = False
    for line in raw[:-4].decode("utf-8","strict").split("\r\n"):
        if ": " not in line:
            raise ValueError("Invalid AMI frame")
        key,value = line.split(": ",1)
        if key in result:
            duplicate = True
        result[key] = value
    if duplicate:
        # Duplicate relevant headers are ambiguous, not last-write-wins.
        if result.get("Event") in ("OriginateResponse","Hangup") or "Response" in result:
            raise ValueError("Ambiguous AMI frame")
        return {}
    return result


async def run_ami_observer(observer, *, port, username, secret):
    """One local AMI login, then read only. Disconnect revokes observed handles.

    Configure a dedicated AMI account with only necessary read permissions.
    Loopback transport only; never expose AMI over an untrusted network.
    No automatic reconnect or command replay. Idle limit is a rehearsal bound.
    """
    observer._owner()
    if observer._running or observer._closed:
        raise RuntimeError("AMI observer cannot restart")
    observer._running = True
    writer = None
    try:
        if type(port) is not int or not 1<=port<=65535:
            raise ValueError("Invalid AMI port")
        username,secret = _header(username),_header(secret,limit=512)
        reader,writer = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1",port,limit=8192),3)
        greeting = await asyncio.wait_for(reader.readline(),3)
        if not greeting.startswith(b"Asterisk Call Manager/") or len(greeting)>128:
            raise ValueError("Invalid AMI greeting")
        aid = str(uuid.uuid4())
        writer.write(("Action: Login\r\nUsername: "+username+"\r\nSecret: "+secret+
                      "\r\nEvents: on\r\nActionID: "+aid+"\r\n\r\n").encode("ascii"))
        await asyncio.wait_for(writer.drain(),1)
        # Ignore pre-authentication events, but never accept a mismatched reply.
        async with asyncio.timeout(3):
            for _ in range(16):
                reply = await _message(reader,timeout=3)
                if "Response" in reply:
                    if reply.get("ActionID")!=aid or reply["Response"]!="Success":
                        raise ValueError("AMI login rejected")
                    break
            else:
                raise ValueError("AMI login unconfirmed")
        secret = None
        while True:
            event = await _message(reader,timeout=60)
            await observer.observe(event)
    except asyncio.IncompleteReadError:
        return
    finally:
        try:
            await observer.close()
        finally:
            if writer is not None:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(),1)
                except (OSError,TimeoutError):
                    pass


async def run_dispatch_evidence(observer,sock,resolve_host, *, begin_join=None):
    """Consume a trusted inherited socketpair; no network/HTTP entry point.

    resolve_host is supplied by the trusted launcher and returns a separately
    authenticated credential-bound host for an exact current MediaHub capture.
    A dispatcher packet can never create credentials or an observation.
    Do not run this and the independent AMI reader on the same observer.
    """
    observer._owner()
    if observer._running or observer._closed:
        raise RuntimeError("AMI observer cannot restart")
    observer._running = True
    accepted = {}
    pending = {}
    seen_actions,seen_uids,seen_keys,seen_audio = set(),set(),set(),set()
    receive = None
    try:
        if (sock.family!=socket.AF_UNIX
                or sock.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE)!=socket.SOCK_SEQPACKET
                or not callable(resolve_host)
                or (begin_join is not None and not callable(begin_join))):
            raise ValueError("Private inherited evidence socket required")
        sock.getpeername()
        sock.setblocking(False)
        def unique(pairs):
            data = dict(pairs)
            if len(data)!=len(pairs):
                raise ValueError("Duplicate evidence field")
            return data
        while True:
            # Retain one outstanding receive across poll timeouts, so a
            # detach packet cannot be discarded by cancellation.
            if receive is None:
                receive = asyncio.create_task(observer._loop.sock_recv(sock,2049))
            if pending:
                done,_ = await asyncio.wait({receive},timeout=.02)
                if not done:
                    for aid,(identity,attempt,deadline) in list(pending.items()):
                        if observer._loop.time()>=deadline or not observer.runtime.ready:
                            pending.pop(aid,None)
                            continue
                        host = attempt()
                        if host is None:
                            continue
                        pending.pop(aid,None)
                        if host is False:
                            continue
                        obs = host.capture[0]
                        if (obs.business_id,obs.pbx_id,obs.session_id,obs.call_id,obs.audio_uuid)!=tuple(
                                identity[k] for k in ("business_id","pbx_id","session_id","call_id","audio_uuid")):
                            continue
                        if await observer.accept_confirmed(PreparedBridge(host,aid,identity["unique_id"])):
                            accepted[aid] = identity
                    continue
            raw = await receive
            receive = None
            if not raw:
                return
            if len(raw)>2048:
                raise ValueError("Evidence packet too large")
            data = json.loads(raw.decode("ascii"),object_pairs_hook=unique)
            if not isinstance(data,dict) or set(data)!={
                    "type","business_id","pbx_id","command_id","action_id",
                    "unique_id","session_id","audio_uuid","call_id"}:
                raise ValueError("Invalid evidence packet")
            if (any(type(data[k]) is not int or data[k]<1 for k in ("business_id","pbx_id","call_id"))
                    or (data["business_id"],data["pbx_id"])!=observer.scope
                    or data["type"] not in ("confirmed","ended","detached")):
                raise ValueError("Invalid evidence scope")
            for k in ("command_id","action_id","unique_id"):
                _header(data[k])
            for k in ("session_id","audio_uuid"):
                if str(uuid.UUID(data[k]))!=data[k]:
                    raise ValueError("Invalid evidence UUID")
            aid = data["action_id"]
            identity = dict(data,type="confirmed")
            if data["type"] in ("ended","detached"):
                if aid in pending and pending[aid][0]==identity:
                    pending.pop(aid,None)
                if accepted.get(aid)==identity:
                    accepted.pop(aid,None)
                    # Physical detach revokes media, not PBX call status.
                    if aid in observer._active:
                        await observer._retire(aid)
                continue
            await observer.reap_inactive()
            for retired in tuple(accepted):
                if retired not in observer._active:
                    accepted.pop(retired,None)
            if aid in accepted or aid in observer._seen or len(observer._seen)>=observer._limit:
                continue
            if begin_join is not None or observer._recycle:
                uid = data["unique_id"]
                key = tuple(data[k] for k in ("business_id","pbx_id","session_id","call_id","audio_uuid"))
                # First sight consumes identity even on timeout/denial.
                if (len(seen_actions)>=observer._limit or aid in seen_actions or uid in seen_uids
                        or key in seen_keys or data["audio_uuid"] in seen_audio
                        or uid.lower() in ("<null>","null","(null)")):
                    continue
                seen_actions.add(aid)
                seen_uids.add(uid)
                seen_keys.add(key)
                seen_audio.add(data["audio_uuid"])
                if len(pending)+len(observer._active)+len(observer._prepared)>=4:
                    continue
                if begin_join is not None:
                    attempt = begin_join(identity)
                    if attempt is not None:
                        pending[aid] = (identity,attempt,observer._loop.time()+1.0)
                    continue
            host = resolve_host(identity)
            if host is None:
                continue
            obs = host.capture[0]
            if (obs.business_id,obs.pbx_id,obs.session_id,obs.call_id,obs.audio_uuid)!=(
                    data["business_id"],data["pbx_id"],data["session_id"],data["call_id"],data["audio_uuid"]):
                continue
            if await observer.accept_confirmed(PreparedBridge(host,aid,data["unique_id"])):
                accepted[aid] = identity
    finally:
        pending.clear()
        if receive is not None:
            receive.cancel()
            await asyncio.gather(receive,return_exceptions=True)
        try:
            await observer.close()
        finally:
            sock.close()
