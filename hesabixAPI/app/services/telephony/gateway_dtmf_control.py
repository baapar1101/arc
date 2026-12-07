"""Opt-in, single-digit DTMF for a physically observed relay bridge.

A DB reservation is not a PBX effect. Poll independently checks the exact
fence on the dedicated TLS Redis primary; the connector checks physical
identity again. None of these checks makes Redis and AMI one transaction.
"""
from datetime import datetime, timedelta
from hmac import compare_digest
import uuid

from app.services.telephony.gateway_grants import BridgeFence, _REMAINING
from app.services.telephony.gateway_inbound_control import _header
from app.services.telephony.gateway_outbound_control import _extension_allowed, _policy as _outbound_policy


def parse_dtmf(payload):
    if not isinstance(payload,dict) or set(payload)!={"session_id","request_id","digit"}:
        raise ValueError("Invalid DTMF request")
    for key in ("session_id","request_id"):
        if not isinstance(payload[key],str) or str(uuid.UUID(payload[key]))!=payload[key]:
            raise ValueError("Invalid UUID")
    digit=payload["digit"]
    if not isinstance(digit,str) or len(digit)!=1 or digit not in "0123456789*#ABCD":
        raise ValueError("Invalid digit")
    return payload


def _policy(pbx,business):
    return bool(pbx and pbx.is_active and pbx.business_id==business
        and (pbx.settings or {}).get("arc_edge_dtmf_enabled") is True
        and ((pbx.settings or {}).get("softphone") or {}).get("relay_enabled",True) is True)


def _same(a,b):
    return isinstance(a,str) and isinstance(b,str) and a.isascii() and b.isascii() and bool(a) and compare_digest(a,b)


def _binding(db,business,pbx,uid,sid,call_id,node,tunnel,audio,*,pbx_row,key_id):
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
            or not _extension_allowed(db,business,pbx,uid,session.extension,outbound=call.direction=="outbound")):
        return None
    extra=call.extra_info or {}
    if extra.get("session_id")!=sid or extra.get("audiosocket_uuid")!=audio:
        return None
    if call.direction=="outbound":
        # No database channel (including dest_channel or LinkedID) is an
        # execution target. Only the exact original edge Originate can bind
        # the connector's local, live far-end evidence.
        settings=pbx_row.settings or {}
        policy=_outbound_policy(pbx_row)
        if (settings.get("arc_edge_dtmf_outbound_enabled") is not True
                or not policy or settings.get("arc_edge_dtmf_outbound_context")!=policy[0]
                or not extra.get("edge_outbound_command_id")):
            return None
        source=db.query(TelephonyCommand).filter_by(command_id=extra["edge_outbound_command_id"],
            business_id=business,pbx_id=pbx,created_by_user_id=uid,call_id=call_id,
            command_type="softphone_bridge_out",status="acked").populate_existing().first()
        if not source or (source.result_payload or {}).get("dispatch_state")!="ami_confirmed":
            return None
        p=source.payload or {}
        if (type(p.get("edge_control_version")) is not int or p["edge_control_version"]!=1
                or type(p.get("edge_key_id")) is not int or p["edge_key_id"]!=key_id
                or type(p.get("call_id")) is not int or p["call_id"]!=call_id
                or p.get("session_id")!=sid or p.get("audiosocket_uuid")!=audio
                or p.get("extension")!=session.extension or p.get("destination")!=call.to_number_raw
                or p.get("audiosocket_host")!="127.0.0.1"
                or (p.get("context"),p.get("audiosocket_port"),p.get("timeout_ms"))!=policy):
            return None
        return session,{"dtmf_direction":"outbound","source_command_id":source.command_id}
    channel,uniqueid=extra.get("channel"),call.asterisk_uniqueid
    if (not _header(channel) or "/" not in channel or not _header(uniqueid)
            or not extra.get("edge_inbound_command_id")):
        return None
    answer=db.query(TelephonyCommand).filter_by(command_id=extra["edge_inbound_command_id"],
        business_id=business,pbx_id=pbx,created_by_user_id=uid,call_id=call_id,
        command_type="softphone_bridge_in",status="acked").populate_existing().first()
    if not answer or (answer.result_payload or {}).get("dispatch_state")!="ami_confirmed":
        return None
    p=answer.payload or {}
    if (type(p.get("edge_control_version")) is not int or p["edge_control_version"]!=1
            or type(p.get("edge_key_id")) is not int or p["edge_key_id"]!=key_id
            or type(p.get("call_id")) is not int or p["call_id"]!=call_id
            or p.get("session_id")!=sid
            or p.get("audiosocket_uuid")!=audio or p.get("channel")!=channel
            or p.get("uniqueid")!=uniqueid):
        return None
    return session,{"channel":channel,"uniqueid":uniqueid}


