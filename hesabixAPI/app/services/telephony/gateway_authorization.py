"""Read-only ARC authorization checks for the unmounted media grant issuer.

Do not create a bridge fence from a request body. A trusted lifecycle
coordinator must supply the currently authorized fence. Host must enforce
authentication on every issuance and arrange revocation on call/session end.
"""
from datetime import datetime

from adapters.db.models.telephony import TelephonyCall, TelephonyPbxConnection, TelephonySoftphoneSession
from adapters.db.models.user import User
from app.core.responses import ApiError
from app.core.telephony_plugin_dependency import check_telephony_plugin_active
from app.services.telephony.telephony_access import has_telephony_perm, is_business_member, require_call_in_scope
from app.services.telephony import softphone_service, telephony_service


def _denied():
    return ApiError("MEDIA_GRANT_DENIED", "MEDIA_GRANT_DENIED", http_status=403)


def require_live_call_binding(db, fence):
    """Verify the exact server-owned call/session relation; no DB writes."""
    session = db.query(TelephonySoftphoneSession).filter(
        TelephonySoftphoneSession.session_id == fence.session_id,
        TelephonySoftphoneSession.business_id == fence.business_id,
        TelephonySoftphoneSession.pbx_id == fence.pbx_id,
        TelephonySoftphoneSession.user_id == fence.user_id,
        TelephonySoftphoneSession.call_id == fence.call_id,
    ).populate_existing().first()
    call = db.query(TelephonyCall).filter(
        TelephonyCall.id == fence.call_id,
        TelephonyCall.business_id == fence.business_id,
        TelephonyCall.pbx_id == fence.pbx_id,
        TelephonyCall.assigned_user_id == fence.user_id,
    ).populate_existing().first()
    pbx = db.get(TelephonyPbxConnection, fence.pbx_id, populate_existing=True)
    user = db.get(User, fence.user_id, populate_existing=True)
    if (not session or session.mode != "relay" or session.state not in ("ringing", "in_call")
            or (session.client_info or {}).get("edge_session_owner","foreground")!="foreground"
            or session.ended_at is not None or session.expires_at <= datetime.utcnow()
            or not call or call.status not in ("ringing", "answered") or call.ended_at is not None
            or not pbx or pbx.business_id != fence.business_id or not pbx.is_active
            or not user or not user.is_active
            or not is_business_member(db, fence.business_id, fence.user_id)
            or not check_telephony_plugin_active(db, fence.business_id)):
        raise _denied()
    return session


def require_client_issuer(db, auth_ctx, fence, *, media_ticket):
    """Caller must use the existing authenticated ARC AuthContext dependency."""
    if (auth_ctx is None or auth_ctx.get_user_id() != fence.user_id
            or not has_telephony_perm(auth_ctx, db, fence.business_id, "softphone")):
        raise _denied()
    session = require_live_call_binding(db, fence)
    checked = softphone_service.get_session_by_ticket(db, fence.session_id, media_ticket)
    if checked.id != session.id:
        raise _denied()
    require_call_in_scope(db, auth_ctx, fence.business_id, fence.call_id)
    return "client"


def require_connector_issuer(db, fence, *, connector_token):
    """Connector must be authorized for the exact PBX and active call binding."""
    require_live_call_binding(db, fence)
    pbx = telephony_service.authenticate_connector(
        db, token=connector_token, business_id=fence.business_id, pbx_id=fence.pbx_id)
    if pbx.id != fence.pbx_id or pbx.business_id != fence.business_id:
        raise _denied()
    return "tunnel"


def validate_lifecycle_binding(db, auth_ctx, observation, fence):
    """Fresh DB-side lifecycle check; the host must also check media evidence.

    auth_ctx must be freshly authenticated, not a cached permission snapshot.
    No database transaction is retained during Redis or WebSocket I/O.
    """
    if (observation.business_id, observation.pbx_id, observation.session_id,
            observation.call_id, observation.user_id) != (
            fence.business_id, fence.pbx_id, fence.session_id, fence.call_id, fence.user_id):
        return False
    try:
        if (auth_ctx is None or auth_ctx.get_user_id() != fence.user_id
                or not has_telephony_perm(auth_ctx, db, fence.business_id, "softphone")):
            return False
        require_live_call_binding(db, fence)
        require_call_in_scope(db, auth_ctx, fence.business_id, fence.call_id)
        return True
    except ApiError:
        return False
