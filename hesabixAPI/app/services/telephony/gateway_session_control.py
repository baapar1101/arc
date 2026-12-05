"""Scoped session mutations and explicitly opted-in outbound enqueue.

All DB effects use fresh session-key authorization in one bounded worker.
The hub and registry are accessed only by the ASGI owner loop.
"""
import asyncio
import json
import secrets
from datetime import datetime,timedelta
from hmac import compare_digest
import uuid

from starlette.responses import JSONResponse
from starlette.routing import Route
from app.services.telephony.gateway_control_status import _authorize


def _create(factory,business,pbx,api_key,node,tunnel_id,payload):
    """Transactional capacity check; never replace an existing session.

    Lock the scoped PBX row to serialize creations on this staging host.
    Legacy writers must not share this scope during qualification.
    """
    from sqlalchemy import text,or_
    from adapters.db.models.telephony import (TelephonyPbxConnection,TelephonySoftphoneSession,
        TelephonyUserExtension,TelephonyExtension,TelephonyCall,TelephonyCommand)
    from app.core.security import hash_api_key
    from app.services.telephony.softphone_service import (
        ACTIVE_SESSION_STATES,MEDIA_PROFILE_PCM_WS_V1,session_to_dict,
        softphone_settings_from_pbx,softphone_devices_config,
    )
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if identity is None:
            return 403,None
        uid,kid,digest=identity
        pbx_row=db.query(TelephonyPbxConnection).filter_by(id=pbx,business_id=business,is_active=True
            ).populate_existing().with_for_update().first()
        if pbx_row is None:
            return 403,None
        link=db.query(TelephonyUserExtension).filter_by(business_id=business,user_id=uid
            ).order_by(TelephonyUserExtension.is_primary.desc(),TelephonyUserExtension.id.asc()
            ).populate_existing().with_for_update().first()
        if not link or link.pbx_id!=pbx or link.endpoint_mode!="relay":
            return 403,None
        extension=db.query(TelephonyExtension).filter_by(id=link.extension_id,business_id=business,
            pbx_id=pbx,is_active=True).populate_existing().with_for_update().first()
        if extension is None or not extension.extension:
            return 403,None
        soft=softphone_settings_from_pbx(pbx_row)
        if soft.get("relay_enabled") is not True:
            return 403,None
        limit=min(4,int(soft.get("max_concurrent_softphone_sessions") or 4))
        if limit<1:
            return 403,None
        now=datetime.utcnow()
        active=db.query(TelephonySoftphoneSession).filter(
            TelephonySoftphoneSession.business_id==business,
            TelephonySoftphoneSession.pbx_id==pbx,
            TelephonySoftphoneSession.ended_at.is_(None),
            TelephonySoftphoneSession.state.in_(ACTIVE_SESSION_STATES),
            or_(TelephonySoftphoneSession.expires_at>now,
                TelephonySoftphoneSession.state.in_(("ringing","in_call")),
                TelephonySoftphoneSession.call_id.is_not(None)))
        if active.filter(or_(TelephonySoftphoneSession.user_id==uid,
                TelephonySoftphoneSession.extension==extension.extension)).first() is not None:
            return 409,None
        if active.count()>=limit:
            return 429,None
        # Every creation must reject unresolved calls and outstanding
        # PBX commands, even when recover_from is omitted.
        if db.query(TelephonyCall.id).filter(
                TelephonyCall.business_id==business,TelephonyCall.pbx_id==pbx,
                or_(TelephonyCall.assigned_user_id==uid,TelephonyCall.extension==extension.extension),
                or_(TelephonyCall.ended_at.is_(None),
                    TelephonyCall.status.notin_(("completed","missed","busy","failed","cancelled")))).first():
            return 409,None
        if db.query(TelephonyCommand.id).filter(
                TelephonyCommand.business_id==business,TelephonyCommand.pbx_id==pbx,
                TelephonyCommand.created_by_user_id==uid,
                or_(TelephonyCommand.status.in_(("pending","sent")),
                    TelephonyCommand.result_payload["dispatch_state"].as_string()=="delivery_uncertain")).first():
            return 409,None
        recovery=payload.get("recover_from")
        owner=payload.get("session_owner","foreground")
        if owner not in ("foreground","android_background"):
            return 400,None
        if owner=="android_background" and (
                not recovery or (pbx_row.settings or {}).get("arc_edge_android_background_enabled") is not True):
            return 403,None
        if recovery is not None:
            # A fresh generation, never a ticket/bridge handoff. Recovery is
            # limited to a conclusively ended, previously idle session.
            previous=db.query(TelephonySoftphoneSession).filter_by(session_id=recovery,
                business_id=business,pbx_id=pbx,user_id=uid,extension=extension.extension
                ).populate_existing().with_for_update().first()
            prior_owner=(previous.client_info or {}).get("edge_session_owner","foreground") if previous else None
            # An explicitly deleted idle session is eligible only for an
            # owner change, never ordinary same-owner recovery.
            terminal=bool(previous and (previous.end_reason=="ws_disconnect" or
                (previous.end_reason=="api_delete" and prior_owner!=owner
                 and prior_owner in ("foreground","android_background"))))
            if (not previous or previous.mode!="relay" or previous.state!="ended"
                    or previous.ended_at is None or not terminal
                    or previous.call_id is not None
                    or (previous.client_info or {}).get("edge_recovery_consumed")):
                return 409,None
            # Ringing calls not yet bound to a session and unknown command
            # outcomes must also block recovery. No guessing from UI state.
            if db.query(TelephonyCall.id).filter(
                    TelephonyCall.business_id==business,TelephonyCall.pbx_id==pbx,
                    or_(TelephonyCall.assigned_user_id==uid,TelephonyCall.extension==extension.extension),
                    or_(TelephonyCall.ended_at.is_(None),
                        TelephonyCall.status.in_(("ringing","answered")))).first():
                return 409,None
            if db.query(TelephonyCommand.id).filter(
                    TelephonyCommand.business_id==business,TelephonyCommand.pbx_id==pbx,
                    TelephonyCommand.payload["session_id"].as_string()==recovery).first():
                return 409,None
            # Atomically spend the previous identity alongside fresh creation.
            previous.client_info={**(previous.client_info or {}),"edge_recovery_consumed":True}
        ticket="hsx_media_"+secrets.token_urlsafe(24)
        from app.services.telephony.gateway_hangup_control import _generation
        generation=_generation(digest,hash_api_key(ticket),pbx_row.connector_token_hash)
        if not generation:
            return 403,None
        row=TelephonySoftphoneSession(session_id=str(uuid.uuid4()),
            business_id=business,pbx_id=pbx,user_id=uid,extension=extension.extension,
            mode="relay",state="creating",media_ticket_hash=hash_api_key(ticket),
            media_ticket_prefix=ticket[:16],media_edge_node=node,connector_tunnel_id=tunnel_id,
            ice_policy="relay_first",client_info={**payload.get("client_info",{}),
                "edge_handshake_generation":generation,"edge_handshake_key_id":kid,
                "edge_session_owner":owner,
                **({"edge_recovered_from":recovery} if recovery else {})},
            last_heartbeat_at=now,expires_at=now+timedelta(minutes=2),
            created_at=now,updated_at=now)
        db.add(row)
        db.flush()
        result={"session":session_to_dict(row),"media_ticket":ticket,
            "ws_path":"/ws/telephony/softphone","media_profile":MEDIA_PROFILE_PCM_WS_V1,
            "devices_config":softphone_devices_config(db,business,pbx_row),
            "health":{"ok":True,"endpoint_mode":"relay","pbx_id":pbx,
                "ws_client_connected":False,"process_role":"media_edge"}}
        db.commit()
        return 200,result


