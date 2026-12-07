"""Private authenticated discovery; no bridge creation or ticket issuance."""
import asyncio
import json

from starlette.responses import JSONResponse
from starlette.routing import Route


def build_discovery_route(runtime):
    async def discover(request):
        def respond(status,body):
            return JSONResponse(body,status_code=status,headers={"Cache-Control":"no-store"})
        try:
            auth = request.headers.getlist("authorization")
            if (len(auth)!=1 or not auth[0].startswith("Bearer hsx_tel_")
                    or len(auth[0])>519 or request.headers.get("content-type")!="application/json"):
                return respond(403,{"error":"denied"})
            raw = bytearray()
            async with asyncio.timeout(2):
                async for chunk in request.stream():
                    if len(raw)+len(chunk)>256:
                        return respond(403,{"error":"denied"})
                    raw.extend(chunk)
            def unique(pairs):
                result = dict(pairs)
                if len(result)!=len(pairs):
                    raise ValueError("Duplicate field")
                return result
            data = json.loads(raw,object_pairs_hook=unique)
            if not isinstance(data,dict) or set(data)!={"business_id","pbx_id"}:
                return respond(403,{"error":"denied"})
            members = await runtime.discover_connector_members(
                business_id=data["business_id"],pbx_id=data["pbx_id"],
                connector_token=auth[0][7:])
            if not members:
                return respond(403,{"error":"denied"})
            return respond(200,{"members":members})
        except Exception:
            return respond(403,{"error":"denied"})
    return Route("/media/session-discovery",discover,methods=["POST"])
