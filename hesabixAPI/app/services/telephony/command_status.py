"""Read-only hangup observation; never issues PBX actions or changes call state."""
from datetime import datetime

from adapters.db.models.telephony import TelephonyCommand
from app.core.responses import ApiError
from app.services.telephony.telephony_access import require_call_in_scope


def describe_hangup(command, call, *, now=None):
    now = now or datetime.utcnow()
    dispatch = command.status
    if dispatch == "pending" and command.expires_at and command.expires_at <= now:
        dispatch = "expired"
    elif dispatch == "sent" and command.expires_at and command.expires_at <= now:
        dispatch = "delivery_uncertain"
    result = command.result_payload or {}
    confirmed = dispatch == "acked" and result.get("dispatch_state") == "ami_confirmed"
    ended = call.ended_at is not None and call.status in (
        "completed", "missed", "busy", "failed", "cancelled",
    )
    return {
        "command_id": command.command_id,
        "call_id": call.id,
        "dispatch_status": dispatch,
        "ami_confirmed": confirmed,
        "call_end_recorded": ended,
        "call_status": call.status,
        # Existing call events are not proof that every PBX leg has ended.
        "pbx_termination_verified": False,
    }


def read_hangup_status(db, auth_ctx, business_id, call_id, command_id):
    call = require_call_in_scope(db, auth_ctx, business_id, call_id)
    command = db.query(TelephonyCommand).filter(
        TelephonyCommand.business_id == business_id,
        TelephonyCommand.pbx_id == call.pbx_id,
        TelephonyCommand.call_id == call.id,
        TelephonyCommand.command_id == command_id,
        TelephonyCommand.command_type == "hangup",
        TelephonyCommand.created_by_user_id == auth_ctx.get_user_id(),
    ).populate_existing().first()
    if command is None:
        raise ApiError("COMMAND_NOT_FOUND", "COMMAND_NOT_FOUND", http_status=404)
    return describe_hangup(command, call)
