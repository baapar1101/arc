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

TABLES=(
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
    (lifecycle.RUN_SIGNATURE,lifecycle.RUN_DDL,"arc_clean_worker"),
    (lifecycle.TRANSITION_SIGNATURE,STRICT_TRANSITION_DDL,None),
    (admission.ADMISSION_SIGNATURE,admission.ADMISSION_DDL,"arc_clean_worker"),
    *((sig,ddl,"arc_clean_dispatcher") for kind in ("lead","deal")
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
    for table,ddl in TABLES:
        conn.exec_driver_sql(ddl)
        conn.exec_driver_sql(f"REVOKE ALL ON TABLE {table} FROM PUBLIC")
    for sig,ddl,role in ROUTINES:
        conn.exec_driver_sql(ddl)
        conn.exec_driver_sql(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        if role is not None:
            conn.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")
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
    names=sorted([name for name,_ in TABLES]+[
        "public.crm_sequence_enrollments","public.crm_reminder_dedup"])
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
    for sig,_,_ in reversed(ROUTINES):
        conn.exec_driver_sql(f"DROP FUNCTION {sig}")
    for name,_ in reversed(TABLES):
        conn.exec_driver_sql(f"DROP TABLE {name}")
