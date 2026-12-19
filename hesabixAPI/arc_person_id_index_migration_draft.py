"""CI-only Alembic Operations draft; deliberately outside migrations/versions.

Never import into the active migration graph or run on a live database.
The eventual revision needs independently reviewed role mapping, rollout,
lock duration and historical-schema equivalence.
"""
import re

import sqlalchemy as sa

LEGACY = "ix_documents_extra_info_person_id"
CANDIDATE = "ix_documents_business_person_v1_candidate"
ROUTINE = "arc_person_id_int4_v1_candidate"
RUNTIME = "arc_clean_runtime"
ROUTINE_BODY = """
        BEGIN
            RETURN value::integer;
        EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
            RETURN NULL;
        END;
        """


def _compact_expression(value):
    # Preserve SQL string literals: whitespace inside a JSON key is significant.
    return "".join(part if i % 2 else re.sub(r"[\s()]", "", part)
                   for i, part in enumerate(re.split(r"(\x27(?:\x27\x27|[^\x27])*\x27)", value or "")))


def _fixture(op):
    import os
    from arc_clean_schema_rehearsal import check_fixture, validate_environment
    marker, _ = validate_environment(os.environ)
    conn = op.get_bind()
    if conn.dialect.name != "postgresql" or not conn.in_transaction():
        raise RuntimeError("Transactional PostgreSQL fixture required")
    check_fixture(conn, marker, require_empty=False)
    if int(conn.scalar(sa.text("SHOW server_version_num"))) < 160000:
        raise RuntimeError("PostgreSQL 16+ required")
    role = conn.execute(sa.text("""
        SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
               rolreplication, rolbypassrls,
               pg_has_role('arc_clean_runtime','arc_clean_owner','MEMBER')
          FROM pg_roles WHERE rolname='arc_clean_runtime'
    """)).one()
    if tuple(role) != (False, False, False, False, False, False, False):
        raise RuntimeError("Unexpected fixture runtime role")
    from app.core.document_person_id_expression import (
        PERSON_INDEX_LOCK_NAMESPACE, PERSON_INDEX_LOCK_RESOURCE,
    )
    op.execute("SET LOCAL lock_timeout = '5s'")
    # Acquire the cooperative schema lock before any documents table lock.
    conn.execute(sa.text("""
        SELECT pg_catalog.pg_advisory_xact_lock(:namespace,:resource)
    """), {"namespace":PERSON_INDEX_LOCK_NAMESPACE,"resource":PERSON_INDEX_LOCK_RESOURCE})
    op.execute("LOCK TABLE public.documents IN SHARE ROW EXCLUSIVE MODE")
    return conn


def state(conn):
    return tuple(conn.execute(sa.text("""
        SELECT to_regclass('public.ix_documents_extra_info_person_id') IS NOT NULL,
               to_regclass('public.ix_documents_business_person_v1_candidate') IS NOT NULL,
               to_regprocedure('public.arc_person_id_int4_v1_candidate(text)') IS NOT NULL
    """)).one())


def _legacy_contract(conn):
    row = conn.execute(sa.text("""
        SELECT i.indisvalid AND i.indisready AND NOT i.indisunique
               AND i.indnkeyatts=1 AND i.indnatts=1
               AND i.indkey[0]=0 AND am.amname='btree',
               pg_get_expr(i.indexprs,i.indrelid),
               pg_get_expr(i.indpred,i.indrelid)
          FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
          JOIN pg_am am ON am.oid=c.relam
         WHERE i.indexrelid=to_regclass('public.ix_documents_extra_info_person_id')
           AND i.indrelid=to_regclass('public.documents')
    """)).one()
    compact = _compact_expression
    if (row[0] is not True or
            compact(row[1]) != "extra_info::jsonb->>'person_id'::text::integer" or
            compact(row[2]) != "extra_infoISNOTNULL"):
        raise RuntimeError("Historical index definition mismatch")


