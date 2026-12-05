"""Separate opt-in Hangup reservation for the exact active relay generation.

Only a live answered call is eligible. No channel hint from HTTP/DB is
forwarded. Connector must independently consume one physical SIP intent.
AMI ACK is not a terminal call record, and no sent intent is ever requeued.
"""
from datetime import datetime,timedelta
import hashlib
import json
import uuid

from app.services.telephony.gateway_dtmf_control import _same,_fence_current
from app.services.telephony.gateway_grants import BridgeFence
from app.services.telephony.gateway_outbound_control import _extension_allowed


def parse_hangup(payload):
    if not isinstance(payload,dict) or set(payload)!={"session_id","request_id"}:
        raise ValueError("Invalid hangup request")
    for value in payload.values():
        if not isinstance(value,str) or str(uuid.UUID(value))!=value:
            raise ValueError("Invalid UUID")
    return payload


def _policy(pbx,business):
    return bool(pbx and pbx.is_active and pbx.business_id==business
        and (pbx.settings or {}).get("arc_edge_hangup_enabled") is True
        and ((pbx.settings or {}).get("softphone") or {}).get("relay_enabled",True) is True)


def _generation(key,ticket,connector):
    # Persist only a derived digest of existing credential hashes, never
    # bearer secrets or Redis credentials. Rotation denies a queued intent.
    values=(key,ticket,connector)
    if not all(isinstance(v,str) and v and v.isascii() for v in values):
        return None
    return hashlib.sha256(json.dumps(values,separators=(",",":")).encode("ascii")).hexdigest()


def _binding(db,business,pbx,uid,kid,sid,call_id,node,tunnel,audio):
    from adapters.db.models.telephony import TelephonyCall,TelephonyCommand,TelephonySoftphoneSession
    session=db.query(TelephonySoftphoneSession).filter_by(session_id=sid,business_id=business,
        pbx_id=pbx,user_id=uid,call_id=call_id).populate_existing().with_for_update().first()
    call=db.query(TelephonyCall).filter_by(id=call_id,business_id=business,pbx_id=pbx,
        assigned_user_id=uid).populate_existing().with_for_update().first()
    if (not session or not call or session.mode!="relay" or session.state!="in_call"
            or session.ended_at is not None or session.expires_at<=datetime.utcnow()
            or session.media_edge_node!=node or session.connector_tunnel_id!=tunnel
            or call.status!="answered" or call.ended_at is not None
            or call.extension!=session.extension or call.direction not in ("inbound","outbound")
            or not _extension_allowed(db,business,pbx,uid,session.extension,
                outbound=call.direction=="outbound")):
        return None
    extra=call.extra_info or {}
    if extra.get("session_id")!=sid or extra.get("audiosocket_uuid")!=audio:
        return None
    direction=call.direction
    source_id=extra.get("edge_"+direction+"_command_id")
    try:
        if not isinstance(source_id,str) or str(uuid.UUID(source_id))!=source_id:
            return None
    except (ValueError,TypeError,AttributeError):
        return None
    source=db.query(TelephonyCommand).filter_by(command_id=source_id,business_id=business,
        pbx_id=pbx,created_by_user_id=uid,call_id=call_id,status="acked",
        command_type="softphone_bridge_"+("in" if direction=="inbound" else "out")).populate_existing().first()
    if not source or (source.result_payload or {}).get("dispatch_state")!="ami_confirmed":
        return None
    p=source.payload or {}
    if (type(p.get("edge_control_version")) is not int or p["edge_control_version"]!=1
            or p.get("edge_key_id")!=kid or p.get("session_id")!=sid
            or p.get("call_id")!=call_id or p.get("audiosocket_uuid")!=audio):
        return None
    return session,{"source_command_id":source_id,"hangup_direction":direction}


def _response(row,replayed):
    return {"accepted":True,"command_id":row.command_id,"command_status":row.status,
        "session_id":row.payload["session_id"],"call_id":row.call_id,"replayed":replayed,
        "ami_confirmed":row.status=="acked" and (row.result_payload or {}).get("dispatch_state")=="ami_confirmed",
        "call_end_confirmed":False}


