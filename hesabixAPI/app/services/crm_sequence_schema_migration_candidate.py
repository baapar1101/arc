"""Migration rehearsal only, not an Alembic revision or production installer.

All statements require an owner transaction in the disposable fixture.
Do not import from application startup. Existing base-table privileges,
production roles, legacy write paths and operational cutover remain separate.
"""
from app.services import crm_sequence_lifecycle_candidate as lifecycle
from app.services import crm_sequence_admission_candidate as admission
from app.services import crm_sequence_processing_recovery_candidate as processing
from app.services import crm_sequence_lifecycle_admin_candidate as admin
from app.services import crm_sequence_claim_resolution_candidate as resolution
from app.services import crm_sequence_recovery_inventory_candidate as inventory
from app.services.crm_stage_outbox_candidate import stage_outbox_routine_specs

LEAD_TABLE="public.crm_sequence_stage_outbox"
DEAL_TABLE="public.crm_sequence_deal_stage_outbox"
LEAD_DDL="""CREATE TABLE public.crm_sequence_stage_outbox (
                business_id integer NOT NULL REFERENCES public.businesses(id),
                enrollment_id integer NOT NULL REFERENCES public.crm_sequence_enrollments(id),
                step_order integer NOT NULL CHECK (step_order>0),
                lead_id integer NOT NULL REFERENCES public.crm_leads(id),
                old_stage_id integer NOT NULL REFERENCES public.crm_process_stages(id),
                new_stage_id integer NOT NULL REFERENCES public.crm_process_stages(id),
                status varchar(20) NOT NULL DEFAULT 'pending',
                claim_token varchar(32), claimed_at timestamp without time zone,
                finished_at timestamp without time zone, error_code varchar(50),
                CHECK (
                    (status='pending' AND claim_token IS NULL AND claimed_at IS NULL
                        AND finished_at IS NULL AND error_code IS NULL)
                    OR (status='claimed' AND claim_token IS NOT NULL AND claimed_at IS NOT NULL
                        AND finished_at IS NULL AND error_code IS NULL)
                    OR (status='reported_success' AND claim_token IS NOT NULL AND claimed_at IS NOT NULL
                        AND finished_at IS NOT NULL AND error_code IS NULL)
                    OR (status='review_required' AND claim_token IS NOT NULL AND claimed_at IS NOT NULL
                        AND finished_at IS NOT NULL AND error_code IS NOT NULL
                        AND error_code='dispatch_outcome_unconfirmed')
                ),
                created_at timestamp without time zone NOT NULL,
                PRIMARY KEY (business_id,enrollment_id,step_order),
                CHECK (old_stage_id<>new_stage_id)
            )"""
DEAL_DDL="""CREATE TABLE public.crm_sequence_deal_stage_outbox (
                business_id integer NOT NULL REFERENCES public.businesses(id),
                enrollment_id integer NOT NULL REFERENCES public.crm_sequence_enrollments(id),
                step_order integer NOT NULL CHECK (step_order>0),
                deal_id integer NOT NULL REFERENCES public.crm_deals(id),
                old_stage_id integer NOT NULL REFERENCES public.crm_process_stages(id),
                new_stage_id integer NOT NULL REFERENCES public.crm_process_stages(id),
                closure_kind varchar(4), reason_code varchar(50),
                status varchar(20) NOT NULL DEFAULT 'pending',
                claim_token varchar(32), claimed_at timestamp without time zone,
                finished_at timestamp without time zone, error_code varchar(50),
                CHECK (
                    (status='pending' AND claim_token IS NULL AND claimed_at IS NULL
                        AND finished_at IS NULL AND error_code IS NULL)
                    OR (status='claimed' AND claim_token IS NOT NULL AND claimed_at IS NOT NULL
                        AND finished_at IS NULL AND error_code IS NULL)
                    OR (status='reported_success' AND claim_token IS NOT NULL AND claimed_at IS NOT NULL
                        AND finished_at IS NOT NULL AND error_code IS NULL)
                    OR (status='review_required' AND claim_token IS NOT NULL AND claimed_at IS NOT NULL
                        AND finished_at IS NOT NULL AND error_code IS NOT NULL
                        AND error_code='dispatch_outcome_unconfirmed')
                ),
                created_at timestamp without time zone NOT NULL,
                PRIMARY KEY (business_id,enrollment_id,step_order),
                CHECK (old_stage_id<>new_stage_id),
                CHECK ((closure_kind IS NULL AND reason_code IS NULL) OR
                       (closure_kind IS NOT NULL AND closure_kind IN ('won','lost')
                        AND reason_code IS NOT NULL AND length(btrim(reason_code))>0))
            )"""

