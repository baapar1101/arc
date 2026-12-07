"""Explicit private bundle issuer route; not mounted by the business API."""
import json
import uuid

from starlette.responses import JSONResponse
from starlette.routing import Route


def build_bundle_issuer_route(runtime):
    """Trusted host must enforce loopback TLS and disable sensitive request logging."""
    async def issue(request):
        def response(status, body):
            return JSONResponse(body, status_code=status, headers={"Cache-Control":"no-store"})
        try:
            auth = request.headers.getlist("authorization")
            if len(auth) != 1 or not auth[0].startswith("Bearer hsx_tel_") or len(auth[0]) > 519:
                return response(403, {"error":"denied"})
            if request.headers.get("content-type") != "application/json":
                return response(403, {"error":"denied"})
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 2048:
                    return response(403, {"error":"denied"})
                raw.extend(chunk)
            def unique(pairs):
                result = dict(pairs)
                if len(result) != len(pairs):
                    raise ValueError("Duplicate field")
                return result
            data = json.loads(raw, object_pairs_hook=unique)
            if not isinstance(data, dict) or set(data) != {"members"}:
                return response(403, {"error":"denied"})
            items = data["members"]
            if not isinstance(items, list) or not 1 <= len(items) <= 4:
                return response(403, {"error":"denied"})
            members = []
            for item in items:
                if not isinstance(item, dict) or set(item) != {"session_id","generation","audio_uuid"}:
                    return response(403, {"error":"denied"})
                ids = tuple(item[k] for k in ("session_id","generation","audio_uuid"))
                if any(not isinstance(v,str) or str(uuid.UUID(v)) != v for v in ids):
                    return response(403, {"error":"denied"})
                members.append(ids)
            if len({v[0] for v in members}) != len(members) or len({v[2] for v in members}) != len(members):
                return response(403, {"error":"denied"})
            ticket = await runtime.issue_connector_bundle(members, connector_token=auth[0][7:])
            return response(200, {"ticket":ticket}) if ticket else response(403, {"error":"denied"})
        except Exception:
            return response(403, {"error":"denied"})
    return Route("/media/bundle-ticket", issue, methods=["POST"])
