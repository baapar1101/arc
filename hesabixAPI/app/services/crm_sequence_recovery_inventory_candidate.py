"""Read-only research recovery inventory. No worker credentials or payloads.

Lists unresolved claims and known review-required records. Unproven processing
rows remain visible as blockers, but cannot be quarantined by this contract.
A readiness flag is advisory; write routines recheck all guards under lock.
"""
INVENTORY_SIGNATURE="public.arc_sequence_candidate_recovery_inventory(integer,integer,text,text,text,integer,integer,integer)"
INVENTORY_DDL="""CREATE FUNCTION public.arc_sequence_candidate_recovery_inventory(
    p_business integer,p_actor integer,p_status text,p_source text,
    p_after_source text,p_after_id integer,p_after_step integer,p_limit integer)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_state text; v_items jsonb; v_more boolean; v_cursor jsonb;
        v_now timestamp without time zone;
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM public.businesses b
            WHERE b.id=p_business AND b.owner_id=p_actor AND b.deleted_at IS NULL) THEN
            RETURN jsonb_build_object('status','forbidden');
        END IF;
        IF p_status IS NULL OR p_status NOT IN ('all','unresolved','review_required')
           OR p_source IS NULL OR p_source NOT IN
                ('all','notification','sms','lead_outbox','deal_outbox','unproven_processing')
           OR p_after_source IS NULL OR p_after_source NOT IN
                ('','notification','sms','lead_outbox','deal_outbox','unproven_processing')
           OR p_after_id IS NULL OR p_after_id<0 OR p_after_step IS NULL OR p_after_step<0
           OR (p_after_source='' AND (p_after_id<>0 OR p_after_step<>0))
           OR (p_after_source<>'' AND p_after_id=0)
           OR p_limit IS NULL OR p_limit<1 OR p_limit>100 THEN
            RETURN jsonb_build_object('status','invalid_identity');
        END IF;
        IF to_regclass('public.crm_sequence_stage_outbox') IS NULL
           OR to_regclass('public.crm_sequence_deal_stage_outbox') IS NULL
           OR to_regclass('public.crm_sequence_candidate_processing_claims') IS NULL THEN
            RETURN jsonb_build_object('status','unavailable');
        END IF;
        SELECT state INTO v_state FROM public.crm_sequence_candidate_lifecycle
            WHERE business_id=p_business;
        IF NOT FOUND THEN RETURN jsonb_build_object('status','unavailable'); END IF;
        v_now:=clock_timestamp() AT TIME ZONE 'UTC';
        WITH processing AS (
            SELECT e.id AS enrollment_id,c.step_order,c.action_type,c.claimed_at,
                e.status,e.last_error,e.next_run_at,e.completed_at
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
            WHERE e.business_id=p_business AND e.entity_type='lead'
                AND e.status IN ('processing','review_required')
        ), items AS (
            SELECT CASE action_type WHEN 'notify_assignee' THEN 'notification' ELSE 'sms' END AS source,
                enrollment_id,step_order,claimed_at,status::text,
                coalesce(last_error IN ('cancel_requested:manual_stop','cancel_requested:customer_reply',
                    'cancel_requested:deal_closed',
                    'processing_outcome_unconfirmed_after_cancel_requested:manual_stop',
                    'processing_outcome_unconfirmed_after_cancel_requested:customer_reply',
                    'processing_outcome_unconfirmed_after_cancel_requested:deal_closed',
                    'notification_outcome_unconfirmed_after_cancel:manual_stop',
                    'notification_outcome_unconfirmed_after_cancel:customer_reply',
                    'notification_outcome_unconfirmed_after_cancel:deal_closed',
                    'sms_outcome_unconfirmed_after_cancel:manual_stop',
                    'sms_outcome_unconfirmed_after_cancel:customer_reply',
                    'sms_outcome_unconfirmed_after_cancel:deal_closed'),false) AS cancellation_requested,
                (next_run_at IS NULL AND completed_at IS NULL AND
                    (last_error IS NULL OR last_error IN ('cancel_requested:manual_stop',
                        'cancel_requested:customer_reply','cancel_requested:deal_closed'))) AS valid_claim
            FROM processing
            UNION ALL
            SELECT 'unproven_processing',e.id,0,NULL::timestamp without time zone,e.status::text,
                false,false FROM public.crm_sequence_enrollments e
            WHERE e.business_id=p_business AND e.status='processing'
                AND NOT EXISTS (SELECT 1 FROM processing p WHERE p.enrollment_id=e.id)
            UNION ALL
            SELECT 'lead_outbox',enrollment_id,step_order,claimed_at,status::text,false,true
                FROM public.crm_sequence_stage_outbox WHERE business_id=p_business
                    AND status IN ('claimed','review_required')
            UNION ALL
            SELECT 'deal_outbox',enrollment_id,step_order,claimed_at,status::text,false,true
                FROM public.crm_sequence_deal_stage_outbox WHERE business_id=p_business
                    AND status IN ('claimed','review_required')
        ), page AS (
            SELECT * FROM items
            WHERE (p_source='all' OR source=p_source)
                AND (p_status='all' OR (p_status='unresolved' AND status IN ('processing','claimed'))
                    OR (p_status='review_required' AND status='review_required'))
                AND (source COLLATE "C",enrollment_id,step_order)>
                    (p_after_source COLLATE "C",p_after_id,p_after_step)
            ORDER BY source COLLATE "C",enrollment_id,step_order LIMIT p_limit+1
        ), numbered AS (
            SELECT *,row_number() OVER (ORDER BY source COLLATE "C",enrollment_id,step_order) AS rn
            FROM page
        )
        SELECT coalesce(jsonb_agg(jsonb_build_object(
                'source',source,'enrollment_id',enrollment_id,
                'step_order',CASE WHEN source='unproven_processing' THEN NULL ELSE step_order END,
                'status',status,'claimed_at',to_char(claimed_at,'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
                'stale',coalesce(claimed_at<=v_now-interval '60 minutes',false),
                'cancellation_requested',cancellation_requested,
                'eligible_for_quarantine',coalesce(v_state='draining' AND valid_claim
                    AND status IN ('claimed','processing') AND claimed_at<=v_now-interval '60 minutes',false)
            ) ORDER BY rn) FILTER (WHERE rn<=p_limit),'[]'::jsonb),
            count(*)>p_limit,
            (jsonb_agg(jsonb_build_object('after_source',source,'after_enrollment_id',enrollment_id,
                'after_step_order',step_order)) FILTER (WHERE rn=p_limit))->0
        INTO v_items,v_more,v_cursor FROM numbered;
        RETURN jsonb_build_object('status','ok','lifecycle_state',v_state,'items',v_items,
            'has_more',v_more,'next_cursor',CASE WHEN v_more THEN v_cursor ELSE NULL END,
            'minimum_age_minutes',60);
    END;
    $fn$"""
