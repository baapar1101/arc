"""Isolated Connector-side AMX2/V3 codec and membership state machine.

No network I/O, AMI calls, automatic fallback or main.py integration.
Use one owner thread. The trusted host supplies the exact local AudioSocket
identity and the independently authorized media generation for every member.
HSXM lacks a generation: only translate frames from a known local binding,
never use raw HSXM as evidence of current remote authorization.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
import time
import uuid

MAX_PCM = 4096
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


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


def canonical(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("Invalid UUID")
    return value


def pcm_checked(pcm):
    if not isinstance(pcm, bytes) or not 0 < len(pcm) <= MAX_PCM or len(pcm) % 2:
        raise ValueError("Invalid PCM")
    return pcm


def pack_amx2(session, generation, pcm):
    return b"AMX2" + uuid.UUID(canonical(session)).bytes + uuid.UUID(canonical(generation)).bytes + pcm_checked(pcm)


def unpack_amx2(raw):
    if not isinstance(raw, bytes) or raw[:4] != b"AMX2" or len(raw) <= 36:
        raise ValueError("Invalid AMX2")
    return str(uuid.UUID(bytes=raw[4:20])), str(uuid.UUID(bytes=raw[20:36])), pcm_checked(raw[36:])


def pack_hsxm(session, pcm, *, direction):
    if type(direction) is not int or direction not in (1, 2):
        raise ValueError("Invalid HSXM direction")
    pcm = pcm_checked(pcm)
    return b"HSXM" + bytes([direction, 0]) + len(pcm).to_bytes(2, "big") + canonical(session).encode("ascii") + pcm


def unpack_hsxm(raw, *, direction):
    if (type(direction) is not int or direction not in (1, 2)
            or not isinstance(raw, bytes) or len(raw) <= 44 or raw[:6] != b"HSXM"+bytes([direction,0])
            or int.from_bytes(raw[6:8],"big") != len(raw)-44):
        raise ValueError("Invalid HSXM")
    return canonical(raw[8:44].decode("ascii")), pcm_checked(raw[44:])


@dataclass(frozen=True, eq=False)
class LocalMember:
    session_id: str
    generation: str
    audio_uuid: str
    audio_connection: object = field(repr=False)
    expires_at: float

    def __post_init__(self):
        for value in (self.session_id,self.generation,self.audio_uuid):
            canonical(value)
        if self.audio_connection is None or not time.monotonic() < self.expires_at <= time.monotonic()+60:
            raise ValueError("Invalid local authorization deadline")


def _json(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate field")
        return result
    if not isinstance(raw,str) or len(raw)>1024:
        raise ValueError("Invalid event")
    data = json.loads(raw,object_pairs_hook=unique)
    if not isinstance(data,dict):
        raise ValueError("Invalid event")
    return data


class MultiplexSessionAdapter:
    """A single-use state machine; caller serializes all events and writes.

    An ambiguous control result or transport failure requires disconnect().
    A new connection needs fresh tickets and a new adapter. Never replay
    controls or forward any event to the legacy on_tunnel_json handler.
    """
    def __init__(self, members):
        members = tuple(members)
        if (not 1 <= len(members) <= 4 or any(not isinstance(m,LocalMember) for m in members)
                or len({m.session_id for m in members})!=len(members)
                or len({m.audio_uuid for m in members})!=len(members)):
            raise ValueError("Invalid local bundle")
        self._expected = {m.session_id:m for m in members}
        self._active = {}
        self._retired = set()
        self._pending = None
        self._budget = ControlBudget()
        self._tunnel_id = None
        self._state = "awaiting_ready"
        self.drained = False
        self._deadline = time.monotonic()+3

    def check_deadline(self):
        """Host must poll during idle periods as well as before each I/O."""
        if self._deadline is not None and time.monotonic() >= self._deadline:
            self.disconnect()
        return self._state != "closed"

    @property
    def ready(self):
        return self.check_deadline() and self._state == "ready"

    @property
    def tunnel_id(self):
        return self._tunnel_id if self.ready else None

    @property
    def update_pending(self):
        return self._pending is not None

    def disconnect(self):
        self._state = "closed"
        self._tunnel_id = None
        self._deadline = None
        self._expected.clear()
        self._active.clear()
        self._retired.clear()
        self._pending = None

    def contains(self, member):
        """Exact remote membership, distinct from local media eligibility."""
        return self.ready and self._active.get(member.session_id) is member

    def _current(self, member):
        # While remove is outstanding, stop forwarding that member immediately.
        removing = self._pending and self._pending[0]=="remove" and self._pending[1] is member
        return (self.ready and self._active.get(member.session_id) is member
                and time.monotonic()<member.expires_at and not removing)

    def request(self, action, member, *, ticket=None):
        if not self.ready or self._pending is not None:
            raise ValueError("Control unavailable")
        if not isinstance(member,LocalMember):
            raise ValueError("Invalid member")
        current = self._active.get(member.session_id)
        if action=="add":
            allowed = (current is None and len(self._active)<4
                       and (member.session_id,member.generation) not in self._retired
                       and all(m.audio_uuid!=member.audio_uuid for m in self._active.values()))
        elif action=="renew":
            allowed = (current is not None and self._current(current)
                       and current.generation==member.generation and current.audio_uuid==member.audio_uuid
                       and current.audio_connection is member.audio_connection
                       and member.expires_at>current.expires_at)
        elif action=="remove":
            allowed = current is member
        else:
            allowed = False
        if not allowed or (action!="remove" and time.monotonic()>=member.expires_at):
            raise ValueError("Invalid membership update")
        if action=="remove":
            if ticket is not None:
                raise ValueError("Unexpected ticket")
            payload={"type":"session.remove","session_id":member.session_id,"bridge_id":member.generation}
        else:
            if not isinstance(ticket,str) or not TOKEN.fullmatch(ticket):
                raise ValueError("Invalid update ticket")
            payload={"type":"session."+action,"ticket":ticket}
        if not self._budget.take(action):
            raise ValueError("Control budget exhausted")
        self._pending = (action,member)
        self._deadline = time.monotonic()+3
        return json.dumps(payload,separators=(",",":"))

    def observe(self, raw):
        try:
            if not self.check_deadline():
                raise ValueError
            self._observe(_json(raw))
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            self.disconnect()
            raise ValueError("Unexpected multiplex event") from None

    def _observe(self, data):
        kind = data.get("type")
        if self._state=="awaiting_ready":
            if (set(data) not in ({"type","protocol","sessions"}, {"type","protocol","sessions","tunnel_id"}) or kind!="ready"
                    or data["protocol"]!="arc-media-multiplex-v3" or not isinstance(data["sessions"],list)
                    or len(data["sessions"])!=len(self._expected)):
                raise ValueError
            actual={}
            for item in data["sessions"]:
                if not isinstance(item,dict) or set(item)!={"session_id","bridge_id"}:
                    raise ValueError
                sid=canonical(item["session_id"])
                if sid in actual:
                    raise ValueError
                actual[sid]=canonical(item["bridge_id"])
            if actual!={sid:m.generation for sid,m in self._expected.items()}:
                raise ValueError
            if any(time.monotonic()>=m.expires_at for m in self._expected.values()):
                raise ValueError
            if "tunnel_id" in data:
                self._tunnel_id = canonical(data["tunnel_id"])
            self._active=self._expected.copy()
            self._expected.clear()
            self._state="ready"
            self._deadline=None
            return
        if not self.ready:
            raise ValueError
        if kind=="session.denied" and set(data)=={"type"} and self._pending:
            # A denied remove is ambiguous relative to local membership.
            if self._pending[0]=="remove":
                raise ValueError
            self._pending=None
            self._deadline=None
            return
        if set(data)!={"type","session_id","bridge_id"}:
            raise ValueError
        sid,generation=canonical(data["session_id"]),canonical(data["bridge_id"])
        if kind=="session.revoked":
            current=self._active.get(sid)
            if current is None or current.generation!=generation:
                raise ValueError
            self._active.pop(sid)
            self._retired.add((sid,generation))
            if self._pending and self._pending[1].session_id==sid:
                action,member=self._pending
                # An exact revoke and remove have the same terminal effect.
                # If peers survive, keep the outstanding control until the
                # server acknowledges the already-retired exact identity.
                # A renew or add race is still ambiguous and fails closed.
                if action!="remove" or member is not current:
                    raise ValueError
        else:
            if not self._pending:
                raise ValueError
            action,member=self._pending
            expected={"add":"session.added","renew":"session.renewed","remove":"session.removed"}[action]
            if kind!=expected or (sid,generation)!=(member.session_id,member.generation):
                raise ValueError
            if action=="remove":
                current=self._active.get(sid)
                if current is member:
                    self._active.pop(sid)
                    self._retired.add((sid,generation))
                elif current is not None or (sid,generation) not in self._retired:
                    raise ValueError
            else:
                if time.monotonic()>=member.expires_at:
                    raise ValueError
                if action=="renew":
                    current=self._active.get(sid)
                    if current is None or not self._current(current):
                        raise ValueError
                self._active[sid]=member
            self._pending=None
            self._deadline=None
        if not self._active:
            # A pending addition may have been accepted but not observed.
            # Do not allow turnover on that ambiguous outcome. A matching
            # remove/revoke only subtracts authority and is safe to drain.
            if self._pending and self._pending[0]!="remove":
                raise ValueError
            self.drained = True
            self.disconnect()

    def from_audio(self, member, connection, pcm):
        if not self._current(member) or connection is not member.audio_connection:
            return None
        return pack_amx2(member.session_id,member.generation,pcm)

    def from_hsxm(self, member, connection, raw):
        sid,pcm=unpack_hsxm(raw,direction=2)
        if sid!=member.session_id:
            return None
        return self.from_audio(member,connection,pcm)

    def to_audio(self, raw):
        sid,generation,pcm=unpack_amx2(raw)
        member=self._active.get(sid)
        if not member or member.generation!=generation or not self._current(member):
            return None
        return member,pcm

    def to_hsxm(self, raw):
        result=self.to_audio(raw)
        if result is None:
            return None
        member,pcm=result
        return member,pack_hsxm(member.session_id,pcm,direction=1)
