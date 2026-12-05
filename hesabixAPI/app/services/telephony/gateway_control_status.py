"""Read-only, single-scope control-plane route for the private TLS edge.

The same loop owns the MediaHub and registry. DB authorization happens in
one bounded worker, not the audio loop. No dispatch, heartbeat or mutation.
"""
import asyncio
from datetime import datetime
from hmac import compare_digest
import uuid

from starlette.responses import JSONResponse
from starlette.routing import Route


def _authorize(db,business_id,pbx_id,api_key):
    from adapters.db.models.api_key import ApiKey
    from app.core.security import hash_api_key
    digest=hash_api_key(api_key)
    key=db.query(ApiKey).filter(ApiKey.key_hash==digest).populate_existing().first()
    return _authorize_key(db,business_id,pbx_id,key)


def _authorize_key(db,business_id,pbx_id,key):
    from adapters.db.models.user import User
    from adapters.db.models.telephony import TelephonyPbxConnection
    from app.core.auth_dependency import AuthContext,_user_can_access_business
    from app.services.telephony import gateway_authorization as auth
    now=datetime.utcnow()
    if (not key or key.key_type!="session" or key.revoked_at is not None
            or (key.expires_at is not None and key.expires_at<=now)):
        return None
    user=db.get(User,key.user_id,populate_existing=True)
    pbx=db.get(TelephonyPbxConnection,pbx_id,populate_existing=True)
    if (not user or not user.is_active or not pbx or not pbx.is_active
            or pbx.business_id!=business_id
            or not _user_can_access_business(db,user.id,business_id)
            or not auth.check_telephony_plugin_active(db,business_id)):
        return None
    ctx=AuthContext(user=user,api_key_id=key.id,business_id=business_id,db=db)
    if not auth.has_telephony_perm(ctx,db,business_id,"softphone"):
        return None
    return user.id,key.id,key.key_hash


def _read_access(factory,business_id,pbx_id,api_key,session_id):
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonySoftphoneSession
    with factory() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business_id,pbx_id,api_key)
        if identity is None:
            return None
        uid,kid,digest=identity
        now=datetime.utcnow()
        ticket_hash=None
        if session_id is not None:
            row=db.query(TelephonySoftphoneSession).filter_by(
                session_id=session_id,business_id=business_id,pbx_id=pbx_id,user_id=uid
            ).populate_existing().first()
            if (not row or row.mode!="relay" or row.ended_at is not None
                    or row.expires_at<=now or row.state not in ("creating","registered","ringing","in_call")):
                return None
            ticket_hash=row.media_ticket_hash
        return uid,kid,digest,ticket_hash


def build_edge_status_route(runtime,registry):
    """Only mounted with the trusted registry; no general API router."""
    busy=False

    def reply(status,body):
        return JSONResponse(body,status_code=status,headers={"Cache-Control":"no-store"})

    async def status(request):
        nonlocal busy
        business,pbx=registry.scope
        if request.path_params["business_id"]!=business:
            return reply(404,{"error":"denied"})
        if not runtime.ready or not registry.applies(business,pbx):
            return reply(503,{"error":"unavailable"})
        headers=request.headers.getlist("authorization")
        if len(headers)!=1 or not headers[0].startswith("ApiKey "):
            return reply(401,{"error":"denied"})
        api_key=headers[0][7:]
        if not api_key or len(api_key)>512 or not api_key.isascii() or any(ord(c)<=32 or ord(c)==127 for c in api_key):
            return reply(401,{"error":"denied"})
        params=request.query_params.multi_items()
        if len(params)>1 or any(k!="session_id" for k,_ in params):
            return reply(400,{"error":"invalid_request"})
        sid=params[0][1] if params else None
        if sid is not None:
            try:
                if str(uuid.UUID(sid))!=sid:
                    raise ValueError
            except ValueError:
                return reply(400,{"error":"invalid_request"})
        if busy:
            return reply(429,{"error":"busy"})
        busy=True
        def released(task):
            nonlocal busy
            busy=False
            if not task.cancelled():
                task.exception()
        work=asyncio.create_task(asyncio.to_thread(_read_access,registry.session_factory,business,pbx,api_key,sid))
        work.add_done_callback(released)
        try:
            identity=await asyncio.wait_for(asyncio.shield(work),3)
        except Exception:
            return reply(503,{"error":"unavailable"})
        if identity is None:
            return reply(403,{"error":"denied"})
        if not runtime.ready or not registry.applies(business,pbx):
            return reply(503,{"error":"unavailable"})
        uid,kid,digest,ticket=identity
        connected=False
        if sid is not None:
            item=registry._clients.get(sid)
            if item:
                link,snapshot=item
                connected=bool(runtime.hub.get_client(sid) is link
                    and (link.business_id,link.pbx_id,link.user_id)==(business,pbx,uid)
                    and snapshot.key_id==kid and compare_digest(snapshot.key_hash,digest)
                    and isinstance(ticket,str) and ticket.isascii()
                    and compare_digest(snapshot.media_ticket_hash,ticket))
        return reply(200,{"success":True,"data":{
            "protocol":"arc-edge-control-v1","business_id":business,"pbx_id":pbx,
            "node_id":runtime.hub.node_id,"runtime_ready":True,
            "connector_authenticated":registry.connector_ready(),
            "ws_client_connected":connected,"session_id":sid,
            "mutating_control_enabled":True,"session_control_actions":["create","heartbeat","end"],
            "call_dispatch_enabled":False,"outbound_route_available":True,
            "outbound_requires_pbx_opt_in":True,"inbound_route_available":True,
            "inbound_requires_pbx_opt_in":True,"dtmf_route_available":True,
            "dtmf_requires_pbx_opt_in":True,"dtmf_inbound_only":False,
            "dtmf_outbound_requires_separate_pbx_opt_in":True,
            "dtmf_outbound_direct_sip_only":True,"hangup_route_available":True,
            "hangup_requires_pbx_opt_in":True,"hangup_active_sip_only":True,
            "hangup_status_route_available":True,
            "idle_session_recovery_available":True,"live_bridge_reconnection_available":False,
            "one_use_session_handshake":True,"boot_bound_session":True,
            "android_background_owner_contract":True,"android_background_requires_pbx_opt_in":True,
            "android_background_call_control":False,
            "production_ready":False}})

    return Route("/api/v1/telephony/business/{business_id:int}/softphone/edge-status",status,methods=["GET"])
