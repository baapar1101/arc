"""Certificate-verified Nginx ingress test; synthetic HTTPS/WSS upstream only."""
import asyncio
import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

import httpx
import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import Route,WebSocketRoute
from websockets.asyncio.client import connect

from app.services.telephony.gateway_browser_origin import EdgeBrowserOrigin
from app.services.telephony.gateway_private_app import PrivateTLS

ROOT=Path(__file__).resolve().parents[2]
BASE="/api/v1/telephony/business/201/softphone"
ORIGIN="https://ui.example.invalid"
spec=importlib.util.spec_from_file_location("arc_ingress",ROOT/"docker/media-edge/render_ingress.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_render_rejects_unsafe_config():
    args=dict(business=201,hostname="localhost",bind="127.0.0.1",
              port=9443,upstream_port=8443,tls_dir="/tmp/arc",state_dir="/tmp/arc")
    for patch in ({"business":0},{"hostname":"localhost; include /tmp/x"},
                  {"bind":"0.0.0.0"},{"port":8443},{"tls_dir":"/tmp/a;"}):
        with pytest.raises(ValueError):
            module.render(**{**args,**patch})


@pytest.mark.skipif(os.environ.get("ARC_INGRESS_CI")!="1",reason="requires local Nginx")
def test_real_nginx_tls_and_wss():
    import ssl
    import shutil
    from threading import Thread
    with tempfile.TemporaryDirectory(prefix="arc-ingress-") as tmp:
        work=Path(tmp)
        def cmd(*args):
            subprocess.run(args,cwd=work,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cmd("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
            "-subj","/CN=ARC synthetic CI","-keyout","ca.key","-out","edge-ca.crt")
        for name,sans in (("edge","DNS:arc-edge.internal,IP:127.0.0.1"),("public","DNS:localhost")):
            cmd("openssl","req","-newkey","rsa:2048","-nodes","-subj","/CN="+name,
                "-keyout",name+".key","-out",name+".csr")
            (work/"ext").write_text("subjectAltName="+sans+"\nextendedKeyUsage=serverAuth\n")
            cmd("openssl","x509","-req","-in",name+".csr","-CA","edge-ca.crt","-CAkey","ca.key",
                "-CAcreateserial","-days","1","-extfile","ext","-out",name+".crt")
        for name in ("body","proxy"):
            (work/name).mkdir()
        seen=[]
        async def rest(request):
            seen.append(request.url.path)
            if request.url.path.endswith("/calls"):
                return RedirectResponse("https://other.invalid",status_code=307)
            return JSONResponse({"authorization":request.headers.get("authorization")=="ApiKey fixture",
                "forwarded":request.headers.get("x-forwarded-for"),"cookie":request.headers.get("cookie")})
        async def ws(socket):
            seen.append(socket.url.path)
            await socket.accept()
            value=await socket.receive_text()
            await socket.send_text(value)
            await socket.close()
        app=Starlette(routes=[Route(BASE+"/sessions",rest,methods=["POST"]),
            Route(BASE+"/calls",rest,methods=["POST"]),WebSocketRoute("/ws/telephony/softphone",ws),
            Route("/healthz",rest)])
        listener=socket.socket()
        listener.bind(("127.0.0.1",0))
        listener.listen(16)
        upstream=listener.getsockname()[1]
        probe=socket.socket()
        probe.bind(("127.0.0.1",0))
        public=probe.getsockname()[1]
        probe.close()
        server=uvicorn.Server(uvicorn.Config(PrivateTLS(EdgeBrowserOrigin(app,business_id=201,
            browser_origin=ORIGIN)),host="127.0.0.1",port=upstream,ssl_certfile=str(work/"edge.crt"),
            ssl_keyfile=str(work/"edge.key"),proxy_headers=False,log_level="error"))
        thread=Thread(target=server.run,kwargs={"sockets":[listener]},daemon=True)
        thread.start()
        nginx=None
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            assert server.started
            config=work/"nginx.conf"
            config.write_text(module.render(business=201,hostname="localhost",bind="127.0.0.1",
                port=public,upstream_port=upstream,tls_dir=work,state_dir=work))
            executable=shutil.which("nginx")
            assert executable
            cmd(executable,"-t","-p",str(work),"-c",str(config))
            nginx=subprocess.Popen([executable,"-p",str(work),"-c",str(config),"-g","daemon off;"],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            context=ssl.create_default_context(cafile=str(work/"edge-ca.crt"))
            url=f"https://localhost:{public}"
            with httpx.Client(base_url=url,verify=context,trust_env=False,timeout=3) as client:
                for _ in range(100):
                    try:
                        if client.get("/healthz").status_code==404: break
                    except httpx.ConnectError: time.sleep(.05)
                else: pytest.fail("Ingress did not start")
                for path in ("/media/multiplex","/ws/telephony/connector/media","/healthz",
                    BASE.replace("/201/","/202/")+"/sessions",BASE+"/sessions/",BASE+"/%73essions"):
                    assert client.post(path).status_code==404,path
                assert not seen
                headers={"Origin":ORIGIN,"Access-Control-Request-Method":"POST",
                         "Access-Control-Request-Headers":"authorization,content-type"}
                response=client.options(BASE+"/sessions",headers=headers)
                assert response.status_code==204,response.text
                assert response.headers["access-control-allow-origin"]==ORIGIN
                assert client.post(BASE+"/sessions",headers={"Origin":"https://other.invalid"}).status_code==403
                assert not seen
                response=client.post(BASE+"/sessions",headers={"Origin":ORIGIN,"Authorization":"ApiKey fixture",
                    "X-Forwarded-For":"192.0.2.1","Cookie":"secret=fixture"},json={})
                assert response.status_code==200,response.text
                assert response.json()=={"authorization":True,"forwarded":None,"cookie":None}
                response=client.post(BASE+"/calls")
                assert response.status_code==403 and "location" not in response.headers
                assert client.get("/ws/telephony/softphone").status_code==400
                async def websocket():
                    async with connect(f"wss://localhost:{public}/ws/telephony/softphone",
                        ssl=context,origin=ORIGIN,open_timeout=5) as connection:
                        await connection.send("fixture")
                        assert await connection.recv()=="fixture"
                    with pytest.raises(Exception):
                        async with connect(f"wss://localhost:{public}/ws/telephony/connector/media",
                            ssl=context,origin=ORIGIN,open_timeout=5): pass
                asyncio.run(websocket())
            print("ARC_INGRESS_CI verified TLS, route isolation, CORS, WSS and no redirect")
        finally:
            if nginx:
                nginx.terminate()
                nginx.wait(timeout=5)
            server.should_exit=True
            thread.join(timeout=5)
            listener.close()
