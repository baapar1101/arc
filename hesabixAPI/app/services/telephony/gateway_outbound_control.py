"""Explicitly opted-in outbound command enqueue and poll-time authorization.

This module never calls AMI, creates a live media bridge, or requeues a sent
command. Only isolated PBX scopes with explicit settings are eligible.
"""
from datetime import datetime,timedelta
from hmac import compare_digest
import re
import uuid


def _policy(pbx):
    settings=pbx.settings or {}
    context=settings.get("arc_edge_outbound_context")
    soft=settings.get("softphone") or {}
    if (settings.get("arc_edge_outbound_enabled") is not True
            or not isinstance(context,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",context)
            or soft.get("relay_enabled",True) is not True):
        return None
    host=soft.get("audiosocket_host","127.0.0.1")
    port=soft.get("audiosocket_port",9092)
    timeout=settings.get("originate_timeout_ms",30000)
    if (host!="127.0.0.1" or type(port) is not int or not 1<=port<=65535
            or type(timeout) is not int or not 1000<=timeout<=60000):
        return None
    return context,port,timeout


def parse_outbound(payload):
    if not isinstance(payload,dict) or set(payload)!={"session_id","request_id","destination"}:
        raise ValueError("Invalid outbound request")
    for name in ("session_id","request_id"):
        value=payload[name]
        if not isinstance(value,str) or str(uuid.UUID(value))!=value:
            raise ValueError("Invalid UUID")
    if not isinstance(payload["destination"],str) or not re.fullmatch(r"\+?[0-9]{1,32}",payload["destination"]):
        raise ValueError("Invalid destination")
    return payload


def _extension_allowed(db,business,pbx,uid,extension,*,outbound=True):
    from adapters.db.models.telephony import TelephonyExtension,TelephonyUserExtension
    if not isinstance(extension,str) or not re.fullmatch(r"[0-9]{1,32}",extension):
        return False
    link=db.query(TelephonyUserExtension).filter_by(business_id=business,user_id=uid
        ).order_by(TelephonyUserExtension.is_primary.desc(),TelephonyUserExtension.id.asc()
        ).populate_existing().first()
    if not link or link.pbx_id!=pbx or link.endpoint_mode!="relay" or (outbound and not link.can_click_to_call):
        return False
    return db.query(TelephonyExtension).filter_by(id=link.extension_id,business_id=business,
        pbx_id=pbx,extension=extension,is_active=True).populate_existing().first() is not None


def _response(call,command,replayed):
    from app.services.telephony.telephony_service import call_to_dict
    return {"call":call_to_dict(call),"session_id":command.payload["session_id"],
        "audiosocket_uuid":command.payload["audiosocket_uuid"],"command_id":command.command_id,
        "command_status":command.status,"replayed":replayed,"ami_confirmed":False}


def enqueue_outbound(factory,business,pbx,api_key,node,tunnel_id,connector_digest,pinned,payload,*,bridge_busy=False):
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonyCall,TelephonyCommand,TelephonyPbxConnection,TelephonySoftphoneSession
    from app.services.telephony.gateway_control_status import _authorize
    from app.services.telephony.command_identity import reserve_command_identity
    from app.core.responses import ApiError
    parse_outbound(payload)
    sid,destination=payload["session_id"],payload["destination"]
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if identity is None:
            return 403,None
        uid,kid,digest=identity
        # Exact key and ticket originally presented by the current socket.
        if not pinned or pinned[:3]!=(uid,kid,digest):
            return 403,None
        row=db.query(TelephonySoftphoneSession).filter_by(session_id=sid,business_id=business,
            pbx_id=pbx,user_id=uid).populate_existing().with_for_update().first()
        now=datetime.utcnow()
        if (not row or row.mode!="relay" or row.ended_at is not None or row.expires_at<=now
                or row.media_edge_node!=node or row.connector_tunnel_id!=tunnel_id
                or not isinstance(row.media_ticket_hash,str) or not row.media_ticket_hash.isascii()
                or not compare_digest(pinned[3],row.media_ticket_hash)):
            return 403,None
        pbx_row=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
        policy=_policy(pbx_row) if pbx_row and pbx_row.is_active and pbx_row.business_id==business else None
        if (not policy or not isinstance(pbx_row.connector_token_hash,str)
                or not pbx_row.connector_token_hash.isascii()
                or not compare_digest(connector_digest,pbx_row.connector_token_hash)
                or not _extension_allowed(db,business,pbx,uid,row.extension)):
            return 403,None
        intent={"session_id":sid,"destination":destination,"edge_control_version":1,"edge_key_id":kid}
        try:
            cid,existing=reserve_command_identity(db,business_id=business,pbx_id=pbx,user_id=uid,
                request_id=payload["request_id"],command_type="softphone_bridge_out",call_id=None,
                intent=intent,new_outbound_call=True)
        except ApiError as exc:
            return exc.status_code,None
        if existing:
            call=db.query(TelephonyCall).filter_by(id=existing.call_id,business_id=business,pbx_id=pbx,
                assigned_user_id=uid).populate_existing().first()
            if not call:
                return 409,None
            return 200,_response(call,existing,True)
        # A new request never replaces an existing or uncertain call.
        if bridge_busy or row.state!="registered" or row.call_id is not None:
            return 409,None
        context,port,timeout=policy
        audio=str(uuid.uuid4())
        uniqueid="hsx-sf-"+uuid.uuid4().hex
        call=TelephonyCall(business_id=business,pbx_id=pbx,asterisk_uniqueid=uniqueid,
            asterisk_linkedid=uniqueid,direction="outbound",status="ringing",
            from_number_raw=row.extension,from_number_normalized=row.extension,
            to_number_raw=destination,to_number_normalized=destination,extension=row.extension,
            assigned_user_id=uid,started_at=now,is_anonymous=True,
            extra_info={"softphone":True,"session_id":sid,"mode":"relay","audiosocket_uuid":audio,
                "edge_outbound_command_id":cid},
            created_at=now,updated_at=now)
        db.add(call)
        db.flush()
        cmd=TelephonyCommand(business_id=business,pbx_id=pbx,command_id=cid,
            command_type="softphone_bridge_out",payload={**intent,"type":"softphone_bridge_out",
                "extension":row.extension,"context":context,"timeout_ms":timeout,
                "audiosocket_uuid":audio,"audiosocket_host":"127.0.0.1","audiosocket_port":port,
                "call_id":call.id,"uniqueid":uniqueid},status="pending",created_by_user_id=uid,
            call_id=call.id,created_at=now,expires_at=now+timedelta(seconds=60))
        db.add(cmd)
        row.state="ringing"
        row.call_id=call.id
        row.updated_at=now
        db.flush()
        result=_response(call,cmd,False)
        db.commit()
        return 200,result


def authorize_outbound_poll(db,command,pbx_row):
    """Fresh DB authorization before marking an edge command sent.

    Caller holds the existing scoped command-poll transaction lock. This
    is not evidence of socket liveness or an atomic AMI execution guarantee.
    """
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonyCall,TelephonySoftphoneSession,TelephonyPbxConnection
    from app.services.telephony.gateway_control_status import _authorize_key
    p=command.payload or {}
    if (type(p.get("edge_control_version")) is not int or p["edge_control_version"]!=1
            or command.command_type!="softphone_bridge_out"
            or type(p.get("edge_key_id")) is not int):
        return False
    try:
        parse_outbound({"session_id":p.get("session_id"),"request_id":command.command_id,
            "destination":p.get("destination")})
        if str(uuid.UUID(p["audiosocket_uuid"]))!=p["audiosocket_uuid"]:
            return False
    except (ValueError,TypeError,AttributeError,KeyError):
        return False
    business,pbx,uid=command.business_id,command.pbx_id,command.created_by_user_id
    if (business,pbx)!=(pbx_row.business_id,pbx_row.id):
        return False
    key=db.get(ApiKey,p["edge_key_id"],populate_existing=True)
    auth=_authorize_key(db,business,pbx,key)
    if not auth or auth[0]!=uid:
        return False
    fresh=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
    policy=_policy(fresh) if fresh and fresh.is_active and fresh.business_id==business else None
    if not policy or policy!=(p.get("context"),p.get("audiosocket_port"),p.get("timeout_ms")) or p.get("audiosocket_host")!="127.0.0.1":
        return False
    session=db.query(TelephonySoftphoneSession).filter_by(session_id=p["session_id"],
        business_id=business,pbx_id=pbx,user_id=uid,call_id=command.call_id
        ).populate_existing().with_for_update().first()
    call=db.query(TelephonyCall).filter_by(id=command.call_id,business_id=business,pbx_id=pbx,
        assigned_user_id=uid).populate_existing().with_for_update().first()
    return bool(session and session.mode=="relay" and session.state=="ringing"
        and session.ended_at is None and session.expires_at>datetime.utcnow()
        and session.extension==p.get("extension") and call and call.direction=="outbound"
        and call.status=="ringing" and call.ended_at is None and call.extension==session.extension
        and call.to_number_raw==p["destination"] and call.asterisk_uniqueid==p.get("uniqueid")
        and (call.extra_info or {}).get("audiosocket_uuid")==p["audiosocket_uuid"]
        and (call.extra_info or {}).get("session_id")==session.session_id
        and p.get("call_id")==call.id
        and _extension_allowed(db,business,pbx,uid,session.extension))
