"""Browser origin boundary for the loopback TLS media edge.

Origin is an additional browser restriction, not authentication. Native clients
without Origin still require the existing endpoint credentials. No credentials
are inferred from forwarding headers, and no public listener is opened.
"""
import re
from urllib.parse import urlsplit

from starlette.responses import JSONResponse, Response

_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_CALL = r"[1-9][0-9]{0,9}"
_DNS = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*")


def validate_browser_origin(value):
    if value is None:
        return None
    if not isinstance(value,str) or not value.isascii() or not 1<=len(value)<=300:
        raise ValueError("Invalid browser origin")
    try:
        url=urlsplit(value)
        port=url.port
        if (url.scheme!="https" or not url.hostname or not _DNS.fullmatch(url.hostname)
                or url.username is not None or url.password is not None
                or url.path or url.query or url.fragment or port==443
                or (port is not None and not 1<=port<=65535)):
            raise ValueError
        canonical="https://"+url.hostname+(":"+str(port) if port is not None else "")
        if canonical!=value:
            raise ValueError
    except ValueError:
        raise ValueError("Exact canonical HTTPS browser origin required") from None
    return value


class EdgeBrowserOrigin:
    def __init__(self,app,*,business_id=None,browser_origin=None):
        self.app=app
        self.origin=validate_browser_origin(browser_origin)
        if self.origin is not None and (type(business_id) is not int or business_id<1):
            raise ValueError("Browser origin requires explicit business scope")
        base=f"/api/v1/telephony/business/{business_id}/softphone"
        self.routes=[
            (re.compile(base+r"/edge-status"),"GET"),
            (re.compile(base+r"/sessions"),"POST"),
            (re.compile(base+r"/sessions/"+_UUID),"DELETE"),
            (re.compile(base+r"/sessions/"+_UUID+r"/heartbeat"),"POST"),
            (re.compile(base+r"/calls"),"POST"),
            (re.compile(base+r"/calls/"+_CALL+r"/(?:answer|dtmf|hangup)"),"POST"),
            (re.compile(base+r"/calls/"+_CALL+r"/hangup-status/"+_UUID),"GET"),
        ]

    async def __call__(self,scope,receive,send):
        kind=scope["type"]
        if kind not in ("http","websocket"):
            return await self.app(scope,receive,send)
        headers=scope.get("headers",[])
        def values(name):
            return [v for k,v in headers if k.lower()==name]
        origins=values(b"origin")
        preflight=kind=="http" and scope.get("method")=="OPTIONS"
        async def deny():
            if kind=="websocket":
                await send({"type":"websocket.close","code":1008})
            else:
                await JSONResponse({"error":"denied"},status_code=403,
                    headers={"Cache-Control":"no-store","Vary":"Origin"})(scope,receive,send)
        if not origins:
            if preflight or values(b"access-control-request-method") or values(b"access-control-request-headers"):
                return await deny()
            return await self.app(scope,receive,send)
        if self.origin is None or origins!=[self.origin.encode("ascii")]:
            return await deny()
        path=scope.get("path","")
        if kind=="websocket":
            if path!="/ws/telephony/softphone" or scope.get("query_string"):
                return await deny()
            return await self.app(scope,receive,send)
        method=scope.get("method")
        allowed=next((m for pattern,m in self.routes if pattern.fullmatch(path)),None)
        if not allowed:
            return await deny()
        if preflight:
            requested=values(b"access-control-request-method")
            header_values=values(b"access-control-request-headers")
            if requested!=[allowed.encode("ascii")] or len(header_values)>1:
                return await deny()
            requested_headers=[]
            if header_values:
                try:
                    requested_headers=[h.strip().lower() for h in header_values[0].decode("ascii").split(",")]
                except UnicodeError:
                    return await deny()
            if (len(set(requested_headers))!=len(requested_headers)
                    or any(h not in ("authorization","content-type","accept") for h in requested_headers)
                    or values(b"access-control-request-private-network")):
                return await deny()
            return await Response(status_code=204,headers={
                "Access-Control-Allow-Origin":self.origin,
                "Access-Control-Allow-Methods":allowed,
                "Access-Control-Allow-Headers":"Authorization, Content-Type, Accept",
                "Vary":"Origin, Access-Control-Request-Method, Access-Control-Request-Headers",
                "Cache-Control":"no-store"})(scope,receive,send)
        if method!=allowed or values(b"access-control-request-method") or values(b"access-control-request-headers"):
            return await deny()
        async def cors_send(message):
            if message["type"]=="http.response.start":
                # The browser is never allowed to follow an edge redirect.
                # Replace any accidental redirect with a terminal denial.
                if 300<=message["status"]<400:
                    message={**message,"status":403,
                        "headers":[(b"cache-control",b"no-store"),(b"content-length",b"0")]}
                    cors_send.redirected=True
                hs=[(k,v) for k,v in message.get("headers",[])
                    if not k.lower().startswith(b"access-control-")]
                message={**message,"headers":hs+[(b"access-control-allow-origin",self.origin.encode("ascii")),
                    (b"vary",b"Origin")]}
            elif message["type"]=="http.response.body" and cors_send.redirected:
                message={**message,"body":b""}
            await send(message)
        cors_send.redirected=False
        await self.app(scope,receive,cors_send)