# Unlike the disposable per-action fixtures, retain provenance when a parent
# deletion is attempted. No implicit cascade or operational purge is approved.
RETAINED_CLAIMS_DDL=processing.CLAIMS_DDL.replace("ON DELETE CASCADE","ON DELETE RESTRICT")
STRICT_TRANSITION_DDL=lifecycle.TRANSITION_DDL.replace(
    "IF p_target IN ('paused','disabled') THEN",
    """IF p_target IN ('paused','disabled') THEN
            IF pg_catalog.to_regclass('public.crm_sequence_stage_outbox') IS NULL
               OR pg_catalog.to_regclass('public.crm_sequence_deal_stage_outbox') IS NULL THEN
                RETURN 'unavailable';
            END IF;""")

DISPATCHER_SCOPE_TABLE="public.crm_sequence_candidate_dispatcher_scope"
DISPATCHER_SCOPE_DDL="""CREATE TABLE public.crm_sequence_candidate_dispatcher_scope (
    login_oid oid NOT NULL,
    business_id integer NOT NULL REFERENCES public.businesses(id),
    PRIMARY KEY (login_oid,business_id)
)"""

SCHEDULER_SCOPE_TABLE="public.crm_sequence_candidate_scheduler_scope"
SCHEDULER_SCOPE_DDL="""CREATE TABLE public.crm_sequence_candidate_scheduler_scope (
    login_oid oid NOT NULL,
    business_id integer NOT NULL REFERENCES public.businesses(id),
    PRIMARY KEY (login_oid,business_id)
)"""
SCHEDULER_SCOPE_SIGNATURE="public.arc_sequence_candidate_scheduler_scope(integer)"
SCHEDULER_GUARD_DDL="""CREATE FUNCTION public.arc_sequence_candidate_scheduler_scope(p_business integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    BEGIN
        IF pg_catalog.current_setting('transaction_isolation')<>'read committed' THEN
            RETURN false;
        END IF;
        PERFORM 1 FROM public.crm_sequence_candidate_scheduler_scope s
            JOIN pg_catalog.pg_roles r ON r.oid=s.login_oid
            WHERE s.business_id=p_business AND r.rolname=SESSION_USER AND r.rolcanlogin
            FOR SHARE OF s SKIP LOCKED;
        RETURN FOUND;
    END;
    $fn$"""
INTERNAL_RUN_SIGNATURE="public.arc_sequence_candidate_lifecycle_running(integer)"
INTERNAL_RUN_DDL=lifecycle.RUN_DDL.replace(
    "public.arc_sequence_candidate_can_run(", "public.arc_sequence_candidate_lifecycle_running(")
SCOPED_RUN_DDL="""CREATE FUNCTION public.arc_sequence_candidate_can_run(p_business integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    BEGIN
        IF public.arc_sequence_candidate_scheduler_scope(p_business) IS DISTINCT FROM true THEN
            RETURN false;
        END IF;
        RETURN public.arc_sequence_candidate_lifecycle_running(p_business);
    END;
    $fn$"""
SCOPED_ADMISSION_DDL=admission.ADMISSION_DDL.replace(
    "        SELECT state INTO v_state",
    """        IF public.arc_sequence_candidate_scheduler_scope(p_business) IS DISTINCT FROM true THEN
            RETURN pg_catalog.jsonb_build_object('status','admission_disabled_or_locked');
        END IF;
        SELECT state INTO v_state""")