def _candidate_contract(conn):
    row = conn.execute(sa.text("""
        SELECT i.indisvalid AND i.indisready AND NOT i.indisunique
               AND i.indnkeyatts=2 AND i.indnatts=2
               AND i.indkey[0]=a.attnum AND i.indkey[1]=0
               AND i.indpred IS NULL AND am.amname='btree'
               AND i.indexprs IS NOT NULL,
               pg_get_expr(i.indexprs,i.indrelid),
               EXISTS (SELECT 1 FROM pg_depend d
                       WHERE d.classid='pg_class'::regclass AND d.objid=i.indexrelid
                         AND d.refclassid='pg_proc'::regclass
                         AND d.refobjid=to_regprocedure('public.arc_person_id_int4_v1_candidate(text)'))
          FROM pg_index i JOIN pg_class idx ON idx.oid=i.indexrelid
          JOIN pg_am am ON am.oid=idx.relam
          JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attname='business_id'
         WHERE i.indexrelid=to_regclass('public.ix_documents_business_person_v1_candidate')
           AND i.indrelid=to_regclass('public.documents')
    """)).one()
    routine = conn.execute(sa.text("""
        SELECT p.provolatile='i' AND p.proisstrict AND NOT p.prosecdef
               AND p.proparallel='u' AND p.prorettype='pg_catalog.int4'::regtype
               AND p.prokind='f' AND p.prolang=(SELECT oid FROM pg_language WHERE lanname='plpgsql')
               AND p.proconfig @> ARRAY['search_path=pg_catalog']::text[]
               AND has_function_privilege('arc_clean_runtime',p.oid,'EXECUTE')
               AND NOT EXISTS (
                   SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                    WHERE a.grantee=0 AND a.privilege_type='EXECUTE'
               ), p.prosrc
          FROM pg_proc p
         WHERE p.oid=to_regprocedure('public.arc_person_id_int4_v1_candidate(text)')
    """)).one()
    expression = _compact_expression(row[1])
    expected = "arc_person_id_int4_v1_candidateextra_info::jsonb->>'person_id'::text"
    if (row[0] is not True or row[2] is not True or
            expression not in (expected, "public." + expected) or
            routine[0] is not True or routine[1] != ROUTINE_BODY):
        raise RuntimeError("Candidate index or routine contract mismatch")


def _review_release_roles(conn, *, migration_role, runtime_role, grant_role):
    """Shared read-only identity and effective privilege checks."""
    if conn.dialect.name != "postgresql" or not conn.in_transaction():
        raise RuntimeError("Transactional PostgreSQL connection required")
    if conn.get_isolation_level() != "READ COMMITTED":
        raise RuntimeError("Preflight requires READ COMMITTED")
    if int(conn.scalar(sa.text("SHOW server_version_num"))) < 160000:
        raise RuntimeError("PostgreSQL 16+ required")
    if len({migration_role, runtime_role, grant_role}) != 3:
        raise RuntimeError("Separate migration, runtime login and grant roles required")
    identity = conn.execute(sa.text("""
        SELECT current_user, session_user, pg_is_in_recovery(),
               pg_get_userbyid(c.relowner), c.relkind
          FROM pg_class c WHERE c.oid=to_regclass('public.documents')
    """)).one()
    if tuple(identity)!=(migration_role,migration_role,False,migration_role,"r"):
        raise RuntimeError("Migration identity or document ownership mismatch")
    role_rows = conn.execute(sa.text("""
        SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
               rolreplication, rolbypassrls
          FROM pg_roles WHERE rolname IN (:migration,:runtime,:grant_role)
    """), {"migration":migration_role,"runtime":runtime_role,"grant_role":grant_role}).all()
    roles = {r[0]:tuple(r[1:]) for r in role_rows}
    if roles != {migration_role:(True,False,False,False,False,False),
                 runtime_role:(True,False,False,False,False,False),
                 grant_role:(False,False,False,False,False,False)}:
        raise RuntimeError("Role attributes do not meet release contract")
    grants = conn.execute(sa.text("""
        SELECT pg_has_role(:runtime,:grant_role,'USAGE'),
               pg_has_role(:runtime,:migration,'MEMBER'),
               pg_has_role(:grant_role,:migration,'MEMBER'),
               has_schema_privilege(:runtime,'public','USAGE'),
               has_schema_privilege(:runtime,'public','CREATE'),
               has_table_privilege(:runtime,'public.documents','SELECT'),
               has_table_privilege(:runtime,'public.documents','INSERT'),
               has_table_privilege(:runtime,'public.documents','UPDATE'),
               has_sequence_privilege(:runtime,
                   pg_get_serial_sequence('public.documents','id'),'USAGE')
    """), {"migration":migration_role,"runtime":runtime_role,"grant_role":grant_role}).one()
    if tuple(grants)!=(True,False,False,True,False,True,True,True,True):
        raise RuntimeError("Runtime membership or document privileges mismatch")


