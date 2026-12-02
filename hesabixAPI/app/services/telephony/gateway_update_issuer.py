"""Private issuance of an action-specific, exact-tunnel update ticket."""
import asyncio
import json
import uuid
from starlette.responses import JSONResponse
from starlette.routing import Route


def build_update_issuer_route(runtime):
    async def issue(request):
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
                    if len(raw)+len(chunk)>512:
                        return respond(403,{"error":"denied"})
                    raw.extend(chunk)
            def unique(pairs):
                result = dict(pairs)
                if len(result)!=len(pairs):
                    raise ValueError("Duplicate field")
                return result
            data = json.loads(raw,object_pairs_hook=unique)
            if not isinstance(data,dict) or set(data)!={
                    "tunnel_id","action","session_id","generation","audio_uuid"}:
                return respond(403,{"error":"denied"})
            ids = tuple(data[k] for k in ("tunnel_id","session_id","generation","audio_uuid"))
            if any(not isinstance(v,str) or str(uuid.UUID(v))!=v for v in ids):
                return respond(403,{"error":"denied"})
            if data["action"] not in ("add","renew"):
                return respond(403,{"error":"denied"})
            result = await runtime.issue_connector_update(ids[0],ids[1:],
                action=data["action"],connector_token=auth[0][7:])
            return respond(200,result) if result else respond(403,{"error":"denied"})
        except Exception:
            return respond(403,{"error":"denied"})
    return Route("/media/update-ticket",issue,methods=["POST"])
