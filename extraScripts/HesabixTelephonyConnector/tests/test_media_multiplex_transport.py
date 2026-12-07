"""Loopback WSS transport smoke on the Connector's supported Python versions."""
import asyncio
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from media_multiplex import LocalMember, pack_amx2, unpack_amx2
from media_multiplex_transport import MultiplexTransport


@unittest.skipUnless(os.getenv("ARC_CONNECTOR_WSS_CI")=="1","disposable WSS CI only")
class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_verified_wss_roundtrip_disconnect_no_restart(self):
        from websockets.legacy.server import serve
        with tempfile.TemporaryDirectory() as directory:
            cert,key = str(Path(directory)/"cert.pem"),str(Path(directory)/"key.pem")
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                "-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                "-keyout",key,"-out",cert],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            server_ssl=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_ssl.load_cert_chain(cert,key)
            member=LocalMember(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),
                object(),time.monotonic()+20)
            received=asyncio.Queue()
            pcm=b"\x01\x00"*160
            token="a"*43
            observed=[]
            async def handler(ws):
                observed.append(await ws.recv())
                await ws.send(json.dumps({"type":"ready","protocol":"arc-media-multiplex-v3",
                    "sessions":[{"session_id":member.session_id,"bridge_id":member.generation}]}))
                data=await ws.recv()
                observed.append(unpack_amx2(data))
                await ws.send(pack_amx2(member.session_id,member.generation,pcm))
                await ws.send(json.dumps({"type":"session.revoked","session_id":member.session_id,
                    "bridge_id":member.generation}))
                await ws.wait_closed()

            async with serve(handler,"127.0.0.1",0,ssl=server_ssl,compression=None) as server:
                url="wss://127.0.0.1:"+str(server.sockets[0].getsockname()[1])+"/media/multiplex"
                transport=MultiplexTransport(url,ca_file=cert,members=[member],
                    is_audio_current=lambda m:m is member,
                    on_pcm=lambda m,p:received.put_nowait((m,p)))
                worker=asyncio.create_task(transport.run(token))
                try:
                    for _ in range(300):
                        if transport.ready:
                            break
                        if worker.done():
                            await worker
                        await asyncio.sleep(0.01)
                    self.assertTrue(transport.ready)
                    self.assertFalse(transport.offer_pcm(member,object(),pcm))
                    self.assertTrue(transport.offer_pcm(member,member.audio_connection,pcm))
                    self.assertEqual(await asyncio.wait_for(received.get(),3),(member,pcm))
                    await asyncio.wait_for(worker,5)
                    self.assertFalse(transport.ready)
                    self.assertFalse(transport.offer_pcm(member,member.audio_connection,pcm))
                    with self.assertRaises(RuntimeError):
                        await transport.run(token)
                    self.assertEqual(observed,[token,(member.session_id,member.generation,pcm)])
                finally:
                    if not worker.done():
                        transport.stop()
                    await asyncio.gather(worker,return_exceptions=True)
