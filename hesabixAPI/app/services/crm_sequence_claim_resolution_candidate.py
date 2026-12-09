"""Research-only administrative quarantine of stale outbox claims.

A stopped-worker attestation is supplied by the authenticated owner. Neither
claim age nor attestation proves that an external callback has stopped.
Never reset a claim, infer delivery success, or release a quota reservation.
"""
RESOLUTION_AUDIT_TABLE="public.crm_sequence_candidate_claim_resolution_audit"
LIST_SIGNATURE="public.arc_sequence_candidate_admin_claims(integer,integer,integer)"
RESOLVE_SIGNATURE="public.arc_sequence_candidate_admin_quarantine(integer,integer,text,integer,integer,boolean)"
RESOLUTION_AUDIT_DDL="""CREATE TABLE public.crm_sequence_candidate_claim_resolution_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_id integer NOT NULL REFERENCES public.businesses(id),
    actor_user_id integer NOT NULL REFERENCES public.users(id),
    entity_type text NOT NULL CHECK (entity_type IN ('lead','deal')),
    enrollment_id integer NOT NULL,
    step_order integer NOT NULL CHECK (step_order>0),
    claimed_at timestamp without time zone NOT NULL,
    resolved_at timestamp without time zone NOT NULL,
    disposition text NOT NULL CHECK (disposition='review_required'),
    worker_stopped_attested boolean NOT NULL CHECK (worker_stopped_attested),
    UNIQUE (business_id,entity_type,enrollment_id,step_order),
    CHECK (resolved_at>=claimed_at+interval '60 minutes')
)"""
LIST_DDL="""CREATE FUNCTION public.arc_sequence_candidate_admin_claims(
    p_business integer,p_actor integer,p_limit integer)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_items jsonb; v_count integer; v_now timestamp without time zone;
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM public.businesses b
            WHERE b.id=p_business AND b.owner_id=p_actor AND b.deleted_at IS NULL) THEN
            RETURN pg_catalog.jsonb_build_object('status','forbidden');
        END IF;
        IF p_limit IS NULL OR p_limit<1 OR p_limit>100 THEN
            RETURN pg_catalog.jsonb_build_object('status','invalid_identity');
        END IF;
        IF pg_catalog.to_regclass('public.crm_sequence_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_deal_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_candidate_claim_resolution_audit') IS NULL THEN
            RETURN pg_catalog.jsonb_build_object('status','unavailable');
        END IF;
        v_now:=pg_catalog.clock_timestamp() AT TIME ZONE 'UTC';
        WITH claims AS (
            SELECT 'lead' AS entity_type,enrollment_id,step_order,claimed_at
                FROM public.crm_sequence_stage_outbox
                WHERE business_id=p_business AND status='claimed'
            UNION ALL
            SELECT 'deal',enrollment_id,step_order,claimed_at
                FROM public.crm_sequence_deal_stage_outbox
                WHERE business_id=p_business AND status='claimed'
        ), page AS (
            SELECT * FROM claims ORDER BY claimed_at,entity_type,enrollment_id,step_order
                LIMIT p_limit+1
        ), numbered AS (
            SELECT *,row_number() OVER (ORDER BY claimed_at,entity_type,enrollment_id,step_order) AS rn
                FROM page
        )
        SELECT coalesce(jsonb_agg(jsonb_build_object(
            'entity_type',entity_type,'enrollment_id',enrollment_id,'step_order',step_order,
            'claimed_at',to_char(claimed_at,'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            'stale',claimed_at<=v_now-interval '60 minutes'
        ) ORDER BY rn) FILTER (WHERE rn<=p_limit),'[]'::jsonb),count(*)
        INTO v_items,v_count FROM numbered;
        RETURN jsonb_build_object('status','ok','items',v_items,'has_more',v_count>p_limit,
            'minimum_age_minutes',60);
    END;
    $fn$"""
RESOLVE_DDL="""CREATE FUNCTION public.arc_sequence_candidate_admin_quarantine(
    p_business integer,p_actor integer,p_kind text,p_enrollment integer,p_step integer,
    p_worker_stopped boolean)
    RETURNS text LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_state text; v_table text; v_row record; v_now timestamp without time zone;
        v_claimed_at timestamp without time zone; v_updated bigint;
    BEGIN
        IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
            RETURN 'unsupported_isolation';
        END IF;
        PERFORM b.id FROM public.businesses b WHERE b.id=p_business
            AND b.owner_id=p_actor AND b.deleted_at IS NULL FOR SHARE;
        IF NOT FOUND THEN RETURN 'forbidden'; END IF;
        IF p_worker_stopped IS DISTINCT FROM true THEN RETURN 'attestation_required'; END IF;
        IF p_enrollment IS NULL OR p_enrollment<=0 OR p_step IS NULL OR p_step<=0 THEN
            RETURN 'invalid_identity';
        END IF;
        IF p_kind='lead' THEN v_table:='public.crm_sequence_stage_outbox';
        ELSIF p_kind='deal' THEN v_table:='public.crm_sequence_deal_stage_outbox';
        ELSE RETURN 'invalid_identity'; END IF;
        IF pg_catalog.to_regclass('public.crm_sequence_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_deal_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_candidate_claim_resolution_audit') IS NULL THEN
            RETURN 'unavailable';
        END IF;
        SELECT state INTO v_state FROM public.crm_sequence_candidate_lifecycle
            WHERE business_id=p_business FOR SHARE SKIP LOCKED;
        IF NOT FOUND OR v_state IS DISTINCT FROM 'draining' THEN
            RETURN 'drain_required_or_locked';
        END IF;
        -- Only the two constant identifiers above can enter this SQL string.
        EXECUTE 'SELECT claimed_at FROM '||v_table||
            ' WHERE business_id=$1 AND enrollment_id=$2 AND step_order=$3 AND status=''claimed'' FOR UPDATE SKIP LOCKED'
            INTO v_claimed_at USING p_business,p_enrollment,p_step;
        IF v_claimed_at IS NULL THEN RETURN 'not_claimed_or_locked'; END IF;
        v_now:=pg_catalog.clock_timestamp() AT TIME ZONE 'UTC';
        IF v_claimed_at>v_now-interval '60 minutes' THEN RETURN 'claim_not_stale'; END IF;
        EXECUTE 'UPDATE '||v_table||
            ' SET status=''review_required'',finished_at=$4,error_code=''dispatch_outcome_unconfirmed'''
            ||' WHERE business_id=$1 AND enrollment_id=$2 AND step_order=$3 AND status=''claimed'' AND claimed_at=$5'
            USING p_business,p_enrollment,p_step,v_now,v_claimed_at;
        GET DIAGNOSTICS v_updated=ROW_COUNT;
        IF v_updated<>1 THEN RAISE EXCEPTION 'Claim quarantine compare-and-set refused'; END IF;
        INSERT INTO public.crm_sequence_candidate_claim_resolution_audit
            (business_id,actor_user_id,entity_type,enrollment_id,step_order,claimed_at,
             resolved_at,disposition,worker_stopped_attested)
        VALUES (p_business,p_actor,p_kind,p_enrollment,p_step,v_claimed_at,
            v_now,'review_required',true);
        RETURN 'quarantined';
    END;
    $fn$"""