# These policies constrain direct producer inserts; the existing CRM tables
# and the worker's pre-existing CRUD grants are deliberately not changed.
PRODUCER_POLICIES=(LEAD_TABLE,DEAL_TABLE,processing.CLAIMS_TABLE)
OUTBOX_IDENTITY_SIGNATURE="public.arc_sequence_candidate_validate_intent(integer,integer,text,integer,integer,integer)"
OUTBOX_IDENTITY_DDL="""CREATE FUNCTION public.arc_sequence_candidate_validate_intent(
    p_business integer,p_enrollment integer,p_kind text,p_entity integer,
    p_old integer,p_new integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    BEGIN
        IF public.arc_sequence_candidate_scheduler_scope(p_business) IS DISTINCT FROM true THEN
            RETURN false;
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.crm_sequence_enrollments e
            JOIN public.crm_sequences q ON q.id=e.sequence_id AND q.business_id=e.business_id
            WHERE e.id=p_enrollment AND e.business_id=p_business
                AND e.entity_type=p_kind AND e.entity_id=p_entity) THEN
            RETURN false;
        END IF;
        IF p_kind='lead' THEN
            RETURN EXISTS (SELECT 1 FROM public.crm_leads l
                JOIN public.crm_process_definitions p ON p.id=l.process_definition_id AND p.business_id=l.business_id
                JOIN public.crm_process_stages a ON a.id=p_old AND a.process_definition_id=p.id
                JOIN public.crm_process_stages b ON b.id=p_new AND b.process_definition_id=p.id
                WHERE l.id=p_entity AND l.business_id=p_business);
        ELSIF p_kind='deal' THEN
            RETURN EXISTS (SELECT 1 FROM public.crm_deals d
                JOIN public.crm_process_definitions p ON p.id=d.process_definition_id AND p.business_id=d.business_id
                JOIN public.crm_process_stages a ON a.id=p_old AND a.process_definition_id=p.id
                JOIN public.crm_process_stages b ON b.id=p_new AND b.process_definition_id=p.id
                WHERE d.id=p_entity AND d.business_id=p_business);
        END IF;
        RETURN false;
    END;
    $fn$"""
PROVENANCE_IDENTITY_SIGNATURE="public.arc_sequence_candidate_validate_provenance(integer,integer,integer,integer,integer,integer,integer,text)"
PROVENANCE_IDENTITY_DDL="""CREATE FUNCTION public.arc_sequence_candidate_validate_provenance(
    p_business integer,p_enrollment integer,p_sequence integer,p_entity integer,
    p_prior integer,p_step integer,p_dedup integer,p_action text)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    BEGIN
        IF public.arc_sequence_candidate_scheduler_scope(p_business) IS DISTINCT FROM true THEN
            RETURN false;
        END IF;
        RETURN EXISTS (SELECT 1 FROM public.crm_sequence_enrollments e
            JOIN public.crm_sequences q ON q.id=e.sequence_id AND q.business_id=e.business_id
            JOIN public.crm_leads l ON l.id=e.entity_id AND l.business_id=e.business_id
            JOIN public.crm_reminder_dedup d ON d.id=p_dedup
                AND d.business_id=e.business_id AND d.entity_type=e.entity_type AND d.entity_id=e.entity_id
            WHERE e.id=p_enrollment AND e.business_id=p_business AND e.sequence_id=p_sequence
                AND e.entity_type='lead' AND e.entity_id=p_entity AND e.current_step_order=p_prior
                AND d.reminder_key=CASE p_action
                    WHEN 'notify_assignee' THEN 'seq_notify:'||e.id||':'||p_step
                    WHEN 'send_sms' THEN 'seq_sms_candidate:'||e.sequence_id||':'||e.id||':'||p_step END);
    END;
    $fn$"""
PRODUCER_CHECKS={
    LEAD_TABLE: "public.arc_sequence_candidate_validate_intent(business_id,enrollment_id,'lead',lead_id,old_stage_id,new_stage_id)",
    DEAL_TABLE: "public.arc_sequence_candidate_validate_intent(business_id,enrollment_id,'deal',deal_id,old_stage_id,new_stage_id)",
    processing.CLAIMS_TABLE: "public.arc_sequence_candidate_validate_provenance(business_id,enrollment_id,sequence_id,entity_id,prior_order,step_order,dedup_id,action_type)",
}

