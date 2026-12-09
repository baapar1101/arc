"""Research-only stage outbox authorization and dispatcher.

DDL is installed only by the disposable fixture, never by the dispatcher.
The worker is trusted to report its callback result; a claim token is not
independent proof of provider delivery or database-level tenant isolation.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session


def stage_outbox_routine_specs(kind: str, *, scoped_dispatcher: bool=False):
    """Fixed identifier allowlist; no caller-controlled SQL identifiers."""
    if kind == "lead":
        table = "public.crm_sequence_stage_outbox"
        column = "lead_id"
        closure = ""
    elif kind == "deal":
        table = "public.crm_sequence_deal_stage_outbox"
        column = "deal_id"
        closure = ",'closure_kind',v_row.closure_kind,'reason_code',v_row.reason_code"
    else:
        raise ValueError("Unsupported outbox entity type")
    # The integrated migration binds dispatcher scope to the authenticated
    # database login, not a caller-supplied tenant or session setting.
    def scope_guard(refusal):
        if not scoped_dispatcher:
            return ""
        return f"""
            IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
                RETURN {refusal};
            END IF;
            PERFORM 1 FROM public.crm_sequence_candidate_dispatcher_scope AS s
                JOIN pg_catalog.pg_roles AS r ON r.oid=s.login_oid
                WHERE s.business_id=p_business AND r.rolname=SESSION_USER
                  AND r.rolcanlogin
                FOR SHARE OF s SKIP LOCKED;
            IF NOT FOUND THEN RETURN {refusal}; END IF;
        """
    claim_scope=scope_guard("NULL")
    finish_scope=scope_guard("false")
    claim = f"public.arc_{kind}_stage_claim_candidate"
    finish = f"public.arc_{kind}_stage_finish_candidate"
    claim_sig = claim + "(integer,integer,integer)"
    finish_sig = finish + "(integer,integer,integer,text,boolean)"
    claim_sql = f"""CREATE FUNCTION {claim}(p_business integer,p_enrollment integer,p_step integer)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $fn$
        DECLARE v_row record; v_token text;
        BEGIN
            IF p_business IS NULL OR p_enrollment IS NULL OR p_step IS NULL
               OR p_business<=0 OR p_enrollment<=0 OR p_step<=0 THEN
                RETURN NULL;
            END IF;
            {claim_scope}
            -- Hold the same lifecycle share lock as sequence claims until commit.
            -- The restricted SQL entry point itself must enforce the gate.
            IF public.arc_sequence_candidate_can_run(p_business) IS DISTINCT FROM true THEN
                RETURN NULL;
            END IF;
            SELECT t.* INTO v_row FROM {table} AS t
            WHERE t.business_id=p_business AND t.enrollment_id=p_enrollment
              AND t.step_order=p_step AND t.status='pending'
            FOR UPDATE SKIP LOCKED;
            IF NOT FOUND THEN RETURN NULL; END IF;
            v_token := pg_catalog.replace(pg_catalog.gen_random_uuid()::text,'-','');
            UPDATE {table} AS t SET status='claimed',claim_token=v_token,
                claimed_at=pg_catalog.clock_timestamp() AT TIME ZONE 'UTC'
            WHERE t.business_id=p_business AND t.enrollment_id=p_enrollment
              AND t.step_order=p_step AND t.status='pending';
            IF NOT FOUND THEN RAISE EXCEPTION 'Stage claim compare-and-set refused'; END IF;
            RETURN pg_catalog.jsonb_build_object(
                'business_id',v_row.business_id,'enrollment_id',v_row.enrollment_id,
                'step_order',v_row.step_order,'entity_id',v_row.{column},
                'old_stage_id',v_row.old_stage_id,'new_stage_id',v_row.new_stage_id,
                'claim_token',v_token{closure});
        END;
        $fn$"""
    finish_sql = f"""CREATE FUNCTION {finish}(p_business integer,p_enrollment integer,
        p_step integer,p_token text,p_success boolean)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $fn$
        BEGIN
            IF p_business IS NULL OR p_enrollment IS NULL OR p_step IS NULL
               OR p_business<=0 OR p_enrollment<=0 OR p_step<=0
               OR p_token IS NULL OR pg_catalog.length(p_token)<>32
               OR p_success IS NULL THEN RETURN false; END IF;
            {finish_scope}
            UPDATE {table} AS t SET
                status=CASE WHEN p_success THEN 'reported_success' ELSE 'review_required' END,
                finished_at=pg_catalog.clock_timestamp() AT TIME ZONE 'UTC',
                error_code=CASE WHEN p_success THEN NULL ELSE 'dispatch_outcome_unconfirmed' END
            WHERE t.business_id=p_business AND t.enrollment_id=p_enrollment
              AND t.step_order=p_step AND t.status='claimed' AND t.claim_token=p_token;
            RETURN FOUND;
        END;
        $fn$"""
    return ((claim_sig,claim_sql),(finish_sig,finish_sql))


def dispatch_stage_intent_candidate(
    db: Session, *, business_id: int, entity_type: str, enrollment_id: int,
    step_order: int, dispatch,
) -> str:
    """Claim once while running; commit before dispatch. Settle in any lifecycle state."""
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Outbox dispatch requires a fresh dedicated worker session")
    if any(type(value) is not int or value <= 0
           for value in (business_id, enrollment_id, step_order)):
        raise ValueError("Explicit positive outbox identity required")
    if not callable(dispatch):
        raise TypeError("Explicit dispatch adapter required")
    if entity_type not in ("lead","deal"):
        raise ValueError("Unsupported outbox entity type")
    claim = f"public.arc_{entity_type}_stage_claim_candidate"
    finish = f"public.arc_{entity_type}_stage_finish_candidate"
    identity = dict(business_id=business_id,enrollment_id=enrollment_id,step_order=step_order)
    try:
        row = db.execute(text(f"""SELECT {claim}(:business_id,:enrollment_id,:step_order)"""),
                         identity).scalar_one()
        if row is None:
            db.rollback()
            return "not_pending_or_locked"
        event = dict(row)
        token = event.pop("claim_token")
        event["entity_type"] = entity_type
        db.commit()
    except Exception:
        db.rollback()
        raise

    try:
        ok = dispatch(event) is True
    except Exception:
        ok = False
    try:
        result = db.execute(text(f"""SELECT {finish}(:business_id,:enrollment_id,
            :step_order,:token,:success)"""),dict(**identity,token=token,success=ok)).scalar_one()
        if result is not True:
            raise RuntimeError("Outbox outcome compare-and-set refused")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return "reported_success" if ok else "review_required"
