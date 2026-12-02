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