# Research-only core RLS: policies do not grant any new table privileges.
# Existing owner routines bypass RLS deliberately and must validate identities.
# Other non-owner roles have no direct policy in this isolated candidate.
CORE_SCOPE_TABLES={
    "public.crm_sequence_enrollments":("SELECT","UPDATE"),
    "public.crm_sequences":("SELECT",),
    "public.crm_sequence_steps":("SELECT",),
    "public.crm_reminder_dedup":("SELECT","INSERT"),
    "public.crm_leads":("SELECT","UPDATE"),
    "public.crm_deals":("SELECT","UPDATE"),
    "public.crm_activities":("SELECT","INSERT"),
    "public.crm_process_definitions":("SELECT",),
    "public.crm_process_stages":("SELECT",),
    "public.crm_close_reasons":("SELECT",),
    # Only existing person read ACLs are usable; no new grants.
    "public.persons":("SELECT",),
}
STEP_SCOPE_SIGNATURE="public.arc_sequence_candidate_step_scope(integer)"
STEP_SCOPE_DDL="""CREATE FUNCTION public.arc_sequence_candidate_step_scope(p_sequence integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_business integer;
    BEGIN
        SELECT business_id INTO v_business FROM public.crm_sequences WHERE id=p_sequence;
        IF NOT FOUND THEN RETURN false; END IF;
        RETURN public.arc_sequence_candidate_scheduler_scope(v_business);
    END;
    $fn$"""


PROCESS_SCOPE_SIGNATURE="public.arc_sequence_candidate_process_scope(integer)"
PROCESS_SCOPE_DDL="""CREATE FUNCTION public.arc_sequence_candidate_process_scope(p_process integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    DECLARE v_business integer;
    BEGIN
        SELECT business_id INTO v_business FROM public.crm_process_definitions WHERE id=p_process;
        IF NOT FOUND THEN RETURN false; END IF;
        RETURN public.arc_sequence_candidate_scheduler_scope(v_business);
    END;
    $fn$"""
ACTIVITY_SCOPE_SIGNATURE="public.arc_sequence_candidate_validate_task(integer,integer,integer,integer)"
ACTIVITY_SCOPE_DDL="""CREATE FUNCTION public.arc_sequence_candidate_validate_task(
    p_business integer,p_lead integer,p_actor integer,p_assignee integer)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,pg_temp AS $fn$
    BEGIN
        IF public.arc_sequence_candidate_scheduler_scope(p_business) IS DISTINCT FROM true THEN
            RETURN false;
        END IF;
        RETURN EXISTS (SELECT 1 FROM public.crm_leads l
            JOIN public.businesses b ON b.id=l.business_id
            WHERE l.id=p_lead AND l.business_id=p_business AND l.person_id IS NULL
              AND b.deleted_at IS NULL AND b.owner_id=p_actor
              AND (l.assigned_to_user_id IS NULL OR l.assigned_to_user_id=b.owner_id)
              AND p_assignee IS NOT DISTINCT FROM l.assigned_to_user_id);
    END;
    $fn$"""
ACTIVITY_INSERT_CHECK="""public.arc_sequence_candidate_validate_task(
    business_id,lead_id,created_by_user_id,assigned_to_user_id)
    AND person_id IS NULL AND deal_id IS NULL AND telephony_call_id IS NULL
    AND activity_type='task' AND is_task IS TRUE AND status='open'
    AND completed_at IS NULL"""


def _preflight_core_rls(conn):
    for table in sorted(CORE_SCOPE_TABLES):
        conn.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE NOWAIT")
        row=conn.exec_driver_sql(f"""SELECT c.relrowsecurity,c.relforcerowsecurity,
            EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid=c.oid)
            FROM pg_class c WHERE c.oid='{table}'::regclass""").one()
        if any(row):
            raise RuntimeError("Candidate core RLS refused: existing policies or RLS flags")


