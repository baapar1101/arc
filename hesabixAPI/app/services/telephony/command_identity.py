"""Idempotent enqueue for caller-supplied command request UUIDs.

Reuses the existing unique command_id column; no migration required.
A retry must preserve its request UUID and intent. Legacy callers without a
request UUID retain unique-per-call behavior.
"""
import json
import uuid

from adapters.db.models.telephony import TelephonyCommand
from app.core.responses import ApiError
from app.core.transaction_lock import acquire_transaction_lock


def reserve_command_identity(db, *, business_id, pbx_id, user_id, request_id,
                             command_type, call_id, intent, new_outbound_call=False):
    if new_outbound_call and (command_type!="softphone_bridge_out" or call_id is not None or request_id is None):
        raise ValueError("Invalid new-call identity reservation")
    if request_id is None:
        return str(uuid.uuid4()), None
    try:
        if not isinstance(request_id, str):
            raise ValueError
        request_uuid = str(uuid.UUID(request_id))
    except (ValueError, AttributeError, TypeError):
        raise ApiError("INVALID_COMMAND_REQUEST_ID", "INVALID_COMMAND_REQUEST_ID", http_status=400) from None
    scoped = json.dumps([int(business_id), int(pbx_id), int(user_id), request_uuid], separators=(",", ":"))
    command_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "arc:telephony:command:v1:" + scoped))
    acquire_transaction_lock(db, "telephony:command-id:" + command_id)
    existing = db.query(TelephonyCommand).filter(
        TelephonyCommand.command_id == command_id,
    ).populate_existing().first()
    if existing is not None:
        if (existing.business_id != business_id or existing.pbx_id != pbx_id
                or existing.created_by_user_id != user_id
                or (not new_outbound_call and existing.call_id != call_id)
                or (new_outbound_call and (type(existing.call_id) is not int or existing.call_id<1))
                or existing.command_type != command_type
                or any((existing.payload or {}).get(k) != v for k, v in intent.items())):
            raise ApiError("COMMAND_REQUEST_CONFLICT", "COMMAND_REQUEST_CONFLICT", http_status=409)
    return command_id, existing