def _response(cmd,replayed):
    return {"accepted":True,"command_id":cmd.command_id,"command_status":cmd.status,
        "session_id":cmd.payload["session_id"],"replayed":replayed,
        "ami_confirmed":cmd.status=="acked" and (cmd.result_payload or {}).get("dispatch_state")=="ami_confirmed"}


def enqueue_dtmf(factory,business,pbx,api_key,node,tunnel_id,connector_digest,pinned,payload,
                 *,call_id,observation,fence,bridge_busy=False):
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonyCommand,TelephonyPbxConnection
    from app.services.telephony.gateway_control_status import _authorize
    from app.services.telephony.command_identity import reserve_command_identity
    from app.core.responses import ApiError
    parse_dtmf(payload)
    sid=payload["session_id"]
    if type(call_id) is not int or not 1<=call_id<=2147483647:
        return 400,None
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if not identity or not pinned or pinned[:3]!=identity:
            return 403,None
        uid,kid,_=identity
        if (not bridge_busy or not isinstance(fence,BridgeFence)
                or (fence.business_id,fence.pbx_id,fence.session_id,fence.call_id,fence.user_id)!=(business,pbx,sid,call_id,uid)
                or (observation.business_id,observation.pbx_id,observation.session_id,
                    observation.call_id,observation.user_id)!=(business,pbx,sid,call_id,uid)):
            return 409,None
        row=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
        if not _policy(row,business) or not _same(connector_digest,row.connector_token_hash):
            return 403,None
        binding=_binding(db,business,pbx,uid,sid,call_id,node,tunnel_id,observation.audio_uuid,
            pbx_row=row,key_id=kid)
        if not binding:
            return 409,None
        session,target=binding
        if not _same(pinned[3],session.media_ticket_hash):
            return 403,None
        intent={"session_id":sid,"digit":payload["digit"],"edge_control_version":1,
            "edge_key_id":kid,"call_id":call_id,"bridge_id":observation.bridge_id,
            "audiosocket_uuid":observation.audio_uuid,**target,
            "edge_fence":fence.value,"edge_node":node,"edge_tunnel_id":tunnel_id}
        try:
            cid,existing=reserve_command_identity(db,business_id=business,pbx_id=pbx,user_id=uid,
                request_id=payload["request_id"],command_type="softphone_dtmf",call_id=call_id,intent=intent)
        except ApiError as exc:
            return exc.status_code,None
        if existing:
            return 200,_response(existing,True)
        if db.query(TelephonyCommand.id).filter_by(business_id=business,pbx_id=pbx,
                call_id=call_id,command_type="softphone_edge_hangup").first():
            return 409,None
        now=datetime.utcnow()
        # One outstanding digit per call. An uncertain sent digit is never
        # replaced; expired unsent reservations have no PBX effect.
        if db.query(TelephonyCommand.id).filter_by(business_id=business,pbx_id=pbx,
                call_id=call_id,command_type="softphone_dtmf",status="sent").first():
            return 409,None
        if db.query(TelephonyCommand.id).filter_by(business_id=business,pbx_id=pbx,
                call_id=call_id,command_type="softphone_dtmf",status="pending"
                ).filter(TelephonyCommand.expires_at>now).first():
            return 409,None
        cmd=TelephonyCommand(business_id=business,pbx_id=pbx,command_id=cid,
            command_type="softphone_dtmf",payload={**intent,"type":"softphone_dtmf"},
            status="pending",created_by_user_id=uid,call_id=call_id,created_at=now,
            expires_at=now+timedelta(seconds=5))
        db.add(cmd)
        db.flush()
        result=_response(cmd,False)
        db.commit()
        return 200,result