def claim_private_handshake(factory,business,pbx,api_key,media_ticket,sid,node,tunnel_id,connector_digest,
                            *,owner="foreground"):
    """Consume creating state once, under a DB row lock before socket admission."""
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonySoftphoneSession,TelephonyPbxConnection
    from app.services.telephony.gateway_credentials import snapshot_client_handshake
    from app.services.telephony.gateway_hangup_control import _generation,_same
    from app.services.telephony.gateway_outbound_control import _extension_allowed
    from app.core.security import hash_api_key
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        identity=_authorize(db,business,pbx,api_key)
        if not identity:
            return None
        uid,kid,digest=identity
        row=db.query(TelephonySoftphoneSession).filter_by(session_id=sid,business_id=business,
            pbx_id=pbx,user_id=uid).populate_existing().with_for_update().first()
        pbx_row=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
        if (not row or not pbx_row or row.mode!="relay" or row.state!="creating"
                or row.ended_at is not None or row.call_id is not None
                or row.expires_at<=datetime.utcnow() or row.media_edge_node!=node
                or row.connector_tunnel_id!=tunnel_id
                or not _same(connector_digest,pbx_row.connector_token_hash)
                or not _same(row.media_ticket_hash,hash_api_key(media_ticket))
                or not _extension_allowed(db,business,pbx,uid,row.extension,outbound=False)):
            return None
        info=row.client_info or {}
        if (owner not in ("foreground","android_background")
                or info.get("edge_session_owner","foreground")!=owner
                or (owner=="android_background" and
                    (pbx_row.settings or {}).get("arc_edge_android_background_enabled") is not True)
                or info.get("edge_handshake_key_id")!=kid
                or not _same(info.get("edge_handshake_generation"),
                    _generation(digest,row.media_ticket_hash,pbx_row.connector_token_hash))):
            return None
        snapshot=snapshot_client_handshake(db,row,api_key=api_key,media_ticket=media_ticket)
        extension=row.extension
        row.state="registered"
        row.updated_at=datetime.utcnow()
        db.commit()
        return snapshot,extension,uid


