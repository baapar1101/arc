"""Research-only administrative lifecycle SQL contract.

Install in the disposable database after the lifecycle and both outbox schemas.
The authenticated API supplies actor identity; this is not database RLS or
independent authentication of a caller who can execute the SQL routine.
"""
AUDIT_TABLE="public.crm_sequence_candidate_lifecycle_audit"
READ_SIGNATURE="public.arc_sequence_candidate_admin_status(integer,integer)"
WRITE_SIGNATURE="public.arc_sequence_candidate_admin_transition(integer,integer,text,text)"
AUDIT_DDL="""CREATE TABLE public.crm_sequence_candidate_lifecycle_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_id integer NOT NULL REFERENCES public.businesses(id),
    actor_user_id integer NOT NULL REFERENCES public.users(id),
    previous_state text NOT NULL CHECK (previous_state IN
        ('disabled','admission_enabled','running','draining','paused')),
    new_state text NOT NULL CHECK (new_state IN
        ('disabled','admission_enabled','running','draining','paused')),
    changed_at timestamp without time zone NOT NULL,
    CHECK (previous_state<>new_state)
)"""
READ_DDL="""CREATE FUNCTION public.arc_sequence_candidate_admin_status(
    p_business integer,p_actor integer)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_result jsonb;
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM public.businesses b
            WHERE b.id=p_business AND b.owner_id=p_actor AND b.deleted_at IS NULL) THEN
            RETURN pg_catalog.jsonb_build_object('status','forbidden');
        END IF;
        IF pg_catalog.to_regclass('public.crm_sequence_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_deal_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_candidate_admission_policy') IS NULL THEN
            RETURN pg_catalog.jsonb_build_object('status','unavailable');
        END IF;
        SELECT pg_catalog.jsonb_build_object(
            'status','ok','state',l.state,
            'admission_enabled',coalesce(p.enabled,false),
            'ready_enrollments',(SELECT count(*) FROM public.crm_sequence_enrollments e
                WHERE e.business_id=p_business AND e.status='candidate_ready'),
            'processing_enrollments',(SELECT count(*) FROM public.crm_sequence_enrollments e
                WHERE e.business_id=p_business AND e.status='processing'),
            'review_enrollments',(SELECT count(*) FROM public.crm_sequence_enrollments e
                WHERE e.business_id=p_business AND e.status='review_required'),
            'lead_pending',(SELECT count(*) FROM public.crm_sequence_stage_outbox o
                WHERE o.business_id=p_business AND o.status='pending'),
            'lead_claimed',(SELECT count(*) FROM public.crm_sequence_stage_outbox o
                WHERE o.business_id=p_business AND o.status='claimed'),
            'lead_review',(SELECT count(*) FROM public.crm_sequence_stage_outbox o
                WHERE o.business_id=p_business AND o.status='review_required'),
            'deal_pending',(SELECT count(*) FROM public.crm_sequence_deal_stage_outbox o
                WHERE o.business_id=p_business AND o.status='pending'),
            'deal_claimed',(SELECT count(*) FROM public.crm_sequence_deal_stage_outbox o
                WHERE o.business_id=p_business AND o.status='claimed'),
            'deal_review',(SELECT count(*) FROM public.crm_sequence_deal_stage_outbox o
                WHERE o.business_id=p_business AND o.status='review_required')
        ) INTO v_result FROM public.crm_sequence_candidate_lifecycle l
          LEFT JOIN public.crm_sequence_candidate_admission_policy p ON p.business_id=l.business_id
          WHERE l.business_id=p_business;
        RETURN coalesce(v_result,pg_catalog.jsonb_build_object('status','unavailable'));
    END;
    $fn$"""
WRITE_DDL="""CREATE FUNCTION public.arc_sequence_candidate_admin_transition(
    p_business integer,p_actor integer,p_expected text,p_target text)
    RETURNS text LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_result text;
    BEGIN
        -- Revalidate and stabilize ownership through the write transaction.
        PERFORM b.id FROM public.businesses b
            WHERE b.id=p_business AND b.owner_id=p_actor AND b.deleted_at IS NULL
            FOR SHARE;
        IF NOT FOUND THEN RETURN 'forbidden'; END IF;
        IF pg_catalog.to_regclass('public.crm_sequence_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_deal_stage_outbox') IS NULL
           OR pg_catalog.to_regclass('public.crm_sequence_candidate_admission_policy') IS NULL THEN
            RETURN 'unavailable';
        END IF;
        v_result:=public.arc_sequence_candidate_transition(p_business,p_expected,p_target);
        IF v_result='transitioned' THEN
            INSERT INTO public.crm_sequence_candidate_lifecycle_audit
                (business_id,actor_user_id,previous_state,new_state,changed_at)
            VALUES (p_business,p_actor,p_expected,p_target,
                pg_catalog.clock_timestamp() AT TIME ZONE 'UTC');
        END IF;
        RETURN v_result;
    END;
    $fn$"""
