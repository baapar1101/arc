"""Research-only lifecycle gate. Install DDL only in the disposable fixture.

The owner controls transitions; worker execution needs only the shared-lock
check. Draining stops new claims, not already committed external dispatches.
No legacy adoption or production scheduler wiring. Pausing preserves pending
outbox intents and refuses unresolved claims in installed rehearsal outboxes.
"""
from sqlalchemy import text

LIFECYCLE_TABLE="public.crm_sequence_candidate_lifecycle"
RUN_SIGNATURE="public.arc_sequence_candidate_can_run(integer)"
TRANSITION_SIGNATURE="public.arc_sequence_candidate_transition(integer,text,text)"
LIFECYCLE_DDL="""CREATE TABLE public.crm_sequence_candidate_lifecycle (
    business_id integer PRIMARY KEY REFERENCES public.businesses(id),
    state text NOT NULL DEFAULT 'disabled'
        CHECK (state IN ('disabled','admission_enabled','running','draining','paused'))
)"""
RUN_DDL="""CREATE FUNCTION public.arc_sequence_candidate_can_run(p_business integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_state text;
    BEGIN
        IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
            RETURN false;
        END IF;
        SELECT state INTO v_state FROM public.crm_sequence_candidate_lifecycle
            WHERE business_id=p_business FOR SHARE SKIP LOCKED;
        RETURN FOUND AND v_state='running';
    END;
    $fn$"""
TRANSITION_DDL="""CREATE FUNCTION public.arc_sequence_candidate_transition(
    p_business integer,p_expected text,p_target text)
    RETURNS text LANGUAGE plpgsql SECURITY INVOKER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_state text;
    BEGIN
        IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
            RETURN 'unsupported_isolation';
        END IF;
        SELECT state INTO v_state FROM public.crm_sequence_candidate_lifecycle
            WHERE business_id=p_business FOR UPDATE SKIP LOCKED;
        IF NOT FOUND THEN RETURN 'missing_or_locked'; END IF;
        IF v_state IS DISTINCT FROM p_expected THEN RETURN 'stale_state'; END IF;
        IF NOT coalesce((
            (v_state='disabled' AND p_target='admission_enabled') OR
            (v_state='admission_enabled' AND p_target IN ('running','disabled')) OR
            (v_state='running' AND p_target='draining') OR
            (v_state='draining' AND p_target='paused') OR
            (v_state='paused' AND p_target IN ('running','disabled'))
        ),false) THEN RETURN 'invalid_transition'; END IF;
        IF p_target IN ('paused','disabled') AND EXISTS (
            SELECT 1 FROM public.crm_sequence_enrollments
            WHERE business_id=p_business AND status='processing'
        ) THEN RETURN 'processing_unresolved'; END IF;
        -- Research fixture installs each outbox independently. Only existing
        -- tables are inspected here; production must require both schemas.
        IF p_target IN ('paused','disabled') THEN
            IF pg_catalog.to_regclass('public.crm_sequence_stage_outbox') IS NOT NULL THEN
                IF EXISTS (SELECT 1 FROM public.crm_sequence_stage_outbox
                           WHERE business_id=p_business AND status='claimed') THEN
                    RETURN 'outbox_claims_unresolved';
                END IF;
            END IF;
            IF pg_catalog.to_regclass('public.crm_sequence_deal_stage_outbox') IS NOT NULL THEN
                IF EXISTS (SELECT 1 FROM public.crm_sequence_deal_stage_outbox
                           WHERE business_id=p_business AND status='claimed') THEN
                    RETURN 'outbox_claims_unresolved';
                END IF;
            END IF;
        END IF;
        -- Disabled/paused retain all candidate rows; no conversion to active.
        UPDATE public.crm_sequence_candidate_lifecycle SET state=p_target
            WHERE business_id=p_business AND state=p_expected;
        RETURN 'transitioned';
    END;
    $fn$"""


def candidate_can_run(db, business_id: int) -> bool:
    """Hold a shared lifecycle row lock until the action's claim commits."""
    return db.execute(text("SELECT public.arc_sequence_candidate_can_run(:bid)"),
                      dict(bid=business_id)).scalar_one() is True
