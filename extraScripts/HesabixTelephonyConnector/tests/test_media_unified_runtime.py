"""Unified command admission and physical audio ownership regressions."""
import sys
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from media_unified_runtime import CommandAdmission
from media_multiplex_runtime import Grant


class CommandAdmissionTests(unittest.TestCase):
    def test_provisional_uuid_is_not_discovery_and_cannot_be_reused(self):
        a = CommandAdmission()
        sid,audio,generation = (str(uuid.uuid4()) for _ in range(3))
        grant = Grant(sid,generation,audio,time.monotonic()+10)
        self.assertFalse(a.admit(audio))
        self.assertTrue(a.reserve(sid,audio))
        self.assertFalse(a.allow(grant,grant.expires_at))
        self.assertTrue(a.admit(audio))
        self.assertFalse(a.admit(audio))
        self.assertFalse(a.allow(Grant(str(uuid.uuid4()),generation,audio,grant.expires_at),grant.expires_at))
        self.assertTrue(a.allow(grant,grant.expires_at))
        self.assertFalse(a.allow(grant,grant.expires_at))
        self.assertEqual(a.seen(),(audio,))
        a.retire(audio)
        self.assertFalse(a.reserve(sid,audio))
        self.assertFalse(a.admit(audio))

    def test_provisional_timeout_closes_admission_without_replay(self):
        a = CommandAdmission()
        sid,audio = str(uuid.uuid4()),str(uuid.uuid4())
        with patch("media_unified_runtime.time.monotonic",return_value=100):
            self.assertTrue(a.reserve(sid,audio))
            self.assertTrue(a.admit(audio))
        with patch("media_unified_runtime.time.monotonic",return_value=161):
            self.assertEqual(a.expired(),(audio,))
            self.assertFalse(a.reserve(sid,audio))
        a.close()
        self.assertFalse(a.reserve(str(uuid.uuid4()),str(uuid.uuid4())))


    def test_recycling_keeps_four_live_slots_and_audio_tombstones(self):
        a = CommandAdmission(recycle=True)
        sid = str(uuid.uuid4())
        used = []
        for _ in range(64):
            audio = str(uuid.uuid4())
            self.assertTrue(a.reserve(sid,audio))
            self.assertTrue(a.admit(audio))
            a.retire(audio)
            used.append(audio)
        self.assertFalse(a.reserve(sid,str(uuid.uuid4())))
        self.assertTrue(all(not a.admit(audio) and not a.reserve(sid,audio) for audio in used))
        b = CommandAdmission(recycle=True)
        for _ in range(4):
            self.assertTrue(b.reserve(str(uuid.uuid4()),str(uuid.uuid4())))
        self.assertFalse(b.reserve(str(uuid.uuid4()),str(uuid.uuid4())))

    def test_adapter_distinguishes_terminal_ack_from_disconnect(self):
        import json
        from media_multiplex import LocalMember,MultiplexSessionAdapter
        member = LocalMember(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),
                             object(),time.monotonic()+10)
        def ready():
            a = MultiplexSessionAdapter([member])
            a.observe(json.dumps({"type":"ready","protocol":"arc-media-multiplex-v3",
                "sessions":[{"session_id":member.session_id,"bridge_id":member.generation}]}))
            return a
        a = ready()
        a.disconnect()
        self.assertFalse(a.drained)
        a = ready()
        a.request("remove",member)
        a.observe(json.dumps({"type":"session.removed","session_id":member.session_id,
                             "bridge_id":member.generation}))
        self.assertTrue(a.drained)
        self.assertFalse(a.ready)
        a = ready()
        a.request("renew",LocalMember(member.session_id,member.generation,member.audio_uuid,
            member.audio_connection,member.expires_at+1),ticket="A"*43)
        with self.assertRaises(ValueError):
            a.observe(json.dumps({"type":"session.revoked","session_id":member.session_id,
                                 "bridge_id":member.generation}))
        self.assertFalse(a.drained)


    def test_exhaustion_preserves_existing_reservation_until_retired(self):
        a=CommandAdmission(recycle=True)
        sid=str(uuid.uuid4())
        for _ in range(63):
            audio=str(uuid.uuid4())
            self.assertTrue(a.reserve(sid,audio))
            a.retire(audio)
        self.assertFalse(a.exhausted)
        audio=str(uuid.uuid4())
        self.assertTrue(a.reserve(sid,audio))
        self.assertTrue(a.exhausted)
        self.assertFalse(a.exhausted_and_retired())
        self.assertFalse(a.reserve(str(uuid.uuid4()),str(uuid.uuid4())))
        self.assertTrue(a.admit(audio))
        grant=Grant(sid,str(uuid.uuid4()),audio,time.monotonic()+10)
        self.assertTrue(a.allow(grant,grant.expires_at))
        self.assertFalse(a.exhausted_and_retired())
        a.retire(audio)
        self.assertTrue(a.exhausted_and_retired())
        self.assertFalse(a.reserve(sid,audio))
