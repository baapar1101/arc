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

# Candidate DDL, deliberately not installed by importing this module.
# The owner installs these statements in the same transaction as CREATE_LEDGER.
# Runtime inserts through the restricted reservation routine and updates only state. Server timestamps
# and one-way transitions are enforced even for direct SQL.
GUARD_FUNCTION = "public.arc_crm_recovery_transition_candidate()"
CREATE_TRANSITION_FUNCTION = """
CREATE FUNCTION public.arc_crm_recovery_transition_candidate()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER
SET search_path = pg_catalog
AS $guard$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state IS DISTINCT FROM 'claimed' OR NEW.resolved_at IS NOT NULL THEN
            RAISE EXCEPTION 'Recovery insert must start claimed' USING ERRCODE='23514';
        END IF;
        NEW.claimed_at := statement_timestamp() AT TIME ZONE 'UTC';
        RETURN NEW;
    END IF;
    IF OLD.state IS DISTINCT FROM 'claimed'
       OR NEW.state IS NULL
       OR NEW.state NOT IN ('reported_success','review_required')
       OR NEW.dedup_id IS DISTINCT FROM OLD.dedup_id
       OR NEW.claimed_at IS DISTINCT FROM OLD.claimed_at
       OR NEW.resolved_at IS DISTINCT FROM OLD.resolved_at THEN
        RAISE EXCEPTION 'Invalid recovery transition' USING ERRCODE='23514';
    END IF;
    NEW.resolved_at := statement_timestamp() AT TIME ZONE 'UTC';
    RETURN NEW;
END;
$guard$
"""
CREATE_TRANSITION_TRIGGER = """
CREATE TRIGGER arc_crm_recovery_transition_guard
BEFORE INSERT OR UPDATE ON public.arc_crm_reminder_recovery_candidate
FOR EACH ROW EXECUTE FUNCTION public.arc_crm_recovery_transition_candidate()
"""



RESERVE_FUNCTION = "public.arc_crm_recovery_reserve_candidate(integer,text,integer,text)"
CREATE_RESERVE_FUNCTION = """
CREATE FUNCTION public.arc_crm_recovery_reserve_candidate(
    p_business_id integer, p_entity_type text, p_entity_id integer, p_reminder_key text
) RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $reserve$
DECLARE
    new_id integer;
BEGIN
    IF p_business_id IS NULL OR p_business_id <= 0
       OR p_entity_id IS NULL OR p_entity_id <= 0
       OR p_entity_type IS NULL OR p_entity_type NOT IN ('lead','deal','activity')
       OR p_reminder_key IS NULL OR length(btrim(p_reminder_key))=0
       OR length(p_reminder_key)>255 THEN
        RAISE EXCEPTION 'Invalid recovery reservation identity' USING ERRCODE='22023';
    END IF;
    INSERT INTO public.crm_reminder_dedup
        (business_id,entity_type,entity_id,reminder_key,sent_at)
    VALUES (p_business_id,p_entity_type,p_entity_id,p_reminder_key,now() AT TIME ZONE 'UTC')
    ON CONFLICT (business_id,entity_type,entity_id,reminder_key) DO NOTHING
    RETURNING id INTO new_id;
    IF new_id IS NULL THEN
        RETURN NULL;
    END IF;
    INSERT INTO public.arc_crm_reminder_recovery_candidate (dedup_id)
    VALUES (new_id);
    RETURN new_id;
END;
$reserve$
"""


def reserve(conn, business_id, entity_type, entity_id, reminder_key):
    """Reserve only a newly inserted natural-key claim through restricted SQL.

    Existing dedup IDs are never accepted by the reservation routine.
    The caller still owns the transaction and must commit before dispatch.
    This is not a tenant authorization boundary; the worker is cross-tenant.
    """
    return conn.execute(text("""
        SELECT public.arc_crm_recovery_reserve_candidate(
            :business_id,:entity_type,:entity_id,:reminder_key)
    """), dict(business_id=business_id,entity_type=entity_type,
               entity_id=entity_id,reminder_key=reminder_key)).scalar_one()


