"""Connector codec and membership tests; no live PBX or network tunnel."""
import json
import socket
import sys
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from media_multiplex import (LocalMember, MultiplexSessionAdapter, pack_amx2,
    unpack_amx2, pack_hsxm, unpack_hsxm)
from media_audiosocket import AS_PCM, _read_frame, _write_frame


def member(*, session=None, generation=None, audio=None, connection=None, seconds=30):
    return LocalMember(session or str(uuid.uuid4()), generation or str(uuid.uuid4()),
        audio or str(uuid.uuid4()), connection if connection is not None else object(),
        time.monotonic()+seconds)


def ready(adapter,*members):
    adapter.observe(json.dumps({"type":"ready","protocol":"arc-media-multiplex-v3",
        "sessions":[{"session_id":m.session_id,"bridge_id":m.generation} for m in members]}))


def event(adapter,kind,m):
    adapter.observe(json.dumps({"type":kind,"session_id":m.session_id,"bridge_id":m.generation}))


class MultiplexAdapterTests(unittest.TestCase):
    def test_exact_wire_formats(self):
        sid="12345678-1234-4234-8234-123456789abc"
        gen="87654321-4321-4321-8321-cba987654321"
        pcm=b"\x01\x00"
        amx=pack_amx2(sid,gen,pcm)
        self.assertEqual(amx.hex(),"414d583212345678123442348234123456789abc87654321432143218321cba9876543210100")
        self.assertEqual(unpack_amx2(amx),(sid,gen,pcm))
        hs=pack_hsxm(sid,pcm,direction=2)
        self.assertEqual(hs,b"HSXM\x02\x00\x00\x02"+sid.encode()+pcm)
        self.assertEqual(unpack_hsxm(hs,direction=2),(sid,pcm))
        for raw in (hs+b"\x00\x00",hs[:5]+b"\x01"+hs[6:],hs[:-1],hs[:4]+b"\x01"+hs[5:]):
            with self.assertRaises(ValueError):
                unpack_hsxm(raw,direction=2)
        for raw in (amx[:36],amx[:-1],amx[:36]+bytes(4098),hs):
            with self.assertRaises(ValueError):
                unpack_amx2(raw)
        with self.assertRaises(ValueError):
            pack_hsxm(sid.upper(),pcm,direction=2)

    def test_exact_audio_connection_and_socketpair(self):
        connector,pbx=socket.socketpair()
        try:
            connector.settimeout(1)
            pbx.settimeout(1)
            first=member(connection=connector)
            adapter=MultiplexSessionAdapter([first])
            pcm=b"\x01\x00"*160
            self.assertIsNone(adapter.from_audio(first,connector,pcm))
            ready(adapter,first)
            _write_frame(pbx,AS_PCM,pcm)
            kind,raw=_read_frame(connector)
            self.assertEqual(kind,AS_PCM)
            frame=adapter.from_audio(first,connector,raw)
            self.assertEqual(unpack_amx2(frame),(first.session_id,first.generation,pcm))
            self.assertIsNone(adapter.from_audio(first,object(),pcm))
            self.assertIsNone(adapter.from_hsxm(first,connector,
                pack_hsxm(str(uuid.uuid4()),pcm,direction=2)))
            self.assertEqual(adapter.from_hsxm(first,connector,pack_hsxm(first.session_id,pcm,direction=2)),frame)
            self.assertEqual(adapter.to_audio(frame),(first,pcm))
            self.assertEqual(adapter.to_hsxm(frame),(first,pack_hsxm(first.session_id,pcm,direction=1)))
            self.assertIsNone(adapter.to_audio(pack_amx2(first.session_id,str(uuid.uuid4()),pcm)))
            bound,raw=adapter.to_audio(frame)
            _write_frame(bound.audio_connection,AS_PCM,raw)
            self.assertEqual(_read_frame(pbx),(AS_PCM,pcm))
            adapter.disconnect()
            self.assertIsNone(adapter.to_audio(frame))
        finally:
            connector.close()
            pbx.close()

    def test_add_renew_remove_and_stale_member(self):
        one,two=member(),member()
        adapter=MultiplexSessionAdapter([one])
        ready(adapter,one)
        request=json.loads(adapter.request("add",two,ticket="a"*43))
        self.assertEqual(request,{"type":"session.add","ticket":"a"*43})
        self.assertIsNone(adapter.from_audio(two,two.audio_connection,b"\x00\x00"))
        with self.assertRaises(ValueError):
            adapter.request("remove",one)
        event(adapter,"session.added",two)
        newer=member(session=two.session_id,generation=two.generation,audio=two.audio_uuid,
            connection=two.audio_connection,seconds=50)
        adapter.request("renew",newer,ticket="b"*43)
        event(adapter,"session.renewed",newer)
        self.assertIsNone(adapter.from_audio(two,two.audio_connection,b"\x00\x00"))
        self.assertIsNotNone(adapter.from_audio(newer,newer.audio_connection,b"\x00\x00"))
        adapter.request("remove",one)
        self.assertIsNone(adapter.from_audio(one,one.audio_connection,b"\x00\x00"))
        event(adapter,"session.removed",one)
        with self.assertRaises(ValueError):
            adapter.request("add",one,ticket="c"*43)
        self.assertTrue(adapter.ready)
        event(adapter,"session.revoked",newer)
        self.assertFalse(adapter.ready)

    def test_renewal_budget_is_independent_of_membership_and_rate_limited(self):
        from media_multiplex import ControlBudget
        with patch("media_multiplex.time.monotonic") as clock:
            clock.return_value=100
            budget=ControlBudget()
            for _ in range(8):
                self.assertTrue(budget.take("renew"))
            self.assertFalse(budget.take("renew"))
            self.assertFalse(budget.take("remove"))
            for n in range(64):
                clock.return_value+=.25
                self.assertTrue(budget.take("add" if n%2 else "remove"))
            clock.return_value+=.25
            self.assertFalse(budget.take("add"))
            self.assertFalse(budget.take("remove"))
            for _ in range(1000):
                clock.return_value+=.25
                self.assertTrue(budget.take("renew"))
            self.assertEqual(budget.membership_attempts,64)

    def test_mismatch_and_ambiguous_timeout_close(self):
        first=member()
        adapter=MultiplexSessionAdapter([first])
        with self.assertRaises(ValueError):
            ready(adapter,member())
        self.assertFalse(adapter.ready)
        adapter=MultiplexSessionAdapter([first])
        ready(adapter,first)
        adapter.request("add",member(),ticket="a"*43)
        with patch("media_multiplex.time.monotonic",return_value=adapter._deadline+1):
            self.assertFalse(adapter.check_deadline())
        self.assertFalse(adapter.ready)
        adapter=MultiplexSessionAdapter([first])
        ready(adapter,first)
        with self.assertRaises(ValueError):
            adapter.observe('{"type":"bridge.stop"}')
        self.assertFalse(adapter.ready)

    def test_renew_ack_cannot_resurrect_expired_local_grant(self):
        old=member(seconds=1)
        adapter=MultiplexSessionAdapter([old])
        ready(adapter,old)
        new=member(session=old.session_id,generation=old.generation,audio=old.audio_uuid,
            connection=old.audio_connection,seconds=30)
        adapter.request("renew",new,ticket="a"*43)
        with patch("media_multiplex.time.monotonic",return_value=old.expires_at+0.01):
            with self.assertRaises(ValueError):
                event(adapter,"session.renewed",new)
        self.assertFalse(adapter.ready)

    def test_exact_revoke_crossing_terminal_remove_drains(self):
        one=member()
        adapter=MultiplexSessionAdapter([one])
        ready(adapter,one)
        adapter.request("remove",one)
        event(adapter,"session.revoked",one)
        self.assertTrue(adapter.drained)
        self.assertFalse(adapter.ready)
        self.assertIsNone(adapter.from_audio(one,one.audio_connection,b"\x00\x00"))

    def test_exact_revoke_crossing_remove_preserves_survivor_and_waits_for_ack(self):
        one,two=member(),member()
        adapter=MultiplexSessionAdapter([one,two])
        ready(adapter,one,two)
        adapter.request("remove",one)
        event(adapter,"session.revoked",one)
        self.assertTrue(adapter.update_pending)
        self.assertFalse(adapter.drained)
        self.assertTrue(adapter.ready)
        self.assertIsNone(adapter.from_audio(one,one.audio_connection,b"\x00\x00"))
        self.assertIsNotNone(adapter.from_audio(two,two.audio_connection,b"\x00\x00"))
        event(adapter,"session.removed",one)
        self.assertFalse(adapter.update_pending)
        self.assertTrue(adapter.ready)
        self.assertIsNotNone(adapter.from_audio(two,two.audio_connection,b"\x00\x00"))
        with self.assertRaises(ValueError):
            adapter.request("add",one,ticket="a"*43)

    def test_wrong_remove_ack_after_revoke_fails_closed(self):
        one,two=member(),member()
        adapter=MultiplexSessionAdapter([one,two])
        ready(adapter,one,two)
        adapter.request("remove",one)
        event(adapter,"session.revoked",one)
        with self.assertRaises(ValueError):
            event(adapter,"session.removed",two)
        self.assertFalse(adapter.ready)
        self.assertFalse(adapter.drained)

    def test_last_revoke_with_unconfirmed_add_is_ambiguous(self):
        one,two=member(),member()
        adapter=MultiplexSessionAdapter([one])
        ready(adapter,one)
        adapter.request("add",two,ticket="a"*43)
        with self.assertRaises(ValueError):
            event(adapter,"session.revoked",one)
        self.assertFalse(adapter.drained)
        self.assertFalse(adapter.ready)

    def test_revoke_other_member_during_pending_add(self):
        one,two,three=member(),member(),member()
        adapter=MultiplexSessionAdapter([one,two])
        ready(adapter,one,two)
        adapter.request("add",three,ticket="a"*43)
        event(adapter,"session.revoked",one)
        event(adapter,"session.added",three)
        self.assertTrue(adapter.ready)
        self.assertIsNotNone(adapter.from_audio(two,two.audio_connection,b"\x00\x00"))
        self.assertIsNotNone(adapter.from_audio(three,three.audio_connection,b"\x00\x00"))
        self.assertIsNone(adapter.from_audio(one,one.audio_connection,b"\x00\x00"))


if __name__=="__main__":
    unittest.main()
