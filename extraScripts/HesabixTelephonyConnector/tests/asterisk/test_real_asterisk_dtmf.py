"""Two real loopback Asterisk PBXs; validate digits received over SIP/RTP.

No external network or production credentials. AMI ACK alone is insufficient:
the independent receiving PBX must report DTMFEnd Direction=Received on its
exact SIP channel. The API/Redis reservation is covered by separate TLS CI.
"""
import json
import queue
import socket
import sys
import tempfile
import threading
import time
import uuid

sys.path.insert(0,"/arc/app")
from main import AmiClient
from ami_response_tracker import AmiResponseTracker
from ami_dispatch_evidence import DispatchEvidenceSink
from command_journal import CommandJournal
from media_audiosocket import AudioSocketServer


def main():
    ami=AmiClient("127.0.0.1",5038,"arc-ci","arc-loopback-disposable")
    remote=AmiClient("127.0.0.1",5039,"arc-ci","arc-loopback-disposable")
    local,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    peer.setblocking(False)
    stopped=threading.Event()
    identities={}
    admitted=set()
    detached=set()
    lock=threading.Lock()
    events=queue.Queue(maxsize=4096)
    received=queue.Queue(maxsize=4096)
    failures=queue.Queue()
    workers=[]

    def lookup(audio,active):
        with lock:
            identity=identities.get(audio)
        return identity if identity and (not active or server.has_connection(audio)) else None

    sink=DispatchEvidenceSink(local,business_id=1,pbx_id=1,lookup=lookup)

    def admit(audio):
        with lock:
            if audio not in identities or audio in admitted or audio in detached:
                return False
            admitted.add(audio)
            return True

    def disconnect(audio,conn):
        with lock:
            detached.add(audio)
        sink.audio_detached(audio)

    server=AudioSocketServer(host="127.0.0.1",port=9092,admit=admit,
        on_pcm_exact=lambda *args:None,on_hangup_exact=disconnect)

    def listen(client,target):
        try:
            for event in client.read_events():
                if stopped.is_set():
                    return
                if event.get("Event")!="Idle":
                    target.put(event,timeout=1)
        except Exception as exc:
            if not stopped.is_set():
                failures.put(type(exc).__name__)

    def silence():
        while not stopped.wait(.02):
            with lock:
                audios=tuple(admitted-detached)
            for audio in audios:
                conn=server.connection_identity(audio)
                if conn is not None:
                    server.send_pcm_exact(audio,conn,bytes(320))

    def reserve(call):
        sid,audio,bridge=[str(uuid.uuid4()) for _ in range(3)]
        with lock:
            identities[audio]=(sid,call)
        return dict(session_id=sid,audiosocket_uuid=audio,bridge_id=bridge,call_id=call)

    with tempfile.TemporaryDirectory() as directory:
        journal=CommandJournal(directory,base_url="https://ci.example.invalid",business_id=1,pbx_id=1)
        tracker=AmiResponseTracker(journal,timeout=15,on_confirmed=sink.confirmed)
        seen_remote=[]
        seen_local=[]

        def pump():
            if not failures.empty():
                raise AssertionError("AMI reader failed: "+failures.get())
            try:
                event=events.get(timeout=.02)
                sink.observe(event)
                tracker.observe(event)
                if event.get("Event") in ("UserEvent","OriginateResponse","DialBegin","DialEnd","BridgeEnter","BridgeLeave","Hangup"):
                    seen_local.append(event)
            except queue.Empty:
                pass
            while True:
                try:
                    event=received.get_nowait()
                except queue.Empty:
                    break
                if event.get("Event") in ("Newchannel","DTMFEnd","Hangup","OriginateResponse"):
                    seen_remote.append(event)
            tracker.expire()
            sink.flush()

        def until(predicate,description,timeout=15):
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                pump()
                value=predicate()
                if value:
                    return value
            print("DTMF_REHEARSAL_DIAGNOSTIC "+json.dumps({
                "stage":description,"local_events":seen_local[-25:],
                "remote_events":seen_remote[-15:]}),flush=True)
            raise AssertionError(description)

        def packet(kind,audio):
            def get():
                try:
                    raw=peer.recv(2048)
                except BlockingIOError:
                    return None
                assert raw
                value=json.loads(raw)
                assert (value["type"],value["audio_uuid"])==(kind,audio),value
                return value
            return until(get,"evidence packet "+kind)

        def dispatch(cid,action):
            assert journal.claim({"command_id":cid})=="execute"
            ami.begin_capture()
            action()
            actions=ami.end_capture()
            assert tracker.register(cid,actions)
            return actions

        def digit(cmd,cid,expected,remote_uid):
            channel=until(lambda:sink.dtmf_channel(cmd),"verified physical target")
            assert channel==expected and channel.startswith("PJSIP/")
            start=len(seen_remote)
            dispatch(cid,lambda:ami.play_dtmf(channel,cmd["digit"]))
            until(lambda:journal.outcome(cid)==(True,"ami_confirmed"),"DTMF AMI ACK")
            observed=until(lambda:next((e for e in seen_remote[start:]
                if e.get("Event")=="DTMFEnd" and e.get("Direction")=="Received"
                and e.get("Uniqueid")==remote_uid and e.get("Digit")==cmd["digit"]),None),
                "exact digit received by independent SIP PBX")
            assert observed["Channel"].startswith("PJSIP/arc-edge-")
            # Duplicate journal claims must not emit a second AMI action.
            assert journal.claim({"command_id":cid})!="execute"
            return observed["Digit"]

        try:
            ami.connect()
            remote.connect()
            server.start()
            for fn,args in ((listen,(ami,events)),(listen,(remote,received)),(silence,())):
                thread=threading.Thread(target=fn,args=args,daemon=True)
                thread.start()
                workers.append(thread)

            out=reserve(1)
            audio=out["audiosocket_uuid"]
            assert sink.arm_outbound(out)
            start=len(seen_remote)
            dispatch("real-sip-originate",lambda:ami.originate_to_application(
                "Local/900@arc-ci-direct/n","AudioSocket",audio+",127.0.0.1:9092",
                timeout_ms=15000,action_id=audio,
                variables={"HSX_UUID":audio,"__HSX_UUID":audio,"__HSX_SID":out["session_id"]}))
            packet("confirmed",audio)
            assert journal.outcome("real-sip-originate")== (True,"ami_confirmed")
            leg=until(lambda:sink.outbound_dtmf_leg(out["session_id"],audio,1),
                "direct SIP physical bridge")
            remote_leg=until(lambda:next((e for e in seen_remote[start:]
                if e.get("Event")=="Newchannel" and e.get("Channel","").startswith("PJSIP/arc-edge-")),None),
                "independent receiving SIP channel")
            cmd=dict(out,digit="5",dtmf_direction="outbound",source_command_id="real-sip-originate")
            assert sink.dtmf_channel(dict(cmd,channel=leg[1])) is None
            assert sink.dtmf_channel(dict(cmd,source_command_id="wrong")) is None
            out_digit=digit(cmd,"real-sip-dtmf-out",leg[1],remote_leg["Uniqueid"])
            hang=dict(out,type="softphone_edge_hangup",command_id=str(uuid.uuid4()),
                source_command_id="real-sip-originate",hangup_direction="outbound")
            assert sink.claim_hangup(dict(hang,channel=leg[1])) is None
            target=sink.claim_hangup(hang)
            assert target==leg[1]
            assert sink.claim_hangup(dict(hang,command_id=str(uuid.uuid4()))) is None
            dispatch(hang["command_id"],lambda:ami.hangup(target))
            until(lambda:journal.outcome(hang["command_id"])==(True,"ami_confirmed"),"outbound Hangup AMI ACK")
            until(lambda:next((e for e in seen_remote if e.get("Event")=="Hangup"
                and e.get("Uniqueid")==remote_leg["Uniqueid"]),None),"outbound exact remote Hangup")
            until(lambda:sink.dtmf_channel(cmd) is None,"outbound DTMF revocation after hangup")
            until(lambda:not server.has_connection(audio),"outbound audio detached")
            # Drain the exact terminal evidence before starting the next call.
            def terminal():
                try:
                    raw=peer.recv(2048)
                except BlockingIOError:
                    return None
                value=json.loads(raw)
                assert value["audio_uuid"]==audio and value["type"] in ("ended","detached")
                return value
            until(terminal,"outbound terminal evidence")

            incoming=reserve(2)
            audio2=incoming["audiosocket_uuid"]
            start=len(seen_remote)
            remote.originate_to_application("PJSIP/arc-edge","Wait","45",timeout_ms=15000)
            ring=until(lambda:next((e for e in seen_local if e.get("Event")=="UserEvent"
                and e.get("UserEvent")=="HesabixInboundSoftphone"
                and e.get("Channel","").startswith("PJSIP/arc-peer-")),None),"SIP inbound leg")
            answer=dict(incoming,uniqueid=ring["Uniqueid"],channel=ring["Channel"],
                command_id="real-sip-answer")
            intent=sink.claim_inbound(answer)
            assert intent and journal.claim(answer)=="execute"
            ami.begin_capture()
            ami.set_var(answer["channel"],"HSX_UUID",audio2,action_id=audio2)
            ami.redirect(answer["channel"],"s",context="hesabix-softphone-relay",action_id=audio2)
            actions=ami.end_capture()
            assert sink.register_inbound(answer["command_id"],actions,intent)
            assert tracker.register(answer["command_id"],actions)
            packet("confirmed",audio2)
            far=until(lambda:next((e for e in seen_remote[start:]
                if e.get("Event")=="Newchannel" and e.get("Channel","").startswith("PJSIP/arc-edge-")),None),
                "inbound remote SIP channel")
            cmd2=dict(incoming,uniqueid=answer["uniqueid"],channel=answer["channel"],digit="8")
            assert sink.dtmf_channel(dict(cmd2,uniqueid="wrong")) is None
            in_digit=digit(cmd2,"real-sip-dtmf-in",answer["channel"],far["Uniqueid"])
            hang2=dict(incoming,type="softphone_edge_hangup",command_id=str(uuid.uuid4()),
                source_command_id="real-sip-answer",hangup_direction="inbound")
            target2=sink.claim_hangup(hang2)
            assert target2==answer["channel"]
            assert sink.claim_hangup(hang2) is None
            dispatch(hang2["command_id"],lambda:ami.hangup(target2))
            until(lambda:journal.outcome(hang2["command_id"])==(True,"ami_confirmed"),"inbound Hangup AMI ACK")
            until(lambda:next((e for e in seen_remote if e.get("Event")=="Hangup"
                and e.get("Uniqueid")==far["Uniqueid"]),None),"inbound exact remote Hangup")
            until(lambda:sink.dtmf_channel(cmd2) is None,"inbound DTMF revocation after hangup")
            print("ARC_REAL_SIP_DTMF "+json.dumps({"outbound_received_digit":out_digit,
                "inbound_received_digit":in_digit,"independent_pbx":True,
                "duplicate_dispatch_denied":True,"hangup_revokes_target":True,
                "outbound_remote_hangup_observed":True,"inbound_remote_hangup_observed":True,
                "production_pbx_verified":False}),flush=True)
        finally:
            stopped.set()
            ami.close()
            remote.close()
            for thread in workers:
                thread.join(2)
            tracker.disconnect()
            server.stop()
            sink.close()
            peer.close()
            journal.close()


if __name__=="__main__":
    main()