def record_report(conn, dedup_id, *, reported_success):
    """One-way compare-and-set outcome. False/unknown requires manual review."""
    if type(reported_success) is not bool:
        raise ValueError("Provider result must be explicit")
    state = "reported_success" if reported_success else "review_required"
    result = conn.execute(text("""
        UPDATE public.arc_crm_reminder_recovery_candidate
           SET state=:state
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


# CI-only Alembic Operations entrypoints. No revision is registered in the
# active graph. The fingerprint is a rehearsal receipt, not a live approval.
FIXTURE_ROLE_MAPPING = {
    "migration_role": "arc_clean_owner",
    "runtime_role": "arc_clean_worker_login",
    "grant_role": "arc_clean_worker",
}


def _migration_fixture(op, mapping):
    import os
    from arc_clean_schema_rehearsal import check_fixture, validate_environment
    if mapping != FIXTURE_ROLE_MAPPING:
        raise RuntimeError("Explicit fixture recovery role mapping required")
    marker, _ = validate_environment(os.environ)
    conn = op.get_bind()
    if conn.dialect.name != "postgresql" or not conn.in_transaction():
        raise RuntimeError("Transactional PostgreSQL fixture required")
    check_fixture(conn, marker, require_empty=False)
    if conn.get_isolation_level() != "READ COMMITTED":
        raise RuntimeError("READ COMMITTED required")
    if int(conn.scalar(text("SHOW server_version_num"))) < 160000:
        raise RuntimeError("PostgreSQL 16+ required")
    op.execute("SET LOCAL lock_timeout = '5s'")
    # Always lock the parent before the ledger. Ordinary claims insert into
    # the parent first, so use the same order for lifecycle operations.
    op.execute("LOCK TABLE public.crm_reminder_dedup IN SHARE ROW EXCLUSIVE MODE")
    rows = conn.execute(text("""
        SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,
               rolreplication,rolbypassrls
          FROM pg_roles WHERE rolname IN (:owner,:login,:grant_role)
    """), {"owner":mapping["migration_role"],"login":mapping["runtime_role"],
           "grant_role":mapping["grant_role"]}).all()
    if {r[0]:tuple(r[1:]) for r in rows} != {
        mapping["migration_role"]:(True,False,False,False,False,False),
        mapping["runtime_role"]:(True,False,False,False,False,False),
        mapping["grant_role"]:(False,False,False,False,False,False),
    }:
        raise RuntimeError("Unexpected recovery role attributes")
    role = conn.execute(text("""
        SELECT pg_has_role(:login,:grant_role,'USAGE'),
               pg_has_role(:login,:owner,'MEMBER'),
               pg_has_role(:grant_role,:owner,'MEMBER'),
               has_schema_privilege(:login,'public','USAGE'),
               has_schema_privilege(:login,'public','CREATE'),
               has_table_privilege(:login,'public.crm_reminder_dedup','SELECT'),
               has_table_privilege(:login,'public.crm_reminder_dedup','INSERT'),
               has_table_privilege(:login,'public.crm_reminder_dedup','UPDATE'),
               has_table_privilege(:login,'public.crm_reminder_dedup','DELETE'),
               has_sequence_privilege(:login,pg_get_serial_sequence(
                   'public.crm_reminder_dedup','id'),'USAGE')
    """), {"owner":mapping["migration_role"],"login":mapping["runtime_role"],
           "grant_role":mapping["grant_role"]}).one()
    if tuple(role)!=(True,False,False,True,False,True,True,False,False,True):
        raise RuntimeError("Unexpected recovery runtime privileges")
    parent = conn.execute(text("""
        SELECT pg_get_userbyid(c.relowner),c.relkind,
               EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conrelid=c.oid
                   AND k.contype='u' AND k.convalidated AND NOT k.condeferrable
                   AND pg_get_constraintdef(k.oid)=
                       'UNIQUE (business_id, entity_type, entity_id, reminder_key)')
          FROM pg_class c WHERE c.oid=to_regclass('public.crm_reminder_dedup')
    """)).one()
    if tuple(parent)!=(mapping["migration_role"],"r",True):
        raise RuntimeError("Recovery parent contract mismatch")
    return conn, marker


def _migration_state(conn):
    return tuple(conn.execute(text("""
        SELECT to_regclass(:table) IS NOT NULL,
               to_regprocedure(:routine) IS NOT NULL,
               to_regprocedure(:reserve) IS NOT NULL
    """), {"table":TABLE,"routine":GUARD_FUNCTION,"reserve":RESERVE_FUNCTION}).one())


def _migration_fingerprint(conn, marker):
    from arc_clean_schema_rehearsal import schema_manifest, security_manifest
    # Conservative whole-fixture comparison: unrelated schema/ACL changes
    # also refuse downgrade. No row data is exported in this receipt.
    return {"schema_sha256":schema_manifest(conn)["sha256"],
            "security_sha256":security_manifest(conn,marker)["sha256"]}


def upgrade_recovery_candidate(op, *, release_role_mapping):
    conn, marker = _migration_fixture(op, release_role_mapping)
    if _migration_state(conn)!=(False,False,False):
        raise RuntimeError("Recovery candidate objects must be absent")
    baseline = _migration_fingerprint(conn, marker)
    op.execute(CREATE_LEDGER)
    op.execute(CREATE_TRANSITION_FUNCTION)
    op.execute(CREATE_TRANSITION_TRIGGER)
    op.execute(f"REVOKE ALL ON FUNCTION {GUARD_FUNCTION} FROM PUBLIC")
    op.execute(CREATE_RESERVE_FUNCTION)
    op.execute(f"REVOKE ALL ON FUNCTION {RESERVE_FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {RESERVE_FUNCTION} TO arc_clean_worker")
    op.execute(f"GRANT SELECT ON {TABLE} TO arc_clean_worker")
    op.execute(f"GRANT UPDATE (state) ON {TABLE} TO arc_clean_worker")
    if _migration_state(conn)!=(True,True,True):
        raise RuntimeError("Recovery candidate installation incomplete")
    # Verify effective column ACL, trigger binding and restricted execution.
    role = conn.execute(text("""
        SELECT has_table_privilege('arc_clean_worker_login',:table,'SELECT'),
               has_table_privilege('arc_clean_worker_login',:table,'INSERT'),
               has_table_privilege('arc_clean_worker_login',:table,'UPDATE'),
               has_table_privilege('arc_clean_worker_login',:table,'DELETE'),
               has_column_privilege('arc_clean_worker_login',:table,'dedup_id','INSERT'),
               has_column_privilege('arc_clean_worker_login',:table,'state','UPDATE'),
               has_column_privilege('arc_clean_worker_login',:table,'resolved_at','UPDATE'),
               has_function_privilege('arc_clean_worker_login',:routine,'EXECUTE'),
               has_function_privilege('arc_clean_worker_login',:reserve,'EXECUTE'),
               has_function_privilege('arc_clean_login',:reserve,'EXECUTE'),
               EXISTS (SELECT 1 FROM pg_proc p WHERE p.oid=to_regprocedure(:reserve)
                   AND p.prosecdef AND pg_get_userbyid(p.proowner)='arc_clean_owner'
                   AND p.proconfig=ARRAY['search_path=pg_catalog, pg_temp']
                   AND NOT EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                       WHERE a.grantee=0 AND a.privilege_type='EXECUTE')),
               EXISTS (SELECT 1 FROM pg_trigger t WHERE t.tgrelid=to_regclass(:table)
                   AND t.tgfoid=to_regprocedure(:routine) AND NOT t.tgisinternal
                   AND t.tgenabled='O' AND t.tgtype=23)
    """), {"table":TABLE,"routine":GUARD_FUNCTION,"reserve":RESERVE_FUNCTION}).one()
    if tuple(role)!=(True,False,False,False,False,True,False,False,True,False,True,True):
        raise RuntimeError("Recovery trigger or runtime ACL contract mismatch")
    return {"before":baseline,"installed":_migration_fingerprint(conn,marker),
            "live_migration_authorized":False}


def downgrade_recovery_candidate(op, *, release_role_mapping, upgrade_receipt):
    conn, marker = _migration_fixture(op, release_role_mapping)
    if _migration_state(conn)!=(True,True,True):
        raise RuntimeError("Expected complete recovery candidate")
    op.execute(f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE")
    if (not isinstance(upgrade_receipt,dict)
            or upgrade_receipt.get("live_migration_authorized") is not False
            or _migration_fingerprint(conn,marker)!=upgrade_receipt.get("installed")):
        raise RuntimeError("Recovery candidate catalog or ACL drift")
    if conn.scalar(text(f"SELECT EXISTS (SELECT 1 FROM {TABLE})")):
        raise RuntimeError("Recovery history exists; destructive downgrade refused")
    op.execute(f"DROP FUNCTION {RESERVE_FUNCTION}")
    op.execute(f"DROP TABLE {TABLE}")
    op.execute(f"DROP FUNCTION {GUARD_FUNCTION}")
    if (_migration_state(conn)!=(False,False,False)
            or _migration_fingerprint(conn,marker)!=upgrade_receipt.get("before")):
        raise RuntimeError("Recovery downgrade baseline mismatch")