def enqueue_hangup(factory,business,pbx,api_key,node,tunnel_id,connector_digest,pinned,payload,
                   *,call_id,observation,fence,bridge_busy=False):
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonyCommand,TelephonyPbxConnection
    from app.services.telephony.gateway_control_status import _authorize
    from app.services.telephony.command_identity import reserve_command_identity
    from app.core.responses import ApiError
    parse_hangup(payload)
    sid=payload["session_id"]
    if type(call_id) is not int or not 1<=call_id<=2147483647:
        return 400,None
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if not identity or not pinned or pinned[:3]!=identity:
            return 403,None
        uid,kid,digest=identity
        scope=(business,pbx,sid,call_id,uid)
        if (not bridge_busy or not isinstance(fence,BridgeFence)
                or (fence.business_id,fence.pbx_id,fence.session_id,fence.call_id,fence.user_id)!=scope
                or (observation.business_id,observation.pbx_id,observation.session_id,
                    observation.call_id,observation.user_id)!=scope):
            return 409,None
        row=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
        if not _policy(row,business) or not _same(connector_digest,row.connector_token_hash):
            return 403,None
        binding=_binding(db,business,pbx,uid,kid,sid,call_id,node,tunnel_id,observation.audio_uuid)
        if not binding:
            return 409,None
        session,target=binding
        if not _same(pinned[3],session.media_ticket_hash):
            return 403,None
        generation=_generation(digest,session.media_ticket_hash,row.connector_token_hash)
        if not generation:
            return 403,None
        intent={"session_id":sid,"call_id":call_id,"bridge_id":observation.bridge_id,
            "audiosocket_uuid":observation.audio_uuid,**target,"edge_control_version":1,
            "edge_key_id":kid,"edge_fence":fence.value,"edge_node":node,
            "edge_tunnel_id":tunnel_id,"edge_credential_generation":generation}
        try:
            cid,existing=reserve_command_identity(db,business_id=business,pbx_id=pbx,user_id=uid,
                request_id=payload["request_id"],command_type="softphone_edge_hangup",
                call_id=call_id,intent=intent)
        except ApiError as exc:
            return exc.status_code,None
        if existing:
            return 200,_response(existing,True)
        # One attempt for this call even if the prior dispatch was ambiguous
        # or denied. Reconciliation, not a replacement command, is required.
        if db.query(TelephonyCommand.id).filter_by(business_id=business,pbx_id=pbx,
                call_id=call_id,command_type="softphone_edge_hangup").first():
            return 409,None
        now=datetime.utcnow()
        cmd=TelephonyCommand(business_id=business,pbx_id=pbx,command_id=cid,
            command_type="softphone_edge_hangup",payload={**intent,"type":"softphone_edge_hangup"},
            status="pending",created_by_user_id=uid,call_id=call_id,created_at=now,
            expires_at=now+timedelta(seconds=5))
        db.add(cmd)
        db.flush()
        result=_response(cmd,False)
        db.commit()
        return 200,result


def authorize_hangup_poll(db,command,pbx_row):
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonyPbxConnection
    from app.services.telephony.gateway_control_status import _authorize_key
    p=command.payload or {}
    business,pbx,uid=command.business_id,command.pbx_id,command.created_by_user_id
    try:
        if (set(p)!={"session_id","call_id","bridge_id","audiosocket_uuid","source_command_id",
                "hangup_direction","edge_control_version","edge_key_id","edge_fence","edge_node",
                "edge_tunnel_id","edge_credential_generation","type"}
                or command.command_type!="softphone_edge_hangup" or p["type"]!=command.command_type
                or type(p["edge_control_version"]) is not int or p["edge_control_version"]!=1
                or type(p["edge_key_id"]) is not int or type(p["call_id"]) is not int
                or p["call_id"]!=command.call_id or (business,pbx)!=(pbx_row.business_id,pbx_row.id)):
            return False
        parse_hangup({"session_id":p["session_id"],"request_id":command.command_id})
        for name in ("bridge_id","audiosocket_uuid","source_command_id"):
            if not isinstance(p[name],str) or str(uuid.UUID(p[name]))!=p[name]:
                return False
        fence=BridgeFence.parse(p["edge_fence"])
        if ((fence.business_id,fence.pbx_id,fence.session_id,fence.call_id,fence.user_id)
                !=(business,pbx,p["session_id"],command.call_id,uid)
                or not p["edge_node"] or not p["edge_tunnel_id"]):
            return False
    except (ValueError,TypeError,KeyError,AttributeError):
        return False
    auth=_authorize_key(db,business,pbx,db.get(ApiKey,p["edge_key_id"],populate_existing=True))
    fresh=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
    if not auth or auth[0]!=uid or not _policy(fresh,business):
        return False
    binding=_binding(db,business,pbx,uid,p["edge_key_id"],p["session_id"],command.call_id,
        p["edge_node"],p["edge_tunnel_id"],p["audiosocket_uuid"])
    if not binding or binding[1]!={k:p[k] for k in ("source_command_id","hangup_direction")}:
        return False
    generation=_generation(auth[2],binding[0].media_ticket_hash,fresh.connector_token_hash)
    return bool(_same(p["edge_credential_generation"],generation) and _fence_current(fence)
        and command.expires_at is not None and command.expires_at>datetime.utcnow())


