"""Real Asterisk AMI/AudioSocket loopback; invoked only in isolated CI.

No SIP trunk, credentials from production, external endpoints or main polling
loop. Use the actual Connector AMI client, durable journal, response tracker,
physical AudioSocket server and dispatcher evidence sink.
"""
import json
import queue
import socket
import struct
import sys
import tempfile
import threading
import time
import uuid

sys.path.insert(0, "/arc/app")
from main import AmiClient
from ami_response_tracker import AmiResponseTracker
from ami_dispatch_evidence import DispatchEvidenceSink
from command_journal import CommandJournal
from media_audiosocket import AudioSocketServer


def wait_for(predicate, timeout=10):
    deadline = time.monotonic()+timeout
    while time.monotonic()<deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError("Expected real PBX transition not observed")


def main():
    identities = {}
    frames = {}
    detached = set()
    admitted_once = set()
    lock = threading.Lock()
    private, peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    peer.settimeout(10)
    ami = AmiClient("127.0.0.1",5038,"arc-ci","arc-loopback-disposable")
    def connect():
        try:
            ami.connect()
            return True
        except (OSError,RuntimeError):
            ami.close()
            return False
    def lookup(audio,active):
        with lock:
            identity = identities.get(audio)
        return identity if identity and (not active or audio_server.has_connection(audio)) else None
    sink = DispatchEvidenceSink(private,business_id=1,pbx_id=1,lookup=lookup)
    def admitted(audio):
        with lock:
            if audio not in identities or audio in detached or audio in admitted_once:
                return False
            admitted_once.add(audio)
            return True
    def receive(audio,conn,pcm):
        with lock:
            q = frames.get(audio)
        if q is not None:
            try:
                q.put_nowait(pcm)
            except queue.Full:
                pass
    def disconnected(audio,conn):
        with lock:
            detached.add(audio)
        sink.audio_detached(audio)
    audio_server = AudioSocketServer(host="127.0.0.1",port=9092,admit=admitted,
        on_pcm_exact=receive,on_hangup_exact=disconnected)
    events = queue.Queue(maxsize=2048)
    stopped = threading.Event()
    failures = queue.Queue()
    reader = keepalive = None
    def feed_silence():
        # Real Local/Echo has no spontaneous voice frames. Asterisk's
        # AudioSocket idle timeout would otherwise end the first call while
        # the harness establishes the second one. This is test-only PCM,
        # never production authorization or a recovery action.
        while not stopped.wait(.1):
            with lock:
                audios = tuple(admitted_once-detached)
            for audio in audios:
                conn = audio_server.connection_identity(audio)
                if conn is not None:
                    audio_server.send_pcm_exact(audio,conn,bytes(320))
    with tempfile.TemporaryDirectory() as directory:
        journal = CommandJournal(directory,base_url="https://ci.example.invalid",business_id=1,pbx_id=1)
        tracker = AmiResponseTracker(journal,timeout=15,on_confirmed=sink.confirmed)
        # Process tracker and sink on the calling thread; the reader only
        # queues received AMI messages. No cross-thread SQLite access.
        def listen():
            try:
                for event in ami.read_events():
                    if stopped.is_set():
                        return
                    if event.get("Event")!="Idle":
                        events.put(event,timeout=1)
            except Exception as exc:
                failures.put(type(exc).__name__)
        def pump():
            if not failures.empty():
                raise AssertionError("AMI reader failure")
            try:
                event = events.get(timeout=.05)
            except queue.Empty:
                event = {}
            if event:
                sink.observe(event)
                tracker.observe(event)
            tracker.expire()
            sink.flush()
            return event
        def until(predicate, timeout=15):
            end = time.monotonic()+timeout
            while time.monotonic()<end:
                event = pump()
                result = predicate(event)
                if result:
                    return result
            raise AssertionError("AMI evidence deadline exceeded")
        def packet(kind,audio,timeout=15):
            end = time.monotonic()+timeout
            peer.setblocking(False)
            try:
                while time.monotonic()<end:
                    pump()
                    try:
                        raw = peer.recv(2048)
                    except BlockingIOError:
                        continue
                    assert raw, "Private evidence stream closed"
                    data = json.loads(raw)
                    assert data["type"]==kind and data["audio_uuid"]==audio, data["type"]
                    return data
                raise AssertionError("Evidence packet not received")
            finally:
                peer.settimeout(10)
        def reserve(call):
            sid,audio = str(uuid.uuid4()),str(uuid.uuid4())
            with lock:
                identities[audio]=(sid,call)
                frames[audio]=queue.Queue(maxsize=128)
            return sid,audio
        def echo(audio,seed):
            conn = wait_for(lambda:audio_server.connection_identity(audio))
            # Synthetic 20ms slin samples. Drain pre-existing silence and
            # verify the real Echo application returns the exact pattern.
            pcm=struct.pack("<160h",*([seed,-seed]*80))
            q=frames[audio]
            for _ in range(128):
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
            end=time.monotonic()+5
            while time.monotonic()<end:
                assert audio_server.send_pcm_exact(audio,conn,pcm)
                try:
                    returned=q.get(timeout=.1)
                except queue.Empty:
                    continue
                if returned==pcm:
                    return
            raise AssertionError("Real Asterisk Echo PCM not returned")
        try:
            wait_for(connect,25)
            audio_server.start()
            keepalive=threading.Thread(target=feed_silence,daemon=True)
            keepalive.start()
            reader=threading.Thread(target=listen,daemon=True)
            reader.start()
            # Real outbound Originate -> AudioSocket <-> Local Echo.
            sid1,audio1=reserve(1)
            assert journal.claim({"command_id":"real-outbound"})=="execute"
            ami.begin_capture()
            ami.originate_to_application("Local/100@arc-ci-echo/n","AudioSocket",
                audio1+",127.0.0.1:9092",timeout_ms=10000,action_id=audio1)
            actions=ami.end_capture()
            assert tracker.register("real-outbound",actions)
            first=packet("confirmed",audio1)
            assert first["session_id"]==sid1 and first["call_id"]==1
            assert journal.outcome("real-outbound")== (True,"ami_confirmed")
            echo(audio1,1200)
            # Second real Local call rings through UserEvent, then the actual
            # sample relay context is entered using Setvar + Redirect.
            sid2,audio2=reserve(2)
            ami.originate_to_application("Local/500@arc-ci-inbound/n","Echo","",
                timeout_ms=10000)
            ring=until(lambda e:e if e.get("Event")=="UserEvent"
                and e.get("UserEvent")=="HesabixInboundSoftphone" else None)
            cmd=dict(command_id="real-inbound",session_id=sid2,audiosocket_uuid=audio2,
                call_id=2,uniqueid=ring["Uniqueid"],channel=ring["Channel"])
            intent=sink.claim_inbound(cmd)
            assert intent
            assert journal.claim(cmd)=="execute"
            ami.begin_capture()
            ami.set_var(cmd["channel"],"HSX_UUID",audio2,action_id=audio2)
            ami.redirect(cmd["channel"],"s",context="hesabix-softphone-relay",action_id=audio2)
            actions=ami.end_capture()
            assert sink.register_inbound(cmd["command_id"],actions,intent)
            assert tracker.register(cmd["command_id"],actions)
            second=packet("confirmed",audio2)
            assert second["unique_id"]==ring["Uniqueid"] and second["session_id"]==sid2
            assert journal.outcome(cmd["command_id"])==(True,"ami_confirmed")
            echo(audio2,1700)
            echo(audio1,1200)
            # Terminate the exact server-side socket, not the whole PBX.
            conn=audio_server.connection_identity(audio1)
            assert audio_server.shutdown_exact(audio1,conn)
            # Do not pump AMI during this assertion: the physical callback
            # must deliver revocation independently, even if Hangup is queued.
            ended=json.loads(peer.recv(2048))
            assert ended==dict(first,type="detached")
            wait_for(lambda:not audio_server.has_connection(audio1))
            # The second actual call must still carry its own audio.
            echo(audio2,1700)
            # Same UUID is rejected by the admission tombstone.
            with socket.create_connection(("127.0.0.1",9092),timeout=2) as retry:
                retry.sendall(b"\x01\x00\x10"+uuid.UUID(audio1).bytes)
                assert retry.recv(1)==b""
            assert not audio_server.has_connection(audio1)
            assert audio_server.shutdown_exact(audio2,audio_server.connection_identity(audio2))
            assert json.loads(peer.recv(2048))==dict(second,type="detached")
            print("ARC_REAL_ASTERISK "+json.dumps({
                "outbound_ami_confirmed":True,"inbound_redirect_confirmed":True,
                "real_echo_pcm":True,"two_concurrent_local_calls":True,
                "selective_physical_detach":True,"old_uuid_rejected":True,
                "production_pbx_verified":False}),flush=True)
        finally:
            stopped.set()
            if keepalive:
                keepalive.join(2)
            ami.close()
            if reader:
                reader.join(2)
            tracker.disconnect()
            audio_server.stop()
            sink.close()
            peer.close()
            journal.close()


if __name__=="__main__":
    main()
