"""Opt-in command-owned AudioSocket + single Multiplex transport runtime.

One physical listener, no legacy PCM forwarding. A journaled command may
reserve a provisional socket; this is never a media authorization. Only a
fresh discovery grant and consumed tunnel ticket enable PCM. Single lifetime
generation, no reconnect or retry of a spent admission.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
import json
import threading
import time

try:
    from .media_multiplex import canonical
    from .media_multiplex_audio import AudioSocketMultiplexBridge
    from .media_multiplex_runtime import parse_plan,resolve_discovery,run_bundle
    from .media_multiplex_issuer import acquire_ticket,discover_members,acquire_update
except ImportError:
    from media_multiplex import canonical
    from media_multiplex_audio import AudioSocketMultiplexBridge
    from media_multiplex_runtime import parse_plan,resolve_discovery,run_bundle
    from media_multiplex_issuer import acquire_ticket,discover_members,acquire_update


class CommandAdmission:
    """Four lifetime command identities, provisional until discovery claims."""
    def __init__(self, *, recycle=False):
        if type(recycle) is not bool:
            raise ValueError("Invalid admission policy")
        self._recycle = recycle
        self._lock = threading.Lock()
        self._records = {}
        self._closed = False

    def reserve(self,sid,audio):
        try:
            canonical(sid)
            canonical(audio)
        except (ValueError,TypeError,AttributeError):
            return False
        with self._lock:
            old = self._records.get(audio)
            if self._closed:
                return False
            if old is not None:
                return old[0]==sid and not old[4] and (old[3] or time.monotonic()<old[1])
            limit = 64 if self._recycle else 4
            if (len(self._records)>=limit
                    or sum(not r[4] for r in self._records.values())>=4
                    or any(r[0]==sid and (not self._recycle or not r[4]) for r in self._records.values())):
                return False
            # session, deadline, admitted, discovered, retired
            self._records[audio] = [sid,time.monotonic()+60,False,False,False]
            return True

    @property
    def exhausted(self):
        with self._lock:
            return self._recycle and len(self._records)>=64

    def exhausted_and_retired(self):
        with self._lock:
            return self._recycle and len(self._records)>=64 and all(r[4] for r in self._records.values())

    def admit(self,audio):
        with self._lock:
            r = self._records.get(audio)
            if self._closed or not r or r[2] or r[4] or time.monotonic()>=r[1]:
                return False
            r[2] = True
            return True

    def allow(self,grant,deadline):
        with self._lock:
            r = self._records.get(grant.audio_uuid)
            now = time.monotonic()
            if (self._closed or not r or r[0]!=grant.session_id or not r[2]
                    or r[3] or r[4] or now>=r[1] or now>=deadline
                    or now>=grant.expires_at):
                return False
            r[3] = True
            return True

    def seen(self):
        with self._lock:
            return tuple(audio for audio,r in self._records.items() if r[3])

    def discard(self,audio):
        # Discovery claim remains spent, even if the add ticket is rejected.
        with self._lock:
            r = self._records.get(audio)
            if r is not None and not r[3]:
                r[4] = True

    def retire(self,audio):
        with self._lock:
            if audio in self._records:
                self._records[audio][4] = True

    def expired(self):
        with self._lock:
            now = time.monotonic()
            for r in self._records.values():
                if not r[3] and now>=r[1]:
                    r[4] = True
            return tuple(audio for audio,r in self._records.items() if r[4])

    def close(self):
        with self._lock:
            self._closed = True


class UnifiedAudioRuntime:
    def __init__(self,*,url,ca_file,port,business_id,pbx_id,on_connect,on_hangup,
                 discover=discover_members,issue=acquire_ticket,update=acquire_update,
                 allow_turnover=False):
        self.plan = parse_plan(json.dumps({
            "url":url,"ca_file":ca_file,"audio_port":port,"members":None,
            "bundle_token":None,"discovery":{"business_id":business_id,"pbx_id":pbx_id}
        }).encode("ascii"))
        if type(allow_turnover) is not bool:
            raise ValueError("Invalid turnover policy")
        self._allow_turnover = allow_turnover
        self._generations = 0
        self.admission = CommandAdmission(recycle=allow_turnover)
        self._on_connect,self._on_hangup = on_connect,on_hangup
        self._discover,self._issue,self._update = discover,issue,update
        self._stop = threading.Event()
        self._started = threading.Event()
        self._failed = threading.Event()
        self._capacity_drained = threading.Event()
        self._thread = None
        self._loop = None
        self._task = None
        self._bridge = None

    @property
    def failed(self):
        return self._failed.is_set()

    @property
    def capacity_drained(self):
        return self._capacity_drained.is_set()

    def reserve(self,sid,audio):
        return not self._stop.is_set() and not self.failed and self.admission.reserve(sid,audio)

    def has_connection(self,audio):
        bridge = self._bridge
        return bool(bridge and bridge.server.connection_identity(audio) is not None)

    def send_pcm(self,audio,pcm):
        # The command/control tunnel is never a second media path.
        return False

    def hangup(self,audio):
        self.admission.retire(audio)
        bridge = self._bridge
        if bridge is not None:
            conn = bridge.server.connection_identity(audio)
            if conn is not None:
                bridge.server.shutdown_exact(audio,conn)

    def start(self):
        if self._thread is not None:
            raise RuntimeError("Unified audio cannot restart")
        self._thread = threading.Thread(target=self._thread_main,name="arc-unified-audio",daemon=True)
        self._thread.start()
        if not self._started.wait(5) or self.failed:
            self.stop()
            raise RuntimeError("Unified audio listener unavailable")

    def stop(self):
        self._stop.set()
        self.admission.close()
        loop,task = self._loop,self._task
        if loop is not None and task is not None:
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(8)
            if self._thread.is_alive():
                self._failed.set()

    def _thread_main(self):
        try:
            asyncio.run(self._run())
        except asyncio.CancelledError:
            if not self._stop.is_set():
                self._failed.set()
        except Exception:
            self._failed.set()
        finally:
            self.admission.close()
            if not self._stop.is_set():
                self._failed.set()
            self._started.set()

    def _connected(self,audio,conn):
        if not self._stop.is_set():
            self._on_connect(audio)

    def _disconnected(self,audio,conn):
        self.admission.retire(audio)
        if not self._stop.is_set():
            self._on_hangup(audio)

    async def _sweep(self,bridge):
        while True:
            for audio in self.admission.expired():
                conn = bridge.server.connection_identity(audio)
                if conn is not None:
                    bridge.server.shutdown_exact(audio,conn)
            await asyncio.sleep(0.05)

    async def _run(self):
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.current_task()
        bridge = AudioSocketMultiplexBridge(admit=self.admission.admit,port=self.plan.audio_port,
            on_connect=self._connected,on_hangup=self._disconnected)
        self._bridge = bridge
        sweep = None
        try:
            if self._stop.is_set():
                return
            bridge.server.start()
            sweep = asyncio.create_task(self._sweep(bridge))
            self._started.set()
            # Until a real authenticated discovery matches a locally admitted
            # UUID, the socket is control-only: bridge.offer_pcm drops frames.
            while not self._stop.is_set():
                # At the lifetime cap, drain the current generation first.
                # Retired provisional admissions can no longer open sockets.
                if (self._allow_turnover and self.admission.exhausted_and_retired()
                        and all(bridge.server.connection_identity(audio) is None
                                for audio in self.admission.expired())):
                    self._capacity_drained.set()
                    return
                try:
                    resolved = await resolve_discovery(self.plan,self._discover)
                except Exception:
                    await asyncio.sleep(1)
                    continue
                grants = tuple(g for g in resolved.members
                    if bridge.server.connection_identity(g.audio_uuid) is not None
                    and self.admission.allow(g,g.expires_at))
                if not grants:
                    await asyncio.sleep(1)
                    continue
                drained = await run_bundle(replace(resolved,members=grants),
                    acquire_ticket=self._issue,independent=True,acquire_update=self._update,
                    discovery_plan=self.plan,discover=self._discover,
                    existing_bridge=bridge,existing_admission=self.admission,
                    allow_turnover=self._allow_turnover)
                if not self._allow_turnover or drained is not True:
                    return
                self._generations += 1
                # Fresh discovery and fresh ticket only. No reconnect of
                # the ended generation; provisional, unclaimed calls remain.
                await asyncio.sleep(.25)
        finally:
            if sweep is not None:
                sweep.cancel()
                await asyncio.gather(sweep,return_exceptions=True)
            bridge.close()
            await asyncio.get_running_loop().run_in_executor(None,bridge.server.stop)
