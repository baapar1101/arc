"""Read-only PBX reconciliation. No call actions, journal writes or replay.

A Status snapshot is evidence only: no match does NOT prove termination.
Use a dedicated AMI connection, not the running connector's event stream.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from dataclasses import dataclass
import socket
import sqlite3
import time
import uuid

MAX_FRAME = 131072
MAX_CHANNELS = 10000


class SnapshotError(RuntimeError):
    pass


def _one(headers, name):
    values = headers.get(name.lower(), [])
    if len(values) > 1:
        raise SnapshotError("Ambiguous AMI header")
    return values[0] if values else ""


def _uuid(value):
    try:
        return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        return None


@dataclass(frozen=True)
class ChannelIdentity:
    audio_uuid: str
    session_id: str
    uniqueid: str
    linkedid: str


def channel_id(value):
    # Treat IDs as opaque identifiers, never as channel names or phone numbers.
    return value if isinstance(value, str) and 0 < len(value) <= 128 and not any(ch.isspace() for ch in value) else None


class AmiSnapshotClient:
    def __init__(self, sock, timeout=15):
        self.sock = sock
        self.deadline = time.monotonic() + timeout
        self.buffer = b""

    def send(self, fields):
        if fields.get("Action") not in ("Login", "Status"):
            raise SnapshotError("Only read-only snapshot actions allowed")
        if any("\r" in str(v) or "\n" in str(v) for v in fields.values()):
            raise SnapshotError("Invalid AMI configuration")
        self.sock.settimeout(self.remaining())
        self.sock.sendall(("".join(f"{key}: {value}\r\n" for key, value in fields.items()) + "\r\n").encode())

    def remaining(self):
        seconds = self.deadline - time.monotonic()
        if seconds <= 0:
            raise SnapshotError("AMI snapshot timed out")
        return seconds

    def frame(self):
        while b"\r\n\r\n" not in self.buffer:
            self.sock.settimeout(self.remaining())
            chunk = self.sock.recv(4096)
            if not chunk:
                raise SnapshotError("AMI disconnected before completion")
            self.buffer += chunk
            if len(self.buffer) > MAX_FRAME:
                raise SnapshotError("AMI frame exceeds limit")
        self.remaining()
        raw, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        headers = {}
        for line in raw.decode("utf-8", errors="replace").split("\r\n"):
            if ": " in line:
                key, value = line.split(": ", 1)
                headers.setdefault(key.lower(), []).append(value.strip())
        return headers

    def login(self, username, secret):
        aid = "arc-read-" + uuid.uuid4().hex
        self.send({"Action":"Login", "ActionID":aid, "Username":username, "Secret":secret, "Events":"off"})
        while True:
            frame = self.frame()
            if _one(frame, "actionid") != aid:
                continue
            if _one(frame, "response").lower() != "success" or _one(frame, "event"):
                raise SnapshotError("AMI login not confirmed")
            return

    def status(self, *, detailed=False):
        aid = "arc-read-" + uuid.uuid4().hex
        self.send({"Action":"Status", "ActionID":aid, "Variables":"HSX_UUID,HSX_SID", "AllVariables":"false"})
        acknowledged = False
        rows = []
        while True:
            frame = self.frame()
            if _one(frame, "actionid") != aid:
                continue
            event, response = _one(frame, "event").lower(), _one(frame, "response").lower()
            if not event:
                if response != "success" or acknowledged:
                    raise SnapshotError("AMI Status not accepted")
                acknowledged = True
            elif event == "status":
                if len(rows) >= MAX_CHANNELS:
                    raise SnapshotError("AMI snapshot exceeds channel limit")
                values = {}
                for value in frame.get("variable", []) + frame.get("chanvariable", []):
                    name, sep, content = value.partition("=")
                    if sep and name in ("HSX_UUID", "HSX_SID"):
                        if name in values and values[name] != content:
                            raise SnapshotError("Conflicting channel identity variables")
                        values[name] = content
                # Do not retain channel names, caller IDs, dialed numbers or Data.
                audio, session = _uuid(values.get("HSX_UUID")), _uuid(values.get("HSX_SID"))
                if detailed:
                    rows.append(ChannelIdentity(audio, session,
                        channel_id(_one(frame, "uniqueid")), channel_id(_one(frame, "linkedid"))))
                else:
                    rows.append((audio, session))
            elif event == "statuscomplete":
                if not acknowledged or _one(frame, "items") != str(len(rows)):
                    raise SnapshotError("Incomplete AMI Status list")
                return rows


def journal_path(directory, base_url, business_id, pbx_id):
    scope = hashlib.sha256(json.dumps([base_url.rstrip("/"), int(business_id), int(pbx_id)],
                                     separators=(",", ":")).encode()).hexdigest()
    return Path(directory) / (scope + ".sqlite3")


def read_uncertain(path):
    # mode=ro prevents accidental creation of missing journals or state changes.
    if path.is_symlink() or not path.is_file():
        raise SnapshotError("Existing journal required")
    db = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        db.execute("PRAGMA query_only=ON")
        return db.execute("SELECT audio_uuid,session_id,call_id,bridge_id FROM bridge_journal WHERE state='uncertain' ORDER BY audio_uuid").fetchall()
    finally:
        db.close()


def reconcile(uncertain, snapshot):
    """Report only observations; even exact matches do not authorize reattach."""
    result = []
    for audio, session, call, bridge in uncertain:
        exact = sum(1 for a, s in snapshot if a == audio and s == session)
        ambiguous = any((a == audio or s == session) and (a, s) != (audio, session)
                        for a, s in snapshot)
        status = ("identity_conflict_or_partial" if ambiguous else
                  "matching_channels_observed" if exact else "no_matching_channel_observed")
        result.append({"audio_uuid":audio, "session_id":session, "call_id":call,
                       "bridge_id":bridge, "observation":status, "matching_channels":exact,
                       "state":"uncertain", "automatic_recovery":False})
    return result


def reconcile_channel_groups(uncertain, snapshot):
    """Count related live legs without making absence or group membership proof.

    Only an exact HSX UUID + session pair can seed a Linkedid group.
    Untagged legs in that group count as observed, not authorized targets.
    Conflicting identities or incomplete channel IDs prevent a clean result.
    No raw channel identifiers are emitted in the report.
    """
    uniqueids = [row.uniqueid for row in snapshot if row.uniqueid]
    complete_ids = (len(uniqueids) == len(snapshot)
                    and len(set(uniqueids)) == len(uniqueids)
                    and all(row.linkedid for row in snapshot))
    results = reconcile(uncertain, [(row.audio_uuid, row.session_id) for row in snapshot])
    for result in results:
        audio, session = result["audio_uuid"], result["session_id"]
        seeds = [row for row in snapshot if (row.audio_uuid, row.session_id) == (audio, session)]
        groups = {row.linkedid for row in seeds if row.linkedid}
        related = [row for row in snapshot if row.linkedid and row.linkedid in groups]
        conflicting = any(
            (row.audio_uuid is not None and row.audio_uuid != audio)
            or (row.session_id is not None and row.session_id != session)
            for row in related
        )
        if conflicting or result["observation"] == "identity_conflict_or_partial" or len(groups) > 1:
            status = "group_identity_conflict"
        elif not complete_ids:
            status = "channel_identity_incomplete"
        elif not groups:
            status = "group_not_observed"
        else:
            status = "related_live_legs_observed"
        result.update({
            "group_observation": status,
            "linked_groups_observed": len(groups),
            "related_channels_observed": len(related),
            "channel_identity_complete": complete_ids,
            "pbx_termination_verified": False,
        })
    return results


def main():
    try:
        from main import load_dotenv
    except ImportError:
        from app.main import load_dotenv
    for candidate in (os.environ.get("HESABIX_PBX_ENV"), "/opt/HesabixTelephonyConnector/.env",
                      str(Path(__file__).resolve().parents[1] / ".env")):
        if candidate:
            load_dotenv(candidate)
    try:
        path = journal_path(os.environ.get("HESABIX_COMMAND_STATE_DIR", "/var/lib/hesabix-telephony-connector"),
                            os.environ["HESABIX_API_URL"], os.environ["HESABIX_BUSINESS_ID"], os.environ["HESABIX_PBX_ID"])
        uncertain = read_uncertain(path)
        host = os.environ.get("AMI_HOST", "127.0.0.1")
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise SnapshotError("Local AMI connection required")
        with socket.create_connection((host, int(os.environ.get("AMI_PORT", "5038"))), timeout=5) as sock:
            client = AmiSnapshotClient(sock)
            client.login(os.environ["AMI_USER"], os.environ["AMI_SECRET"])
            snapshot = client.status(detailed=True)
        print(json.dumps({"snapshot_complete":True, "observed_channels":len(snapshot),
                          "bridges":reconcile_channel_groups(uncertain,snapshot), "read_only":True}, indent=2))
        return 0
    except Exception:
        # Never print raw AMI frames, passwords or exception payloads.
        print(json.dumps({"snapshot_complete":False,"read_only":True,"error":"Journal or AMI snapshot unavailable; no reconciliation performed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
