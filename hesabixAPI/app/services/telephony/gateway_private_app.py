"""Explicit isolated HTTPS/WSS app. Never imported by the live ARC API."""
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route, WebSocketRoute

from app.services.telephony.gateway_bundle_issuer import build_bundle_issuer_route
from app.services.telephony.gateway_discovery import build_discovery_route
from app.services.telephony.gateway_update_issuer import build_update_issuer_route
from app.services.telephony.gateway_grants import TunnelSessionStore


class PrivateTLS:
    """Reject non-loopback peers and non-TLS requests. Disable proxy headers
    at the server; forwarded values must never determine the security boundary.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind in ("http", "websocket"):
            peer = scope.get("client")
            expected = "https" if kind == "http" else "wss"
            if not peer or peer[0] != "127.0.0.1" or scope.get("scheme") != expected:
                if kind == "websocket":
                    await send({"type":"websocket.close","code":1008})
                else:
                    await JSONResponse({"error":"denied"},status_code=403,
                        headers={"Cache-Control":"no-store"})(scope, receive, send)
                return
        await self.app(scope, receive, send)


def build_private_multiplex_app(runtime):
    if not isinstance(runtime.store, TunnelSessionStore):
        raise ValueError("Dynamic session store required")

    @asynccontextmanager
    async def lifespan(app):
        try:
            await runtime.start()
            yield
        finally:
            await runtime.close()

    async def health(request):
        return JSONResponse(runtime.health(),status_code=200 if runtime.ready else 503,
                            headers={"Cache-Control":"no-store"})

    async def multiplex(ws):
        await runtime.serve_multiplex(ws)

    async def client(ws):
        await runtime.serve(ws)

    return PrivateTLS(Starlette(lifespan=lifespan, routes=[
        Route("/healthz", health, methods=["GET"]),
        build_bundle_issuer_route(runtime),
        build_discovery_route(runtime),
        build_update_issuer_route(runtime),
        WebSocketRoute("/media/multiplex", multiplex),
        WebSocketRoute("/media/rehearsal", client),
    ]))
