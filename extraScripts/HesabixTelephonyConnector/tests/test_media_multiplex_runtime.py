"""Disposable trusted-launcher orchestration and real TCP/WSS integration."""
import asyncio
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from media_multiplex import pack_amx2, unpack_amx2
from media_multiplex_runtime import parse_plan, run_bundle, AdmissionWindow, Grant


def make_plan(ca, port, ws_port):
    return {
        "url": "wss://127.0.0.1:%d/media/multiplex" % ws_port,
        "ca_file": ca, "audio_port": port, "bundle_token": "a" * 43,
        "members": [{"session_id": str(uuid.uuid4()), "generation": str(uuid.uuid4()),
                     "audio_uuid": str(uuid.uuid4()), "ttl_seconds": 20}
                    for _ in range(2)]
    }


def parse(data):
    return parse_plan(json.dumps(data).encode("utf-8"))


def frame(kind, payload):
    return bytes([kind]) + struct.pack(">H", len(payload)) + payload


class PlanTests(unittest.TestCase):
    def test_discovery_plan_is_explicit_and_has_no_manual_grants(self):
        with tempfile.NamedTemporaryFile() as ca:
            data = make_plan(ca.name,12345,12346)
            data.update(members=None,bundle_token=None,discovery={"business_id":1,"pbx_id":2})
            plan = parse(data)
            self.assertEqual(plan.discovery_scope,(1,2))
            self.assertEqual(plan.members,())
            data["discovery"]["pbx_id"] = True
            with self.assertRaises(ValueError):
                parse(data)

    def test_dynamic_admission_is_single_use_and_expires(self):
        from unittest.mock import patch
        now = time.monotonic()
        grant = Grant(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),now+10)
        window = AdmissionWindow(())
        self.assertFalse(window.admit(grant.audio_uuid))
        self.assertTrue(window.allow(grant,now+2))
        self.assertTrue(window.admit(grant.audio_uuid))
        self.assertFalse(window.admit(grant.audio_uuid))
        self.assertFalse(window.allow(grant,now+3))
        second = Grant(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),now+10)
        self.assertTrue(window.allow(second,now+2))
        with patch("media_multiplex_runtime.time.monotonic",return_value=now+3):
            self.assertFalse(window.admit(second.audio_uuid))
        self.assertFalse(window.allow(second,now+5))

    def test_auto_ticket_plan(self):
        with tempfile.NamedTemporaryFile() as ca:
            data = make_plan(ca.name, 12345, 12346)
            data["bundle_token"] = None
            self.assertIsNone(parse(data).bundle_token)

    def test_strict_private_grants(self):
        with tempfile.NamedTemporaryFile() as ca:
            data = make_plan(ca.name, 12345, 12346)
            plan = parse(data)
            self.assertNotIn(data["bundle_token"], repr(plan))
            self.assertEqual(len(plan.members), 2)
            self.assertLessEqual(plan.members[0].expires_at - time.monotonic(), 20)
            data["members"][1]["audio_uuid"] = data["members"][0]["audio_uuid"]
            with self.assertRaises(ValueError):
                parse(data)
            data["members"].pop()
            data["url"] = "wss://example.org:443/media/multiplex"
            with self.assertRaises(ValueError):
                parse(data)
        with self.assertRaises(ValueError):
            parse_plan(b"x" * 8193)


@unittest.skipUnless(os.getenv("ARC_CONNECTOR_WSS_CI") == "1", "disposable WSS CI only")
class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_real_audio_peers_and_disconnect(self):
        from websockets.legacy.server import serve
        with tempfile.TemporaryDirectory() as directory:
            cert, key = str(Path(directory)/"cert.pem"), str(Path(directory)/"key.pem")
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
                "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert, key)
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            received = asyncio.Queue()
            connected = asyncio.Event()
            observed = []
            async def handler(ws):
                observed.append(await ws.recv())
                await ws.send(json.dumps({"type": "ready", "protocol": "arc-media-multiplex-v3",
                    "sessions": [{"session_id": g.session_id, "bridge_id": g.generation}
                                 for g in plan.members]}))
                connected.set()
                try:
                    async for message in ws:
                        await received.put(unpack_amx2(message))
                        await ws.send(message)
                except Exception:
                    pass

            async with serve(handler, "127.0.0.1", 0, ssl=ctx, compression=None) as server:
                plan = parse(make_plan(cert, port, server.sockets[0].getsockname()[1]))
                listener_ready = asyncio.Event()
                from dataclasses import replace
                auto_plan = replace(plan, bundle_token=None)
                issued = []
                async def acquire(p):
                    self.assertIs(p, auto_plan)
                    issued.append(True)
                    return plan.bundle_token
                task = asyncio.create_task(run_bundle(auto_plan, listener_ready=listener_ready,
                                                      acquire_ticket=acquire))
                peers = []
                try:
                    await asyncio.wait_for(listener_ready.wait(), 3)
                    for member in plan.members:
                        reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 2)
                        peers.append((reader, writer))
                        writer.write(frame(1, uuid.UUID(member.audio_uuid).bytes))
                        await writer.drain()
                    await asyncio.wait_for(connected.wait(), 3)
                    # The server's ready frame must be processed on the owner loop.
                    # Repeated synthetic media is safe; controls/tickets are never retried.
                    for i, (reader, writer) in enumerate(peers):
                        pcm = bytes([i+1, 0]) * 160
                        async def send_until_echo():
                            while True:
                                writer.write(frame(16, pcm))
                                await writer.drain()
                                await asyncio.sleep(0.03)
                        sender = asyncio.create_task(send_until_echo())
                        try:
                            self.assertEqual(await asyncio.wait_for(reader.readexactly(3+len(pcm)), 3),
                                             frame(16, pcm))
                        finally:
                            sender.cancel()
                            await asyncio.gather(sender, return_exceptions=True)
                        expected = (plan.members[i].session_id, plan.members[i].generation, pcm)
                        while True:
                            item = await asyncio.wait_for(received.get(), 3)
                            if item == expected:
                                break
                    peers[0][1].close()
                    await peers[0][1].wait_closed()
                    self.assertFalse(await asyncio.wait_for(task, 5))
                    self.assertEqual(observed, [plan.bundle_token])
                    self.assertEqual(issued, [True])
                finally:
                    for _, writer in peers:
                        writer.close()
                        await writer.wait_closed()
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
