"""Research-only owner administrative API; not mounted in production."""
from typing import Literal

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from adapters.db.session import get_db
from adapters.db.models.business import Business
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.responses import ApiError, success_response

router=APIRouter(prefix="/crm",tags=["CRM Lifecycle Candidate"])
State=Literal["disabled","admission_enabled","running","draining","paused"]


class LifecycleTransition(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_state: State
    target_state: State


def _owner(db,ctx,business_id):
    business=db.get(Business,business_id)
    actor=ctx.get_user_id()
    if (business is None or business.deleted_at is not None or business.owner_id!=actor
            or not ctx.can_access_business(business_id)):
        raise ApiError("FORBIDDEN","Lifecycle administration requires business ownership",http_status=403)
    return actor


def _refuse(status):
    if status=="forbidden":
        raise ApiError("FORBIDDEN","Lifecycle administration requires business ownership",http_status=403)
    if status in ("stale_state","invalid_transition","missing_or_locked","processing_unresolved",
                  "outbox_claims_unresolved"):
        raise ApiError("CRM_LIFECYCLE_CONFLICT",status,http_status=409)
    raise ApiError("CRM_LIFECYCLE_UNAVAILABLE","Lifecycle administration unavailable",http_status=503)


def _db_error(db,exc):
    db.rollback()
    if getattr(exc.orig,"pgcode",None) in ("42P01","42501","42703","42883","23514","23503","23505"):
        raise ApiError("CRM_LIFECYCLE_UNAVAILABLE","Lifecycle administration unavailable",http_status=503) from None
    raise exc


@router.get("/businesses/{business_id}/automation/lifecycle")
def get_lifecycle(request: Request,business_id: int=Path(...,gt=0,le=2147483647),
                  db: Session=Depends(get_db),ctx: AuthContext=Depends(get_current_user)):
    actor=_owner(db,ctx,business_id)
    try:
        result=db.execute(text("SELECT public.arc_sequence_candidate_admin_status(:bid,:actor)"),
            dict(bid=business_id,actor=actor)).scalar_one()
    except DBAPIError as exc:
        _db_error(db,exc)
    if result.get("status")!="ok":
        _refuse(result.get("status"))
    data={key:value for key,value in result.items() if key!="status"}
    data["can_pause"]=(data["state"]=="draining" and not
        (data["processing_enrollments"] or data["lead_claimed"] or data["deal_claimed"]))
    return success_response(data=data,request=request)


@router.post("/businesses/{business_id}/automation/lifecycle/transition")
def change_lifecycle(request: Request,body: LifecycleTransition,
                     business_id: int=Path(...,gt=0,le=2147483647),
                     db: Session=Depends(get_db),ctx: AuthContext=Depends(get_current_user)):
    actor=_owner(db,ctx,business_id)
    try:
        result=db.execute(text("""SELECT public.arc_sequence_candidate_admin_transition(
            :bid,:actor,:expected,:target)"""),dict(bid=business_id,actor=actor,
            expected=body.expected_state,target=body.target_state)).scalar_one()
        if result!="transitioned":
            db.rollback()
            _refuse(result)
        db.commit()
    except DBAPIError as exc:
        _db_error(db,exc)
    return success_response(data={"previous_state":body.expected_state,"state":body.target_state},
        request=request)
