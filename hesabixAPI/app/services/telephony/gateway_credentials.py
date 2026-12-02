"""Fresh credential checks for the unmounted distributed media lifecycle.

Only session API keys are supported in this rehearsal. Do not retain raw
credentials, store credential snapshots in Redis, or accept them from JSON.
Each snapshot is issued by a trusted host after authenticating that role.
"""
from dataclasses import dataclass, field
from datetime import datetime
from hmac import compare_digest

from adapters.db.models.api_key import ApiKey
from adapters.db.models.telephony import TelephonyPbxConnection
from adapters.db.models.user import User
from app.core.auth_dependency import AuthContext, _user_can_access_business
from app.core.security import hash_api_key
from app.services.telephony.gateway_authorization import (
    _denied, require_live_call_binding, require_client_issuer,
    require_connector_issuer, validate_lifecycle_binding,
)
from app.services.telephony.gateway_grants import BridgeFence


def _matches(a, b):
    return (isinstance(a, str) and isinstance(b, str) and bool(a)
            and a.isascii() and b.isascii() and compare_digest(a, b))


@dataclass(frozen=True)
class ClientCredential:
    observation: object
    key_id: int
    key_hash: str = field(repr=False)
    media_ticket_hash: str = field(repr=False)


@dataclass(frozen=True)
class ConnectorCredential:
    observation: object
    token_hash: str = field(repr=False)


def _scope(observation):
    return BridgeFence(observation.business_id, observation.pbx_id,
                       observation.session_id, observation.call_id,
                       observation.user_id, observation.bridge_id)


def _session_key(db, key_id, user_id):
    key = db.get(ApiKey, key_id, populate_existing=True)
    if (not key or key.user_id != user_id or key.key_type != "session"
            or key.revoked_at is not None
            or (key.expires_at is not None and key.expires_at <= datetime.utcnow())):
        raise _denied()
    return key


def capture_client(db, auth_ctx, observation, *, api_key, media_ticket):
    """Authenticated host only. Match the original request's key to fresh DB state."""
    scope = _scope(observation)
    if auth_ctx is None or auth_ctx.get_user_id() != scope.user_id:
        raise _denied()
    key = _session_key(db, auth_ctx.api_key_id, scope.user_id)
    if not _matches(key.key_hash, hash_api_key(api_key)):
        raise _denied()
    user = db.get(User, scope.user_id, populate_existing=True)
    if not user or not user.is_active or not _user_can_access_business(db, scope.user_id, scope.business_id):
        raise _denied()
    fresh = AuthContext(user=user, api_key_id=key.id, business_id=scope.business_id, db=db)
    require_client_issuer(db, fresh, scope, media_ticket=media_ticket)
    session = require_live_call_binding(db, scope)
    return ClientCredential(observation, key.id, key.key_hash, session.media_ticket_hash)


def capture_connector(db, observation, *, connector_token):
    """Independently authenticate the connector; never pass its secret to a client."""
    scope = _scope(observation)
    require_connector_issuer(db, scope, connector_token=connector_token)
    pbx = db.get(TelephonyPbxConnection, scope.pbx_id, populate_existing=True)
    if not pbx or not _matches(pbx.connector_token_hash, hash_api_key(connector_token)):
        raise _denied()
    return ConnectorCredential(observation, pbx.connector_token_hash)


def validate_credentials(db, observation, fence, client, connector):
    """Read fresh rows, bypass cached API-key auth, and compare exact credential generations."""
    from app.core.responses import ApiError

    if client.observation != observation or connector.observation != observation:
        return False
    try:
        key = _session_key(db, client.key_id, observation.user_id)
        if not _matches(key.key_hash, client.key_hash):
            return False
        session = require_live_call_binding(db, fence)
        pbx = db.get(TelephonyPbxConnection, fence.pbx_id, populate_existing=True)
        user = db.get(User, fence.user_id, populate_existing=True)
        if (not pbx or not user or not user.is_active
                or not _matches(session.media_ticket_hash, client.media_ticket_hash)
                or not _matches(pbx.connector_token_hash, connector.token_hash)
                or not _user_can_access_business(db, fence.user_id, fence.business_id)):
            return False
        fresh = AuthContext(user=user, api_key_id=key.id, business_id=fence.business_id, db=db)
        return validate_lifecycle_binding(db, fresh, observation, fence)
    except ApiError:
        return False
