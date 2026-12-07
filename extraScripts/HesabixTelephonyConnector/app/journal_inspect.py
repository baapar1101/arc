"""Offline read-only inspection of one exact connector journal.

No API/AMI/Redis calls, recovery writes, schema creation, or command replay.
Run as the journal owner only after stopping the scoped Connector. Missing
scope, active owner, unsafe paths, incomplete schema or hot SQLite sidecars
are not proof of a clean journal. This tool never clears uncertainty.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from urllib.parse import urlsplit
import uuid

try:
    from .command_journal import journal_scope, _ID
except ImportError:
    from command_journal import journal_scope, _ID


def _safe_file(path):
    info=path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
            or info.st_mode & 0o077 or info.st_nlink!=1):
        raise RuntimeError("Unsafe journal file")
    return info


def inspect(directory,*,base_url,business_id,pbx_id,show_identities=False,limit=20):
    if (type(business_id) is not int or business_id<1 or type(pbx_id) is not int or pbx_id<1
            or type(limit) is not int or not 1<=limit<=50):
        raise ValueError("Invalid scope or limit")
    url=urlsplit(base_url)
    if (url.scheme!="https" or not url.hostname or url.username is not None
            or url.password is not None or url.path not in ("","/") or url.query or url.fragment):
        raise ValueError("Invalid API origin")
    root=Path(directory)
    info=root.lstat()
    if (not root.is_absolute() or not stat.S_ISDIR(info.st_mode)
            or info.st_uid!=os.geteuid() or info.st_mode & 0o077):
        raise RuntimeError("Unsafe journal directory")
    scope=journal_scope(base_url,business_id,pbx_id)
    lock=root/(scope+".lock")
    dbpath=root/(scope+".sqlite3")
    sidecars=[Path(str(dbpath)+suffix) for suffix in ("-journal","-wal","-shm")]
    if not os.path.lexists(lock) and not os.path.lexists(dbpath):
        if any(os.path.lexists(p) for p in sidecars):
            raise RuntimeError("Incomplete journal")
        return {"status":"uninitialized","review_required":True,
                "scope":{"business_id":business_id,"pbx_id":pbx_id},
                "production_ready":False}
    lockinfo=_safe_file(lock)
    dbinfo=_safe_file(dbpath)
    fd=os.open(str(lock),os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    db=None
    try:
        actual=os.fstat(fd)
        if (actual.st_dev,actual.st_ino)!=(lockinfo.st_dev,lockinfo.st_ino):
            raise RuntimeError("Journal lock changed")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Never recover a hot journal in an offline read-only report.
        if any(os.path.lexists(p) for p in sidecars):
            raise RuntimeError("SQLite sidecars require operator review")
        actual=_safe_file(dbpath)
        if (actual.st_dev,actual.st_ino)!=(dbinfo.st_dev,dbinfo.st_ino):
            raise RuntimeError("Journal database changed")
        db=sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True,timeout=2)
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        # Both ledgers must exist, and known state values must account for
        # every row. Unexpected/incomplete schema is never reported clean.
        def counts(table,states):
            found=dict(db.execute("SELECT state,count(*) FROM "+table+" GROUP BY state"))
            if set(found)-set(states):
                raise RuntimeError("Unexpected journal state")
            return {s:found.get(s,0) for s in states}
        commands=counts("command_journal",("executing","uncertain","completed"))
        bridges=counts("bridge_journal",("prepared","active","uncertain","ended"))
        pending=db.execute("SELECT count(*) FROM command_journal WHERE state='completed' AND acked=0").fetchone()[0]
        unresolved_commands=commands["executing"]+commands["uncertain"]
        unresolved_bridges=bridges["prepared"]+bridges["active"]+bridges["uncertain"]
        report={"status":"review_required" if unresolved_commands or unresolved_bridges else "no_unresolved_effects",
            "review_required":bool(unresolved_commands or unresolved_bridges),
            "scope":{"business_id":business_id,"pbx_id":pbx_id},
            "commands":commands,"bridges":bridges,"completed_ack_pending":pending,
            "unresolved_commands":unresolved_commands,"unresolved_bridges":unresolved_bridges,
            "production_ready":False}
        if show_identities:
            command_rows=db.execute("SELECT command_id,state,updated_at FROM command_journal WHERE state IN ('executing','uncertain') ORDER BY updated_at,command_id LIMIT ?",(limit,)).fetchall()
            bridge_rows=db.execute("SELECT audio_uuid,session_id,call_id,bridge_id,state,updated_at FROM bridge_journal WHERE state IN ('prepared','active','uncertain') ORDER BY updated_at,audio_uuid LIMIT ?",(limit,)).fetchall()
            if any(not isinstance(row[0],str) or not _ID.fullmatch(row[0]) for row in command_rows):
                raise RuntimeError("Invalid command identity")
            def canonical(value):
                return isinstance(value,str) and str(uuid.UUID(value))==value
            for audio,sid,call,bid,_,_ in bridge_rows:
                if (not canonical(audio) or not canonical(sid)
                        or (bid is not None and not canonical(bid))
                        or (call is not None and (type(call) is not int or call<1))):
                    raise RuntimeError("Invalid bridge identity")
            report["command_review_sample"]=[dict(zip(("command_id","state","updated_at"),row)) for row in command_rows]
            report["bridge_review_sample"]=[dict(zip(("audio_uuid","session_id","call_id","bridge_id","state","updated_at"),row)) for row in bridge_rows]
            report["samples_truncated"]=unresolved_commands>limit or unresolved_bridges>limit
        return report
    finally:
        if db is not None:
            db.close()
        os.close(fd)


def main():
    parser=argparse.ArgumentParser(description="Offline ARC journal review (read only)")
    parser.add_argument("--show-identities",action="store_true",help="Include bounded opaque review IDs; keep output private")
    parser.add_argument("--limit",type=int,default=20)
    args=parser.parse_args()
    try:
        result=inspect(os.environ["HESABIX_COMMAND_STATE_DIR"],base_url=os.environ["HESABIX_API_URL"],
            business_id=int(os.environ["HESABIX_BUSINESS_ID"]),pbx_id=int(os.environ["HESABIX_PBX_ID"]),
            show_identities=args.show_identities,limit=args.limit)
        print(json.dumps(result,sort_keys=True,allow_nan=False))
        return 3 if result["status"]=="uninitialized" else (2 if result["review_required"] else 0)
    except Exception as exc:
        print(json.dumps({"status":"refused","error_type":type(exc).__name__,"production_ready":False}))
        return 1


if __name__=="__main__":
    raise SystemExit(main())
