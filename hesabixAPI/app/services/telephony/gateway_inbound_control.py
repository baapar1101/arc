"""Opt-in inbound answer reservation; actual AMI evidence is connector-owned.

No automatic assignment of shared queue calls, fallback originate, or early
answered timestamp. An accepted request is only a pending redirect intent.
"""
from datetime import datetime,timedelta
from hmac import compare_digest
import uuid

from app.services.telephony.gateway_outbound_control import _extension_allowed,_response


def parse_inbound(payload):
    if not isinstance(payload,dict) or set(payload)!={"session_id","request_id"}:
        raise ValueError("Invalid answer request")
    for value in payload.values():
        if not isinstance(value,str) or str(uuid.UUID(value))!=value:
            raise ValueError("Invalid UUID")
    return payload


def _policy(pbx):
    settings=pbx.settings or {}
    soft=settings.get("softphone") or {}
    if settings.get("arc_edge_inbound_enabled") is not True or soft.get("relay_enabled",True) is not True:
        return None
    port=soft.get("audiosocket_port",9092)
    if soft.get("audiosocket_host","127.0.0.1")!="127.0.0.1" or type(port) is not int or not 1<=port<=65535:
        return None
    return port


def _header(value):
    return (isinstance(value,str) and 0<len(value)<=256 and value.isascii()
        and all(32<ord(c)<127 for c in value)
        and value.lower() not in ("null","<null>","(null)"))


def _ringing_leg(call,now):
    if not call or call.direction!="inbound" or call.status!="ringing" or call.ended_at is not None:
        return None
    if not call.started_at or not timedelta(0)<=now-call.started_at<=timedelta(seconds=60):
        return None
    uid,channel=call.asterisk_uniqueid,(call.extra_info or {}).get("channel")
    if not _header(uid) or not _header(channel) or "/" not in channel:
        return None
    return uid,channel


def enqueue_inbound(factory,business,pbx,api_key,node,tunnel_id,connector_digest,pinned,payload,*,call_id,bridge_busy=False):
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonyCall,TelephonyCommand,TelephonyPbxConnection,TelephonySoftphoneSession
    from app.services.telephony.gateway_control_status import _authorize
    from app.services.telephony.command_identity import reserve_command_identity
    from app.core.responses import ApiError
    parse_inbound(payload)
    if type(call_id) is not int or not 1<=call_id<=2147483647:
        return 400,None
    sid=payload["session_id"]
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if identity is None or not pinned or pinned[:3]!=identity:
            return 403,None
        uid,kid,_=identity
        session=db.query(TelephonySoftphoneSession).filter_by(session_id=sid,business_id=business,
            pbx_id=pbx,user_id=uid).populate_existing().with_for_update().first()
        now=datetime.utcnow()
        if (not session or session.mode!="relay" or session.ended_at is not None or session.expires_at<=now
                or session.media_edge_node!=node or session.connector_tunnel_id!=tunnel_id
                or not isinstance(session.media_ticket_hash,str) or not session.media_ticket_hash.isascii()
                or not compare_digest(pinned[3],session.media_ticket_hash)):
            return 403,None
        pbx_row=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
        port=_policy(pbx_row) if pbx_row and pbx_row.is_active and pbx_row.business_id==business else None
        if (not port or not isinstance(pbx_row.connector_token_hash,str)
                or not pbx_row.connector_token_hash.isascii()
                or not compare_digest(connector_digest,pbx_row.connector_token_hash)
                or not _extension_allowed(db,business,pbx,uid,session.extension,outbound=False)):
            return 403,None
        call=db.query(TelephonyCall).filter_by(id=call_id,business_id=business,pbx_id=pbx,
            assigned_user_id=uid,extension=session.extension,direction="inbound"
            ).populate_existing().with_for_update().first()
        if not call:
            return 404,None
        intent={"session_id":sid,"edge_control_version":1,"edge_key_id":kid,"call_id":call_id}
        try:
            cid,existing=reserve_command_identity(db,business_id=business,pbx_id=pbx,user_id=uid,
                request_id=payload["request_id"],command_type="softphone_bridge_in",call_id=call_id,intent=intent)
        except ApiError as exc:
            return exc.status_code,None
        if existing:
            return 200,_response(call,existing,True)
        leg=_ringing_leg(call,now)
        extra=dict(call.extra_info or {})
        # The reservation survives a failed/expired command. An operator must
        # reconcile an uncertain redirect, never silently reserve it again.
        if (bridge_busy or session.state not in ("registered","ringing")
                or session.call_id not in (None,call_id) or not leg
                or extra.get("edge_inbound_command_id")):
            return 409,None
        # Refuse prior legacy or scoped answer commands for the same call too.
        if db.query(TelephonyCommand.id).filter_by(business_id=business,pbx_id=pbx,
                call_id=call_id,command_type="softphone_bridge_in").first():
            return 409,None
        uniqueid,channel=leg
        audio=str(uuid.uuid4())
        cmd=TelephonyCommand(business_id=business,pbx_id=pbx,command_id=cid,
            command_type="softphone_bridge_in",payload={**intent,"type":"softphone_bridge_in",
                "extension":session.extension,"uniqueid":uniqueid,"channel":channel,
                "audiosocket_uuid":audio,"audiosocket_host":"127.0.0.1","audiosocket_port":port},
            status="pending",created_by_user_id=uid,call_id=call_id,created_at=now,
            expires_at=min(call.started_at+timedelta(seconds=60),now+timedelta(seconds=30)))
        db.add(cmd)
        session.state="ringing"
        session.call_id=call_id
        session.updated_at=now
        extra.update(edge_inbound_command_id=cid,session_id=sid,audiosocket_uuid=audio)
        call.extra_info=extra
        call.updated_at=now
        db.flush()
        result=_response(call,cmd,False)
        db.commit()
        return 200,result


