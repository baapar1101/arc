"""Research-only dispatcher for durable CRM stage intents.

Requires the rehearsal outbox schema and an explicitly supplied dispatcher.
No default workflow engine, scheduler, recovery retry, or production wiring.
"""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session


def dispatch_stage_intent_candidate(
    db: Session, *, business_id: int, entity_type: str, enrollment_id: int,
    step_order: int, dispatch,
) -> str:
    """Claim once, commit before dispatch, record only an explicit True report.

    The callback receives a detached dictionary, never the worker session.
    A failed final write leaves the committed claim intact. Claimed and
    review_required events are deliberately not eligible for automatic replay.
    """
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Outbox dispatch requires a fresh dedicated worker session")
    if any(type(value) is not int or value <= 0
           for value in (business_id, enrollment_id, step_order)):
        raise ValueError("Explicit positive outbox identity required")
    if not callable(dispatch):
        raise TypeError("Explicit dispatch adapter required")
    if entity_type == "lead":
        table = "public.crm_sequence_stage_outbox"
        entity_column = "lead_id"
        closure_columns = ""
    elif entity_type == "deal":
        table = "public.crm_sequence_deal_stage_outbox"
        entity_column = "deal_id"
        closure_columns = ",closure_kind,reason_code"
    else:
        raise ValueError("Unsupported outbox entity type")

    identity = dict(business_id=business_id,enrollment_id=enrollment_id,step_order=step_order)
    predicate = ("business_id=:business_id AND enrollment_id=:enrollment_id "
                 "AND step_order=:step_order")
    token = uuid4().hex
    try:
        row = db.execute(text(f"""SELECT business_id,enrollment_id,step_order,
                {entity_column} AS entity_id,old_stage_id,new_stage_id{closure_columns}
            FROM {table} WHERE {predicate} AND status='pending'
            FOR UPDATE SKIP LOCKED"""),identity).mappings().one_or_none()
        if row is None:
            db.rollback()
            return "not_pending_or_locked"
        event = dict(row)
        event["entity_type"] = entity_type
        result = db.execute(text(f"""UPDATE {table}
            SET status='claimed',claim_token=:token,claimed_at=:now
            WHERE {predicate} AND status='pending'"""),
            dict(**identity,token=token,now=datetime.utcnow()))
        if result.rowcount != 1:
            raise RuntimeError("Outbox claim compare-and-set refused")
        db.commit()
    except Exception:
        db.rollback()
        raise

    try:
        ok = dispatch(event) is True
    except Exception:
        ok = False
    status = "reported_success" if ok else "review_required"
    try:
        result = db.execute(text(f"""UPDATE {table}
            SET status=:status,finished_at=:now,error_code=:error
            WHERE {predicate} AND status='claimed' AND claim_token=:token"""),
            dict(**identity,token=token,now=datetime.utcnow(),status=status,
                 error=None if ok else "dispatch_outcome_unconfirmed"))
        if result.rowcount != 1:
            raise RuntimeError("Outbox outcome compare-and-set refused")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return status