def _fence_current(fence):
    """Bounded synchronous check for the existing synchronous connector poll."""
    from redis import Redis
    from redis.retry import Retry
    from redis.backoff import NoBackoff
    from app.core.settings import get_settings
    from app.core.managed_redis import managed_media_redis_endpoint
    client=None
    try:
        settings=get_settings()
        host,port,user,password=managed_media_redis_endpoint(settings)
        client=Redis(host=host,port=port,username=user or None,password=password,
            db=0,ssl=True,ssl_cert_reqs="required",ssl_check_hostname=True,
            ssl_ca_certs=settings.arc_redis_ssl_root_cert,decode_responses=True,
            socket_connect_timeout=.5,socket_timeout=.5,retry=Retry(NoBackoff(),0),
            retry_on_timeout=False,health_check_interval=0)
        return client.eval(_REMAINING,1,fence.key,fence.value)>1000
    except Exception:
        return False
    finally:
        if client is not None:
            client.close()


def authorize_dtmf_poll(db,command,pbx_row):
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonyPbxConnection
    from app.services.telephony.gateway_control_status import _authorize_key
    p=command.payload or {}
    business,pbx,uid=command.business_id,command.pbx_id,command.created_by_user_id
    try:
        if (command.command_type!="softphone_dtmf" or type(p.get("edge_control_version")) is not int
                or p["edge_control_version"]!=1 or type(p.get("edge_key_id")) is not int
                or type(p.get("call_id")) is not int or p["call_id"]!=command.call_id
                or (business,pbx)!=(pbx_row.business_id,pbx_row.id)):
            return False
        parse_dtmf({"session_id":p["session_id"],"request_id":command.command_id,"digit":p["digit"]})
        for name in ("bridge_id","audiosocket_uuid"):
            if str(uuid.UUID(p[name]))!=p[name]:
                return False
        fence=BridgeFence.parse(p["edge_fence"])
        if (fence.business_id,fence.pbx_id,fence.session_id,fence.call_id,fence.user_id)!=(
                business,pbx,p["session_id"],command.call_id,uid):
            return False
        if not p.get("edge_node") or not p.get("edge_tunnel_id"):
            return False
    except (ValueError,TypeError,KeyError,AttributeError):
        return False
    auth=_authorize_key(db,business,pbx,db.get(ApiKey,p["edge_key_id"],populate_existing=True))
    fresh=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
    if not auth or auth[0]!=uid or not _policy(fresh,business):
        return False
    binding=_binding(db,business,pbx,uid,p["session_id"],command.call_id,p["edge_node"],
        p["edge_tunnel_id"],p["audiosocket_uuid"],pbx_row=fresh,key_id=p["edge_key_id"])
    # The target representation is mutually exclusive; never permit a
    # queued outbound digit to smuggle a channel or downgrade to inbound.
    target={k:p[k] for k in ("dtmf_direction","source_command_id","channel","uniqueid") if k in p}
    from adapters.db.models.telephony import TelephonyCommand
    if db.query(TelephonyCommand.id).filter_by(business_id=business,pbx_id=pbx,
            call_id=command.call_id,command_type="softphone_edge_hangup").first():
        return False
    return bool(binding and binding[1]==target
        and _fence_current(fence) and command.expires_at is not None
        and command.expires_at>datetime.utcnow())
