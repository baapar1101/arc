"""Private single-generation WSS transport for Multiplex V3.

Asyncio owner loop only; no AMI, production route, legacy fallback, or retry.
The host supplies fresh tickets, verified CA, and exact local audio identities.
The caller must marshal audio-thread callbacks onto the owner loop with its own
bounded admission; this class does not create threads or own physical sockets.
"""
from __future__ import annotations

import asyncio
from collections import deque
import ssl
import time
from urllib.parse import urlsplit

try:
    from .media_multiplex import MultiplexSessionAdapter, LocalMember, TOKEN, pcm_checked
except ImportError:
    from media_multiplex import MultiplexSessionAdapter, LocalMember, TOKEN, pcm_checked


class MultiplexTransport:
    def __init__(self, url, *, ca_file, members, is_audio_current, on_pcm):
        parsed = urlsplit(url)
        if (parsed.scheme != "wss" or parsed.hostname != "127.0.0.1"
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path != "/media/multiplex" or not parsed.port):
            raise ValueError("Private loopback WSS rehearsal endpoint required")
        self._ssl = ssl.create_default_context(cafile=ca_file)
        self._ssl.minimum_version = ssl.TLSVersion.TLSv1_2
        self._url = url
        self._adapter = MultiplexSessionAdapter(members)
        self._is_audio_current = is_audio_current
        self._on_pcm = on_pcm
        self._queue = deque(maxlen=32)
        self._control = None
        self._awaiting = False
        self._renewal = None
        self._state = "new"
        self._loop = None
        self._stop = False
        self.dropped = 0

    @property
    def drained(self):
        return self._adapter.drained and self._state=="closed"

    @property
    def ready(self):
        return self._state == "running" and not self._stop and self._adapter.ready

    def _owner(self):
        if self._loop is not asyncio.get_running_loop():
            raise RuntimeError("Transport requires its owner event loop")

    def stop(self):
        # A trusted host may invalidate an attached transport before run().
        # Such a transport is permanently closed, not reusable with a ticket.
        if self._state == "new":
            self._loop = asyncio.get_running_loop()
            self._state = "closed"
        self._owner()
        self._stop = True
        self._queue.clear()
        self._control = None
        self._adapter.disconnect()
        self._renewal = None

    def offer_pcm(self, member, connection, pcm):
        """Queue admission only, never a guarantee of delivery."""
        self._owner()
        pcm_checked(pcm)
        if (not self.ready or not isinstance(member,LocalMember)
                or not self._is_audio_current(member)
                or self._adapter.from_audio(member,connection,pcm) is None):
            return False
        if len(self._queue) == self._queue.maxlen:
            self.dropped += 1
        self._queue.append((time.monotonic(),member,connection,pcm))
        return True

    def offer_update(self, action, member, *, ticket=None):
        """Queue one control; completion is reflected in exact member state."""
        self._owner()
        if not self.ready or self._control is not None or self._awaiting:
            return False
        if not isinstance(member,LocalMember):
            return False
        if action != "remove" and not self._is_audio_current(member):
            return False
        try:
            raw = self._adapter.request(action,member,ticket=ticket)
        except ValueError:
            return False
        self._control = raw
        self._awaiting = True
        return True

    def offer_renewal(self, old, new, *, ticket, commit):
        """Keep old physical authorization until the exact remote ACK arrives."""
        self._owner()
        if (not self.ready or self._control is not None or self._awaiting
                or not isinstance(old,LocalMember) or not isinstance(new,LocalMember)
                or not self.member_current(old) or not callable(commit)):
            return False
        if ((old.session_id,old.generation,old.audio_uuid) !=
                (new.session_id,new.generation,new.audio_uuid)
                or old.audio_connection is not new.audio_connection
                or new.expires_at <= old.expires_at):
            return False
        try:
            raw = self._adapter.request("renew",new,ticket=ticket)
        except ValueError:
            return False
        self._renewal = (old,new,commit)
        self._control = raw
        self._awaiting = True
        return True

    @property
    def tunnel_id(self):
        return self._adapter.tunnel_id if self.ready else None

    @property
    def update_pending(self):
        return self._awaiting

    def contains_member(self, member):
        self._owner()
        return self.ready and self._adapter.contains(member)

    def member_current(self, member):
        self._owner()
        return (self.ready and self._is_audio_current(member)
                and self._adapter.from_audio(member,member.audio_connection,b"\x00\x00") is not None)

    async def run(self, bundle_token):
        """Run once. Any ambiguity invalidates the generation; no reconnect."""
        if self._state != "new":
            raise RuntimeError("Transport cannot restart")
        self._loop = asyncio.get_running_loop()
        self._state = "connecting"
        reader = None
        try:
            if not isinstance(bundle_token,str) or not TOKEN.fullmatch(bundle_token):
                raise ValueError("Invalid bundle ticket")
            # websockets 13 legacy API supports Python 3.8 and bounded receive
            # queues. No proxy, compression or insecure SSL option.
            from websockets.legacy.client import connect
            async with connect(self._url, ssl=self._ssl, open_timeout=3,
                    close_timeout=0.25,max_size=4132,max_queue=8,
                    compression=None,ping_interval=10,ping_timeout=3) as ws:
                try:
                    await asyncio.wait_for(ws.send(bundle_token),0.25)
                    bundle_token = None
                    self._adapter.observe(await asyncio.wait_for(ws.recv(),3))
                    if not self._adapter.ready or self._stop:
                        return
                    self._state = "running"
                    reader = asyncio.create_task(ws.recv())
                    while not self._stop and self._adapter.check_deadline():
                        if self._control is not None:
                            raw,self._control = self._control,None
                            await asyncio.wait_for(ws.send(raw),0.25)
                            raw = None
                        done,_ = await asyncio.wait({reader},timeout=0.01)
                        if done:
                            message = reader.result()
                            reader = None
                            if isinstance(message,str):
                                self._adapter.observe(message)
                                # An unrelated revocation may arrive during a
                                # pending control; it is not an acknowledgement.
                                self._awaiting = self._adapter.update_pending
                                if not self._awaiting and self._renewal is not None:
                                    old,new,commit = self._renewal
                                    self._renewal = None
                                    if self._adapter.contains(new):
                                        if not commit(old,new):
                                            raise ValueError("Stale local renewal acknowledgement")
                            elif self.ready:
                                result = self._adapter.to_audio(message)
                                if result is not None:
                                    member,pcm = result
                                    if self._is_audio_current(member) and self.member_current(member):
                                        self._on_pcm(member,pcm)
                            if self._stop or not self._adapter.ready:
                                break
                            reader = asyncio.create_task(ws.recv())
                        # Recheck exact local binding and deadline at send time,
                        # including after a queued frame's member was removed.
                        for _ in range(4):
                            if not self._queue or not self.ready:
                                break
                            queued,member,connection,pcm = self._queue.popleft()
                            if time.monotonic()-queued > 0.1 or not self._is_audio_current(member):
                                self.dropped += 1
                                continue
                            frame = self._adapter.from_audio(member,connection,pcm)
                            if frame is None:
                                self.dropped += 1
                                continue
                            await asyncio.wait_for(ws.send(frame),0.25)
                finally:
                    # Stop accepting frames before the network close handshake.
                    self._state = "closing"
                    self._stop = True
                    self._adapter.disconnect()
                    self._queue.clear()
                    self._control = None
                    if reader is not None:
                        reader.cancel()
                        await asyncio.gather(reader,return_exceptions=True)
                        reader = None
        finally:
            self._state = "closed"
            self._stop = True
            self._adapter.disconnect()
            self._queue.clear()
            self._control = None
            self._awaiting = False
            self._renewal = None
            if reader is not None:
                reader.cancel()
                await asyncio.gather(reader,return_exceptions=True)
