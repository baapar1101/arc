"""Optional local-only dispatcher evidence relay; no authorization by itself.

A trusted launcher owns an inherited connected AF_UNIX SOCK_SEQPACKET
socketpair. No listening socket, filesystem queue, network fallback or replay.
The evidence consumer must independently authorize the captured media bridge.
"""
from functools import wraps
import json
import socket
import threading
import time
import uuid

try:
    from .outbound_leg_evidence import OutboundLegEvidence
except ImportError:
    from outbound_leg_evidence import OutboundLegEvidence


def _uuid(value):
    if not isinstance(value,str) or str(uuid.UUID(value))!=value:
        raise ValueError("Invalid UUID")
    return value


def _serialized(method):
    @wraps(method)
    def call(self,*args,**kwargs):
        # Physical reader callbacks and AMI polling share ordered state.
        with self._lock:
            return method(self,*args,**kwargs)
    return call


class DispatchEvidenceSink:
    def __init__(self,sock,*,business_id,pbx_id,lookup,recycle=False):
        if (sock.family!=socket.AF_UNIX or sock.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE)!=socket.SOCK_SEQPACKET
                or any(type(v) is not int or v<1 for v in (business_id,pbx_id))
                or not callable(lookup)):
            raise ValueError("Private inherited evidence socket required")
        sock.getpeername()
        sock.setblocking(False)
        if type(recycle) is not bool:
            raise ValueError("Invalid evidence recycling policy")
        self._limit = 64 if recycle else 4
        self.sock = sock
        self.scope = (business_id,pbx_id)
        self.lookup = lookup
        self._lock = threading.RLock()
        self._pending = {}
        self._active = {}
        self._seen = set()
        self._seen_uids = set()
        self._seen_audio = set()
        self._detached_audio = set()
        self._ended = set()
        self._closed = False
        self._inbound = {}
        self._intents = {}
        self._redirect_ready = {}
        self._spent_inbound = set()
        self._outbound_legs = OutboundLegEvidence(self._limit)
        self._hangup_spent = set()

    @classmethod
    def inherited(cls,fd,**kwargs):
        if not isinstance(fd,str) or not fd.isascii() or not fd.isdecimal() or int(fd)<3:
            raise ValueError("Invalid evidence descriptor")
        sock = socket.socket(fileno=int(fd))
        try:
            return cls(sock,**kwargs)
        except BaseException:
            sock.close()
            raise

    @staticmethod
    def _header(value):
        return (isinstance(value,str) and 0<len(value)<=256 and value.isascii()
                and all(32<ord(c)<127 for c in value))

    @_serialized
    def claim_inbound(self,command):
        """One use of an exact, recently observed inbound dialplan leg."""
        if self._closed or len(self._spent_inbound)>=self._limit:
            return None
        try:
            uid,channel = command["uniqueid"],command["channel"]
            sid,audio = _uuid(command["session_id"]),_uuid(command["audiosocket_uuid"])
            call = command["call_id"]
            if (not self._header(uid) or not self._header(channel)
                    or uid.lower() in ("<null>","null","(null)")
                    or type(call) is not int or call<1):
                return None
        except (KeyError,ValueError,TypeError,AttributeError):
            return None
        record = self._inbound.get(uid)
        if (record is None or uid in self._spent_inbound or uid in self._ended
                or record[0]!=channel or time.monotonic()>=record[1]):
            return None
        self._spent_inbound.add(uid)
        self._inbound.pop(uid,None)
        return (uid,channel,sid,audio,call,time.monotonic()+60)

    @_serialized
    def arm_outbound(self,command):
        if self._closed:
            return False
        return self._outbound_legs.arm(command.get("audiosocket_uuid"),
            command.get("session_id"),command.get("call_id"))

    @_serialized
    def outbound_dtmf_leg(self,session,audio,call):
        """Read-only candidate identity; no command dispatch or authorization."""
        if self._closed:
            return None
        try:
            if self.lookup(audio,True)!=(session,call):
                return None
            roots=[uid for uid,body in self._active.items()
                if (body["session_id"],body["audio_uuid"],body["call_id"])==(session,audio,call)]
            if len(roots)!=1:
                return None
            return self._outbound_legs.resolve(audio,session,call,roots[0])
        except Exception:
            return None

    @_serialized
    def register_inbound(self,command_id,actions,intent):
        """Trusted dispatcher only, immediately after capturing the wire actions."""
        if (self._closed or len(self._intents)>=4 or command_id in self._intents
                or len(actions)!=2 or [a.kind.lower() for a in actions]!=["setvar","redirect"]
                or any(a.original_id!=intent[3] for a in actions)
                or actions[0].action_id==actions[1].action_id):
            return False
        self._intents[command_id] = (tuple(a.action_id for a in actions),intent)
        return True

    @_serialized
    def confirmed(self,command_id,actions):
        # Called only after a successful durable journal transition.
        if self._closed or len(self._seen)>=self._limit:
            return
        inbound = self._intents.pop(command_id,None)
        leg = None
        if inbound is not None:
            ids,leg = inbound
            uid,channel,session,audio,call,deadline = leg
            if (tuple(a.action_id for a in actions)!=ids
                    or [a.kind.lower() for a in actions]!=["setvar","redirect"]
                    or any(a.outcome!="accepted" for a in actions)
                    or time.monotonic()>=deadline):
                return
            action = actions[1]
        elif len(actions)==1:
            action = actions[0]
            uid = action.originate_uniqueid
            if (action.kind.lower()!="originate" or action.outcome!="accepted"
                    or action.ambiguous_identity):
                return
            try:
                audio = _uuid(action.original_id)
            except (ValueError,TypeError,AttributeError):
                return
        else:
            return
        if (not self._header(uid) or uid.lower() in ("<null>","null","(null)")
                or uid in self._ended or uid in self._seen_uids
                or audio in self._seen_audio or audio in self._detached_audio
                or uid in self._pending or uid in self._active or action.action_id in self._seen):
            return
        try:
            identity = self.lookup(audio,False)
            if identity is None or (leg is not None and identity!=(session,call)):
                return
            session,call = identity
            _uuid(session)
            if type(call) is not int or call<1:
                return
        except Exception:
            return
        self._seen.add(action.action_id)
        self._seen_uids.add(uid)
        self._seen_audio.add(audio)
        # A fifth concurrent confirmation is spent, not queued for later
        # admission. Never revive it after another call terminates.
        if len(self._pending)+len(self._active)>=4:
            return
        body = {"type":"confirmed","business_id":self.scope[0],"pbx_id":self.scope[1],
            "command_id":command_id,"action_id":action.action_id,"unique_id":uid,
            "session_id":session,"audio_uuid":audio,"call_id":call}
        self._pending[uid] = (body,time.monotonic()+5,leg)
        if leg is None:
            self._outbound_legs.confirm(audio,(uid,action.originate_channel))

    def _send(self,body):
        try:
            packet = json.dumps(body,separators=(",",":"),ensure_ascii=True).encode("ascii")
            if len(packet)>2048 or self.sock.send(packet)!=len(packet):
                raise OSError("Evidence not delivered")
            return True
        except Exception:
            self.close()
            return False

    @_serialized
    def observe(self,event):
        if self._closed:
            return
        self._outbound_legs.observe(event)
        headers = {str(k).lower():str(v) for k,v in event.items()}
        kind = headers.get("event","").lower()
        uid,channel = headers.get("uniqueid"),headers.get("channel")
        if kind=="userevent" and self._header(uid) and self._header(channel):
            event_name = headers.get("userevent")
            if event_name=="HesabixInboundSoftphone" and uid not in self._ended and uid not in self._spent_inbound:
                previous = self._inbound.get(uid)
                if previous is not None and previous[0]!=channel:
                    # Ambiguous physical identity: revoke the relay generation.
                    self.close()
                    return
                elif previous is None and len(self._inbound)<128:
                    self._inbound[uid] = (channel,time.monotonic()+60)
            elif event_name=="HesabixInboundMediaReady" and uid in self._spent_inbound and uid not in self._ended:
                try:
                    audio = _uuid(headers.get("audiouuid"))
                except (ValueError,TypeError,AttributeError):
                    return
                previous = self._redirect_ready.get(uid)
                if previous is not None and previous!=(channel,audio):
                    self.close()
                    return
                else:
                    self._redirect_ready[uid] = (channel,audio)
        if kind in ("hangup","rename"):
            if kind=="rename" and uid not in self._spent_inbound and uid not in self._inbound:
                return
            uid = headers.get("uniqueid")
            if uid and len(uid)<=256 and uid.isascii():
                # Bound even unrelated hangup evidence; overflow closes relay,
                # never forget a potentially ended identity to admit it later.
                if len(self._ended)>=4096 and uid not in self._ended:
                    self.close()
                    return
                self._ended.add(uid)
                self._inbound.pop(uid,None)
                self._redirect_ready.pop(uid,None)
                self._pending.pop(uid,None)
                body = self._active.pop(uid,None)
                if body is not None:
                    self._send(dict(body,type="ended"))

    @_serialized
    def dtmf_channel(self,command):
        """Resolve a live physical leg; outbound has no remote channel input.

        An outbound command must identify the exact original confirmed
        Originate and can only target the currently observed direct SIP leg.
        Inbound still requires the exact confirmed redirected channel.
        """
        if self._closed:
            return None
        try:
            sid,audio = _uuid(command["session_id"]),_uuid(command["audiosocket_uuid"])
            _uuid(command["bridge_id"])
            call,digit = command["call_id"],command["digit"]
            if (type(call) is not int or call<1
                    or not isinstance(digit,str) or len(digit)!=1
                    or digit not in "0123456789*#ABCD"
                    or audio in self._detached_audio or audio in self._hangup_spent):
                return None
            if command.get("dtmf_direction")=="outbound":
                source=command.get("source_command_id")
                if not self._header(source) or "channel" in command or "uniqueid" in command:
                    return None
                matches=[body for uid,body in self._active.items()
                    if uid not in self._ended and body["command_id"]==source
                    and (body["session_id"],body["audio_uuid"],body["call_id"])==(sid,audio,call)]
                if len(matches)!=1:
                    return None
                leg=self.outbound_dtmf_leg(sid,audio,call)
                return leg[1] if leg else None
            if "dtmf_direction" in command or "source_command_id" in command:
                return None
            uid,channel = command["uniqueid"],command["channel"]
            if not self._header(uid) or not self._header(channel):
                return None
            body = self._active.get(uid)
            if (body is None or uid in self._ended or audio in self._detached_audio
                    or (body["session_id"],body["audio_uuid"],body["call_id"])!=(sid,audio,call)
                    or self._redirect_ready.get(uid)!=(channel,audio)
                    or self.lookup(audio,True)!=(sid,call)):
                return None
            return channel
        except Exception:
            return None

    @_serialized
    def claim_hangup(self,command):
        """One-shot physical-leg authorization, independent of DTMF policy.

        Only a confirmed active inbound redirect or direct outbound SIP
        destination is eligible. Never accept a remote channel name, a
        LinkedID, a channel pattern or a remembered legacy channel.
        Consuming this intent does not prove that AMI executed the action.
        """
        if self._closed:
            return None
        try:
            if set(command)!={"type","command_id","session_id","call_id",
                    "bridge_id","audiosocket_uuid","source_command_id","hangup_direction"}:
                return None
            if command["type"]!="softphone_edge_hangup":
                return None
            _uuid(command["command_id"])
            sid,audio=_uuid(command["session_id"]),_uuid(command["audiosocket_uuid"])
            _uuid(command["bridge_id"])
            call,source=command["call_id"],command["source_command_id"]
            direction=command["hangup_direction"]
            if (type(call) is not int or call<1 or not self._header(source)
                    or direction not in ("inbound","outbound")
                    or audio in self._hangup_spent or audio in self._detached_audio
                    or self.lookup(audio,True)!=(sid,call)):
                return None
            matches=[(uid,body) for uid,body in self._active.items()
                if uid not in self._ended and body["command_id"]==source
                and (body["session_id"],body["audio_uuid"],body["call_id"])==(sid,audio,call)]
            if len(matches)!=1:
                return None
            uid,_=matches[0]
            if direction=="outbound":
                leg=self.outbound_dtmf_leg(sid,audio,call)
                if not leg:
                    return None
                channel=leg[1]
            else:
                ready=self._redirect_ready.get(uid)
                if not ready or ready[1]!=audio:
                    return None
                channel=ready[0]
            if not self._header(channel) or not channel.startswith(("PJSIP/","SIP/")):
                return None
            # The audio identity is never reused; one attempt per physical
            # call even if the AMI response is lost. No automatic replay.
            self._hangup_spent.add(audio)
            return channel
        except (ValueError,TypeError,KeyError,AttributeError):
            return None

    @_serialized
    def audio_detached(self,audio):
        """Trusted exact physical owner callback, not an AMI acknowledgment.

        Retire even if loss races confirmation. Callers must not hold the
        media mapping lock. Packet sends are nonblocking and never retried.
        """
        if self._closed:
            return
        try:
            _uuid(audio)
        except (ValueError,TypeError,AttributeError):
            return
        if audio in self._detached_audio:
            return
        if len(self._detached_audio)>=64:
            self.close()
            return
        self._detached_audio.add(audio)
        self._outbound_legs.retire(audio)
        for uid,(body,_,_) in list(self._pending.items()):
            if body["audio_uuid"]==audio:
                self._pending.pop(uid,None)
        for uid,body in list(self._active.items()):
            if body["audio_uuid"]==audio:
                self._active.pop(uid,None)
                if not self._send(dict(body,type="detached")):
                    return

    @_serialized
    def flush(self):
        if self._closed:
            return
        # Backstop for a missed physical callback. Lookup is local only.
        for body in tuple(self._active.values()):
            try:
                current = self.lookup(body["audio_uuid"],True)
            except Exception:
                current = None
            if current!=(body["session_id"],body["call_id"]):
                self.audio_detached(body["audio_uuid"])
                if self._closed:
                    return
        now = time.monotonic()
        for uid,(_,deadline) in list(self._inbound.items()):
            if now>=deadline:
                self._inbound.pop(uid,None)
        for cid,(_,intent) in list(self._intents.items()):
            if now>=intent[-1]:
                self._intents.pop(cid,None)
        for uid,(body,deadline,leg) in list(self._pending.items()):
            if now>=deadline:
                self._pending.pop(uid,None)
                continue
            if leg is not None and self._redirect_ready.get(uid)!=(leg[1],leg[3]):
                continue
            try:
                identity = self.lookup(body["audio_uuid"],True)
            except Exception:
                identity = None
            if identity is None:
                continue
            self._pending.pop(uid,None)
            if identity!=(body["session_id"],body["call_id"]) or uid in self._ended:
                continue
            if not self._send(body):
                return
            self._active[uid] = body

    @_serialized
    def close(self):
        if not self._closed:
            self._closed = True
            self._pending.clear()
            self._active.clear()
            self._inbound.clear()
            self._intents.clear()
            self._redirect_ready.clear()
            self._outbound_legs.close()
            self.sock.close()
