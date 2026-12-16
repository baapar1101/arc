"""رضایت صاحب تیکت برای خواندن دادهٔ کسب‌وکار توسط AI پشتیبانی."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session, joinedload

from adapters.db.models.business import Business
from adapters.db.models.support.ticket import Ticket
from adapters.db.models.support.ticket_business_grant import (
    GRANT_STATUS_ACTIVE,
    GRANT_STATUS_DENIED,
    GRANT_STATUS_PENDING,
    GRANT_STATUS_REVOKED,
    LIVE_GRANT_STATUSES,
    TicketBusinessGrant,
)
from app.core.auth_dependency import _user_can_access_business
from app.core.responses import ApiError
from app.services.ai.ai_channel_policy import CHANNEL_TICKET_READ_TOOLS
from app.services.support.ticket_access_service import TicketAccessService
from app.services.support.ticket_event_service import TicketEventService

PENDING_TTL = timedelta(days=7)
DEFAULT_GRANT_SCOPES = sorted(CHANNEL_TICKET_READ_TOOLS)


def default_scopes() -> list[str]:
    return list(DEFAULT_GRANT_SCOPES)


def _now() -> datetime:
    return datetime.utcnow()


def _normalize_scopes(scopes: Optional[list[str]]) -> list[str]:
    allowed = set(CHANNEL_TICKET_READ_TOOLS)
    if not scopes:
        return default_scopes()
    cleaned = []
    seen: set[str] = set()
    for name in scopes:
        text = str(name or "").strip()
        if not text or text not in allowed or text in seen:
            continue
        seen.add(text)
        cleaned.append(text)
    if not cleaned:
        raise ApiError("BUSINESS_ACCESS_DENIED", "BUSINESS_ACCESS_DENIED", http_status=400)
    return cleaned


def list_owner_business_briefs(db: Session, user_id: int) -> list[dict[str, Any]]:
    from app.services.business_service import get_user_businesses

    payload = get_user_businesses(
        db,
        user_id,
        {"take": 100, "skip": 0, "sort_by": "name", "sort_desc": False},
        include_deleted_for_owner=False,
    )
    briefs: list[dict[str, Any]] = []
    for item in payload.get("items") or []:
        if not isinstance(item, dict) or item.get("deleted_at"):
            continue
        try:
            bid = int(item["id"])
        except (KeyError, TypeError, ValueError):
            continue
        briefs.append({"id": bid, "name": str(item.get("name") or "")})
    return briefs


def grant_to_dict(
    grant: Optional[TicketBusinessGrant],
    *,
    include_candidates: bool = False,
    candidates: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "grant": None,
        "status": None,
        "business_id": None,
        "business_name": None,
        "scopes": [],
        "can_read": False,
    }
    if grant is not None:
        business = getattr(grant, "business", None)
        data.update(
            {
                "grant": {
                    "id": grant.id,
                    "ticket_id": grant.ticket_id,
                    "business_id": grant.business_id,
                    "business_name": getattr(business, "name", None),
                    "status": grant.status,
                    "requested_by_operator_id": grant.requested_by_operator_id,
                    "granted_by_user_id": grant.granted_by_user_id,
                    "scopes": list(grant.scopes or default_scopes()),
                    "created_at": grant.created_at,
                    "decided_at": grant.decided_at,
                    "revoked_at": grant.revoked_at,
                    "expires_at": grant.expires_at,
                },
                "status": grant.status,
                "business_id": grant.business_id,
                "business_name": getattr(business, "name", None),
                "scopes": list(grant.scopes or default_scopes()),
                "can_read": grant.status == GRANT_STATUS_ACTIVE,
            }
        )
    if include_candidates:
        data["candidate_businesses"] = list(candidates or [])
    return data


class TicketBusinessGrantService:
    def __init__(self, db: Session):
        self.db = db
        self.access = TicketAccessService(db)
        self.events = TicketEventService(db)

    def _expire_stale_pending(self, grant: TicketBusinessGrant) -> Optional[TicketBusinessGrant]:
        if grant.status != GRANT_STATUS_PENDING:
            return grant
        if grant.expires_at and grant.expires_at <= _now():
            grant.status = GRANT_STATUS_DENIED
            grant.decided_at = _now()
            self.db.flush()
            return None
        return grant

    def get_live_grant(self, ticket_id: int) -> Optional[TicketBusinessGrant]:
        grant = (
            self.db.query(TicketBusinessGrant)
            .options(joinedload(TicketBusinessGrant.business))
            .filter(
                TicketBusinessGrant.ticket_id == int(ticket_id),
                TicketBusinessGrant.status.in_(LIVE_GRANT_STATUSES),
            )
            .order_by(TicketBusinessGrant.id.desc())
            .first()
        )
        if grant is None:
            return None
        return self._expire_stale_pending(grant)

    def get_active_grant(self, ticket_id: int) -> Optional[TicketBusinessGrant]:
        grant = self.get_live_grant(ticket_id)
        if grant is None or grant.status != GRANT_STATUS_ACTIVE:
            return None
        return grant

    def require_active_grant(self, ticket_id: int) -> TicketBusinessGrant:
        grant = self.get_active_grant(ticket_id)
        if grant is None:
            raise ApiError("BUSINESS_GRANT_REQUIRED", "BUSINESS_GRANT_REQUIRED", http_status=403)
        return grant

    def assert_owner_can_use_business(self, user_id: int, business_id: int) -> Business:
        business = self.db.get(Business, int(business_id))
        if not business or getattr(business, "deleted_at", None) is not None:
            raise ApiError("BUSINESS_ACCESS_DENIED", "BUSINESS_ACCESS_DENIED", http_status=403)
        if not _user_can_access_business(self.db, int(user_id), int(business_id)):
            raise ApiError("BUSINESS_ACCESS_DENIED", "BUSINESS_ACCESS_DENIED", http_status=403)
        return business

    def _broadcast(self, ticket: Ticket, grant: TicketBusinessGrant) -> None:
        from app.services.support.support_broadcast import broadcast_ticket_updated

        broadcast_ticket_updated(
            self.db,
            ticket,
            changes={
                "business_grant": {
                    "id": grant.id,
                    "status": grant.status,
                    "business_id": grant.business_id,
                }
            },
        )

    def describe(
        self,
        ticket: Ticket,
        *,
        include_candidates: bool = False,
    ) -> dict[str, Any]:
        grant = self.get_live_grant(ticket.id)
        candidates = list_owner_business_briefs(self.db, ticket.user_id) if include_candidates else None
        return grant_to_dict(grant, include_candidates=include_candidates, candidates=candidates)

    def grant_on_create(self, ticket: Ticket, user_id: int, business_id: int) -> TicketBusinessGrant:
        if int(ticket.user_id) != int(user_id):
            raise ApiError("BUSINESS_ACCESS_DENIED", "BUSINESS_ACCESS_DENIED", http_status=403)
        if self.get_live_grant(ticket.id) is not None:
            raise ApiError("BUSINESS_GRANT_ALREADY_LIVE", "BUSINESS_GRANT_ALREADY_LIVE", http_status=409)
        business = self.assert_owner_can_use_business(user_id, business_id)
        grant = TicketBusinessGrant(
            ticket_id=ticket.id,
            business_id=int(business.id),
            status=GRANT_STATUS_ACTIVE,
            requested_by_operator_id=None,
            granted_by_user_id=int(user_id),
            scopes=default_scopes(),
            created_at=_now(),
            decided_at=_now(),
        )
        self.db.add(grant)
        self.db.flush()
        self.events.record(
            ticket.id,
            "business_grant.approved",
            actor_id=int(user_id),
            new_value={"grant_id": grant.id, "business_id": grant.business_id, "source": "create"},
        )
        return grant

    def _resolve_request_business_id(self, ticket: Ticket, business_id: Optional[int]) -> int:
        if business_id is not None:
            return int(business_id)
        briefs = list_owner_business_briefs(self.db, ticket.user_id)
        if not briefs:
            raise ApiError("BUSINESS_GRANT_NO_BUSINESS", "BUSINESS_GRANT_NO_BUSINESS", http_status=400)
        if len(briefs) > 1:
            raise ApiError(
                "BUSINESS_GRANT_BUSINESS_REQUIRED",
                "BUSINESS_GRANT_BUSINESS_REQUIRED",
                http_status=400,
                details={"candidate_businesses": briefs},
            )
        return int(briefs[0]["id"])

    def request_access(
        self,
        ticket_id: int,
        operator_id: int,
        business_id: Optional[int] = None,
    ) -> TicketBusinessGrant:
        ticket = self.access.get_operator_ticket(ticket_id)
        live = self.get_live_grant(ticket.id)
        resolved_id = self._resolve_request_business_id(ticket, business_id)
        self.assert_owner_can_use_business(ticket.user_id, resolved_id)
        if live is not None:
            if live.status == GRANT_STATUS_PENDING and int(live.business_id) == int(resolved_id):
                return live
            raise ApiError("BUSINESS_GRANT_ALREADY_LIVE", "BUSINESS_GRANT_ALREADY_LIVE", http_status=409)
        grant = TicketBusinessGrant(
            ticket_id=ticket.id,
            business_id=int(resolved_id),
            status=GRANT_STATUS_PENDING,
            requested_by_operator_id=int(operator_id),
            granted_by_user_id=int(ticket.user_id),
            scopes=default_scopes(),
            created_at=_now(),
            expires_at=_now() + PENDING_TTL,
        )
        self.db.add(grant)
        self.db.flush()
        self.events.record(
            ticket.id,
            "business_grant.requested",
            actor_id=int(operator_id),
            new_value={"grant_id": grant.id, "business_id": grant.business_id},
        )
        self.db.commit()
        self.db.refresh(grant)
        self._broadcast(ticket, grant)
        return grant

    def _owner_pending(self, ticket_id: int, user_id: int, grant_id: Optional[int]) -> tuple[Ticket, TicketBusinessGrant]:
        ticket = self.access.get_user_ticket(ticket_id, user_id)
        grant = self.get_live_grant(ticket.id)
        if grant is None or grant.status != GRANT_STATUS_PENDING:
            raise ApiError("BUSINESS_GRANT_NOT_FOUND", "BUSINESS_GRANT_NOT_FOUND", http_status=404)
        if grant_id is not None and int(grant.id) != int(grant_id):
            raise ApiError("BUSINESS_GRANT_NOT_FOUND", "BUSINESS_GRANT_NOT_FOUND", http_status=404)
        return ticket, grant

    def approve(self, ticket_id: int, user_id: int, grant_id: Optional[int] = None) -> TicketBusinessGrant:
        ticket, grant = self._owner_pending(ticket_id, user_id, grant_id)
        self.assert_owner_can_use_business(user_id, grant.business_id)
        grant.status = GRANT_STATUS_ACTIVE
        grant.decided_at = _now()
        grant.granted_by_user_id = int(user_id)
        self.events.record(
            ticket.id,
            "business_grant.approved",
            actor_id=int(user_id),
            new_value={"grant_id": grant.id, "business_id": grant.business_id},
        )
        self.db.commit()
        self.db.refresh(grant)
        self._broadcast(ticket, grant)
        return grant

    def deny(self, ticket_id: int, user_id: int, grant_id: Optional[int] = None) -> TicketBusinessGrant:
        ticket, grant = self._owner_pending(ticket_id, user_id, grant_id)
        grant.status = GRANT_STATUS_DENIED
        grant.decided_at = _now()
        self.events.record(
            ticket.id,
            "business_grant.denied",
            actor_id=int(user_id),
            new_value={"grant_id": grant.id, "business_id": grant.business_id},
        )
        self.db.commit()
        self.db.refresh(grant)
        self._broadcast(ticket, grant)
        return grant

    def revoke(self, ticket_id: int, user_id: int) -> TicketBusinessGrant:
        ticket = self.access.get_user_ticket(ticket_id, user_id)
        grant = self.get_live_grant(ticket.id)
        if grant is None or grant.status != GRANT_STATUS_ACTIVE:
            raise ApiError("BUSINESS_GRANT_NOT_FOUND", "BUSINESS_GRANT_NOT_FOUND", http_status=404)
        grant.status = GRANT_STATUS_REVOKED
        grant.revoked_at = _now()
        self.events.record(
            ticket.id,
            "business_grant.revoked",
            actor_id=int(user_id),
            old_value={"grant_id": grant.id, "business_id": grant.business_id},
        )
        self.db.commit()
        self.db.refresh(grant)
        self._broadcast(ticket, grant)
        return grant
