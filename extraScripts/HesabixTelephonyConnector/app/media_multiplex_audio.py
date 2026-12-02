"""Opt-in AudioSocket thread boundary for a single Multiplex V3 transport.

Only the trusted owner loop binds independently authorized LocalMembers.
No ticket acquisition, reconnect, legacy fallback, or main.py wiring.
"""
from __future__ import annotations

import asyncio
from collections import deque
import threading
import time

try:
    from .media_audiosocket import AudioSocketServer
    from .media_multiplex import LocalMember, pcm_checked
except ImportError:
    from media_audiosocket import AudioSocketServer
    from media_multiplex import LocalMember, pcm_checked


class AudioSocketMultiplexBridge:
    def __init__(self, *, admit, host="127.0.0.1", port=9092,
                 on_connect=None,on_hangup=None):
        if host != "127.0.0.1" or not callable(admit):
            raise ValueError("Explicit loopback admission required")
        self._loop = asyncio.get_running_loop()
        self._lock = threading.Lock()
        self._members = {}
        self._queue = deque(maxlen=32)
        self._scheduled = False
        self._closed = False
        self._transport = None
        self.dropped = 0
        self._notify_hangup = on_hangup
        self.server = AudioSocketServer(host=host, port=port, admit=admit,
            on_pcm_exact=self.offer_pcm, on_hangup_exact=self._on_hangup,
            on_connect_exact=on_connect)

    def _owner(self):
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("Bridge requires owner event loop")

    def attach_transport(self, transport):
        self._owner()
        if self._closed or self._transport is not None or transport is None:
            raise RuntimeError("Bridge transport is single-use")
        self._transport = transport

    def bind(self, member):
        """Register a host-authorized exact binding (including renewals)."""
        self._owner()
        if (not isinstance(member, LocalMember)
                or time.monotonic() >= member.expires_at
                or not self.server.is_connection_current(member.audio_uuid, member.audio_connection)):
            raise ValueError("Invalid physical audio binding")
        with self._lock:
            if self._closed:
                raise RuntimeError("Bridge closed")
            old = self._members.get(member.audio_uuid)
            if old is not None and (old.session_id != member.session_id
                    or old.generation != member.generation
                    or old.audio_connection is not member.audio_connection
                    or member.expires_at <= old.expires_at):
                raise ValueError("Explicit unbind required before replacement")
            if any(m.session_id == member.session_id and m.audio_uuid != member.audio_uuid
                   for m in self._members.values()):
                raise ValueError("Duplicate session binding")
            if old is None and len(self._members) >= 4:
                raise ValueError("Too many physical audio bindings")
            self._members[member.audio_uuid] = member

    def commit_renewal(self, old, new):
        """Only an acknowledged renewal can replace an unexpired exact member."""
        self._owner()
        if (not isinstance(old,LocalMember) or not isinstance(new,LocalMember)
                or (old.session_id,old.generation,old.audio_uuid) !=
                   (new.session_id,new.generation,new.audio_uuid)
                or old.audio_connection is not new.audio_connection
                or new.expires_at <= old.expires_at
                or not self.server.is_connection_current(old.audio_uuid,old.audio_connection)):
            return False
        with self._lock:
            if (self._closed or self._members.get(old.audio_uuid) is not old
                    or time.monotonic() >= old.expires_at):
                return False
            self._members[old.audio_uuid] = new
        return self.is_audio_current(new)

    def unbind(self, member):
        self._owner()
        with self._lock:
            if self._members.get(member.audio_uuid) is member:
                del self._members[member.audio_uuid]

    def _on_hangup(self, audio_uuid, connection):
        # Late hangup from an old thread must never erase a replacement.
        with self._lock:
            member = self._members.get(audio_uuid)
            if member is not None and member.audio_connection is connection:
                del self._members[audio_uuid]
        if self._notify_hangup is not None:
            self._notify_hangup(audio_uuid,connection)

    def is_audio_current(self, member):
        with self._lock:
            allowed = (not self._closed and self._members.get(member.audio_uuid) is member
                       and time.monotonic() < member.expires_at)
        return allowed and self.server.is_connection_current(member.audio_uuid, member.audio_connection)

    def offer_pcm(self, audio_uuid, connection, pcm):
        """Called by physical reader threads; never access asyncio transport here."""
        try:
            pcm_checked(pcm)
        except ValueError:
            return False
        with self._lock:
            member = self._members.get(audio_uuid)
            if (self._closed or member is None or member.audio_connection is not connection
                    or time.monotonic() >= member.expires_at):
                return False
            if len(self._queue) == self._queue.maxlen:
                self.dropped += 1
            self._queue.append((time.monotonic(), member, connection, pcm))
            if not self._scheduled:
                self._scheduled = True
                try:
                    self._loop.call_soon_threadsafe(self._drain)
                except RuntimeError:
                    self._closed = True
                    self._queue.clear()
                    self._members.clear()
                    self._scheduled = False
                    return False
        return True

    def _drain(self):
        self._owner()
        # Keep a single scheduled drain and bound the work in each loop turn.
        try:
            for _ in range(8):
                with self._lock:
                    if self._closed or not self._queue:
                        break
                    queued, member, connection, pcm = self._queue.popleft()
                if (time.monotonic() - queued > 0.1
                        or not self.is_audio_current(member)
                        or self._transport is None
                        or not self._transport.offer_pcm(member, connection, pcm)):
                    with self._lock:
                        self.dropped += 1
        finally:
            with self._lock:
                if self._queue and not self._closed:
                    self._loop.call_soon(self._drain)
                else:
                    self._scheduled = False

    def on_pcm(self, member, pcm):
        """Transport callback on owner loop; exact nonblocking socket write."""
        self._owner()
        if (self._transport is None or not self.is_audio_current(member)
                or not self._transport.member_current(member)):
            return False
        return self.server.send_pcm_exact(member.audio_uuid, member.audio_connection, pcm)

    def release_drained_transport(self, transport):
        """Owner loop only after confirmed terminal ACK and worker exit."""
        self._owner()
        if self._closed or self._transport is not transport or not transport.drained:
            raise RuntimeError("Unconfirmed transport drain")
        with self._lock:
            self._members.clear()
            self._queue.clear()
            self._transport = None

    def close(self):
        """Invalidate local routing synchronously; host stops server separately."""
        self._owner()
        with self._lock:
            self._closed = True
            self._queue.clear()
            self._members.clear()
        if self._transport is not None:
            self._transport.stop()
