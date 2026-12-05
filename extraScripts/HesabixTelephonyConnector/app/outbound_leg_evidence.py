"""Fail-closed, opt-in direct outbound SIP leg observation.

Only a trusted dialplan marker on the exact Local mate of a confirmed
Originate is accepted. A single direct DialBegin/DialEnd(ANSWER) and a
two-member live Asterisk bridge are required. Nested Local routing, forks,
transfers, optimization, renamed channels and topology churn are not eligible.
This observer does not dispatch AMI actions or authorize API requests.
"""
from dataclasses import dataclass
import uuid


def _header(value):
    return (isinstance(value,str) and 0<len(value)<=256 and value.isascii()
            and all(32<ord(c)<127 for c in value)
            and value.lower() not in ("null","<null>","(null)"))


def _leg(h,prefix=""):
    uid,channel=h.get(prefix+"uniqueid"),h.get(prefix+"channel")
    return (uid,channel) if _header(uid) and _header(channel) else None


@dataclass
class _Call:
    session: str
    call: int
    root: tuple = None
    source: tuple = None
    dest: tuple = None
    answered: bool = False
    bridge: str = None
    retired: bool = False


class OutboundLegEvidence:
    """Owner serializes all access; bounded lifetime, no eviction/reuse."""
    def __init__(self,limit=64):
        self.limit=limit
        self.calls={}
        self.bridges={}
        self.closed=False

    def arm(self,audio,session,call):
        if self.closed or len(self.calls)>=self.limit or audio in self.calls:
            return False
        try:
            if (str(uuid.UUID(audio))!=audio or str(uuid.UUID(session))!=session
                    or type(call) is not int or call<1):
                return False
        except (ValueError,TypeError,AttributeError):
            return False
        self.calls[audio]=_Call(session,call)
        return True

    def confirm(self,audio,root):
        record=self.calls.get(audio)
        if not record or record.retired:
            return
        if (not root or not all(_header(x) for x in root)
                or not root[1].startswith("Local/") or not root[1].endswith(";1")
                or (record.root and record.root!=root)):
            record.retired=True
            return
        record.root=root
        self._check_mate(record)

    @staticmethod
    def _check_mate(record):
        if record.root and record.source and (record.root[0]==record.source[0]
                or record.root[1][:-1]+"2"!=record.source[1]):
            record.retired=True

    def retire(self,audio):
        record=self.calls.get(audio)
        if record:
            record.retired=True

    def close(self):
        self.closed=True
        self.calls.clear()
        self.bridges.clear()

    @staticmethod
    def _matches(record,leg):
        return leg is not None and any(old and (leg[0]==old[0] or leg[1]==old[1])
            for old in (record.root,record.source,record.dest))

    def observe(self,event):
        if self.closed or not self.calls:
            return
        h={str(k).lower():str(v) for k,v in event.items()}
        kind=h.get("event","").lower()
        leg=_leg(h)
        if kind in ("blindtransfer","attendedtransfer","localoptimizationbegin","localoptimizationend"):
            # A transfer can rewrite topology through legs not included in
            # a particular AMI event. Do not guess which record is affected.
            for record in self.calls.values():
                record.retired=True
            return
        if kind=="userevent" and h.get("userevent")=="HesabixOutboundDialReady":
            record=self.calls.get(h.get("audiouuid"))
            if record and not record.retired:
                if (not leg or not leg[1].startswith("Local/") or not leg[1].endswith(";2")
                        or (record.source and record.source!=leg)
                        or any(other is not record and other.source==leg for other in self.calls.values())):
                    record.retired=True
                else:
                    record.source=leg
                    self._check_mate(record)
            return
        if kind in ("hangup","rename"):
            for record in self.calls.values():
                if any(old and (old[0]==h.get("uniqueid") or old[1]==h.get("channel"))
                        for old in (record.root,record.source,record.dest)):
                    record.retired=True
        if kind=="newchannel" and leg:
            for record in self.calls.values():
                if any(old and old!=leg and (old[0]==leg[0] or old[1]==leg[1])
                        for old in (record.root,record.source,record.dest)):
                    record.retired=True
        if kind in ("dialbegin","dialend"):
            for record in self.calls.values():
                if record.retired or not record.source or not self._matches(record,leg):
                    continue
                if leg!=record.source:
                    # Root or destination starting another Dial is a topology change.
                    record.retired=True
                    continue
                dest=_leg(h,"dest")
                if (not dest or not dest[1].startswith(("PJSIP/","SIP/"))
                        or dest[0]==leg[0] or dest[1]==leg[1]
                        or (record.dest and record.dest!=dest)):
                    record.retired=True
                    continue
                if kind=="dialbegin":
                    if record.answered:
                        record.retired=True
                    else:
                        record.dest=dest
                elif record.dest==dest and h.get("dialstatus")=="ANSWER":
                    record.answered=True
                else:
                    record.retired=True
        if kind not in ("bridgeenter","bridgeleave","bridgedestroy"):
            return
        bid=h.get("bridgeuniqueid")
        if not _header(bid):
            # An unidentifiable topology event cannot grant or preserve authority.
            for record in self.calls.values():
                if self._matches(record,leg):
                    record.retired=True
            return
        if kind=="bridgeenter":
            if not leg or (bid not in self.bridges and len(self.bridges)>=128):
                self.close()
                return
            members=self.bridges.setdefault(bid,set())
            if len(members)>=16 and leg not in members:
                self.close()
                return
            members.add(leg)
        elif kind=="bridgeleave":
            self.bridges.get(bid,set()).discard(leg)
        else:
            self.bridges.pop(bid,None)
        for record in self.calls.values():
            if record.retired:
                continue
            if kind!="bridgeenter":
                if record.bridge==bid or self._matches(record,leg):
                    record.retired=True
                continue
            if record.bridge and bid!=record.bridge and self._matches(record,leg):
                record.retired=True
                continue
            if not record.source or not record.dest:
                continue
            pair={record.source,record.dest}
            if record.bridge==bid and not members.issubset(pair):
                record.retired=True
            elif pair.issubset(members):
                if members!=pair or (record.bridge and record.bridge!=bid):
                    record.retired=True
                else:
                    record.bridge=bid

    def resolve(self,audio,session,call,root_uid):
        record=self.calls.get(audio)
        if (self.closed or not record or record.retired or not record.root or not record.source
                or not record.dest or not record.answered or not record.bridge
                or record.root[0]!=root_uid or (record.session,record.call)!=(session,call)
                or self.bridges.get(record.bridge)!={record.source,record.dest}):
            return None
        # Refuse any second bridge carrying either leg.
        if any(bid!=record.bridge and members.intersection((record.source,record.dest))
                for bid,members in self.bridges.items()):
            record.retired=True
            return None
        return record.dest
