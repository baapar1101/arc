"""Research-only read endpoint; deliberately not mounted by the production app."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from adapters.db.session import get_db
from adapters.db.models.business import Business
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.responses import ApiError, success_response

router = APIRouter(prefix="/crm", tags=["CRM Recovery Candidate"])


@router.get("/businesses/{business_id}/automation/recovery")
def list_recovery_candidates(
    request: Request,
    business_id: int = Path(..., gt=0, le=2147483647),
    status: Literal["all", "review_required", "stale_claim"] = Query("all"),
    stale_minutes: int = Query(60, ge=15, le=10080),
    after_id: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    # Deliberately stricter than crm.view: business owner only.
    # No implicit superadmin bypass; support delegation requires separate review.
    business = db.get(Business, business_id)
    if (business is None or business.deleted_at is not None
            or business.owner_id != ctx.get_user_id()
            or not ctx.can_access_business(business_id)):
        raise ApiError("FORBIDDEN", "Recovery review requires business ownership", http_status=403)

    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=stale_minutes)
    try:
        rows = db.execute(text("""
            SELECT d.id AS dedup_id, d.entity_type, d.entity_id,
                   r.state, r.claimed_at, r.resolved_at
              FROM public.arc_crm_reminder_recovery_candidate r
              JOIN public.crm_reminder_dedup d ON d.id=r.dedup_id
             WHERE d.business_id=:bid AND d.id>:after_id
               AND ((:status IN ('all','review_required') AND r.state='review_required')
                 OR (:status IN ('all','stale_claim') AND r.state='claimed'
                     AND r.claimed_at<=:cutoff))
             ORDER BY d.id ASC
             LIMIT :fetch_limit
        """), {"bid":business_id,"after_id":after_id,"status":status,
               "cutoff":cutoff,"fetch_limit":limit+1}).mappings().all()
    except DBAPIError as exc:
        db.rollback()
        if getattr(exc.orig,"pgcode",None) in ("42P01","42501","42703"):
            raise ApiError("CRM_RECOVERY_UNAVAILABLE", "Recovery review unavailable", http_status=503) from None
        raise
    items = [
        {"dedup_id":r["dedup_id"],"entity_type":r["entity_type"],"entity_id":r["entity_id"],
         "status":"stale_claim" if r["state"]=="claimed" else r["state"],
         "claimed_at":r["claimed_at"].replace(tzinfo=timezone.utc).isoformat(),
         "resolved_at":r["resolved_at"].replace(tzinfo=timezone.utc).isoformat()
             if r["resolved_at"] is not None else None}
        for r in rows[:limit]
    ]
    return success_response(data={
        "items":items,"has_more":len(rows)>limit,
        "next_after_id":items[-1]["dedup_id"] if len(rows)>limit else None,
        "stale_minutes":stale_minutes,
    },request=request)
