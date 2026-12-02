"""Opt-in read-only AMI evidence adapter for the private media rehearsal.

No live API mount, no PBX commands, no credential creation. A trusted local
launcher supplies a credential-bound host, exact captured media observation,
and original command ActionID/Uniqueid from its own AMI correlation. AMI
events are only additional evidence; they cannot construct a bridge or fence.
"""
from __future__ import annotations

import asyncio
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
    def __init__(self,runtime, *, business_id,pbx_id):
        if any(type(v) is not int or v<1 for v in (business_id,pbx_id)):
            raise ValueError("Invalid AMI scope")
        self.runtime = runtime
        self.scope = (business_id,pbx_id)
        self._loop = asyncio.get_running_loop()
        self._prepared = {}
        self._active = {}
        self._seen = set()
        self._closed = False
        self._running = False

    def _owner(self):
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("AMI observer requires owner loop")

    def prepare(self, prepared):
        """In-process only, never from untrusted event fields or HTTP."""
        self._owner()
        if (self._closed or not isinstance(prepared,PreparedBridge)
                or len(self._seen)>=4 or prepared.action_id in self._seen
                or any(p.unique_id==prepared.unique_id for p in self._prepared.values())
                or any(p.unique_id==prepared.unique_id for p,_ in self._active.values())):
            return False
        host = prepared.host
        obs = host.capture[0]
        if (host.hub is not self.runtime.hub
                or host.coordinator.store is not self.runtime.store
                or (obs.business_id,obs.pbx_id)!=self.scope
                or not host.hub.active_bridge_capture_is_current(host.capture)):
            return False
        self._seen.add(prepared.action_id)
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
            host = prepared.host
            if not host.hub.active_bridge_capture_is_current(host.capture):
                return False
            handle = await self.runtime.register_host(host)
            if handle is None:
                return False
            # Retain exact handle even if the post-registration capture fails.
            self._active[aid] = (prepared,handle)
            if (handle.observation!=host.capture[0]
                    or not host.hub.active_bridge_capture_is_current(host.capture)):
                await self._retire(aid)
                return False
            return True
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
