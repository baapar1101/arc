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
@pytest.mark.parametrize("browser",[False,True],ids=["native","chromium"])
def test_real_nginx_tls_and_wss(browser):
    if browser and os.environ.get("ARC_BROWSER_CI")!="1":
        pytest.skip("requires Chromium and isolated NSS trust database")
    import ssl
    import shutil
    from threading import Thread
    with tempfile.TemporaryDirectory(prefix="arc-ingress-") as tmp:
        work=Path(tmp)
        def cmd(*args):
            subprocess.run(args,cwd=work,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cmd("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
            "-subj","/CN=ARC synthetic CI","-keyout","ca.key","-out","edge-ca.crt")
        for name,sans in (("edge","DNS:arc-edge.internal,IP:127.0.0.1"),("public","DNS:localhost,IP:127.0.0.1")):
            cmd("openssl","req","-newkey","rsa:2048","-nodes","-subj","/CN="+name,
                "-keyout",name+".key","-out",name+".csr")
            (work/"ext").write_text("subjectAltName="+sans+"\nextendedKeyUsage=serverAuth\n")
            cmd("openssl","x509","-req","-in",name+".csr","-CA","edge-ca.crt","-CAkey","ca.key",
                "-CAcreateserial","-days","1","-extfile","ext","-out",name+".crt")
        for name in ("body","proxy"):
            (work/name).mkdir()
        seen=[]
        ui_seen=[]
        dart_sid="22222222-2222-4222-8222-222222222222"
        dart_state={"created":False,"ended":False}
        fixture_js=Path(os.environ.get("ARC_BROWSER_DART_JS","/nonexistent"))
        if browser and not fixture_js.is_file():
            pytest.fail("Compiled Dart transport fixture required")
        async def rest(request):
            seen.append(request.url.path)
            if request.url.path.endswith("/calls"):
                return RedirectResponse("https://other.invalid",status_code=307)
            def envelope(data):
                return JSONResponse({"success":True,"data":data})
            if request.url.path.endswith("/edge-status"):
                assert request.headers.get("authorization")=="ApiKey fixture"
                sid=request.query_params.get("session_id")
                assert sid is None or sid==dart_sid and dart_state["created"]
                return envelope({"protocol":"arc-edge-control-v1","business_id":201,
                    "pbx_id":101,"node_id":"fixture-node","runtime_ready":True,
                    "connector_authenticated":True,"mutating_control_enabled":True,
                    "session_id":sid,"ws_client_connected":False})
            if request.url.path.endswith("/sessions") and request.method=="POST":
                try:
                    body=await request.json()
                except Exception:
                    body={}
                if body.get("client_info",{}).get("engine")=="dart-fixture":
                    assert not dart_state["created"]
                    assert request.headers.get("authorization")=="ApiKey fixture"
                    dart_state["created"]=True
                    return envelope({"session":{"session_id":dart_sid,"business_id":201,
                        "pbx_id":101,"mode":"relay","state":"creating","media_edge_node":"fixture-node"},
                        "media_ticket":"fixture-only-ticket","ws_path":"/ws/telephony/softphone",
                        "media_profile":"pcm_ws_v1"})
            if request.url.path.endswith("/"+dart_sid+"/heartbeat"):
                assert dart_state["created"] and not dart_state["ended"]
                return envelope({"session_id":dart_sid,"business_id":201,"pbx_id":101,
                    "media_edge_node":"fixture-node","state":"registered"})
            if request.method=="DELETE" and request.url.path.endswith("/"+dart_sid):
                assert dart_state["created"] and not dart_state["ended"]
                dart_state["ended"]=True
                return envelope({"session_id":dart_sid,"state":"ended"})
            return JSONResponse({"authorization":request.headers.get("authorization")=="ApiKey fixture",
                "forwarded":request.headers.get("x-forwarded-for"),"cookie":request.headers.get("cookie")})
        async def ws(socket):
            seen.append(socket.url.path)
            await socket.accept()
            value=await socket.receive_text()
            await socket.send_text(value)
            await socket.close()
        app=Starlette(routes=[Route(BASE+"/edge-status",rest,methods=["GET"]),
            Route(BASE+"/sessions",rest,methods=["POST"]),
            Route(BASE+"/sessions/"+dart_sid+"/heartbeat",rest,methods=["POST"]),
            Route(BASE+"/sessions/"+dart_sid,rest,methods=["DELETE"]),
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
        ui_listener=socket.socket()
        ui_listener.bind(("127.0.0.1",0))
        ui_listener.listen(16)
        ui_port=ui_listener.getsockname()[1]
        origin=f"https://localhost:{ui_port}" if browser else ORIGIN
        from starlette.responses import HTMLResponse,FileResponse
        async def ui(request):
            path=request.url.path
            ui_seen.append(path)
            if path=="/fixture.js":
                return FileResponse(fixture_js,media_type="application/javascript")
            if path=="/fixture-cookie":
                return JSONResponse({"cookie":request.headers.get("cookie") is not None})
            if path=="/redirect":
                return RedirectResponse("/redirect-target",status_code=307)
            if path=="/redirect-target":
                return JSONResponse({"unexpected":True})
            response=HTMLResponse("<!doctype html><title>ARC synthetic browser fixture</title><body></body>")
            response.set_cookie("fixture_cookie","synthetic",secure=True)
            return response
        ui_server=uvicorn.Server(uvicorn.Config(Starlette(routes=[
            Route("/",ui),Route("/fixture.js",ui),Route("/fixture-cookie",ui),
            Route("/redirect",ui,methods=["POST"]),Route("/redirect-target",ui,methods=["POST"])]),
            host="127.0.0.1",port=ui_port,ssl_certfile=str(work/"public.crt"),
            ssl_keyfile=str(work/"public.key"),proxy_headers=False,log_level="error"))
        ui_thread=Thread(target=ui_server.run,kwargs={"sockets":[ui_listener]},daemon=True)
        if browser: ui_thread.start()
        server=uvicorn.Server(uvicorn.Config(PrivateTLS(EdgeBrowserOrigin(app,business_id=201,
            browser_origin=origin)),host="127.0.0.1",port=upstream,ssl_certfile=str(work/"edge.crt"),
            ssl_keyfile=str(work/"edge.key"),proxy_headers=False,log_level="error"))
        thread=Thread(target=server.run,kwargs={"sockets":[listener]},daemon=True)
        thread.start()
        nginx=None
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            assert server.started
            if browser:
                for _ in range(100):
                    if ui_server.started: break
                    time.sleep(.05)
                assert ui_server.started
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
                headers={"Origin":origin,"Access-Control-Request-Method":"POST",
                         "Access-Control-Request-Headers":"authorization,content-type"}
                response=client.options(BASE+"/sessions",headers=headers)
                assert response.status_code==204,response.text
                assert response.headers["access-control-allow-origin"]==origin
                assert client.post(BASE+"/sessions",headers={"Origin":"https://other.invalid"}).status_code==403
                assert not seen
                response=client.post(BASE+"/sessions",headers={"Origin":origin,"Authorization":"ApiKey fixture",
                    "X-Forwarded-For":"192.0.2.1","Cookie":"secret=fixture"},json={})
                assert response.status_code==200,response.text
                assert response.json()=={"authorization":True,"forwarded":None,"cookie":None}
                response=client.post(BASE+"/calls")
                assert response.status_code==403 and "location" not in response.headers
                assert client.get("/ws/telephony/softphone").status_code==400
                async def websocket():
                    async with connect(f"wss://localhost:{public}/ws/telephony/softphone",
                        ssl=context,origin=origin,open_timeout=5) as connection:
                        await connection.send("fixture")
                        assert await connection.recv()=="fixture"
                    with pytest.raises(Exception):
                        async with connect(f"wss://localhost:{public}/ws/telephony/connector/media",
                            ssl=context,origin=origin,open_timeout=5): pass
                asyncio.run(websocket())
            if browser:
                from playwright.sync_api import sync_playwright
                home=work/"browser-home"
                # Chromium versions use either of these NSS locations.
                for db in (home/".pki"/"nssdb",home/".local"/"share"/"pki"/"nssdb"):
                    db.mkdir(parents=True)
                    cmd("certutil","-N","--empty-password","-d","sql:"+str(db))
                    cmd("certutil","-A","-d","sql:"+str(db),"-n","ARC ephemeral CI CA",
                        "-t","C,,","-i",str(work/"edge-ca.crt"))
                with sync_playwright() as pw:
                    chromium=pw.chromium.launch(headless=True,
                        env={**os.environ,"HOME":str(home)},
                        args=["--no-proxy-server"])
                    try:
                        # No ignore_https_errors, certificate bypass or route
                        # interception. Real network and browser CORS policy.
                        page=chromium.new_page(ignore_https_errors=False)
                        requests=[]
                        page.on("request",lambda request:requests.append((request.method,request.url)))
                        page.goto(origin,wait_until="load",timeout=10000)
                        assert page.title()=="ARC synthetic browser fixture"
                        assert page.evaluate("isSecureContext") is True
                        count=len(seen)
                        data=page.evaluate("""async ({url,base})=>{
                            const response=await fetch(url+base+'/sessions',{
                                method:'POST',mode:'cors',credentials:'omit',redirect:'error',
                                headers:{Authorization:'ApiKey fixture','Content-Type':'application/json'},
                                body:'{}'});
                            return {status:response.status,data:await response.json()};
                        }""",{"url":url,"base":BASE})
                        assert data=={"status":200,"data":{"authorization":True,"forwarded":None,"cookie":None}}
                        assert seen[count:]==[BASE+"/sessions"]
                        # Both the proxy and browser must prevent redirect
                        # to a different origin, regardless of CORS.
                        result=page.evaluate("""async ({url,base})=>{
                            try {
                                const r=await fetch(url+base+'/calls',{method:'POST',
                                  headers:{Authorization:'ApiKey fixture'},redirect:'error'});
                                return r.status;
                            } catch (_) {return 'blocked';}
                        }""",{"url":url,"base":BASE})
                        assert result in (403,"blocked")
                        assert not any("other.invalid" in target for _,target in requests)
                        ws_result=page.evaluate("""({url})=>new Promise((resolve,reject)=>{
                          const socket=new WebSocket(url.replace('https:','wss:')+'/ws/telephony/softphone');
                          const deadline=setTimeout(()=>{socket.close();reject(Error('timeout'));},5000);
                          socket.onopen=()=>socket.send('browser-fixture');
                          socket.onmessage=e=>{clearTimeout(deadline);socket.close();resolve(e.data);};
                          socket.onerror=()=>{clearTimeout(deadline);reject(Error('socket error'));};
                        })""",{"url":url})
                        assert ws_result=="browser-fixture"
                        denied_script="""({url,path})=>new Promise(resolve=>{
                          const ws=new WebSocket(url.replace('https:','wss:')+path);
                          const done=v=>{clearTimeout(timer);ws.close();resolve(v);};
                          const timer=setTimeout(()=>done('timeout'),5000);
                          ws.onopen=()=>done('opened');
                          ws.onerror=()=>done('denied');
                        })"""
                        assert page.evaluate(denied_script,{"url":url,"path":"/ws/telephony/connector/media"})=="denied"
                        count=len(seen)
                        page.goto(f"https://127.0.0.1:{ui_port}",wait_until="load",timeout=10000)
                        assert page.evaluate("""async ({url,base})=>{
                          try {await fetch(url+base+'/sessions',{method:'POST',
                            headers:{Authorization:'ApiKey fixture','Content-Type':'application/json'},body:'{}'});
                            return false;} catch (_) {return true;}
                        }""",{"url":url,"base":BASE})
                        assert page.evaluate(denied_script,{"url":url,"path":"/ws/telephony/softphone"})=="denied"
                        assert len(seen)==count
                        # Run the actual compiled EdgeSoftphoneTransport and
                        # conditional browser adapter, not just a JS analogue.
                        from urllib.parse import quote
                        page.goto(origin+"/?edge="+quote(url,safe=""),wait_until="load",timeout=10000)
                        count=len(seen)
                        page.add_script_tag(url=origin+"/fixture.js")
                        page.wait_for_function("document.body.hasAttribute('data-arc-dart-fixture')",
                            timeout=30000)
                        result=page.locator("body").get_attribute("data-arc-dart-fixture")
                        phase=page.locator("body").get_attribute("data-arc-fixture-phase")
                        assert result=="pass",f"Compiled Dart fixture failed at {phase}"
                        assert seen[count:]==[BASE+"/edge-status",BASE+"/sessions",
                            BASE+"/sessions/"+dart_sid+"/heartbeat",BASE+"/sessions/"+dart_sid]
                        assert dart_state=={"created":True,"ended":True}
                        assert ui_seen.count("/redirect")==1
                        assert "/redirect-target" not in ui_seen
                        print("ARC_BROWSER_DART_CI actual EdgeSoftphoneTransport verified; redirect not followed")
                        print("ARC_BROWSER_CI Chromium verified trusted HTTPS, CORS, WSS and denied foreign origin")
                    finally:
                        chromium.close()
            print("ARC_INGRESS_CI verified TLS, route isolation, CORS, WSS and no redirect")
        finally:
            if nginx:
                nginx.terminate()
                nginx.wait(timeout=5)
            server.should_exit=True
            thread.join(timeout=5)
            listener.close()
            if browser:
                ui_server.should_exit=True
                ui_thread.join(timeout=5)
            ui_listener.close()
