"""Correlate AMI responses with the exact actions submitted by one command.

No socket I/O or automatic replay. Unknown/missing/mixed results are
quarantined. Async Originate requires both acceptance and OriginateResponse.
A successful action response is not proof of a completed call or audio bridge.
"""
from dataclasses import dataclass, field
import time
import uuid


@dataclass
class Action:
    kind: str
    action_id: str = field(default_factory=lambda: "arc-" + uuid.uuid4().hex)
    original_id: str = ""
    response: str = ""
    originate_result: str = ""
    originate_uniqueid: str = ""
    ambiguous_identity: bool = False
    originate_channel: str = ""

    @property
    def outcome(self):
        if self.response == "error":
            return "uncertain" if self.originate_result == "success" else "rejected"
        if self.response != "success":
            return None
        if self.kind.lower() == "originate":
            if self.originate_result == "success":
                return "accepted"
            if self.originate_result == "failure":
                return "rejected"
            return None
        return "accepted"


class AmiResponseTracker:
    def __init__(self, journal, timeout=180, *, on_confirmed=None):
        self.journal = journal
        self.timeout = timeout
        self.pending = {}
        self.by_action = {}
        self.on_confirmed = on_confirmed

    def register(self, command_id, actions):
        if not actions or len(actions) > 32 or command_id in self.pending:
            self.journal.uncertain(command_id)
            return False
        ids = [a.action_id for a in actions]
        if len(set(ids)) != len(ids) or any(i in self.by_action for i in ids):
            self.journal.uncertain(command_id)
            return False
        self.pending[command_id] = (time.monotonic() + self.timeout, actions)
        for action in actions:
            self.by_action[action.action_id] = (command_id, action)
        return True

    def _remove(self, command_id):
        _, actions = self.pending.pop(command_id)
        for action in actions:
            self.by_action.pop(action.action_id, None)

    def observe(self, event):
        # AMI header names are case-insensitive. Events may precede responses.
        headers = {str(k).lower(): str(v) for k, v in event.items()}
        item = self.by_action.get(headers.get("actionid"))
        if item is None:
            return
        command_id, action = item
        if time.monotonic() >= self.pending[command_id][0]:
            self.journal.uncertain(command_id)
            self._remove(command_id)
            return
        response = headers.get("response", "").lower()
        event_name = headers.get("event", "").lower()
        if not event_name and response in ("success", "error"):
            field, value = "response", response
        elif event_name == "originateresponse" and action.kind.lower() == "originate" and response in ("success", "failure"):
            field, value = "originate_result", response
        else:
            return
        if field == "originate_result" and value == "success":
            uid = headers.get("uniqueid","")
            if (not uid or len(uid)>256 or not uid.isascii()
                    or any(ord(c)<33 or ord(c)==127 for c in uid)
                    or (action.originate_uniqueid and action.originate_uniqueid!=uid)):
                action.ambiguous_identity = True
            else:
                action.originate_uniqueid = uid
            channel = headers.get("channel","")
            if (channel and len(channel)<=256 and channel.isascii()
                    and all(32<ord(c)<127 for c in channel)):
                if action.originate_channel and action.originate_channel!=channel:
                    action.ambiguous_identity = True
                else:
                    action.originate_channel = channel
        previous = getattr(action, field)
        if previous and previous != value:
            self.journal.uncertain(command_id)
            self._remove(command_id)
            return
        setattr(action, field, value)
        _, actions = self.pending[command_id]
        outcomes = [a.outcome for a in actions]
        if "uncertain" in outcomes:
            self.journal.uncertain(command_id)
        elif None in outcomes:
            return
        elif all(result == "accepted" for result in outcomes):
            self.journal.complete(command_id, accepted=True, reason="ami_confirmed")
            if self.on_confirmed is not None:
                self.on_confirmed(command_id,tuple(actions))
        elif len(outcomes) == 1 and outcomes[0] == "rejected":
            self.journal.complete(command_id, accepted=False, reason="ami_rejected")
        else:
            # Multi-action rejection may have partially changed PBX state.
            self.journal.uncertain(command_id)
        self._remove(command_id)

    def expire(self):
        now = time.monotonic()
        for cid, (deadline, _) in list(self.pending.items()):
            if now >= deadline:
                self.journal.uncertain(cid)
                self._remove(cid)

    def disconnect(self):
        for cid in list(self.pending):
            self.journal.uncertain(cid)
            self._remove(cid)
