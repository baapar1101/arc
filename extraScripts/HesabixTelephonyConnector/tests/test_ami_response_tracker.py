"""Synthetic AMI correlation and socket capture tests, no actual PBX."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from ami_response_tracker import Action, AmiResponseTracker
from command_journal import CommandJournal
from main import AmiClient


class CorrelationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.journal = CommandJournal(self.tmp.name, base_url="https://ci.example.invalid", business_id=1, pbx_id=2)
        self.tracker = AmiResponseTracker(self.journal)

    def tearDown(self):
        self.journal.close()
        self.tmp.cleanup()

    def register(self, *kinds, cid="ci-1"):
        self.assertEqual(self.journal.claim({"command_id": cid}), "execute")
        actions = [Action(kind) for kind in kinds]
        self.assertTrue(self.tracker.register(cid, actions))
        return actions

    def event(self, action, response="Success", event=None):
        frame = {"ActionID": action.action_id, "Response": response}
        if event:
            frame["Event"] = event
        self.tracker.observe(frame)

    def test_immediate_response_and_unrelated_events(self):
        action, = self.register("PlayDTMF")
        self.tracker.observe({"Response": "Success", "ActionID": "unknown"})
        self.event(action, event="Newchannel")
        self.assertEqual(self.journal.pending_acks(), [])
        self.tracker.observe({"actionid": action.action_id, "response": "Success"})
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))
        self.event(action, response="Error")
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))

    def test_originate_acceptance_is_not_final(self):
        action, = self.register("Originate")
        self.event(action)
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(action, response="Failure", event="OriginateResponse")
        self.assertEqual(self.journal.outcome("ci-1"), (False, "ami_rejected"))

    def test_originate_response_can_arrive_first(self):
        action, = self.register("Originate")
        self.event(action, event="OriginateResponse")
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(action)
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))

    def test_confirmed_dispatch_relay_uses_wire_id_and_exact_uniqueid(self):
        import json
        import uuid
        from ami_dispatch_evidence import DispatchEvidenceSink
        local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        peer.settimeout(0.1)
        audio,sid = str(uuid.uuid4()),str(uuid.uuid4())
        current = [False]
        def lookup(value,active):
            return (sid,123) if value==audio and (not active or current[0]) else None
        sink = DispatchEvidenceSink(local,business_id=1,pbx_id=2,lookup=lookup)
        self.tracker.on_confirmed = sink.confirmed
        ami = AmiClient("localhost",1,"ci","ci")
        ami._sock,wire = socket.socketpair()
        try:
            self.assertEqual(self.journal.claim({"command_id":"ci-wire"}),"execute")
            ami.begin_capture()
            ami.originate_to_application("Local/100@test","AudioSocket",audio+",127.0.0.1:9092",action_id=audio)
            actions = ami.end_capture()
            action, = actions
            self.assertIn(("ActionID: "+action.action_id).encode(),wire.recv(4096))
            self.assertTrue(self.tracker.register("ci-wire",actions))
            self.assertTrue(sink.arm_outbound(dict(session_id=sid,audiosocket_uuid=audio,call_id=123)))
            root,source,dest="Local/100@test-00000001;1","Local/100@test-00000001;2","PJSIP/ci-00000005"
            sink.observe(dict(Event="UserEvent",UserEvent="HesabixOutboundDialReady",
                AudioUUID=audio,Uniqueid="171.3",Channel=source))
            sink.observe(dict(Event="DialBegin",Uniqueid="171.3",Channel=source,
                DestUniqueid="171.4",DestChannel=dest))
            sink.observe(dict(Event="DialEnd",Uniqueid="171.3",Channel=source,
                DestUniqueid="171.4",DestChannel=dest,DialStatus="ANSWER"))
            for uid,channel in (("171.3",source),("171.4",dest)):
                sink.observe(dict(Event="BridgeEnter",BridgeUniqueid="ci-bridge",
                    Uniqueid=uid,Channel=channel))
            digit=dict(session_id=sid,audiosocket_uuid=audio,bridge_id=str(uuid.uuid4()),
                call_id=123,digit="5",dtmf_direction="outbound",source_command_id="ci-wire")
            self.assertIsNone(sink.outbound_dtmf_leg(sid,audio,123))
            self.assertIsNone(sink.dtmf_channel(digit))
            self.tracker.observe({"Event":"OriginateResponse","Response":"Success",
                "ActionID":action.action_id,"Uniqueid":"171.2","Channel":root})
            sink.flush()
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            self.event(action)
            self.assertEqual(self.journal.outcome("ci-wire"),(True,"ami_confirmed"))
            sink.flush()
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            self.assertIsNone(sink.outbound_dtmf_leg(sid,audio,123))
            current[0] = True
            sink.flush()
            self.assertEqual(sink.outbound_dtmf_leg(sid,audio,123),("171.4",dest))
            self.assertEqual(sink.dtmf_channel(digit),dest)
            # Wire capture proves that only the locally resolved SIP leg is
            # submitted, and the digit has its own durable AMI correlation.
            dtmf_id="ci-dtmf-out"
            self.assertEqual(self.journal.claim({"command_id":dtmf_id}),"execute")
            ami.begin_capture()
            ami.play_dtmf(sink.dtmf_channel(digit),digit["digit"])
            dtmf_actions=ami.end_capture()
            dtmf_action,=dtmf_actions
            packet=wire.recv(4096)
            self.assertIn(b"Action: PlayDTMF\r\n",packet)
            self.assertIn(("Channel: "+dest+"\r\n").encode(),packet)
            self.assertIn(b"Digit: 5\r\n",packet)
            self.assertIn(("ActionID: "+dtmf_action.action_id+"\r\n").encode(),packet)
            self.assertTrue(self.tracker.register(dtmf_id,dtmf_actions))
            self.event(dtmf_action)
            self.assertEqual(self.journal.outcome(dtmf_id),(True,"ami_confirmed"))
            for changed in (dict(digit,source_command_id="wrong"),dict(digit,channel=dest),
                    dict(digit,uniqueid="171.4"),dict(digit,call_id=124),
                    dict(digit,digit="12"),dict(digit,dtmf_direction="inbound")):
                self.assertIsNone(sink.dtmf_channel(changed))
            self.assertIsNone(sink.outbound_dtmf_leg(sid,audio,124))
            hang=dict(type="softphone_edge_hangup",command_id=str(uuid.uuid4()),
                session_id=sid,call_id=123,audiosocket_uuid=audio,bridge_id=digit["bridge_id"],
                source_command_id="ci-wire",hangup_direction="outbound")
            for invalid in (dict(hang,channel=dest),dict(hang,uniqueid="171.4"),
                    dict(hang,channels=[dest]),dict(hang,source_command_id="wrong"),
                    dict(hang,hangup_direction="inbound"),dict(hang,call_id=124),
                    dict(hang,command_id="bad")):
                self.assertIsNone(sink.claim_hangup(invalid))
            self.assertEqual(sink.claim_hangup(hang),dest)
            self.assertIsNone(sink.claim_hangup(dict(hang,command_id=str(uuid.uuid4()))))
            self.assertIsNone(sink.dtmf_channel(digit))
            body = json.loads(peer.recv(2048))
            self.assertEqual((body["action_id"],body["unique_id"],body["audio_uuid"],body["session_id"]),
                             (action.action_id,"171.2",audio,sid))
            sink.observe({"Event":"Hangup","Uniqueid":"other","Linkedid":"171.2"})
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            sink.observe(dict(Event="BridgeLeave",BridgeUniqueid="ci-bridge",Uniqueid="171.4",Channel=dest))
            self.assertIsNone(sink.outbound_dtmf_leg(sid,audio,123))
            self.assertIsNone(sink.dtmf_channel(digit))
            sink.observe({"Event":"Hangup","Uniqueid":"171.2"})
            self.assertEqual(json.loads(peer.recv(2048)),dict(body,type="ended"))
            self.assertIsNone(sink.outbound_dtmf_leg(sid,audio,123))
            sink.flush()
            self.event(action)
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
        finally:
            ami.close()
            wire.close()
            sink.close()
            peer.close()

    def test_inbound_redirect_needs_exact_leg_both_acks_and_dialplan_evidence(self):
        import json
        import uuid
        from ami_dispatch_evidence import DispatchEvidenceSink
        local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        peer.settimeout(0.1)
        sid,audio = str(uuid.uuid4()),str(uuid.uuid4())
        uid,channel = "171.8","PJSIP/ci-0001"
        sink = DispatchEvidenceSink(local,business_id=1,pbx_id=2,
            lookup=lambda value,active:(sid,123) if value==audio else None)
        self.tracker.on_confirmed = sink.confirmed
        ami = AmiClient("localhost",1,"ci","ci")
        ami._sock,wire = socket.socketpair()
        try:
            cmd = dict(command_id="ci-inbound",session_id=sid,audiosocket_uuid=audio,
                       call_id=123,uniqueid=uid,channel=channel)
            dtmf = dict(cmd,bridge_id=str(uuid.uuid4()),digit="5")
            self.assertIsNone(sink.dtmf_channel(dtmf))
            self.assertIsNone(sink.claim_inbound(cmd))
            sink.observe(dict(Event="UserEvent",UserEvent="HesabixInboundSoftphone",
                              Uniqueid=uid,Channel=channel))
            self.assertIsNone(sink.claim_inbound(dict(cmd,channel="PJSIP/wrong")))
            intent = sink.claim_inbound(cmd)
            self.assertIsNotNone(intent)
            self.assertIsNone(sink.claim_inbound(cmd))
            self.assertEqual(self.journal.claim(cmd),"execute")
            ami.begin_capture()
            ami.set_var(channel,"HSX_UUID",audio,action_id=audio)
            ami.redirect(channel,"s",context="hesabix-softphone-relay",action_id=audio)
            actions = ami.end_capture()
            self.assertTrue(sink.register_inbound(cmd["command_id"],actions,intent))
            self.assertTrue(self.tracker.register(cmd["command_id"],actions))
            self.event(actions[0])
            sink.flush()
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            self.event(actions[1])
            sink.flush()
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            sink.observe(dict(Event="UserEvent",UserEvent="HesabixInboundMediaReady",
                              Uniqueid="wrong",Channel=channel,AudioUUID=audio))
            sink.flush()
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            sink.observe(dict(Event="UserEvent",UserEvent="HesabixInboundMediaReady",
                              Uniqueid=uid,Channel=channel,AudioUUID=audio))
            sink.flush()
            body = json.loads(peer.recv(2048))
            self.assertEqual((body["action_id"],body["unique_id"],body["audio_uuid"]),
                             (actions[1].action_id,uid,audio))
            self.assertEqual(sink.dtmf_channel(dtmf),channel)
            for invalid in (dict(channel="PJSIP/other"),dict(uniqueid="wrong"),
                            dict(call_id=124),dict(session_id=str(uuid.uuid4())),
                            dict(audiosocket_uuid=str(uuid.uuid4())),dict(bridge_id="bad"),
                            dict(digit="12"),dict(digit="\r\n"),dict(digit="")):
                self.assertIsNone(sink.dtmf_channel(dict(dtmf,**invalid)))
            self.assertIsNone(sink.dtmf_channel(cmd))
            hang=dict(type="softphone_edge_hangup",command_id=str(uuid.uuid4()),
                session_id=sid,call_id=123,audiosocket_uuid=audio,bridge_id=dtmf["bridge_id"],
                source_command_id="ci-inbound",hangup_direction="inbound")
            self.assertIsNone(sink.claim_hangup(dict(hang,hangup_direction="outbound")))
            self.assertEqual(sink.claim_hangup(hang),channel)
            self.assertIsNone(sink.claim_hangup(hang))
            self.assertIsNone(sink.dtmf_channel(dtmf))
            sink.observe(dict(Event="Hangup",Uniqueid=uid))
            self.assertEqual(json.loads(peer.recv(2048)),dict(body,type="ended"))
            self.assertIsNone(sink.dtmf_channel(dtmf))
        finally:
            ami.close()
            wire.close()
            sink.close()
            peer.close()

    def test_inbound_conflicting_media_ready_closes_relay(self):
        import uuid
        from ami_dispatch_evidence import DispatchEvidenceSink
        local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        peer.settimeout(0.1)
        sink = DispatchEvidenceSink(local,business_id=1,pbx_id=2,lookup=lambda *_:None)
        try:
            uid,channel = "171.8","PJSIP/ci-0001"
            audio,sid = str(uuid.uuid4()),str(uuid.uuid4())
            sink.observe(dict(Event="UserEvent",UserEvent="HesabixInboundSoftphone",
                              Uniqueid=uid,Channel=channel))
            self.assertIsNotNone(sink.claim_inbound(dict(uniqueid=uid,channel=channel,
                session_id=sid,audiosocket_uuid=audio,call_id=123)))
            event = dict(Event="UserEvent",UserEvent="HesabixInboundMediaReady",
                         Uniqueid=uid,Channel=channel,AudioUUID=audio)
            sink.observe(event)
            sink.observe(dict(event,AudioUUID=str(uuid.uuid4())))
            self.assertEqual(peer.recv(2048),b"")
        finally:
            sink.close()
            peer.close()

    def test_conflicting_ami_identity_headers_terminate_reader(self):
        ami = AmiClient("localhost",1,"ci","ci")
        ami._sock,wire = socket.socketpair()
        try:
            wire.sendall(b"Event: Hangup\r\nUniqueid: 1\r\nuniqueid: 2\r\n\r\n"
                         b"Event: Hangup\r\nUniqueid: 3\r\n\r\n")
            wire.shutdown(socket.SHUT_WR)
            self.assertEqual(list(ami.read_events()),[])
        finally:
            ami.close()
            wire.close()

    def test_physical_detach_retires_only_exact_evidence_without_ami_hangup(self):
        import json
        import uuid
        from ami_dispatch_evidence import DispatchEvidenceSink
        local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        peer.settimeout(.1)
        identities = {str(uuid.uuid4()):(str(uuid.uuid4()),i+1) for i in range(3)}
        sink = DispatchEvidenceSink(local,business_id=1,pbx_id=2,
            lookup=lambda audio,active:identities.get(audio))
        self.tracker.on_confirmed = sink.confirmed
        try:
            audio1,audio2,audio3 = identities
            def confirm(audio,cid,uid):
                self.assertEqual(self.journal.claim({"command_id":cid}),"execute")
                action = Action("Originate",original_id=audio)
                self.assertTrue(self.tracker.register(cid,[action]))
                self.event(action)
                self.tracker.observe({"Event":"OriginateResponse","Response":"Success",
                    "ActionID":action.action_id,"Uniqueid":uid})
                sink.flush()
            confirm(audio1,"physical-1","uid-1")
            a = json.loads(peer.recv(2048))
            confirm(audio2,"physical-2","uid-2")
            b = json.loads(peer.recv(2048))
            callback = threading.Thread(target=sink.audio_detached,args=(audio1,))
            callback.start()
            callback.join(1)
            self.assertFalse(callback.is_alive())
            self.assertEqual(json.loads(peer.recv(2048)),dict(a,type="detached"))
            sink.audio_detached(audio1)
            sink.observe({"Event":"Hangup","Uniqueid":"uid-1"})
            confirm(audio1,"physical-replay","uid-fresh")
            sink.audio_detached(audio3)
            confirm(audio3,"physical-before-confirm","uid-3")
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            identities.pop(audio2)
            sink.flush()
            self.assertEqual(json.loads(peer.recv(2048)),dict(b,type="detached"))
        finally:
            sink.close()
            peer.close()

    def test_recycling_evidence_keeps_tombstones_across_sequential_calls(self):
        import json
        import uuid
        from ami_dispatch_evidence import DispatchEvidenceSink
        local,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        peer.settimeout(.1)
        identities={}
        sink=DispatchEvidenceSink(local,business_id=1,pbx_id=2,
            lookup=lambda audio,active:identities.get(audio),recycle=True)
        self.tracker.on_confirmed=sink.confirmed
        def confirm(audio,uid,cid):
            self.assertEqual(self.journal.claim({"command_id":cid}),"execute")
            action=Action("Originate",original_id=audio)
            self.assertTrue(self.tracker.register(cid,[action]))
            self.event(action)
            self.tracker.observe({"Event":"OriginateResponse","Response":"Success",
                "ActionID":action.action_id,"Uniqueid":uid})
            sink.flush()
        try:
            used=[]
            for i in range(8):
                audio,sid=str(uuid.uuid4()),str(uuid.uuid4())
                identities[audio]=(sid,i+1)
                confirm(audio,"leg-%d"%i,"turn-%d"%i)
                body=json.loads(peer.recv(2048))
                self.assertEqual(body["audio_uuid"],audio)
                sink.audio_detached(audio)
                self.assertEqual(json.loads(peer.recv(2048)),dict(body,type="detached"))
                used.append(audio)
                self.assertFalse(sink._active)
                self.assertFalse(sink._pending)
            confirm(used[0],"new-leg","replay-audio")
            audio=str(uuid.uuid4())
            identities[audio]=(str(uuid.uuid4()),99)
            confirm(audio,"leg-0","replay-leg")
            with self.assertRaises(socket.timeout):
                peer.recv(2048)
            self.assertEqual(len(sink._seen),8)
        finally:
            sink.close()
            peer.close()

    def test_immediate_rejection(self):
        action, = self.register("Redirect")
        self.event(action, response="Error")
        self.assertEqual(self.journal.outcome("ci-1"), (False, "ami_rejected"))

    def test_partial_multi_action_is_quarantined(self):
        first, second = self.register("Setvar", "Redirect")
        self.event(first)
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(second, response="Error")
        self.assertEqual(self.journal.uncertain_count(), 1)
        self.assertEqual(self.journal.pending_acks(), [])

    def test_multi_action_all_confirmed(self):
        first, second = self.register("Hangup", "Hangup")
        self.event(second)
        self.assertEqual(self.journal.pending_acks(), [])
        self.event(first)
        self.assertEqual(self.journal.outcome("ci-1"), (True, "ami_confirmed"))

    def test_timeout_disconnect_and_late_response(self):
        with patch("ami_response_tracker.time.monotonic", return_value=10):
            first, = self.register("PlayDTMF")
            second, = self.register("Originate", cid="ci-2")
        with patch("ami_response_tracker.time.monotonic", return_value=191):
            self.event(first)
            self.tracker.expire()
        self.assertEqual(self.journal.uncertain_count(), 2)
        self.event(second)
        self.assertEqual(self.journal.pending_acks(), [])
        third, = self.register("Hangup", cid="ci-3")
        self.tracker.disconnect()
        self.event(third)
        self.assertEqual(self.journal.uncertain_count(), 3)

    def test_empty_capture_cannot_claim_success(self):
        self.assertEqual(self.journal.claim({"command_id": "ci-empty"}), "execute")
        self.assertFalse(self.tracker.register("ci-empty", []))
        self.assertEqual(self.journal.uncertain_count(), 1)
        self.assertEqual(self.journal.pending_acks(), [])

    def test_real_socket_capture_and_background_thread_isolation(self):
        ami = AmiClient("localhost", 1, "ci", "ci")
        local, peer = socket.socketpair()
        ami._sock = local
        peer.settimeout(2)
        try:
            ami.begin_capture()
            ami.originate_to_application("Local/100@test", "AudioSocket", "synthetic",
                                         action_id="old-bridge-id")
            worker = threading.Thread(target=lambda: ami.hangup("synthetic"))
            worker.start()
            worker.join(timeout=2)
            self.assertFalse(worker.is_alive())
            ami.play_dtmf("synthetic", "1")
            actions = ami.end_capture()
            self.assertEqual(len(actions), 2)
            self.assertEqual(actions[0].original_id, "old-bridge-id")
            self.assertNotEqual(actions[0].action_id, actions[1].action_id)
            received = b""
            while received.count(b"\r\n\r\n") < 3:
                received += peer.recv(4096)
            for action in actions:
                self.assertIn(("ActionID: " + action.action_id).encode(), received)
            self.assertNotIn(b"ActionID: old-bridge-id", received)
            self.assertEqual(received.count(b"ActionID:"), 2)
            with self.assertRaises(ValueError):
                ami.play_dtmf("synthetic\r\nAction: Hangup", "1")
        finally:
            ami.close()
            peer.close()


if __name__ == "__main__":
    unittest.main()
