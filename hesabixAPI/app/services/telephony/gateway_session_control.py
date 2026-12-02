"""Scoped session-only mutations; never enqueue a PBX command.

All DB effects use fresh session-key authorization in one bounded worker.
The hub and registry are accessed only by the ASGI owner loop.
"""
import asyncio
from datetime import datetime,timedelta
from hmac import compare_digest
import uuid

from starlette.responses import JSONResponse
from starlette.routing import Route
from app.services.telephony.gateway_control_status import _authorize


def _mutate(factory,business,pbx,api_key,sid,action,pinned):
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonySoftphoneSession
    from app.services.telephony.softphone_service import SESSION_TTL_MINUTES,session_to_dict
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if identity is None:
            return 403,None
        uid,kid,digest=identity
        row=db.query(TelephonySoftphoneSession).filter_by(
            session_id=sid,business_id=business,pbx_id=pbx,user_id=uid
        ).populate_existing().with_for_update().first()
        if not row or row.mode!="relay":
            return 404,None
        now=datetime.utcnow()
        if action=="heartbeat":
            # Never extend an expired/ended session or one with no exact
            # authenticated socket snapshot when the request began.
            if (row.ended_at is not None or row.expires_at<=now
                    or row.state not in ("registered","ringing","in_call")):
                return 409,None
            if (not pinned or pinned[:3]!=(uid,kid,digest)
                    or not isinstance(row.media_ticket_hash,str)
                    or not row.media_ticket_hash.isascii()
                    or not compare_digest(pinned[3],row.media_ticket_hash)):
                return 403,None
            row.last_heartbeat_at=now
            row.expires_at=now+timedelta(minutes=SESSION_TTL_MINUTES)
            row.updated_at=now
        elif action=="end":
            # Idempotent terminal transition, including an expired session.
            # Do not rewrite the original terminal reason on retries.
            if row.ended_at is None:
                row.state="ended"
                row.ended_at=now
                row.end_reason="api_delete"
                row.updated_at=now
            elif row.state!="ended":
                return 409,None
        else:
            raise ValueError("Unknown session operation")
        result=session_to_dict(row)
        db.commit()
        return 200,(uid,result)


def build_session_control_routes(runtime,registry):
    busy=False

    def reply(code,body):
        return JSONResponse(body,status_code=code,headers={"Cache-Control":"no-store"})

    async def change(request):
        nonlocal busy
        business,pbx=registry.scope
        if request.path_params["business_id"]!=business:
            return reply(404,{"error":"denied"})
        if not runtime.ready or not registry.applies(business,pbx):
            return reply(503,{"error":"unavailable"})
        headers=request.headers.getlist("authorization")
        if len(headers)!=1 or not headers[0].startswith("ApiKey "):
            return reply(401,{"error":"denied"})
        key=headers[0][7:]
        if not key or len(key)>512 or not key.isascii() or any(ord(c)<=32 or ord(c)==127 for c in key):
            return reply(401,{"error":"denied"})
        sid=request.path_params["session_id"]
        try:
            if str(uuid.UUID(sid))!=sid or request.query_params:
                raise ValueError
        except ValueError:
            return reply(400,{"error":"invalid_request"})
        # These routes take no payload. Bound the request stream before
        # invoking any database effect; accept empty body or legacy {}.
        body=bytearray()
        try:
            async with asyncio.timeout(2):
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body)>64:
                        return reply(413,{"error":"invalid_request"})
        except Exception:
            return reply(400,{"error":"invalid_request"})
        if bytes(body).strip() not in (b"",b"{}"):
            return reply(400,{"error":"invalid_request"})
        if busy:
            return reply(429,{"error":"busy"})
        if not runtime.ready or not registry.applies(business,pbx):
            return reply(503,{"error":"unavailable"})
        action="end" if request.method=="DELETE" else "heartbeat"
        item=registry._clients.get(sid)
        pinned=None
        link=None
        if item and runtime.hub.get_client(sid) is item[0]:
            link,snapshot=item
            pinned=(snapshot.user_id,snapshot.key_id,snapshot.key_hash,snapshot.media_ticket_hash)
        busy=True

        async def operation():
            nonlocal busy
            try:
                code,value=await asyncio.to_thread(_mutate,registry.session_factory,business,pbx,key,sid,action,pinned)
                if code!=200:
                    return reply(code,{"error":"denied"})
                uid,data=value
                if action=="end":
                    # A terminal DB session can no longer authenticate.
                    # Unregister only the exact current scoped socket; signal
                    # lifecycle revalidation even if no socket remains.
                    current=runtime.hub.get_client(sid)
                    if current and (current.business_id,current.pbx_id,current.user_id)==(business,pbx,uid):
                        registry.forget_client(current)
                        await runtime.hub.unregister_client(sid,reason="api_delete",websocket=current.websocket)
                        await asyncio.wait_for(current.websocket.close(code=1000),1)
                elif (not runtime.ready or not registry.applies(business,pbx)
                        or link is None or runtime.hub.get_client(sid) is not link):
                    # A concurrent disconnect may have happened after the
                    # DB commit. Do not report a current socket on this reply.
                    return reply(409,{"error":"session_changed"})
                return reply(200,{"success":True,"data":data})
            except Exception:
                # A write or its cleanup may have committed. Never retry it
                # automatically; client must read current state first.
                return reply(503,{"error":"session_state_unconfirmed"})
            finally:
                busy=False

        # Cancellation of the HTTP peer must not interrupt a committed
        # terminal transition before owner-loop cleanup.
        task=asyncio.create_task(operation())
        return await asyncio.shield(task)

    base="/api/v1/telephony/business/{business_id:int}/softphone/sessions/{session_id}"
    return [Route(base+"/heartbeat",change,methods=["POST"]),
            Route(base,change,methods=["DELETE"])]