def review_release_preflight(conn, *, migration_role, runtime_role, grant_role):
    """Read-only research contract; does not authorize or perform migration.

    Role names are explicit inputs, not inferred from connection URLs.
    Caller must authenticate runtime separately and repeat checks under
    migration locks immediately before any future approved DDL.
    """
    _review_release_roles(conn, migration_role=migration_role,
                          runtime_role=runtime_role, grant_role=grant_role)
    if state(conn)!=(True,False,False):
        raise RuntimeError("Preflight requires exact historical index state")
    _legacy_contract(conn)
    incompatible = conn.scalar(sa.text("""
        SELECT EXISTS (SELECT 1 FROM public.documents
         WHERE pg_catalog.pg_input_is_valid(extra_info::jsonb->>'person_id',
                                             'pg_catalog.int4') IS FALSE)
    """))
    if incompatible is not False:
        raise RuntimeError("Incompatible historical person IDs")
    return {"identity_verified":True,"role_mapping_verified":True,
            "legacy_index_verified":True,"visible_data_compatible":True,
            "live_migration_authorized":False}


def _check_fixture_mapping(mapping):
    # The actual DDL grants the fixed fixture role, so a different
    # reviewed mapping must never be accepted by this CI-only draft.
    if mapping != {"migration_role":"arc_clean_owner",
                   "runtime_role":"arc_clean_login","grant_role":RUNTIME}:
        raise RuntimeError("Explicit fixture release role mapping required")


def upgrade_candidate(op, *, release_role_mapping=None):
    conn = _fixture(op)
    if release_role_mapping is not None:
        _check_fixture_mapping(release_role_mapping)
        # _fixture has acquired the exclusive advisory lock and the
        # write-blocking table lock. Revalidate inside this transaction,
        # not from a previously issued preflight receipt.
        review_release_preflight(conn, **release_role_mapping)
    if state(conn) != (True,False,False):
        raise RuntimeError("Expected exact historical baseline")
    _legacy_contract(conn)
    op.execute(f"""
        CREATE FUNCTION public.arc_person_id_int4_v1_candidate(value text)
        RETURNS integer
        LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL UNSAFE SECURITY INVOKER
        SET search_path = pg_catalog
        AS $function${ROUTINE_BODY}$function$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.arc_person_id_int4_v1_candidate(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.arc_person_id_int4_v1_candidate(text) TO arc_clean_runtime")
    op.execute("""
        CREATE INDEX ix_documents_business_person_v1_candidate
            ON public.documents (business_id,
                public.arc_person_id_int4_v1_candidate(extra_info::jsonb->>'person_id'))
    """)
    _candidate_contract(conn)
    if state(conn) != (True,True,True):
        raise RuntimeError("Candidate not ready before cutover")
    op.drop_index(LEGACY, table_name="documents", schema="public")
    if state(conn) != (False,True,True):
        raise RuntimeError("Unexpected cutover state")


def downgrade_candidate(op, *, release_role_mapping=None):
    conn = _fixture(op)
    if release_role_mapping is not None:
        _check_fixture_mapping(release_role_mapping)
        _review_release_roles(conn, **release_role_mapping)
    if state(conn) != (False,True,True):
        raise RuntimeError("Expected exact candidate baseline")
    _candidate_contract(conn)
    if release_role_mapping is not None:
        allowed = conn.scalar(sa.text("""
            SELECT has_function_privilege(:runtime,
                'public.arc_person_id_int4_v1_candidate(text)','EXECUTE')
        """), {"runtime":release_role_mapping["runtime_role"]})
        if allowed is not True:
            raise RuntimeError("Runtime candidate EXECUTE permission mismatch")
    if conn.scalar(sa.text("""
        SELECT EXISTS (SELECT 1 FROM public.documents
          WHERE pg_catalog.pg_input_is_valid(extra_info::jsonb->>'person_id',
                                            'pg_catalog.int4') IS FALSE)
    """)):
        raise ValueError("Legacy restore blocked by incompatible JSON")
    # Even zero visible incompatible rows is not a guarantee that CREATE
    # INDEX will succeed. Leave any DDL failure to the outer transaction.
    op.execute("""
        CREATE INDEX ix_documents_extra_info_person_id
        ON public.documents ((CAST(extra_info::jsonb->>'person_id' AS integer)))
        WHERE extra_info IS NOT NULL
    """)
    _legacy_contract(conn)
    op.drop_index(CANDIDATE, table_name="documents", schema="public")
    op.execute("DROP FUNCTION public.arc_person_id_int4_v1_candidate(text)")
    if state(conn) != (True,False,False):
        raise RuntimeError("Unexpected downgrade state")