def end_private_socket(factory,business,pbx,uid,sid,reason):
    """Exact scoped terminal transition; preserve original terminal record."""
    from sqlalchemy import text
    from adapters.db.models.telephony import TelephonySoftphoneSession
    with factory() as db:
        db.execute(text("SET LOCAL statement_timeout = '750ms'"))
        db.execute(text("SET LOCAL lock_timeout = '250ms'"))
        row=db.query(TelephonySoftphoneSession).filter_by(session_id=sid,business_id=business,
            pbx_id=pbx,user_id=uid).populate_existing().with_for_update().first()
        if row and row.mode=="relay" and row.ended_at is None:
            row.state="ended"
            row.ended_at=datetime.utcnow()
            row.end_reason=reason
            row.updated_at=row.ended_at
            db.commit()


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
            if (row.client_info or {}).get("edge_session_owner")=="android_background":
                from adapters.db.models.telephony import TelephonyPbxConnection
                pbx_row=db.get(TelephonyPbxConnection,pbx,populate_existing=True)
                if (not pbx_row or (pbx_row.settings or {}).get("arc_edge_android_background_enabled") is not True
                        or row.state!="registered" or row.call_id is not None):
                    return 409,None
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
        sid=request.path_params.get("session_id")
        dtmf="call_id" in request.path_params and request.url.path.endswith("/dtmf")
        hangup="call_id" in request.path_params and request.url.path.endswith("/hangup")
        inbound="call_id" in request.path_params and not dtmf and not hangup
        outbound=request.url.path.endswith("/calls") and not inbound and not dtmf and not hangup
        dispatch=outbound or inbound or dtmf or hangup
        creating=sid is None and not dispatch
        try:
            if (sid is not None and str(uuid.UUID(sid))!=sid) or request.query_params:
                raise ValueError
        except ValueError:
            return reply(400,{"error":"invalid_request"})
        # Bound the request stream before invoking any DB effect.
        # Creation accepts only relay mode and bounded client metadata.
        body=bytearray()
        try:
            async with asyncio.timeout(2):
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body)>(4096 if creating or dispatch else 64):
                        return reply(413,{"error":"invalid_request"})
        except Exception:
            return reply(400,{"error":"invalid_request"})
        payload={}
        if creating or dispatch:
            try:
                def unique(pairs):
                    result=dict(pairs)
                    if len(result)!=len(pairs):
                        raise ValueError
                    return result
                payload=json.loads(bytes(body) or b"{}",object_pairs_hook=unique,
                    parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                if outbound:
                    from app.services.telephony.gateway_outbound_control import parse_outbound
                    parse_outbound(payload)
                    sid=payload["session_id"]
                elif dtmf:
                    from app.services.telephony.gateway_dtmf_control import parse_dtmf
                    parse_dtmf(payload)
                    sid=payload["session_id"]
                elif hangup:
                    from app.services.telephony.gateway_hangup_control import parse_hangup
                    parse_hangup(payload)
                    sid=payload["session_id"]
                elif inbound:
                    from app.services.telephony.gateway_inbound_control import parse_inbound
                    parse_inbound(payload)
                    sid=payload["session_id"]
                elif (not isinstance(payload,dict) or set(payload)-{"mode","client_info","recover_from","session_owner"}
                        or payload.get("mode","relay")!="relay"
                        or payload.get("session_owner","foreground") not in ("foreground","android_background")
                        or not isinstance(payload.get("client_info",{}),dict)
                        or any(k.startswith("edge_") for k in payload.get("client_info",{}))):
                    raise ValueError
                elif "recover_from" in payload:
                    previous=payload["recover_from"]
                    if not isinstance(previous,str) or str(uuid.UUID(previous))!=previous:
                        raise ValueError
            except (ValueError,UnicodeError,RecursionError):
                return reply(400,{"error":"invalid_request"})
        elif bytes(body).strip() not in (b"",b"{}"):
            return reply(400,{"error":"invalid_request"})
        if busy:
            return reply(429,{"error":"busy"})
        if not runtime.ready or not registry.applies(business,pbx):
            return reply(503,{"error":"unavailable"})
        action="inbound" if inbound else ("outbound" if outbound else ("create" if creating else ("end" if request.method=="DELETE" else "heartbeat")))
        tunnel=None
        connector_digest=None
        if creating or dispatch:
            if not registry.connector_ready():
                return reply(503,{"error":"unavailable"})
            tunnel,connector_snapshot=registry._connector
            connector_digest=connector_snapshot.token_hash
        item=registry._clients.get(sid)
        pinned=None
        link=None
        if item and runtime.hub.get_client(sid) is item[0]:
            link,snapshot=item
            pinned=(snapshot.user_id,snapshot.key_id,snapshot.key_hash,snapshot.media_ticket_hash)
        if dispatch and link is None:
            return reply(409,{"error":"session_changed"})
        if dispatch and link.session_owner!="foreground":
            return reply(403,{"error":"background_presence_only"})
        bridge_busy=bool(link and (link.bridge_id or link.active_call_id))
        busy=True

        async def operation():
            nonlocal busy
            try:
                if dispatch:
                    if dtmf or hangup:
                        from app.services.telephony.gateway_dtmf_control import enqueue_dtmf
                        from app.services.telephony.gateway_hangup_control import enqueue_hangup
                        call_id=request.path_params["call_id"]
                        capture=runtime.hub.capture_active_bridge(sid)
                        if not capture or capture[1] is not link or capture[2] is not tunnel or capture[0].call_id!=call_id:
                            return reply(409,{"error":"bridge_changed"})
                        matches=[(host,handle) for host,handle in runtime._handles.values()
                            if handle.observation==capture[0] and runtime.handle_for(host) is handle
                            and host.client.key_id==pinned[1] and host.capture[1] is link
                            and host.capture[2] is tunnel and host.capture[3] is capture[3]]
                        if len(matches)!=1:
                            return reply(409,{"error":"bridge_changed"})
                        host,handle=matches[0]
                        if not await host.coordinator.confirm_current(handle):
                            return reply(409,{"error":"bridge_changed"})
                        ttl=await runtime.store.remaining_bundle_ms([handle.fence])
                        if not ttl or ttl[0]<=1000 or not runtime.hub.active_bridge_capture_is_current(capture):
                            return reply(409,{"error":"bridge_changed"})
                        enqueue=enqueue_hangup if hangup else enqueue_dtmf
                        options={"call_id":call_id,"observation":capture[0],"fence":handle.fence}
                    elif inbound:
                        from app.services.telephony.gateway_inbound_control import enqueue_inbound
                        enqueue=enqueue_inbound
                        options={"call_id":request.path_params["call_id"]}
                    else:
                        from app.services.telephony.gateway_outbound_control import enqueue_outbound
                        enqueue=enqueue_outbound
                        options={}
                    code,value=await asyncio.to_thread(enqueue,registry.session_factory,
                        business,pbx,key,runtime.hub.node_id,tunnel.tunnel_id,connector_digest,pinned,payload,
                        bridge_busy=bridge_busy,**options)
                    if code!=200:
                        return reply(code,{"error":"denied"})
                    if (not runtime.ready or not registry.connector_ready()
                            or registry._connector[0] is not tunnel
                            or runtime.hub.get_client(sid) is not link
                            or ((dtmf or hangup) and (runtime.handle_for(host) is not handle
                                or not runtime.hub.active_bridge_capture_is_current(capture)))):
                        return reply(503,{"error":"command_state_unconfirmed"})
                    return reply(200,{"success":True,"data":value})
                if creating:
                    previous=payload.get("recover_from")
                    if previous is not None and runtime.hub.get_client(previous) is not None:
                        return reply(409,{"error":"session_changed"})
                    code,value=await asyncio.to_thread(_create,registry.session_factory,
                        business,pbx,key,runtime.hub.node_id,tunnel.tunnel_id,payload)
                    if code!=200:
                        return reply(code,{"error":"denied"})
                    if (not runtime.ready or not registry.connector_ready()
                            or registry._connector[0] is not tunnel):
                        # Ticket was never disclosed. A creating reservation
                        # expires in two minutes; do not retry/replace it.
                        return reply(503,{"error":"session_state_unconfirmed"})
                    return reply(200,{"success":True,"data":value})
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

    base="/api/v1/telephony/business/{business_id:int}/softphone/sessions"
    return [Route(base,change,methods=["POST"]),
            Route(base.removesuffix("/sessions")+"/calls",change,methods=["POST"]),
            Route(base.removesuffix("/sessions")+"/calls/{call_id:int}/answer",change,methods=["POST"]),
            Route(base.removesuffix("/sessions")+"/calls/{call_id:int}/dtmf",change,methods=["POST"]),
            Route(base.removesuffix("/sessions")+"/calls/{call_id:int}/hangup",change,methods=["POST"]),
            Route(base+"/{session_id}/heartbeat",change,methods=["POST"]),
            Route(base+"/{session_id}",change,methods=["DELETE"])]
