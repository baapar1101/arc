"""Optional local-only dispatcher evidence relay; no authorization by itself.

A trusted launcher owns an inherited connected AF_UNIX SOCK_SEQPACKET
socketpair. No listening socket, filesystem queue, network fallback or replay.
The evidence consumer must independently authorize the captured media bridge.
"""
import json
import socket
import time
import uuid


def _uuid(value):
    if not isinstance(value,str) or str(uuid.UUID(value))!=value:
        raise ValueError("Invalid UUID")
    return value


class DispatchEvidenceSink:
    def __init__(self,sock,*,business_id,pbx_id,lookup):
        if (sock.family!=socket.AF_UNIX or sock.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE)!=socket.SOCK_SEQPACKET
                or any(type(v) is not int or v<1 for v in (business_id,pbx_id))
                or not callable(lookup)):
            raise ValueError("Private inherited evidence socket required")
        sock.getpeername()
        sock.setblocking(False)
        self.sock = sock
        self.scope = (business_id,pbx_id)
        self.lookup = lookup
        self._pending = {}
        self._active = {}
        self._seen = set()
        self._ended = set()
        self._closed = False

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

    def confirmed(self,command_id,actions):
        # Called only after a successful durable journal transition.
        if self._closed or len(actions)!=1 or len(self._seen)>=4:
            return
        action = actions[0]
        uid = action.originate_uniqueid
        if (action.kind.lower()!="originate" or action.outcome!="accepted"
                or action.ambiguous_identity or not uid or uid in self._ended
                or uid in self._pending or uid in self._active
                or action.action_id in self._seen):
            return
        try:
            audio = _uuid(action.original_id)
            identity = self.lookup(audio,False)
            if identity is None:
                return
            session,call = identity
            _uuid(session)
            if type(call) is not int or call<1:
                return
        except Exception:
            return
        self._seen.add(action.action_id)
        body = {"type":"confirmed","business_id":self.scope[0],"pbx_id":self.scope[1],
            "command_id":command_id,"action_id":action.action_id,"unique_id":uid,
            "session_id":session,"audio_uuid":audio,"call_id":call}
        self._pending[uid] = (body,time.monotonic()+5)

    def _send(self,body):
        try:
            packet = json.dumps(body,separators=(",",":"),ensure_ascii=True).encode("ascii")
            if len(packet)>2048 or self.sock.send(packet)!=len(packet):
                raise OSError("Evidence not delivered")
            return True
        except Exception:
            self.close()
            return False

    def observe(self,event):
        if self._closed:
            return
        headers = {str(k).lower():str(v) for k,v in event.items()}
        if headers.get("event","").lower()=="hangup":
            uid = headers.get("uniqueid")
            if uid and len(uid)<=256 and uid.isascii():
                # Bound even unrelated hangup evidence; overflow closes relay,
                # never forget a potentially ended identity to admit it later.
                if len(self._ended)>=4096 and uid not in self._ended:
                    self.close()
                    return
                self._ended.add(uid)
                self._pending.pop(uid,None)
                body = self._active.pop(uid,None)
                if body is not None:
                    self._send(dict(body,type="ended"))

    def flush(self):
        if self._closed:
            return
        for uid,(body,deadline) in list(self._pending.items()):
            if time.monotonic()>=deadline:
                self._pending.pop(uid,None)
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

    def close(self):
        if not self._closed:
            self._closed = True
            self._pending.clear()
            self._active.clear()
            self.sock.close()
