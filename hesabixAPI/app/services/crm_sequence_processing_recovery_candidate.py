"""Research-only processing provenance and administrative quarantine.

Only isolated candidate_ready claims receive provenance. Older processing rows
without it are not eligible. No replay, delivery confirmation or quota refund.
"""
from sqlalchemy import text

CLAIMS_TABLE="public.crm_sequence_candidate_processing_claims"
AUDIT_TABLE="public.crm_sequence_candidate_processing_audit"
RESOLVE_SIGNATURE="public.arc_sequence_candidate_quarantine_processing(integer,integer,integer,integer,boolean)"
CLAIMS_DDL="""CREATE TABLE public.crm_sequence_candidate_processing_claims (
    enrollment_id integer NOT NULL REFERENCES public.crm_sequence_enrollments(id) ON DELETE CASCADE,
    prior_order integer NOT NULL CHECK (prior_order>=0),
    step_order integer NOT NULL CHECK (step_order>prior_order),
    dedup_id integer NOT NULL UNIQUE REFERENCES public.crm_reminder_dedup(id) ON DELETE CASCADE,
    business_id integer NOT NULL REFERENCES public.businesses(id),
    sequence_id integer NOT NULL REFERENCES public.crm_sequences(id),
    entity_id integer NOT NULL,
    action_type text NOT NULL CHECK (action_type IN ('notify_assignee','send_sms')),
    claimed_at timestamp without time zone NOT NULL DEFAULT (pg_catalog.clock_timestamp() AT TIME ZONE 'UTC'),
    PRIMARY KEY (enrollment_id,prior_order)
)"""
AUDIT_DDL="""CREATE TABLE public.crm_sequence_candidate_processing_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_id integer NOT NULL REFERENCES public.businesses(id),
    actor_user_id integer NOT NULL REFERENCES public.users(id),
    enrollment_id integer NOT NULL,
    sequence_id integer NOT NULL,
    prior_order integer NOT NULL,
    step_order integer NOT NULL CHECK (step_order>prior_order),
    dedup_id integer NOT NULL UNIQUE,
    action_type text NOT NULL CHECK (action_type IN ('notify_assignee','send_sms')),
    cancellation_marker text CHECK (cancellation_marker IN
        ('cancel_requested:manual_stop','cancel_requested:customer_reply','cancel_requested:deal_closed')),
    claimed_at timestamp without time zone NOT NULL,
    resolved_at timestamp without time zone NOT NULL,
    worker_stopped_attested boolean NOT NULL CHECK (worker_stopped_attested),
    CHECK (resolved_at>=claimed_at+interval '60 minutes')
)"""
RESOLVE_DDL="""CREATE FUNCTION public.arc_sequence_candidate_quarantine_processing(
    p_business integer,p_actor integer,p_enrollment integer,p_step integer,p_attested boolean)
    RETURNS text LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_state text; v_row record; v_now timestamp without time zone;
    BEGIN
        IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
            RETURN 'unsupported_isolation';
        END IF;
        PERFORM b.id FROM public.businesses b WHERE b.id=p_business
            AND b.owner_id=p_actor AND b.deleted_at IS NULL FOR SHARE;
        IF NOT FOUND THEN RETURN 'forbidden'; END IF;
        IF p_attested IS DISTINCT FROM true THEN RETURN 'attestation_required'; END IF;
        IF p_enrollment IS NULL OR p_enrollment<=0 OR p_step IS NULL OR p_step<=0 THEN
            RETURN 'invalid_identity';
        END IF;
        SELECT state INTO v_state FROM public.crm_sequence_candidate_lifecycle
            WHERE business_id=p_business FOR SHARE SKIP LOCKED;
        IF NOT FOUND OR v_state IS DISTINCT FROM 'draining' THEN
            RETURN 'drain_required_or_locked';
        END IF;
        SELECT e.id,e.sequence_id,e.current_step_order,e.last_error,
            c.step_order,c.action_type,c.dedup_id,c.claimed_at
        INTO v_row
        FROM public.crm_sequence_enrollments e
        JOIN public.crm_sequence_candidate_processing_claims c
          ON c.enrollment_id=e.id AND c.prior_order=e.current_step_order
          AND c.business_id=e.business_id AND c.sequence_id=e.sequence_id
          AND c.entity_id=e.entity_id
        JOIN public.crm_reminder_dedup d ON d.id=c.dedup_id
          AND d.business_id=e.business_id AND d.entity_type=e.entity_type AND d.entity_id=e.entity_id
          AND d.reminder_key=CASE c.action_type
            WHEN 'notify_assignee' THEN 'seq_notify:'||e.id||':'||c.step_order
            WHEN 'send_sms' THEN 'seq_sms_candidate:'||e.sequence_id||':'||e.id||':'||c.step_order END
        WHERE e.business_id=p_business AND e.id=p_enrollment
          AND e.entity_type='lead' AND e.status='processing'
          AND e.next_run_at IS NULL AND e.completed_at IS NULL AND c.step_order=p_step
        FOR UPDATE OF e SKIP LOCKED;
        IF NOT FOUND THEN RETURN 'not_claimed_or_locked'; END IF;
        IF v_row.last_error IS NOT NULL AND v_row.last_error NOT IN
            ('cancel_requested:manual_stop','cancel_requested:customer_reply','cancel_requested:deal_closed')
            THEN RETURN 'processing_marker_invalid'; END IF;
        v_now:=pg_catalog.clock_timestamp() AT TIME ZONE 'UTC';
        IF v_row.claimed_at>v_now-interval '60 minutes' THEN RETURN 'claim_not_stale'; END IF;
        UPDATE public.crm_sequence_enrollments SET status='review_required',
            last_error=CASE WHEN v_row.last_error IS NULL THEN 'processing_outcome_unconfirmed'
                ELSE 'processing_outcome_unconfirmed_after_'||v_row.last_error END
        WHERE business_id=p_business AND id=p_enrollment AND status='processing'
          AND current_step_order=v_row.current_step_order;
        IF NOT FOUND THEN RAISE EXCEPTION 'Processing quarantine compare-and-set refused'; END IF;
        INSERT INTO public.crm_sequence_candidate_processing_audit
            (business_id,actor_user_id,enrollment_id,sequence_id,prior_order,step_order,
             dedup_id,action_type,cancellation_marker,claimed_at,resolved_at,worker_stopped_attested)
        VALUES (p_business,p_actor,p_enrollment,v_row.sequence_id,v_row.current_step_order,
            v_row.step_order,v_row.dedup_id,v_row.action_type,v_row.last_error,v_row.claimed_at,v_now,true);
        RETURN 'quarantined';
    END;
    $fn$"""


def record_processing_claim(db, *, business_id, enrollment_id, sequence_id, entity_id,
                            prior_order, step_order, dedup_id, action_type):
    """Record provenance within the existing reservation transaction."""
    db.execute(text("""INSERT INTO public.crm_sequence_candidate_processing_claims
        (business_id,enrollment_id,sequence_id,entity_id,prior_order,step_order,dedup_id,action_type)
        VALUES (:business_id,:enrollment_id,:sequence_id,:entity_id,:prior_order,:step_order,:dedup_id,:action_type)
        """),dict(business_id=business_id,enrollment_id=enrollment_id,sequence_id=sequence_id,
            entity_id=entity_id,prior_order=prior_order,step_order=step_order,
            dedup_id=dedup_id,action_type=action_type))