def _install_core_rls(conn):
    for table,commands in CORE_SCOPE_TABLES.items():
        expr={
            "public.crm_sequence_steps":"public.arc_sequence_candidate_step_scope(sequence_id)",
            "public.crm_process_stages":"public.arc_sequence_candidate_process_scope(process_definition_id)",
        }.get(table,"public.arc_sequence_candidate_scheduler_scope(business_id)")
        conn.exec_driver_sql(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        for command in commands:
            check=(ACTIVITY_INSERT_CHECK if table=="public.crm_activities" and command=="INSERT" else expr)
            clauses=(f"WITH CHECK ({check})" if command=="INSERT" else
                f"USING ({expr})"+(f" WITH CHECK ({expr})" if command=="UPDATE" else ""))
            conn.exec_driver_sql(f"""CREATE POLICY arc_candidate_core_{command.lower()}
                ON {table} FOR {command} TO arc_clean_worker {clauses}""")


def _remove_core_rls(conn):
    # Refuse if the expected policy inventory changed; never remove unrelated policies.
    for table,commands in CORE_SCOPE_TABLES.items():
        row=conn.exec_driver_sql(f"""SELECT c.relrowsecurity,c.relforcerowsecurity,
            ARRAY(SELECT p.polname::text FROM pg_policy p WHERE p.polrelid=c.oid ORDER BY p.polname)
            FROM pg_class c WHERE c.oid='{table}'::regclass""").one()
        if tuple(row[:2])!=(True,False) or sorted(row[2])!=sorted(
                "arc_candidate_core_"+cmd.lower() for cmd in commands):
            raise RuntimeError("Candidate core RLS downgrade refused: policy inventory changed")
    for table,commands in CORE_SCOPE_TABLES.items():
        for command in commands:
            conn.exec_driver_sql(f"DROP POLICY arc_candidate_core_{command.lower()} ON {table}")
        conn.exec_driver_sql(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")


TABLES=(
    (SCHEDULER_SCOPE_TABLE,SCHEDULER_SCOPE_DDL),
    (DISPATCHER_SCOPE_TABLE,DISPATCHER_SCOPE_DDL),
    (lifecycle.LIFECYCLE_TABLE,lifecycle.LIFECYCLE_DDL),
    (admission.POLICY_TABLE,admission.POLICY_DDL),
    (LEAD_TABLE,LEAD_DDL),(DEAL_TABLE,DEAL_DDL),
    (processing.CLAIMS_TABLE,RETAINED_CLAIMS_DDL),
    (processing.AUDIT_TABLE,processing.AUDIT_DDL),
    (admin.AUDIT_TABLE,admin.AUDIT_DDL),
    (resolution.RESOLUTION_AUDIT_TABLE,resolution.RESOLUTION_AUDIT_DDL),
)
ROUTINES=(
    (SCHEDULER_SCOPE_SIGNATURE,SCHEDULER_GUARD_DDL,"arc_clean_worker"),
    (STEP_SCOPE_SIGNATURE,STEP_SCOPE_DDL,"arc_clean_worker"),
    (PROCESS_SCOPE_SIGNATURE,PROCESS_SCOPE_DDL,"arc_clean_worker"),
    (ACTIVITY_SCOPE_SIGNATURE,ACTIVITY_SCOPE_DDL,"arc_clean_worker"),
    (OUTBOX_IDENTITY_SIGNATURE,OUTBOX_IDENTITY_DDL,"arc_clean_worker"),
    (PROVENANCE_IDENTITY_SIGNATURE,PROVENANCE_IDENTITY_DDL,"arc_clean_worker"),
    (INTERNAL_RUN_SIGNATURE,INTERNAL_RUN_DDL,None),
    (lifecycle.RUN_SIGNATURE,SCOPED_RUN_DDL,"arc_clean_worker"),
    (lifecycle.TRANSITION_SIGNATURE,STRICT_TRANSITION_DDL,None),
    (admission.ADMISSION_SIGNATURE,SCOPED_ADMISSION_DDL,"arc_clean_worker"),
    *((sig,ddl.replace("public.arc_sequence_candidate_can_run(",
        "public.arc_sequence_candidate_lifecycle_running("),"arc_clean_dispatcher") for kind in ("lead","deal")
      for sig,ddl in stage_outbox_routine_specs(kind,scoped_dispatcher=True)),
    (processing.RESOLVE_SIGNATURE,processing.RESOLVE_DDL,"arc_clean_runtime"),
    (admin.READ_SIGNATURE,admin.READ_DDL,"arc_clean_runtime"),
    (admin.WRITE_SIGNATURE,admin.WRITE_DDL,"arc_clean_runtime"),
    (resolution.LIST_SIGNATURE,resolution.LIST_DDL,"arc_clean_runtime"),
    (resolution.RESOLVE_SIGNATURE,resolution.RESOLVE_DDL,"arc_clean_runtime"),
    (inventory.INVENTORY_SIGNATURE,inventory.INVENTORY_DDL,"arc_clean_runtime"),
)


def _require_transaction(conn):
    if not conn.in_transaction():
        raise RuntimeError("Explicit migration transaction required")
    if conn.exec_driver_sql("SHOW transaction_isolation").scalar_one()!="read committed":
        raise RuntimeError("Migration rehearsal requires READ COMMITTED")


def install_candidate_schema(conn):
    """Create all objects atomically; no seed, activation, or legacy grants."""
    _require_transaction(conn)
    if "ON DELETE CASCADE" in RETAINED_CLAIMS_DDL or RETAINED_CLAIMS_DDL.count("ON DELETE RESTRICT")!=2:
        raise RuntimeError("Processing history retention transformation mismatch")
    if STRICT_TRANSITION_DDL==lifecycle.TRANSITION_DDL:
        raise RuntimeError("Strict lifecycle schema guard missing")
    # Only fixture roles are accepted. The deployment role provisioning
    # and inherited privilege review are not part of this rehearsal.
    for role in ("arc_clean_worker","arc_clean_runtime","arc_clean_dispatcher"):
        if not conn.exec_driver_sql(f"SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{role}' AND NOT rolcanlogin AND NOT rolsuper AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication AND NOT rolbypassrls)").scalar_one():
            raise RuntimeError("Missing or elevated candidate capability role")
    if SCOPED_ADMISSION_DDL==admission.ADMISSION_DDL or INTERNAL_RUN_DDL==lifecycle.RUN_DDL:
        raise RuntimeError("Scheduler scope transformation mismatch")
    _preflight_core_rls(conn)
    for table,ddl in TABLES:
        conn.exec_driver_sql(ddl)
        conn.exec_driver_sql(f"REVOKE ALL ON TABLE {table} FROM PUBLIC")
    for sig,ddl,role in ROUTINES:
        conn.exec_driver_sql(ddl)
        conn.exec_driver_sql(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        if role is not None:
            conn.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")
    _install_core_rls(conn)
    for table in PRODUCER_POLICIES:
        conn.exec_driver_sql(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        conn.exec_driver_sql(f"""CREATE POLICY arc_candidate_producer_insert ON {table}
            FOR INSERT TO arc_clean_worker
            WITH CHECK ({PRODUCER_CHECKS[table]})""")
    conn.exec_driver_sql(f"""GRANT INSERT (business_id,enrollment_id,sequence_id,entity_id,
        prior_order,step_order,dedup_id,action_type) ON {processing.CLAIMS_TABLE} TO arc_clean_worker""")
    conn.exec_driver_sql(f"""GRANT INSERT (business_id,enrollment_id,step_order,lead_id,
        old_stage_id,new_stage_id,created_at) ON {LEAD_TABLE} TO arc_clean_worker""")
    conn.exec_driver_sql(f"""GRANT INSERT (business_id,enrollment_id,step_order,deal_id,
        old_stage_id,new_stage_id,closure_kind,reason_code,created_at) ON {DEAL_TABLE} TO arc_clean_worker""")


def remove_empty_candidate_schema(conn):
    """Destructive downgrade is allowed only for never-used, empty schema.

    Any policy, intent, provenance, audit or ambiguous enrollment blocks it.
    This conservative refusal is not a production rollback or retention policy.
    The caller must stop all writers before even attempting a real cutover.
    """
    _require_transaction(conn)
    names=sorted([name for name,_ in TABLES]+list(CORE_SCOPE_TABLES))
    for name in names:
        conn.exec_driver_sql(f"LOCK TABLE {name} IN ACCESS EXCLUSIVE MODE NOWAIT")
    for name,_ in TABLES:
        if conn.exec_driver_sql(f"SELECT EXISTS (SELECT 1 FROM {name})").scalar_one():
            raise RuntimeError("Candidate downgrade refused: retained data or policy")
    if conn.exec_driver_sql("""SELECT EXISTS (
        SELECT 1 FROM public.crm_sequence_enrollments
        WHERE status IN ('candidate_ready','processing','review_required'))""").scalar_one():
        raise RuntimeError("Candidate downgrade refused: unresolved or isolated enrollment")
    if conn.exec_driver_sql("""SELECT EXISTS (
        SELECT 1 FROM public.crm_reminder_dedup
        WHERE left(reminder_key,18)='seq_sms_candidate:'
           OR left(reminder_key,11)='seq_notify:')""").scalar_one():
        raise RuntimeError("Candidate downgrade refused: potential dispatch history")
    _remove_core_rls(conn)
    for table in PRODUCER_POLICIES:
        conn.exec_driver_sql(f"DROP POLICY arc_candidate_producer_insert ON {table}")
    for sig,_,_ in reversed(ROUTINES):
        conn.exec_driver_sql(f"DROP FUNCTION {sig}")
    for name,_ in reversed(TABLES):
        conn.exec_driver_sql(f"DROP TABLE {name}")