def authorize_inbound_poll(db,command,pbx_row):
    """Reject changed/ended inbound bindings before the connector sees them."""
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonyCall,TelephonyPbxConnection,TelephonySoftphoneSession
    from app.services.telephony.gateway_control_status import _authorize_key
    p=command.payload or {}
    if (command.command_type!="softphone_bridge_in" or type(p.get("edge_control_version")) is not int
            or p["edge_control_version"]!=1 or type(p.get("edge_key_id")) is not int
            or type(p.get("call_id")) is not int or p["call_id"]!=command.call_id):
        return False
    try:
        parse_inbound({"session_id":p.get("session_id"),"request_id":command.command_id})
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
    port=_policy(fresh) if fresh and fresh.is_active and fresh.business_id==business else None
    if not port or port!=p.get("audiosocket_port") or p.get("audiosocket_host")!="127.0.0.1":
        return False
    session=db.query(TelephonySoftphoneSession).filter_by(session_id=p["session_id"],
        business_id=business,pbx_id=pbx,user_id=uid,call_id=command.call_id
        ).populate_existing().with_for_update().first()
    call=db.query(TelephonyCall).filter_by(id=command.call_id,business_id=business,pbx_id=pbx,
        assigned_user_id=uid).populate_existing().with_for_update().first()
    now=datetime.utcnow()
    if not session or not call or _ringing_leg(call,now)!=(p.get("uniqueid"),p.get("channel")):
        return False
    extra=call.extra_info or {}
    return bool(session.mode=="relay" and session.state=="ringing"
        and session.ended_at is None and session.expires_at>now
        and session.extension==call.extension==p.get("extension")
        and extra.get("edge_inbound_command_id")==command.command_id
        and extra.get("session_id")==session.session_id
        and extra.get("audiosocket_uuid")==p["audiosocket_uuid"]
        and _extension_allowed(db,business,pbx,uid,session.extension,outbound=False))
