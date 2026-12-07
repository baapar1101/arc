"""Direct outbound leg evidence regression: no actual SIP calls."""
from pathlib import Path
import sys
import unittest
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from outbound_leg_evidence import OutboundLegEvidence


class OutboundLegTests(unittest.TestCase):
    def setUp(self):
        self.e=OutboundLegEvidence()
        self.audio,self.session=[str(uuid.uuid4()) for _ in range(2)]
        self.root=("171.1","Local/100@direct-00000001;1")
        self.src=("171.2","Local/100@direct-00000001;2")
        self.dst=("171.3","PJSIP/trunk-00000005")
        self.assertTrue(self.e.arm(self.audio,self.session,301))

    def event(self,kind,leg=None,**extra):
        if leg:
            extra.update(Uniqueid=leg[0],Channel=leg[1])
        self.e.observe(dict(Event=kind,**extra))

    def marker(self,leg=None):
        self.event("UserEvent",leg or self.src,UserEvent="HesabixOutboundDialReady",AudioUUID=self.audio)

    def dial(self,kind="DialBegin",dest=None,**kw):
        dst=dest or self.dst
        self.event(kind,self.src,DestUniqueid=dst[0],DestChannel=dst[1],**kw)

    def bridge(self,kind="BridgeEnter",leg=None,bid="pbx-bridge"):
        self.event(kind,leg or self.dst,BridgeUniqueid=bid)

    def resolve(self):
        return self.e.resolve(self.audio,self.session,301,self.root[0])

    def ready(self):
        self.marker()
        self.dial()
        self.dial("DialEnd",DialStatus="ANSWER")
        self.bridge(leg=self.src)
        self.bridge()
        self.e.confirm(self.audio,self.root)

    def test_exact_direct_answer_bridge_even_before_originate_ack(self):
        self.marker()
        self.dial()
        self.bridge(leg=self.src)
        self.bridge()
        self.assertIsNone(self.resolve())
        self.e.confirm(self.audio,self.root)
        self.assertIsNone(self.resolve())
        self.dial("DialEnd",DialStatus="ANSWER")
        self.assertEqual(self.resolve(),self.dst)
        self.assertIsNone(self.e.resolve(self.audio,self.session,302,self.root[0]))
        self.assertIsNone(self.e.resolve(self.audio,self.session,301,"wrong"))

    def test_missing_marker_never_uses_linkedid(self):
        self.e.confirm(self.audio,self.root)
        self.dial(Linkedid=self.root[0])
        self.dial("DialEnd",DialStatus="ANSWER")
        self.bridge(leg=self.src)
        self.bridge()
        self.assertIsNone(self.resolve())

    def test_wrong_local_mate(self):
        self.ready()
        self.e.confirm(self.audio,("171.9","Local/100@direct-00000002;1"))
        self.assertIsNone(self.resolve())

    def test_nested_local_or_fork_is_not_eligible(self):
        self.marker()
        self.dial(dest=("171.4","Local/200@nested-00000002;1"))
        self.ready()
        self.assertIsNone(self.resolve())
        self.setUp()
        self.marker()
        self.dial()
        self.dial(dest=("171.4","PJSIP/other-00000006"))
        self.ready()
        self.assertIsNone(self.resolve())

    def test_bridge_leave_cannot_reactivate(self):
        self.ready()
        self.assertEqual(self.resolve(),self.dst)
        self.bridge("BridgeLeave")
        self.bridge()
        self.assertIsNone(self.resolve())

    def test_third_member_cannot_reactivate(self):
        self.ready()
        other=("171.9","PJSIP/other-00000009")
        self.bridge(leg=other)
        self.bridge("BridgeLeave",leg=other)
        self.assertIsNone(self.resolve())

    def test_hangup_rename_transfer_and_optimization_revoke(self):
        for kind in ("Hangup","Rename","BlindTransfer","AttendedTransfer","LocalOptimizationBegin"):
            with self.subTest(kind=kind):
                self.setUp()
                self.ready()
                self.assertEqual(self.resolve(),self.dst)
                self.event(kind,self.dst)
                self.assertIsNone(self.resolve())

    def test_audio_detach_and_non_reuse(self):
        self.ready()
        self.e.retire(self.audio)
        self.assertIsNone(self.resolve())
        self.assertFalse(self.e.arm(self.audio,self.session,301))

    def test_unanswered_or_changed_identity(self):
        self.marker()
        self.dial()
        self.dial("DialEnd",DialStatus="BUSY")
        self.ready()
        self.assertIsNone(self.resolve())
        self.setUp()
        self.ready()
        self.event("Newchannel",("changed",self.dst[1]))
        self.assertIsNone(self.resolve())


if __name__=="__main__":
    unittest.main()
