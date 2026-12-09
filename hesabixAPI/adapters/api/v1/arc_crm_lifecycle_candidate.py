"""Research-only owner administrative API; not mounted in production."""
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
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
                  "outbox_claims_unresolved","drain_required_or_locked","not_claimed_or_locked",
                  "claim_not_stale","attestation_required","processing_marker_invalid"):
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


class ClaimQuarantine(BaseModel):
    model_config=ConfigDict(extra="forbid")
    entity_type: Literal["lead","deal"]
    enrollment_id: int=Field(gt=0,le=2147483647,strict=True)
    step_order: int=Field(gt=0,le=2147483647,strict=True)
    worker_stopped_attested: StrictBool


@router.get("/businesses/{business_id}/automation/lifecycle/claims")
def list_lifecycle_claims(request: Request,business_id: int=Path(...,gt=0,le=2147483647),
                         limit: int=Query(50,ge=1,le=100),
                         db: Session=Depends(get_db),ctx: AuthContext=Depends(get_current_user)):
    actor=_owner(db,ctx,business_id)
    try:
        result=db.execute(text("SELECT public.arc_sequence_candidate_admin_claims(:bid,:actor,:limit)"),
            dict(bid=business_id,actor=actor,limit=limit)).scalar_one()
    except DBAPIError as exc:
        _db_error(db,exc)
    if result.get("status")!="ok":
        _refuse(result.get("status"))
    return success_response(data={key:value for key,value in result.items() if key!="status"},
        request=request)


@router.post("/businesses/{business_id}/automation/lifecycle/claims/quarantine")
def quarantine_lifecycle_claim(request: Request,body: ClaimQuarantine,
                               business_id: int=Path(...,gt=0,le=2147483647),
                               db: Session=Depends(get_db),ctx: AuthContext=Depends(get_current_user)):
    actor=_owner(db,ctx,business_id)
    try:
        result=db.execute(text("""SELECT public.arc_sequence_candidate_admin_quarantine(
            :bid,:actor,:kind,:eid,:step,:attested)"""),dict(bid=business_id,actor=actor,
            kind=body.entity_type,eid=body.enrollment_id,step=body.step_order,
            attested=body.worker_stopped_attested)).scalar_one()
        if result!="quarantined":
            db.rollback()
            _refuse(result)
        db.commit()
    except DBAPIError as exc:
        _db_error(db,exc)
    return success_response(data={"entity_type":body.entity_type,
        "enrollment_id":body.enrollment_id,"step_order":body.step_order,
        "status":"review_required","delivery_confirmed":False,"replay_authorized":False},
        request=request)


class ProcessingQuarantine(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enrollment_id: int=Field(gt=0,le=2147483647,strict=True)
    step_order: int=Field(gt=0,le=2147483647,strict=True)
    worker_stopped_attested: StrictBool


@router.post("/businesses/{business_id}/automation/lifecycle/processing/quarantine")
def quarantine_processing_enrollment(request: Request,body: ProcessingQuarantine,
                                      business_id: int=Path(...,gt=0,le=2147483647),
                                      db: Session=Depends(get_db),ctx: AuthContext=Depends(get_current_user)):
    actor=_owner(db,ctx,business_id)
    try:
        result=db.execute(text("""SELECT public.arc_sequence_candidate_quarantine_processing(
            :bid,:actor,:eid,:step,:attested)"""),dict(bid=business_id,actor=actor,
            eid=body.enrollment_id,step=body.step_order,
            attested=body.worker_stopped_attested)).scalar_one()
        if result!="quarantined":
            db.rollback()
            _refuse(result)
        db.commit()
    except DBAPIError as exc:
        _db_error(db,exc)
    return success_response(data={"enrollment_id":body.enrollment_id,
        "step_order":body.step_order,"status":"review_required",
        "delivery_confirmed":False,"replay_authorized":False,"quota_refunded":False},
        request=request)


RecoverySource=Literal["all","notification","sms","lead_outbox","deal_outbox","unproven_processing"]
RecoveryCursorSource=Literal["","notification","sms","lead_outbox","deal_outbox","unproven_processing"]


@router.get("/businesses/{business_id}/automation/lifecycle/recovery")
def get_recovery_inventory(request: Request,business_id: int=Path(...,gt=0,le=2147483647),
                           status: Literal["all","unresolved","review_required"]=Query("all"),
                           source: RecoverySource=Query("all"),
                           after_source: RecoveryCursorSource=Query(""),
                           after_enrollment_id: int=Query(0,ge=0,le=2147483647),
                           after_step_order: int=Query(0,ge=0,le=2147483647),
                           limit: int=Query(50,ge=1,le=100),
                           db: Session=Depends(get_db),ctx: AuthContext=Depends(get_current_user)):
    actor=_owner(db,ctx,business_id)
    if ((not after_source and (after_enrollment_id or after_step_order))
            or (after_source and not after_enrollment_id)
            or (after_source=="unproven_processing" and after_step_order!=0)
            or (after_source and after_source!="unproven_processing" and after_step_order==0)):
        raise ApiError("CRM_RECOVERY_INVALID_CURSOR","Invalid recovery cursor",http_status=422)
    try:
        result=db.execute(text("""SELECT public.arc_sequence_candidate_recovery_inventory(
            :bid,:actor,:status,:source,:after_source,:after_id,:after_step,:limit)"""),
            dict(bid=business_id,actor=actor,status=status,source=source,after_source=after_source,
                 after_id=after_enrollment_id,after_step=after_step_order,limit=limit)).scalar_one()
    except DBAPIError as exc:
        _db_error(db,exc)
    if result.get("status")!="ok":
        _refuse(result.get("status"))
    return success_response(data={key:value for key,value in result.items() if key!="status"},
        request=request)