def read_hangup_status(factory,business,pbx,api_key,call_id,sid,request_id):
    """Read only, including after socket/fence/session loss.

    Authenticate the original command's owner and key on every request.
    A recorded CDR terminal state is not physical proof of Hangup delivery.
    """
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonyCall,TelephonyCommand,TelephonySoftphoneSession
    from app.services.telephony.gateway_control_status import _authorize
    parse_hangup({"session_id":sid,"request_id":request_id})
    with factory() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if not identity:
            return 403,None
        uid,kid,_=identity
        scoped=json.dumps([business,pbx,uid,request_id],separators=(",",":"))
        cid=str(uuid.uuid5(uuid.NAMESPACE_URL,"arc:telephony:command:v1:"+scoped))
        row=db.query(TelephonyCommand).filter_by(command_id=cid,business_id=business,
            pbx_id=pbx,created_by_user_id=uid,call_id=call_id,
            command_type="softphone_edge_hangup").first()
        if not row:
            return 404,None
        p=row.payload or {}
        if (type(p.get("edge_control_version")) is not int or p["edge_control_version"]!=1
                or p.get("session_id")!=sid or p.get("call_id")!=call_id
                or p.get("edge_key_id")!=kid):
            return 404,None
        session=db.query(TelephonySoftphoneSession).filter_by(session_id=sid,business_id=business,
            pbx_id=pbx,user_id=uid).first()
        call=db.query(TelephonyCall).filter_by(id=call_id,business_id=business,pbx_id=pbx,
            assigned_user_id=uid).first()
        if not session or session.mode!="relay" or not call:
            return 404,None
        extra=call.extra_info or {}
        if (extra.get("session_id")!=sid or extra.get("audiosocket_uuid")!=p.get("audiosocket_uuid")
                or call.direction!=p.get("hangup_direction")
                or extra.get("edge_"+call.direction+"_command_id")!=p.get("source_command_id")):
            return 404,None
        state=row.status
        if state not in ("pending","sent","acked","failed","expired"):
            state="unknown"
        # Expired pending intents are not executed by this read. A sent
        # command beyond its deadline has uncertain delivery, not expiry.
        if row.expires_at is not None and row.expires_at<=datetime.utcnow():
            if state=="pending":
                state="expired"
            elif state=="sent":
                state="delivery_uncertain"
        result=row.result_payload or {}
        reason=result.get("dispatch_state")
        if reason not in ("ami_confirmed","ami_rejected","edge_authorization_denied",
                "unsupported_or_invalid","delivery_uncertain","session_cancelled"):
            reason=None
        if reason=="delivery_uncertain" and state=="failed":
            state="delivery_uncertain"
        recorded=bool(call.ended_at is not None and call.status in
            ("completed","missed","busy","failed"))
        return 200,{"protocol":"arc-edge-hangup-status-v1","business_id":business,
            "pbx_id":pbx,"session_id":sid,"call_id":call_id,"request_id":request_id,
            "command_id":cid,"dispatch_status":state,"dispatch_reason":reason,
            "ami_confirmed":row.status=="acked" and reason=="ami_confirmed",
            "call_end_recorded":recorded,"call_end_confirmed":False,
            "call_status":call.status if call.status in
                ("ringing","answered","completed","missed","busy","failed") else "unknown",
            "session_ended":session.ended_at is not None}


def build_hangup_status_route(registry):
    import asyncio
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    busy=False

    def reply(code,body):
        return JSONResponse(body,status_code=code,headers={"Cache-Control":"no-store"})

    async def status(request):
        nonlocal busy
        business,pbx=registry.scope
        if request.path_params["business_id"]!=business:
            return reply(404,{"error":"denied"})
        if not registry.applies(business,pbx):
            return reply(503,{"error":"unavailable"})
        headers=request.headers.getlist("authorization")
        if len(headers)!=1 or not headers[0].startswith("ApiKey "):
            return reply(401,{"error":"denied"})
        key=headers[0][7:]
        if not key or len(key)>512 or not key.isascii() or any(ord(ch)<=32 or ord(ch)==127 for ch in key):
            return reply(401,{"error":"denied"})
        pairs=request.query_params.multi_items()
        call_id=request.path_params["call_id"]
        rid=request.path_params["request_id"]
        try:
            if len(pairs)!=1 or pairs[0][0]!="session_id" or not 1<=call_id<=2147483647:
                raise ValueError
            sid=pairs[0][1]
            parse_hangup({"session_id":sid,"request_id":rid})
        except (ValueError,TypeError):
            return reply(400,{"error":"invalid_request"})
        if busy:
            return reply(429,{"error":"busy"})
        busy=True
        def released(task):
            nonlocal busy
            busy=False
            if not task.cancelled():
                task.exception()
        task=asyncio.create_task(asyncio.to_thread(read_hangup_status,registry.session_factory,
            business,pbx,key,call_id,sid,rid))
        task.add_done_callback(released)
        try:
            code,value=await asyncio.wait_for(asyncio.shield(task),3)
        except Exception:
            return reply(503,{"error":"unavailable"})
        if code!=200:
            return reply(code,{"error":"denied"})
        return reply(200,{"success":True,"data":value})

    return Route("/api/v1/telephony/business/{business_id:int}/softphone/calls/{call_id:int}/hangup-status/{request_id}",
        status,methods=["GET"])
