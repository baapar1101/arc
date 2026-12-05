import asyncio

import httpx
import pytest
from starlette.responses import JSONResponse, RedirectResponse

from app.services.telephony.gateway_browser_origin import EdgeBrowserOrigin,validate_browser_origin
from app.services.telephony.gateway_private_app import PrivateTLS

ORIGIN="https://ui.example.invalid"
BASE="/api/v1/telephony/business/201/softphone"


@pytest.mark.parametrize("value",["*","null","http://ui.example.invalid",ORIGIN+"/",
    ORIGIN+":443",ORIGIN+"?","https://user@ui.example.invalid","https://UI.example.invalid",
    "https://ui.example.invalid:0",ORIGIN+"\n","https://ui.example.invalid,https://other.invalid"])
def test_invalid_origin(value):
    with pytest.raises(ValueError):
        validate_browser_origin(value)


def test_origin_and_tls_http_boundary():
    async def run():
        seen=[]
        async def inner(scope,receive,send):
            seen.append((scope["method"],scope["path"]))
            if scope["path"].endswith("/calls"):
                return await RedirectResponse("https://other.invalid/",status_code=307)(scope,receive,send)
            await JSONResponse({"ok":True})(scope,receive,send)
        app=PrivateTLS(EdgeBrowserOrigin(inner,business_id=201,browser_origin=ORIGIN))
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",10000))
        async with httpx.AsyncClient(transport=transport,base_url="https://edge.invalid") as c:
            req={"Origin":ORIGIN,"Access-Control-Request-Method":"POST",
                "Access-Control-Request-Headers":"authorization,content-type"}
            good=await c.options(BASE+"/sessions",headers=req)
            assert good.status_code==204 and good.headers["access-control-allow-origin"]==ORIGIN
            assert "access-control-allow-credentials" not in good.headers and not seen
            for path,headers in [
                (BASE+"/sessions",{**req,"Origin":"null"}),
                (BASE+"/sessions",{**req,"Access-Control-Request-Method":"DELETE"}),
                (BASE+"/sessions",{**req,"Access-Control-Request-Headers":"authorization,x-secret"}),
                (BASE+"/sessions",{**req,"Access-Control-Request-Private-Network":"true"}),
                (BASE+"/sessions/",req),
                (BASE.replace("/201/","/202/")+"/sessions",req),
                ("/healthz",req),
                (BASE+"/sessions",{"Access-Control-Request-Method":"POST"}),
            ]:
                assert (await c.options(path,headers=headers)).status_code==403
            assert (await c.post(BASE+"/sessions",headers=[("Origin",ORIGIN),("Origin",ORIGIN)])).status_code==403
            assert (await c.get("/healthz",headers={"Origin":ORIGIN})).status_code==403
            assert (await c.post(BASE+"/sessions",headers={"Origin":"https://other.invalid"})).status_code==403
            assert not seen
            good=await c.post(BASE+"/sessions",headers={"Origin":ORIGIN})
            assert good.status_code==200 and good.headers["access-control-allow-origin"]==ORIGIN
            native=await c.get("/healthz")
            assert native.status_code==200 and "access-control-allow-origin" not in native.headers
            redir=await c.post(BASE+"/calls",headers={"Origin":ORIGIN})
            assert redir.status_code==403 and "location" not in redir.headers and not redir.content
        for peer,scheme in [("192.0.2.1","https"),("127.0.0.1","http")]:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=(peer,1)),
                base_url=scheme+"://edge.invalid") as c:
                assert (await c.options(BASE+"/sessions",headers=req)).status_code==403
        disabled=PrivateTLS(EdgeBrowserOrigin(inner,business_id=201))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=disabled,client=("127.0.0.1",1)),
            base_url="https://edge.invalid") as c:
            assert (await c.post(BASE+"/sessions",headers={"Origin":ORIGIN})).status_code==403
    asyncio.run(run())


def test_browser_origin_ws_only_client_path():
    async def run():
        async def inner(scope,receive,send):
            await send({"type":"websocket.accept"})
        app=PrivateTLS(EdgeBrowserOrigin(inner,business_id=201,browser_origin=ORIGIN))
        for path,origins,expected in [
            ("/ws/telephony/softphone",[ORIGIN],"websocket.accept"),
            ("/ws/telephony/softphone",["null"],"websocket.close"),
            ("/ws/telephony/softphone",[ORIGIN,ORIGIN],"websocket.close"),
            ("/ws/telephony/connector/media",[ORIGIN],"websocket.close"),
            ("/media/multiplex",[ORIGIN],"websocket.close"),
            ("/ws/telephony/connector/media",[],"websocket.accept"),
        ]:
            sent=[]
            async def send(msg): sent.append(msg)
            async def receive(): return {"type":"websocket.connect"}
            await app({"type":"websocket","path":path,"scheme":"wss","client":("127.0.0.1",1),
                "headers":[(b"origin",o.encode()) for o in origins]},receive,send)
            assert sent[0]["type"]==expected
    asyncio.run(run())
