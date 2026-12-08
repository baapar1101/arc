"""Experimental CRM reminder recovery ledger. Not an active migration or sender.

Caller must use an isolated worker transaction and commit reservation before
dispatch. A provider's success report is not evidence of end-user delivery.
Existing dedup rows without ledger entries remain historical/unknown.
"""
from sqlalchemy import text

# Explicit DDL for the disposable rehearsal only. No auto-create, no
# historical backfill, no migration stamp, no retry or reset operation.
CREATE_LEDGER = """
CREATE TABLE public.arc_crm_reminder_recovery_candidate (
    dedup_id integer PRIMARY KEY REFERENCES public.crm_reminder_dedup(id) ON DELETE RESTRICT,
    state varchar(24) NOT NULL DEFAULT 'claimed',
    claimed_at timestamp without time zone NOT NULL DEFAULT (now() AT TIME ZONE 'UTC'),
    resolved_at timestamp without time zone,
    CONSTRAINT arc_crm_recovery_state_check CHECK (
      (state='claimed' AND resolved_at IS NULL) OR
      (state IN ('reported_success','review_required') AND resolved_at IS NOT NULL)
    )
)
"""

TABLE = "public.arc_crm_reminder_recovery_candidate"


def reserve(conn, business_id, entity_type, entity_id, reminder_key):
    """Atomically create a dedup reservation and ledger row in caller's transaction.

    None means a preexisting claim, including legacy claims with unknown
    outcomes. Never overwrite or automatically reclaim those records.
    """
    dedup_id = conn.execute(text("""
        INSERT INTO public.crm_reminder_dedup
            (business_id,entity_type,entity_id,reminder_key,sent_at)
        VALUES (:business_id,:entity_type,:entity_id,:reminder_key,now() AT TIME ZONE 'UTC')
        ON CONFLICT (business_id,entity_type,entity_id,reminder_key) DO NOTHING
        RETURNING id
    """), dict(business_id=business_id,entity_type=entity_type,
               entity_id=entity_id,reminder_key=reminder_key)).scalar_one_or_none()
    if dedup_id is None:
        return None
    conn.execute(text("""
        INSERT INTO public.arc_crm_reminder_recovery_candidate (dedup_id)
        VALUES (:id)
    """), {"id":dedup_id})
    return dedup_id


def record_report(conn, dedup_id, *, reported_success):
    """One-way compare-and-set outcome. False/unknown requires manual review."""
    if type(reported_success) is not bool:
        raise ValueError("Provider result must be explicit")
    state = "reported_success" if reported_success else "review_required"
    result = conn.execute(text("""
        UPDATE public.arc_crm_reminder_recovery_candidate
           SET state=:state,resolved_at=now() AT TIME ZONE 'UTC'
         WHERE dedup_id=:id AND state='claimed'
    """), {"id":dedup_id,"state":state})
    return result.rowcount == 1


def review_candidates(conn, business_id, stale_before, *, limit=100):
    """Read-only, business-scoped review list; never sends or requeues.

    Authorization to view a business must be enforced by the caller.
    Legacy claims without a ledger are intentionally not classified.
    """
    if type(business_id) is not int or business_id <= 0:
        raise ValueError("Explicit business ID required")
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("Review limit out of bounds")
    return conn.execute(text("""
        SELECT d.id AS dedup_id,d.business_id,d.entity_type,d.entity_id,
               d.reminder_key,r.state,r.claimed_at,r.resolved_at
          FROM public.arc_crm_reminder_recovery_candidate r
          JOIN public.crm_reminder_dedup d ON d.id=r.dedup_id
         WHERE d.business_id=:business_id
           AND (r.state='review_required' OR
                (r.state='claimed' AND r.claimed_at<=:stale_before))
         ORDER BY r.claimed_at,d.id
         LIMIT :limit
    """), dict(business_id=business_id,stale_before=stale_before,limit=limit)).mappings().all()
