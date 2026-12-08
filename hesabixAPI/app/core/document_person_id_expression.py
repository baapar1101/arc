"""PostgreSQL 16+ guarded query expression; not an index definition.

Integrated in the research branch only. Deployment requires database version,
malformed-ID policy, historical index write behavior and query plan review.
"""
import re

from sqlalchemy import Integer, Text, case, cast, func, literal_column, null, text
from sqlalchemy.dialects.postgresql import JSONB


def guarded_int4_expression(text_expression):
    """Return native int4 for valid input, otherwise SQL NULL."""
    # Guard the text before casting. A CAST inside a CASE arm can be
    # constant-folded during planning even when that arm is not selected.
    validated_text = case(
        (func.pg_catalog.pg_input_is_valid(text_expression, "pg_catalog.int4"),
         text_expression),
        else_=null(),
    )
    return cast(validated_text, Integer)


def guarded_document_person_id(extra_info_column):
    """Extract JSON person_id using native PostgreSQL input validation."""
    return guarded_int4_expression(cast(extra_info_column, JSONB)["person_id"].astext)


def candidate_person_id_available(connection):
    """Research-only, per-connection capability probe; never assume from revision alone.

    Catalog or connection errors propagate. An absent or incompatible candidate
    selects the guarded expression, not an unsafe cast. No process-global cache.
    """
    if connection.dialect.name != "postgresql":
        raise RuntimeError("PostgreSQL required")
    row = connection.execute(text("""
        SELECT p.prosrc, pg_get_expr(i.indexprs,i.indrelid) AS expression
          FROM pg_proc p
          JOIN pg_namespace n ON n.oid=p.pronamespace
          JOIN pg_depend d ON d.refclassid='pg_proc'::regclass AND d.refobjid=p.oid
                          AND d.classid='pg_class'::regclass
          JOIN pg_index i ON i.indexrelid=d.objid
          JOIN pg_class idx ON idx.oid=i.indexrelid
          JOIN pg_am am ON am.oid=idx.relam
          JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attname='business_id'
         WHERE p.oid=to_regprocedure('public.arc_person_id_int4_v1_candidate(text)')
           AND p.prorettype='pg_catalog.int4'::regtype AND p.prokind='f'
           AND p.provolatile='i' AND p.proisstrict AND NOT p.prosecdef
           AND p.proparallel='u' AND p.prolang=(SELECT oid FROM pg_language WHERE lanname='plpgsql')
           AND p.proconfig=ARRAY['search_path=pg_catalog']::text[]
           AND has_schema_privilege(current_user,n.oid,'USAGE')
           AND has_function_privilege(current_user,p.oid,'EXECUTE')
           AND NOT EXISTS (
               SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
                WHERE acl.grantee=0 AND acl.privilege_type='EXECUTE')
           AND i.indexrelid=to_regclass('public.ix_documents_business_person_v1_candidate')
           AND i.indrelid=to_regclass('public.documents')
           AND i.indisvalid AND i.indisready AND i.indislive AND NOT i.indisunique
           AND i.indnkeyatts=2 AND i.indnatts=2 AND i.indkey[0]=a.attnum
           AND i.indkey[1]=0 AND i.indpred IS NULL AND am.amname='btree'
    """)).first()
    if row is None:
        return False
    expected_body = ("BEGIN RETURN value::integer; EXCEPTION WHEN "
                     "invalid_text_representation OR numeric_value_out_of_range THEN RETURN NULL; END;")
    if " ".join(row.prosrc.split()) != expected_body:
        return False
    # Do not strip whitespace from string literals such as the JSON key.
    expression = "".join(part if i % 2 else re.sub(r"[\s()]", "", part)
                         for i, part in enumerate(re.split(r"('(?:''|[^'])*')", row.expression or "")))
    expected = "arc_person_id_int4_v1_candidateextra_info::jsonb->>'person_id'::text"
    return expression in (expected, "public." + expected)


def compatible_document_person_id(connection, extra_info_column):
    """Select a candidate expression explicitly; existing callers remain unchanged."""
    if not candidate_person_id_available(connection):
        return guarded_document_person_id(extra_info_column)
    # Fixed literal JSON key matches the expression index, including generic plans.
    key = literal_column("'person_id'", type_=Text())
    extracted = cast(extra_info_column, JSONB).op("->>", return_type=Text())(key)
    return func.public.arc_person_id_int4_v1_candidate(extracted, type_=Integer())


# Database-local, transaction-level advisory lock namespace for cooperating
# person-index readers and migrations. Never reuse for unrelated operations.
PERSON_INDEX_LOCK_NAMESPACE = 4280899
PERSON_INDEX_LOCK_RESOURCE = 1701


def transaction_safe_document_person_id(connection, extra_info_column):
    """Opt-in selector for one explicit READ COMMITTED transaction.

    All versioned queries must execute on this same connection before its
    transaction ends. The lock protocol protects only cooperating migrations,
    not arbitrary DDL or changes made by an external database administrator.
    """
    if connection.dialect.name != "postgresql" or not connection.in_transaction():
        raise RuntimeError("Explicit PostgreSQL transaction required")
    if (connection.get_execution_options().get("isolation_level") == "AUTOCOMMIT"
            or getattr(connection.connection.driver_connection, "autocommit", False)):
        raise RuntimeError("Autocommit is incompatible with transaction lock")
    if connection.get_isolation_level() != "READ COMMITTED":
        return guarded_document_person_id(extra_info_column)
    locked = connection.scalar(text("""
        SELECT pg_catalog.pg_try_advisory_xact_lock_shared(:namespace,:resource)
    """), {"namespace":PERSON_INDEX_LOCK_NAMESPACE,"resource":PERSON_INDEX_LOCK_RESOURCE})
    if locked is not True:
        return guarded_document_person_id(extra_info_column)
    return compatible_document_person_id(connection, extra_info_column)


def application_document_person_id(session, extra_info_column):
    """Default-off entry point; no database probe while disabled.

    Execute the returned expression on the same session connection and
    within the same transaction as the capability probe.
    """
    from app.core.settings import get_settings

    if not get_settings().arc_person_index_enabled:
        return guarded_document_person_id(extra_info_column)
    return transaction_safe_document_person_id(session.connection(), extra_info_column)
