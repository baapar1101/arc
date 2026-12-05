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


def build_private_multiplex_app(runtime, *, credential_registry=None,browser_origin=None):
    if not isinstance(runtime.store, TunnelSessionStore):
        raise ValueError("Dynamic session store required")

    auth_routes = []
    if credential_registry is not None:
        from app.services.telephony.gateway_credential_registry import CredentialHostRegistry
        from app.services.telephony.media_hub import media_hub
        from adapters.api.v1.telephony_softphone_ws import softphone_client_ws,connector_media_tunnel_ws
        if (not isinstance(credential_registry,CredentialHostRegistry)
                or credential_registry.hub is not runtime.hub or runtime.hub is not media_hub
                or credential_registry.store is not runtime.store
                or runtime.client_router is None
                or runtime.client_router.scope!=credential_registry.scope):
            raise ValueError("Private authenticated routes require the exact scoped global MediaHub")
        from app.services.telephony.gateway_control_status import build_edge_status_route
        from app.services.telephony.gateway_session_control import build_session_control_routes
        from app.services.telephony.gateway_hangup_control import build_hangup_status_route
        auth_routes = [
            build_edge_status_route(runtime,credential_registry),
            build_hangup_status_route(credential_registry),
            *build_session_control_routes(runtime,credential_registry),
            WebSocketRoute("/ws/telephony/softphone",softphone_client_ws),
            WebSocketRoute("/ws/telephony/connector/media",connector_media_tunnel_ws),
        ]

    @asynccontextmanager
    async def lifespan(app):
        try:
            if credential_registry is not None:
                credential_registry.attach()
            await runtime.start()
            yield
        finally:
            try:
                await runtime.close()
            finally:
                if credential_registry is not None:
                    credential_registry.close()

    async def health(request):
        status = runtime.health()
        if credential_registry is not None:
            status["runtime_ready"] = runtime.ready
            status["connector_authenticated"] = credential_registry.connector_ready()
            status["ready"] = status["runtime_ready"] and status["connector_authenticated"]
        return JSONResponse(status,status_code=200 if status["ready"] else 503,
                            headers={"Cache-Control":"no-store"})

    async def multiplex(ws):
        await runtime.serve_multiplex(ws)

    async def client(ws):
        await runtime.serve(ws)

    from app.services.telephony.gateway_browser_origin import EdgeBrowserOrigin
    if browser_origin is not None and credential_registry is None:
        raise ValueError("Browser origin requires authenticated routes")
    app=Starlette(lifespan=lifespan, routes=[
        Route("/healthz", health, methods=["GET"]),
        build_bundle_issuer_route(runtime),
        build_discovery_route(runtime),
        build_update_issuer_route(runtime),
        WebSocketRoute("/media/multiplex", multiplex),
        # Never mount the synthetic client-ticket endpoint in the authenticated
        # private host. Existing isolated rehearsal tests retain it.
        *([WebSocketRoute("/media/rehearsal", client)] if credential_registry is None else []),
        *auth_routes,
    ])
    app.router.redirect_slashes=False
    return PrivateTLS(EdgeBrowserOrigin(app,business_id=credential_registry.scope[0]
        if credential_registry is not None else None,browser_origin=browser_origin))
