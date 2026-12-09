"""Disposable research admission gate for isolated deal sequences.

The SQL objects are installed only by the rehearsal owner. The legacy
enrollment API, scheduler, and production schema are intentionally unchanged.
The gate controls new candidate admissions, not an existing worker's rollout.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

POLICY_TABLE = "public.crm_sequence_candidate_admission_policy"
ADMISSION_SIGNATURE = "public.arc_admit_deal_sequence_candidate(integer,integer,integer)"
POLICY_DDL = """CREATE TABLE public.crm_sequence_candidate_admission_policy (
    business_id integer PRIMARY KEY REFERENCES public.businesses(id),
    enabled boolean NOT NULL DEFAULT false
)"""
ADMISSION_DDL = """CREATE FUNCTION public.arc_admit_deal_sequence_candidate(
    p_business integer,p_sequence integer,p_deal integer)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_enabled boolean; v_state text; v_deal record; v_seq record;
        v_first record; v_count integer; v_id integer;
        v_now timestamp without time zone;
    BEGIN
        IF p_business IS NULL OR p_sequence IS NULL OR p_deal IS NULL
            OR p_business<=0 OR p_sequence<=0 OR p_deal<=0 THEN
            RETURN pg_catalog.jsonb_build_object('status','invalid_identity');
        END IF;
        IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
            RETURN pg_catalog.jsonb_build_object('status','unsupported_isolation');
        END IF;
        SELECT state INTO v_state FROM public.crm_sequence_candidate_lifecycle
            WHERE business_id=p_business FOR SHARE SKIP LOCKED;
        IF NOT FOUND OR v_state NOT IN ('admission_enabled','running') THEN
            RETURN pg_catalog.jsonb_build_object('status','admission_disabled_or_locked');
        END IF;
        SELECT enabled INTO v_enabled
            FROM public.crm_sequence_candidate_admission_policy
            WHERE business_id=p_business FOR SHARE SKIP LOCKED;
        IF NOT FOUND OR v_enabled IS DISTINCT FROM true THEN
            RETURN pg_catalog.jsonb_build_object('status','admission_disabled_or_locked');
        END IF;
        -- Same row lock used by the candidate closure transaction. If
        -- admission wins, closure sees the committed enrollment; if closure
        -- wins, admission cannot insert based on a stale open-deal snapshot.
        SELECT d.* INTO v_deal FROM public.crm_deals AS d
            WHERE d.id=p_deal AND d.business_id=p_business
            FOR UPDATE SKIP LOCKED;
        IF NOT FOUND THEN
            RETURN pg_catalog.jsonb_build_object('status','deal_unavailable_or_locked');
        END IF;
        IF v_deal.closed_at IS NOT NULL OR v_deal.document_id IS NOT NULL
           OR NOT EXISTS (
                SELECT 1 FROM public.businesses AS b
                JOIN public.crm_process_definitions AS p
                  ON p.business_id=b.id AND p.id=v_deal.process_definition_id
                JOIN public.crm_process_stages AS s
                  ON s.process_definition_id=p.id AND s.id=v_deal.stage_id
                JOIN public.persons AS person
                  ON person.business_id=b.id AND person.id=v_deal.person_id
                JOIN public.business_crm_settings AS cfg ON cfg.business_id=b.id
                WHERE b.id=p_business AND b.deleted_at IS NULL AND b.owner_id IS NOT NULL
                  AND (v_deal.assigned_to_user_id IS NULL OR v_deal.assigned_to_user_id=b.owner_id)
                  AND p.process_type='sales_pipeline' AND p.is_active
                  AND NOT s.is_win AND NOT s.is_lost AND cfg.follow_up_notify_enabled
           ) THEN
            RETURN pg_catalog.jsonb_build_object('status','deal_ineligible');
        END IF;
        SELECT s.id,s.stop_on_close INTO v_seq FROM public.crm_sequences AS s
            WHERE s.id=p_sequence AND s.business_id=p_business AND s.is_active
            FOR SHARE SKIP LOCKED;
        IF NOT FOUND THEN
            RETURN pg_catalog.jsonb_build_object('status','sequence_unavailable_or_locked');
        END IF;
        -- For this research cohort, no re-enrollment or adoption of legacy
        -- records is allowed, even after terminal or uncertain outcomes.
        SELECT e.id INTO v_id FROM public.crm_sequence_enrollments AS e
            WHERE e.business_id=p_business AND e.sequence_id=p_sequence
              AND e.entity_type='deal' AND e.entity_id=p_deal
            ORDER BY e.id LIMIT 1;
        IF FOUND THEN
            RETURN pg_catalog.jsonb_build_object('status','enrollment_exists');
        END IF;
        SELECT s.step_order,s.delay_hours,s.action_type INTO v_first
            FROM public.crm_sequence_steps AS s WHERE s.sequence_id=p_sequence
            ORDER BY s.step_order,s.id LIMIT 1;
        IF NOT FOUND THEN
            RETURN pg_catalog.jsonb_build_object('status','sequence_unsupported');
        END IF;
        SELECT pg_catalog.count(*) INTO v_count FROM public.crm_sequence_steps AS s
            WHERE s.sequence_id=p_sequence AND s.step_order=v_first.step_order;
        IF v_count<>1 OR v_first.step_order<=0
           OR v_first.action_type IS DISTINCT FROM 'update_deal_stage'
           OR coalesce(v_first.delay_hours,0)<0 OR coalesce(v_first.delay_hours,0)>8760
           OR v_seq.stop_on_close IS DISTINCT FROM true THEN
            RETURN pg_catalog.jsonb_build_object('status','sequence_unsupported');
        END IF;
        v_now:=pg_catalog.clock_timestamp() AT TIME ZONE 'UTC';
        INSERT INTO public.crm_sequence_enrollments
            (business_id,sequence_id,entity_type,entity_id,status,current_step_order,
             next_run_at,enrolled_at,completed_at,last_error)
        VALUES (p_business,p_sequence,'deal',p_deal,'candidate_ready',0,
            v_now+pg_catalog.make_interval(hours=>coalesce(v_first.delay_hours,0)),
            v_now,NULL,NULL)
        RETURNING id INTO v_id;
        RETURN pg_catalog.jsonb_build_object('status','admitted','enrollment_id',v_id);
    END;
    $fn$"""


def admit_deal_sequence_candidate(db: Session, *, business_id: int,
                                   sequence_id: int, deal_id: int) -> dict:
    """Request one new isolated enrollment through the restricted SQL routine."""
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Sequence admission requires a fresh dedicated session")
    if any(type(value) is not int or value<=0 for value in (business_id,sequence_id,deal_id)):
        raise ValueError("Explicit positive admission identity required")
    try:
        if db.execute(text("SHOW transaction_isolation")).scalar_one()!="read committed":
            raise RuntimeError("Sequence admission requires READ COMMITTED")
        result=db.execute(text("""SELECT public.arc_admit_deal_sequence_candidate(
            :bid,:sid,:did)"""),dict(bid=business_id,sid=sequence_id,did=deal_id)).scalar_one()
        db.commit()
        return dict(result)
    except Exception:
        db.rollback()
        raise
