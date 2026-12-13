#!/usr/bin/env python3
"""Experimental CI-only clean schema rehearsal. Never a deployment operator."""
import json
import os
import re
import sys

HOST = "127.0.0.1"
PORT = 15432
DATABASE = "arc_clean_rehearsal"
OWNER = "arc_clean_owner"
PASSWORD = "arc-clean-fixture-only"
REQUIRED = {
    "users": {"id"},
    "notification_event_types": {"code", "requires_approval", "available_variables"},
    "notification_outbox": {"id", "status", "next_attempt_at", "payload", "retry_count"},
    "notification_delivery_attempts": {"id", "outbox_id", "success"},
    "crm_reminder_dedup": {"business_id", "entity_type", "entity_id", "reminder_key"},
    "crm_sequence_enrollments": {"id", "status", "next_run_at", "completed_at"},
    "notification_templates": {"event_key", "channel", "locale", "body"},
    "business_notification_templates": {"id", "business_id"},
    "notification_moderation_queue": {"id", "business_id"},
    "notification_send_logs": {"id", "business_id"},
    "notification_daily_stats": {"id", "business_id"},
    "user_notification_settings": {"id", "user_id"},
    "user_inapp_alert_preferences": {"user_id"},
    "ai_prompts": {"prompt_key", "user_id", "is_default", "content"},
    "ai_skill_packages": {"skill_slug", "is_official", "owner_business_id", "allowed_tool_names"},
    "ai_models": {"code", "provider", "model_id", "is_active"},
    "ai_eval_schedule": {"id", "enabled", "business_id"},
    "ai_provider_credentials": {"id"},
    "ai_configs": {"id"},
    "ai_eval_runs": {"id"},
    "businesses": {"id", "deleted_at"},
    "documents": {"id"},
    "business_credit_settings": {"id", "business_id"},
    "business_document_numbering_settings": {"id", "business_id", "document_type"},
    "document_code_reservations": {"id", "business_id", "code"},
    "document_number_counters": {"id", "business_id", "last_number"},
    "installment_plan_templates": {"id", "business_id"},
    "quick_sales_settings": {"id", "business_id"},
    "system_settings": {"id", "key"},
    "document_lines": {"id"},
    "telephony_pbx_connections": {"id", "business_id", "is_active", "connector_token_hash"},
}
EXPECTED_HEAD = "20261201_000001_ai_skills_repair"


def validate_environment(env):
    required = {
        "GITHUB_ACTIONS": "true",
        "ARC_CLEAN_SCHEMA_REHEARSAL": "1",
        "HESABIX_ENV_FILE": "/dev/null",
        "DB_HOST": HOST, "DB_PORT": str(PORT),
        "DB_NAME": DATABASE, "DB_USER": OWNER, "DB_PASSWORD": PASSWORD,
        "ENVIRONMENT": "development", "REDIS_ENABLED": "false",
        "HESABIX_BACKGROUND_JOBS_ENABLED": "false",
        "SQLALCHEMY_ECHO": "false",
    }
    if any(env.get(k) != v for k, v in required.items()):
        raise ValueError("Explicit disposable CI environment required")
    forbidden = ("ARC_DATABASE_URL", "ARC_MIGRATION_DATABASE_URL", "DATABASE_URL",
                 "VERCEL", "VERCEL_ENV", "PGSERVICE", "PGSERVICEFILE")
    if any(k in env for k in forbidden) or any(k.startswith("PG") for k in env):
        raise ValueError("Ambient database configuration refused")
    marker = env.get("ARC_CLEAN_FIXTURE_MARKER", "")
    commit = env.get("ARC_CLEAN_REHEARSAL_COMMIT", "")
    if not re.fullmatch(r"arc-clean-rehearsal:[0-9]+:[0-9]+", marker):
        raise ValueError("Fixture marker required")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Exact source commit required")
    return marker, commit


def check_fixture(conn, marker, *, require_empty):
    import sqlalchemy as sa
    row = conn.execute(sa.text("""
        SELECT current_database(), current_user, session_user,
               pg_get_userbyid(d.datdba), r.rolsuper, r.rolcreaterole,
               r.rolcreatedb, r.rolreplication, r.rolbypassrls,
               pg_is_in_recovery(), shobj_description(d.oid, 'pg_database')
          FROM pg_database d JOIN pg_roles r ON r.rolname=current_user
         WHERE d.datname=current_database()
    """)).one()
    if tuple(row) != (DATABASE, OWNER, OWNER, OWNER, False, False, False,
                      False, False, False, marker):
        raise RuntimeError("Disposable fixture identity not confirmed")
    if require_empty:
        row = conn.execute(sa.text("""
            SELECT EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                  AND c.relkind IN ('r','p','v','m','f','S')
            ), EXISTS (
                SELECT 1 FROM pg_namespace
                 WHERE nspname !~ '^pg_' AND nspname NOT IN ('public','information_schema')
            ), EXISTS (
                SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='public'
            )
        """)).one()
        if tuple(row) != (False, False, False):
            raise RuntimeError("Fixture is not empty; never overwrite")


def foreign_key_issues(metadata):
    """Resolve every declared reference before DDL, reporting code identifiers only."""
    from sqlalchemy.exc import NoReferencedTableError, NoReferencedColumnError

    def identifier(value):
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,255}", value):
            return value
        return "<unavailable>"

    issues = []
    for table in sorted(metadata.tables.values(), key=lambda item: item.key):
        for fk in sorted(table.foreign_keys, key=lambda item: (item.parent.key, item.target_fullname)):
            try:
                fk.column
            except (NoReferencedTableError, NoReferencedColumnError) as exc:
                issues.append({
                    "source_table": identifier(table.key),
                    "source_column": identifier(fk.parent.key),
                    "target": identifier(fk.target_fullname),
                    "error": type(exc).__name__,
                })
    return issues


def expected_fk_signatures(metadata):
    """Preserve composite column order and FK semantics, not generated names."""
    def action(value):
        return (value or "NO ACTION").upper()
    result = []
    for table in metadata.tables.values():
        for fk in table.foreign_key_constraints:
            result.append((
                table.schema or "public", table.name,
                tuple(element.parent.name for element in fk.elements),
                fk.elements[0].column.table.schema or "public",
                fk.elements[0].column.table.name,
                tuple(element.column.name for element in fk.elements),
                action(fk.onupdate), action(fk.ondelete),
                (fk.match or "SIMPLE").upper(),
                bool(fk.deferrable),
                (fk.initially or "IMMEDIATE").upper() == "DEFERRED",
                True,
            ))
    return result


def fk_signature_differences(expected, actual):
    """Multiset comparison catches missing, extra, duplicate and changed FKs."""
    from collections import Counter
    want, got = Counter(expected), Counter(actual)
    return sorted((want - got).elements()), sorted((got - want).elements())


def catalog_fk_signatures(conn):
    import sqlalchemy as sa
    actions = {"a":"NO ACTION", "r":"RESTRICT", "c":"CASCADE",
               "n":"SET NULL", "d":"SET DEFAULT"}
    matches = {"s":"SIMPLE", "f":"FULL", "p":"PARTIAL"}
    rows = conn.execute(sa.text("""
        SELECT sn.nspname AS source_schema, st.relname AS source_table,
               ARRAY(SELECT a.attname::text
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord)
                     JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.attnum
                     ORDER BY k.ord) AS source_columns,
               tn.nspname AS target_schema, tt.relname AS target_table,
               ARRAY(SELECT a.attname::text
                     FROM unnest(c.confkey) WITH ORDINALITY AS k(attnum, ord)
                     JOIN pg_attribute a ON a.attrelid=c.confrelid AND a.attnum=k.attnum
                     ORDER BY k.ord) AS target_columns,
               c.confupdtype AS update_action, c.confdeltype AS delete_action,
               c.confmatchtype AS match_type, c.condeferrable AS deferrable,
               c.condeferred AS initially_deferred, c.convalidated AS validated
          FROM pg_constraint c
          JOIN pg_class st ON st.oid=c.conrelid
          JOIN pg_namespace sn ON sn.oid=st.relnamespace
          JOIN pg_class tt ON tt.oid=c.confrelid
          JOIN pg_namespace tn ON tn.oid=tt.relnamespace
         WHERE c.contype='f' AND sn.nspname='public'
    """)).mappings()
    return [
        (row["source_schema"], row["source_table"], tuple(row["source_columns"]),
         row["target_schema"], row["target_table"], tuple(row["target_columns"]),
         actions[row["update_action"]], actions[row["delete_action"]],
         matches[row["match_type"]], row["deferrable"], row["initially_deferred"],
         row["validated"])
        for row in rows
    ]


def verify_catalog_foreign_keys(conn, metadata, receipt):
    expected = expected_fk_signatures(metadata)
    actual = catalog_fk_signatures(conn)
    missing, extra = fk_signature_differences(expected, actual)
    receipt["expected_fk_constraint_count"] = len(expected)
    receipt["catalog_fk_constraint_count"] = len(actual)
    receipt["catalog_fk_column_count"] = sum(len(item[2]) for item in actual)
    receipt["catalog_fk_missing_count"] = len(missing)
    receipt["catalog_fk_extra_count"] = len(extra)
    receipt["catalog_fk_unvalidated_count"] = sum(not item[-1] for item in actual)
    # Identifiers and fixed catalog semantics only, not SQL or row data.
    receipt["catalog_fk_missing_sample"] = missing[:20]
    receipt["catalog_fk_extra_sample"] = extra[:20]
    receipt["catalog_fk_contract_verified"] = not missing and not extra
    if missing or extra:
        raise RuntimeError("PostgreSQL foreign key catalog differs from model contract")


def server_default_diff_details(diffs):
    """Identify default differences without logging expressions or literal values."""
    def identifier(value):
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,255}", value):
            return value
        return "<unavailable>"

    result = []
    def walk(items):
        if isinstance(items, list):
            for item in items:
                walk(item)
        elif isinstance(items, tuple) and len(items) >= 4 and items[0] == "modify_default":
            result.append({
                "schema": identifier(items[1] or "public"),
                "table": identifier(items[2]),
                "column": identifier(items[3]),
            })
    walk(diffs)
    return sorted(result, key=lambda item: (item["schema"], item["table"], item["column"]))


def verify_explicit_default_presence(conn, metadata, receipt):
    """Check modeled server defaults exist in the actual PostgreSQL catalog."""
    import sqlalchemy as sa
    from sqlalchemy.schema import Computed, Identity
    expected = {}
    for table in metadata.tables.values():
        for col in table.columns:
            if col.server_default is None and col.identity is None and col.computed is None:
                continue
            kind = ("identity" if isinstance(col.identity, Identity) else
                    "generated" if isinstance(col.computed, Computed) else "default")
            expected[(table.schema or "public", table.name, col.name)] = kind
    rows = conn.execute(sa.text("""
        SELECT n.nspname, c.relname, a.attname,
               CASE WHEN a.attidentity <> '' THEN 'identity'
                    WHEN a.attgenerated <> '' THEN 'generated'
                    WHEN d.oid IS NOT NULL THEN 'default'
                    ELSE 'none' END AS default_kind
          FROM pg_attribute a
          JOIN pg_class c ON c.oid = a.attrelid
          JOIN pg_namespace n ON n.oid = c.relnamespace
          LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
         WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
           AND a.attnum > 0 AND NOT a.attisdropped
    """)).all()
    actual = {(row[0], row[1], row[2]): row[3] for row in rows}
    missing = sorted(key for key, kind in expected.items() if actual.get(key) != kind)
    receipt["modeled_server_default_count"] = len(expected)
    receipt["catalog_explicit_default_missing_or_wrong_kind_count"] = len(missing)
    receipt["catalog_explicit_default_missing_sample"] = missing[:20]
    receipt["catalog_explicit_default_presence_verified"] = not missing
    if missing:
        raise RuntimeError("Explicit server-default catalog contract mismatch")


def inspect_known_migration_gaps(conn, receipt):
    """Inventory reviewed migration objects; absence is an explicit research blocker."""
    import sqlalchemy as sa
    # Revision 20260622_000002 creates these objects; later history still
    # needs review before calling any absence a final-head discrepancy.
    names = {
        "ix_documents_business_fiscal_type_date", "ix_documents_business_type_date",
        "ix_documents_document_type", "ix_documents_document_date",
        "ix_documents_extra_info_person_id", "ix_documents_code_trgm",
        "ix_products_name_trgm", "ix_products_code_trgm",
        "ix_persons_alias_name_trgm", "ix_persons_company_name_trgm",
    }
    present = set(conn.execute(sa.text(
        "SELECT indexname FROM pg_indexes WHERE schemaname='public'"
    )).scalars())
    extension = conn.scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='pg_trgm')"
    )) is True
    receipt["reviewed_migration_index_candidates"] = len(names)
    receipt["reviewed_migration_index_candidates_absent"] = sorted(names - present)
    receipt["reviewed_migration_pg_trgm_present"] = extension
    receipt["historical_object_review_required"] = True


# Reviewed, deliberately limited DDL from 20260622_000002. No migration replay.
PERFORMANCE_INDEX_DDL = {
    "ix_documents_business_fiscal_type_date": "CREATE INDEX ix_documents_business_fiscal_type_date ON public.documents (business_id, fiscal_year_id, document_type, document_date DESC)",
    "ix_documents_business_type_date": "CREATE INDEX ix_documents_business_type_date ON public.documents (business_id, document_type, document_date DESC)",
    "ix_documents_document_type": "CREATE INDEX ix_documents_document_type ON public.documents (document_type)",
    "ix_documents_document_date": "CREATE INDEX ix_documents_document_date ON public.documents (document_date)",
    "ix_documents_extra_info_person_id": "CREATE INDEX ix_documents_extra_info_person_id ON public.documents ((CAST(extra_info::jsonb->>'person_id' AS integer))) WHERE extra_info IS NOT NULL",
    "ix_documents_code_trgm": "CREATE INDEX ix_documents_code_trgm ON public.documents USING gin (code gin_trgm_ops)",
    "ix_products_name_trgm": "CREATE INDEX ix_products_name_trgm ON public.products USING gin (name gin_trgm_ops)",
    "ix_products_code_trgm": "CREATE INDEX ix_products_code_trgm ON public.products USING gin (code gin_trgm_ops)",
    "ix_persons_alias_name_trgm": "CREATE INDEX ix_persons_alias_name_trgm ON public.persons USING gin (alias_name gin_trgm_ops)",
    "ix_persons_company_name_trgm": "CREATE INDEX ix_persons_company_name_trgm ON public.persons USING gin (company_name gin_trgm_ops) WHERE company_name IS NOT NULL",
}

# Table, access method, ordered key columns (empty string means expression),
# descending flags, required predicate, required operator class.
PERFORMANCE_INDEX_CONTRACT = {
    "ix_documents_business_fiscal_type_date": ("documents", "btree", ["business_id","fiscal_year_id","document_type","document_date"], [False,False,False,True], None, None),
    "ix_documents_business_type_date": ("documents", "btree", ["business_id","document_type","document_date"], [False,False,True], None, None),
    "ix_documents_document_type": ("documents", "btree", ["document_type"], [False], None, None),
    "ix_documents_document_date": ("documents", "btree", ["document_date"], [False], None, None),
    "ix_documents_extra_info_person_id": ("documents", "btree", [""], [False], "extra_infoISNOTNULL", None),
    "ix_documents_code_trgm": ("documents", "gin", ["code"], None, None, "gin_trgm_ops"),
    "ix_products_name_trgm": ("products", "gin", ["name"], None, None, "gin_trgm_ops"),
    "ix_products_code_trgm": ("products", "gin", ["code"], None, None, "gin_trgm_ops"),
    "ix_persons_alias_name_trgm": ("persons", "gin", ["alias_name"], None, None, "gin_trgm_ops"),
    "ix_persons_company_name_trgm": ("persons", "gin", ["company_name"], None, "company_nameISNOTNULL", "gin_trgm_ops"),
}


def summarize_explain(conn, statement):
    """Return bounded plan metrics, never expressions, filters or row values."""
    compiled = statement.compile(dialect=conn.dialect, compile_kwargs={"render_postcompile": True})
    result = conn.exec_driver_sql(
        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON, TIMING OFF) "+str(compiled),
        compiled.params,
    ).scalar_one()
    if isinstance(result, str):
        result = json.loads(result)
    report = result[0]
    root = report["Plan"]
    nodes, indexes = [], set()
    def visit(node):
        nodes.append(node["Node Type"])
        if "Index Name" in node:
            indexes.add(node["Index Name"])
        for child in node.get("Plans", []):
            visit(child)
    visit(root)
    return {"nodes":nodes, "indexes":sorted(indexes),
            "actual_rows":root["Actual Rows"], "total_cost":root["Total Cost"],
            "shared_hit_blocks":root.get("Shared Hit Blocks",0),
            "shared_read_blocks":root.get("Shared Read Blocks",0),
            "planning_ms":report["Planning Time"], "execution_ms":report["Execution Time"]}


def rehearse_alembic_index_draft(conn, receipt, docs, insert_document, valid):
    """Run the CI-only draft through real Alembic Operations, not stamping."""
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from arc_person_id_index_migration_draft import (
        upgrade_candidate, downgrade_candidate, state,
    )
    from app.core.document_person_id_expression import (
        candidate_person_id_available, compatible_document_person_id,
        guarded_document_person_id,
    )
    def verify_selection(expected_candidate):
        if candidate_person_id_available(conn) is not expected_candidate:
            raise RuntimeError("Unexpected schema capability")
        selected = compatible_document_person_id(conn, docs.c.extra_info)
        sql = str(selected.compile(dialect=conn.dialect))
        if ("arc_person_id_int4_v1_candidate" in sql) != expected_candidate:
            raise RuntimeError("Unexpected person expression selection")
        guarded = guarded_document_person_id(docs.c.extra_info)
        rows = conn.execute(sa.select(docs.c.id, selected, guarded)).all()
        if any(row[1] != row[2] for row in rows):
            raise RuntimeError("Compatible expression changed query results")
        return selected

    context = MigrationContext.configure(conn)
    op = Operations(context)
    if not context.impl.transactional_ddl or state(conn)!=(True,False,False):
        raise RuntimeError("Draft requires transactional historical fixture")
    receipt["phase"] = "schema_capability_legacy"
    verify_selection(False)
    receipt["schema_capability_legacy_fallback_verified"] = True
    receipt["phase"] = "alembic_index_draft_clean_roundtrip"
    with conn.begin_nested() as clean:
        try:
            upgrade_candidate(op)
            if state(conn)!=(False,True,True):
                raise RuntimeError("Draft upgrade state mismatch")
            receipt["phase"] = "schema_capability_candidate"
            verify_selection(True)
            receipt["schema_capability_candidate_selection_verified"] = True
            receipt["phase"] = "alembic_index_draft_catalog_drift"
            drift_cases = {
                "wrong_json_key": (
                    "DROP INDEX public.ix_documents_business_person_v1_candidate",
                    """CREATE INDEX ix_documents_business_person_v1_candidate
                       ON public.documents (business_id,
                         public.arc_person_id_int4_v1_candidate(extra_info::jsonb->>'person_ id'))""",
                ),
                "changed_function_body": (
                    """CREATE OR REPLACE FUNCTION public.arc_person_id_int4_v1_candidate(value text)
                       RETURNS integer LANGUAGE plpgsql IMMUTABLE STRICT
                       PARALLEL UNSAFE SECURITY INVOKER SET search_path = pg_catalog
                       AS $function$ BEGIN RETURN NULL; END; $function$""",
                ),
                "unexpected_public_execute": (
                    "GRANT EXECUTE ON FUNCTION public.arc_person_id_int4_v1_candidate(text) TO PUBLIC",
                ),
            }
            refused = []
            for label, statements in drift_cases.items():
                with conn.begin_nested() as drift:
                    try:
                        for statement in statements:
                            op.execute(statement)
                        verify_selection(False)
                        try:
                            downgrade_candidate(op)
                        except RuntimeError as exc:
                            if str(exc)!="Candidate index or routine contract mismatch":
                                raise
                        else:
                            raise RuntimeError(f"Draft accepted catalog drift: {label}")
                        if state(conn)!=(False,True,True):
                            raise RuntimeError(f"Draft refusal changed catalog: {label}")
                        refused.append(label)
                    finally:
                        if drift.is_active:
                            drift.rollback()
            receipt["schema_capability_catalog_drift_fallback_verified"] = True
            receipt["alembic_index_draft_catalog_drift_refused"] = refused
            receipt["alembic_index_draft_catalog_drift_verified"] = True
            receipt["phase"] = "alembic_index_draft_clean_roundtrip"
            downgrade_candidate(op)
            if state(conn)!=(True,False,False):
                raise RuntimeError("Draft downgrade state mismatch")
            verify_selection(False)
            receipt["schema_capability_downgrade_fallback_verified"] = True
            receipt["alembic_index_draft_clean_roundtrip_verified"] = True
        finally:
            if clean.is_active:
                clean.rollback()
    receipt["phase"] = "alembic_index_draft_refusal"
    with conn.begin_nested() as dirty:
        try:
            upgrade_candidate(op)
            bad = insert_document("CI-draft-invalid", {"person_id":"invalid"})
            selected = verify_selection(True)
            if conn.scalar(sa.select(selected).where(docs.c.id==bad)) is not None:
                raise RuntimeError("Compatible expression failed malformed value handling")
            receipt["schema_capability_malformed_parity_verified"] = True
            try:
                with conn.begin_nested():
                    downgrade_candidate(op)
            except ValueError as exc:
                if str(exc)!="Legacy restore blocked by incompatible JSON":
                    raise
            else:
                raise RuntimeError("Draft allowed unsafe downgrade")
            if state(conn)!=(False,True,True) or conn.scalar(
                sa.select(sa.func.count()).select_from(docs).where(docs.c.id==bad)
            )!=1:
                raise RuntimeError("Draft refusal changed data or schema")
            receipt["alembic_index_draft_refusal_verified"] = True
        finally:
            if dirty.is_active:
                dirty.rollback()
    if state(conn)!=(True,False,False) or conn.scalar(
        sa.select(sa.func.count()).select_from(docs)
    )!=len(valid):
        raise RuntimeError("Draft rollback changed baseline")
    if conn.scalar(sa.text("SELECT to_regclass('public.alembic_version') IS NULL")) is not True:
        raise RuntimeError("Unexpected migration stamp")
    receipt["alembic_index_draft_rollback_verified"] = True
    verify_selection(False)
    receipt["schema_capability_rollback_fallback_verified"] = True
    receipt["alembic_index_draft_verified"] = True
    receipt["schema_capability_selection_verified"] = True


def rehearse_index_runtime_role(conn, receipt, docs, insert_document):
    """Exercise a restricted NOLOGIN role using SET LOCAL ROLE in CI only."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError

    receipt["phase"] = "index_runtime_role_preflight"
    role = conn.execute(sa.text("""
        SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
               rolreplication, rolbypassrls,
               pg_has_role('arc_clean_runtime','arc_clean_owner','MEMBER')
          FROM pg_roles WHERE rolname='arc_clean_runtime'
    """)).one()
    if tuple(role)!=(False,False,False,False,False,False,False):
        raise RuntimeError("Unexpected fixture runtime role attributes")
    baseline = conn.scalar(sa.select(sa.func.count()).select_from(docs))
    grants = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT USAGE ON SCHEMA public TO arc_clean_runtime")
        conn.exec_driver_sql("GRANT SELECT, INSERT, UPDATE ON public.documents TO arc_clean_runtime")
        if conn.scalar(sa.text("SELECT pg_get_serial_sequence('public.documents','id')"))!="public.documents_id_seq":
            raise RuntimeError("Unexpected fixture sequence")
        conn.exec_driver_sql("GRANT USAGE ON SEQUENCE public.documents_id_seq TO arc_clean_runtime")

        def as_runtime():
            conn.exec_driver_sql("SET LOCAL ROLE arc_clean_runtime")
            identity = conn.execute(sa.text("SELECT current_user, session_user")).one()
            if tuple(identity)!=("arc_clean_runtime","arc_clean_owner"):
                raise RuntimeError("Fixture role switch failed")

        def expect_denied(sql):
            try:
                with conn.begin_nested():
                    as_runtime()
                    conn.exec_driver_sql(sql)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="42501":
                    raise
            else:
                raise RuntimeError("Expected restricted-role permission rejection")

        receipt["phase"] = "index_runtime_role_without_execute"
        expect_denied("SELECT public.arc_person_id_int4_v1_candidate('42')")
        receipt["index_runtime_role_execute_denial_verified"] = True
        from app.core.document_person_id_expression import candidate_person_id_available
        with conn.begin_nested() as probe:
            try:
                as_runtime()
                if candidate_person_id_available(conn):
                    raise RuntimeError("Capability probe ignored missing EXECUTE")
                receipt["schema_capability_runtime_denial_verified"] = True
            finally:
                if probe.is_active:
                    probe.rollback()
        # Index maintenance is an internal executor operation; do not
        # assume it performs the same ACL check as explicit SQL calls.
        without_execute = conn.begin_nested()
        try:
            as_runtime()
            insert_document("CI-runtime-before-grant", {"person_id":42})
            receipt["index_runtime_role_write_without_execute"] = "accepted"
        except DBAPIError as exc:
            if getattr(exc.orig,"pgcode",None)!="42501":
                raise
            receipt["index_runtime_role_write_without_execute"] = "permission_denied"
        finally:
            if without_execute.is_active:
                without_execute.rollback()
        if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_owner":
            raise RuntimeError("Runtime role leaked after savepoint")
        conn.exec_driver_sql("GRANT EXECUTE ON FUNCTION public.arc_person_id_int4_v1_candidate(text) TO arc_clean_runtime")

        receipt["phase"] = "index_runtime_role_with_execute"
        writes = conn.begin_nested()
        try:
            as_runtime()
            acl = conn.execute(sa.text("""
                SELECT has_function_privilege(current_user,
                           'public.arc_person_id_int4_v1_candidate(text)','EXECUTE'),
                       has_table_privilege(current_user,'public.documents','DELETE'),
                       has_table_privilege(current_user,'public.users','SELECT'),
                       has_schema_privilege(current_user,'public','CREATE'),
                       pg_has_role(current_user,'arc_clean_owner','MEMBER')
            """)).one()
            if tuple(acl)!=(True,False,False,False,False):
                raise RuntimeError("Unexpected runtime permission contract")
            if not candidate_person_id_available(conn):
                raise RuntimeError("Capability probe missed authorized candidate")
            receipt["schema_capability_runtime_grant_verified"] = True
            values = conn.execute(sa.text("""
                SELECT public.arc_person_id_int4_v1_candidate('42'),
                       public.arc_person_id_int4_v1_candidate('invalid'),
                       public.arc_person_id_int4_v1_candidate('2147483648')
            """)).one()
            if tuple(values)!=(42,None,None):
                raise RuntimeError("Runtime function result mismatch")
            good = insert_document("CI-runtime-good", {"person_id":"42"})
            bad = insert_document("CI-runtime-bad", {"person_id":"invalid"})
            def lookup():
                return set(conn.execute(sa.text("""
                    SELECT id FROM public.documents
                     WHERE id IN (:good,:bad)
                       AND public.arc_person_id_int4_v1_candidate(extra_info::jsonb->>'person_id')=42
                """), {"good":good,"bad":bad}).scalars())
            if lookup()!={good}:
                raise RuntimeError("Runtime indexed lookup mismatch")
            conn.execute(sa.update(docs).where(docs.c.id==bad).values(extra_info={"person_id":42}))
            if lookup()!={good,bad}:
                raise RuntimeError("Runtime index update mismatch")
            conn.execute(sa.update(docs).where(docs.c.id==good).values(extra_info={"person_id":2147483648}))
            if lookup()!={bad}:
                raise RuntimeError("Runtime invalid update mismatch")
            receipt["index_runtime_role_read_write_verified"] = True
        finally:
            if writes.is_active:
                writes.rollback()
        if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_owner":
            raise RuntimeError("Runtime role leaked after write rollback")
        for statement in ("SELECT id FROM public.users LIMIT 1",
                          "DELETE FROM public.documents WHERE false",
                          "CREATE TABLE public.arc_runtime_forbidden(id integer)",
                          "DROP INDEX public.ix_documents_business_person_v1_candidate"):
            expect_denied(statement)
        receipt["index_runtime_role_forbidden_operations_verified"] = 4
    finally:
        if grants.is_active:
            grants.rollback()
    if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_owner" or conn.scalar(sa.select(sa.func.count()).select_from(docs))!=baseline:
        raise RuntimeError("Role rehearsal rollback changed owner or rows")
    acl = conn.execute(sa.text("""
        SELECT has_function_privilege('arc_clean_runtime',
                   'public.arc_person_id_int4_v1_candidate(text)','EXECUTE'),
               has_table_privilege('arc_clean_runtime','public.documents','SELECT'),
               has_sequence_privilege('arc_clean_runtime','public.documents_id_seq','USAGE')
    """)).one()
    if tuple(acl)!=(False,False,False):
        raise RuntimeError("Runtime role grants leaked")
    receipt["index_runtime_role_rollback_verified"] = True
    receipt["index_runtime_role_verified"] = True


def rehearse_index_transition(conn, receipt, docs, insert_document, invalid, valid):
    """Research-only atomic transition and downgrade safety gate."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError

    def state():
        return tuple(conn.execute(sa.text("""
            SELECT to_regclass('public.ix_documents_extra_info_person_id') IS NOT NULL,
                   to_regclass('public.ix_documents_business_person_v1_candidate') IS NOT NULL,
                   to_regprocedure('public.arc_person_id_int4_v1_candidate(text)') IS NOT NULL
        """)).one())

    def document_count():
        return conn.scalar(sa.select(sa.func.count()).select_from(docs))

    def incompatible_count():
        return conn.scalar(sa.text("""
            SELECT count(*) FROM public.documents
             WHERE pg_catalog.pg_input_is_valid(extra_info::jsonb->>'person_id',
                                                 'pg_catalog.int4') IS FALSE
        """))

    def restore_legacy():
        # Prevent new incompatible writes between check and recreation.
        # This is a blocking transactional rehearsal, not online DDL.
        conn.exec_driver_sql("LOCK TABLE public.documents IN SHARE ROW EXCLUSIVE MODE")
        if incompatible_count():
            raise ValueError("Legacy restore blocked by incompatible JSON")
        receipt["index_transition_restore_step"] = "create_legacy_index"
        conn.exec_driver_sql(PERFORMANCE_INDEX_DDL["ix_documents_extra_info_person_id"])
        receipt["index_transition_restore_step"] = "drop_candidate_index"
        conn.exec_driver_sql("DROP INDEX public.ix_documents_business_person_v1_candidate")
        receipt["index_transition_restore_step"] = "drop_candidate_function"
        conn.exec_driver_sql("DROP FUNCTION public.arc_person_id_int4_v1_candidate(text)")
        receipt.pop("index_transition_restore_step", None)

    receipt["phase"] = "index_transition_preflight"
    if state() != (True,False,False) or document_count()!=len(valid) or incompatible_count()!=0:
        raise RuntimeError("Unexpected index transition baseline")
    transition = conn.begin_nested()
    try:
        conn.exec_driver_sql("LOCK TABLE public.documents IN SHARE ROW EXCLUSIVE MODE")
        receipt["phase"] = "index_transition_install"
        conn.exec_driver_sql("""
            CREATE FUNCTION public.arc_person_id_int4_v1_candidate(value text)
            RETURNS integer
            LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL UNSAFE SECURITY INVOKER
            SET search_path = pg_catalog
            AS $function$
            BEGIN
                RETURN value::integer;
            EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
                RETURN NULL;
            END;
            $function$
        """)
        conn.exec_driver_sql("REVOKE ALL ON FUNCTION public.arc_person_id_int4_v1_candidate(text) FROM PUBLIC")
        conn.exec_driver_sql("""
            CREATE INDEX ix_documents_business_person_v1_candidate
              ON public.documents
              (business_id, public.arc_person_id_int4_v1_candidate(extra_info::jsonb->>'person_id'))
        """)
        routine_ok = conn.scalar(sa.text("""
            SELECT p.provolatile='i' AND p.proisstrict AND NOT p.prosecdef
                   AND p.proparallel='u'
                   AND p.proconfig @> ARRAY['search_path=pg_catalog']::text[]
                   AND NOT EXISTS (
                       SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                        WHERE a.grantee=0 AND a.privilege_type='EXECUTE'
                   )
              FROM pg_proc p
             WHERE p.oid=to_regprocedure('public.arc_person_id_int4_v1_candidate(text)')
        """))
        index_ok = conn.scalar(sa.text("""
            SELECT i.indisvalid AND i.indisready AND NOT i.indisunique
                   AND i.indnkeyatts=2 AND i.indnatts=2
                   AND i.indpred IS NULL AND i.indexprs IS NOT NULL
              FROM pg_index i
             WHERE i.indexrelid=to_regclass('public.ix_documents_business_person_v1_candidate')
               AND i.indrelid=to_regclass('public.documents')
        """))
        if routine_ok is not True or index_ok is not True or state()!=(True,True,True):
            raise RuntimeError("New index/function contract not satisfied")
        receipt["index_transition_create_before_drop_verified"] = True
        receipt["index_transition_routine_acl_verified"] = True
        # The old expression still rejects malformed writes while both
        # indexes coexist. Demonstrate the required cutover ordering.
        try:
            with conn.begin_nested():
                insert_document("CI-transition-before", {"person_id":"invalid"})
        except DBAPIError as exc:
            if getattr(exc.orig,"pgcode",None)!="22P02":
                raise
        else:
            raise RuntimeError("Expected historical index write rejection")
        receipt["index_transition_old_index_blocks_writes_verified"] = True
        receipt["phase"] = "index_transition_cutover"
        conn.exec_driver_sql("DROP INDEX public.ix_documents_extra_info_person_id")
        if state()!=(False,True,True):
            raise RuntimeError("Index cutover state mismatch")
        # Qualify the compatible restore BEFORE introducing malformed
        # tuples. Roll back this successful restore to exercise cutover
        # and refusal separately, without relying on DELETE visibility.
        receipt["phase"] = "index_transition_clean_compatible_restore"
        clean_restore = conn.begin_nested()
        try:
            restore_legacy()
            if state()!=(True,False,False) or document_count()!=len(valid):
                raise RuntimeError("Clean compatible restore failed")
            receipt["index_transition_compatible_restore_verified"] = True
        finally:
            if clean_restore.is_active:
                clean_restore.rollback()
        if state()!=(False,True,True) or document_count()!=len(valid):
            raise RuntimeError("Clean restore savepoint changed candidate baseline")
        inserted = []
        for label,(extra,_) in invalid.items():
            inserted.append(insert_document("CI-transition-"+label,extra))
        if incompatible_count()!=len(invalid) or document_count()!=len(valid)+len(invalid):
            raise RuntimeError("Cutover data contract mismatch")
        result = set(conn.execute(sa.text("""
            SELECT code FROM public.documents
             WHERE public.arc_person_id_int4_v1_candidate(extra_info::jsonb->>'person_id')=42
        """)).scalars())
        if result!={"CI-integer","CI-numeric-string"}:
            raise RuntimeError("Cutover lookup mismatch")
        receipt["index_transition_malformed_writes_verified"] = len(invalid)

        rehearse_index_runtime_role(conn, receipt, docs, insert_document)

        receipt["phase"] = "index_transition_downgrade_guard"
        try:
            with conn.begin_nested():
                restore_legacy()
        except ValueError as exc:
            if str(exc)!="Legacy restore blocked by incompatible JSON":
                raise
        else:
            raise RuntimeError("Unsafe legacy restore was allowed")
        if state()!=(False,True,True) or incompatible_count()!=len(invalid):
            raise RuntimeError("Refused downgrade changed schema or data")
        receipt["index_transition_downgrade_refusal_verified"] = True

        # Reproduce the prior failing DELETE + rebuild sequence in its
        # own savepoint. Zero visible invalid rows is not sufficient
        # proof that a physical index build will succeed. Record actual
        # behavior without weakening the clean restore assertion.
        receipt["phase"] = "index_transition_delete_rebuild_diagnostic"
        deletion_probe = conn.begin_nested()
        try:
            conn.execute(sa.delete(docs).where(docs.c.id.in_(inserted)))
            if incompatible_count()!=0 or document_count()!=len(valid):
                raise RuntimeError("Synthetic deletion did not clear visible invalid rows")
            receipt["index_transition_delete_probe_visible_invalid_rows"] = 0
            receipt["index_transition_delete_probe_phase"] = "restore_legacy"
            restore_legacy()
            if state()!=(True,False,False):
                raise RuntimeError("Unexpected restore state after fixture deletion")
            receipt["index_transition_delete_probe_rebuild_outcome"] = "success"
        except DBAPIError as exc:
            sqlstate = getattr(exc.orig,"pgcode",None)
            if sqlstate not in ("22P02","22003"):
                raise
            receipt["index_transition_delete_probe_rebuild_outcome"] = "conversion_rejected"
            receipt["index_transition_delete_probe_sqlstate"] = sqlstate
            receipt["index_transition_delete_probe_failed_step"] = receipt.pop("index_transition_restore_step", None)
        finally:
            if deletion_probe.is_active:
                deletion_probe.rollback()
        if state()!=(False,True,True) or incompatible_count()!=len(invalid) or document_count()!=len(valid)+len(invalid):
            raise RuntimeError("Deletion probe rollback lost candidate data or objects")
        receipt["index_transition_delete_probe_rollback_verified"] = True
    finally:
        if transition.is_active:
            transition.rollback()
    if state()!=(True,False,False) or document_count()!=len(valid):
        raise RuntimeError("Transition rollback changed baseline")
    receipt["index_transition_rollback_verified"] = True
    receipt["index_transition_verified"] = True


def rehearse_versioned_application_consumers(session, receipt, business_id, other_business, expression):
    """Exercise real service helpers with explicit expression injection."""
    from adapters.db.models.document import Document
    from adapters.api.v1.invoices import _apply_invoice_list_text_search
    from app.services.document_list_sort import apply_invoice_search_ordering_from_body
    from app.services.warehouse_service import _invoice_ids_matching_warehouse_party_search
    receipt["phase"] = "versioned_application_consumers"

    def combined(search, descending, fields, expr):
        query = session.query(Document).filter(
            Document.business_id==business_id, Document.code.like("CI-wired-%"))
        query = _apply_invoice_list_text_search(
            query, business_id=business_id, search=search,
            search_fields=fields, extra_info_person_id_expr=expr)
        return apply_invoice_search_ordering_from_body(
            query, {"sort_by":"counterparty","sort_desc":descending},
            extra_info_person_id_expr=expr)

    scenarios = (
        ("Alpha ARCfixture", False, ["counterparty"], 2),
        ("ARCfixture", False, ["counterparty"], 3),
        ("ARCfixture", True, ["counterparty"], 3),
        ("CI-wired", False, None, 7),
        ("CI-wired", True, None, 7),
        ("Foreign ARCfixture", False, ["counterparty"], 0),
    )
    for search, descending, fields, count in scenarios:
        fallback = combined(search, descending, fields, None)
        indexed = combined(search, descending, fields, expression)
        if "arc_person_id_int4_v1_candidate" not in str(indexed.statement):
            raise RuntimeError("Versioned expression not propagated")
        expected = [doc.id for doc in fallback.all()]
        if len(expected)!=count or indexed.count()!=count or fallback.count()!=count:
            raise RuntimeError("Versioned combined count mismatch")
        if [doc.id for doc in indexed.all()]!=expected:
            raise RuntimeError("Versioned combined ordering mismatch")
        pages = []
        for offset in range(0,count,2):
            pages.extend(doc.id for doc in indexed.offset(offset).limit(2).all())
        if pages!=expected or len(set(pages))!=count:
            raise RuntimeError("Versioned combined pagination mismatch")
    receipt["versioned_application_combined_scenarios_passed"] = len(scenarios)

    cases = (
        (business_id,"Alpha ARCfixture",None),
        (business_id,"Fallback ARCfixture",1),
        (business_id,"Foreign ARCfixture",0),
        (other_business,"Foreign ARCfixture",1),
    )
    for tenant, search, count in cases:
        fallback = set(_invoice_ids_matching_warehouse_party_search(session,tenant,search))
        indexed = set(_invoice_ids_matching_warehouse_party_search(
            session,tenant,search,extra_info_person_id_expr=expression))
        if indexed!=fallback or (count is not None and len(indexed)!=count):
            raise RuntimeError("Versioned warehouse search result mismatch")
        if search=="Alpha ARCfixture" and not indexed:
            raise RuntimeError("Expected local party matches")
        if indexed and session.query(Document).filter(
            Document.id.in_(indexed), Document.business_id!=tenant).count():
            raise RuntimeError("Versioned warehouse crossed tenant boundary")
    receipt["versioned_application_warehouse_scenarios_passed"] = len(cases)
    receipt["versioned_application_consumers_verified"] = True

    # Exercise normal service entry points without injected expressions.
    from unittest.mock import patch
    from app.core.settings import get_settings
    from app.core.document_person_id_expression import application_document_person_id
    settings = get_settings()
    receipt["phase"] = "application_person_index_feature_flag"
    with patch.object(settings, "arc_person_index_enabled", False):
        # Disabled mode must not require even a session/connection.
        disabled = application_document_person_id(None, Document.extra_info)
        if "arc_person_id_int4_v1_candidate" in str(disabled):
            raise RuntimeError("Disabled flag selected candidate")
        fallback = combined("CI-wired", False, None, None)
        if "arc_person_id_int4_v1_candidate" in str(fallback.statement):
            raise RuntimeError("Disabled service query selected candidate")
        expected = [doc.id for doc in fallback.all()]
        warehouse_expected = [
            set(_invoice_ids_matching_warehouse_party_search(session,tenant,search))
            for tenant,search,_ in cases
        ]
        receipt["application_person_index_disabled_verified"] = True
    with patch.object(settings, "arc_person_index_enabled", True):
        for search, descending, fields, count in scenarios:
            automatic = combined(search, descending, fields, None)
            explicit = combined(search, descending, fields, expression)
            sql = str(automatic.statement)
            if sql.count("arc_person_id_int4_v1_candidate") < 2:
                raise RuntimeError("Automatic search and sort did not select candidate")
            if automatic.count()!=count or [doc.id for doc in automatic.all()] != [
                doc.id for doc in explicit.all()
            ]:
                raise RuntimeError("Automatic service query parity mismatch")
        if [doc.id for doc in combined("CI-wired", False, None, None).all()] != expected:
            raise RuntimeError("Feature flag changed results")
        for (tenant,search,_), expected_ids in zip(cases,warehouse_expected):
            actual = set(_invoice_ids_matching_warehouse_party_search(session,tenant,search))
            if actual != expected_ids:
                raise RuntimeError("Automatic warehouse query parity mismatch")
        receipt["application_person_index_enabled_verified"] = True
    receipt["application_person_index_flag_restoration_verified"] = (
        settings.arc_person_index_enabled is False)
    if not receipt["application_person_index_flag_restoration_verified"]:
        raise RuntimeError("CI requires default disabled feature flag")
    receipt["application_person_index_cutover_verified"] = True


def rehearse_versioned_query_plans(session, receipt, docs, business_id, person_id, expected_plan_ids, other_business):
    """Qualify the actual selector's SQL in custom and generic PostgreSQL plans."""
    import sqlalchemy as sa
    from app.core.document_person_id_expression import (
        candidate_person_id_available, compatible_document_person_id,
        guarded_document_person_id,
    )
    from arc_person_id_index_migration_draft import ROUTINE_BODY
    receipt["phase"] = "versioned_query_plan_preflight"
    index_name = "ix_documents_business_person_v1_candidate"
    prepared = "arc_ci_versioned_person_lookup"
    with session.begin_nested() as strategy:
        # Materialize the ORM savepoint before issuing DDL through the connection.
        conn = session.connection()
        try:
            if candidate_person_id_available(conn):
                raise RuntimeError("Unexpected versioned candidate before plan rehearsal")
            from unittest.mock import patch
            from app.core.settings import get_settings
            from app.core.document_person_id_expression import application_document_person_id
            with patch.object(get_settings(), "arc_person_index_enabled", True):
                fallback = application_document_person_id(session, docs.c.extra_info)
                if "arc_person_id_int4_v1_candidate" in str(fallback):
                    raise RuntimeError("Enabled flag ignored missing candidate")
                reference = guarded_document_person_id(docs.c.extra_info)
                rows = session.execute(sa.select(docs.c.id, fallback, reference)).all()
                if any(row[1]!=row[2] for row in rows):
                    raise RuntimeError("Enabled flag fallback changed query results")
                receipt["application_person_index_missing_schema_fallback_verified"] = True
            # Historical index cannot coexist with this deliberately malformed
            # workload. Install the exact candidate objects without a revision.
            conn.exec_driver_sql("DROP INDEX public.ix_documents_business_person_safe_candidate")
            conn.exec_driver_sql(f"""
                CREATE FUNCTION public.arc_person_id_int4_v1_candidate(value text)
                RETURNS integer LANGUAGE plpgsql IMMUTABLE STRICT
                PARALLEL UNSAFE SECURITY INVOKER SET search_path = pg_catalog
                AS $function${ROUTINE_BODY}$function$
            """)
            conn.exec_driver_sql(
                "REVOKE ALL ON FUNCTION public.arc_person_id_int4_v1_candidate(text) FROM PUBLIC")
            conn.exec_driver_sql(
                "GRANT EXECUTE ON FUNCTION public.arc_person_id_int4_v1_candidate(text) TO arc_clean_runtime")
            conn.exec_driver_sql("""
                CREATE INDEX ix_documents_business_person_v1_candidate
                    ON public.documents (business_id,
                      public.arc_person_id_int4_v1_candidate(extra_info::jsonb->>'person_id'))
            """)
            conn.exec_driver_sql("ANALYZE public.documents")
            selected = compatible_document_person_id(conn, docs.c.extra_info)
            if not candidate_person_id_available(conn):
                raise RuntimeError("Versioned plan capability not available")
            guarded = guarded_document_person_id(docs.c.extra_info)
            def lookup(expr, tenant, person):
                return sa.select(docs.c.id).where(
                    docs.c.business_id==tenant, expr==person)
            baseline = lookup(guarded, business_id, person_id)
            ordinary = lookup(selected, business_id, person_id)
            expected = set(session.scalars(baseline))
            if not expected_plan_ids <= expected or set(session.scalars(ordinary)) != expected:
                raise RuntimeError("Versioned ordinary query parity mismatch")
            receipt["phase"] = "versioned_query_plan_ordinary"
            plans = {"guarded": summarize_explain(conn, baseline),
                     "ordinary": summarize_explain(conn, ordinary)}
            # Compile the same SQLAlchemy selector, replacing only tenant
            # and person parameters with PostgreSQL's fixed $1/$2 markers.
            prepared_stmt = lookup(selected,
                sa.literal_column("$1", type_=sa.Integer()),
                sa.literal_column("$2", type_=sa.Integer()))
            compiled = prepared_stmt.compile(dialect=conn.dialect)
            if compiled.params:
                raise RuntimeError("Prepared index expression contains unexpected bind parameters")
            conn.exec_driver_sql(f"PREPARE {prepared}(integer,integer) AS {compiled}")
            receipt["phase"] = "versioned_query_plan_prepared"
            try:
                execute = sa.text("EXECUTE arc_ci_versioned_person_lookup(:tenant,:person)").bindparams(
                    tenant=business_id, person=person_id)
                for mode in ("force_custom_plan", "force_generic_plan"):
                    conn.exec_driver_sql("SET LOCAL plan_cache_mode = '"+mode+"'")
                    if set(session.scalars(execute)) != expected:
                        raise RuntimeError("Prepared query result parity mismatch")
                    plans[mode] = summarize_explain(conn, execute)
                counts = conn.execute(sa.text("""
                    SELECT generic_plans, custom_plans
                      FROM pg_prepared_statements WHERE name='arc_ci_versioned_person_lookup'
                """)).one()
                if min(counts) < 1:
                    raise RuntimeError("Both prepared plan modes must execute")
                receipt["versioned_query_prepared_plan_counts"] = {
                    "generic":counts[0], "custom":counts[1]}
            finally:
                if conn.in_transaction() and not conn.invalidated:
                    # Do not mask a failed SQL statement with a second SQL error.
                    # On DBAPI failure the fixture connection is disposed anyway.
                    if conn.connection.driver_connection.get_transaction_status() != 3:
                        conn.exec_driver_sql("DEALLOCATE arc_ci_versioned_person_lookup")
            receipt["versioned_query_plan_summary"] = plans
            receipt["versioned_query_matched_rows"] = len(expected)
            receipt["versioned_query_result_parity_verified"] = True
            if any(plan["actual_rows"] != len(expected) for plan in plans.values()):
                raise RuntimeError("Versioned query plan actual row count mismatch")
            for mode in ("ordinary", "force_custom_plan", "force_generic_plan"):
                if index_name not in plans[mode]["indexes"]:
                    raise RuntimeError("Versioned composite index not selected: "+mode)
            receipt["versioned_query_index_usage_verified"] = True
            rehearse_versioned_application_consumers(session, receipt, business_id, other_business, selected)
        finally:
            if strategy.is_active:
                strategy.rollback()
    if candidate_person_id_available(conn) or conn.scalar(sa.text("""
        SELECT to_regclass('public.ix_documents_business_person_safe_candidate') IS NOT NULL
           AND to_regclass('public.ix_documents_business_person_v1_candidate') IS NULL
           AND to_regprocedure('public.arc_person_id_int4_v1_candidate(text)') IS NULL
    """)) is not True:
        raise RuntimeError("Versioned plan rehearsal rollback changed baseline")
    receipt["versioned_query_plan_rollback_verified"] = True
    receipt["versioned_query_plan_verified"] = True


def rehearse_performance_data_contract(conn, receipt):
    """Exercise actual document writes under the historical expression index."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from datetime import date
    from adapters.db.models.user import User
    from adapters.db.models.business import Business, BusinessType, BusinessField
    from adapters.db.models.currency import Currency
    from adapters.db.models.fiscal_year import FiscalYear
    from adapters.db.models.document import Document

    def insert_id(model, **values):
        table = model.__table__
        return conn.execute(sa.insert(table).values(**values).returning(table.c.id)).scalar_one()

    user_id = insert_id(User, first_name="CI", email="arc-overlay@example.invalid",
                        password_hash="not-a-login-hash", referral_code="arc-overlay")
    currency_id = insert_id(Currency, name="CI overlay", title="CI overlay",
                            symbol="CI", code="CI", decimal_places=0)
    business_id = insert_id(Business, name="CI overlay", owner_id=user_id,
                            business_type=BusinessType.COMPANY, business_field=BusinessField.SERVICE,
                            default_currency_id=currency_id)
    fiscal_id = insert_id(FiscalYear, business_id=business_id, title="CI year",
                          start_date=date(2026,1,1), end_date=date(2026,12,31))
    docs = Document.__table__

    def insert_document(code, extra):
        return insert_id(Document, code=code, business_id=business_id, fiscal_year_id=fiscal_id,
                         currency_id=currency_id, created_by_user_id=user_id,
                         document_date=date(2026,1,1), document_type="CI",
                         extra_info=extra)

    valid = {
        "CI-integer": {"person_id":42},
        "CI-numeric-string": {"person_id":"42"},
        "CI-absent": {},
        "CI-json-null-key": {"person_id":None},
        "CI-json-null": sa.JSON.NULL,
        "CI-sql-null": sa.null(),
        "CI-other-integer": {"person_id":43},
    }
    for code, extra in valid.items():
        insert_document(code, extra)

    selected = set(conn.execute(sa.text("""
        SELECT code FROM public.documents
         WHERE extra_info IS NOT NULL
           AND CAST(extra_info::jsonb->>'person_id' AS integer)=42
    """)).scalars())
    if selected != {"CI-integer","CI-numeric-string"}:
        raise RuntimeError("Expression index query results mismatch")
    matched = set(conn.execute(sa.text("""
        SELECT code FROM public.documents WHERE code ILIKE '%numeric%'
    """)).scalars())
    if matched != {"CI-numeric-string"}:
        raise RuntimeError("Trigram search query results mismatch")
    receipt["performance_valid_document_cases"] = len(valid)

    # A database error is the expected observed contract, not evidence
    # that the historical index is safe for arbitrary application data.
    invalid = {
        "non_numeric_string": ({"person_id":"not-a-number"}, "22P02"),
        "boolean": ({"person_id":True}, "22P02"),
        "fraction": ({"person_id":1.5}, "22P02"),
        "object": ({"person_id":{"id":42}}, "22P02"),
        "overflow": ({"person_id":2147483648}, "22003"),
    }
    rejected = []
    for label, (extra, expected_code) in invalid.items():
        try:
            with conn.begin_nested():
                insert_document("CI-invalid-"+label, extra)
        except DBAPIError as exc:
            if getattr(exc.orig, "pgcode", None) != expected_code:
                raise
            rejected.append({"case":label,"sqlstate":expected_code})
        else:
            raise RuntimeError("Expected historical expression rejection")
    receipt["performance_invalid_document_cases_rejected"] = rejected
    if conn.scalar(sa.select(sa.func.count()).select_from(docs)) != len(valid):
        raise RuntimeError("Failed insert changed document inventory")

    # Reproduce index creation over a pre-existing incompatible JSON value.
    # Savepoint rollback restores the dropped index and discards the bad row.
    try:
        with conn.begin_nested():
            conn.exec_driver_sql("DROP INDEX public.ix_documents_extra_info_person_id")
            insert_document("CI-legacy-bad", {"person_id":"legacy-invalid"})
            conn.exec_driver_sql(PERFORMANCE_INDEX_DDL["ix_documents_extra_info_person_id"])
    except DBAPIError as exc:
        if getattr(exc.orig, "pgcode", None) != "22P02":
            raise
    else:
        raise RuntimeError("Expected historical index build rejection")
    if conn.scalar(sa.text("SELECT to_regclass('public.ix_documents_extra_info_person_id') IS NOT NULL")) is not True:
        raise RuntimeError("Index build savepoint rollback did not restore index")
    if conn.scalar(sa.select(sa.func.count()).select_from(docs)) != len(valid):
        raise RuntimeError("Index build savepoint rollback left incompatible data")
    receipt["performance_legacy_index_build_rejection_verified"] = True
    receipt["performance_data_contract_verified"] = True
    receipt["performance_expression_requires_data_review"] = True

    # Research-only replacement candidate: preserve the native integer cast
    # for valid values, return NULL only for the two known conversion errors.
    # Nested rollback restores the historical index and original documents.
    receipt["phase"] = "safe_expression_candidate"
    candidate = conn.begin_nested()
    try:
        conn.exec_driver_sql("DROP INDEX public.ix_documents_extra_info_person_id")
        for label, (extra, _) in invalid.items():
            insert_document("CI-candidate-"+label, extra)
        conn.exec_driver_sql("""
            CREATE FUNCTION public.arc_rehearsal_try_int4(value text)
            RETURNS integer
            LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL UNSAFE
            SET search_path = pg_catalog
            AS $function$
            BEGIN
                RETURN value::integer;
            EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
                RETURN NULL;
            END;
            $function$
        """)
        conn.exec_driver_sql("""
            CREATE INDEX ix_documents_person_id_safe_candidate
            ON public.documents (public.arc_rehearsal_try_int4(extra_info::jsonb->>'person_id'))
            WHERE extra_info IS NOT NULL
        """)
        # Compare valid strings with PostgreSQL's original cast, not a
        # hand-written regex that could change whitespace or sign semantics.
        inputs = ["42", "+42", "00042", " 42 ", "-42", "0",
                  "-2147483648", "2147483647", "00000000000000000000042", None]
        for value in inputs:
            row = conn.execute(sa.text("""
                SELECT CAST(:value AS integer) AS native,
                       public.arc_rehearsal_try_int4(CAST(:value AS text)) AS candidate
            """), {"value":value}).one()
            if row.native != row.candidate:
                raise RuntimeError("Candidate changed native integer semantics")
        receipt["safe_expression_native_cast_parity_cases"] = len(inputs)
        for label, (extra, _) in invalid.items():
            value = conn.scalar(sa.select(docs.c.extra_info).where(docs.c.code=="CI-candidate-"+label))
            if value != extra:
                raise RuntimeError("Candidate changed stored JSON")
        def lookup(value):
            return set(conn.execute(sa.text("""
                SELECT code FROM public.documents
                 WHERE extra_info IS NOT NULL
                   AND public.arc_rehearsal_try_int4(extra_info::jsonb->>'person_id')=:value
            """), {"value":value}).scalars())
        if lookup(42) != {"CI-integer","CI-numeric-string"} or lookup(43) != {"CI-other-integer"}:
            raise RuntimeError("Candidate lookup mismatch")
        bad_count = conn.scalar(sa.text("""
            SELECT count(*) FROM public.documents
             WHERE code LIKE 'CI-candidate-%'
               AND public.arc_rehearsal_try_int4(extra_info::jsonb->>'person_id') IS NULL
        """))
        if bad_count != len(invalid):
            raise RuntimeError("Candidate did not isolate invalid values")
        # Verify the index also handles writes and updates after creation.
        insert_document("CI-candidate-after-build", {"person_id":"invalid"})
        conn.execute(sa.update(docs).where(docs.c.code=="CI-candidate-after-build").values(extra_info={"person_id":"42"}))
        if lookup(42) != {"CI-integer","CI-numeric-string","CI-candidate-after-build"}:
            raise RuntimeError("Candidate update lookup mismatch")
        conn.execute(sa.update(docs).where(docs.c.code=="CI-candidate-after-build").values(extra_info={"person_id":2147483648}))
        if lookup(42) != {"CI-integer","CI-numeric-string"}:
            raise RuntimeError("Candidate stale index entry")
        # The old raw cast query is NOT made safe by changing the index.
        try:
            with conn.begin_nested():
                conn.execute(sa.text("""
                    SELECT CAST(extra_info::jsonb->>'person_id' AS integer)
                      FROM public.documents WHERE code='CI-candidate-non_numeric_string'
                """)).all()
        except DBAPIError as exc:
            if getattr(exc.orig,"pgcode",None) != "22P02":
                raise
        else:
            raise RuntimeError("Expected original query incompatibility")
        receipt["safe_expression_legacy_query_rewrite_required"] = True
        index_ok = conn.scalar(sa.text("""
            SELECT i.indisvalid AND i.indisready AND NOT i.indisunique
                   AND i.indexprs IS NOT NULL AND i.indpred IS NOT NULL
              FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
              JOIN pg_namespace n ON n.oid=c.relnamespace
             WHERE n.nspname='public' AND c.relname='ix_documents_person_id_safe_candidate'
        """))
        if index_ok is not True:
            raise RuntimeError("Candidate index not valid")
        receipt["safe_expression_invalid_values_retained"] = len(invalid)
        receipt["safe_expression_update_verified"] = True
        receipt["safe_expression_candidate_verified"] = True

        receipt["phase"] = "guarded_sqlalchemy_expression"
        from app.core.document_person_id_expression import (
            guarded_int4_expression, guarded_document_person_id,
        )
        # Report actual availability/volatility from this fixture, not a
        # promise that the query expression is eligible for an index.
        routine = conn.execute(sa.text("""
            SELECT p.provolatile
              FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
             WHERE n.nspname='pg_catalog'
               AND p.oid=to_regprocedure('pg_catalog.pg_input_is_valid(text,text)')
        """)).scalar_one()
        receipt["guarded_expression_validator_volatility"] = routine
        version = int(conn.scalar(sa.text("SHOW server_version_num")))
        if version < 160000:
            raise RuntimeError("Guarded expression requires PostgreSQL 16 or newer")
        receipt["guarded_expression_server_major"] = version // 10000

        # Compare against the separately qualified native-cast wrapper,
        # including odd syntax and nulls, without creating another routine.
        cases = inputs + ["", " ", "invalid", "true", "1.5", "2147483648",
                          "-2147483649", "0x2a", "1_000", "1e2", "NaN"]
        receipt["phase"] = "guarded_expression_scalar_parity"
        for case_number, value in enumerate(cases, start=1):
            receipt["guarded_expression_current_case"] = case_number
            bound = sa.bindparam("candidate_input", value=value, type_=sa.Text())
            stmt = sa.select(
                guarded_int4_expression(bound).label("guarded"),
                sa.func.public.arc_rehearsal_try_int4(bound).label("reference"),
            )
            row = conn.execute(stmt).one()
            if row.guarded != row.reference:
                raise RuntimeError("Guarded expression differs from native-cast reference")
        receipt.pop("guarded_expression_current_case", None)
        receipt["guarded_expression_input_parity_cases"] = len(cases)

        # Literal-bound queries also must survive planning. SQLAlchemy
        # renders only fixed synthetic test values using its dialect.
        receipt["phase"] = "guarded_expression_literal_planning"
        for case_number, value in enumerate(cases, start=1):
            receipt["guarded_expression_current_case"] = case_number
            literal = sa.literal(value, type_=sa.Text())
            stmt = sa.select(
                guarded_int4_expression(literal).label("guarded"),
                sa.func.public.arc_rehearsal_try_int4(literal).label("reference"),
            )
            sql = str(stmt.compile(dialect=conn.dialect, compile_kwargs={"literal_binds": True}))
            row = conn.exec_driver_sql(sql).one()
            if row.guarded != row.reference:
                raise RuntimeError("Literal guarded expression differs from reference")
        receipt.pop("guarded_expression_current_case", None)
        receipt["guarded_expression_literal_parity_cases"] = len(cases)
        receipt["phase"] = "guarded_expression_document_parity"
        guarded = guarded_document_person_id(docs.c.extra_info)
        rows = conn.execute(sa.select(
            docs.c.code, guarded.label("guarded"),
            sa.func.public.arc_rehearsal_try_int4(
                sa.cast(docs.c.extra_info, sa.dialects.postgresql.JSONB)["person_id"].astext
            ).label("reference"),
        )).all()
        if len(rows) != len(valid)+len(invalid)+1 or any(row.guarded != row.reference for row in rows):
            raise RuntimeError("Guarded document expression parity mismatch")
        for value, expected in ((42, {"CI-integer","CI-numeric-string"}),
                                (43, {"CI-other-integer"})):
            found = set(conn.execute(sa.select(docs.c.code).where(guarded == value)).scalars())
            if found != expected:
                raise RuntimeError("Guarded document filter mismatch")
        receipt["guarded_expression_document_parity_cases"] = len(rows)
        receipt["guarded_expression_filter_verified"] = True
        receipt["guarded_expression_verified"] = True
        receipt["phase"] = "guarded_expression_application_consumers"
        from sqlalchemy.orm import Session
        from adapters.db.models.person import Person
        from adapters.api.v1.invoices import _apply_invoice_list_text_search
        from app.services.document_list_sort import apply_invoice_search_ordering_from_body
        from app.services.warehouse_service import _invoice_ids_matching_warehouse_party_search

        # Additional rows are confined to the existing candidate savepoint.
        other_user = insert_id(User, first_name="CI", email="arc-overlay-other@example.invalid",
                               password_hash="not-a-login-hash", referral_code="arc-overlay-other")
        other_business = insert_id(Business, name="CI other tenant", owner_id=other_user,
                                   business_type=BusinessType.COMPANY, business_field=BusinessField.SERVICE,
                                   default_currency_id=currency_id)
        other_fiscal = insert_id(FiscalYear, business_id=other_business, title="CI other year",
                                 start_date=date(2026,1,1), end_date=date(2026,12,31))
        alpha = insert_id(Person, business_id=business_id, alias_name="Alpha ARCfixture", person_types="[]")
        zulu = insert_id(Person, business_id=business_id, alias_name="Zulu ARCfixture", person_types="[]")
        foreign = insert_id(Person, business_id=other_business, alias_name="Foreign ARCfixture", person_types="[]")
        sample = {
            "CI-wired-alpha": {"person_id":alpha},
            "CI-wired-alpha-string": {"person_id":str(alpha)},
            "CI-wired-zulu": {"person_id":zulu},
            "CI-wired-invalid": {"person_id":"malformed","person_name":"Fallback ARCfixture"},
            "CI-wired-overflow": {"person_id":2147483648},
            "CI-wired-missing": {},
            "CI-wired-foreign": {"person_id":foreign},
        }
        wired_ids = {code: insert_document(code, extra) for code, extra in sample.items()}
        other_doc = insert_id(Document, code="CI-other-tenant", business_id=other_business,
                              fiscal_year_id=other_fiscal, currency_id=currency_id,
                              created_by_user_id=other_user, document_date=date(2026,1,1),
                              document_type="CI", extra_info={"person_id":foreign})
        with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
            def base():
                return session.query(Document).filter(
                    Document.business_id == business_id, Document.id.in_(list(wired_ids.values()))
                )
            def codes(query):
                return {doc.code for doc in query.all()}
            expected_alpha = {"CI-wired-alpha","CI-wired-alpha-string"}
            guarded_person = guarded_document_person_id(Document.extra_info)
            if codes(base().filter(guarded_person == alpha)) != expected_alpha:
                raise RuntimeError("Guarded ORM person filter mismatch")
            for expression in (None, guarded_person):
                found = _apply_invoice_list_text_search(
                    base(), business_id=business_id, search="Alpha ARCfixture",
                    search_fields=["counterparty"], extra_info_person_id_expr=expression
                )
                if codes(found) != expected_alpha:
                    raise RuntimeError("Invoice counterparty search mismatch")
            foreign_search = _apply_invoice_list_text_search(
                base(), business_id=business_id, search="Foreign ARCfixture",
                search_fields=["counterparty"]
            )
            if foreign_search.count() != 0:
                raise RuntimeError("Invoice search crossed tenant boundary")
            for descending in (False, True):
                ordered = [doc.code for doc in apply_invoice_search_ordering_from_body(
                    base(), {"sort_by":"counterparty","sort_desc":descending}
                ).all()]
                alpha_order = ["CI-wired-alpha-string","CI-wired-alpha"]
                prefix = ["CI-wired-zulu"] + alpha_order if descending else alpha_order + ["CI-wired-zulu"]
                nulls = sorted((code for code in sample if code not in prefix),
                               key=lambda code: wired_ids[code], reverse=True)
                if ordered != prefix + nulls:
                    raise RuntimeError("Counterparty sorting or NULLS LAST mismatch")
            if set(_invoice_ids_matching_warehouse_party_search(session,business_id,"Alpha ARCfixture")) != {wired_ids[x] for x in expected_alpha}:
                raise RuntimeError("Warehouse counterparty search mismatch")
            if set(_invoice_ids_matching_warehouse_party_search(session,business_id,"Fallback ARCfixture")) != {wired_ids["CI-wired-invalid"]}:
                raise RuntimeError("Warehouse fallback search mismatch")
            if _invoice_ids_matching_warehouse_party_search(session,business_id,"Foreign ARCfixture"):
                raise RuntimeError("Warehouse search crossed tenant boundary")
            if set(_invoice_ids_matching_warehouse_party_search(session,other_business,"Foreign ARCfixture")) != {other_doc}:
                raise RuntimeError("Warehouse authorized tenant result mismatch")
            receipt["phase"] = "guarded_expression_combined_search_sort"
            # Use the same composition as the invoice endpoint, including
            # count, ordered results and offset/limit. The text search
            # joins Person; sorting must use its own scoped alias.
            def combined(search, descending, search_fields=None):
                query = _apply_invoice_list_text_search(
                    base(), business_id=business_id, search=search,
                    search_fields=search_fields, extra_info_person_id_expr=guarded_person
                )
                return apply_invoice_search_ordering_from_body(
                    query, {"sort_by":"counterparty","sort_desc":descending}
                )
            asc_prefix = ["CI-wired-alpha-string","CI-wired-alpha","CI-wired-zulu"]
            desc_prefix = ["CI-wired-zulu","CI-wired-alpha-string","CI-wired-alpha"]
            nulls = sorted((code for code in sample if code not in asc_prefix),
                           key=lambda code: wired_ids[code], reverse=True)
            for descending, expected in ((False,asc_prefix),(True,desc_prefix)):
                query = combined("ARCfixture", descending, ["counterparty"])
                if query.count() != len(expected) or [doc.code for doc in query.all()] != expected:
                    raise RuntimeError("Combined counterparty search/order mismatch")
            # Default search also matches document codes, retaining
            # malformed, missing and foreign IDs as NULL counterparties.
            query = combined("CI-wired", False)
            expected = asc_prefix + nulls
            if query.count() != len(expected) or [doc.code for doc in query.all()] != expected:
                raise RuntimeError("Combined default search lost documents")
            pages = []
            for offset in range(0,len(expected),2):
                pages.extend(doc.code for doc in query.offset(offset).limit(2).all())
            if pages != expected or len(set(pages)) != len(expected):
                raise RuntimeError("Combined search pagination unstable")
            if combined("Foreign ARCfixture", False, ["counterparty"]).count() != 0:
                raise RuntimeError("Combined search crossed tenant boundary")
            filtered = combined("CI-wired",False).filter(guarded_person == alpha)
            if filtered.count() != 2 or [doc.code for doc in filtered.all()] != asc_prefix[:2]:
                raise RuntimeError("Combined search/filter/order mismatch")
            receipt["guarded_expression_combined_scenarios_passed"] = 6
            receipt["guarded_expression_combined_search_sort_verified"] = True

            receipt["phase"] = "guarded_expression_plan_fixture"
            # Fixed synthetic workload, 3000 documents per tenant.
            # Every 100th document matches the tenant's selected person;
            # every 17th remaining document has an incompatible JSON ID.
            session.execute(sa.text("""
                INSERT INTO public.documents
                    (code,business_id,fiscal_year_id,currency_id,created_by_user_id,
                     registered_at,document_date,document_type,is_proforma,extra_info,created_at,updated_at)
                SELECT 'CI-plan-' || n::text,
                       CASE WHEN n <= 3000 THEN :business ELSE :other_business END,
                       CASE WHEN n <= 3000 THEN :fiscal ELSE :other_fiscal END,
                       :currency,
                       CASE WHEN n <= 3000 THEN :owner ELSE :other_owner END,
                       CURRENT_TIMESTAMP,DATE '2026-01-01','CI',false,
                       json_build_object('person_id',
                           CASE WHEN n % 100 = 0 THEN
                               CASE WHEN n <= 3000 THEN CAST(:alpha AS text) ELSE CAST(:foreign AS text) END
                           WHEN n % 17 = 0 THEN 'invalid'
                           ELSE CAST(:zulu AS text) END),
                       CURRENT_TIMESTAMP,CURRENT_TIMESTAMP
                  FROM generate_series(1,6000) AS series(n)
            """), {"business":business_id,"other_business":other_business,
                   "fiscal":fiscal_id,"other_fiscal":other_fiscal,"currency":currency_id,
                   "owner":user_id,"other_owner":other_user,"alpha":alpha,
                   "foreign":foreign,"zulu":zulu})
            session.execute(sa.text("ANALYZE public.documents"))
            session.execute(sa.text("ANALYZE public.persons"))
            plan_scope = sa.and_(docs.c.business_id==business_id,
                                 docs.c.code.like("CI-plan-%"),docs.c.extra_info.is_not(None))
            guarded_filter = sa.select(docs.c.id).where(
                plan_scope, guarded_document_person_id(docs.c.extra_info)==alpha
            )
            indexed_filter = sa.select(docs.c.id).where(
                plan_scope, sa.func.public.arc_rehearsal_try_int4(
                    sa.cast(docs.c.extra_info, sa.dialects.postgresql.JSONB)["person_id"].astext
                )==alpha
            )
            a_ids = set(session.scalars(guarded_filter))
            b_ids = set(session.scalars(indexed_filter))
            if len(a_ids)!=30 or a_ids!=b_ids:
                raise RuntimeError("Synthetic plan filter result parity mismatch")
            receipt["phase"] = "guarded_expression_plan_comparison"
            plan_conn = session.connection()
            plans = {"guarded_filter":summarize_explain(plan_conn, guarded_filter),
                     "function_index_filter":summarize_explain(plan_conn, indexed_filter)}
            if any(plan["actual_rows"]!=30 for plan in plans.values()):
                raise RuntimeError("Filter plan row count mismatch")
            combined_plan_query = _apply_invoice_list_text_search(
                session.query(Document).filter(plan_scope),
                business_id=business_id,search="CI-plan-",
                extra_info_person_id_expr=guarded_person,
            )
            combined_plan_query = apply_invoice_search_ordering_from_body(
                combined_plan_query, {"sort_by":"counterparty","sort_desc":False}
            ).limit(25)
            page = combined_plan_query.all()
            if len(page)!=25 or len({doc.id for doc in page})!=25 or any(
                doc.business_id!=business_id or doc.id not in a_ids for doc in page
            ):
                raise RuntimeError("Synthetic combined plan page mismatch")
            plans["combined_search_sort_page"] = summarize_explain(plan_conn,combined_plan_query.statement)
            if plans["combined_search_sort_page"]["actual_rows"]!=25:
                raise RuntimeError("Combined plan page row count mismatch")
            receipt["guarded_expression_plan_fixture_rows"] = 6000
            receipt["guarded_expression_plan_filter_matches"] = 30
            receipt["guarded_expression_plan_summary"] = plans
            receipt["guarded_expression_plan_parity_verified"] = True
            receipt["guarded_expression_production_performance_verified"] = False

            receipt["phase"] = "tenant_composite_index_comparison"
            # Stress tenant selectivity: all 3000 documents belonging to
            # the other tenant now contain the selected tenant's person ID.
            # Keep the original workload evidence separate.
            with session.begin_nested() as strategy:
                try:
                    changed = session.execute(sa.text("""
                        UPDATE public.documents
                           SET extra_info=json_build_object('person_id',CAST(:alpha AS text))
                         WHERE business_id=:other AND code LIKE 'CI-plan-%'
                    """), {"alpha":alpha,"other":other_business}).rowcount
                    if changed != 3000:
                        raise RuntimeError("Unexpected tenant-skew workload size")
                    session.execute(sa.text("ANALYZE public.documents"))
                    expr = sa.func.public.arc_rehearsal_try_int4(
                        sa.cast(docs.c.extra_info, sa.dialects.postgresql.JSONB)["person_id"].astext
                    )
                    # Same scoped filter for both index strategies.
                    if set(session.scalars(indexed_filter)) != a_ids or set(session.scalars(guarded_filter)) != a_ids:
                        raise RuntimeError("Skew changed tenant-scoped query results")
                    foreign_count = session.scalar(sa.select(sa.func.count()).select_from(docs).where(
                        docs.c.business_id==other_business,docs.c.code.like("CI-plan-%"),expr==alpha
                    ))
                    if foreign_count!=3000:
                        raise RuntimeError("Tenant skew did not reproduce shared lookup value")
                    def index_size(name):
                        return session.scalar(sa.text("SELECT pg_relation_size(to_regclass(:name))"),
                                              {"name":"public."+name})
                    single_name = "ix_documents_person_id_safe_candidate"
                    composite_name = "ix_documents_business_person_safe_candidate"
                    single = summarize_explain(plan_conn,indexed_filter)
                    single["index_bytes"] = index_size(single_name)
                    session.execute(sa.text("DROP INDEX public."+single_name))
                    # Full composite index intentionally has no partial
                    # predicate: callers need not add an explicit JSON
                    # IS NOT NULL condition to make it eligible.
                    session.execute(sa.text("""
                        CREATE INDEX ix_documents_business_person_safe_candidate
                            ON public.documents
                            (business_id, public.arc_rehearsal_try_int4(extra_info::jsonb->>'person_id'))
                    """))
                    session.execute(sa.text("ANALYZE public.documents"))
                    catalog_ok = session.scalar(sa.text("""
                        SELECT i.indisvalid AND i.indisready AND NOT i.indisunique
                               AND i.indnkeyatts=2 AND i.indnatts=2
                               AND i.indkey[0]=a.attnum AND i.indkey[1]=0
                               AND i.indexprs IS NOT NULL AND i.indpred IS NULL
                               AND am.amname='btree'
                          FROM pg_index i
                          JOIN pg_class idx ON idx.oid=i.indexrelid
                          JOIN pg_class t ON t.oid=i.indrelid
                          JOIN pg_namespace n ON n.oid=t.relnamespace
                          JOIN pg_am am ON am.oid=idx.relam
                          JOIN pg_attribute a ON a.attrelid=t.oid AND a.attname='business_id'
                         WHERE n.nspname='public' AND t.relname='documents'
                           AND idx.relname='ix_documents_business_person_safe_candidate'
                    """))
                    if catalog_ok is not True:
                        raise RuntimeError("Composite candidate catalog mismatch")
                    without_partial_predicate = sa.select(docs.c.id).where(
                        docs.c.business_id==business_id,docs.c.code.like("CI-plan-%"),expr==alpha
                    )
                    for stmt in (indexed_filter,without_partial_predicate):
                        if set(session.scalars(stmt)) != a_ids:
                            raise RuntimeError("Composite index changed scoped results")
                    composite = summarize_explain(plan_conn,indexed_filter)
                    composite["index_bytes"] = index_size(composite_name)
                    no_predicate = summarize_explain(plan_conn,without_partial_predicate)
                    if any(x["actual_rows"]!=30 for x in (single,composite,no_predicate)):
                        raise RuntimeError("Tenant skew explain result count mismatch")
                    receipt["tenant_composite_index_skew_rows"] = changed
                    receipt["tenant_composite_index_other_tenant_matches"] = foreign_count
                    receipt["tenant_composite_index_plan_summary"] = {
                        "single_partial":single, "composite_full":composite,
                        "composite_without_partial_predicate":no_predicate,
                    }
                    receipt["tenant_composite_index_used"] = composite_name in composite["indexes"]
                    receipt["tenant_composite_index_used_without_partial_predicate"] = composite_name in no_predicate["indexes"]
                    receipt["tenant_composite_index_catalog_verified"] = True
                    receipt["tenant_composite_index_parity_verified"] = True
                    rehearse_versioned_query_plans(session, receipt, docs, business_id, alpha, a_ids, other_business)
                finally:
                    if strategy.is_active:
                        strategy.rollback()
            if session.scalar(sa.text("""
                SELECT to_regclass('public.ix_documents_person_id_safe_candidate') IS NOT NULL
                   AND to_regclass('public.ix_documents_business_person_safe_candidate') IS NULL
            """)) is not True:
                raise RuntimeError("Index strategy rollback failed")
            if session.scalar(sa.select(sa.func.count()).select_from(docs).where(
                docs.c.business_id==other_business,docs.c.code.like("CI-plan-%"),expr==alpha
            )) != 0:
                raise RuntimeError("Tenant skew rollback failed")
            receipt["tenant_composite_index_rollback_verified"] = True
        receipt["guarded_expression_application_wiring_verified"] = True
        receipt["guarded_expression_consumer_scenarios_passed"] = 10
        receipt["guarded_expression_consumer_fixture_documents"] = len(sample)+1
    finally:
        if candidate.is_active:
            candidate.rollback()
    if conn.scalar(sa.text("""
        SELECT to_regclass('public.ix_documents_extra_info_person_id') IS NOT NULL
           AND to_regclass('public.ix_documents_person_id_safe_candidate') IS NULL
           AND to_regprocedure('public.arc_rehearsal_try_int4(text)') IS NULL
    """)) is not True:
        raise RuntimeError("Candidate rollback left schema changes")
    if conn.scalar(sa.select(sa.func.count()).select_from(docs)) != len(valid):
        raise RuntimeError("Candidate rollback left synthetic documents")
    receipt["safe_expression_candidate_rolled_back"] = True

    rehearse_index_transition(conn, receipt, docs, insert_document, invalid, valid)
    rehearse_alembic_index_draft(conn, receipt, docs, insert_document, valid)


def rehearse_candidate_revision_graph(fixture, marker, receipt):
    """Validate a prospective revision in a copied graph and an isolated test graph."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import shutil
    import sqlalchemy as sa
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from alembic.migration import MigrationContext
    from arc_person_id_index_migration_draft import state

    receipt["phase"] = "alembic_candidate_revision_graph"
    source = Path(__file__).resolve().parent / "migrations"
    original = ScriptDirectory(str(source))
    parent = EXPECTED_HEAD
    candidate = "arc_person_id_index_v1_candidate"
    if original.get_heads() != [parent]:
        raise RuntimeError("Unexpected active migration graph")
    # This source is intentionally generated only in a temporary directory.
    revision_source = (
        '"""Disposable revision candidate; not approved for live use."""\n'
        'from alembic import op\n'
        'from arc_person_id_index_migration_draft import upgrade_candidate, downgrade_candidate\n'
        f'revision = {candidate!r}\n'
        f'down_revision = {parent!r}\n'
        'branch_labels = None\n'
        'depends_on = None\n'
        'def _reviewed_mapping():\n'
        '    mapping = op.get_context().config.attributes.get("arc_release_role_mapping")\n'
        '    if mapping != {"migration_role":"arc_clean_owner", "runtime_role":"arc_clean_login", "grant_role":"arc_clean_runtime"}:\n'
        '        raise RuntimeError("Explicit fixture release role mapping required")\n'
        '    return mapping\n'
        'def upgrade():\n    upgrade_candidate(op, release_role_mapping=_reviewed_mapping())\n'
        'def downgrade():\n    downgrade_candidate(op, release_role_mapping=_reviewed_mapping())\n'
    )
    compile(revision_source, "candidate_revision.py", "exec")
    with TemporaryDirectory(prefix="arc-revision-") as directory:
        root = Path(directory)
        copied = root / "full_graph"
        shutil.copytree(source, copied, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (copied / "versions" / "arc_person_id_index_v1_candidate.py").write_text(
            revision_source, encoding="utf-8")
        graph = ScriptDirectory(str(copied))
        if graph.get_heads() != [candidate] or graph.get_revision(candidate).down_revision != parent:
            raise RuntimeError("Candidate revision graph mismatch")
        if [r.revision for r in graph.iterate_revisions(candidate, parent)] != [candidate]:
            raise RuntimeError("Candidate revision path mismatch")
        receipt["alembic_candidate_parent_revision"] = parent
        receipt["alembic_candidate_revision_id"] = candidate
        receipt["alembic_candidate_full_graph_verified"] = True

        # Execute only a two-revision synthetic graph; do not replay history.
        isolated = root / "isolated"
        versions = isolated / "versions"
        versions.mkdir(parents=True)
        (versions / "parent.py").write_text(
            f'revision = {parent!r}\ndown_revision = None\n'
            'branch_labels = None\ndepends_on = None\n'
            'def upgrade(): pass\ndef downgrade(): pass\n', encoding="utf-8")
        (versions / "candidate.py").write_text(revision_source, encoding="utf-8")
        env_source = """from alembic import context
connection = context.config.attributes["connection"]
context.configure(
    connection=connection,
    transactional_ddl=True,
    version_table_schema="arc_ci_revision_rehearsal",
    on_version_apply=context.config.attributes.get("on_version_apply", ()),
)
with context.begin_transaction():
    context.run_migrations()
"""
        compile(env_source, "isolated/env.py", "exec")
        (isolated / "env.py").write_text(env_source, encoding="utf-8")
        config = Config()
        config.set_main_option("script_location", str(isolated))
        receipt["phase"] = "alembic_candidate_revision_roundtrip"
        with fixture.connect() as conn:
            check_fixture(conn, marker, require_empty=False)
            if state(conn) != (False,False,False):
                raise RuntimeError("Unexpected revision rehearsal baseline")
            try:
                conn.exec_driver_sql("CREATE SCHEMA arc_ci_revision_rehearsal")
                conn.exec_driver_sql(PERFORMANCE_INDEX_DDL["ix_documents_extra_info_person_id"])
                config.attributes["connection"] = conn
                def heads():
                    return MigrationContext.configure(conn, opts={
                        "version_table_schema": "arc_ci_revision_rehearsal"
                    }).get_current_heads()
                command.upgrade(config, parent)
                if heads() != (parent,) or state(conn) != (True,False,False):
                    raise RuntimeError("Synthetic parent revision mismatch")
                receipt["phase"] = "alembic_candidate_mandatory_role_mapping"
                mapping = {"migration_role":OWNER,"runtime_role":"arc_clean_login",
                           "grant_role":"arc_clean_runtime"}

                def reject_revision(invoke, expected, target_head, target_state):
                    try:
                        with conn.begin_nested():
                            invoke()
                    except RuntimeError as exc:
                        if str(exc)!=expected:
                            raise
                    else:
                        raise RuntimeError("Candidate revision bypassed release guard")
                    if heads()!=target_head or state(conn)!=target_state:
                        raise RuntimeError("Refused revision changed version or catalog")

                reject_revision(lambda: command.upgrade(config,candidate),
                    "Explicit fixture release role mapping required",(parent,),(True,False,False))
                config.attributes["arc_release_role_mapping"] = {**mapping,"grant_role":OWNER}
                reject_revision(lambda: command.upgrade(config,candidate),
                    "Explicit fixture release role mapping required",(parent,),(True,False,False))
                config.attributes["arc_release_role_mapping"] = mapping
                reject_revision(lambda: command.upgrade(config,candidate),
                    "Runtime membership or document privileges mismatch",(parent,),(True,False,False))
                conn.exec_driver_sql("GRANT SELECT, INSERT, UPDATE ON public.documents TO arc_clean_runtime")
                conn.exec_driver_sql("GRANT USAGE ON SEQUENCE public.documents_id_seq TO arc_clean_runtime")
                receipt["alembic_candidate_release_guard_upgrade_refusals"] = 3

                class InjectedRevisionFailure(RuntimeError):
                    pass

                def fail_after_version_apply(direction, target, expected_state, invoke):
                    before_heads, before_state = heads(), state(conn)
                    observed = []
                    def after_apply(**kwargs):
                        if heads() != (target,) or state(conn) != expected_state:
                            raise RuntimeError("Unexpected state at version-apply callback")
                        observed.append(direction)
                        raise InjectedRevisionFailure(direction)
                    config.attributes["on_version_apply"] = (after_apply,)
                    try:
                        try:
                            with conn.begin_nested():
                                invoke()
                        except InjectedRevisionFailure as exc:
                            if str(exc) != direction:
                                raise
                        else:
                            raise RuntimeError("Injected revision failure was not propagated")
                    finally:
                        config.attributes.pop("on_version_apply", None)
                    if observed != [direction] or heads() != before_heads or state(conn) != before_state:
                        raise RuntimeError("Failed revision changed version or catalog")
                    receipt["alembic_candidate_" + direction + "_atomicity_verified"] = True

                receipt["phase"] = "alembic_candidate_failed_upgrade"
                fail_after_version_apply("upgrade_failure", candidate, (False,True,True),
                                         lambda: command.upgrade(config, candidate))
                command.upgrade(config, candidate)
                if heads() != (candidate,) or state(conn) != (False,True,True):
                    raise RuntimeError("Candidate revision upgrade mismatch")
                receipt["phase"] = "alembic_candidate_mandatory_downgrade_mapping"
                config.attributes.pop("arc_release_role_mapping")
                reject_revision(lambda: command.downgrade(config,parent),
                    "Explicit fixture release role mapping required",(candidate,),(False,True,True))
                config.attributes["arc_release_role_mapping"] = mapping
                receipt["alembic_candidate_release_guard_downgrade_refusal_verified"] = True
                receipt["phase"] = "alembic_candidate_downgrade_role_revalidation"
                for sql, expected in (
                    ("REVOKE UPDATE ON public.documents FROM arc_clean_runtime",
                     "Runtime membership or document privileges mismatch"),
                    ("REVOKE EXECUTE ON FUNCTION public.arc_person_id_int4_v1_candidate(text) FROM arc_clean_runtime",
                     "Candidate index or routine contract mismatch"),
                ):
                    with conn.begin_nested() as drift:
                        try:
                            conn.exec_driver_sql(sql)
                            reject_revision(lambda: command.downgrade(config,parent),
                                expected,(candidate,),(False,True,True))
                        finally:
                            if drift.is_active:
                                drift.rollback()
                receipt["alembic_candidate_downgrade_role_drift_refusals"] = 2
                receipt["alembic_candidate_downgrade_role_revalidation_verified"] = True
                receipt["phase"] = "alembic_candidate_failed_downgrade"
                # Exercise a real catalog refusal in addition to the injected late failure.
                with conn.begin_nested() as drift:
                    try:
                        conn.exec_driver_sql(
                            "GRANT EXECUTE ON FUNCTION public.arc_person_id_int4_v1_candidate(text) TO PUBLIC")
                        try:
                            with conn.begin_nested():
                                command.downgrade(config, parent)
                        except RuntimeError as exc:
                            if str(exc) != "Candidate index or routine contract mismatch":
                                raise
                        else:
                            raise RuntimeError("Revision accepted unexpected PUBLIC EXECUTE")
                        if heads() != (candidate,) or state(conn) != (False,True,True):
                            raise RuntimeError("Refused downgrade changed version or catalog")
                        receipt["alembic_candidate_downgrade_refusal_version_verified"] = True
                    finally:
                        if drift.is_active:
                            drift.rollback()
                fail_after_version_apply("downgrade_failure", parent, (True,False,False),
                                         lambda: command.downgrade(config, parent))
                receipt["alembic_candidate_failure_atomicity_verified"] = True
                receipt["phase"] = "alembic_candidate_revision_roundtrip"
                command.downgrade(config, parent)
                if heads() != (parent,) or state(conn) != (True,False,False):
                    raise RuntimeError("Candidate revision downgrade mismatch")
                command.downgrade(config, "base")
                if heads() != ():
                    raise RuntimeError("Synthetic graph failed to return to base")
                if conn.scalar(sa.text("SELECT to_regclass('public.alembic_version') IS NULL")) is not True:
                    raise RuntimeError("Public migration version table unexpectedly created")
                receipt["alembic_candidate_version_roundtrip_verified"] = True
                receipt["alembic_candidate_release_guard_verified"] = True
            finally:
                conn.rollback()
            check_fixture(conn, marker, require_empty=False)
            if state(conn) != (False,False,False) or conn.scalar(sa.text("""
                SELECT to_regnamespace('arc_ci_revision_rehearsal') IS NULL
                   AND to_regclass('public.alembic_version') IS NULL
            """)) is not True:
                raise RuntimeError("Revision rehearsal left database artifacts")
            grants = conn.execute(sa.text("""
                SELECT has_table_privilege('arc_clean_login','public.documents','SELECT'),
                       has_table_privilege('arc_clean_login','public.documents','INSERT'),
                       has_table_privilege('arc_clean_login','public.documents','UPDATE'),
                       has_sequence_privilege('arc_clean_login','public.documents_id_seq','USAGE')
            """)).one()
            if tuple(grants)!=(False,False,False,False):
                raise RuntimeError("Candidate revision rehearsal leaked grants")
            receipt["alembic_candidate_release_guard_grant_rollback_verified"] = True
            receipt["alembic_candidate_revision_rollback_verified"] = True
    if ScriptDirectory(str(source)).get_heads() != [parent]:
        raise RuntimeError("Active Alembic graph changed")
    receipt["alembic_candidate_active_graph_unchanged"] = True
    receipt["alembic_candidate_revision_verified"] = True


def seed_direct_runtime_login(conn):
    """Commit only synthetic FK parents for the independent runtime connection."""
    import sqlalchemy as sa
    from datetime import date
    from adapters.db.models.user import User
    from adapters.db.models.business import Business, BusinessType, BusinessField
    from adapters.db.models.currency import Currency
    from adapters.db.models.fiscal_year import FiscalYear

    parents = []
    def insert(model, **values):
        table = model.__table__
        if conn.scalar(sa.select(sa.func.count()).select_from(table)) != 0:
            raise RuntimeError("Direct login seed requires empty parent table")
        value = conn.execute(sa.insert(table).values(**values).returning(table.c.id)).scalar_one()
        parents.append((table, value))
        return value

    user = insert(User, first_name="CI", email="arc-direct-login@example.invalid",
                  password_hash="not-a-login-hash", referral_code="arc-direct-login")
    currency = insert(Currency, name="CI direct login", title="CI direct login",
                      symbol="CI", code="CI", decimal_places=0)
    business = insert(Business, name="CI direct login", owner_id=user,
                      business_type=BusinessType.COMPANY, business_field=BusinessField.SERVICE,
                      default_currency_id=currency)
    fiscal = insert(FiscalYear, business_id=business, title="CI direct login year",
                    start_date=date(2026,1,1), end_date=date(2026,12,31))
    return parents, {"business_id":business,"fiscal_year_id":fiscal,
                     "currency_id":currency,"created_by_user_id":user}


def rehearse_direct_runtime_login(marker, receipt, references):
    """Connect with separate CI-only credentials, never SET ROLE or live DSNs."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from app.core.document_person_id_expression import (
        candidate_person_id_available, transaction_safe_document_person_id,
    )
    login = "arc_clean_login"
    url = sa.URL.create("postgresql+psycopg2", username=login,
        password="arc-clean-runtime-fixture-only", host=HOST, port=PORT, database=DATABASE)
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool,
                              connect_args={"connect_timeout":5})
    try:
        with engine.connect() as conn:
            identity = conn.execute(sa.text("""
                SELECT current_database(), current_user, session_user,
                       pg_get_userbyid(d.datdba), shobj_description(d.oid,'pg_database'),
                       r.rolcanlogin, r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                       r.rolreplication, r.rolbypassrls,
                       pg_has_role(current_user,'arc_clean_runtime','USAGE'),
                       pg_has_role(current_user,'arc_clean_owner','MEMBER')
                  FROM pg_database d JOIN pg_roles r ON r.rolname=current_user
                 WHERE d.datname=current_database()
            """)).one()
            if tuple(identity)!=(DATABASE,login,login,OWNER,marker,
                                 True,False,False,False,False,False,True,False):
                raise RuntimeError("Independent runtime login identity mismatch")
            if not candidate_person_id_available(conn):
                raise RuntimeError("Direct runtime login lacks candidate capability")
            docs = sa.table("documents", sa.column("extra_info",sa.dialects.postgresql.JSONB()),
                            schema="public")
            selected = transaction_safe_document_person_id(conn, docs.c.extra_info)
            if "arc_person_id_int4_v1_candidate" not in str(selected):
                raise RuntimeError("Direct login did not select versioned expression")
            if conn.execute(sa.select(selected).select_from(docs)).all():
                raise RuntimeError("Unexpected fixture document rows")
            for value, expected in (("42",42),("invalid",None),("2147483648",None)):
                literal = sa.literal({"person_id":value},type_=sa.dialects.postgresql.JSONB())
                if conn.scalar(sa.select(transaction_safe_document_person_id(conn,literal)))!=expected:
                    raise RuntimeError("Direct login scalar query mismatch")
            for sql in ("SELECT id FROM public.users LIMIT 1",
                        "DELETE FROM public.documents WHERE false",
                        "CREATE TABLE public.arc_runtime_forbidden_login(id integer)",
                        "DROP INDEX public.ix_documents_business_person_v1_candidate"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Direct runtime login unexpectedly privileged")
            receipt["direct_runtime_login_denials_verified"] = 4

            receipt["phase"] = "direct_runtime_login_writes"
            from datetime import date
            from adapters.db.models.document import Document
            table = Document.__table__
            person_expr = transaction_safe_document_person_id(conn, table.c.extra_info)
            def write(code, extra):
                return conn.execute(sa.insert(table).values(
                    **references, code=code, document_date=date(2026,1,1),
                    document_type="CI", extra_info=extra
                ).returning(table.c.id)).scalar_one()

            valid = write("CI-direct-valid", {"person_id":"42"})
            malformed = write("CI-direct-malformed", {"person_id":"invalid"})
            overflow = write("CI-direct-overflow", {"person_id":2147483648})
            def lookup():
                return set(conn.scalars(sa.select(table.c.id).where(
                    table.c.business_id==references["business_id"], person_expr==42)))
            if lookup()!={valid}:
                raise RuntimeError("Direct login indexed insert mismatch")
            if conn.execute(sa.update(table).where(table.c.id==malformed)
                    .values(extra_info={"person_id":42})).rowcount!=1:
                raise RuntimeError("Direct login valid update failed")
            if lookup()!={valid,malformed}:
                raise RuntimeError("Direct login indexed valid update mismatch")
            if conn.execute(sa.update(table).where(table.c.id==valid)
                    .values(extra_info={"person_id":2147483648})).rowcount!=1:
                raise RuntimeError("Direct login malformed update failed")
            if lookup()!={malformed}:
                raise RuntimeError("Direct login indexed malformed update mismatch")
            rows = dict(conn.execute(sa.select(table.c.id, person_expr).where(
                table.c.id.in_([valid,malformed,overflow]))).all())
            if rows!={valid:None,malformed:42,overflow:None}:
                raise RuntimeError("Direct login conversion result mismatch")
            receipt["direct_runtime_login_insert_cases_verified"] = 3
            receipt["direct_runtime_login_update_cases_verified"] = 2
            receipt["direct_runtime_login_write_verified"] = True
            conn.rollback()
    finally:
        engine.dispose()
    receipt["direct_runtime_login_verified"] = True


def rehearse_committed_schema_coordination(fixture, marker, receipt):
    """Observe a committed candidate across sessions in the disposable CI database."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from app.core.document_person_id_expression import (
        transaction_safe_document_person_id,
        PERSON_INDEX_LOCK_NAMESPACE, PERSON_INDEX_LOCK_RESOURCE,
    )
    from arc_person_id_index_migration_draft import upgrade_candidate, downgrade_candidate, state

    def operations(conn):
        return Operations(MigrationContext.configure(conn))

    def verify_reader(conn, indexed):
        docs = sa.table("documents", sa.column("extra_info", sa.dialects.postgresql.JSONB()),
                        schema="public")
        expr = transaction_safe_document_person_id(conn, docs.c.extra_info)
        if ("arc_person_id_int4_v1_candidate" in str(expr.compile(
                dialect=conn.dialect))) != indexed:
            raise RuntimeError("Committed schema expression selection mismatch")
        if conn.execute(sa.select(expr).select_from(docs)).all():
            raise RuntimeError("Expected empty committed fixture documents")
        for value, expected in (("42",42),("invalid",None),("2147483648",None)):
            literal = sa.literal({"person_id":value}, type_=sa.dialects.postgresql.JSONB())
            selected = transaction_safe_document_person_id(conn, literal)
            if conn.scalar(sa.select(selected)) != expected:
                raise RuntimeError("Committed schema scalar query mismatch")

    receipt["phase"] = "committed_schema_preflight"
    with fixture.connect() as migration:
        check_fixture(migration, marker, require_empty=False)
        if state(migration)!=(False,False,False) or migration.scalar(sa.text(
            "SELECT EXISTS (SELECT 1 FROM public.documents)"
        )):
            raise RuntimeError("Unexpected committed rehearsal baseline")
        migration.rollback()
        parents = []
        try:
            with migration.begin():
                check_fixture(migration, marker, require_empty=False)
                migration.exec_driver_sql(PERFORMANCE_INDEX_DDL["ix_documents_extra_info_person_id"])
                from arc_person_id_index_migration_draft import review_release_preflight
                receipt["phase"] = "release_preflight_role_mapping"
                role_mapping = {"migration_role":OWNER,"runtime_role":"arc_clean_login",
                                "grant_role":"arc_clean_runtime"}

                def reject_preflight(mapping, reason):
                    try:
                        review_release_preflight(migration, **mapping)
                    except RuntimeError as exc:
                        if str(exc)!=reason:
                            raise
                    else:
                        raise RuntimeError("Release preflight unexpectedly accepted unsafe configuration")
                    if state(migration)!=(True,False,False):
                        raise RuntimeError("Rejected preflight changed historical state")

                reject_preflight(role_mapping, "Runtime membership or document privileges mismatch")
                reject_preflight({**role_mapping,"runtime_role":OWNER},
                                 "Separate migration, runtime login and grant roles required")
                reject_preflight({**role_mapping,"migration_role":"arc_wrong_owner"},
                                 "Migration identity or document ownership mismatch")
                pending_parents, references = seed_direct_runtime_login(migration)
                migration.exec_driver_sql("GRANT SELECT, INSERT, UPDATE ON public.documents TO arc_clean_runtime")
                if migration.scalar(sa.text("SELECT pg_get_serial_sequence('public.documents','id')"))!="public.documents_id_seq":
                    raise RuntimeError("Unexpected fixture document sequence")
                migration.exec_driver_sql("GRANT USAGE ON SEQUENCE public.documents_id_seq TO arc_clean_runtime")
                result = review_release_preflight(migration, **role_mapping)
                if result!={"identity_verified":True,"role_mapping_verified":True,
                           "legacy_index_verified":True,"visible_data_compatible":True,
                           "live_migration_authorized":False} or state(migration)!=(True,False,False):
                    raise RuntimeError("Release preflight contract mismatch")
                receipt["release_preflight_refusals_verified"] = 3
                receipt["release_preflight_contract_verified"] = True
                receipt["phase"] = "release_preflight_locked_revalidation"
                # A previously successful review is not sufficient: simulate
                # permission drift before the actual migration acquires locks.
                with migration.begin_nested() as drift:
                    try:
                        migration.exec_driver_sql("REVOKE INSERT ON public.documents FROM arc_clean_runtime")
                        try:
                            with migration.begin_nested():
                                upgrade_candidate(operations(migration), release_role_mapping=role_mapping)
                        except RuntimeError as exc:
                            if str(exc)!="Runtime membership or document privileges mismatch":
                                raise
                        else:
                            raise RuntimeError("Locked migration accepted stale preflight")
                        if state(migration)!=(True,False,False):
                            raise RuntimeError("Locked preflight rejection changed schema")
                        receipt["release_preflight_stale_receipt_rejected"] = True
                    finally:
                        if drift.is_active:
                            drift.rollback()
                upgrade_candidate(operations(migration), release_role_mapping=role_mapping)
                receipt["release_preflight_locked_revalidation_verified"] = True
                if state(migration)!=(False,True,True):
                    raise RuntimeError("Candidate installation mismatch")
            parents = pending_parents  # Cleanup only rows whose transaction committed.
            receipt["phase"] = "committed_schema_direct_runtime_login"
            rehearse_direct_runtime_login(marker, receipt, references)
            with migration.begin():
                if migration.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public.documents)")):
                    raise RuntimeError("Direct runtime login rollback left documents")
            receipt["direct_runtime_login_write_rollback_verified"] = True
            receipt["phase"] = "committed_schema_independent_readers"
            with fixture.connect() as reader, fixture.connect() as second:
                try:
                    check_fixture(reader, marker, require_empty=False)
                    check_fixture(second, marker, require_empty=False)
                    pids = {c.scalar(sa.text("SELECT pg_backend_pid()")) for c in (reader,second,migration)}
                    if len(pids)!=3 or state(reader)!=(False,True,True) or state(second)!=(False,True,True):
                        raise RuntimeError("Candidate not visible to independent readers")
                    verify_reader(reader, True)
                    verify_reader(second, True)
                    receipt["committed_schema_independent_readers_verified"] = True
                    migration.rollback()
                    try:
                        with migration.begin():
                            downgrade_candidate(operations(migration))
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="55P03":
                            raise
                        receipt["committed_schema_downgrade_sqlstate"] = "55P03"
                    else:
                        raise RuntimeError("Downgrade bypassed active readers")
                    if state(migration)!=(False,True,True):
                        raise RuntimeError("Failed downgrade changed committed candidate")
                    migration.rollback()
                    reader.commit()
                    with migration.begin():
                        locked = migration.scalar(sa.text("""
                            SELECT pg_catalog.pg_try_advisory_xact_lock(:namespace,:resource)
                        """), {"namespace":PERSON_INDEX_LOCK_NAMESPACE,
                               "resource":PERSON_INDEX_LOCK_RESOURCE})
                        if locked is not False:
                            raise RuntimeError("Second reader no longer protected candidate")
                    verify_reader(second, True)
                    second.rollback()
                    receipt["committed_schema_reader_protection_verified"] = True
                finally:
                    reader.rollback()
                    second.rollback()
            receipt["phase"] = "committed_schema_downgrade"
            with migration.begin():
                downgrade_candidate(operations(migration))
                if state(migration)!=(True,False,False):
                    raise RuntimeError("Committed downgrade mismatch")
            with fixture.connect() as reader:
                check_fixture(reader, marker, require_empty=False)
                if state(reader)!=(True,False,False):
                    raise RuntimeError("Downgrade not visible to fresh reader")
                verify_reader(reader, False)
            receipt["committed_schema_fallback_verified"] = True
        finally:
            migration.rollback()
            with migration.begin():
                check_fixture(migration, marker, require_empty=False)
                migration.exec_driver_sql("REVOKE SELECT, INSERT, UPDATE ON public.documents FROM arc_clean_runtime")
                migration.exec_driver_sql("REVOKE USAGE ON SEQUENCE public.documents_id_seq FROM arc_clean_runtime")
                if migration.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public.documents)")):
                    raise RuntimeError("Refusing cleanup while runtime documents remain")
                for table, value in reversed(parents):
                    if migration.execute(sa.delete(table).where(table.c.id==value)).rowcount!=1:
                        raise RuntimeError("Direct runtime seed cleanup mismatch")
                    if migration.scalar(sa.select(sa.func.count()).select_from(table))!=0:
                        raise RuntimeError("Direct runtime seed cleanup left rows")
                current = state(migration)
                if current==(False,True,True):
                    downgrade_candidate(operations(migration))
                    current = state(migration)
                if current==(True,False,False):
                    migration.exec_driver_sql("DROP INDEX public.ix_documents_extra_info_person_id")
                elif current!=(False,False,False):
                    raise RuntimeError("Unexpected committed cleanup state")
        with fixture.connect() as observer:
            check_fixture(observer, marker, require_empty=False)
            if state(observer)!=(False,False,False) or observer.scalar(sa.text(
                "SELECT to_regclass('public.alembic_version') IS NULL"
            )) is not True:
                raise RuntimeError("Committed rehearsal cleanup incomplete")
            grants = observer.execute(sa.text("""
                SELECT has_table_privilege('arc_clean_login','public.documents','SELECT'),
                       has_table_privilege('arc_clean_login','public.documents','INSERT'),
                       has_table_privilege('arc_clean_login','public.documents','UPDATE'),
                       has_sequence_privilege('arc_clean_login','public.documents_id_seq','USAGE')
            """)).one()
            if tuple(grants)!=(False,False,False,False):
                raise RuntimeError("Direct login fixture grant leaked")
            if any(observer.scalar(sa.select(sa.func.count()).select_from(table))!=0
                   for table,_ in parents):
                raise RuntimeError("Direct login seed rows visible after cleanup")
        receipt["direct_runtime_login_seed_cleanup_verified"] = True
        receipt["direct_runtime_login_grant_cleanup_verified"] = True
        receipt["committed_schema_cleanup_verified"] = True
    receipt["committed_schema_coordination_verified"] = True


def rehearse_schema_coordination(fixture, marker, receipt):
    """Exercise cooperative reader/migration locks on independent CI sessions."""
    import time
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from app.core.document_person_id_expression import (
        PERSON_INDEX_LOCK_NAMESPACE, PERSON_INDEX_LOCK_RESOURCE,
        transaction_safe_document_person_id,
    )
    from arc_person_id_index_migration_draft import upgrade_candidate, downgrade_candidate, state
    key = {"namespace":PERSON_INDEX_LOCK_NAMESPACE,"resource":PERSON_INDEX_LOCK_RESOURCE}
    extra = sa.column("extra_info", sa.dialects.postgresql.JSONB())
    def select_mode(connection, indexed):
        expression = transaction_safe_document_person_id(connection, extra)
        if ("arc_person_id_int4_v1_candidate" in str(expression.compile(
                dialect=connection.dialect))) != indexed:
            raise RuntimeError("Unexpected coordinated expression mode")
    def holds(connection, pid, mode):
        return connection.scalar(sa.text("""
            SELECT EXISTS (SELECT 1 FROM pg_locks
                WHERE locktype='advisory' AND pid=:pid AND mode=:mode AND granted
                  AND classid=CAST(:namespace AS oid) AND objid=CAST(:resource AS oid)
                  AND objsubid=2)
        """), {**key,"pid":pid,"mode":mode}) is True

    receipt["phase"] = "schema_coordination_shared_reader"
    with fixture.connect() as reader, fixture.connect() as migration:
        check_fixture(reader, marker, require_empty=False)
        check_fixture(migration, marker, require_empty=False)
        reader_pid = reader.scalar(sa.text("SELECT pg_backend_pid()"))
        migration_pid = migration.scalar(sa.text("SELECT pg_backend_pid()"))
        if reader_pid==migration_pid or state(migration)!=(False,False,False):
            raise RuntimeError("Unexpected coordination baseline")
        try:
            select_mode(reader, False)
            if not holds(migration, reader_pid, "ShareLock"):
                raise RuntimeError("Reader did not retain transaction shared lock")
            migration.exec_driver_sql("SET LOCAL statement_timeout = '20s'")
            migration.exec_driver_sql(PERFORMANCE_INDEX_DDL["ix_documents_extra_info_person_id"])
            op = Operations(MigrationContext.configure(migration))
            started = time.monotonic()
            try:
                with migration.begin_nested():
                    upgrade_candidate(op)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="55P03":
                    raise
                receipt["schema_coordination_migration_wait_ms"] = round((time.monotonic()-started)*1000)
                receipt["schema_coordination_migration_sqlstate"] = "55P03"
            else:
                raise RuntimeError("Migration bypassed shared advisory lock")
            if state(migration)!=(True,False,False) or holds(migration,migration_pid,"ExclusiveLock"):
                raise RuntimeError("Timed-out coordination changed migration baseline")
            receipt["schema_coordination_shared_reader_verified"] = True
            reader.rollback()

            receipt["phase"] = "schema_coordination_exclusive_migration"
            upgrade_candidate(op)
            if state(migration)!=(False,True,True) or not holds(migration,migration_pid,"ExclusiveLock"):
                raise RuntimeError("Migration did not hold exclusive advisory lock")
            check_fixture(reader, marker, require_empty=False)
            # Selection must immediately fall back without probing candidate
            # catalog objects or acquiring a shared lock behind the writer.
            select_mode(reader, False)
            if holds(migration,reader_pid,"ShareLock"):
                raise RuntimeError("Reader unexpectedly acquired lock during migration")
            receipt["schema_coordination_busy_fallback_verified"] = True
            reader.rollback()
            downgrade_candidate(op)
            if state(migration)!=(True,False,False):
                raise RuntimeError("Coordinated roundtrip failed")
            receipt["schema_coordination_exclusive_migration_verified"] = True
        finally:
            reader.rollback()
            migration.rollback()
        check_fixture(reader, marker, require_empty=False)
        select_mode(reader, False)
        if state(reader)!=(False,False,False) or not holds(reader,reader_pid,"ShareLock"):
            raise RuntimeError("Coordination did not recover after rollback")
        reader.rollback()
        check_fixture(migration, marker, require_empty=False)
        if holds(migration,reader_pid,"ShareLock") or holds(migration,migration_pid,"ExclusiveLock"):
            raise RuntimeError("Transaction advisory locks leaked")
        receipt["schema_coordination_lock_release_verified"] = True
    receipt["schema_coordination_verified"] = True


def rehearse_alembic_lock_contention(fixture, marker, receipt):
    """Use independent local sessions and a real incompatible table lock."""
    import time
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from arc_person_id_index_migration_draft import (
        upgrade_candidate, downgrade_candidate, state, _legacy_contract,
    )
    receipt["phase"] = "alembic_lock_contention"
    with fixture.connect() as blocker, fixture.connect() as worker:
        check_fixture(blocker, marker, require_empty=False)
        check_fixture(worker, marker, require_empty=False)
        blocker_pid = blocker.scalar(sa.text("SELECT pg_backend_pid()"))
        worker_pid = worker.scalar(sa.text("SELECT pg_backend_pid()"))
        if blocker_pid == worker_pid:
            raise RuntimeError("Independent PostgreSQL sessions required")
        if state(worker) != (False,False,False):
            raise RuntimeError("Unexpected lock rehearsal baseline")
        worker.exec_driver_sql("SET LOCAL statement_timeout = '20s'")
        blocker.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        # SHARE permits the worker's ordinary CREATE INDEX (SHARE) but
        # conflicts with the draft's SHARE ROW EXCLUSIVE upgrade lock.
        blocker.exec_driver_sql("LOCK TABLE public.documents IN SHARE MODE")
        try:
            worker.exec_driver_sql(PERFORMANCE_INDEX_DDL["ix_documents_extra_info_person_id"])
            _legacy_contract(worker)
            if state(worker) != (True,False,False):
                raise RuntimeError("Historical index fixture missing")
            if worker.scalar(sa.text("""
                SELECT EXISTS (SELECT 1 FROM pg_locks
                 WHERE pid=:pid AND relation='public.documents'::regclass
                   AND mode='ShareLock' AND granted)
            """), {"pid": blocker_pid}) is not True:
                raise RuntimeError("Independent blocker lock not confirmed")
            op = Operations(MigrationContext.configure(worker))
            before_timeout = worker.scalar(sa.text("SHOW lock_timeout"))
            started = time.monotonic()
            try:
                with worker.begin_nested():
                    upgrade_candidate(op)
            except DBAPIError as exc:
                code = getattr(exc.orig, "pgcode", None)
                if code != "55P03":
                    raise
                receipt["alembic_lock_timeout_sqlstate"] = code
                receipt["alembic_lock_wait_ms"] = round((time.monotonic()-started)*1000)
            else:
                raise RuntimeError("Migration did not honor conflicting lock")
            if state(worker) != (True,False,False):
                raise RuntimeError("Timed-out migration changed catalog")
            _legacy_contract(worker)
            if worker.scalar(sa.text("SHOW lock_timeout")) != before_timeout:
                raise RuntimeError("Savepoint did not restore lock timeout")
            receipt["alembic_lock_timeout_rollback_verified"] = True
            blocker.rollback()
            receipt["phase"] = "alembic_lock_retry_after_release"
            upgrade_candidate(op)
            if state(worker) != (False,True,True):
                raise RuntimeError("Upgrade after blocker release failed")
            downgrade_candidate(op)
            if state(worker) != (True,False,False):
                raise RuntimeError("Downgrade after blocker release failed")
            receipt["alembic_lock_release_roundtrip_verified"] = True
        finally:
            blocker.rollback()
            worker.rollback()
        check_fixture(worker, marker, require_empty=False)
        if state(worker) != (False,False,False) or worker.scalar(sa.text(
            "SELECT EXISTS (SELECT 1 FROM public.documents)"
        )) or worker.scalar(sa.text(
            "SELECT to_regclass('public.alembic_version') IS NULL"
        )) is not True:
            raise RuntimeError("Lock rehearsal left schema or data changes")
    receipt["alembic_lock_contention_verified"] = True


def rehearse_json_embedding_fallback(fixture, marker, receipt):
    """Qualify real embedding service without external API calls or pgvector."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    from unittest.mock import patch
    from adapters.db.models.ai_knowledge_chunk import AIKnowledgeChunk
    from adapters.db.models.ai_knowledge_document import AIKnowledgeDocument
    from adapters.db.models.business import Business, BusinessType, BusinessField
    from app.services.ai import ai_embedding_service as service

    receipt["phase"] = "json_embedding_fallback"
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        try:
            _, refs = seed_direct_runtime_login(conn)
            other = conn.execute(sa.insert(Business.__table__).values(
                name="CI embedding other tenant",owner_id=refs["created_by_user_id"],
                business_type=BusinessType.COMPANY,business_field=BusinessField.SERVICE,
                default_currency_id=refs["currency_id"]
            ).returning(Business.__table__.c.id)).scalar_one()
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                def document(tenant, title, active=True):
                    doc = AIKnowledgeDocument(
                        business_id=tenant,user_id=refs["created_by_user_id"],
                        title=title,content=title,is_active=active)
                    db.add(doc)
                    db.flush()
                    return doc
                local = document(refs["business_id"],"CI local embedding")
                foreign = document(other,"CI foreign embedding")
                inactive = document(refs["business_id"],"CI inactive embedding",False)
                ids = (local.id,foreign.id,inactive.id)
                if service._pgvector_available(db):
                    raise RuntimeError("JSON fallback requires absent vector column")
                with patch.object(service,"get_ai_embedding_credentials",
                                  return_value=("synthetic-ci-no-network",None)), patch.object(
                    service,"embed_texts",side_effect=lambda texts,*args,**kwargs:
                        [[1.0,0.0] for _ in texts]
                ):
                    for doc in (local,foreign,inactive,local):
                        if service.index_document(db,doc)!=1:
                            raise RuntimeError("JSON embedding chunk count mismatch")
                    rows = db.query(AIKnowledgeChunk).all()
                    if len(rows)!=3 or {r.document_id for r in rows}!=set(ids) or any(
                        json.loads(r.embedding_json)!=[1.0,0.0] for r in rows
                    ):
                        raise RuntimeError("JSON fallback lost chunks during indexing")
                    # A malformed stored vector must not poison other search results.
                    db.add(AIKnowledgeChunk(document_id=ids[0],chunk_index=1,
                           content="CI malformed vector",embedding_json='["bad",0]'))
                    db.flush()
                    hits = service.semantic_search_chunks(db,refs["business_id"],"CI query")
                    if len(hits)!=1 or hits[0]["document_id"]!=ids[0] or (
                        hits[0]["search_mode"],hits[0]["score"])!=("semantic",1.0):
                        raise RuntimeError("JSON fallback scope or ranking mismatch")
                    hits = service.semantic_search_chunks(db,other,"CI query")
                    if len(hits)!=1 or hits[0]["document_id"]!=ids[1]:
                        raise RuntimeError("JSON fallback foreign tenant mismatch")
                    # Deliberately execute the optional search on the missing
                    # column/type; its savepoint must preserve prior writes.
                    if service._semantic_search_pgvector(db,refs["business_id"],[1.0,0.0],5):
                        raise RuntimeError("Unexpected pgvector result without extension")
                    if db.query(AIKnowledgeChunk).count()!=4 or db.scalar(sa.text("SELECT 1"))!=1:
                        raise RuntimeError("Optional pgvector error rolled back outer writes")
                    receipt["json_embedding_optional_error_savepoint_verified"] = True
                receipt["json_embedding_indexing_verified"] = True
                receipt["json_embedding_tenant_scope_verified"] = True
                receipt["json_embedding_invalid_vector_verified"] = True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        for model in (AIKnowledgeChunk,AIKnowledgeDocument,Business):
            if conn.scalar(sa.select(sa.func.count()).select_from(model.__table__))!=0:
                raise RuntimeError("JSON embedding rehearsal left fixture rows")
    receipt["json_embedding_rollback_verified"] = True
    receipt["json_embedding_fallback_verified"] = True


def rehearse_performance_objects(fixture, marker, receipt):
    import sqlalchemy as sa
    from pathlib import Path
    from hashlib import sha1
    directory = Path(__file__).resolve().parent / "migrations" / "versions"
    reviewed = directory / "20260622_000002_documents_performance_indexes.py"
    data = reviewed.read_bytes()
    if sha1(b"blob " + str(len(data)).encode("ascii") + b"\x00" + data).hexdigest() != "15757ea1ddb470c609f1bbeccfe372fa83631fa8":
        raise RuntimeError("Reviewed performance migration changed")
    # Literal mentions elsewhere are review candidates, not a complete history proof.
    mentions = []
    for file in sorted(directory.glob("*.py")):
        if file == reviewed:
            continue
        source = file.read_text(encoding="utf-8")
        hits = sorted(name for name in [*PERFORMANCE_INDEX_DDL, "pg_trgm"] if name in source)
        if hits:
            mentions.append({"file":file.name,"identifiers":hits})
    receipt["performance_migration_other_literal_mentions"] = mentions
    receipt["phase"] = "performance_overlay_preflight"

    def inventory(conn):
        indexes = set(conn.execute(sa.text(
            "SELECT indexname FROM pg_indexes WHERE schemaname='public'"
        )).scalars())
        extensions = set(conn.execute(sa.text("SELECT extname FROM pg_extension")).scalars())
        return indexes, extensions

    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        before_indexes, before_extensions = inventory(conn)
        receipt["optional_vector_available"] = conn.scalar(sa.text(
            "SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name='vector')"
        )) is True
        receipt["optional_vector_installed"] = "vector" in before_extensions
        receipt["optional_vector_column_present"] = conn.scalar(sa.text("""
            SELECT EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='ai_knowledge_chunks'
               AND column_name='embedding_vector')
        """)) is True
        if set(PERFORMANCE_INDEX_DDL) & before_indexes or "pg_trgm" in before_extensions:
            raise RuntimeError("Unexpected existing performance overlay")
        conn.rollback()
        transaction = conn.begin()
        try:
            check_fixture(conn, marker, require_empty=False)
            receipt["phase"] = "performance_overlay_extension"
            conn.exec_driver_sql("CREATE EXTENSION pg_trgm WITH SCHEMA public")
            receipt["phase"] = "performance_overlay_indexes"
            for name, ddl in PERFORMANCE_INDEX_DDL.items():
                receipt["performance_overlay_current_index"] = name
                conn.exec_driver_sql(ddl)
            receipt.pop("performance_overlay_current_index", None)
            receipt["phase"] = "performance_overlay_catalog"
            after_indexes, after_extensions = inventory(conn)
            if after_indexes != before_indexes | set(PERFORMANCE_INDEX_DDL) or after_extensions != before_extensions | {"pg_trgm"}:
                raise RuntimeError("Unexpected performance overlay inventory")
            rows = conn.execute(sa.text("""
                SELECT idx.relname AS name, t.relname AS table_name, am.amname AS method,
                       i.indisvalid AND i.indisready AND NOT i.indisunique AS valid,
                       i.indnatts=i.indnkeyatts AS no_include,
                       ARRAY(SELECT COALESCE(a.attname::text,'')
                             FROM unnest(i.indkey) WITH ORDINALITY k(attnum,ord)
                             LEFT JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.attnum
                             ORDER BY k.ord) AS columns,
                       ARRAY(SELECT (f.flag & 1)=1
                             FROM unnest(i.indoption) WITH ORDINALITY f(flag,ord)
                             ORDER BY f.ord) AS descending,
                       ARRAY(SELECT oc.opcname::text
                             FROM unnest(i.indclass) WITH ORDINALITY k(opcoid,ord)
                             JOIN pg_opclass oc ON oc.oid=k.opcoid ORDER BY k.ord) AS opclasses,
                       pg_get_expr(i.indpred,i.indrelid) AS predicate,
                       pg_get_expr(i.indexprs,i.indrelid) AS expression
                  FROM pg_index i JOIN pg_class idx ON idx.oid=i.indexrelid
                  JOIN pg_class t ON t.oid=i.indrelid
                  JOIN pg_namespace n ON n.oid=t.relnamespace
                  JOIN pg_am am ON am.oid=idx.relam
                 WHERE n.nspname='public' AND idx.relname::text = ANY(:names)
            """), {"names":list(PERFORMANCE_INDEX_DDL)}).mappings().all()
            def compact(value):
                return re.sub(r"[\s()]", "", value) if value is not None else None
            mismatches = []
            for row in rows:
                name = row["name"]
                table, method, columns, descending, predicate, opclass = PERFORMANCE_INDEX_CONTRACT[name]
                expression = compact(row["expression"])
                expected_expression = "extra_info::jsonb->>'person_id'::text::integer"
                if (row["table_name"] != table or row["method"] != method or not row["valid"]
                        or not row["no_include"] or row["columns"] != columns
                        or (descending is not None and row["descending"] != descending)
                        or compact(row["predicate"]) != predicate
                        or (opclass is not None and row["opclasses"] != [opclass])
                        or (name == "ix_documents_extra_info_person_id" and expression != expected_expression)
                        or (name != "ix_documents_extra_info_person_id" and expression is not None)):
                    mismatches.append(name)
            receipt["performance_overlay_index_mismatches"] = sorted(mismatches)
            receipt["performance_overlay_catalog_count"] = len(rows)
            if len(rows) != len(PERFORMANCE_INDEX_DDL) or mismatches:
                raise RuntimeError("Performance index catalog mismatch")
            if conn.scalar(sa.text("SELECT public.similarity('arc synthetic', 'arc synthetic')")) != 1:
                raise RuntimeError("pg_trgm functional check failed")
            receipt["performance_overlay_trgm_verified"] = True
            receipt["phase"] = "performance_overlay_data_contract"
            rehearse_performance_data_contract(conn, receipt)
        finally:
            if transaction.is_active:
                transaction.rollback()
        receipt["phase"] = "performance_overlay_rollback"
        check_fixture(conn, marker, require_empty=False)
        if inventory(conn) != (before_indexes, before_extensions):
            raise RuntimeError("Performance overlay rollback did not restore baseline")
        for table_name in ("users","businesses","currencies","fiscal_years","documents","persons"):
            # Fixed identifiers only, no row data in receipts.
            if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public."+table_name+")")):
                raise RuntimeError("Performance overlay rollback left synthetic rows")
    receipt["performance_overlay_data_rolled_back"] = True
    receipt["performance_overlay_rolled_back"] = True
    receipt["performance_overlay_verified"] = True


def index_diff_details(diffs):
    """Report safe catalog identifiers for index diffs, never SQL expressions."""
    def identifier(value):
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,255}", value):
            return value
        return "<unavailable>"

    details = []
    def walk(diff):
        if isinstance(diff, list):
            for item in diff:
                walk(item)
        elif isinstance(diff, tuple) and len(diff) == 2 and diff[0] in ("add_index", "remove_index"):
            index = diff[1]
            details.append({
                "kind": diff[0],
                "table": identifier(index.table.name),
                "index": identifier(index.name),
                "columns": [identifier(column.name) for column in index.columns],
                "unique": bool(index.unique),
                "expression_count": len(index.expressions),
            })
    walk(diffs)
    return sorted(details, key=lambda item: (item["table"], item["index"], item["kind"]))


# Existing historical pre-migration synthetic fixture, not customer data.
REFERENCE_SEED_BLOB = "6512521b5a11a6546de125f4e37df3dceb085f7c"
ACCOUNT_CODES = {"101", "104", "107", "108", "202", "205", "602", "704", "708", "20501"}


def reviewed_seed_body(data):
    """Accept only the reviewed Git blob and use the caller's transaction."""
    from hashlib import sha1
    blob = b"blob " + str(len(data)).encode("ascii") + b"\x00" + data
    if sha1(blob).hexdigest() != REFERENCE_SEED_BLOB:
        raise RuntimeError("Reference seed blob mismatch")
    sql = data.decode("utf-8")
    if sql.count("\nBEGIN;\n") != 1 or not sql.endswith("COMMIT;\n"):
        raise RuntimeError("Unexpected seed transaction boundaries")
    return sql.replace("\nBEGIN;\n", "\n", 1).removesuffix("COMMIT;\n")


def check_reference_rows(conn, tables):
    import sqlalchemy as sa
    currencies = conn.execute(sa.text("""
        SELECT id, name, title, symbol, code, decimal_places,
               round_monetary_amounts, created_at, updated_at
          FROM public.currencies ORDER BY id
    """)).all()
    accounts = conn.execute(sa.text("""
        SELECT a.id, a.code, a.name, a.business_id, a.account_type,
               a.parent_id, p.code AS parent_code, a.created_at, a.updated_at
          FROM public.accounts a
          LEFT JOIN public.accounts p ON p.id = a.parent_id
         ORDER BY a.code, a.id
    """)).all()
    if len(currencies) != 1 or tuple(currencies[0][1:7]) != (
        "CI Iranian rial", "Iranian rial", "IRR", "IRR", 0, True
    ):
        raise RuntimeError("Synthetic IRR reference contract mismatch")
    if len(accounts) != len(ACCOUNT_CODES) or {a.code for a in accounts} != ACCOUNT_CODES:
        raise RuntimeError("Synthetic global account code contract mismatch")
    for a in accounts:
        if a.business_id is not None or a.account_type != "0" or not a.name.startswith("CI "):
            raise RuntimeError("Non-synthetic or business-specific account")
        if a.code == "20501":
            if a.parent_code != "205" or a.parent_id is None:
                raise RuntimeError("Synthetic account parent mismatch")
        elif a.parent_id is not None or a.parent_code is not None:
            raise RuntimeError("Unexpected account parent")
    for name, table in sorted(tables.items()):
        if name not in ("accounts", "currencies"):
            if conn.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
                raise RuntimeError("Unexpected populated model table")
    if conn.scalar(sa.text("SELECT to_regclass('public.alembic_version') IS NULL")) is not True:
        raise RuntimeError("Unexpected migration stamp")
    return (currencies, accounts)


# Exact leaf definitions from five reviewed migrations; the ten existing
# synthetic parent rows are NOT the authoritative historical chart.
ACCOUNT_REFERENCE_LEAVES = (
    ("13101","بدهکاران تجاری","104","accounting_document"),
    ("21101","بستانکاران تجاری","202","accounting_document"),
    ("12101","موجودی کالا","101","accounting_document"),
    ("50101","مالیات بر درآمد","708","accounting_document"),
    ("20505","تسهیلات دریافتی ـ اصل","20501","0"),
    ("20506","ذخیره بهره تسهیلات دریافتی پرداختنی","20501","0"),
    ("20507","وجه التزام (جرایم) تسهیلات دریافتی پرداختنی","20501","0"),
    ("10107","کالای خریداری‌شده در انتظار رسید انبار","101","accounting_document"),
    ("10701","زمین","107",None),
    ("10702","ساختمان","107",None),
    ("10703","وسایل نقلیه","107",None),
    ("10704","اثاثیه","107",None),
    ("10802","استهلاک انباشته ساختمان","108",None),
    ("10803","استهلاک انباشته وسایل نقلیه","108",None),
    ("10804","استهلاک انباشته اثاثیه","108",None),
    ("70409","هزینه استهلاک ساختمان","704",None),
    ("70410","هزینه استهلاک وسایل نقلیه","704",None),
    ("70411","هزینه استهلاک اثاثیه","704",None),
    ("60206","سود واگذاری دارایی ثابت","602",None),
    ("70804","زیان واگذاری دارایی ثابت","708",None),
    ("70404","تعمیر و نگهداری","704",None),
)


def apply_account_reference_overlay(conn, marker):
    """Fixture-only leaf overlay; refuse missing, ambiguous or conflicting rows."""
    import sqlalchemy as sa
    check_fixture(conn,marker,require_empty=False)
    if not conn.in_transaction():
        raise RuntimeError("Transactional fixture required")
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("LOCK TABLE public.accounts IN SHARE ROW EXCLUSIVE MODE")

    def find(code):
        rows = conn.execute(sa.text("""
            SELECT id,name,account_type,parent_id FROM public.accounts
             WHERE business_id IS NULL AND code=:code
        """), {"code":code}).all()
        if len(rows)>1:
            raise RuntimeError("Ambiguous global account code")
        return rows[0] if rows else None

    pending = []
    for code,name,parent_code,account_type in ACCOUNT_REFERENCE_LEAVES:
        parent = find(parent_code)
        if parent is None:
            raise RuntimeError("Required global parent account missing")
        expected = (name,account_type if account_type is not None else parent[2],parent[0])
        existing = find(code)
        if existing is None:
            pending.append((code,*expected))
        elif tuple(existing[1:])!=expected:
            raise RuntimeError("Existing global account conflicts with reviewed leaf")

    for code,name,account_type,parent_id in pending:
        conn.execute(sa.text("""
            INSERT INTO public.accounts
                (code,name,account_type,parent_id,business_id,created_at,updated_at)
            VALUES (:code,:name,:type,:parent,NULL,NOW(),NOW())
        """), {"code":code,"name":name,"type":account_type,"parent":parent_id})
    return len(pending)


def rehearse_account_reference_overlay(fixture, marker, tables, receipt):
    """Rehearse 21 migration-derived leaves above the synthetic parent subset."""
    import sqlalchemy as sa
    receipt["phase"] = "account_reference_overlay"
    with fixture.connect() as conn:
        check_fixture(conn,marker,require_empty=False)
        before = check_reference_rows(conn,tables)
        try:
            def snapshot():
                return conn.execute(sa.text("""
                    SELECT id,code,name,account_type,parent_id,business_id,created_at,updated_at
                      FROM public.accounts ORDER BY id
                """)).all()

            def reject(sql, expected):
                with conn.begin_nested() as drift:
                    try:
                        conn.exec_driver_sql(sql)
                        prior = snapshot()
                        try:
                            with conn.begin_nested():
                                apply_account_reference_overlay(conn,marker)
                        except RuntimeError as exc:
                            if str(exc)!=expected:
                                raise
                        else:
                            raise RuntimeError("Unsafe accounting overlay accepted")
                        if snapshot()!=prior:
                            raise RuntimeError("Refused overlay changed existing accounts")
                    finally:
                        if drift.is_active:
                            drift.rollback()

            reject("UPDATE public.accounts SET code='CI-missing-parent' WHERE code='101'",
                   "Required global parent account missing")
            reject("UPDATE public.accounts SET code='104' WHERE code='205'",
                   "Ambiguous global account code")
            if apply_account_reference_overlay(conn,marker)!=21:
                raise RuntimeError("Unexpected account reference insert count")
            first = snapshot()
            if len(first)!=31 or apply_account_reference_overlay(conn,marker)!=0 or snapshot()!=first:
                raise RuntimeError("Account reference overlay not idempotent")
            for code,name,parent_code,account_type in ACCOUNT_REFERENCE_LEAVES:
                rows = conn.execute(sa.text("""
                    SELECT a.name,a.account_type,p.code,p.account_type,
                           a.business_id IS NULL AND p.business_id IS NULL
                      FROM public.accounts a JOIN public.accounts p ON p.id=a.parent_id
                     WHERE a.code=:code AND a.business_id IS NULL
                """), {"code":code}).all()
                if len(rows)!=1:
                    raise RuntimeError("Account leaf relationship missing")
                row=rows[0]
                if tuple(row[:3])!=(name,account_type if account_type is not None else row[3],parent_code) or row[4] is not True:
                    raise RuntimeError("Account leaf contract mismatch")
            reject("UPDATE public.accounts SET name='CI conflicting name' WHERE code='13101'",
                   "Existing global account conflicts with reviewed leaf")
            reject("UPDATE public.accounts SET parent_id=NULL WHERE code='20505'",
                   "Existing global account conflicts with reviewed leaf")
            if snapshot()!=first:
                raise RuntimeError("Account drift test failed to restore rows")
            receipt["account_reference_overlay_leaf_count"] = 21
            receipt["account_reference_overlay_parent_count"] = len({r[2] for r in ACCOUNT_REFERENCE_LEAVES})
            receipt["account_reference_overlay_refusals_verified"] = 4
            receipt["account_reference_overlay_idempotent"] = True
            receipt["account_reference_overlay_relationships_verified"] = True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before:
            raise RuntimeError("Account overlay rollback changed base reference rows")
    receipt["account_reference_overlay_rollback_verified"] = True
    receipt["account_reference_overlay_verified"] = True
    receipt["account_reference_full_chart_verified"] = False


def notification_reference_rows():
    """Load pinned seed definitions, not historical upgrade functions."""
    from pathlib import Path
    from hashlib import sha1
    from runpy import run_path
    root = Path(__file__).resolve().parent
    sources = {
        "adapters/db/seed_data/notification_event_types_seed.py":"83f0723c77f9334905d9256da0d6c6691138c24c",
        "migrations/versions/20260411_000002_seed_notification_templates_all_channels.py":"2bc029af58ae52570f348ec65d605f4fc3b7a200",
        "migrations/versions/20260731_000001_crm_sales_automation_upgrade.py":"edfa237b08e149c642c6a4bd704f616c70108ab5",
    }
    for path, expected in sources.items():
        data = (root / path).read_bytes()
        if sha1(b"blob "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()!=expected:
            raise RuntimeError("Reviewed notification source changed")
    from adapters.db.seed_data.notification_event_types_seed import NOTIFICATION_EVENT_TYPES_ROWS
    events = [dict(row) for row in NOTIFICATION_EVENT_TYPES_ROWS]
    # Explicit CRM subset from the pinned 20260731 migration. Do not run
    # its schema DDL or its catch-all exception handler.
    crm = (
        ("crm.follow_up_due","یادآوری پیگیری CRM","زمان پیگیری سرنخ یا فرصت فروش فرا رسیده است."),
        ("crm.task_overdue","وظیفه CRM سررسید گذشته","یک وظیفه CRM از موعد گذشته و هنوز انجام نشده است."),
        ("crm.lead_sla_breach","نقض SLA سرنخ","مهلت اولین تماس با سرنخ نقض شده است."),
        ("crm.deal_stale","فرصت فروش راکد","فرصت فروش مدت طولانی در یک مرحله باقی مانده است."),
    )
    variables = [
        {"key":"entity_type","type":"string","description":"نوع موجودیت (lead|deal|task)"},
        {"key":"entity_id","type":"number","description":"شناسه موجودیت"},
        {"key":"title","type":"string","description":"عنوان"},
        {"key":"message","type":"string","description":"متن پیام"},
        {"key":"business_id","type":"number","description":"شناسه کسب‌وکار"},
    ]
    for code,name,description in crm:
        events.append(dict(code=code,name=name,description=description,category="crm",
            available_variables=variables,default_sms_template="{{ message }}",
            default_email_template="{{ message }}",default_email_subject="{{ title }}",
            is_active=True,requires_approval=False))
    # Evaluate only pinned pure template helper functions; never call upgrade.
    namespace = run_path(str(root / "migrations/versions/20260411_000002_seed_notification_templates_all_channels.py"))
    templates = [dict(row,is_active=True) for row in namespace["_auth_otp_templates"]()]
    for code in namespace["EVENT_KEYS_DEFAULT_LOCALE"]:
        per_channel = namespace["_templates_for_event"](code)
        for channel in namespace["CHANNELS"]:
            templates.append(dict(event_key=code,channel=channel,locale=None,
                **per_channel[channel],is_active=True))
    for code,name,_ in crm:
        templates.append(dict(event_key=code,channel="inapp",locale="fa",
            subject=name,body="{{ message }}",is_active=True))
    if len(events)!=36 or len({r["code"] for r in events})!=36:
        raise RuntimeError("Notification event inventory mismatch")
    keys = {(r["event_key"],r["channel"],r["locale"]) for r in templates}
    if len(templates)!=74 or len(keys)!=74:
        raise RuntimeError("Notification template inventory mismatch")
    return events,templates


def apply_notification_reference_overlay(conn, marker, events, templates):
    """Guarded research-only insert; NULL locale is compared explicitly."""
    import sqlalchemy as sa
    from adapters.db.models.business_notification import NotificationEventType
    from adapters.db.models.notification_config import NotificationTemplate
    check_fixture(conn,marker,require_empty=False)
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("LOCK TABLE public.notification_event_types, public.notification_templates IN SHARE ROW EXCLUSIVE MODE")
    pending = []
    for model,rows,keys in (
        (NotificationEventType,events,("code",)),
        (NotificationTemplate,templates,("event_key","channel","locale")),
    ):
        table = model.__table__
        for row in rows:
            matches = conn.execute(sa.select(table).where(*[
                table.c[k].is_not_distinct_from(row[k]) for k in keys
            ])).mappings().all()
            if len(matches)>1:
                raise RuntimeError("Ambiguous notification reference key")
            if not matches:
                pending.append((table,row))
            elif any(matches[0][k]!=v for k,v in row.items()):
                raise RuntimeError("Existing notification reference conflicts")
    for table,row in pending:
        conn.execute(sa.insert(table).values(**row))
    return len(pending)


def rehearse_notification_reference_overlay(fixture, marker, tables, receipt):
    """Validate the seed values and natural keys without delivering messages."""
    import sqlalchemy as sa
    from collections import Counter
    from adapters.db.models.business_notification import NotificationEventType
    from adapters.db.models.notification_config import NotificationTemplate
    events,templates = notification_reference_rows()
    receipt["phase"] = "notification_reference_overlay"
    with fixture.connect() as conn:
        check_fixture(conn,marker,require_empty=False)
        before = check_reference_rows(conn,tables)
        def snapshot():
            return [conn.execute(sa.select(m.__table__).order_by(m.__table__.c.id)).all()
                    for m in (NotificationEventType,NotificationTemplate)]
        try:
            if apply_notification_reference_overlay(conn,marker,events,templates)!=110:
                raise RuntimeError("Notification overlay count mismatch")
            first = snapshot()
            if [len(rows) for rows in first]!=[36,74]:
                raise RuntimeError("Notification overlay catalog mismatch")
            if apply_notification_reference_overlay(conn,marker,events,templates)!=0 or snapshot()!=first:
                raise RuntimeError("Notification overlay not idempotent")
            if conn.scalar(sa.select(sa.func.count()).select_from(NotificationEventType.__table__)
                           .where(NotificationEventType.requires_approval.is_(False)))!=15:
                raise RuntimeError("Notification approval policy mismatch")

            def reject(sql, expected):
                with conn.begin_nested() as drift:
                    try:
                        conn.exec_driver_sql(sql)
                        prior = snapshot()
                        try:
                            with conn.begin_nested():
                                apply_notification_reference_overlay(conn,marker,events,templates)
                        except RuntimeError as exc:
                            if str(exc)!=expected:
                                raise
                        else:
                            raise RuntimeError("Unsafe notification overlay accepted")
                        if snapshot()!=prior:
                            raise RuntimeError("Refused notification overlay changed rows")
                    finally:
                        if drift.is_active:
                            drift.rollback()

            reject("UPDATE public.notification_event_types SET requires_approval=false WHERE code='invoice.created'",
                   "Existing notification reference conflicts")
            reject("UPDATE public.notification_templates SET body='CI conflicting template' WHERE event_key='auth.otp_login' AND channel='sms'",
                   "Existing notification reference conflicts")
            reject("""INSERT INTO public.notification_templates
                (event_key,channel,locale,subject,body,is_active,created_at,updated_at)
                SELECT event_key,channel,locale,subject,body,is_active,created_at,updated_at
                FROM public.notification_templates
                WHERE event_key='system.test' AND channel='sms' AND locale IS NULL""",
                   "Ambiguous notification reference key")
            if snapshot()!=first:
                raise RuntimeError("Notification drift tests did not restore rows")
            receipt["notification_reference_event_count"] = len(events)
            receipt["notification_reference_template_count"] = len(templates)
            receipt["notification_reference_channel_counts"] = dict(Counter(r["channel"] for r in templates))
            receipt["notification_reference_approval_required_count"] = sum(r["requires_approval"] for r in events)
            receipt["notification_reference_refusals_verified"] = 3
            receipt["notification_reference_idempotency_verified"] = True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before:
            raise RuntimeError("Notification overlay rollback changed base reference rows")
    receipt["notification_reference_rollback_verified"] = True
    receipt["notification_reference_overlay_verified"] = True
    receipt["notification_reference_historical_policy_equivalence_verified"] = False


def ai_reference_rows():
    """Pinned global prompts and disabled evaluation schedule; no credentials."""
    from pathlib import Path
    from hashlib import sha1
    root = Path(__file__).resolve().parent
    sources = {
        "adapters/db/seed_data/ai_default_prompts.py":"74db7e25f4d1b9d9761c49f362ca7940158cf8f0",
        "app/services/ai/ai_accounting_domain_prompt.py":"5544d53d5b18130d7fad7ce8279708841575b788",
        "app/services/ai/ai_query_filter_prompt.py":"5f135e40246f6f451743a23ac292b9911e13f62c",
        "app/services/ai/ai_role_security_prompt.py":"2a2dfee6e69cd1312cc154337324a1cf3ed63d46",
        "app/services/ai/ai_tool_routing_prompt.py":"ef51a37efb74d46287178eba7a1d1bee2cc41839",
        "app/services/ai/ai_visualization_prompt.py":"0f988a748d3fbae7b9be443e3f161b40f8e7d1da",
        "app/services/ai/ai_workflow_prompt.py":"457ad8bc4eb2d28e873826ea9ba7511a3c73d7ef",
        "migrations/versions/20260714_000001_ai_prompts_language_policy.py":"bf703368f3567139edc4ac5daa2e21e2790ec0ff",
        "migrations/versions/20260819_000001_ai_memory_identity_prompt.py":"74e1c2c6322c331db1525b968cb484896753acd1",
        "migrations/versions/20260627_000001_ai_phase7_schedule.py":"901b7afeb95648517c3c89e467b27ac038d8fbd3",
    }
    for path,expected in sources.items():
        data = (root/path).read_bytes()
        if sha1(b"blob "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()!=expected:
            raise RuntimeError("Reviewed AI reference source changed")
    from adapters.db.seed_data.ai_default_prompts import AI_DEFAULT_PROMPT_ROWS, SCHEDULED_TASK_PROMPT_KEYS
    from collections import Counter
    prompts = [dict(row,user_id=None,is_default=True,is_active=True)
               for row in AI_DEFAULT_PROMPT_ROWS]
    keys = {row["prompt_key"] for row in prompts}
    if len(prompts)!=46 or len(keys)!=46 or not set(SCHEDULED_TASK_PROMPT_KEYS.values())<=keys:
        raise RuntimeError("AI prompt inventory mismatch")
    if Counter(row["role"] for row in prompts)!={"user":39,"operator":4,"admin":3}:
        raise RuntimeError("AI prompt role inventory mismatch")
    if any(not row["content"].strip() for row in prompts):
        raise RuntimeError("Empty AI prompt definition")
    schedule = dict(id=1,enabled=False,cron_expression="0 3 * * *",
        timezone="Asia/Tehran",business_id=None,min_pass_rate=70,
        last_run_id=None,last_run_at=None,last_pass_rate=None)
    return prompts,schedule


def apply_ai_reference_overlay(conn, marker, prompts, schedule):
    """Fixture-only, non-overwriting global reference inserts."""
    import sqlalchemy as sa
    from adapters.db.models.ai_prompt import AIPrompt
    from adapters.db.models.ai_eval_schedule import AIEvalSchedule
    check_fixture(conn,marker,require_empty=False)
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("LOCK TABLE public.ai_prompts, public.ai_eval_schedule IN SHARE ROW EXCLUSIVE MODE")
    pending = []
    for model,rows,key in ((AIPrompt,prompts,"prompt_key"),(AIEvalSchedule,[schedule],"id")):
        table = model.__table__
        for row in rows:
            matches = conn.execute(sa.select(table).where(table.c[key]==row[key])).mappings().all()
            if len(matches)>1:
                raise RuntimeError("Ambiguous AI reference key")
            if not matches:
                pending.append((table,row))
            elif any(matches[0][k]!=v for k,v in row.items()):
                raise RuntimeError("Existing AI reference conflicts")
    for table,row in pending:
        conn.execute(sa.insert(table).values(**row))
    return len(pending)


def rehearse_ai_reference_overlay(fixture, marker, tables, receipt):
    """Verify prompt scope and disabled schedule without invoking AI or jobs."""
    import sqlalchemy as sa
    from collections import Counter
    from adapters.db.models.ai_prompt import AIPrompt
    from adapters.db.models.ai_eval_schedule import AIEvalSchedule
    from adapters.db.models.user import User
    prompts,schedule = ai_reference_rows()
    receipt["phase"] = "ai_reference_overlay"
    with fixture.connect() as conn:
        check_fixture(conn,marker,require_empty=False)
        before = check_reference_rows(conn,tables)
        def snapshot():
            return [conn.execute(sa.select(m.__table__).order_by(m.__table__.c.id)).all()
                    for m in (AIPrompt,AIEvalSchedule)]
        try:
            if apply_ai_reference_overlay(conn,marker,prompts,schedule)!=47:
                raise RuntimeError("AI reference insert count mismatch")
            first = snapshot()
            if [len(rows) for rows in first]!=[46,1]:
                raise RuntimeError("AI reference catalog mismatch")
            if apply_ai_reference_overlay(conn,marker,prompts,schedule)!=0 or snapshot()!=first:
                raise RuntimeError("AI reference overlay not idempotent")

            def reject(change):
                with conn.begin_nested() as drift:
                    try:
                        change()
                        prior=snapshot()
                        try:
                            with conn.begin_nested():
                                apply_ai_reference_overlay(conn,marker,prompts,schedule)
                        except RuntimeError as exc:
                            if str(exc)!="Existing AI reference conflicts":
                                raise
                        else:
                            raise RuntimeError("Unsafe AI reference overlay accepted")
                        if snapshot()!=prior:
                            raise RuntimeError("Refused AI overlay changed rows")
                    finally:
                        if drift.is_active:
                            drift.rollback()

            reject(lambda:conn.exec_driver_sql("UPDATE public.ai_prompts SET content='CI modified' WHERE prompt_key='chat.user.base'"))
            reject(lambda:conn.exec_driver_sql("UPDATE public.ai_eval_schedule SET enabled=true WHERE id=1"))

            def user_owned_prompt():
                user_id=conn.execute(sa.insert(User.__table__).values(
                    first_name="CI",email="arc-ai-reference@example.invalid",
                    password_hash="not-a-login-hash",referral_code="arc-ai-reference"
                ).returning(User.__table__.c.id)).scalar_one()
                conn.execute(sa.update(AIPrompt.__table__).where(
                    AIPrompt.__table__.c.prompt_key=="chat.user.base"
                ).values(user_id=user_id,is_default=False))
            reject(user_owned_prompt)
            if snapshot()!=first:
                raise RuntimeError("AI reference drift tests did not restore rows")
            for table_name in ("ai_provider_credentials","ai_configs","ai_eval_runs"):
                if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public."+table_name+")")):
                    raise RuntimeError("Unexpected AI credential, config or run rows")
            receipt["ai_reference_prompt_count"] = len(prompts)
            receipt["ai_reference_role_counts"] = dict(Counter(row["role"] for row in prompts))
            receipt["ai_reference_schedule_disabled_verified"] = True
            receipt["ai_reference_refusals_verified"] = 3
            receipt["ai_reference_no_credentials_or_runs_verified"] = True
            receipt["ai_reference_idempotency_verified"] = True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before:
            raise RuntimeError("AI reference overlay rollback changed base rows")
    receipt["ai_reference_rollback_verified"] = True
    receipt["ai_reference_overlay_verified"] = True
    receipt["ai_reference_complete"] = False


def ai_catalog_reference_rows():
    """Pinned official skill definitions and project presets, not live offers."""
    from pathlib import Path
    from hashlib import sha1
    root=Path(__file__).resolve().parent
    sources={
        "adapters/db/seed_data/ai_official_skills_seed.py":"729dd1f938d3a276233a69dfa6f2b428883d2349",
        "app/services/ai/ai_model_seed_service.py":"3ef9dfb01bdd24a38613610fc72c46a636a35539",
        "migrations/versions/20260702_000003_ai_skills_phase4.py":"213f08e19a8190566b3ba50e083597d208b66890",
        "migrations/versions/20260629_000001_ai_provider_credentials.py":"f312d93586f97a4ef8349171b130e54d984c498d",
    }
    for path,expected in sources.items():
        data=(root/path).read_bytes()
        if sha1(b"blob "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()!=expected:
            raise RuntimeError("Reviewed AI catalog source changed")
    from adapters.db.seed_data.ai_official_skills_seed import OFFICIAL_ERP_SKILLS
    from app.services.ai.ai_model_seed_service import _PROVIDER_PRESETS
    skills=[]
    for row in OFFICIAL_ERP_SKILLS:
        skills.append(dict(skill_slug=row["skill_slug"],title=row["title"],
            description=row["description"],skill_body=row["skill_body"],
            allowed_tool_names=row.get("allowed_tool_names") or [],
            tags=row.get("tags") or [],source_type="hesabix_native",
            visibility="published",version_label="1.0.0",is_official=True,
            has_scripts=False,bundle_files=None,anthropic_skill_id=None,
            publisher_user_id=None,publisher_business_id=None,owner_business_id=None,
            price_amount=None,currency_id=None,install_count=0,source_repo_url=None))
    models=[]
    for provider,presets in _PROVIDER_PRESETS.items():
        for row in presets:
            # Conservative bootstrap candidate: catalogue metadata only.
            # Unlike the historical service, do not activate unverified presets.
            models.append(dict(code=row["code"],display_name=row["display_name"],
                model_id=row["model_id"],provider=provider,tier=row.get("tier"),
                sort_order=row.get("sort_order",0),supports_tools=row.get("supports_tools",True),
                max_tokens_default=4000,supports_reasoning=False,reasoning_effort=None,
                description=None,is_active=False,reference_input_cost_per_1k=None,
                reference_output_cost_per_1k=None))
    if len(skills)!=7 or len({r["skill_slug"] for r in skills})!=7:
        raise RuntimeError("Official skill reference inventory mismatch")
    if any(not r["skill_body"].strip() or not r["allowed_tool_names"]
           or len(set(r["allowed_tool_names"]))!=len(r["allowed_tool_names"]) for r in skills):
        raise RuntimeError("Invalid official skill reference definition")
    if len(models)!=6 or len({r["code"] for r in models})!=6:
        raise RuntimeError("AI preset inventory mismatch")
    return skills,models


def apply_ai_catalog_reference_overlay(conn,marker,skills,models):
    import sqlalchemy as sa
    from adapters.db.models.ai_skill import AISkillPackage
    from adapters.db.models.ai_model import AIModel
    check_fixture(conn,marker,require_empty=False)
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("LOCK TABLE public.ai_skill_packages, public.ai_models IN SHARE ROW EXCLUSIVE MODE")
    pending=[]
    for model,rows,key in ((AISkillPackage,skills,"skill_slug"),(AIModel,models,"code")):
        table=model.__table__
        for row in rows:
            predicate=table.c[key]==row[key]
            if model is AISkillPackage:
                predicate=sa.and_(predicate,table.c.is_official.is_(True))
            matches=conn.execute(sa.select(table).where(predicate)).mappings().all()
            if len(matches)>1:
                raise RuntimeError("Ambiguous official AI catalog key")
            if not matches:
                pending.append((table,row))
            elif (any(matches[0][k]!=v for k,v in row.items()) or
                  (model is AISkillPackage and matches[0]["published_at"] is None)):
                raise RuntimeError("Existing AI catalog reference conflicts")
    for table,row in pending:
        values=dict(row)
        if table is AISkillPackage.__table__:
            values["published_at"]=sa.func.now()
        conn.execute(sa.insert(table).values(**values))
    return len(pending)


def rehearse_ai_catalog_reference_overlay(fixture,marker,tables,receipt):
    import sqlalchemy as sa
    from collections import Counter
    from adapters.db.models.ai_skill import AISkillPackage
    from adapters.db.models.ai_model import AIModel
    skills,models=ai_catalog_reference_rows()
    receipt["phase"]="ai_catalog_reference_overlay"
    with fixture.connect() as conn:
        check_fixture(conn,marker,require_empty=False)
        before=check_reference_rows(conn,tables)
        def snapshot():
            return [conn.execute(sa.select(m.__table__).order_by(m.__table__.c.id)).all()
                    for m in (AISkillPackage,AIModel)]
        try:
            # An unofficial package sharing an official slug is not a seed row.
            table=AISkillPackage.__table__
            private_id=conn.execute(sa.insert(table).values(
                skill_slug=skills[0]["skill_slug"],title="CI unofficial",
                description="CI only",skill_body="CI only",is_official=False,
                visibility="draft").returning(table.c.id)).scalar_one()
            private_before=conn.execute(sa.select(table).where(table.c.id==private_id)).one()
            if apply_ai_catalog_reference_overlay(conn,marker,skills,models)!=13:
                raise RuntimeError("AI catalog insert count mismatch")
            first=snapshot()
            if [len(rows) for rows in first]!=[8,6]:
                raise RuntimeError("AI catalog row count mismatch")
            if apply_ai_catalog_reference_overlay(conn,marker,skills,models)!=0 or snapshot()!=first:
                raise RuntimeError("AI catalog overlay not idempotent")
            if conn.execute(sa.select(table).where(table.c.id==private_id)).one()!=private_before:
                raise RuntimeError("Unofficial package changed")
            if conn.scalar(sa.select(sa.func.count()).select_from(AIModel.__table__)
                           .where(AIModel.is_active.is_(True)))!=0:
                raise RuntimeError("Unverified model activated")
            def reject(sql,expected):
                with conn.begin_nested() as drift:
                    try:
                        conn.exec_driver_sql(sql)
                        prior=snapshot()
                        try:
                            with conn.begin_nested():
                                apply_ai_catalog_reference_overlay(conn,marker,skills,models)
                        except RuntimeError as exc:
                            if str(exc)!=expected:
                                raise
                        else:
                            raise RuntimeError("Unsafe AI catalog overlay accepted")
                        if snapshot()!=prior:
                            raise RuntimeError("Refused AI catalog overlay changed rows")
                    finally:
                        if drift.is_active:
                            drift.rollback()
            reject("UPDATE public.ai_skill_packages SET has_scripts=true WHERE is_official AND skill_slug='fiscal-year-close'",
                   "Existing AI catalog reference conflicts")
            reject("UPDATE public.ai_models SET is_active=true WHERE code='gpt-4o-mini'",
                   "Existing AI catalog reference conflicts")
            reject("""INSERT INTO public.ai_skill_packages
                (skill_slug,title,description,skill_body,source_type,visibility,
                 version_label,is_official,has_scripts,install_count,created_at,updated_at)
                SELECT skill_slug,title,description,skill_body,source_type,visibility,
                       version_label,is_official,has_scripts,install_count,created_at,updated_at
                  FROM public.ai_skill_packages WHERE is_official AND skill_slug='fiscal-year-close'""",
                   "Ambiguous official AI catalog key")
            if snapshot()!=first:
                raise RuntimeError("AI catalog drift rollback mismatch")
            for name in ("ai_provider_credentials","ai_configs","ai_skill_purchases"):
                if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public."+name+")")):
                    raise RuntimeError("AI catalog unexpectedly created operational rows")
            receipt["ai_catalog_reference_skills"]=len(skills)
            receipt["ai_catalog_reference_presets"]=len(models)
            receipt["ai_catalog_reference_provider_counts"]=dict(Counter(r["provider"] for r in models))
            receipt["ai_catalog_reference_unofficial_preserved"]=True
            receipt["ai_catalog_reference_models_inactive"]=True
            receipt["ai_catalog_reference_refusals_verified"]=3
            receipt["ai_catalog_reference_idempotency_verified"]=True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before:
            raise RuntimeError("AI catalog overlay rollback changed base rows")
    receipt["ai_catalog_reference_rollback_verified"]=True
    receipt["ai_catalog_reference_overlay_verified"]=True
    receipt["ai_catalog_provider_availability_verified"]=False
    receipt["ai_catalog_skill_runtime_qualified"]=False


def support_marketplace_reference_rows():
    """Pinned project definitions; commercial prices are not release-approved."""
    from pathlib import Path
    from hashlib import sha1
    root=Path(__file__).resolve().parent
    sources={
        "migrations/versions/20260705_000002_support_phase3_sla_realtime.py":"3e760d450cb383383710da1bc7d0bcbe421fef4d",
        "migrations/versions/20260721_000001_support_billing.py":"87fe30b8e9d4c4161519010ec591c012510d41fb",
        "migrations/versions/20261023_000004_advanced_addons.py":"77c04fa397ee890b1d474cc09529b577dce48e79",
        "adapters/db/seed_data/marketplace_plugins_seed.py":"2c79fba138468536cfb51fcb31c299ee9abf8bc4",
        "app/services/advanced_plugin_catalog.py":"56ff6fde1df0ef295e3c21e44f669e83858b4491",
    }
    for path,expected in sources.items():
        data=(root/path).read_bytes()
        if sha1(b"blob "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()!=expected:
            raise RuntimeError("Reviewed commercial reference source changed")
    from adapters.db.seed_data.marketplace_plugins_seed import _DEFAULT_PLUGINS
    from app.services.advanced_plugin_catalog import MODULES
    plugins=list(_DEFAULT_PLUGINS)
    if len(plugins)!=23 or len({p.code for p in plugins})!=23:
        raise RuntimeError("Marketplace plugin inventory mismatch")
    if sum(len(p.plans) for p in plugins)!=41 or any(
        p.plans or p.trial_allowed for p in plugins if p.code in MODULES
    ):
        raise RuntimeError("Marketplace specialist tariff contract mismatch")
    return plugins


def apply_support_marketplace_overlay(conn,marker,plugins):
    """Non-overwriting fixture-only seed; no sync, license grants or checkout."""
    import sqlalchemy as sa
    from adapters.db.models.support import Priority,SlaPolicy,SupportPlan
    from adapters.db.models.marketplace import MarketplacePlugin,MarketplacePluginPlan
    check_fixture(conn,marker,require_empty=False)
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("""LOCK TABLE public.currencies, public.support_priorities,
        public.support_sla_policies, public.support_plans, public.marketplace_plugins,
        public.marketplace_plugin_plans IN SHARE ROW EXCLUSIVE MODE""")
    currency=conn.execute(sa.text("SELECT id,decimal_places FROM public.currencies WHERE code='IRR'")).all()
    if len(currency)!=1 or currency[0][1]!=0:
        raise RuntimeError("Exact IRR currency required")
    currency_id=currency[0][0]
    priorities=conn.execute(sa.select(Priority.__table__).order_by(Priority.order,Priority.id)).mappings().all()
    # The migration derives SLA from existing priorities, not a canonical list.
    if not priorities or len({p["order"] for p in priorities})!=len(priorities):
        raise RuntimeError("Unambiguous support priority order required")

    def ensure(table,row,keys):
        matches=conn.execute(sa.select(table).where(*[
            table.c[k].is_not_distinct_from(row[k]) for k in keys
        ])).mappings().all()
        if len(matches)>1:
            raise RuntimeError("Ambiguous commercial reference key")
        if matches:
            if any(matches[0][k]!=v for k,v in row.items()):
                raise RuntimeError("Existing commercial reference conflicts")
            return matches[0]["id"],0
        return conn.execute(sa.insert(table).values(**row).returning(table.c.id)).scalar_one(),1

    counts={"sla":0,"support_plans":0,"plugins":0,"plugin_plans":0}
    sla_defaults=((15,240),(60,480),(240,1440),(480,4320))
    for i,p in enumerate(priorities):
        fr,res=sla_defaults[min(i,3)]
        _,n=ensure(SlaPolicy.__table__,dict(name="SLA — "+p["name"],
            priority_id=p["id"],first_response_minutes=fr,resolution_minutes=res,is_active=True),
            ("priority_id",))
        counts["sla"]+=n
    for name,code,months,order in (
        ("پشتیبانی ۱ ماهه","support_1m",1,10),
        ("پشتیبانی ۳ ماهه","support_3m",3,20),
        ("پشتیبانی ۶ ماهه","support_6m",6,30),
        ("پشتیبانی ۱۲ ماهه","support_12m",12,40),
    ):
        _,n=ensure(SupportPlan.__table__,dict(name=name,code=code,period_months=months,
            price=0,currency_id=currency_id,is_free=False,is_active=False,sort_order=order,
            description=f"اشتراک پشتیبانی به مدت {months} ماه",priority_weight=0,
            includes_priority_support=False,trial_days=0,features_json=None,
            max_open_tickets=None,sla_policy_id=None),("code",))
        counts["support_plans"]+=n
    for p in plugins:
        # Preserve source metadata and tariff candidates without activation.
        pid,n=ensure(MarketplacePlugin.__table__,dict(code=p.code,name=p.name,
            description=p.description,category=p.category,icon_url=p.icon_url,
            trial_days=p.trial_days,trial_allowed=p.trial_allowed,is_active=False,
            listed_in_marketplace=False,enabled_for_all_businesses=False),("code",))
        counts["plugins"]+=n
        for period,price in p.plans:
            _,n=ensure(MarketplacePluginPlan.__table__,dict(plugin_id=pid,period=period,
                price=price,currency_id=currency_id,is_active=False),("plugin_id","period"))
            counts["plugin_plans"]+=n
    return counts


def rehearse_support_marketplace_overlay(fixture,marker,tables,receipt):
    import sqlalchemy as sa
    from adapters.db.models.support import Priority,SlaPolicy,SupportPlan
    from adapters.db.models.marketplace import MarketplacePlugin,MarketplacePluginPlan
    plugins=support_marketplace_reference_rows()
    receipt["phase"]="support_marketplace_reference_overlay"
    with fixture.connect() as conn:
        check_fixture(conn,marker,require_empty=False)
        before=check_reference_rows(conn,tables)
        def snapshot():
            return [conn.execute(sa.select(m.__table__).order_by(m.__table__.c.id)).all()
                    for m in (Priority,SlaPolicy,SupportPlan,MarketplacePlugin,MarketplacePluginPlan)]
        def reject(sql,expected):
            with conn.begin_nested() as drift:
                try:
                    if sql:
                        conn.exec_driver_sql(sql)
                    prior=snapshot()
                    try:
                        with conn.begin_nested():
                            apply_support_marketplace_overlay(conn,marker,plugins)
                    except RuntimeError as exc:
                        if str(exc)!=expected:
                            raise
                    else:
                        raise RuntimeError("Unsafe commercial reference overlay accepted")
                    if snapshot()!=prior:
                        raise RuntimeError("Refused commercial overlay changed rows")
                finally:
                    if drift.is_active:
                        drift.rollback()
        try:
            reject(None,"Unambiguous support priority order required")
            # Synthetic priority names only: source SLA timing is authoritative
            # for this experiment, not the full production priority taxonomy.
            for i in range(4):
                conn.execute(sa.insert(Priority.__table__).values(name=f"CI priority {i+1}",order=i+1))
            expected={"sla":4,"support_plans":4,"plugins":23,"plugin_plans":41}
            if apply_support_marketplace_overlay(conn,marker,plugins)!=expected:
                raise RuntimeError("Commercial reference insert count mismatch")
            first=snapshot()
            if [len(rows) for rows in first]!=[4,4,4,23,41]:
                raise RuntimeError("Commercial reference row count mismatch")
            if any(apply_support_marketplace_overlay(conn,marker,plugins).values()) or snapshot()!=first:
                raise RuntimeError("Commercial reference overlay not idempotent")
            timings=conn.execute(sa.text("""SELECT s.first_response_minutes,s.resolution_minutes
                FROM public.support_sla_policies s JOIN public.support_priorities p ON p.id=s.priority_id
                ORDER BY p."order" """)).all()
            if timings!=[(15,240),(60,480),(240,1440),(480,4320)]:
                raise RuntimeError("Support SLA timing mismatch")
            for name in ("support_plans","marketplace_plugins","marketplace_plugin_plans"):
                if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public."+name+" WHERE is_active)")):
                    raise RuntimeError("Unapproved commercial offering activated")
            reject("UPDATE public.support_plans SET is_active=true WHERE code='support_1m'",
                   "Existing commercial reference conflicts")
            reject("UPDATE public.marketplace_plugins SET enabled_for_all_businesses=true WHERE code='fixed_assets'",
                   "Existing commercial reference conflicts")
            reject("""INSERT INTO public.marketplace_plugin_plans
                (plugin_id,period,price,currency_id,is_active,created_at,updated_at)
                SELECT plugin_id,period,price,currency_id,is_active,created_at,updated_at
                FROM public.marketplace_plugin_plans ORDER BY id LIMIT 1""",
                   "Ambiguous commercial reference key")
            reject("UPDATE public.currencies SET code='CI-IRR' WHERE code='IRR'",
                   "Exact IRR currency required")
            if snapshot()!=first:
                raise RuntimeError("Commercial drift rollback mismatch")
            for name in ("support_subscriptions","support_invoices","marketplace_orders",
                         "marketplace_invoices","business_plugins","support_tickets"):
                if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public."+name+")")):
                    raise RuntimeError("Commercial overlay created operational rows")
            receipt["commercial_reference_counts"]=expected
            receipt["commercial_reference_refusals_verified"]=5
            receipt["commercial_reference_offerings_inactive"]=True
            receipt["commercial_reference_no_operational_rows_verified"]=True
            receipt["commercial_reference_idempotency_verified"]=True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before:
            raise RuntimeError("Commercial reference rollback changed base rows")
    receipt["commercial_reference_rollback_verified"]=True
    receipt["commercial_reference_overlay_verified"]=True
    receipt["commercial_reference_prices_approved"]=False
    receipt["support_reference_priority_taxonomy_verified"]=False


def firewall_fx_reference_rows():
    """Pinned historical policy definitions and inactive FX provider candidates."""
    from pathlib import Path
    from hashlib import sha1
    import json
    root=Path(__file__).resolve().parent
    sources={
        "migrations/versions/20260528_000001_firewall_rate_policies.py":"3964bc88cada4cf0089090be381720846602872d",
        "migrations/versions/20260718_000001_fx_rate_providers_global_rates.py":"385edb576fdefbf368cc38220ae6b031fb14008c",
    }
    for path,expected in sources.items():
        data=(root/path).read_bytes()
        if sha1(b"blob "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()!=expected:
            raise RuntimeError("Reviewed firewall or FX source changed")
    base="/api/v1/public/crm-chat/"
    policies=[
        dict(enabled=True,priority=priority,path_prefix=base+path,http_methods=method,
             max_requests=limit,window_seconds=60,note=note)
        for priority,path,method,limit,note in (
            (5,"conversations/start","POST",30,"شروع مکالمه چت CRM"),
            (8,"messages","POST",90,"ارسال پیام توسط بازدیدکننده"),
            (6,"messages/file","POST",20,"آپلود فایل چت"),
            (10,"conversations/","GET",150,"لیست پیام / دانلود (GET)"),
        )
    ]
    config=dict(quote_unit="IRT",endpoint_path="/Market/Gold_Currency.php",sections=["currency"],
        symbol_map={**{x:x for x in ("USD","EUR","AED","GBP","AUD","CAD","CNY","TRY",
            "CHF","INR","IQD","AFN")},"USDT_IRT":"USDT","JPY":"JPY"},
        symbol_divisors={"JPY":100},notes="قیمت API به تومان است؛ price_irr = (price/divisor)*10")
    providers=[]
    for code,name,url,cfg in (
        ("brsapi","BRS API (brsapi.ir)","https://Api.BrsApi.ir",config),
        ("mesghal","مثقال (به‌زودی)",None,
         dict(quote_unit="IRT",endpoint_path="",notes="جایگاه آینده — هنوز پیاده‌سازی نشده")),
    ):
        providers.append(dict(code=code,display_name=name,api_base_url=url,api_key_encrypted=None,
            is_active=False,fetch_interval_seconds=900,config_json=json.dumps(cfg,ensure_ascii=False),
            last_fetch_at=None,last_fetch_status=None,last_fetch_error=None,last_fetch_http_status=None))
    return policies,providers


def apply_firewall_fx_reference_overlay(conn,marker,policies,providers):
    """Fixture only; preserve conflicts and avoid live credentials or network calls."""
    import sqlalchemy as sa
    from adapters.db.models.firewall_rate_policy import FirewallRatePolicy
    from adapters.db.models.fx_rate_provider import FxRateProvider
    check_fixture(conn,marker,require_empty=False)
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("LOCK TABLE public.firewall_rate_policies, public.fx_rate_providers IN SHARE ROW EXCLUSIVE MODE")
    pending=[]
    for model,rows,keys in (
        (FirewallRatePolicy,policies,("path_prefix","http_methods")),
        (FxRateProvider,providers,("code",)),
    ):
        table=model.__table__
        for row in rows:
            matches=conn.execute(sa.select(table).where(*[
                table.c[k].is_not_distinct_from(row[k]) for k in keys
            ])).mappings().all()
            if len(matches)>1:
                raise RuntimeError("Ambiguous firewall or FX reference key")
            if not matches:
                pending.append((table,row))
            elif any(matches[0][k]!=v for k,v in row.items()):
                raise RuntimeError("Existing firewall or FX reference conflicts")
    for table,row in pending:
        values=dict(row)
        if table is FxRateProvider.__table__:
            values.update(created_at=sa.func.now(),updated_at=sa.func.now())
        conn.execute(sa.insert(table).values(**values))
    return len(pending)


def rehearse_firewall_fx_reference_overlay(fixture,marker,tables,receipt):
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    from unittest.mock import patch
    from adapters.db.models.firewall_rate_policy import FirewallRatePolicy
    from adapters.db.models.fx_rate_provider import FxRateProvider
    from app.services import firewall_service
    policies,providers=firewall_fx_reference_rows()
    receipt["phase"]="firewall_fx_reference_overlay"
    with fixture.connect() as conn:
        check_fixture(conn,marker,require_empty=False)
        before=check_reference_rows(conn,tables)
        def snapshot():
            return [conn.execute(sa.select(m.__table__).order_by(m.__table__.c.id)).all()
                    for m in (FirewallRatePolicy,FxRateProvider)]
        try:
            if apply_firewall_fx_reference_overlay(conn,marker,policies,providers)!=6:
                raise RuntimeError("Firewall or FX reference insert count mismatch")
            first=snapshot()
            if [len(rows) for rows in first]!=[4,2]:
                raise RuntimeError("Firewall or FX reference row count mismatch")
            if apply_firewall_fx_reference_overlay(conn,marker,policies,providers)!=0 or snapshot()!=first:
                raise RuntimeError("Firewall or FX overlay not idempotent")
            # Exercise the actual selector, with only fixture rows in the cache.
            with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
                rows=db.scalars(sa.select(FirewallRatePolicy).where(FirewallRatePolicy.enabled.is_(True))).all()
                with patch.dict(firewall_service._rate_policies_cache,{"items":rows}):
                    for p in policies:
                        result=firewall_service.find_applicable_rate_policy(p["path_prefix"],p["http_methods"])
                        if result is None or (result["max_requests"],result["window_seconds"],result["note"])!=(
                            p["max_requests"],p["window_seconds"],p["note"]):
                            raise RuntimeError("Firewall selection contract mismatch")
                    if firewall_service.find_applicable_rate_policy("/api/v1/health","GET") is not None:
                        raise RuntimeError("Unrelated route matched firewall policy")
                    if firewall_service.find_applicable_rate_policy(policies[1]["path_prefix"],"DELETE") is not None:
                        raise RuntimeError("Unrelated method matched firewall policy")
            receipt["firewall_reference_selector_cases_verified"]=6

            def reject(sql,expected):
                with conn.begin_nested() as drift:
                    try:
                        conn.exec_driver_sql(sql)
                        prior=snapshot()
                        try:
                            with conn.begin_nested():
                                apply_firewall_fx_reference_overlay(conn,marker,policies,providers)
                        except RuntimeError as exc:
                            if str(exc)!=expected:
                                raise
                        else:
                            raise RuntimeError("Unsafe firewall or FX overlay accepted")
                        if snapshot()!=prior:
                            raise RuntimeError("Refused firewall or FX overlay changed rows")
                    finally:
                        if drift.is_active:
                            drift.rollback()
            reject("UPDATE public.firewall_rate_policies SET enabled=false WHERE priority=5",
                   "Existing firewall or FX reference conflicts")
            reject("UPDATE public.fx_rate_providers SET is_active=true WHERE code='brsapi'",
                   "Existing firewall or FX reference conflicts")
            reject("""INSERT INTO public.firewall_rate_policies
                (enabled,priority,path_prefix,http_methods,max_requests,window_seconds,note,created_at,updated_at)
                SELECT enabled,priority,path_prefix,http_methods,max_requests,window_seconds,note,created_at,updated_at
                FROM public.firewall_rate_policies WHERE priority=5""",
                   "Ambiguous firewall or FX reference key")
            if snapshot()!=first:
                raise RuntimeError("Firewall or FX drift rollback mismatch")
            if conn.scalar(sa.text("""SELECT EXISTS(SELECT 1 FROM public.fx_rate_providers
                WHERE is_active OR api_key_encrypted IS NOT NULL OR last_fetch_at IS NOT NULL)""")):
                raise RuntimeError("FX provider operational configuration created")
            for name in ("fx_global_rates","firewall_rules","firewall_request_logs","firewall_audit_logs"):
                if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM public."+name+")")):
                    raise RuntimeError("Firewall or FX overlay created operational rows")
            receipt["firewall_reference_policy_count"]=4
            receipt["fx_reference_provider_count"]=2
            receipt["fx_reference_no_credentials_or_rates_verified"]=True
            receipt["firewall_fx_reference_refusals_verified"]=3
            receipt["firewall_fx_reference_idempotency_verified"]=True
        finally:
            conn.rollback()
        check_fixture(conn,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before:
            raise RuntimeError("Firewall or FX overlay rollback changed base rows")
    receipt["firewall_fx_reference_rollback_verified"]=True
    receipt["firewall_fx_reference_overlay_verified"]=True
    receipt["fx_reference_live_provider_qualified"]=False
    receipt["firewall_reference_live_enforcement_qualified"]=False


def reference_value_manifest(conn,marker,tables):
    """Hash only reviewed global fixture rows; no raw values are exported."""
    import sqlalchemy as sa
    from hashlib import sha256
    from decimal import Decimal
    check_fixture(conn,marker,require_empty=False)
    keys={
        "accounts":("code",),"currencies":("code",),
        "notification_event_types":("code",),
        "notification_templates":("event_key","channel","locale"),
        "ai_prompts":("prompt_key",),"ai_eval_schedule":("id",),
        "ai_skill_packages":("skill_slug",),"ai_models":("code",),
        "support_priorities":("order",),"support_sla_policies":("priority_id",),
        "support_plans":("code",),"marketplace_plugins":("code",),
        "marketplace_plugin_plans":("plugin_id","period"),
        "firewall_rate_policies":("path_prefix","http_methods"),
        "fx_rate_providers":("code",),
    }
    references={
        "accounts":{"parent_id":("accounts","code")},
        "support_sla_policies":{"priority_id":("support_priorities","order")},
        "support_plans":{"currency_id":("currencies","code"),
                         "sla_policy_id":("support_sla_policies","priority_id")},
        "marketplace_plugin_plans":{"plugin_id":("marketplace_plugins","code"),
                                   "currency_id":("currencies","code")},
        "ai_skill_packages":{"currency_id":("currencies","code")},
    }
    rows={name:[dict(row) for row in conn.execute(sa.select(tables[name])).mappings()]
          for name in keys}
    by_id={name:{row["id"]:row for row in values} for name,values in rows.items()}
    def resolve(name,column,value):
        if value is None:
            return None
        target=references.get(name,{}).get(column)
        if target is None:
            raise RuntimeError("Unexpected operational reference in fixture manifest")
        table,key=target
        if value not in by_id[table]:
            raise RuntimeError("Reference manifest dependency missing")
        result=by_id[table][value][key]
        if key in references.get(table,{}):
            return resolve(table,key,result)
        return result
    def normalize(value):
        if isinstance(value,Decimal):
            return {"decimal":format(value.normalize(),"f")}
        if isinstance(value,dict):
            return {k:normalize(v) for k,v in value.items()}
        if isinstance(value,(list,tuple)):
            return [normalize(v) for v in value]
        if value is None or isinstance(value,(str,int,float,bool)):
            return value
        raise RuntimeError("Unsupported reference manifest value")
    def canonical(value):
        return json.dumps(normalize(value),ensure_ascii=True,sort_keys=True,
                          separators=(",",":"),allow_nan=False)
    def digest(value):
        return sha256(canonical(value).encode("utf-8")).hexdigest()
    manifests={}
    for name,values in sorted(rows.items()):
        fk_columns={fk.parent.name for fk in tables[name].foreign_keys}
        projected=[]
        seen=set()
        for row in values:
            clean={}
            for column,value in row.items():
                if column=="api_key_encrypted" and value is not None:
                    raise RuntimeError("Credential present in reference manifest")
                if column in ("created_at","updated_at"):
                    continue
                if column=="published_at":
                    clean["published"]=value is not None
                    continue
                if column=="id" and name!="ai_eval_schedule":
                    continue
                if column in fk_columns:
                    clean[column]=resolve(name,column,value)
                elif name=="fx_rate_providers" and column=="config_json" and value is not None:
                    clean[column]=json.loads(value)
                else:
                    clean[column]=value
            identity=canonical([clean[k] for k in keys[name]])
            if identity in seen:
                raise RuntimeError("Duplicate natural key in reference manifest")
            seen.add(identity)
            projected.append(clean)
        projected.sort(key=canonical)
        manifests[name]={"count":len(projected),"sha256":digest(projected)}
    payload={"format":"arc-fixture-reference-values-v1","tables":manifests}
    return {**payload,"sha256":digest(payload)}


def rehearse_unified_reference_overlay(fixture,marker,tables,receipt):
    """One disposable transaction for all reference modules, never a live seed."""
    import sqlalchemy as sa
    from adapters.db.models.support import Priority

    events,templates=notification_reference_rows()
    prompts,schedule=ai_reference_rows()
    skills,models=ai_catalog_reference_rows()
    plugins=support_marketplace_reference_rows()
    policies,providers=firewall_fx_reference_rows()
    expected={
        "accounts":31,"currencies":1,"notification_event_types":36,
        "notification_templates":74,"ai_prompts":46,"ai_eval_schedule":1,
        "ai_skill_packages":7,"ai_models":6,"support_priorities":4,
        "support_sla_policies":4,"support_plans":4,"marketplace_plugins":23,
        "marketplace_plugin_plans":41,"firewall_rate_policies":4,"fx_rate_providers":2,
    }
    first_counts={"accounting":21,"notification":110,"ai_prompts_schedule":47,
                  "ai_catalog":13,"commercial":72,"firewall_fx":6}
    receipt["phase"]="unified_reference_overlay"
    with fixture.connect() as conn, fixture.connect() as observer:
        check_fixture(conn,marker,require_empty=False)
        check_fixture(observer,marker,require_empty=False)
        before=check_reference_rows(conn,tables)
        base_values=reference_value_manifest(conn,marker,tables)
        if reference_value_manifest(observer,marker,tables)!=base_values:
            raise RuntimeError("Reference manifest observer baseline mismatch")
        if check_reference_rows(observer,tables)!=before:
            raise RuntimeError("Unified reference observer baseline mismatch")

        def add_priorities():
            for i in range(4):
                conn.execute(sa.insert(Priority.__table__).values(
                    name=f"CI priority {i+1}",order=i+1))

        failed_values=None
        failed_ids=None

        def apply_all(*,late_failure=False):
            nonlocal failed_values,failed_ids
            counts={}
            counts["accounting"]=apply_account_reference_overlay(conn,marker)
            counts["notification"]=apply_notification_reference_overlay(conn,marker,events,templates)
            counts["ai_prompts_schedule"]=apply_ai_reference_overlay(conn,marker,prompts,schedule)
            counts["ai_catalog"]=apply_ai_catalog_reference_overlay(conn,marker,skills,models)
            commercial=apply_support_marketplace_overlay(conn,marker,plugins)
            counts["commercial"]=sum(commercial.values())
            counts["firewall_fx"]=apply_firewall_fx_reference_overlay(conn,marker,policies,providers)
            if late_failure:
                if counts!=first_counts:
                    raise RuntimeError("Injected failure did not reach all modules")
                failed_values=reference_value_manifest(conn,marker,tables)
                failed_ids=conn.execute(sa.text("SELECT id FROM public.notification_event_types ORDER BY id")).scalars().all()
                raise InjectedLateFailure("CI late unified reference failure")
            return counts

        def snapshot():
            return {name:conn.execute(sa.select(tables[name]).order_by(tables[name].c.id)).all()
                    for name in sorted(expected)}

        class InjectedLateFailure(RuntimeError):
            pass

        try:
            # Failure after the final module must roll back earlier modules too.
            # The exception escapes the savepoint before the caller handles it.
            try:
                with conn.begin_nested():
                    add_priorities()
                    apply_all(late_failure=True)
            except InjectedLateFailure:
                pass
            else:
                raise RuntimeError("Unified failure injection did not run")
            if check_reference_rows(conn,tables)!=before:
                raise RuntimeError("Unified late failure leaked earlier reference rows")
            receipt["unified_reference_late_failure_rollback_verified"]=True

            add_priorities()
            counts=apply_all()
            if counts!=first_counts or sum(counts.values())!=269:
                raise RuntimeError("Unified reference insert counts mismatch")
            first=snapshot()
            value_manifest=reference_value_manifest(conn,marker,tables)
            ids=conn.execute(sa.text("SELECT id FROM public.notification_event_types ORDER BY id")).scalars().all()
            if ids==failed_ids or failed_values!=value_manifest:
                raise RuntimeError("Reference fingerprint not stable across regenerated IDs")
            receipt["reference_manifest_regenerated_ids_verified"]=True
            actual={name:len(rows) for name,rows in first.items()}
            if actual!=expected or sum(actual.values())!=284:
                raise RuntimeError("Unified reference inventory mismatch")
            if any(apply_all().values()) or snapshot()!=first:
                raise RuntimeError("Unified reference seed not idempotent")
            if reference_value_manifest(conn,marker,tables)!=value_manifest:
                raise RuntimeError("Reference manifest changed on repeat seed")
            for sql,category in (
                ("UPDATE public.ai_prompts SET content=content || ' CI drift' WHERE prompt_key='chat.user.base'","ai_prompts"),
                ("UPDATE public.accounts SET parent_id=(SELECT id FROM public.accounts WHERE code='104') WHERE code='12101'","accounts"),
                ("UPDATE public.support_plans SET price=1 WHERE code='support_1m'","support_plans"),
            ):
                with conn.begin_nested() as drift:
                    try:
                        conn.exec_driver_sql(sql)
                        changed=reference_value_manifest(conn,marker,tables)
                        if changed["sha256"]==value_manifest["sha256"] or changed["tables"][category]["sha256"]==value_manifest["tables"][category]["sha256"] or any(changed["tables"][n]["count"]!=v["count"] for n,v in value_manifest["tables"].items()):
                            raise RuntimeError("Reference manifest missed same-count content drift")
                    finally:
                        if drift.is_active:
                            drift.rollback()
                if reference_value_manifest(conn,marker,tables)!=value_manifest:
                    raise RuntimeError("Reference manifest rollback mismatch")
            receipt["reference_manifest_drift_cases_verified"]=3
            receipt["reference_value_manifest"]=value_manifest
            for name,table in tables.items():
                if name not in expected and conn.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
                    raise RuntimeError("Unexpected operational table populated")
            # Dependencies across modules must resolve to the correct global
            # reference rows, not merely to an existing foreign-key target.
            checks=conn.execute(sa.text("""
                SELECT
                  (SELECT count(*) FROM public.accounts a JOIN public.accounts p ON p.id=a.parent_id
                    WHERE a.business_id IS NULL AND p.business_id IS NULL)=22,
                  (SELECT count(*) FROM public.support_sla_policies s
                    JOIN public.support_priorities p ON p.id=s.priority_id)=4,
                  (SELECT count(*) FROM public.support_plans s
                    JOIN public.currencies c ON c.id=s.currency_id
                    WHERE c.code='IRR' AND c.decimal_places=0 AND NOT s.is_active)=4,
                  (SELECT count(*) FROM public.marketplace_plugin_plans s
                    JOIN public.currencies c ON c.id=s.currency_id
                    JOIN public.marketplace_plugins p ON p.id=s.plugin_id
                    WHERE c.code='IRR' AND c.decimal_places=0 AND NOT s.is_active
                      AND NOT p.is_active AND NOT p.enabled_for_all_businesses)=41,
                  NOT EXISTS (SELECT 1 FROM public.ai_models WHERE is_active),
                  NOT EXISTS (SELECT 1 FROM public.fx_rate_providers
                              WHERE is_active OR api_key_encrypted IS NOT NULL),
                  NOT EXISTS (SELECT 1 FROM public.ai_eval_schedule WHERE enabled),
                  to_regclass('public.alembic_version') IS NULL
            """)).one()
            if tuple(checks)!=(True,)*8:
                raise RuntimeError("Unified reference cross-module contract mismatch")
            if check_reference_rows(observer,tables)!=before:
                raise RuntimeError("Uncommitted unified reference rows visible to observer")
            receipt["unified_reference_observer_isolation_verified"]=True
            receipt["unified_reference_cross_module_checks_verified"]=8
            receipt["unified_reference_insert_counts"]=counts
            receipt["unified_reference_table_counts"]=actual
            receipt["unified_reference_candidate_rows"]=269
            receipt["unified_reference_synthetic_dependency_rows"]=15
            receipt["unified_reference_total_rows"]=284
            receipt["unified_reference_operational_tables_empty"]=True
            receipt["unified_reference_idempotency_verified"]=True
        finally:
            conn.rollback()
            observer.rollback()
        check_fixture(conn,marker,require_empty=False)
        check_fixture(observer,marker,require_empty=False)
        if check_reference_rows(conn,tables)!=before or check_reference_rows(observer,tables)!=before:
            raise RuntimeError("Unified reference rollback changed base rows")
        if reference_value_manifest(conn,marker,tables)!=base_values or reference_value_manifest(observer,marker,tables)!=base_values:
            raise RuntimeError("Reference manifest final rollback mismatch")
    receipt["reference_manifest_rollback_verified"]=True
    receipt["reference_manifest_verified"]=True
    receipt["unified_reference_rollback_verified"]=True
    receipt["unified_reference_overlay_verified"]=True
    receipt["unified_reference_complete"]=False
    receipt["unified_reference_live_bootstrap_authorized"]=False


def rehearse_reference_seed(fixture, marker, tables, receipt):
    import sqlalchemy as sa
    from pathlib import Path
    body = reviewed_seed_body(
        (Path(__file__).resolve().parent / "scripts" / "arc_staging_reference_seed.sql").read_bytes()
    )
    previous = None
    for attempt in range(2):
        receipt["phase"] = "reference_seed_" + str(attempt + 1)
        with fixture.begin() as conn:
            check_fixture(conn, marker, require_empty=False)
            conn.exec_driver_sql(body)
            # The reviewed fixture predates the decimal-places migration.
            # Reproduce only its explicit IRR precision adjustment in this test.
            conn.execute(sa.text("""
                UPDATE public.currencies SET decimal_places = 0
                 WHERE code = 'IRR' AND decimal_places <> 0
            """))
            snapshot = check_reference_rows(conn, tables)
            if previous is not None and snapshot != previous:
                raise RuntimeError("Synthetic seed is not idempotent")
            previous = snapshot
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        if check_reference_rows(conn, tables) != previous:
            raise RuntimeError("Committed reference seed differs from verified rows")
    receipt["reference_seed_currency_rows"] = 1
    receipt["reference_seed_account_rows"] = 10
    receipt["reference_seed_other_model_tables_empty"] = True
    receipt["reference_seed_irr_decimal_places"] = 0
    receipt["reference_seed_idempotent"] = True
    receipt["reference_seed_verified"] = True


def rehearse_orm_operations(fixture, marker, tables, receipt):
    """Exercise real ORM mapping and a committing repository in a rolled-back fixture."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session, configure_mappers
    from sqlalchemy.exc import IntegrityError
    from adapters.db.models.user import User
    from adapters.db.models.business import Business, BusinessType, BusinessField
    from adapters.db.models.account import Account
    from adapters.db.models.currency import Currency
    from adapters.db.models.business_permission import BusinessPermission
    from adapters.db.models.ping_pong_score import PingPongScore
    from adapters.db.repositories.ping_pong_repository import PingPongRepository
    from adapters.db.session import Base

    receipt["phase"] = "orm_mapper_configuration"
    configure_mappers()
    receipt["configured_mapper_count"] = len(Base.registry.mappers)
    receipt["orm_mappers_configured"] = True
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        before = check_reference_rows(conn, tables)
        conn.rollback()
        outer = conn.begin()
        try:
            # Repository commits release savepoints, not the outer transaction.
            with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                receipt["phase"] = "orm_reference_relationships"
                currency = session.scalars(sa.select(Currency).where(Currency.code == "IRR")).one()
                account = session.scalars(sa.select(Account).where(Account.code == "20501")).one()
                if currency.decimal_places != 0 or account.parent.code != "205":
                    raise RuntimeError("ORM reference relationship mismatch")
                receipt["orm_reference_relationships_verified"] = True

                receipt["phase"] = "orm_user_business_roundtrip"
                user = User(first_name="CI", last_name="Synthetic", email="arc-fixture@example.invalid",
                            password_hash="not-a-login-hash", referral_code="arc-clean-fixture")
                session.add(user)
                session.flush()
                user_id = user.id
                business = Business(name="CI synthetic business", business_type=BusinessType.COMPANY,
                                    business_field=BusinessField.SERVICE, owner_id=user_id,
                                    default_currency_id=currency.id)
                session.add(business)
                session.flush()
                business_id = business.id
                permission = BusinessPermission(business_id=business_id, user_id=user_id,
                                                business_permissions={"fixture_only": True})
                session.add(permission)
                session.commit()
                session.expire_all()
                restored = session.get(Business, business_id)
                if (restored.owner_id != user_id or restored.default_currency.code != "IRR"
                        or restored.business_type != BusinessType.COMPANY
                        or restored.business_field != BusinessField.SERVICE):
                    raise RuntimeError("ORM business roundtrip mismatch")
                membership = session.scalars(sa.select(BusinessPermission).where(
                    BusinessPermission.business_id == business_id,
                    BusinessPermission.user_id == user_id)).one()
                if membership.business_permissions != {"fixture_only": True}:
                    raise RuntimeError("ORM JSON roundtrip mismatch")
                receipt["orm_user_business_roundtrip_verified"] = True

                receipt["phase"] = "orm_unique_constraint"
                try:
                    with session.begin_nested():
                        session.add(User(email="arc-fixture@example.invalid",
                                         password_hash="not-a-login-hash",
                                         referral_code="arc-clean-duplicate"))
                        session.flush()
                except IntegrityError as exc:
                    if getattr(exc.orig, "pgcode", None) != "23505":
                        raise
                else:
                    raise RuntimeError("Duplicate user email was accepted")
                receipt["orm_unique_constraint_verified"] = True

                receipt["phase"] = "orm_repository_roundtrip"
                repo = PingPongRepository(session)
                repo.create_score(user_id, 100, 10, 1, 1.0)
                repo.create_score(user_id, 200, 20, 2, 1.0)
                best = repo.get_best_score(user_id)
                stats = repo.get_user_stats(user_id)
                leaderboard = repo.get_leaderboard(limit=2)
                if (best is None or best.score != 200
                        or stats != {"total_games": 2, "best_score": 200,
                                     "best_survival_time": 20, "average_score": 150.0,
                                     "total_playtime": 30, "hero_mode_uses_total": 3}
                        or [entry["score"] for entry in leaderboard] != [200, 100]
                        or [entry["rank"] for entry in leaderboard] != [1, 2]
                        or any(entry["user_id"] != user_id for entry in leaderboard)):
                    raise RuntimeError("Repository query contract mismatch")
                if session.scalar(sa.select(sa.func.count(PingPongScore.id))) != 2:
                    raise RuntimeError("Unexpected score count")
                receipt["orm_repository_roundtrip_verified"] = True
            if not outer.is_active:
                raise RuntimeError("Repository committed outer transaction")
        finally:
            if outer.is_active:
                outer.rollback()
    receipt["phase"] = "orm_rollback_verification"
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        if check_reference_rows(conn, tables) != before:
            raise RuntimeError("ORM rehearsal changed persistent reference rows")
    receipt["orm_fixture_rows_rolled_back"] = True
    receipt["orm_smoke_verified"] = True


def rehearse_api_routes(fixture, marker, tables, receipt):
    """Exercise real routers and authentication in-process, without a live server."""
    import sqlalchemy as sa
    from datetime import datetime, timedelta
    from secrets import token_hex
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from adapters.db.session import Base, get_db
    from adapters.db.models.user import User
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.ping_pong_score import PingPongScore
    from adapters.api.v1 import currencies, ping_pong
    from app.core.security import hash_api_key
    from app.core.cache import get_cache

    receipt["phase"] = "api_router_import"
    if set(tables) != {t.name for t in Base.metadata.tables.values()}:
        raise RuntimeError("Router imports changed qualified model inventory")
    if get_cache().enabled:
        raise RuntimeError("Redis must remain disabled in API rehearsal")
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        before = check_reference_rows(conn, tables)
        conn.rollback()
        outer = conn.begin()
        try:
            receipt["phase"] = "api_synthetic_credentials"
            keys = {name: token_hex(32) for name in ("active", "revoked", "expired", "inactive", "unknown")}
            now = datetime.utcnow()
            with Session(bind=conn, join_transaction_mode="create_savepoint") as seed:
                user = User(first_name="CI", last_name="API", email="arc-api@example.invalid",
                            password_hash="not-a-login-hash", referral_code="arc-clean-api")
                inactive = User(email="arc-inactive@example.invalid", is_active=False,
                                password_hash="not-a-login-hash", referral_code="arc-clean-inactive")
                seed.add_all([user, inactive])
                seed.flush()
                user_id = user.id
                seed.add_all([
                    ApiKey(user_id=user.id, key_hash=hash_api_key(keys["active"]), key_type="session"),
                    ApiKey(user_id=user.id, key_hash=hash_api_key(keys["revoked"]), key_type="session", revoked_at=now),
                    ApiKey(user_id=user.id, key_hash=hash_api_key(keys["expired"]), key_type="personal",
                           expires_at=now-timedelta(days=1)),
                    ApiKey(user_id=inactive.id, key_hash=hash_api_key(keys["inactive"]), key_type="session"),
                ])
                seed.commit()

            def fixture_db():
                # Only session binding is overridden. Real authentication, router,
                # Pydantic validation, SQL queries and response code remain intact.
                with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                    try:
                        yield session
                        session.commit()
                    except Exception:
                        session.rollback()
                        raise

            app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
            app.include_router(currencies.router, prefix="/api/v1")
            app.include_router(ping_pong.router, prefix="/api/v1")
            app.dependency_overrides[get_db] = fixture_db
            count = 0

            def require_status(response, status):
                nonlocal count
                if response.status_code != status:
                    receipt["unexpected_http_status"] = response.status_code
                    receipt["expected_http_status"] = status
                    raise RuntimeError("API response status mismatch")
                count += 1
                return response.json()

            def headers(key):
                return {"Authorization": "ApiKey "+keys[key],
                        "Accept-Language": "fa", "X-Calendar-Type": "gregorian"}

            prefix = "/api/v1/ping-pong/scores"
            with TestClient(app) as client:
                receipt["phase"] = "api_reference_read"
                data = require_status(client.get("/api/v1/currencies"), 200)
                if (data.get("success") is not True or len(data["data"]) != 1
                        or data["data"][0]["code"] != "IRR"
                        or data["data"][0]["decimal_places"] != 0):
                    raise RuntimeError("Currency API response mismatch")
                receipt["api_currency_read_verified"] = True
                receipt["phase"] = "api_authentication_rejections"
                require_status(client.get(prefix+"/best"), 401)
                for key in ("unknown", "revoked", "expired", "inactive"):
                    require_status(client.get(prefix+"/best", headers=headers(key)), 401)
                receipt["api_authentication_rejections_verified"] = True

                receipt["phase"] = "api_score_validation"
                auth = headers("active")
                require_status(client.get(prefix+"/best", headers=auth), 404)
                require_status(client.post(prefix, headers=auth, json={"score":-1,"survival_time":10}), 422)
                receipt["phase"] = "api_score_roundtrip"
                for score, duration in ((100,10),(200,20)):
                    data = require_status(client.post(prefix, headers=auth, json={
                        "score":score, "survival_time":duration, "hero_mode_uses":1, "difficulty_level":1.0
                    }),200)
                    if data.get("success") is not True or data["data"]["score"] != score or data["data"]["user_id"] != user_id:
                        raise RuntimeError("Score API write mismatch")
                best = require_status(client.get(prefix+"/best", headers=auth),200)["data"]
                stats = require_status(client.get(prefix+"/stats", headers=auth),200)["data"]
                board = require_status(client.get(prefix+"/leaderboard?limit=2", headers=auth),200)["data"]
                if (best["score"] != 200 or best["user_id"] != user_id
                        or stats["total_games"] != 2 or stats["best_score"] != 200
                        or stats["average_score"] != 150 or stats["total_playtime"] != 30
                        or [row["score"] for row in board] != [200,100]
                        or [row["rank"] for row in board] != [1,2]):
                    raise RuntimeError("Score API read mismatch")
                receipt["api_score_roundtrip_verified"] = True
            with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                if session.scalar(sa.select(sa.func.count(PingPongScore.id))) != 2:
                    raise RuntimeError("Rejected request wrote an unexpected score")
            if not outer.is_active:
                raise RuntimeError("API committed outer transaction")
            receipt["api_http_scenarios_passed"] = count
        finally:
            if outer.is_active:
                outer.rollback()
    receipt["phase"] = "api_rollback_verification"
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        if check_reference_rows(conn, tables) != before:
            raise RuntimeError("API rehearsal changed persistent reference rows")
    receipt["api_fixture_rows_rolled_back"] = True
    receipt["api_router_smoke_verified"] = True


def rehearse_restricted_api_routes(fixture,marker,tables,receipt):
    """Qualify a narrow API workload with actual authentication and restricted login."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from secrets import token_hex
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from adapters.db.session import get_db
    from adapters.db.models.user import User
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.ping_pong_score import PingPongScore
    from adapters.api.v1 import currencies,ping_pong
    from app.core.security import hash_api_key
    from app.core.cache import get_cache
    from adapters.db.activity_log_hooks import ActivityLogContext

    receipt["phase"]="restricted_api_contract"
    if get_cache().enabled:
        raise RuntimeError("Restricted API rehearsal requires disabled cache")
    login="arc_clean_login"
    url=sa.URL.create("postgresql+psycopg2",username=login,
        password="arc-clean-runtime-fixture-only",host=HOST,port=PORT,database=DATABASE)
    runtime=sa.create_engine(url,poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    grants=(
        ("SELECT","TABLE","public.currencies"),
        ("SELECT","TABLE","public.users"),
        ("SELECT","TABLE","public.api_keys"),
        ("UPDATE (last_used_at)","TABLE","public.api_keys"),
        ("SELECT, INSERT","TABLE","public.ping_pong_scores"),
        ("USAGE","SEQUENCE","public.ping_pong_scores_id_seq"),
    )
    committed=False
    key=token_hex(32)
    uid=None
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            before=check_reference_rows(owner,tables)
            security_before=security_manifest(owner,marker)
            uid=owner.execute(sa.insert(User.__table__).values(
                first_name="CI",last_name="Restricted API",email="arc-restricted-api@example.invalid",
                password_hash="not-a-login-hash",referral_code="arc-restricted-api"
            ).returning(User.__table__.c.id)).scalar_one()
            owner.execute(sa.insert(ApiKey.__table__).values(
                user_id=uid,key_hash=hash_api_key(key),key_type="session"))
            for privilege,kind,target in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {kind} {target} TO arc_clean_runtime")
        committed=True
        with runtime.connect() as conn:
            identity=conn.execute(sa.text("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database'),
                pg_has_role(current_user,'arc_clean_owner','MEMBER')
                FROM pg_database d WHERE d.datname=current_database()""")).one()
            if tuple(identity)!=(DATABASE,login,login,OWNER,marker,False):
                raise RuntimeError("Restricted API login identity mismatch")
            matrix=runtime_permission_matrix(conn)
            expected=sorted([["currencies","SELECT"],["users","SELECT"],["api_keys","SELECT"],
                             ["ping_pong_scores","SELECT"],["ping_pong_scores","INSERT"]])
            if matrix["tables"]!=expected or matrix["sequences"]!=[["ping_pong_scores_id_seq","USAGE"]] or matrix["grant_options"]:
                raise RuntimeError("Restricted API table grant mismatch")
            conn.rollback()
            outer=conn.begin()
            def fixture_db():
                with Session(bind=conn,join_transaction_mode="create_savepoint") as session:
                    try:
                        yield session
                        session.commit()
                    except Exception:
                        session.rollback()
                        raise
                    finally:
                        ActivityLogContext.clear_context(session)
            app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
            app.include_router(currencies.router,prefix="/api/v1")
            app.include_router(ping_pong.router,prefix="/api/v1")
            app.dependency_overrides[get_db]=fixture_db
            auth={"Authorization":"ApiKey "+key,"Accept-Language":"fa","X-Calendar-Type":"gregorian"}
            prefix="/api/v1/ping-pong/scores"
            cases=0
            def expect(response,status):
                nonlocal cases
                if response.status_code!=status:
                    receipt["restricted_api_unexpected_http_status"]=response.status_code
                    receipt["restricted_api_expected_http_status"]=status
                    raise RuntimeError("Restricted API response mismatch")
                cases+=1
                return response.json()
            try:
                with TestClient(app) as client:
                    if expect(client.get("/api/v1/currencies"),200)["data"][0]["code"]!="IRR":
                        raise RuntimeError("Restricted currency response mismatch")
                    expect(client.get(prefix+"/best"),401)
                    expect(client.get(prefix+"/best",headers=auth),404)
                    for score in (100,200):
                        data=expect(client.post(prefix,headers=auth,json={"score":score,"survival_time":10}),200)["data"]
                        if data["score"]!=score or data["user_id"]!=uid:
                            raise RuntimeError("Restricted score insert mismatch")
                    if expect(client.get(prefix+"/best",headers=auth),200)["data"]["score"]!=200:
                        raise RuntimeError("Restricted best score mismatch")
                    if expect(client.get(prefix+"/stats",headers=auth),200)["data"]["total_games"]!=2:
                        raise RuntimeError("Restricted stats mismatch")
                    if [r["score"] for r in expect(client.get(prefix+"/leaderboard",headers=auth),200)["data"]]!=[200,100]:
                        raise RuntimeError("Restricted leaderboard mismatch")
                if conn.scalar(sa.select(ApiKey.last_used_at).where(ApiKey.user_id==uid)) is None:
                    raise RuntimeError("Authentication last_used_at was not updated")
                for sql in ("UPDATE public.api_keys SET revoked_at=NOW() WHERE false",
                            "UPDATE public.users SET is_active=false WHERE false",
                            "DELETE FROM public.ping_pong_scores WHERE false",
                            "SELECT id FROM public.accounts LIMIT 1",
                            "CREATE TABLE public.arc_ci_api_forbidden(id integer)",
                            "SET ROLE arc_clean_owner"):
                    try:
                        with conn.begin_nested():
                            conn.exec_driver_sql(sql)
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="42501":
                            raise
                    else:
                        raise RuntimeError("Restricted API operation unexpectedly allowed")
                if not outer.is_active:
                    raise RuntimeError("Restricted API committed outer transaction")
                receipt["restricted_api_http_scenarios_verified"]=cases
                receipt["restricted_api_denials_verified"]=6
                receipt["restricted_api_auth_usage_update_verified"]=True
            finally:
                if outer.is_active:
                    outer.rollback()
    finally:
        runtime.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                if owner.scalar(sa.select(sa.func.count()).select_from(PingPongScore.__table__))!=0:
                    raise RuntimeError("Restricted API score rollback leaked rows")
                if owner.scalar(sa.select(ApiKey.last_used_at).where(ApiKey.user_id==uid)) is not None:
                    raise RuntimeError("Restricted API authentication rollback leaked update")
                owner.execute(sa.delete(ApiKey.__table__).where(ApiKey.user_id==uid))
                owner.execute(sa.delete(User.__table__).where(User.id==uid))
                for privilege,kind,target in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {kind} {target} FROM arc_clean_runtime")
                if check_reference_rows(owner,tables)!=before or security_manifest(owner,marker)!=security_before:
                    raise RuntimeError("Restricted API fixture cleanup mismatch")
    receipt["restricted_api_contract_verified"]=True
    receipt["restricted_api_cleanup_verified"]=True
    receipt["restricted_api_full_backend_role_verified"]=False
    receipt["restricted_worker_role_verified"]=False


def restricted_tenant_sessions(fixture,marker,receipt):
    """Bounded CRM/account read and pipeline-create role, not an application-wide grant."""
    from contextlib import contextmanager
    from unittest.mock import patch
    import sqlalchemy as sa
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.exc import DBAPIError
    import adapters.db.session as db_session

    reads=("users","api_keys","businesses","business_permissions","accounts",
           "crm_leads","crm_deals","crm_process_definitions","crm_process_stages",
           "business_crm_settings")
    inserts=("crm_process_definitions","crm_process_stages")
    sequences=("crm_process_definitions_id_seq","crm_process_stages_id_seq")
    grants=(
        [("SELECT","TABLE","public."+name) for name in reads]
        +[("UPDATE (last_used_at)","TABLE","public.api_keys")]
        +[("INSERT","TABLE","public."+name) for name in inserts]
        +[("USAGE","SEQUENCE","public."+name) for name in sequences]
    )

    @contextmanager
    def scope():
        receipt["phase"]="restricted_tenant_contract"
        login="arc_clean_login"
        url=sa.URL.create("postgresql+psycopg2",username=login,
            password="arc-clean-runtime-fixture-only",host=HOST,port=PORT,database=DATABASE)
        runtime=sa.create_engine(url,poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
        factory=sessionmaker(bind=runtime,autoflush=False,autocommit=False,expire_on_commit=False)
        verified_connections=[]
        committed=False

        @sa.event.listens_for(runtime,"connect")
        def verify_login(raw,_record):
            with raw.cursor() as cursor:
                cursor.execute("""SELECT current_database(),current_user,session_user,
                    pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database'),
                    pg_has_role(current_user,'arc_clean_owner','MEMBER')
                    FROM pg_database d WHERE d.datname=current_database()""")
                if tuple(cursor.fetchone())!=(DATABASE,login,login,OWNER,marker,False):
                    raise RuntimeError("Restricted tenant connection identity mismatch")
            raw.rollback()
            verified_connections.append(True)

        def refuse_owner_sql(*args):
            raise RuntimeError("Tenant route attempted owner engine SQL")

        try:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                baseline=security_manifest(owner,marker)
                for privilege,kind,target in grants:
                    owner.exec_driver_sql(f"GRANT {privilege} ON {kind} {target} TO arc_clean_runtime")
            committed=True
            with runtime.connect() as conn:
                matrix=runtime_permission_matrix(conn)
                expected=sorted([[n,"SELECT"] for n in reads]+[[n,"INSERT"] for n in inserts])
                if matrix["tables"]!=expected or matrix["sequences"]!=sorted([[n,"USAGE"] for n in sequences]):
                    raise RuntimeError("Restricted tenant privilege matrix mismatch")
                if matrix["grant_options"] or matrix["routines"] or [
                    row for row in matrix["columns"] if row[-1]=="UPDATE"
                ]!=[["api_keys","last_used_at","UPDATE"]]:
                    raise RuntimeError("Restricted tenant unexpected write or grant option")
                for sql in ("UPDATE public.users SET is_active=false WHERE false",
                            "UPDATE public.api_keys SET revoked_at=NOW() WHERE false",
                            "DELETE FROM public.crm_leads WHERE false",
                            "UPDATE public.accounts SET name=name WHERE false",
                            "CREATE TABLE public.arc_ci_tenant_forbidden(id integer)",
                            "SET ROLE arc_clean_owner"):
                    try:
                        with conn.begin_nested():
                            conn.exec_driver_sql(sql)
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="42501":
                            raise
                    else:
                        raise RuntimeError("Restricted tenant operation unexpectedly allowed")
                # A shared runtime login can read both tenants by design here.
                # HTTP isolation is NOT evidence of database-level RLS.
                if conn.scalar(sa.text("SELECT count(*) FROM public.accounts WHERE business_id IS NOT NULL"))!=2:
                    raise RuntimeError("Shared runtime tenant fixture mismatch")
            receipt["restricted_tenant_sql_denials_verified"]=6
            receipt["restricted_tenant_table_read_grants"]=len(reads)
            receipt["restricted_tenant_table_insert_grants"]=len(inserts)
            receipt["restricted_tenant_sequence_grants"]=len(sequences)
            sa.event.listen(db_session.engine,"before_cursor_execute",refuse_owner_sql)
            try:
                # Real get_db/get_db_session and authorization decorators remain
                # intact; replace only their session factory for this fixture.
                with patch.object(db_session,"SessionLocal",factory):
                    yield
            finally:
                sa.event.remove(db_session.engine,"before_cursor_execute",refuse_owner_sql)
            if len(verified_connections)<2:
                raise RuntimeError("Tenant routes did not open independent runtime connections")
            receipt["restricted_tenant_runtime_connections_verified"]=len(verified_connections)
            receipt["restricted_tenant_no_owner_engine_sql_verified"]=True
        finally:
            runtime.dispose()
            if committed:
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    for privilege,kind,target in reversed(grants):
                        owner.exec_driver_sql(f"REVOKE {privilege} ON {kind} {target} FROM arc_clean_runtime")
                    if security_manifest(owner,marker)!=baseline:
                        raise RuntimeError("Restricted tenant security cleanup mismatch")
        receipt["restricted_tenant_grant_cleanup_verified"]=True
        receipt["restricted_tenant_database_rls_verified"]=False
        receipt["restricted_tenant_full_backend_role_verified"]=False
        receipt["restricted_tenant_contract_verified"]=True
    return scope()


def rehearse_tenant_routes(fixture, marker, tables, receipt):
    """Use real independent app sessions on the disposable DB; no shared transaction."""
    receipt["phase"] = "tenant_router_import"
    import sqlalchemy as sa
    from secrets import token_hex
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from adapters.db.session import Base, engine
    from adapters.db.models.user import User
    from adapters.db.models.business import Business, BusinessType, BusinessField
    from adapters.db.models.business_permission import BusinessPermission
    from adapters.db.models.currency import Currency
    from adapters.db.models.account import Account
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.crm import CrmProcessDefinition, CrmProcessStage, Lead
    from adapters.api.v1 import accounts, crm
    from app.core.security import hash_api_key
    from app.core.cache import get_cache

    if set(tables) != {t.name for t in Base.metadata.tables.values()}:
        receipt["tenant_router_extra_models"] = sorted({t.name for t in Base.metadata.tables.values()} - set(tables))
        raise RuntimeError("Tenant router imports changed qualified model inventory")
    if (engine.url.host, engine.url.port, engine.url.database,
        engine.url.username, engine.url.password) != (HOST, PORT, DATABASE, OWNER, PASSWORD):
        raise RuntimeError("Application engine target mismatch")
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        check_reference_rows(conn, tables)
    with engine.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
    if get_cache().enabled:
        raise RuntimeError("Redis must remain disabled")
    receipt["phase"] = "tenant_fixture_seed"
    keys = {role: token_hex(32) for role in ("owner_a", "owner_b", "reader_a")}
    ids = {}
    with Session(fixture) as session:
        currency = session.scalars(sa.select(Currency).where(Currency.code == "IRR")).one()
        for role in keys:
            user = User(first_name="CI", last_name=role, email=role+"@example.invalid",
                        password_hash="not-a-login-hash", referral_code="arc-"+role)
            session.add(user)
            session.flush()
            ids[role] = user.id
            session.add(ApiKey(user_id=user.id, key_hash=hash_api_key(keys[role]), key_type="session"))
        for suffix in ("a", "b"):
            owner = ids["owner_"+suffix]
            business = Business(name="CI tenant "+suffix, business_type=BusinessType.COMPANY,
                                business_field=BusinessField.SERVICE, owner_id=owner,
                                default_currency_id=currency.id)
            session.add(business)
            session.flush()
            ids["business_"+suffix] = business.id
            session.add(Account(name="CI tenant private "+suffix, code="CI-private-"+suffix,
                                account_type="0", business_id=business.id))
            proc = CrmProcessDefinition(business_id=business.id, process_type="lead_funnel",
                                        code="CI-funnel", name="CI funnel "+suffix,
                                        is_default=False, is_active=True, created_by_user_id=owner)
            session.add(proc)
            session.flush()
            stage = CrmProcessStage(process_definition_id=proc.id, stage_code="new",
                                    name="CI new", order_index=0, is_win=False, is_lost=False)
            session.add(stage)
            session.flush()
            ids["proc_"+suffix] = proc.id
            ids["stage_"+suffix] = stage.id
            session.add(Lead(business_id=business.id, process_definition_id=proc.id,
                             stage_id=stage.id, code="CI-lead-"+suffix, name="CI lead "+suffix,
                             created_by_user_id=owner))
        session.add(BusinessPermission(business_id=ids["business_a"], user_id=ids["reader_a"],
                                       business_permissions={"join":True,"crm":{"view":True},
                                                             "chart_of_accounts":{"view":True}}))
        session.commit()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(accounts.router, prefix="/api/v1")
    app.include_router(crm.router, prefix="/api/v1")
    # No dependency overrides: decorators open independent real app sessions.
    count = 0
    def expect(response, status):
        nonlocal count
        if response.status_code != status:
            receipt["unexpected_http_status"] = response.status_code
            receipt["expected_http_status"] = status
            raise RuntimeError("Tenant API status mismatch")
        count += 1
        body = response.json()
        if status == 200 and body.get("success") is not True:
            raise RuntimeError("Tenant API success envelope mismatch")
        return body.get("data")

    def headers(role, business=None):
        h = {"Authorization":"ApiKey "+keys[role], "Accept-Language":"fa", "X-Calendar-Type":"gregorian"}
        if business is not None:
            h["X-Business-ID"] = str(business)
        return h

    a, b = ids["business_a"], ids["business_b"]
    def crm_path(bid, path):
        return f"/api/v1/crm/businesses/{bid}/{path}"
    def account_path(bid):
        return f"/api/v1/accounts/business/{bid}"

    with restricted_tenant_sessions(fixture,marker,receipt), TestClient(app) as client:
        receipt["phase"] = "tenant_account_visibility"
        for role, bid, suffix in (("owner_a",a,"a"),("owner_b",b,"b"),("reader_a",a,"a")):
            rows = expect(client.get(account_path(bid),headers=headers(role,bid)),200)["items"]
            private = [row for row in rows if row["business_id"] is not None]
            if len(rows)!=11 or len(private)!=1 or private[0]["code"]!="CI-private-"+suffix or private[0]["business_id"]!=bid:
                raise RuntimeError("Cross-tenant account visibility mismatch")
        expect(client.get(account_path(b),headers=headers("owner_a",b)),403)
        expect(client.get(account_path(b),headers=headers("reader_a",a)),403)
        receipt["tenant_account_visibility_verified"] = True

        receipt["phase"] = "tenant_crm_visibility"
        for role,bid,suffix in (("owner_a",a,"a"),("owner_b",b,"b"),("reader_a",a,"a")):
            result = expect(client.get(crm_path(bid,"leads"),headers=headers(role,bid)),200)
            if result["total"]!=1 or len(result["items"])!=1 or result["items"][0]["code"]!="CI-lead-"+suffix:
                raise RuntimeError("Cross-tenant CRM lead visibility mismatch")
        expect(client.get(crm_path(b,"leads"),headers=headers("owner_a",b)),403)
        summary = expect(client.get(crm_path(a,"summary"),headers=headers("owner_a",a)),200)
        if summary["total_leads"]!=1 or summary["total_deals"]!=0:
            raise RuntimeError("Tenant CRM summary mismatch")
        receipt["tenant_crm_visibility_verified"] = True

        receipt["phase"] = "tenant_crm_write_permissions"
        payload = {"process_type":"sales_pipeline","code":"CI-new-pipeline","name":"CI new pipeline",
                   "stages":[{"stage_code":"new","name":"CI new"}]}
        expect(client.post(crm_path(a,"process-definitions"),headers=headers("reader_a",a),json=payload),403)
        expect(client.post(crm_path(b,"process-definitions"),headers=headers("owner_a",b),json=payload),403)
        created = expect(client.post(crm_path(a,"process-definitions"),headers=headers("owner_a",a),json=payload),200)
        if created["business_id"]!=a or created["code"]!="CI-new-pipeline" or len(created["stages"])!=1:
            raise RuntimeError("CRM process write response mismatch")
        expect(client.get(crm_path(b,f"process-definitions/{created['id']}/stages"),headers=headers("owner_b",b)),404)
        receipt["tenant_crm_write_permissions_verified"] = True

    receipt["phase"] = "tenant_committed_scope_verification"
    with fixture.connect() as conn:
        check_fixture(conn, marker, require_empty=False)
        processes = conn.execute(sa.select(CrmProcessDefinition.business_id,CrmProcessDefinition.code)
                                 .order_by(CrmProcessDefinition.business_id,CrmProcessDefinition.code)).all()
        if set(map(tuple,processes))!={(a,"CI-funnel"),(b,"CI-funnel"),(a,"CI-new-pipeline")} or len(processes)!=3:
            raise RuntimeError("Unexpected committed CRM process writes")
        if conn.scalar(sa.select(sa.func.count(Lead.id)))!=2:
            raise RuntimeError("Unexpected CRM lead count")
        if conn.scalar(sa.text("SELECT to_regclass('public.alembic_version') IS NULL")) is not True:
            raise RuntimeError("Unexpected migration stamp")
    engine.dispose()
    receipt["tenant_http_scenarios_passed"] = count
    receipt["restricted_tenant_http_scenarios_verified"] = count
    receipt["tenant_router_smoke_verified"] = True
    receipt["tenant_fixture_disposal_required"] = True


def schema_manifest(conn):
    """Portable structural catalog snapshot, not a dump or privilege proof.

    OIDs, sequence current values and row data are excluded. Compare
    deparsed SQL only on matching PostgreSQL major and manifest format.
    Owners, grants, external dependencies and data parity need separate review.
    """
    import sqlalchemy as sa
    from hashlib import sha256
    queries={
        "relations": """SELECT c.relname,c.relkind,c.relpersistence,c.relrowsecurity,
            c.relforcerowsecurity,c.relispartition,c.relreplident,c.reloptions,
            pg_get_partkeydef(c.oid)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')""",
        "columns": """SELECT c.relname,a.attnum,a.attname,format_type(a.atttypid,a.atttypmod),
            a.attnotnull,a.attidentity,a.attgenerated,cn.nspname,co.collname,
            pg_get_expr(d.adbin,d.adrelid)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
            LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
            LEFT JOIN pg_collation co ON co.oid=a.attcollation
            LEFT JOIN pg_namespace cn ON cn.oid=co.collnamespace
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')""",
        "constraints": """SELECT c.relname,k.conname,k.contype,k.convalidated,
            k.condeferrable,k.condeferred,pg_get_constraintdef(k.oid)
            FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'""",
        "indexes": """SELECT t.relname,c.relname,i.indisvalid,i.indisready,i.indislive,
            i.indisunique,i.indisprimary,i.indnullsnotdistinct,i.indisreplident,
            pg_get_indexdef(c.oid),c.reloptions
            FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
            JOIN pg_class t ON t.oid=i.indrelid
            JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public'""",
        "sequences": """SELECT c.relname,format_type(s.seqtypid,NULL),s.seqstart,
            s.seqincrement,s.seqmax,s.seqmin,s.seqcache,s.seqcycle,t.relname,a.attname,d.deptype
            FROM pg_sequence s JOIN pg_class c ON c.oid=s.seqrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            LEFT JOIN pg_depend d ON d.classid='pg_class'::regclass AND d.objid=c.oid
                AND d.refclassid='pg_class'::regclass AND d.deptype IN ('a','i')
            LEFT JOIN pg_class t ON t.oid=d.refobjid
            LEFT JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=d.refobjsubid
            WHERE n.nspname='public'""",
        "enums": """SELECT t.typname,e.enumsortorder,e.enumlabel
            FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
            JOIN pg_enum e ON e.enumtypid=t.oid WHERE n.nspname='public'""",
        "routines": """SELECT p.proname,pg_get_function_identity_arguments(p.oid),p.prokind,
            pg_get_functiondef(p.oid) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='public' AND p.prokind IN ('f','p','w')""",
        "triggers": """SELECT c.relname,t.tgname,t.tgenabled,pg_get_triggerdef(t.oid)
            FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND NOT t.tgisinternal""",
        "views": """SELECT c.relname,pg_get_viewdef(c.oid)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind IN ('v','m')""",
        "policies": """SELECT tablename,policyname,permissive,roles,cmd,qual,with_check
            FROM pg_policies WHERE schemaname='public'""",
        "extensions": """SELECT e.extname,e.extversion,n.nspname
            FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace""",
    }
    def canonical(value):
        return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":"))
    previous=conn.scalar(sa.text("SHOW search_path"))
    conn.execute(sa.text("SELECT set_config('search_path','pg_catalog',true)"))
    try:
        objects={}
        for name,sql in sorted(queries.items()):
            rows=[list(row) for row in conn.execute(sa.text(sql))]
            objects[name]=sorted(rows,key=canonical)
        major=int(conn.scalar(sa.text("SHOW server_version_num")))//10000
    finally:
        conn.execute(sa.text("SELECT set_config('search_path',:path,true)"),{"path":previous})
    payload={"format":"arc-public-structural-manifest-v1","postgres_major":major,
             "objects":objects}
    return {**payload,"sha256":sha256(canonical(payload).encode("utf-8")).hexdigest(),
            "category_sha256":{name:sha256(canonical(rows).encode("utf-8")).hexdigest()
                               for name,rows in objects.items()},
            "counts":{name:len(rows) for name,rows in objects.items()}}


def rehearse_schema_manifest(fixture,marker,receipt):
    """Detect same-count structural drift and verify independent reads."""
    receipt["phase"]="schema_manifest"
    with fixture.connect() as conn, fixture.connect() as observer:
        check_fixture(conn,marker,require_empty=False)
        check_fixture(observer,marker,require_empty=False)
        baseline=schema_manifest(conn)
        if schema_manifest(observer)!=baseline:
            raise RuntimeError("Independent schema manifest differs")
        for sql,category in (
            ("ALTER TABLE public.accounts ALTER COLUMN name DROP NOT NULL","columns"),
            ("ALTER TABLE public.accounts ALTER COLUMN name SET DEFAULT 'CI drift'","columns"),
            ("ALTER TABLE public.accounts ADD CONSTRAINT arc_ci_manifest_check CHECK (name <> '')","constraints"),
        ):
            with conn.begin_nested() as drift:
                try:
                    conn.exec_driver_sql(sql)
                    changed=schema_manifest(conn)
                    if changed["sha256"]==baseline["sha256"] or changed["category_sha256"][category]==baseline["category_sha256"][category]:
                        raise RuntimeError("Schema manifest missed structural drift")
                    if category=="columns" and changed["counts"]!=baseline["counts"]:
                        raise RuntimeError("Column drift unexpectedly changed catalog counts")
                finally:
                    if drift.is_active:
                        drift.rollback()
            if schema_manifest(conn)!=baseline:
                raise RuntimeError("Schema manifest drift rollback mismatch")
        receipt["schema_manifest_sha256"]=baseline["sha256"]
        receipt["schema_manifest_category_sha256"]=baseline["category_sha256"]
        receipt["schema_manifest_counts"]=baseline["counts"]
        receipt["schema_manifest_drift_cases_verified"]=3
        receipt["schema_manifest_independent_read_verified"]=True
        receipt["schema_manifest_verified"]=True
        return baseline


def security_manifest(conn,marker):
    """Fixture-scoped ownership and ACL snapshot, not a live access proof.

    Expand implicit PostgreSQL ACL defaults to avoid false drift after a
    grant/revoke round trip. Never read password hashes or connection strings.
    Role names are deliberately not mapped across environments.
    """
    import sqlalchemy as sa
    from hashlib import sha256
    check_fixture(conn,marker,require_empty=False)
    queries={
        "database_owners":"""SELECT datname,pg_get_userbyid(datdba)
            FROM pg_database WHERE datname=current_database()""",
        "schema_owners":"""SELECT nspname,pg_get_userbyid(nspowner)
            FROM pg_namespace WHERE nspname='public'""",
        "relation_owners":"""SELECT c.relname,c.relkind,pg_get_userbyid(c.relowner)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S','i','I')""",
        "routine_owners":"""SELECT p.proname,pg_get_function_identity_arguments(p.oid),
            pg_get_userbyid(p.proowner),p.prosecdef
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='public'""",
        "type_owners":"""SELECT t.typname,t.typtype,pg_get_userbyid(t.typowner)
            FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
            WHERE n.nspname='public'""",
        "database_acl":"""SELECT d.datname,pg_get_userbyid(a.grantor),
            CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_database d CROSS JOIN LATERAL aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) a
            WHERE d.datname=current_database()""",
        "schema_acl":"""SELECT n.nspname,pg_get_userbyid(a.grantor),
            CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_namespace n CROSS JOIN LATERAL aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
            WHERE n.nspname='public'""",
        "relation_acl":"""SELECT c.relname,c.relkind,pg_get_userbyid(a.grantor),
            CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault(
                CASE WHEN c.relkind='S' THEN 's'::"char" ELSE 'r'::"char" END,c.relowner))) a
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S')""",
        "column_acl":"""SELECT c.relname,b.attname,pg_get_userbyid(a.grantor),
            CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_attribute b JOIN pg_class c ON c.oid=b.attrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN LATERAL aclexplode(b.attacl) a
            WHERE n.nspname='public' AND b.attnum>0 AND NOT b.attisdropped""",
        "routine_acl":"""SELECT p.proname,pg_get_function_identity_arguments(p.oid),
            pg_get_userbyid(a.grantor),CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
            WHERE n.nspname='public'""",
        "type_acl":"""SELECT t.typname,pg_get_userbyid(a.grantor),
            CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
            CROSS JOIN LATERAL aclexplode(coalesce(t.typacl,acldefault('T',t.typowner))) a
            WHERE n.nspname='public'""",
        "default_acl":"""SELECT pg_get_userbyid(d.defaclrole),n.nspname,d.defaclobjtype,
            pg_get_userbyid(a.grantor),CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
            a.privilege_type,a.is_grantable
            FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace
            LEFT JOIN LATERAL aclexplode(d.defaclacl) a ON true
            WHERE d.defaclnamespace=0 OR n.nspname='public'""",
        "roles":"""SELECT rolname,rolsuper,rolinherit,rolcreaterole,rolcreatedb,
            rolcanlogin,rolreplication,rolbypassrls,rolconnlimit
            FROM pg_roles WHERE rolname IN ('arc_clean_owner','arc_clean_runtime','arc_clean_login','arc_clean_worker','arc_clean_worker_login','arc_clean_dispatcher','arc_clean_dispatcher_login')""",
        "memberships":"""SELECT r.rolname,m.rolname,pg_get_userbyid(a.grantor),
            a.admin_option,a.inherit_option,a.set_option
            FROM pg_auth_members a JOIN pg_roles r ON r.oid=a.roleid
            JOIN pg_roles m ON m.oid=a.member
            WHERE r.rolname IN ('arc_clean_owner','arc_clean_runtime','arc_clean_login','arc_clean_worker','arc_clean_worker_login','arc_clean_dispatcher','arc_clean_dispatcher_login')
               OR m.rolname IN ('arc_clean_owner','arc_clean_runtime','arc_clean_login','arc_clean_worker','arc_clean_worker_login','arc_clean_dispatcher','arc_clean_dispatcher_login')""",
    }
    def canonical(value):
        return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":"))
    def digest(value):
        return sha256(canonical(value).encode("utf-8")).hexdigest()
    previous=conn.scalar(sa.text("SHOW search_path"))
    conn.execute(sa.text("SELECT set_config('search_path','pg_catalog',true)"))
    try:
        objects={name:sorted([list(row) for row in conn.execute(sa.text(sql))],key=canonical)
                 for name,sql in sorted(queries.items())}
    finally:
        conn.execute(sa.text("SELECT set_config('search_path',:path,true)"),{"path":previous})
    payload={"format":"arc-fixture-security-manifest-v1","objects":objects}
    return {**payload,"sha256":digest(payload),
            "category_sha256":{k:digest(v) for k,v in objects.items()},
            "counts":{k:len(v) for k,v in objects.items()}}


def rehearse_security_manifest(fixture,marker,receipt):
    receipt["phase"]="security_manifest"
    with fixture.connect() as conn, fixture.connect() as observer:
        baseline=security_manifest(conn,marker)
        if security_manifest(observer,marker)!=baseline:
            raise RuntimeError("Independent security manifest differs")
        cases=(
            ("GRANT SELECT ON public.accounts TO arc_clean_runtime","relation_acl"),
            ("GRANT UPDATE (name) ON public.accounts TO arc_clean_runtime","column_acl"),
            ("GRANT USAGE ON SEQUENCE public.documents_id_seq TO arc_clean_runtime","relation_acl"),
            ("GRANT CREATE ON SCHEMA public TO arc_clean_runtime","schema_acl"),
            ("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO arc_clean_runtime","default_acl"),
        )
        for sql,category in cases:
            with conn.begin_nested() as drift:
                try:
                    conn.exec_driver_sql(sql)
                    changed=security_manifest(conn,marker)
                    if changed["sha256"]==baseline["sha256"] or changed["category_sha256"][category]==baseline["category_sha256"][category]:
                        raise RuntimeError("Security manifest missed ACL drift")
                finally:
                    if drift.is_active:
                        drift.rollback()
            if security_manifest(conn,marker)!=baseline:
                raise RuntimeError("Security manifest drift rollback mismatch")
        with conn.begin_nested() as drift:
            try:
                conn.exec_driver_sql("CREATE FUNCTION public.arc_ci_acl_probe() RETURNS integer LANGUAGE sql AS 'SELECT 1'")
                with_public=security_manifest(conn,marker)
                conn.exec_driver_sql("REVOKE EXECUTE ON FUNCTION public.arc_ci_acl_probe() FROM PUBLIC")
                restricted=security_manifest(conn,marker)
                if with_public["category_sha256"]["routine_acl"]==restricted["category_sha256"]["routine_acl"]:
                    raise RuntimeError("Function execute ACL drift not detected")
            finally:
                if drift.is_active:
                    drift.rollback()
        if security_manifest(conn,marker)!=baseline:
            raise RuntimeError("Routine ACL rollback mismatch")
        receipt["security_manifest_sha256"]=baseline["sha256"]
        receipt["security_manifest_counts"]=baseline["counts"]
        receipt["security_manifest_drift_cases_verified"]=6
        receipt["security_manifest_independent_read_verified"]=True
        receipt["security_manifest_verified"]=True
        return baseline


def runtime_permission_matrix(conn):
    """Effective permissions including PUBLIC, column grants and inheritance."""
    import sqlalchemy as sa
    queries={
        "tables":"""SELECT c.relname,v.privilege
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN (VALUES ('SELECT'),('INSERT'),('UPDATE'),('DELETE'),
                ('TRUNCATE'),('REFERENCES'),('TRIGGER'),('MAINTAIN')) v(privilege)
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
              AND has_table_privilege(current_user,c.oid,v.privilege)""",
        "columns":"""SELECT c.relname,a.attname,v.privilege
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
            CROSS JOIN (VALUES ('SELECT'),('INSERT'),('UPDATE'),('REFERENCES')) v(privilege)
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
              AND has_column_privilege(current_user,c.oid,a.attnum,v.privilege)""",
        "sequences":"""SELECT c.relname,v.privilege
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN (VALUES ('USAGE'),('SELECT'),('UPDATE')) v(privilege)
            WHERE n.nspname='public' AND c.relkind='S'
              AND has_sequence_privilege(current_user,c.oid,v.privilege)""",
        "routines":"""SELECT p.proname,pg_get_function_identity_arguments(p.oid)
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='public' AND has_function_privilege(current_user,p.oid,'EXECUTE')""",
        "environment":"""SELECT has_database_privilege(current_user,current_database(),'CONNECT'),
            has_database_privilege(current_user,current_database(),'CREATE'),
            has_database_privilege(current_user,current_database(),'TEMP'),
            has_schema_privilege(current_user,'public','USAGE'),
            has_schema_privilege(current_user,'public','CREATE'),
            pg_has_role(current_user,'arc_clean_runtime','USAGE'),
            pg_has_role(current_user,'arc_clean_owner','MEMBER')""",
        "grant_options":"""SELECT c.relname,v.privilege
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN (VALUES ('SELECT'),('INSERT'),('UPDATE'),('DELETE'),
                ('TRUNCATE'),('REFERENCES'),('TRIGGER'),('MAINTAIN')) v(privilege)
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
              AND has_table_privilege(current_user,c.oid,v.privilege || ' WITH GRANT OPTION')""",
    }
    return {name:sorted([list(row) for row in conn.execute(sa.text(sql))])
            for name,sql in queries.items()}


def rehearse_effective_runtime_matrix(fixture,marker,receipt):
    """Use a separate login against the clean fixture, never live credentials.

    Temporary committed grants are bounded by a finally cleanup. This is
    a minimal permission experiment, not the complete application role.
    """
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    login="arc_clean_login"
    url=sa.URL.create("postgresql+psycopg2",username=login,
        password="arc-clean-runtime-fixture-only",host=HOST,port=PORT,database=DATABASE)
    engine=sa.create_engine(url,poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    receipt["phase"]="effective_runtime_matrix"
    def identity(conn):
        row=conn.execute(sa.text("""SELECT current_database(),current_user,session_user,
            pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database'),
            r.rolcanlogin,r.rolsuper,r.rolcreatedb,r.rolcreaterole,r.rolreplication,r.rolbypassrls
            FROM pg_database d JOIN pg_roles r ON r.rolname=current_user
            WHERE d.datname=current_database()""")).one()
        if tuple(row)!=(DATABASE,login,login,OWNER,marker,True,False,False,False,False,False):
            raise RuntimeError("Runtime permission matrix login mismatch")
    def denied(conn,sql):
        try:
            with conn.begin_nested():
                conn.exec_driver_sql(sql)
        except DBAPIError as exc:
            if getattr(exc.orig,"pgcode",None)!="42501":
                raise
        else:
            raise RuntimeError("Runtime operation unexpectedly allowed")
    try:
        with fixture.connect() as owner:
            baseline_security=security_manifest(owner,marker)
        with engine.connect() as conn:
            identity(conn)
            baseline=runtime_permission_matrix(conn)
            if any(baseline[k] for k in ("tables","columns","sequences","routines","grant_options")):
                raise RuntimeError("Unexpected clean runtime privileges")
            if baseline["environment"]!=[[True,False,True,True,False,True,False]]:
                raise RuntimeError("Unexpected clean runtime environment")
            for sql in ("SELECT id FROM public.accounts LIMIT 1",
                        "SELECT id FROM public.users LIMIT 1",
                        "CREATE TABLE public.arc_ci_runtime_denied(id integer)",
                        "SET ROLE arc_clean_owner"):
                denied(conn,sql)
        grants_committed=False
        try:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql("GRANT SELECT ON public.accounts TO arc_clean_runtime")
                owner.exec_driver_sql("GRANT UPDATE (name) ON public.accounts TO arc_clean_runtime")
                owner.exec_driver_sql("GRANT USAGE ON SEQUENCE public.documents_id_seq TO arc_clean_runtime")
            grants_committed=True
            with engine.connect() as conn:
                identity(conn)
                matrix=runtime_permission_matrix(conn)
                if matrix["tables"]!=[["accounts","SELECT"]] or matrix["sequences"]!=[["documents_id_seq","USAGE"]]:
                    raise RuntimeError("Runtime inherited table or sequence grant mismatch")
                if matrix["routines"] or matrix["grant_options"] or matrix["environment"]!=baseline["environment"]:
                    raise RuntimeError("Runtime grant widened unrelated access")
                with fixture.connect() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    names=owner.execute(sa.text("""SELECT attname FROM pg_attribute
                        WHERE attrelid='public.accounts'::regclass AND attnum>0 AND NOT attisdropped""")).scalars().all()
                expected=sorted([["accounts",name,"SELECT"] for name in names]+[["accounts","name","UPDATE"]])
                if matrix["columns"]!=expected:
                    raise RuntimeError("Runtime effective column grant mismatch")
                conn.exec_driver_sql("SELECT id,name FROM public.accounts LIMIT 1")
                conn.exec_driver_sql("UPDATE public.accounts SET name=name WHERE false")
                if conn.scalar(sa.text("SELECT nextval('public.documents_id_seq')")) is None:
                    raise RuntimeError("Runtime sequence usage failed")
                for sql in ("UPDATE public.accounts SET code=code WHERE false",
                            "DELETE FROM public.accounts WHERE false",
                            "SELECT id FROM public.users LIMIT 1",
                            "ALTER TABLE public.accounts ADD COLUMN arc_ci_forbidden integer",
                            "CREATE TABLE public.arc_ci_runtime_denied(id integer)",
                            "SET ROLE arc_clean_owner"):
                    denied(conn,sql)
                receipt["runtime_matrix_granted_table_privileges"]=len(matrix["tables"])
                receipt["runtime_matrix_granted_column_privileges"]=len(matrix["columns"])
                receipt["runtime_matrix_granted_sequence_privileges"]=len(matrix["sequences"])
                conn.rollback()
        finally:
            if grants_committed:
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql("REVOKE SELECT ON public.accounts FROM arc_clean_runtime")
                    owner.exec_driver_sql("REVOKE UPDATE (name) ON public.accounts FROM arc_clean_runtime")
                    owner.exec_driver_sql("REVOKE USAGE ON SEQUENCE public.documents_id_seq FROM arc_clean_runtime")
        with engine.connect() as conn:
            identity(conn)
            if runtime_permission_matrix(conn)!=baseline:
                raise RuntimeError("Runtime effective grant cleanup mismatch")
            denied(conn,"SELECT id FROM public.accounts LIMIT 1")
        with fixture.connect() as owner:
            if security_manifest(owner,marker)!=baseline_security:
                raise RuntimeError("Runtime matrix changed security manifest")
    finally:
        engine.dispose()
    receipt["runtime_matrix_denials_verified"]=11
    receipt["runtime_matrix_allowed_operations_verified"]=3
    receipt["runtime_matrix_public_temp_allowed"]=True
    receipt["runtime_matrix_cleanup_verified"]=True
    receipt["runtime_matrix_verified"]=True
    receipt["runtime_matrix_full_application_role_verified"]=False
    receipt["runtime_matrix_live_neon_role_verified"]=False


def rehearse_notification_worker_contract(fixture,marker,tables,receipt):
    """Actual retry claim/recovery logic with a separate worker login; no delivery."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from unittest.mock import patch
    from adapters.db.models.user import User
    from adapters.db.models.notification import NotificationOutbox
    from app.services.notification_processor import NotificationProcessor
    receipt["phase"]="notification_worker_contract"
    table=NotificationOutbox.__table__
    url=sa.URL.create("postgresql+psycopg2",username="arc_clean_worker_login",
        password="arc-clean-worker-fixture-only",host=HOST,port=PORT,database=DATABASE)
    worker=sa.create_engine(url,poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    committed=False
    ids={}
    grants=("SELECT","UPDATE (status,next_attempt_at,error_message,updated_at)")
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            before=check_reference_rows(owner,tables)
            uid=owner.execute(sa.insert(User.__table__).values(
                first_name="CI",email="arc-worker@example.invalid",
                password_hash="not-a-login-hash",referral_code="arc-worker"
            ).returning(User.id)).scalar_one()
            now=datetime.utcnow()
            for name,status,due in (
                ("first","failed",now-timedelta(minutes=10)),
                ("second","failed",now-timedelta(minutes=5)),
                ("future","failed",now+timedelta(days=1)),
                ("pending","pending",None),
                ("interrupted","retrying",None),
            ):
                ids[name]=owner.execute(sa.insert(table).values(
                    user_id=uid,channel="inapp",event_key="ci.worker.fixture",
                    payload={"fixture":name},status=status,next_attempt_at=due
                ).returning(table.c.id)).scalar_one()
            for privilege in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON public.notification_outbox TO arc_clean_worker")
        committed=True
        with worker.connect() as conn:
            identity=conn.execute(sa.text("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database'),
                pg_has_role(current_user,'arc_clean_worker','USAGE'),
                pg_has_role(current_user,'arc_clean_owner','MEMBER'),
                pg_has_role(current_user,'arc_clean_runtime','MEMBER'),
                r.rolcanlogin,r.rolsuper,r.rolcreaterole,r.rolcreatedb,r.rolreplication,r.rolbypassrls
                FROM pg_database d JOIN pg_roles r ON r.rolname=current_user
                WHERE d.datname=current_database()""")).one()
            if tuple(identity)!=(DATABASE,"arc_clean_worker_login","arc_clean_worker_login",
                                 OWNER,marker,True,False,False,True,False,False,False,False,False):
                raise RuntimeError("Worker login identity mismatch")
            matrix=runtime_permission_matrix(conn)
            if matrix["tables"]!=[["notification_outbox","SELECT"]] or matrix["sequences"] or matrix["grant_options"] or matrix["routines"]:
                raise RuntimeError("Unexpected worker table privileges")
            if [r for r in matrix["columns"] if r[-1]=="UPDATE"]!=sorted(
                [["notification_outbox",c,"UPDATE"] for c in ("status","next_attempt_at","error_message","updated_at")]
            ):
                raise RuntimeError("Unexpected worker column privileges")
            for sql in ("SELECT id FROM public.users LIMIT 1",
                        "SELECT id FROM public.api_keys LIMIT 1",
                        "UPDATE public.notification_outbox SET payload=payload WHERE false",
                        "DELETE FROM public.notification_outbox WHERE false",
                        "INSERT INTO public.notification_outbox (id) VALUES (0)",
                        "CREATE TABLE public.arc_ci_worker_forbidden(id integer)",
                        "SET ROLE arc_clean_runtime",
                        "SET ROLE arc_clean_owner"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Forbidden worker operation allowed")
        # Block the earliest row using an independent owner session. The real
        # worker must skip it, commit the second claim, then see no due work.
        with patch("app.services.notification_processor.NotificationService") as mock_service:
            mock_service.return_value.send.side_effect=RuntimeError("CI ambiguous delivery")
            with fixture.connect() as blocker:
                check_fixture(blocker,marker,require_empty=False)
                blocker.execute(sa.select(table.c.id).where(table.c.id==ids["first"]).with_for_update()).one()
                with Session(worker,expire_on_commit=False) as session:
                    processor=NotificationProcessor(session)
                    claimed=processor.claim_due()
                    if claimed is None or claimed.id!=ids["second"] or claimed.status!="retrying":
                        raise RuntimeError("Worker SKIP LOCKED claim mismatch")
                    if processor.claim_due() is not None:
                        raise RuntimeError("Worker reclaimed interrupted or future item")
                with fixture.connect() as observer:
                    check_fixture(observer,marker,require_empty=False)
                    row=observer.execute(sa.select(table.c.status,table.c.next_attempt_at).where(table.c.id==ids["second"])).one()
                    if tuple(row)!=("retrying",None):
                        raise RuntimeError("Worker claim not committed before delivery")
                blocker.rollback()
            with Session(worker,expire_on_commit=False) as session:
                processor=NotificationProcessor(session)
                if processor.process_once()!=0 or processor.claim_due() is not None:
                    raise RuntimeError("Ambiguous worker retry unexpectedly reclaimed")
            if mock_service.return_value.send.call_count!=1:
                raise RuntimeError("Unexpected simulated delivery count")
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            rows={row.id:(row.status,row.next_attempt_at,row.error_message)
                  for row in observer.execute(sa.select(table.c.id,table.c.status,table.c.next_attempt_at,table.c.error_message))}
            if rows[ids["first"]]!=("review_required",None,"retry_delivery_unconfirmed") or rows[ids["second"]][0]!="retrying" or rows[ids["interrupted"]][0]!="retrying" or rows[ids["future"]][0]!="failed" or rows[ids["pending"]][0]!="pending":
                raise RuntimeError("Worker final state mismatch")
        receipt["worker_claim_skip_locked_verified"]=True
        receipt["worker_claim_committed_verified"]=True
        receipt["worker_ambiguous_delivery_review_verified"]=True
        receipt["worker_no_automatic_reclaim_verified"]=True
        receipt["worker_sql_denials_verified"]=8
        receipt["worker_simulated_send_calls"]=1
    finally:
        worker.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(table).where(table.c.id.in_(ids.values())))
                owner.execute(sa.delete(User.__table__).where(User.id==uid))
                for privilege in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON public.notification_outbox FROM arc_clean_worker")
                if check_reference_rows(owner,tables)!=before or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Worker fixture cleanup mismatch")
    receipt["worker_notification_claim_contract_verified"]=True
    receipt["worker_distinct_login_verified"]=True
    receipt["worker_grant_cleanup_verified"]=True
    receipt["worker_external_delivery_qualified"]=False
    receipt["worker_full_runtime_role_verified"]=False


def rehearse_crm_recovery_review_api(fixture,marker,ids,receipt):
    """Real auth and HTTP against a read-only recovery contract on a separate login."""
    import sqlalchemy as sa
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.exc import DBAPIError
    from unittest.mock import patch
    from secrets import token_hex
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from adapters.api.v1.arc_crm_recovery_candidate import router
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.business_permission import BusinessPermission
    from app.core.security import hash_api_key
    import adapters.db.session as db_session
    from arc_crm_reminder_recovery_draft import TABLE,RESERVE_FUNCTION

    receipt["phase"]="crm_recovery_review_api"
    bid,uid,_,_=ids["enabled"]
    other,other_uid,_,_=ids["disabled"]
    _,reader_uid,_,_=ids["missing"]
    keys={u:token_hex(32) for u in (uid,other_uid,reader_uid)}
    grants=[("SELECT","public."+n) for n in ("users","api_keys","businesses",
              "business_permissions","crm_reminder_dedup")]+[
              ("SELECT",TABLE),("UPDATE (last_used_at)","public.api_keys")]
    runtime=sa.create_engine(sa.URL.create("postgresql+psycopg2",username="arc_clean_login",
        password="arc-clean-runtime-fixture-only",host=HOST,port=PORT,database=DATABASE),
        poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    factory=sessionmaker(bind=runtime,autoflush=False,expire_on_commit=False)
    committed=False
    count=0
    connections=[]
    @sa.event.listens_for(runtime,"connect")
    def identity(raw,_):
        with raw.cursor() as cur:
            cur.execute("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database')
                FROM pg_database d WHERE d.datname=current_database()""")
            if tuple(cur.fetchone())!=(DATABASE,"arc_clean_login","arc_clean_login",OWNER,marker):
                raise RuntimeError("Recovery review login mismatch")
        raw.rollback()
        connections.append(True)
    def reject_owner(*args):
        raise RuntimeError("Recovery review attempted owner SQL")
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            for u,key in keys.items():
                owner.execute(sa.insert(ApiKey.__table__).values(user_id=u,key_hash=hash_api_key(key),key_type="session"))
            owner.execute(sa.insert(BusinessPermission.__table__).values(
                business_id=bid,user_id=reader_uid,business_permissions={"join":True,"crm":{"view":True}}))
            # Age one interrupted claim without changing production behavior:
            # fixture owner disables only the disposable transition guard
            # within this transaction, then restores it before any HTTP read.
            owner.exec_driver_sql(f"ALTER TABLE {TABLE} DISABLE TRIGGER arc_crm_recovery_transition_guard")
            owner.execute(sa.text(f"""UPDATE {TABLE} r SET claimed_at=now() AT TIME ZONE 'UTC'-interval '2 hours'
                FROM public.crm_reminder_dedup d WHERE d.id=r.dedup_id
                  AND d.business_id=:bid AND d.reminder_key='ci_recovery:interrupted'"""),{"bid":bid})
            owner.exec_driver_sql(f"ALTER TABLE {TABLE} ENABLE TRIGGER arc_crm_recovery_transition_guard")
            for privilege,target in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {target} TO arc_clean_runtime")
            expected=owner.execute(sa.text(f"""SELECT d.id,r.state FROM {TABLE} r
                JOIN public.crm_reminder_dedup d ON d.id=r.dedup_id
                WHERE d.business_id=:bid AND d.reminder_key IN ('ci_recovery:uncertain','ci_recovery:interrupted')
                ORDER BY d.id"""),{"bid":bid}).all()
            other_expected=owner.scalar(sa.text(f"""SELECT d.id FROM {TABLE} r
                JOIN public.crm_reminder_dedup d ON d.id=r.dedup_id
                WHERE d.business_id=:bid AND d.reminder_key='ci_recovery:other'"""),{"bid":other})
        committed=True
        with runtime.connect() as conn:
            for sql in (f"UPDATE {TABLE} SET state='review_required' WHERE false",
                        f"DELETE FROM {TABLE} WHERE false",
                        f"INSERT INTO {TABLE} (dedup_id) VALUES (0)",
                        "SELECT public.arc_crm_recovery_reserve_candidate(0,'lead',0,'ci')",
                        "INSERT INTO public.crm_reminder_dedup (id) VALUES (0)",
                        "SET ROLE arc_clean_worker"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Recovery API unauthorized SQL allowed")
        app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        app.include_router(router,prefix="/api/v1")
        def url(b):
            return f"/api/v1/crm/businesses/{b}/automation/recovery"
        def headers(u):
            return {"Authorization":"ApiKey "+keys[u],"Accept-Language":"fa","X-Calendar-Type":"gregorian"}
        def expect(response,status):
            nonlocal count
            if response.status_code!=status:
                receipt["crm_recovery_review_unexpected_http_status"]=response.status_code
                receipt["crm_recovery_review_expected_http_status"]=status
                raise RuntimeError("Recovery review HTTP mismatch")
            count+=1
            return response.json().get("data") if status==200 else None
        sa.event.listen(db_session.engine,"before_cursor_execute",reject_owner)
        try:
            with patch.object(db_session,"SessionLocal",factory),TestClient(app) as client:
                expect(client.get(url(bid)),401)
                expect(client.get(url(bid),headers=headers(reader_uid)),403)
                expect(client.get(url(other),headers=headers(uid)),403)
                expect(client.get(url(bid),headers=headers(other_uid)),403)
                all_rows=expect(client.get(url(bid),headers=headers(uid)),200)
                # More review-required rows may have been added by the
                # integrated delivery tests; require the two known cases.
                seen={r["dedup_id"]:r["status"] for r in all_rows["items"]}
                for ident,state in expected:
                    if seen.get(ident)!=("stale_claim" if state=="claimed" else state):
                        raise RuntimeError("Recovery review status or tenant filter mismatch")
                if other_expected in seen or any(set(r)!={"dedup_id","entity_type","entity_id","status","claimed_at","resolved_at"} for r in all_rows["items"]):
                    raise RuntimeError("Recovery review exposed unexpected data")
                data=expect(client.get(url(other),headers=headers(other_uid)),200)
                if [r["dedup_id"] for r in data["items"]]!=[other_expected]:
                    raise RuntimeError("Second business review mismatch")
                stale=expect(client.get(url(bid),headers=headers(uid),params={"status":"stale_claim"}),200)
                if [r["dedup_id"] for r in stale["items"]]!=[ident for ident,state in expected if state=="claimed"]:
                    raise RuntimeError("Stale claim filter mismatch")
                review=expect(client.get(url(bid),headers=headers(uid),params={"status":"review_required"}),200)
                if not review["items"] or any(r["status"]!="review_required" for r in review["items"]):
                    raise RuntimeError("Review-required filter mismatch")
                page=expect(client.get(url(bid),headers=headers(uid),params={"limit":1}),200)
                if not page["has_more"] or page["next_after_id"]!=page["items"][0]["dedup_id"]:
                    raise RuntimeError("Recovery cursor missing")
                next_page=expect(client.get(url(bid),headers=headers(uid),
                    params={"after_id":page["next_after_id"],"limit":100}),200)
                if [r["dedup_id"] for r in page["items"]+next_page["items"]]!=list(seen):
                    raise RuntimeError("Recovery pagination mismatch")
                for params in ({"limit":101},{"stale_minutes":0},{"status":"reported_success"},{"after_id":-1}):
                    expect(client.get(url(bid),headers=headers(uid),params=params),422)
                expect(client.post(url(bid),headers=headers(uid)),405)
        finally:
            sa.event.remove(db_session.engine,"before_cursor_execute",reject_owner)
        # Fail closed when read access is revoked; unauthorized callers
        # continue to receive 403 instead of schema availability details.
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.exec_driver_sql(f"REVOKE SELECT ON {TABLE} FROM arc_clean_runtime")
        with patch.object(db_session,"SessionLocal",factory),TestClient(app) as client:
            expect(client.get(url(bid),headers=headers(uid)),503)
            expect(client.get(url(bid),headers=headers(reader_uid)),403)
        receipt["crm_recovery_review_http_cases_verified"]=count
        receipt["crm_recovery_review_sql_denials_verified"]=6
        receipt["crm_recovery_review_independent_connections"]=len(connections)
        receipt["crm_recovery_review_owner_only_verified"]=True
        receipt["crm_recovery_review_pagination_verified"]=True
        receipt["crm_recovery_review_redaction_verified"]=True
    finally:
        runtime.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(ApiKey.__table__).where(ApiKey.user_id.in_(list(keys))))
                owner.execute(sa.delete(BusinessPermission.__table__).where(
                    BusinessPermission.business_id==bid,BusinessPermission.user_id==reader_uid))
                for privilege,target in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {target} FROM arc_clean_runtime")
                if security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Recovery API privilege cleanup mismatch")
    receipt["crm_recovery_review_api_verified"]=True
    receipt["crm_recovery_review_production_router_mounted"]=False
    receipt["crm_recovery_review_database_rls_verified"]=False


def rehearse_crm_recovery_candidate(fixture,marker,worker,ids,receipt):
    """Exercise the separate draft ledger with committed restricted sessions."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from datetime import datetime,timedelta,timezone
    from sqlalchemy.orm import Session
    from unittest.mock import patch
    from types import SimpleNamespace
    import arc_crm_reminder_recovery_draft as recovery
    from arc_crm_reminder_recovery_draft import (TABLE,reserve,record_report,
        review_candidates,GUARD_FUNCTION,RESERVE_FUNCTION,FIXTURE_ROLE_MAPPING,upgrade_recovery_candidate,
        downgrade_recovery_candidate)
    from alembic.operations import Operations
    from alembic.migration import MigrationContext
    def operations(conn):
        return Operations(MigrationContext.configure(conn))
    def expect_refusal(conn, action, reason):
        try:
            with conn.begin_nested():
                action()
        except RuntimeError as exc:
            if reason not in str(exc):
                raise
        else:
            raise RuntimeError("Recovery migration refusal not enforced: "+reason)
    from app.services import crm_automation_service as service
    receipt["phase"]="crm_recovery_candidate"
    bid,uid,lead,task=ids["enabled"]
    other_bid,_,other_lead,_=ids["disabled"]
    created=False
    message=dict(user_id=uid,event_key="crm.follow_up_due",title="CI",message="CI",
                 business_id=bid,entity_type="lead",entity_id=lead)
    with Session(worker,autoflush=False,expire_on_commit=False) as session:
        with patch.object(service,"_notify") as notify:
            try:
                service._dispatch_reminder(session,reminder_key="ci_recovery:missing_schema",
                                           recovery=recovery,**message)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="42883":
                    raise
            else:
                raise RuntimeError("Missing ledger did not fail closed")
            if notify.called:
                raise RuntimeError("Dispatch occurred without recovery ledger")
    with fixture.connect() as observer:
        check_fixture(observer,marker,require_empty=False)
        if observer.scalar(sa.text("""SELECT count(*) FROM public.crm_reminder_dedup
                WHERE business_id=:bid AND reminder_key='ci_recovery:missing_schema'"""),{"bid":bid}):
            raise RuntimeError("Missing ledger left orphan claim")
    receipt["crm_recovery_missing_schema_fail_closed_verified"]=True
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            schema_before=schema_manifest(owner)
            security_before=security_manifest(owner,marker)
            legacy=owner.execute(sa.text("""SELECT id,entity_type,entity_id,reminder_key
                FROM public.crm_reminder_dedup WHERE business_id=:bid ORDER BY id LIMIT 1"""),
                {"bid":bid}).one()
            if owner.scalar(sa.text("SELECT to_regclass(:name)"),{"name":TABLE}) is not None:
                raise RuntimeError("Unexpected recovery candidate table")
            op=operations(owner)
            expect_refusal(owner,lambda:upgrade_recovery_candidate(op,release_role_mapping={}),
                           "Explicit fixture recovery role mapping")
            # Inject a failure after successful installation, then roll back
            # the entire savepoint, including trigger and column grants.
            with owner.begin_nested() as tx:
                upgrade_recovery_candidate(op,release_role_mapping=FIXTURE_ROLE_MAPPING)
                tx.rollback()
            if schema_manifest(owner)!=schema_before or security_manifest(owner,marker)!=security_before:
                raise RuntimeError("Recovery upgrade rollback mismatch")
            empty_receipt=upgrade_recovery_candidate(op,release_role_mapping=FIXTURE_ROLE_MAPPING)
            expect_refusal(owner,lambda:upgrade_recovery_candidate(op,release_role_mapping=FIXTURE_ROLE_MAPPING),
                           "objects must be absent")
            # Mutate actual catalog state without changing the expected receipt.
            for sql in (f"ALTER TABLE {TABLE} DISABLE TRIGGER arc_crm_recovery_transition_guard",
                        f"GRANT UPDATE (resolved_at) ON {TABLE} TO arc_clean_worker",
                        f"GRANT EXECUTE ON FUNCTION {RESERVE_FUNCTION} TO PUBLIC"):
                with owner.begin_nested() as drift:
                    owner.exec_driver_sql(sql)
                    expect_refusal(owner,lambda:downgrade_recovery_candidate(op,
                        release_role_mapping=FIXTURE_ROLE_MAPPING,upgrade_receipt=empty_receipt),
                        "catalog or ACL drift")
                    drift.rollback()
            # Test rollback of successful downgrade, then a true round trip.
            with owner.begin_nested() as tx:
                downgrade_recovery_candidate(op,release_role_mapping=FIXTURE_ROLE_MAPPING,
                                             upgrade_receipt=empty_receipt)
                tx.rollback()
            if owner.scalar(sa.text("SELECT to_regclass(:name)"),{"name":TABLE}) is None:
                raise RuntimeError("Recovery downgrade rollback lost table")
            downgrade_recovery_candidate(op,release_role_mapping=FIXTURE_ROLE_MAPPING,
                                         upgrade_receipt=empty_receipt)
            if schema_manifest(owner)!=schema_before or security_manifest(owner,marker)!=security_before:
                raise RuntimeError("Recovery empty downgrade baseline mismatch")
            upgrade_receipt=upgrade_recovery_candidate(op,release_role_mapping=FIXTURE_ROLE_MAPPING)
            receipt["crm_recovery_migration_empty_roundtrip_verified"]=True
            receipt["crm_recovery_migration_upgrade_rollback_verified"]=True
            receipt["crm_recovery_migration_downgrade_rollback_verified"]=True
            receipt["crm_recovery_migration_drift_refusals_verified"]=3
            receipt["crm_recovery_migration_preflight_refusals_verified"]=2
        created=True
        with worker.connect() as conn:
            identity=conn.execute(sa.text("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database')
                FROM pg_database d WHERE d.datname=current_database()""")).one()
            if tuple(identity)!=(DATABASE,"arc_clean_worker_login","arc_clean_worker_login",OWNER,marker):
                raise RuntimeError("Unexpected recovery worker identity")
            if conn.scalar(sa.text("SELECT has_function_privilege(current_user,:name,'EXECUTE')"),
                           {"name":GUARD_FUNCTION}) is not False:
                raise RuntimeError("Worker can directly execute recovery trigger function")
            conn.rollback()
            with conn.begin():
                try:
                    with conn.begin_nested():
                        conn.execute(sa.text(f"INSERT INTO {TABLE} (dedup_id) VALUES (:id)"),
                                     {"id":legacy.id})
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Worker attached recovery ledger to historical claim")
                for bad in ((0,"lead",lead,"ci_recovery:bad"),
                            (bid,"unknown",lead,"ci_recovery:bad"),
                            (bid,"lead",0,"ci_recovery:bad"),
                            (bid,"lead",lead," "),
                            (bid,"lead",lead,"x"*256)):
                    try:
                        with conn.begin_nested():
                            reserve(conn,*bad)
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="22023":
                            raise
                    else:
                        raise RuntimeError("Invalid reservation identity accepted")
            receipt["crm_recovery_direct_legacy_attachment_denied_verified"]=True
            receipt["crm_recovery_invalid_reservations_refused"]=5
            with conn.begin():
                if reserve(conn,bid,legacy.entity_type,legacy.entity_id,legacy.reminder_key) is not None:
                    raise RuntimeError("Historical claim reclaimed")
                keys={}
                for key in ("success","uncertain","interrupted"):
                    keys[key]=reserve(conn,bid,"lead",lead,"ci_recovery:"+key)
                    if keys[key] is None:
                        raise RuntimeError("New recovery reservation refused")
                other=reserve(conn,other_bid,"lead",other_lead,"ci_recovery:other")
                if other is None:
                    raise RuntimeError("Second business reservation refused")
            # Independent observation of the committed claims before reporting.
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                rows=observer.execute(sa.text(f"SELECT dedup_id,state FROM {TABLE} ORDER BY dedup_id")).all()
                if dict(rows)!={i:"claimed" for i in [*keys.values(),other]}:
                    raise RuntimeError("Committed recovery reservations not visible")
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                expect_refusal(owner,lambda:downgrade_recovery_candidate(operations(owner),
                    release_role_mapping=FIXTURE_ROLE_MAPPING,upgrade_receipt=upgrade_receipt),
                    "history exists")
                if owner.scalar(sa.text(f"SELECT count(*) FROM {TABLE}"))!=4:
                    raise RuntimeError("Refused downgrade changed recovery history")
            receipt["crm_recovery_migration_nonempty_refusal_verified"]=True
            with conn.begin():
                if reserve(conn,bid,"lead",lead,"ci_recovery:success") is not None:
                    raise RuntimeError("Duplicate recovery claim acquired")
                if not record_report(conn,keys["success"],reported_success=True):
                    raise RuntimeError("Success report refused")
                if not record_report(conn,keys["uncertain"],reported_success=False):
                    raise RuntimeError("Uncertain report refused")
                if not record_report(conn,other,reported_success=False):
                    raise RuntimeError("Other business report refused")
                if record_report(conn,keys["success"],reported_success=False):
                    raise RuntimeError("Terminal success report overwritten")
                if record_report(conn,keys["uncertain"],reported_success=True):
                    raise RuntimeError("Review report overwritten")
                # These statements deliberately bypass the Python transition helper.
                probes=(
                    (f"UPDATE {TABLE} SET state='review_required' WHERE dedup_id=:id",keys["success"],"23514"),
                    (f"UPDATE {TABLE} SET state='reported_success' WHERE dedup_id=:id",keys["uncertain"],"23514"),
                    (f"UPDATE {TABLE} SET state='claimed' WHERE dedup_id=:id",keys["success"],"23514"),
                    (f"UPDATE {TABLE} SET state='claimed' WHERE dedup_id=:id",keys["interrupted"],"23514"),
                    (f"UPDATE {TABLE} SET state='invalid' WHERE dedup_id=:id",keys["interrupted"],"23514"),
                    (f"UPDATE {TABLE} SET state=NULL WHERE dedup_id=:id",keys["interrupted"],"23514"),
                    (f"UPDATE {TABLE} SET resolved_at=now() WHERE dedup_id=:id",keys["success"],"42501"),
                    (f"INSERT INTO {TABLE} (dedup_id,state) VALUES (:id,'reported_success')",legacy.id,"42501"),
                    (f"ALTER TABLE {TABLE} DISABLE TRIGGER arc_crm_recovery_transition_guard",None,"42501"),
                )
                for sql,ident,code in probes:
                    try:
                        with conn.begin_nested():
                            conn.execute(sa.text(sql),{"id":ident} if ident is not None else {})
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!=code:
                            raise
                    else:
                        raise RuntimeError("Direct SQL recovery guard bypassed")
                states={r.dedup_id:(r.state,r.claimed_at,r.resolved_at) for r in conn.execute(
                    sa.text(f"SELECT dedup_id,state,claimed_at,resolved_at FROM {TABLE}"))}
                for key,state in (("success","reported_success"),("uncertain","review_required"),
                                  ("interrupted","claimed")):
                    actual,claimed,resolved=states[keys[key]]
                    if actual!=state or (state=="claimed")!=(resolved is None) or (
                        resolved is not None and resolved<claimed
                    ):
                        raise RuntimeError("Database guard state or timestamp mismatch")
            with fixture.connect() as owner:
                check_fixture(owner,marker,require_empty=False)
                # Even the owner cannot insert an initially terminal row
                # through ordinary DML while the trigger remains installed.
                try:
                    with owner.begin_nested():
                        owner.execute(sa.text(f"""INSERT INTO {TABLE} (dedup_id,state,resolved_at)
                            VALUES (:id,'reported_success',now())"""),{"id":legacy.id})
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="23514":
                        raise
                else:
                    raise RuntimeError("Initial terminal recovery insert was accepted")
            receipt["crm_recovery_database_transition_refusals_verified"]=10
            receipt["crm_recovery_server_timestamps_verified"]=True
            receipt["crm_recovery_trigger_execute_denied_verified"]=True
            with conn.begin():
                now=datetime.now(timezone.utc).replace(tzinfo=None)
                review=review_candidates(conn,bid,now+timedelta(minutes=1))
                if {r["dedup_id"]:r["state"] for r in review}!={
                    keys["uncertain"]:"review_required",keys["interrupted"]:"claimed"
                }:
                    raise RuntimeError("Recovery review inventory mismatch")
                fresh=review_candidates(conn,bid,now-timedelta(days=1))
                if [r["dedup_id"] for r in fresh]!=[keys["uncertain"]]:
                    raise RuntimeError("Fresh claim incorrectly classified as stale")
                if [r["dedup_id"] for r in review_candidates(conn,other_bid,now)]!=[other]:
                    raise RuntimeError("Recovery review business scope mismatch")
                if len(review_candidates(conn,bid,now+timedelta(minutes=1),limit=1))!=1:
                    raise RuntimeError("Recovery review limit ignored")
                for sql in (f"DELETE FROM {TABLE} WHERE false",
                            f"UPDATE {TABLE} SET claimed_at=now() WHERE false",
                            "DELETE FROM public.crm_reminder_dedup WHERE false"):
                    try:
                        with conn.begin_nested():
                            conn.exec_driver_sql(sql)
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="42501":
                            raise
                    else:
                        raise RuntimeError("Recovery worker unauthorized write allowed")
            # Simulate transaction interruption between reserve and commit.
            tx=conn.begin()
            rolled=reserve(conn,bid,"lead",lead,"ci_recovery:rollback")
            if rolled is None:
                raise RuntimeError("Rollback probe claim refused")
            tx.rollback()
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                if observer.scalar(sa.text("SELECT count(*) FROM public.crm_reminder_dedup WHERE id=:id"),{"id":rolled}) or observer.scalar(sa.text(f"SELECT count(*) FROM {TABLE} WHERE dedup_id=:id"),{"id":rolled}):
                    raise RuntimeError("Partial reservation survived rollback")
            # Exercise the real reminder job, not just the ledger helpers.
            # Advance fixture due timestamps to create distinct reminder keys.
            due=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(minutes=2)
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.text("UPDATE public.crm_leads SET next_follow_up_at=:due WHERE id=:id"),
                              {"due":due,"id":lead})
                owner.execute(sa.text("UPDATE public.crm_activities SET due_at=:due WHERE id=:id"),
                              {"due":due,"id":task})
            observed_claims=[]
            def sender(db,**kwargs):
                prefix="task_overdue:" if kwargs["entity_type"]=="activity" else "follow_up:"
                with fixture.connect() as observer:
                    check_fixture(observer,marker,require_empty=False)
                    state=observer.scalar(sa.text(f"""SELECT r.state FROM {TABLE} r
                        JOIN public.crm_reminder_dedup d ON d.id=r.dedup_id
                        WHERE d.business_id=:bid AND d.entity_type=:kind AND
                        d.entity_id=:id AND d.reminder_key=:key"""),
                        {"bid":bid,"kind":kwargs["entity_type"],"id":kwargs["entity_id"],
                         "key":prefix+due.isoformat()})
                    if state!="claimed":
                        raise RuntimeError("Dispatch preceded committed recovery claim")
                observed_claims.append(kwargs["entity_type"])
                return kwargs["entity_type"]=="lead"
            with patch.object(service,"_notify",side_effect=sender) as notify:
                with Session(worker,autoflush=False,expire_on_commit=False) as session:
                    if service.process_follow_up_reminders(session,recovery=recovery)!={"follow_up":1,"task_overdue":0,"sla_breach":0}:
                        raise RuntimeError("Recovery integrated reminder stats mismatch")
                    if service.process_follow_up_reminders(session,recovery=recovery)!={"follow_up":0,"task_overdue":0,"sla_breach":0}:
                        raise RuntimeError("Integrated recovery repeated dispatch")
                if notify.call_count!=2 or sorted(observed_claims)!=["activity","lead"]:
                    raise RuntimeError("Unexpected integrated recovery dispatch or missing committed claim")
            # Simulate a sender success followed by a failed outcome write.
            def fail_report(*args,**kwargs):
                raise RuntimeError("CI outcome write failure")
            failing=SimpleNamespace(reserve=reserve,record_report=fail_report)
            with patch.object(service,"_notify",return_value=True) as notify:
                with Session(worker,autoflush=False,expire_on_commit=False) as session:
                    try:
                        service._dispatch_reminder(session,reminder_key="ci_recovery:report_failure",
                                                   recovery=failing,**message)
                    except RuntimeError as exc:
                        if str(exc)!="CI outcome write failure":
                            raise
                    else:
                        raise RuntimeError("Outcome failure not surfaced")
                    if service._dispatch_reminder(session,reminder_key="ci_recovery:report_failure",
                                                  recovery=recovery,**message):
                        raise RuntimeError("Failed outcome triggered redispatch")
                if notify.call_count!=1:
                    raise RuntimeError("Outcome failure dispatch count mismatch")
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                outcomes=dict(observer.execute(sa.text(f"""SELECT d.reminder_key,r.state FROM {TABLE} r
                    JOIN public.crm_reminder_dedup d ON d.id=r.dedup_id
                    WHERE d.business_id=:bid"""),{"bid":bid}).all())
                for key,state in (("follow_up:"+due.isoformat(),"reported_success"),
                                  ("task_overdue:"+due.isoformat(),"review_required"),
                                  ("ci_recovery:report_failure","claimed")):
                    if outcomes.get(key)!=state:
                        raise RuntimeError("Integrated recovery persisted outcome mismatch")
            receipt["crm_recovery_application_dispatch_cases_verified"]=3
            receipt["crm_recovery_application_no_redispatch_verified"]=True
            receipt["crm_recovery_report_failure_retained_verified"]=True
            rehearse_crm_recovery_review_api(fixture,marker,ids,receipt)
            # A failed ledger insert must also roll back its dedup reservation.
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"ALTER TABLE {TABLE} ADD CONSTRAINT arc_ci_recovery_insert_failure CHECK (false) NOT VALID")
            try:
                with conn.begin():
                    reserve(conn,bid,"lead",lead,"ci_recovery:ledger_failure")
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23514":
                    raise
            else:
                raise RuntimeError("Reservation succeeded despite ledger constraint failure")
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                if observer.scalar(sa.text("""SELECT count(*) FROM public.crm_reminder_dedup
                    WHERE business_id=:bid AND reminder_key='ci_recovery:ledger_failure'"""),{"bid":bid}):
                    raise RuntimeError("Orphan reservation survived ledger failure")
        receipt["crm_recovery_committed_claims_verified"]=4
        receipt["crm_recovery_legacy_claim_preserved_verified"]=True
        receipt["crm_recovery_duplicate_claim_refused_verified"]=True
        receipt["crm_recovery_terminal_report_immutable_verified"]=True
        receipt["crm_recovery_stale_and_uncertain_review_verified"]=True
        receipt["crm_recovery_business_filter_verified"]=True
        receipt["crm_recovery_rollback_verified"]=True
        receipt["crm_recovery_ledger_failure_rollback_verified"]=True
        receipt["crm_recovery_sql_denials_verified"]=3
    finally:
        if created:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP FUNCTION {RESERVE_FUNCTION}")
                owner.exec_driver_sql(f"DROP TABLE {TABLE}")
                owner.exec_driver_sql(f"DROP FUNCTION {GUARD_FUNCTION}")
                owner.execute(sa.text("""DELETE FROM public.crm_reminder_dedup
                    WHERE business_id IN (:bid,:other) AND (reminder_key LIKE 'ci_recovery:%'
                        OR reminder_key IN (:follow,:task))"""),
                    {"bid":bid,"other":other_bid,"follow":"follow_up:"+due.isoformat() if "due" in locals() else "",
                     "task":"task_overdue:"+due.isoformat() if "due" in locals() else ""})
                if schema_manifest(owner)!=schema_before or security_manifest(owner,marker)!=security_before:
                    raise RuntimeError("Recovery draft schema or privilege cleanup mismatch")
    receipt["crm_recovery_candidate_verified"]=True
    receipt["crm_recovery_restricted_reservation_verified"]=True
    receipt["crm_recovery_database_tenant_authorization_verified"]=False
    receipt["crm_recovery_migration_rehearsal_verified"]=True
    receipt["crm_recovery_migration_active_graph_unchanged"]=True
    receipt["crm_recovery_migration_live_authorized"]=False
    receipt["crm_recovery_database_transition_guard_verified"]=True
    receipt["crm_recovery_candidate_cleanup_verified"]=True
    receipt["crm_recovery_application_wired"]=True
    receipt["crm_recovery_default_activation"]=False
    receipt["crm_recovery_live_delivery_verified"]=False
    receipt["crm_recovery_automatic_retry_authorized"]=False


def rehearse_notification_sequence_candidate(fixture,marker,worker,ids,receipt):
    """Exercise only the opt-in lead notification action, with real committed claims."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from datetime import datetime,timedelta
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from unittest.mock import patch
    from adapters.db.models.crm import CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,CrmReminderDedup
    from app.services import crm_automation_service as service
    receipt["phase"]="crm_notification_sequence_candidate"
    bid,uid,lead,_=ids["enabled"]
    other_bid,_,_,_=ids["disabled"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    grants=[("SELECT","public.crm_sequences"),
            ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments")]
    seq_ids=[]
    enrollments={}
    committed=False
    now=datetime.utcnow()
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            for label,action,second,due in (
                ("success","notify_assignee",True,now-timedelta(minutes=1)),
                ("uncertain","notify_assignee",False,now-timedelta(minutes=1)),
                ("write_failure","notify_assignee",False,now-timedelta(minutes=1)),
                ("unsupported","send_sms",False,now-timedelta(minutes=1)),
                ("future","notify_assignee",False,now+timedelta(days=1)),
                ("cancel_before","notify_assignee",True,now-timedelta(minutes=1)),
                ("cancel_success","notify_assignee",True,now-timedelta(minutes=1)),
                ("cancel_uncertain","notify_assignee",True,now-timedelta(minutes=1)),
                ("cancel_crash","notify_assignee",True,now-timedelta(minutes=1)),
                ("cancel_policy","notify_assignee",True,now-timedelta(minutes=1)),
                ("cancel_later","notify_assignee",True,now+timedelta(days=1)),
            ):
                sid=owner.execute(sa.insert(seq).values(business_id=bid,name="CI sequence "+label,
                    is_active=True,stop_on_reply=label!="cancel_policy").returning(seq.c.id)).scalar_one()
                seq_ids.append(sid)
                owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                    action_type=action,action_config={"title":"CI "+label,"message":"CI"}))
                if second:
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=2,delay_hours=24,
                        action_type="notify_assignee",action_config={"title":"CI next","message":"CI"}))
                enrollments[label]=owner.execute(sa.insert(enr).values(business_id=bid,sequence_id=sid,
                    entity_type="lead",entity_id=lead,status="candidate_ready" if label=="success" else "active",current_step_order=0,
                    next_run_at=due).returning(enr.c.id)).scalar_one()
            for privilege,target in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {target} TO arc_clean_worker")
        committed=True
        def tick(label,business=bid):
            with Session(worker,autoflush=False,expire_on_commit=False) as db:
                if label=="success":
                    return service.tick_one_sequence_candidate(db,business_id=business,
                        enrollment_id=enrollments[label],
                        notify_dispatch=lambda payload: service._notify(db,**payload),
                        sms_dispatch=lambda *_: False)
                return service.tick_notification_sequence_candidate(db,business_id=business,
                    enrollment_id=enrollments[label])
        def cancel(label,when="manual",business=bid,entity=lead):
            with Session(worker,autoflush=False,expire_on_commit=False) as db:
                return service.cancel_sequence_candidate(db,business_id=business,
                    enrollment_id=enrollments[label],entity_type="lead",entity_id=entity,when=when)
        def snapshot(label):
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                row=observer.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,
                    enr.c.last_error,enr.c.completed_at).where(enr.c.id==enrollments[label])).one()
                claims=observer.scalar(sa.select(sa.func.count()).select_from(dedup).where(
                    dedup.c.business_id==bid,dedup.c.entity_type=="lead",dedup.c.entity_id==lead,
                    dedup.c.reminder_key==f"seq_notify:{enrollments[label]}:1"))
                return row,claims
        with worker.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_worker_login":
                raise RuntimeError("Sequence candidate worker login mismatch")
            for sql in ("UPDATE public.crm_sequence_enrollments SET entity_id=0 WHERE false",
                        "UPDATE public.crm_sequence_steps SET action_type='send_sms' WHERE false",
                        "DELETE FROM public.crm_reminder_dedup WHERE false"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Sequence candidate unauthorized write allowed")
        with patch.object(service,"_notify") as notify:
            with fixture.connect() as blocker:
                check_fixture(blocker,marker,require_empty=False)
                blocker.execute(sa.select(enr.c.id).where(enr.c.id==enrollments["success"]).with_for_update()).one()
                if tick("success")!="not_due_or_locked":
                    raise RuntimeError("Sequence candidate did not skip locked enrollment")
                blocker.rollback()
            if tick("success",other_bid)!="not_due_or_locked" or tick("future")!="not_due_or_locked":
                raise RuntimeError("Sequence candidate ignored tenant or due scope")
            if tick("unsupported")!="unsupported_or_ineligible" or notify.called:
                raise RuntimeError("Unsupported action dispatched")
        entered=Event()
        release=Event()
        def sender(db,**kw):
            row,claims=snapshot("success")
            if row.status!="processing" or row.current_step_order!=0 or row.next_run_at is not None or claims!=1:
                raise RuntimeError("Sequence claim not committed before dispatch")
            if kw["business_id"]!=bid or kw["user_id"]!=uid or kw["entity_id"]!=lead:
                raise RuntimeError("Sequence recipient scope mismatch")
            entered.set()
            if not release.wait(15):
                raise RuntimeError("Sequence test release timeout")
            return True
        with patch.object(service,"_notify",side_effect=sender) as notify:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(tick,"success")
                try:
                    if not entered.wait(15):
                        raise RuntimeError("First sequence worker did not enter sender")
                    if pool.submit(tick,"success").result(timeout=15)!="not_due_or_locked":
                        raise RuntimeError("Second worker reclaimed sequence")
                finally:
                    release.set()
                if first.result(timeout=15)!="reported_success":
                    raise RuntimeError("Sequence success outcome mismatch")
            if notify.call_count!=1 or tick("success")!="not_due_or_locked":
                raise RuntimeError("Sequence duplicate or early dispatch")
        row,claims=snapshot("success")
        if row.status!="candidate_ready" or row.current_step_order!=1 or row.next_run_at<=now+timedelta(hours=23) or claims!=1:
            raise RuntimeError("Sequence next step scheduling mismatch")
        with patch.object(service,"_notify",return_value=False) as notify:
            if tick("uncertain")!="review_required" or tick("uncertain")!="not_due_or_locked" or notify.call_count!=1:
                raise RuntimeError("Ambiguous sequence was redispatched")
        row,claims=snapshot("uncertain")
        if row.status!="review_required" or row.current_step_order!=0 or row.next_run_at is not None or claims!=1:
            raise RuntimeError("Ambiguous sequence state mismatch")
        # Fail only the final write, after the claim and simulated successful
        # sender have committed. A durable processing row must survive.
        def fail_outcome(db,**kw):
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                    ADD CONSTRAINT arc_ci_sequence_outcome_failure CHECK (status<>'completed') NOT VALID""")
            return True
        try:
            with patch.object(service,"_notify",side_effect=fail_outcome) as notify:
                try:
                    tick("write_failure")
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="23514":
                        raise
                else:
                    raise RuntimeError("Sequence outcome failure not surfaced")
                if tick("write_failure")!="not_due_or_locked" or notify.call_count!=1:
                    raise RuntimeError("Sequence outcome failure caused redispatch")
        finally:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                    DROP CONSTRAINT IF EXISTS arc_ci_sequence_outcome_failure""")
        row,claims=snapshot("write_failure")
        if row.status!="processing" or row.current_step_order!=0 or row.next_run_at is not None or claims!=1:
            raise RuntimeError("Sequence durable claim lost after outcome failure")
        # Cancellation before dispatch commits must prevent all notification effects.
        with patch.object(service,"_notify") as notify:
            with fixture.connect() as blocker:
                check_fixture(blocker,marker,require_empty=False)
                blocker.execute(sa.select(enr.c.id).where(enr.c.id==enrollments["cancel_before"]).with_for_update()).one()
                if cancel("cancel_before")!="not_cancellable_or_locked":
                    raise RuntimeError("Cancellation waited on a locked enrollment")
                blocker.rollback()
            if (cancel("cancel_before",business=other_bid)!="not_cancellable_or_locked"
                    or cancel("cancel_before",entity=lead+1000000)!="not_cancellable_or_locked"):
                raise RuntimeError("Cancellation tenant or entity scope bypass")
            if cancel("cancel_policy","reply")!="policy_disabled":
                raise RuntimeError("Reply stop policy bypass")
            row,claims=snapshot("cancel_policy")
            if row.status!="active" or row.last_error is not None or claims:
                raise RuntimeError("Disabled cancellation mutated enrollment")
            if (cancel("cancel_before","reply")!="cancelled"
                    or cancel("cancel_before")!="not_cancellable_or_locked"
                    or tick("cancel_before")!="not_due_or_locked"
                    or cancel("cancel_later")!="cancelled"
                    or tick("cancel_later")!="not_due_or_locked"
                    or cancel("cancel_policy")!="cancelled" or notify.called):
                raise RuntimeError("Cancellation before claim failed")
        row,claims=snapshot("cancel_before")
        if (row.status!="cancelled" or row.current_step_order!=0 or row.next_run_at is not None
                or row.last_error!="customer_reply" or row.completed_at is None or claims):
            raise RuntimeError("Pre-claim cancellation state mismatch")
        # A committed dispatch claim is irrevocable. Stop subsequent steps,
        # but preserve the truth of the in-flight outcome.
        for label,ok in (("cancel_success",True),("cancel_uncertain",False)):
            entered=Event()
            release=Event()
            def cancel_sender(db,**kw):
                entered.set()
                if not release.wait(15):
                    raise RuntimeError("Cancellation callback release timeout")
                return ok
            with patch.object(service,"_notify",side_effect=cancel_sender) as notify:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first=pool.submit(tick,label)
                    try:
                        if not entered.wait(15):
                            raise RuntimeError("Cancellation callback not entered")
                        if (pool.submit(cancel,label,"reply").result(timeout=15)!="cancel_requested"
                                or cancel(label)!="already_requested"):
                            raise RuntimeError("In-flight cancellation was not recorded once")
                        row,claims=snapshot(label)
                        if (row.status!="processing" or row.current_step_order!=0
                                or row.last_error!="cancel_requested:customer_reply"
                                or row.next_run_at is not None or claims!=1):
                            raise RuntimeError("Cancellation lost processing claim")
                        if tick(label)!="not_due_or_locked":
                            raise RuntimeError("Cancelled in-flight claim replayed")
                    finally:
                        release.set()
                    expected="cancelled_after_dispatch" if ok else "review_required"
                    if first.result(timeout=15)!=expected:
                        raise RuntimeError("Cancellation outcome mismatch")
                if notify.call_count!=1 or tick(label)!="not_due_or_locked":
                    raise RuntimeError("Cancelled enrollment dispatched twice")
            row,claims=snapshot(label)
            if (row.status!=("cancelled" if ok else "review_required")
                    or row.current_step_order!=(1 if ok else 0)
                    or row.next_run_at is not None or claims!=1
                    or row.last_error!=("customer_reply" if ok else
                        "notification_outcome_unconfirmed_after_cancel:customer_reply")
                    or (row.completed_at is None)==ok):
                raise RuntimeError("Cancellation final state mismatch")
        class SimulatedCancellationCrash(BaseException):
            pass
        def crash_after_cancel(db,**kw):
            if cancel("cancel_crash")!="cancel_requested":
                raise RuntimeError("Crash cancellation marker not committed")
            raise SimulatedCancellationCrash()
        with patch.object(service,"_notify",side_effect=crash_after_cancel) as notify:
            try:
                tick("cancel_crash")
            except SimulatedCancellationCrash:
                pass
            else:
                raise RuntimeError("Cancellation crash not surfaced")
            if tick("cancel_crash")!="not_due_or_locked" or notify.call_count!=1:
                raise RuntimeError("Cancelled crash was redispatched")
        row,claims=snapshot("cancel_crash")
        if (row.status!="processing" or row.last_error!="cancel_requested:manual_stop"
                or row.current_step_order!=0 or row.next_run_at is not None or claims!=1):
            raise RuntimeError("Cancellation crash lost durable marker")
        receipt["crm_sequence_cancellation_preclaim_verified"]=True
        receipt["crm_sequence_cancellation_inflight_success_verified"]=True
        receipt["crm_sequence_cancellation_inflight_uncertain_verified"]=True
        receipt["crm_sequence_cancellation_interruption_verified"]=True
        receipt["crm_sequence_cancellation_scope_policy_verified"]=True
        receipt["crm_sequence_cancellation_fixtures_verified"]=6
        receipt["crm_unified_notification_route_verified"]=True
        receipt["crm_sequence_candidate_concurrent_claim_verified"]=True
        receipt["crm_sequence_candidate_skip_locked_verified"]=True
        receipt["crm_sequence_candidate_next_step_verified"]=True
        receipt["crm_sequence_candidate_uncertain_no_redispatch_verified"]=True
        receipt["crm_sequence_candidate_outcome_failure_retained_verified"]=True
        receipt["crm_sequence_candidate_scope_and_unsupported_verified"]=True
        receipt["crm_sequence_candidate_sql_denials_verified"]=3
        receipt["crm_sequence_candidate_simulated_dispatches"]=6
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_id==lead,
                    dedup.c.reminder_key.in_([f"seq_notify:{i}:1" for i in enrollments.values()])))
                owner.execute(sa.delete(enr).where(enr.c.id.in_(list(enrollments.values()))))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(seq_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(seq_ids)))
                for privilege,target in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {target} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Sequence candidate schema or ACL cleanup mismatch")
    receipt["crm_sequence_notification_candidate_verified"]=True
    receipt["crm_sequence_candidate_default_scheduler_wired"]=False
    receipt["crm_sequence_candidate_all_actions_verified"]=False
    receipt["crm_sequence_candidate_external_delivery_verified"]=False



def rehearse_task_sequence_candidate(fixture,marker,worker,ids,receipt):
    """Real PostgreSQL task/claim/progress atomicity under restricted worker ACL."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup,CrmActivity)
    from app.services import crm_automation_service as service

    receipt["phase"]="crm_task_sequence_candidate"
    bid,uid,lead,_=ids["enabled"]
    other_bid,_,_,_=ids["disabled"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    activity=CrmActivity.__table__
    grants=[
        ("SELECT","TABLE","public.crm_sequences"),
        ("UPDATE (next_run_at,last_error,current_step_order)","TABLE","public.crm_sequence_enrollments"),
        ("INSERT","TABLE","public.crm_activities"),
        ("USAGE","SEQUENCE","public.crm_activities_id_seq"),
    ]
    seq_ids=[]
    enrollments={}
    committed=False
    now=datetime.utcnow()
    def key(label):
        return f"seq_task:{enrollments[label]}:1"
    def code(label):
        return f"SEQ-TASK-{enrollments[label]}-1"
    def tick(label,business=bid,session_class=Session):
        with session_class(worker,autoflush=False,expire_on_commit=False) as db:
            if label=="concurrent":
                return service.tick_one_sequence_candidate(db,business_id=business,
                    enrollment_id=enrollments[label],notify_dispatch=lambda *_: False,
                    sms_dispatch=lambda *_: False)
            return service.tick_task_sequence_candidate(db,business_id=business,
                enrollment_id=enrollments[label])
    def snapshot(label):
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            row=observer.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,
                enr.c.completed_at).where(enr.c.id==enrollments[label])).one()
            claims=observer.scalar(sa.select(sa.func.count()).select_from(dedup).where(
                dedup.c.business_id==bid,dedup.c.entity_type=="lead",dedup.c.entity_id==lead,
                dedup.c.reminder_key==key(label)))
            tasks=observer.execute(sa.select(activity.c.business_id,activity.c.lead_id,
                activity.c.created_by_user_id,activity.c.subject,activity.c.priority,activity.c.due_at,
                activity.c.is_task,activity.c.status,activity.c.person_id,activity.c.deal_id).where(
                activity.c.business_id==bid,activity.c.code==code(label))).all()
            return row,claims,tasks
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            for label,action,second,due,config in (
                ("concurrent","create_task",True,now-timedelta(minutes=1),{"subject":"CI atomic task","priority":"high","due_in_hours":2}),
                ("rollback","create_task",False,now-timedelta(minutes=1),{}),
                ("collision","create_task",False,now-timedelta(minutes=1),{}),
                ("claimed","create_task",False,now-timedelta(minutes=1),{}),
                ("invalid","create_task",False,now-timedelta(minutes=1),{"due_in_hours":-1}),
                ("unsupported","notify_assignee",False,now-timedelta(minutes=1),{}),
                ("future","create_task",False,now+timedelta(days=1),{}),
            ):
                sid=owner.execute(sa.insert(seq).values(business_id=bid,name="CI task sequence "+label,
                    is_active=True).returning(seq.c.id)).scalar_one()
                seq_ids.append(sid)
                owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                    action_type=action,action_config=config))
                if second:
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=2,delay_hours=24,
                        action_type="create_task",action_config={}))
                enrollments[label]=owner.execute(sa.insert(enr).values(business_id=bid,sequence_id=sid,
                    entity_type="lead",entity_id=lead,status="candidate_ready" if label=="concurrent" else "active",current_step_order=0,
                    next_run_at=due).returning(enr.c.id)).scalar_one()
            owner.execute(sa.insert(activity).values(business_id=bid,lead_id=lead,
                code=code("collision"),activity_type="task",activity_date=now,
                created_by_user_id=uid,subject="CI historical collision",is_task=True,status="open"))
            owner.execute(sa.insert(dedup).values(business_id=bid,entity_type="lead",
                entity_id=lead,reminder_key=key("claimed")))
            for privilege,kind,target in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {kind} {target} TO arc_clean_worker")
        committed=True
        with worker.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_worker_login":
                raise RuntimeError("Task candidate worker login mismatch")
            for sql in ("UPDATE public.crm_activities SET subject='forbidden' WHERE false",
                        "DELETE FROM public.crm_activities WHERE false",
                        "UPDATE public.crm_sequence_enrollments SET entity_id=0 WHERE false",
                        "UPDATE public.crm_sequence_steps SET action_type='create_task' WHERE false",
                        "DELETE FROM public.crm_reminder_dedup WHERE false"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Task candidate unauthorized write allowed")
        if tick("concurrent",other_bid)!="not_due_or_locked" or tick("future")!="not_due_or_locked":
            raise RuntimeError("Task sequence ignored tenant or due scope")
        if tick("unsupported")!="unsupported_or_ineligible" or tick("invalid")!="invalid_config":
            raise RuntimeError("Task sequence unsupported or invalid config accepted")
        if tick("claimed")!="already_claimed":
            raise RuntimeError("Existing task claim adopted or ignored")
        row,claims,tasks=snapshot("claimed")
        if row.status!="active" or row.current_step_order!=0 or claims!=1 or tasks:
            raise RuntimeError("Existing task claim mutated")
        for label in ("future","unsupported","invalid"):
            row,claims,tasks=snapshot(label)
            if row.status!="active" or row.current_step_order!=0 or claims or tasks:
                raise RuntimeError("Ineligible task enrollment mutated")

        # Hold the first worker after INSERT/flush but before progress update.
        # A second independent session must skip the lock, and an independent
        # observer must see neither the uncommitted task nor the claim.
        entered=Event()
        release=Event()
        class PausingSession(Session):
            def flush(self,objects=None):
                super().flush(objects)
                if not entered.is_set():
                    entered.set()
                    if not release.wait(15):
                        raise RuntimeError("Task worker release timeout")
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(tick,"concurrent",bid,PausingSession)
            try:
                if not entered.wait(15):
                    raise RuntimeError("First task worker did not flush")
                row,claims,tasks=snapshot("concurrent")
                if row.status!="candidate_ready" or row.current_step_order!=0 or claims or tasks:
                    raise RuntimeError("Uncommitted task sequence state became visible")
                if pool.submit(tick,"concurrent").result(timeout=15)!="not_due_or_locked":
                    raise RuntimeError("Second task worker acquired locked enrollment")
                with Session(worker,autoflush=False,expire_on_commit=False) as db:
                    if service.cancel_sequence_candidate(db,business_id=bid,
                            enrollment_id=enrollments["concurrent"],entity_type="lead",
                            entity_id=lead,when="manual")!="not_cancellable_or_locked":
                        raise RuntimeError("Cancellation bypassed in-flight task lock")
            finally:
                release.set()
            if first.result(timeout=15)!="task_created":
                raise RuntimeError("Task sequence outcome mismatch")
        row,claims,tasks=snapshot("concurrent")
        if (row.status!="candidate_ready" or row.current_step_order!=1 or row.completed_at is not None
                or row.next_run_at<=now+timedelta(hours=23) or claims!=1 or len(tasks)!=1):
            raise RuntimeError("Task sequence next step not committed atomically")
        task=tasks[0]
        if (tuple(task[:5])!=(bid,lead,uid,"CI atomic task","high")
                or task.due_at<now+timedelta(hours=2) or not task.is_task or task.status!="open"
                or task.person_id is not None or task.deal_id is not None):
            raise RuntimeError("Task sequence scope or configuration mismatch")
        if tick("concurrent")!="not_due_or_locked":
            raise RuntimeError("Task sequence dispatched future step early")
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            if service.cancel_sequence_candidate(db,business_id=bid,
                    enrollment_id=enrollments["concurrent"],entity_type="lead",
                    entity_id=lead,when="manual")!="cancelled":
                raise RuntimeError("Task cancellation retry failed")
        row,claims,tasks=snapshot("concurrent")
        if (row.status!="cancelled" or row.current_step_order!=1 or row.next_run_at is not None
                or row.completed_at is None or claims!=1 or len(tasks)!=1):
            raise RuntimeError("Cancellation undid a committed task")
        receipt["crm_unified_task_route_verified"]=True
        receipt["crm_task_sequence_cancellation_lock_and_retry_verified"]=True

        try:
            tick("collision")
        except DBAPIError as exc:
            if getattr(exc.orig,"pgcode",None)!="23505":
                raise
        else:
            raise RuntimeError("Historical task code collision accepted")
        row,claims,tasks=snapshot("collision")
        if (row.status!="active" or row.current_step_order!=0 or claims or len(tasks)!=1
                or tasks[0].subject!="CI historical collision"):
            raise RuntimeError("Historical task collision was attached or mutated")

        # The task and claim are already flushed when the enrollment update
        # fails. All three writes must roll back, so a clean retry is safe.
        try:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                    ADD CONSTRAINT arc_ci_task_progress_failure CHECK (status<>'completed') NOT VALID""")
            try:
                tick("rollback")
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23514":
                    raise
            else:
                raise RuntimeError("Task progress failure did not surface")
            row,claims,tasks=snapshot("rollback")
            if row.status!="active" or row.current_step_order!=0 or claims or tasks:
                raise RuntimeError("Task/claim/progress transaction partially committed")
        finally:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                    DROP CONSTRAINT IF EXISTS arc_ci_task_progress_failure""")
        if tick("rollback")!="task_created" or tick("rollback")!="not_due_or_locked":
            raise RuntimeError("Task sequence retry or duplicate guard mismatch")
        row,claims,tasks=snapshot("rollback")
        if row.status!="completed" or row.current_step_order!=1 or row.completed_at is None or row.next_run_at is not None or claims!=1 or len(tasks)!=1:
            raise RuntimeError("Task retry completion not atomic")
        receipt["crm_task_sequence_concurrent_claim_verified"]=True
        receipt["crm_task_sequence_uncommitted_visibility_verified"]=True
        receipt["crm_task_sequence_atomic_rollback_retry_verified"]=True
        receipt["crm_task_sequence_historical_collision_refused"]=True
        receipt["crm_task_sequence_existing_claim_refused"]=True
        receipt["crm_task_sequence_scope_config_and_due_verified"]=True
        receipt["crm_task_sequence_sql_denials_verified"]=5
        receipt["crm_task_sequence_fixtures_verified"]=7
        receipt["crm_task_sequence_new_tasks_verified"]=2
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(activity).where(activity.c.business_id==bid,
                    activity.c.code.in_([code(label) for label in enrollments])))
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_id==lead,
                    dedup.c.reminder_key.in_([key(label) for label in enrollments])))
                owner.execute(sa.delete(enr).where(enr.c.id.in_(list(enrollments.values()))))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(seq_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(seq_ids)))
                for privilege,kind,target in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {kind} {target} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Task candidate schema or ACL cleanup mismatch")
    receipt["crm_task_sequence_candidate_verified"]=True
    receipt["crm_task_sequence_candidate_default_scheduler_wired"]=False
    receipt["crm_task_sequence_candidate_document_numbering_verified"]=False





def rehearse_stage_outbox_dispatch_candidate(fixture,marker,worker,bid,other_bid,kind,
                                              success_eid,uncertain_eid,receipt):
    """Qualify durable claims against committed producer intents."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from app.services.crm_stage_outbox_candidate import (dispatch_stage_intent_candidate,
        stage_outbox_routine_specs)

    receipt["phase"]="crm_"+kind+"_stage_outbox_dispatch"
    table=("public.crm_sequence_stage_outbox" if kind=="lead"
           else "public.crm_sequence_deal_stage_outbox")
    column="lead_id" if kind=="lead" else "deal_id"
    extra="" if kind=="lead" else ",closure_kind,reason_code"
    routines=stage_outbox_routine_specs(kind)
    finish=f"public.arc_{kind}_stage_finish_candidate"
    claim=f"public.arc_{kind}_stage_claim_candidate"
    def transition(expected,target):
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            return owner.execute(sa.text("SELECT public.arc_sequence_candidate_transition(:bid,:old,:new)"),
                dict(bid=bid,old=expected,new=target)).scalar_one()
    def claim_direct(eid,order=1):
        with worker.begin() as conn:
            return conn.execute(sa.text(f"SELECT {claim}(:bid,:eid,:ord)"),
                dict(bid=bid,eid=eid,ord=order)).scalar_one()
    def snapshot(eid,order=1):
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            return owner.execute(sa.text(f"""SELECT status,claim_token,claimed_at,finished_at,error_code,
                {column} AS entity_id,old_stage_id,new_stage_id{extra} FROM {table}
                WHERE business_id=:bid AND enrollment_id=:eid AND step_order=:ord"""),
                dict(bid=bid,eid=eid,ord=order)).mappings().one()
    def tick(eid,dispatch,order=1,business=bid):
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            return dispatch_stage_intent_candidate(db,business_id=business,entity_type=kind,
                enrollment_id=eid,step_order=order,dispatch=dispatch)
    def finish_direct(eid,token,success=True,order=1,business=bid):
        with worker.begin() as conn:
            return conn.execute(sa.text(f"SELECT {finish}(:bid,:eid,:ord,:token,:ok)"),
                dict(bid=business,eid=eid,ord=order,token=token,ok=success)).scalar_one()
    rejected_calls=[]
    def forbidden_callback(event):
        rejected_calls.append(event)
        return False
    with fixture.begin() as owner:
        check_fixture(owner,marker,require_empty=False)
        baseline=security_manifest(owner,marker)
        structure=schema_manifest(owner)
        for signature,ddl in routines:
            owner.exec_driver_sql(ddl)
            owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {signature} TO arc_clean_worker")
            flags=owner.execute(sa.text("""SELECT p.prosecdef,p.proconfig,
                NOT EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                    WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),
                has_function_privilege('arc_clean_worker',p.oid,'EXECUTE'),
                has_function_privilege('arc_clean_runtime',p.oid,'EXECUTE')
                FROM pg_proc p WHERE p.oid=CAST(:sig AS regprocedure)"""),dict(sig=signature)).one()
            if not flags[0] or flags[1]!=["search_path=pg_catalog, pg_temp"] or tuple(flags[2:])!=(True,True,False):
                raise RuntimeError("Outbox routine ACL or search_path mismatch")
        for order in (101,102,103,104):
            owner.execute(sa.text(f"""INSERT INTO {table}
                (business_id,enrollment_id,step_order,{column},old_stage_id,new_stage_id,created_at{extra})
                SELECT business_id,enrollment_id,:ord,{column},old_stage_id,new_stage_id,created_at{extra}
                FROM {table} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"""),
                dict(ord=order,bid=bid,eid=success_eid))
    try:
        with worker.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_worker_login":
                raise RuntimeError("Outbox dispatcher login mismatch")
            for sql in (f"DELETE FROM {table} WHERE false",
                        f"UPDATE {table} SET new_stage_id=0 WHERE false",
                        f"UPDATE {table} SET business_id=0 WHERE false",
                        f"SELECT claim_token FROM {table} WHERE false",
                        f"UPDATE {table} SET status='pending' WHERE false",
                        f"UPDATE {table} SET status='reported_success' WHERE false",
                        f"UPDATE {table} SET claim_token=NULL WHERE false",
                        f"INSERT INTO {table} (status) VALUES ('claimed')",
                        f"INSERT INTO {table} (claim_token) VALUES ('forbidden')"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Unauthorized outbox write allowed")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            try:
                with owner.begin_nested():
                    owner.execute(sa.text(f"""UPDATE {table} SET status='reported_success'
                        WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"""),
                        dict(bid=bid,eid=success_eid))
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23514":
                    raise
            else:
                raise RuntimeError("Incomplete success tuple accepted")
        if finish_direct(success_eid,"0"*32) is not False:
            raise RuntimeError("Pending outbox event finalized without claim")
        if tick(success_eid,forbidden_callback,business=other_bid)!="not_pending_or_locked":
            raise RuntimeError("Outbox tenant scope bypass")
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.text(f"""SELECT step_order FROM {table}
                WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1 FOR UPDATE"""),
                dict(bid=bid,eid=success_eid)).one()
            if tick(success_eid,forbidden_callback)!="not_pending_or_locked":
                raise RuntimeError("Outbox locked row not skipped")
            blocker.rollback()
        # Direct SQL claim holds the lifecycle share lock until rollback.
        with worker.connect() as holder:
            result=holder.execute(sa.text(f"SELECT {claim}(:bid,:eid,104)"),
                dict(bid=bid,eid=success_eid)).scalar_one()
            if result is None or transition("running","draining")!="missing_or_locked":
                raise RuntimeError("Outbox claim transaction did not fence drain")
            holder.rollback()
        if snapshot(success_eid,104)["status"]!="pending":
            raise RuntimeError("Rolled-back outbox claim was retained")
        with worker.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            if conn.execute(sa.text(f"SELECT {claim}(:bid,:eid,104)"),
                    dict(bid=bid,eid=success_eid)).scalar_one() is not None:
                raise RuntimeError("Outbox claim bypassed lifecycle isolation")
        entered=Event()
        release=Event()
        dispatched=[]
        def sender(event):
            row=snapshot(success_eid)
            if (row["status"]!="claimed" or not row["claim_token"] or row["claimed_at"] is None
                    or row["finished_at"] is not None or row["error_code"] is not None):
                raise RuntimeError("Claim not committed before callback")
            if (event["business_id"]!=bid or event["entity_type"]!=kind
                    or event["enrollment_id"]!=success_eid or event["step_order"]!=1
                    or event["entity_id"]!=row["entity_id"] or event["old_stage_id"]!=row["old_stage_id"]
                    or event["new_stage_id"]!=row["new_stage_id"]):
                raise RuntimeError("Outbox callback payload mismatch")
            if kind=="deal" and (event["closure_kind"]!=row["closure_kind"] or event["reason_code"]!=row["reason_code"]):
                raise RuntimeError("Deal closure payload mismatch")
            if "claim_token" in event:
                raise RuntimeError("Claim token leaked into callback")
            token=row["claim_token"]
            wrong=("0" if token[0]!="0" else "1")+token[1:]
            if (finish_direct(success_eid,wrong) is not False
                    or finish_direct(success_eid,token,business=other_bid) is not False
                    or finish_direct(success_eid,token,success=None) is not False
                    or finish_direct(success_eid,token,order=999) is not False):
                raise RuntimeError("Outbox outcome authorization bypass")
            dispatched.append(event)
            entered.set()
            if not release.wait(15):
                raise RuntimeError("Outbox callback release timeout")
            return True
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(tick,success_eid,sender)
            try:
                if not entered.wait(15):
                    raise RuntimeError("Outbox callback not entered")
                if pool.submit(tick,success_eid,forbidden_callback).result(timeout=15)!="not_pending_or_locked":
                    raise RuntimeError("Concurrent outbox double dispatch")
                if transition("running","draining")!="transitioned":
                    raise RuntimeError("Committed outbox claim prevented drain")
                if (transition("draining","paused")!="outbox_claims_unresolved"
                        or claim_direct(success_eid,104) is not None
                        or tick(success_eid,forbidden_callback,104)!="not_pending_or_locked"
                        or snapshot(success_eid,104)["status"]!="pending"):
                    raise RuntimeError("Drain did not protect pending or claimed outbox state")
            finally:
                release.set()
            if first.result(timeout=15)!="reported_success":
                raise RuntimeError("Outbox reported success mismatch")
        row=snapshot(success_eid)
        if (row["status"]!="reported_success" or row["finished_at"] is None
                or row["error_code"] is not None or len(dispatched)!=1
                or tick(success_eid,forbidden_callback)!="not_pending_or_locked"
                or finish_direct(success_eid,row["claim_token"],success=False) is not False):
            raise RuntimeError("Successful outbox event replayed or rewritten")
        if transition("draining","paused")!="transitioned":
            raise RuntimeError("Settled outbox could not pause")
        if (claim_direct(success_eid,104) is not None
                or tick(success_eid,forbidden_callback,104)!="not_pending_or_locked"):
            raise RuntimeError("Paused outbox accepted a new claim")
        if transition("paused","disabled")!="transitioned":
            raise RuntimeError("Pending outbox prevented safe disable")
        if (claim_direct(success_eid,104) is not None
                or snapshot(success_eid,104)["status"]!="pending"):
            raise RuntimeError("Disabled lifecycle lost pending intent")
        if transition("disabled","admission_enabled")!="transitioned":
            raise RuntimeError("Outbox admission-only transition failed")
        if claim_direct(success_eid,104) is not None:
            raise RuntimeError("Admission-only lifecycle allowed outbox claim")
        if transition("admission_enabled","running")!="transitioned":
            raise RuntimeError("Outbox lifecycle restart failed")
        if tick(success_eid,lambda event: True,104)!="reported_success":
            raise RuntimeError("Resumed lifecycle did not dispatch retained intent")
        if tick(uncertain_eid,lambda event: False)!="review_required":
            raise RuntimeError("False report treated as success")
        row=snapshot(uncertain_eid)
        if (row["status"]!="review_required" or row["error_code"]!="dispatch_outcome_unconfirmed"
                or row["finished_at"] is None or tick(uncertain_eid,forbidden_callback)!="not_pending_or_locked"):
            raise RuntimeError("Uncertain outbox event replayed")
        def raise_sender(event):
            raise RuntimeError("CI synthetic private exception")
        if tick(success_eid,raise_sender,101)!="review_required":
            raise RuntimeError("Dispatch exception not retained")
        if snapshot(success_eid,101)["error_code"]!="dispatch_outcome_unconfirmed":
            raise RuntimeError("Raw dispatcher exception persisted")
        class SimulatedCrash(BaseException):
            pass
        def crash(event):
            raise SimulatedCrash()
        try:
            tick(success_eid,crash,102)
        except SimulatedCrash:
            pass
        else:
            raise RuntimeError("Simulated interruption suppressed")
        row=snapshot(success_eid,102)
        if (row["status"]!="claimed" or row["finished_at"] is not None
                or tick(success_eid,forbidden_callback,102)!="not_pending_or_locked"):
            raise RuntimeError("Interrupted event lost claim or replayed")
        try:
            def final_fault(event):
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql(f"""ALTER TABLE {table} ADD CONSTRAINT
                        arc_ci_dispatch_outcome_fault CHECK (status<>'reported_success') NOT VALID""")
                return True
            try:
                tick(success_eid,final_fault,103)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23514":
                    raise
            else:
                raise RuntimeError("Final outcome fault not surfaced")
            row=snapshot(success_eid,103)
            if (row["status"]!="claimed" or row["finished_at"] is not None
                    or tick(success_eid,forbidden_callback,103)!="not_pending_or_locked"):
                raise RuntimeError("Final write fault lost claim or replayed")
        finally:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS arc_ci_dispatch_outcome_fault")
        if transition("running","draining")!="transitioned":
            raise RuntimeError("Outbox fault drain failed")
        if transition("draining","paused")!="outbox_claims_unresolved":
            raise RuntimeError("Interrupted or failed final write did not block pause")
        for order in (102,103):
            row=snapshot(success_eid,order)
            if row["status"]!="claimed" or row["finished_at"] is not None:
                raise RuntimeError("Drain discarded unresolved outbox claim")
        # Disposable fixture-only cleanup of synthetic crash/fault records.
        # Never treat this as recovery or proof of external delivery.
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.text(f"""DELETE FROM {table}
                WHERE business_id=:bid AND enrollment_id=:eid AND step_order IN (102,103)"""),
                dict(bid=bid,eid=success_eid))
        if transition("draining","paused")!="transitioned":
            raise RuntimeError("Terminal review state incorrectly blocked pause")
        if transition("paused","running")!="transitioned":
            raise RuntimeError("Fixture lifecycle restore failed")
        if rejected_calls:
            raise RuntimeError("Ineligible event reached callback")
        prefix="crm_"+kind+"_stage_dispatch_candidate_"
        receipt[prefix+"concurrent_claim_verified"]=True
        receipt[prefix+"committed_before_callback_verified"]=True
        receipt[prefix+"ambiguous_and_interrupted_no_replay_verified"]=True
        receipt[prefix+"final_write_failure_retained_verified"]=True
        receipt[prefix+"state_constraint_verified"]=True
        receipt[prefix+"sql_denials_verified"]=9
        receipt[prefix+"restricted_routines_verified"]=2
        receipt[prefix+"public_execute_revoked_verified"]=True
        receipt[prefix+"wrong_token_and_terminal_rewrite_refused"]=True
        receipt[prefix+"claim_token_redaction_verified"]=True
        receipt[prefix+"lifecycle_claim_lock_verified"]=True
        receipt[prefix+"lifecycle_drain_and_settle_verified"]=True
        receipt[prefix+"lifecycle_direct_sql_gate_verified"]=True
        receipt[prefix+"lifecycle_pending_resume_verified"]=True
        receipt[prefix+"lifecycle_unresolved_pause_refusal_verified"]=True
        receipt[prefix+"actual_workflow_delivery_verified"]=False
    finally:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            for signature,_ in reversed(routines):
                owner.exec_driver_sql(f"DROP FUNCTION {signature}")
            if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                raise RuntimeError("Outbox dispatcher temporary ACL or schema cleanup mismatch")



def rehearse_lead_stage_sequence_candidate(fixture,marker,worker,ids,receipt):
    """Qualify local stage mutation and durable intent, never actual workflow dispatch."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from unittest.mock import patch
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup,CrmProcessStage,Lead)
    from app.services import crm_automation_service as service
    from app.services.workflow import workflow_trigger_service as triggers

    receipt["phase"]="crm_lead_stage_sequence_candidate"
    bid,uid,base_lead,_=ids["enabled"]
    other_bid,_,other_lead,_=ids["disabled"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    leads=Lead.__table__
    stage=CrmProcessStage.__table__
    outbox="public.crm_sequence_stage_outbox"
    grants=[
        ("SELECT","public.crm_sequences"),
        ("SELECT","public.crm_process_definitions"),
        ("SELECT","public.crm_process_stages"),
        ("UPDATE (stage_id,updated_at)","public.crm_leads"),
        ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments"),
        ("INSERT (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at)",outbox),
    ]
    sequence_ids=[]
    stage_ids=[]
    cases={}
    committed=False
    now=datetime.utcnow()
    def key(label):
        return f"seq_stage:{cases[label][0]}:1"
    def tick(label,business=bid,session_class=Session):
        with session_class(worker,autoflush=False,expire_on_commit=False) as db:
            if label=="concurrent":
                return service.tick_one_sequence_candidate(db,business_id=business,
                    enrollment_id=cases[label][0],notify_dispatch=lambda *_: False,
                    sms_dispatch=lambda *_: False)
            return service.tick_lead_stage_sequence_candidate(db,business_id=business,
                enrollment_id=cases[label][0])
    def snapshot(label):
        eid,lid=cases[label]
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            row=observer.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,
                enr.c.completed_at).where(enr.c.id==eid)).one()
            current=observer.scalar(sa.select(leads.c.stage_id).where(leads.c.id==lid))
            claims=observer.scalar(sa.select(sa.func.count()).select_from(dedup).where(
                dedup.c.business_id==bid,dedup.c.entity_type=="lead",dedup.c.entity_id==lid,
                dedup.c.reminder_key==key(label)))
            intents=observer.execute(sa.text(f"""SELECT lead_id,old_stage_id,new_stage_id,status
                FROM {outbox} WHERE business_id=:bid AND enrollment_id=:eid"""),
                {"bid":bid,"eid":eid}).all()
            return row,current,claims,intents
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            process=owner.scalar(sa.select(leads.c.process_definition_id).where(leads.c.id==base_lead))
            foreign_stage=owner.scalar(sa.select(leads.c.stage_id).where(leads.c.id==other_lead))
            for label,allowed,terminal in (
                ("source",["ci-stage-target"],False),
                ("target",None,False),
                ("denied",None,False),
                ("terminal",None,True),
            ):
                sid=owner.execute(sa.insert(stage).values(process_definition_id=process,
                    stage_code="ci-stage-"+label,name="CI stage "+label,order_index=10+len(stage_ids),
                    allow_transition_to=allowed,is_win=terminal,is_lost=False).returning(stage.c.id)).scalar_one()
                stage_ids.append(sid)
            source,target,denied,terminal=stage_ids
            owner.exec_driver_sql(f"""CREATE TABLE {outbox} (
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
            )""")
            for label,action,target_id,second in (
                ("concurrent","update_lead_stage",target,True),
                ("rollback","update_lead_stage",target,False),
                ("noop","update_lead_stage",source,False),
                ("foreign","update_lead_stage",foreign_stage,False),
                ("denied","update_lead_stage",denied,False),
                ("terminal","update_lead_stage",terminal,False),
                ("invalid","update_lead_stage","bad",False),
                ("collision","update_lead_stage",target,False),
                ("unsupported","update_deal_stage",target,False),
            ):
                lid=owner.execute(sa.insert(leads).values(business_id=bid,process_definition_id=process,
                    stage_id=source,code="CI-stage-"+label,name="CI stage "+label,
                    created_by_user_id=uid).returning(leads.c.id)).scalar_one()
                sid=owner.execute(sa.insert(seq).values(business_id=bid,name="CI stage sequence "+label,
                    is_active=True).returning(seq.c.id)).scalar_one()
                sequence_ids.append(sid)
                owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                    action_type=action,action_config={"stage_id":target_id}))
                if second:
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=2,delay_hours=24,
                        action_type="update_lead_stage",action_config={"stage_id":target}))
                eid=owner.execute(sa.insert(enr).values(business_id=bid,sequence_id=sid,
                    entity_type="lead",entity_id=lid,status="candidate_ready" if label=="concurrent" else "active",current_step_order=0,
                    next_run_at=now-timedelta(minutes=1)).returning(enr.c.id)).scalar_one()
                cases[label]=(eid,lid)
            eid,lid=cases["collision"]
            owner.execute(sa.text(f"""INSERT INTO {outbox}
                (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at)
                VALUES (:bid,:eid,1,:lid,:old,:new,:now)"""),
                dict(bid=bid,eid=eid,lid=lid,old=source,new=denied,now=now))
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON TABLE {table} TO arc_clean_worker")
        committed=True
        with worker.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_worker_login":
                raise RuntimeError("Stage worker login mismatch")
            for sql in (f"SELECT * FROM {outbox} WHERE false",
                        f"UPDATE {outbox} SET status='pending' WHERE false",
                        f"DELETE FROM {outbox} WHERE false",
                        "UPDATE public.crm_leads SET score=0 WHERE false",
                        "UPDATE public.crm_deals SET stage_id=0 WHERE false",
                        "UPDATE public.crm_process_stages SET name='forbidden' WHERE false"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Stage candidate unauthorized access allowed")

        with patch.object(triggers,"trigger_lead_stage_changed") as dispatch:
            if tick("concurrent",other_bid)!="not_due_or_locked":
                raise RuntimeError("Stage enrollment tenant scope bypass")
            for label,expected in (
                ("foreign","unsupported_or_ineligible"),("denied","transition_denied"),
                ("terminal","unsupported_or_ineligible"),("invalid","invalid_config"),
                ("unsupported","unsupported_or_ineligible"),
            ):
                if tick(label)!=expected:
                    raise RuntimeError("Stage candidate accepted invalid transition: "+label)
                row,current,claims,intents=snapshot(label)
                if row.status!="active" or row.current_step_order!=0 or current!=source or claims or intents:
                    raise RuntimeError("Rejected stage transition mutated state")
            with fixture.connect() as blocker:
                check_fixture(blocker,marker,require_empty=False)
                blocker.execute(sa.select(leads.c.id).where(leads.c.id==cases["concurrent"][1]).with_for_update()).one()
                if tick("concurrent")!="unsupported_or_ineligible":
                    raise RuntimeError("Stage candidate did not skip locked lead")
                blocker.rollback()

            entered=Event()
            release=Event()
            class PausingSession(Session):
                def flush(self,objects=None):
                    super().flush(objects)
                    if not entered.is_set():
                        entered.set()
                        if not release.wait(15):
                            raise RuntimeError("Stage worker release timeout")
            with ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(tick,"concurrent",bid,PausingSession)
                try:
                    if not entered.wait(15):
                        raise RuntimeError("Stage worker did not flush")
                    row,current,claims,intents=snapshot("concurrent")
                    if row.current_step_order!=0 or current!=source or claims or intents:
                        raise RuntimeError("Uncommitted stage change became visible")
                    if pool.submit(tick,"concurrent").result(timeout=15)!="not_due_or_locked":
                        raise RuntimeError("Stage enrollment double claim")
                finally:
                    release.set()
                if first.result(timeout=15)!="stage_changed":
                    raise RuntimeError("Stage transition failed")
            row,current,claims,intents=snapshot("concurrent")
            if (row.status!="candidate_ready" or row.current_step_order!=1 or row.next_run_at<=now+timedelta(hours=23)
                    or current!=target or claims!=1 or [tuple(x) for x in intents]!=[
                        (cases["concurrent"][1],source,target,"pending")]):
                raise RuntimeError("Stage transition and intent not committed atomically")
            if tick("concurrent")!="not_due_or_locked":
                raise RuntimeError("Stage candidate repeated or ran future step")

            if tick("noop")!="no_change" or tick("noop")!="not_due_or_locked":
                raise RuntimeError("Stage no-op handling mismatch")
            row,current,claims,intents=snapshot("noop")
            if row.status!="completed" or row.current_step_order!=1 or current!=source or claims!=1 or intents:
                raise RuntimeError("No-op transition emitted a workflow intent")
            try:
                tick("collision")
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23505":
                    raise
            else:
                raise RuntimeError("Existing outbox collision adopted")
            row,current,claims,intents=snapshot("collision")
            if (row.status!="active" or row.current_step_order!=0 or current!=source or claims
                    or [tuple(x) for x in intents]!=[(cases["collision"][1],source,denied,"pending")]):
                raise RuntimeError("Existing workflow intent changed or stage partially committed")

            try:
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                        ADD CONSTRAINT arc_ci_stage_progress_failure CHECK (status<>'completed') NOT VALID""")
                try:
                    tick("rollback")
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="23514":
                        raise
                else:
                    raise RuntimeError("Stage progress fault did not surface")
                row,current,claims,intents=snapshot("rollback")
                if row.status!="active" or row.current_step_order!=0 or current!=source or claims or intents:
                    raise RuntimeError("Stage/outbox/claim/progress rollback failed")
            finally:
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                        DROP CONSTRAINT IF EXISTS arc_ci_stage_progress_failure""")
            if tick("rollback")!="stage_changed" or tick("rollback")!="not_due_or_locked":
                raise RuntimeError("Stage retry not safe")
            row,current,claims,intents=snapshot("rollback")
            if (row.status!="completed" or row.current_step_order!=1 or current!=target or claims!=1
                    or [tuple(x) for x in intents]!=[(cases["rollback"][1],source,target,"pending")]):
                raise RuntimeError("Stage retry did not commit exactly one intent")
            if dispatch.called:
                raise RuntimeError("Workflow engine called inside stage transaction")

        receipt["crm_lead_stage_candidate_concurrent_verified"]=True
        receipt["crm_lead_stage_candidate_atomic_outbox_verified"]=True
        receipt["crm_lead_stage_candidate_rollback_retry_verified"]=True
        receipt["crm_lead_stage_candidate_noop_verified"]=True
        receipt["crm_lead_stage_candidate_scope_and_policy_verified"]=True
        receipt["crm_lead_stage_candidate_collision_refused"]=True
        receipt["crm_lead_stage_candidate_sql_denials_verified"]=6
        receipt["crm_unified_lead_stage_route_verified"]=True
        receipt["crm_lead_stage_candidate_fixtures_verified"]=9
        rehearse_stage_outbox_dispatch_candidate(fixture,marker,worker,bid,other_bid,"lead",
            cases["concurrent"][0],cases["rollback"][0],receipt)
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP TABLE {outbox}")
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,
                    dedup.c.entity_id.in_([lid for _,lid in cases.values()]),
                    dedup.c.reminder_key.in_([key(label) for label in cases])))
                owner.execute(sa.delete(enr).where(enr.c.id.in_([eid for eid,_ in cases.values()])))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(sequence_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(sequence_ids)))
                owner.execute(sa.delete(leads).where(leads.c.id.in_([lid for _,lid in cases.values()])))
                owner.execute(sa.delete(stage).where(stage.c.id.in_(stage_ids)))
                for privilege,table in reversed(grants):
                    if table!=outbox:
                        owner.exec_driver_sql(f"REVOKE {privilege} ON TABLE {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Stage candidate schema or ACL cleanup mismatch")
    receipt["crm_lead_stage_candidate_verified"]=True
    receipt["crm_lead_stage_candidate_outbox_migration_applied"]=False
    receipt["crm_lead_stage_candidate_workflow_dispatch_verified"]=False
    receipt["crm_lead_stage_candidate_default_scheduler_wired"]=False
    receipt["crm_lead_stage_candidate_deal_closure_verified"]=False





def rehearse_lifecycle_admin_api(fixture,marker,ids,open_eid,receipt):
    """Real authenticated HTTP, restricted SQL routines and atomic audit writes."""
    import sqlalchemy as sa
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.exc import DBAPIError
    from unittest.mock import patch
    from secrets import token_hex
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from adapters.api.v1.arc_crm_lifecycle_candidate import router
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.business_permission import BusinessPermission
    from app.core.security import hash_api_key
    import adapters.db.session as db_session
    from app.services.crm_sequence_lifecycle_admin_candidate import (
        AUDIT_TABLE,AUDIT_DDL,READ_DDL,WRITE_DDL,READ_SIGNATURE,WRITE_SIGNATURE)
    from app.services.crm_sequence_lifecycle_candidate import LIFECYCLE_TABLE,TRANSITION_SIGNATURE
    from app.services.crm_sequence_claim_resolution_candidate import (
        RESOLUTION_AUDIT_TABLE,RESOLUTION_AUDIT_DDL,LIST_DDL,RESOLVE_DDL,
        LIST_SIGNATURE,RESOLVE_SIGNATURE)
    from app.services.crm_sequence_recovery_inventory_candidate import INVENTORY_DDL,INVENTORY_SIGNATURE
    from app.services.crm_stage_outbox_candidate import stage_outbox_routine_specs
    finish_sig,finish_ddl=stage_outbox_routine_specs("deal")[1]
    receipt["phase"]="crm_lifecycle_admin_api"
    bid,uid,_,_=ids["enabled"]
    other,other_uid,_,_=ids["disabled"]
    _,reader_uid,_,_=ids["missing"]
    keys={u:token_hex(32) for u in (uid,other_uid,reader_uid)}
    lead_table="public.crm_sequence_stage_outbox"
    deal_table="public.crm_sequence_deal_stage_outbox"
    grants=[("SELECT","public."+n) for n in ("users","api_keys","businesses",
        "business_permissions")]+[("UPDATE (last_used_at)","public.api_keys")]
    runtime=sa.create_engine(sa.URL.create("postgresql+psycopg2",username="arc_clean_login",
        password="arc-clean-runtime-fixture-only",host=HOST,port=PORT,database=DATABASE),
        poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    factory=sessionmaker(bind=runtime,autoflush=False,expire_on_commit=False)
    committed=False
    count=0
    connections=[]
    @sa.event.listens_for(runtime,"connect")
    def identity(raw,_):
        with raw.cursor() as cur:
            cur.execute("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database')
                FROM pg_database d WHERE d.datname=current_database()""")
            if tuple(cur.fetchone())!=(DATABASE,"arc_clean_login","arc_clean_login",OWNER,marker):
                raise RuntimeError("Lifecycle admin login mismatch")
        raw.rollback()
        connections.append(True)
    def reject_owner(*args):
        raise RuntimeError("Lifecycle admin attempted owner SQL")
    def state_and_audit():
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            state=owner.scalar(sa.text(f"SELECT state FROM {LIFECYCLE_TABLE} WHERE business_id=:bid"),dict(bid=bid))
            rows=owner.execute(sa.text(f"""SELECT business_id,actor_user_id,previous_state,new_state
                FROM {AUDIT_TABLE} ORDER BY id""")).all()
            return state,[tuple(row) for row in rows]
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            owner.exec_driver_sql(f"""CREATE TABLE {lead_table} (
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
            )""")
            owner.exec_driver_sql(AUDIT_DDL)
            owner.exec_driver_sql(READ_DDL)
            owner.exec_driver_sql(WRITE_DDL)
            owner.exec_driver_sql(RESOLUTION_AUDIT_DDL)
            owner.exec_driver_sql(LIST_DDL)
            owner.exec_driver_sql(RESOLVE_DDL)
            owner.exec_driver_sql(finish_ddl)
            owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {finish_sig} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {finish_sig} TO arc_clean_worker")
            owner.exec_driver_sql(INVENTORY_DDL)
            for sig in (READ_SIGNATURE,WRITE_SIGNATURE,LIST_SIGNATURE,RESOLVE_SIGNATURE,INVENTORY_SIGNATURE):
                owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
                owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {sig} TO arc_clean_runtime")
                flags=owner.execute(sa.text("""SELECT p.prosecdef,p.proconfig,
                    NOT EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                        WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),
                    has_function_privilege('arc_clean_runtime',p.oid,'EXECUTE'),
                    has_function_privilege('arc_clean_worker',p.oid,'EXECUTE')
                    FROM pg_proc p WHERE p.oid=CAST(:sig AS regprocedure)"""),dict(sig=sig)).one()
                if not flags[0] or flags[1]!=["search_path=pg_catalog, pg_temp"] or tuple(flags[2:])!=(True,True,False):
                    raise RuntimeError("Lifecycle admin SQL routine ACL mismatch")
            for u,key in keys.items():
                owner.execute(sa.insert(ApiKey.__table__).values(user_id=u,key_hash=hash_api_key(key),key_type="session"))
            owner.execute(sa.insert(BusinessPermission.__table__).values(
                business_id=bid,user_id=reader_uid,business_permissions={"join":True,"crm":{"view":True}}))
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {table} TO arc_clean_runtime")
            # Synthetic claimed event to exercise HTTP drain protection.
            owner.execute(sa.text(f"""INSERT INTO {deal_table}
                (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,
                 closure_kind,reason_code,created_at,status,claim_token,claimed_at)
                SELECT business_id,enrollment_id,105,deal_id,old_stage_id,new_stage_id,
                    closure_kind,reason_code,created_at,'claimed','0123456789abcdef0123456789abcdef',
                    (pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')-interval '2 hours'
                FROM {deal_table} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"""),
                dict(bid=bid,eid=open_eid))
            owner.execute(sa.text(f"""INSERT INTO {deal_table}
                (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,
                 closure_kind,reason_code,created_at,status,claim_token,claimed_at)
                SELECT business_id,enrollment_id,106,deal_id,old_stage_id,new_stage_id,
                    closure_kind,reason_code,created_at,'claimed','abcdef0123456789abcdef0123456789',
                    pg_catalog.clock_timestamp() AT TIME ZONE 'UTC'
                FROM {deal_table} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"""),
                dict(bid=bid,eid=open_eid))
            pending=owner.scalar(sa.text(f"SELECT count(*) FROM {deal_table} WHERE business_id=:bid AND status='pending'"),dict(bid=bid))
        committed=True
        with runtime.connect() as conn:
            for sql in (f"SELECT * FROM {AUDIT_TABLE}",
                        f"INSERT INTO {AUDIT_TABLE} (business_id) VALUES (0)",
                        f"UPDATE {AUDIT_TABLE} SET new_state='running' WHERE false",
                        f"DELETE FROM {AUDIT_TABLE} WHERE false",
                        f"UPDATE {LIFECYCLE_TABLE} SET state='running' WHERE false",
                        f"SELECT * FROM {deal_table}",
                        f"SELECT * FROM {RESOLUTION_AUDIT_TABLE}",
                        f"INSERT INTO {RESOLUTION_AUDIT_TABLE} (business_id) VALUES (0)",
                        f"UPDATE {RESOLUTION_AUDIT_TABLE} SET disposition='review_required' WHERE false",
                        f"DELETE FROM {RESOLUTION_AUDIT_TABLE} WHERE false",
                        "SELECT public.arc_sequence_candidate_transition(0,'disabled','running')",
                        "SET ROLE arc_clean_worker"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Lifecycle admin unauthorized SQL allowed")
            if conn.scalar(sa.text("SELECT public.arc_sequence_candidate_admin_status(:bid,:actor)"),
                    dict(bid=bid,actor=other_uid))!={"status":"forbidden"}:
                raise RuntimeError("SQL lifecycle read ignored actor scope")
            if conn.scalar(sa.text("SELECT public.arc_sequence_candidate_admin_transition(:bid,:actor,'running','draining')"),
                    dict(bid=bid,actor=other_uid))!="forbidden":
                raise RuntimeError("SQL lifecycle write ignored actor scope")
        app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        app.include_router(router,prefix="/api/v1")
        def url(b=bid):
            return f"/api/v1/crm/businesses/{b}/automation/lifecycle"
        def headers(u):
            return {"Authorization":"ApiKey "+keys[u],"Accept-Language":"fa","X-Calendar-Type":"gregorian"}
        def expect(response,status):
            nonlocal count
            if response.status_code!=status:
                receipt["crm_lifecycle_admin_unexpected_http_status"]=response.status_code
                receipt["crm_lifecycle_admin_expected_http_status"]=status
                raise RuntimeError("Lifecycle admin HTTP mismatch")
            count+=1
            return response.json().get("data") if status==200 else None
        def change(client,old,new,u=uid,b=bid):
            return client.post(url(b)+"/transition",headers=headers(u),
                json={"expected_state":old,"target_state":new})
        def claims(client,u=uid,b=bid,limit=50):
            return client.get(url(b)+"/claims",headers=headers(u),params={"limit":limit})
        def quarantine(client,order=105,attested=True,u=uid,b=bid,kind="deal",eid=open_eid):
            return client.post(url(b)+"/claims/quarantine",headers=headers(u),json={
                "entity_type":kind,"enrollment_id":eid,"step_order":order,
                "worker_stopped_attested":attested})
        def claim_snapshot(order=105):
            with fixture.connect() as owner:
                check_fixture(owner,marker,require_empty=False)
                row=owner.execute(sa.text(f"""SELECT status,claim_token,claimed_at,finished_at,error_code
                    FROM {deal_table} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=:ord"""),
                    dict(bid=bid,eid=open_eid,ord=order)).one()
                records=owner.execute(sa.text(f"""SELECT business_id,actor_user_id,entity_type,
                    enrollment_id,step_order,claimed_at,resolved_at,disposition,worker_stopped_attested
                    FROM {RESOLUTION_AUDIT_TABLE} ORDER BY id""")).all()
                return row,records
        sa.event.listen(db_session.engine,"before_cursor_execute",reject_owner)
        try:
            with patch.object(db_session,"SessionLocal",factory),TestClient(app) as client:
                expect(client.get(url()),401)
                expect(client.get(url(),headers=headers(reader_uid)),403)
                expect(client.get(url(),headers=headers(other_uid)),403)
                expect(client.get(url(other),headers=headers(uid)),403)
                expect(change(client,"running","draining",reader_uid),403)
                expect(change(client,"running","draining",other_uid),403)
                expect(change(client,"running","draining",uid,other),403)
                data=expect(client.get(url(),headers=headers(uid)),200)
                expected_keys={"state","admission_enabled","ready_enrollments","processing_enrollments",
                    "review_enrollments","lead_pending","lead_claimed","lead_review","deal_pending",
                    "deal_claimed","deal_review","can_pause"}
                if (set(data)!=expected_keys or data["state"]!="running" or data["admission_enabled"]
                        or data["deal_claimed"]!=2 or data["deal_pending"]!=pending
                        or data["lead_claimed"]!=0 or data["processing_enrollments"]!=0 or data["can_pause"]):
                    raise RuntimeError("Lifecycle status counts or redaction mismatch")
                recovery_url=url()+"/recovery"
                data=expect(client.get(recovery_url,headers=headers(uid),
                    params={"source":"deal_outbox","status":"unresolved","limit":1}),200)
                if (data["lifecycle_state"]!="running" or not data["has_more"]
                        or data["items"][0]["source"]!="deal_outbox" or data["items"][0]["step_order"]!=105
                        or data["items"][0]["eligible_for_quarantine"]):
                    raise RuntimeError("Unified deal inventory mismatch")
                next_page=expect(client.get(recovery_url,headers=headers(uid),
                    params={"source":"deal_outbox","status":"unresolved","limit":1,**data["next_cursor"]}),200)
                if next_page["has_more"] or next_page["items"][0]["step_order"]!=106:
                    raise RuntimeError("Unified deal inventory cursor mismatch")
                expect(client.get(recovery_url,headers=headers(reader_uid)),403)
                expect(claims(client,reader_uid),403)
                expect(claims(client,uid,other),403)
                expect(quarantine(client,u=other_uid),403)
                expect(quarantine(client,u=reader_uid),403)
                expect(claims(client,limit=101),422)
                inventory=expect(claims(client,limit=1),200)
                if (not inventory["has_more"] or inventory["minimum_age_minutes"]!=60
                        or len(inventory["items"])!=1 or inventory["items"][0]["step_order"]!=105
                        or not inventory["items"][0]["stale"]
                        or set(inventory["items"][0])!={"entity_type","enrollment_id","step_order","claimed_at","stale"}):
                    raise RuntimeError("Claim inventory bound or redaction mismatch")
                inventory=expect(claims(client),200)
                if ([item["step_order"] for item in inventory["items"]]!=[105,106]
                        or [item["stale"] for item in inventory["items"]]!=[True,False]):
                    raise RuntimeError("Claim age inventory mismatch")
                expect(quarantine(client),409)
                expect(change(client,"disabled","admission_enabled"),409)
                expect(change(client,"running","paused"),409)
                expect(change(client,"running","invalid"),422)
                expect(client.post(url()+"/transition",headers=headers(uid),json={
                    "expected_state":"running","target_state":"draining","actor_user_id":other_uid}),422)
                if state_and_audit()!=("running",[]):
                    raise RuntimeError("Rejected transition changed lifecycle or audit")
                expect(change(client,"running","draining"),200)
                expect(change(client,"running","draining"),409)
                expect(change(client,"draining","paused"),409)
                data=expect(client.get(url(),headers=headers(uid)),200)
                if data["state"]!="draining" or data["can_pause"]:
                    raise RuntimeError("Outbox blocker not visible")
                audit=[(bid,uid,"running","draining")]
                if state_and_audit()!=("draining",audit):
                    raise RuntimeError("Drain audit mismatch")
                before_claim,before_audit=claim_snapshot()
                if before_claim.status!="claimed" or before_audit:
                    raise RuntimeError("Rejected quarantine mutated claim")
                expect(quarantine(client,attested=False),409)
                expect(quarantine(client,attested="true"),422)
                expect(quarantine(client,order=106),409)
                expect(quarantine(client,kind="lead"),409)
                expect(quarantine(client,eid=2147483647),409)
                with fixture.connect() as blocker:
                    check_fixture(blocker,marker,require_empty=False)
                    blocker.execute(sa.text(f"""SELECT step_order FROM {deal_table}
                        WHERE business_id=:bid AND enrollment_id=:eid AND step_order=105 FOR UPDATE"""),
                        dict(bid=bid,eid=open_eid)).one()
                    expect(quarantine(client),409)
                    blocker.rollback()
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql(f"""ALTER TABLE {RESOLUTION_AUDIT_TABLE} ADD CONSTRAINT
                        arc_ci_claim_resolution_fault CHECK (step_order<>105) NOT VALID""")
                try:
                    expect(quarantine(client),503)
                    if claim_snapshot()!=(before_claim,before_audit):
                        raise RuntimeError("Claim audit fault did not roll back quarantine")
                finally:
                    with fixture.begin() as owner:
                        check_fixture(owner,marker,require_empty=False)
                        owner.exec_driver_sql(f"ALTER TABLE {RESOLUTION_AUDIT_TABLE} DROP CONSTRAINT IF EXISTS arc_ci_claim_resolution_fault")
                result=expect(quarantine(client),200)
                if result!={"entity_type":"deal","enrollment_id":open_eid,"step_order":105,
                            "status":"review_required","delivery_confirmed":False,"replay_authorized":False}:
                    raise RuntimeError("Claim quarantine response mismatch")
                after_claim,records=claim_snapshot()
                if (after_claim.status!="review_required" or after_claim.claim_token!=before_claim.claim_token
                        or after_claim.claimed_at!=before_claim.claimed_at or after_claim.finished_at is None
                        or after_claim.error_code!="dispatch_outcome_unconfirmed" or len(records)!=1
                        or tuple(records[0])!=(bid,uid,"deal",open_eid,105,before_claim.claimed_at,
                            after_claim.finished_at,"review_required",True)):
                    raise RuntimeError("Claim quarantine durable state or audit mismatch")
                expect(quarantine(client),409)
                if claim_snapshot()!=(after_claim,records):
                    raise RuntimeError("Duplicate quarantine changed audit")
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    if owner.scalar(sa.text("""SELECT public.arc_deal_stage_finish_candidate(
                        :bid,:eid,105,:token,true)"""),
                        dict(bid=bid,eid=open_eid,token=before_claim.claim_token)) is not False:
                        raise RuntimeError("Late callback rewrote quarantined outcome")
                    # Fresh synthetic claim settles normally, without quarantine.
                    if owner.scalar(sa.text("""SELECT public.arc_deal_stage_finish_candidate(
                        :bid,:eid,106,'abcdef0123456789abcdef0123456789',true)"""),
                        dict(bid=bid,eid=open_eid)) is not True:
                        raise RuntimeError("Fresh claim could not settle")
                    owner.exec_driver_sql(f"""ALTER TABLE {AUDIT_TABLE} ADD CONSTRAINT
                        arc_ci_lifecycle_audit_fault CHECK (new_state<>'paused') NOT VALID""")
                data=expect(client.get(recovery_url,headers=headers(uid),
                    params={"source":"deal_outbox","status":"review_required"}),200)
                if not any(item["enrollment_id"]==open_eid and item["step_order"]==105
                    and item["status"]=="review_required" and not item["eligible_for_quarantine"]
                    for item in data["items"]):
                    raise RuntimeError("Unified inventory lost quarantined deal event")
                if expect(claims(client),200)["items"]:
                    raise RuntimeError("Settled claims remained in pending inventory")
                data=expect(client.get(url(),headers=headers(uid)),200)
                if not data["can_pause"]:
                    raise RuntimeError("Settled lifecycle status did not allow pause")
                try:
                    expect(change(client,"draining","paused"),503)
                    if state_and_audit()!=("draining",audit):
                        raise RuntimeError("Audit fault did not roll back lifecycle")
                finally:
                    with fixture.begin() as owner:
                        check_fixture(owner,marker,require_empty=False)
                        owner.exec_driver_sql(f"ALTER TABLE {AUDIT_TABLE} DROP CONSTRAINT IF EXISTS arc_ci_lifecycle_audit_fault")
                expect(change(client,"draining","paused"),200)
                expect(change(client,"paused","running"),200)
                audit.extend([(bid,uid,"draining","paused"),(bid,uid,"paused","running")])
                if state_and_audit()!=("running",audit):
                    raise RuntimeError("Lifecycle successful audit inventory mismatch")
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql(f"DROP TABLE {lead_table}")
                expect(client.get(url(),headers=headers(uid)),503)
                expect(client.get(recovery_url,headers=headers(uid)),503)
                expect(change(client,"running","draining"),503)
                expect(client.get(url(),headers=headers(reader_uid)),403)
                if state_and_audit()!=("running",audit):
                    raise RuntimeError("Missing schema allowed transition")
        finally:
            sa.event.remove(db_session.engine,"before_cursor_execute",reject_owner)
        receipt["crm_lifecycle_admin_http_cases_verified"]=count
        receipt["crm_lifecycle_admin_sql_denials_verified"]=12
        receipt["crm_claim_resolution_inventory_redacted_verified"]=True
        receipt["crm_claim_resolution_age_drain_attestation_verified"]=True
        receipt["crm_claim_resolution_locked_row_refusal_verified"]=True
        receipt["crm_claim_resolution_atomic_audit_rollback_verified"]=True
        receipt["crm_claim_resolution_late_finish_refusal_verified"]=True
        receipt["crm_claim_resolution_no_replay_verified"]=True
        receipt["crm_claim_resolution_success_audits_verified"]=1
        receipt["crm_unified_recovery_deal_inventory_verified"]=True
        receipt["crm_lifecycle_admin_independent_connections"]=len(connections)
        receipt["crm_lifecycle_admin_owner_only_verified"]=True
        receipt["crm_lifecycle_admin_audit_rollback_verified"]=True
        receipt["crm_lifecycle_admin_both_outboxes_required_verified"]=True
        receipt["crm_lifecycle_admin_status_redaction_verified"]=True
        receipt["crm_lifecycle_admin_success_audits_verified"]=3
    finally:
        runtime.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP FUNCTION {INVENTORY_SIGNATURE}")
                owner.exec_driver_sql(f"DROP FUNCTION {finish_sig}")
                owner.exec_driver_sql(f"DROP FUNCTION {RESOLVE_SIGNATURE}")
                owner.exec_driver_sql(f"DROP FUNCTION {LIST_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {RESOLUTION_AUDIT_TABLE}")
                owner.exec_driver_sql(f"DROP FUNCTION {WRITE_SIGNATURE}")
                owner.exec_driver_sql(f"DROP FUNCTION {READ_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {AUDIT_TABLE}")
                owner.exec_driver_sql(f"DROP TABLE IF EXISTS {lead_table}")
                owner.execute(sa.text(f"DELETE FROM {deal_table} WHERE business_id=:bid AND enrollment_id=:eid AND step_order IN (105,106)"),
                    dict(bid=bid,eid=open_eid))
                owner.execute(sa.delete(ApiKey.__table__).where(ApiKey.user_id.in_(list(keys))))
                owner.execute(sa.delete(BusinessPermission.__table__).where(
                    BusinessPermission.business_id==bid,BusinessPermission.user_id==reader_uid))
                for privilege,table in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {table} FROM arc_clean_runtime")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Lifecycle admin schema or ACL cleanup mismatch")
    receipt["crm_lifecycle_admin_api_verified"]=True
    receipt["crm_claim_resolution_api_verified"]=True
    receipt["crm_claim_resolution_worker_termination_independently_verified"]=False
    receipt["crm_claim_resolution_enrollment_processing_supported"]=False
    receipt["crm_lifecycle_admin_production_router_mounted"]=False
    receipt["crm_lifecycle_admin_database_rls_verified"]=False



def rehearse_deal_stage_sequence_candidate(fixture,marker,worker,ids,receipt):
    """Exercise isolated deal transitions, terminal closure and durable intents."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from unittest.mock import patch
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup,CrmProcessDefinition,CrmProcessStage,CrmCloseReason,Deal)
    from adapters.db.models.person import Person
    from app.services import crm_automation_service as service
    from app.services.crm_sequence_admission_candidate import (admit_deal_sequence_candidate,
        POLICY_DDL,ADMISSION_DDL,POLICY_TABLE,ADMISSION_SIGNATURE)
    from app.services.workflow import workflow_trigger_service as triggers

    receipt["phase"]="crm_deal_stage_sequence_candidate"
    bid,uid,_,_=ids["enabled"]
    other_bid,other_uid,_,_=ids["disabled"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    proc=CrmProcessDefinition.__table__
    stage=CrmProcessStage.__table__
    reason=CrmCloseReason.__table__
    deal=Deal.__table__
    person=Person.__table__
    outbox="public.crm_sequence_deal_stage_outbox"
    grants=[
        ("SELECT","public.crm_sequences"),
        ("SELECT","public.crm_process_definitions"),
        ("SELECT","public.crm_process_stages"),
        ("SELECT","public.crm_close_reasons"),
        ("SELECT (id,business_id)","public.persons"),
        ("UPDATE (stage_id,stage_entered_at,closed_at,won_reason_code,lost_reason_code,updated_at)","public.crm_deals"),
        ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments"),
        ("INSERT (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,closure_kind,reason_code,created_at)",outbox),
    ]
    seq_ids=[]
    proc_ids=[]
    person_ids=[]
    reason_ids=[]
    cases={}
    peers={}
    peer_claim_ids=[]
    admission_sequences={}
    committed=False
    now=datetime.utcnow()
    def key(label):
        return f"seq_deal_stage:{cases[label][0]}:1"
    def tick(label,business=bid,session_class=Session):
        with session_class(worker,autoflush=False,expire_on_commit=False) as db:
            if label=="open":
                return service.tick_one_sequence_candidate(db,business_id=business,
                    enrollment_id=cases[label][0],notify_dispatch=lambda *_: False,
                    sms_dispatch=lambda *_: False)
            return service.tick_deal_stage_sequence_candidate(db,business_id=business,
                enrollment_id=cases[label][0])
    def snapshot(label):
        eid,did=cases[label]
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            row=observer.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,
                enr.c.completed_at).where(enr.c.id==eid)).one()
            record=observer.execute(sa.select(deal.c.stage_id,deal.c.closed_at,deal.c.won_reason_code,
                deal.c.lost_reason_code,deal.c.stage_entered_at,deal.c.document_id).where(deal.c.id==did)).one()
            claims=observer.scalar(sa.select(sa.func.count()).select_from(dedup).where(
                dedup.c.business_id==bid,dedup.c.entity_type=="deal",dedup.c.entity_id==did,
                dedup.c.reminder_key==key(label)))
            intents=observer.execute(sa.text(f"""SELECT deal_id,old_stage_id,new_stage_id,
                closure_kind,reason_code,status FROM {outbox}
                WHERE business_id=:bid AND enrollment_id=:eid"""),dict(bid=bid,eid=eid)).all()
            return row,record,claims,[tuple(x) for x in intents]
    def admit(label,parent="concurrent",business=bid):
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            return admit_deal_sequence_candidate(db,business_id=business,
                sequence_id=admission_sequences[label],deal_id=cases[parent][1])
    def peer_snapshot(label):
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            return observer.execute(sa.select(enr.c.status,enr.c.current_step_order,
                enr.c.next_run_at,enr.c.completed_at,enr.c.last_error)
                .where(enr.c.id==peers[label])).one()
    def unchanged(label):
        row,record,claims,intents=snapshot(label)
        if (row.status!="active" or row.current_step_order!=0 or record.stage_id!=source
                or record.closed_at is not None or record.won_reason_code is not None
                or record.lost_reason_code is not None or record.stage_entered_at!=now
                or record.document_id is not None or claims or intents):
            raise RuntimeError("Rejected deal transition mutated state: "+label)
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            def seed(table,**values):
                return owner.execute(sa.insert(table).values(**values).returning(table.c.id)).scalar_one()
            for business,user in ((bid,uid),(other_bid,other_uid)):
                proc_ids.append(seed(proc,business_id=business,process_type="sales_pipeline",
                    code="CI-deal-pipeline",name="CI deal pipeline",created_by_user_id=user,is_active=True))
                person_ids.append(seed(person,business_id=business,alias_name="CI deal person",
                    person_types="[]"))
            for business,kind,code,active in (
                (bid,"won","ci-won",True),(bid,"lost","ci-lost",True),
                (bid,"won","ci-inactive",False),(other_bid,"won","ci-foreign",True),
            ):
                reason_ids.append(seed(reason,business_id=business,reason_type=kind,code=code,
                    name="CI reason "+code,is_active=active))
            def make_stage(process,code,win=False,lost=False,allowed=None):
                return seed(stage,process_definition_id=process,stage_code=code,name=code,
                    order_index=0,is_win=win,is_lost=lost,allow_transition_to=allowed)
            source=make_stage(proc_ids[0],"ci-open",allowed=["ci-next","ci-won","ci-lost"])
            target=make_stage(proc_ids[0],"ci-next")
            won=make_stage(proc_ids[0],"ci-won",win=True)
            lost=make_stage(proc_ids[0],"ci-lost",lost=True)
            denied=make_stage(proc_ids[0],"ci-denied")
            foreign=make_stage(proc_ids[1],"ci-next")
            owner.exec_driver_sql(f"""CREATE TABLE {outbox} (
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
            )""")
            for label,dest,config,second,pid in (
                ("concurrent",won,{"won_reason_code":"ci-won"},True,person_ids[0]),
                ("lost",lost,{"lost_reason_code":"ci-lost"},True,person_ids[0]),
                ("open",target,{},True,person_ids[0]),
                ("noop",source,{},False,person_ids[0]),
                ("rollback",won,{"won_reason_code":"ci-won"},False,person_ids[0]),
                ("missing",won,{},False,person_ids[0]),
                ("inactive",won,{"won_reason_code":"ci-inactive"},False,person_ids[0]),
                ("foreign_reason",won,{"won_reason_code":"ci-foreign"},False,person_ids[0]),
                ("wrong_kind",won,{"won_reason_code":"ci-lost"},False,person_ids[0]),
                ("both",won,{"won_reason_code":"ci-won","lost_reason_code":"ci-lost"},False,person_ids[0]),
                ("foreign_stage",foreign,{},False,person_ids[0]),
                ("foreign_person",won,{"won_reason_code":"ci-won"},False,person_ids[1]),
                ("denied",denied,{},False,person_ids[0]),
                ("collision",won,{"won_reason_code":"ci-won"},False,person_ids[0]),
                ("closed",won,{"won_reason_code":"ci-won"},False,person_ids[0]),
            ):
                did=seed(deal,business_id=bid,person_id=pid,process_definition_id=proc_ids[0],
                    stage_id=source,code="CI-deal-"+label,title="CI deal "+label,amount=0,
                    created_by_user_id=uid,stage_entered_at=now,
                    closed_at=now if label=="closed" else None)
                sid=seed(seq,business_id=bid,name="CI deal sequence "+label,is_active=True)
                seq_ids.append(sid)
                owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                    action_type="update_deal_stage",action_config={"stage_id":dest,**config}))
                if second:
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=2,delay_hours=24,
                        action_type="update_deal_stage",action_config={"stage_id":target}))
                eid=seed(enr,business_id=bid,sequence_id=sid,entity_type="deal",entity_id=did,
                    status="candidate_ready" if label=="open" else "active",current_step_order=0,next_run_at=now-timedelta(minutes=1))
                cases[label]=(eid,did)
            for label,parent,state,stop,marker_value,tenant,kind in (
                ("ready","concurrent","candidate_ready",True,None,bid,"deal"),
                ("legacy","concurrent","active",True,None,bid,"deal"),
                ("processing","concurrent","processing",True,None,bid,"deal"),
                ("prior_cancel","concurrent","processing",True,"cancel_requested:customer_reply",bid,"deal"),
                ("optout","concurrent","candidate_ready",False,None,bid,"deal"),
                ("terminal","concurrent","completed",True,None,bid,"deal"),
                ("review","concurrent","review_required",True,"notification_outcome_unconfirmed",bid,"deal"),
                ("foreign","concurrent","candidate_ready",True,None,other_bid,"deal"),
                ("other_type","concurrent","candidate_ready",True,None,bid,"lead"),
                ("rollback_ready","rollback","candidate_ready",True,None,bid,"deal"),
                ("rollback_processing","rollback","processing",True,None,bid,"deal"),
            ):
                sid=seed(seq,business_id=tenant,name="CI closure peer "+label,
                    is_active=True,stop_on_close=stop)
                seq_ids.append(sid)
                did=cases[parent][1]
                eid=seed(enr,business_id=tenant,sequence_id=sid,entity_type=kind,entity_id=did,
                    status=state,current_step_order=1,
                    next_run_at=now+timedelta(days=1) if state in ("active","candidate_ready") else None,
                    completed_at=now if state=="completed" else None,last_error=marker_value)
                peers[label]=eid
                if state=="processing":
                    peer_claim_ids.append(seed(dedup,business_id=tenant,entity_type=kind,entity_id=did,
                        reminder_key=f"ci_closure_peer:{eid}:2"))
            owner.exec_driver_sql(POLICY_DDL)
            owner.exec_driver_sql(ADMISSION_DDL)
            owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {ADMISSION_SIGNATURE} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {ADMISSION_SIGNATURE} TO arc_clean_worker")
            for label,tenant,stop,action in (
                ("allowed",bid,True,"update_deal_stage"),
                ("second",bid,True,"update_deal_stage"),
                ("empty",bid,True,None),
                ("optout",bid,False,"update_deal_stage"),
                ("foreign",other_bid,True,"update_deal_stage"),
            ):
                sid=seed(seq,business_id=tenant,name="CI admission "+label,
                    is_active=True,stop_on_close=stop)
                seq_ids.append(sid)
                admission_sequences[label]=sid
                if action is not None:
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=2,
                        action_type=action,action_config={"stage_id":won,"won_reason_code":"ci-won"}))
            eid,did=cases["collision"]
            owner.execute(sa.text(f"""INSERT INTO {outbox}
                (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,created_at)
                VALUES (:bid,:eid,1,:did,:old,:new,:now)"""),
                dict(bid=bid,eid=eid,did=did,old=source,new=target,now=now))
            reason_count=owner.scalar(sa.select(sa.func.count()).select_from(reason))
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON TABLE {table} TO arc_clean_worker")
        committed=True
        with worker.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_worker_login":
                raise RuntimeError("Deal stage worker login mismatch")
            for sql in (
                "SELECT mobile FROM public.persons WHERE false",
                "UPDATE public.crm_close_reasons SET is_active=true WHERE false",
                "INSERT INTO public.crm_close_reasons (business_id,reason_type,code,name) SELECT 0,'won','x','x' WHERE false",
                "UPDATE public.crm_deals SET amount=0 WHERE false",
                "UPDATE public.crm_deals SET document_id=NULL WHERE false",
                "UPDATE public.crm_leads SET stage_id=0 WHERE false",
                f"UPDATE {outbox} SET status='pending' WHERE false",
                f"SELECT * FROM {outbox} WHERE false",
                f"DELETE FROM {outbox} WHERE false",
                f"SELECT * FROM {POLICY_TABLE} WHERE false",
                f"UPDATE {POLICY_TABLE} SET enabled=true WHERE false",
                f"INSERT INTO {POLICY_TABLE} (business_id,enabled) SELECT 0,true WHERE false",
                "INSERT INTO public.crm_sequence_enrollments (business_id) SELECT 0 WHERE false",
            ):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Deal stage unauthorized SQL allowed")
        if admit("allowed")!={"status":"admission_disabled_or_locked"}:
            raise RuntimeError("Missing admission policy did not fail closed")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.text(f"INSERT INTO {POLICY_TABLE}(business_id) VALUES (:bid)"),dict(bid=bid))
            owner.execute(sa.text(f"INSERT INTO {POLICY_TABLE}(business_id,enabled) VALUES (:bid,false)"),
                dict(bid=other_bid))
            flags=owner.execute(sa.text("""SELECT p.prosecdef,p.proconfig,
                NOT EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                    WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),
                has_function_privilege('arc_clean_worker',p.oid,'EXECUTE'),
                has_function_privilege('arc_clean_runtime',p.oid,'EXECUTE')
                FROM pg_proc p WHERE p.oid=CAST(:sig AS regprocedure)"""),dict(sig=ADMISSION_SIGNATURE)).one()
            if not flags[0] or flags[1]!=["search_path=pg_catalog, pg_temp"] or tuple(flags[2:])!=(True,True,False):
                raise RuntimeError("Admission function ACL or search_path mismatch")
        if admit("allowed")!={"status":"admission_disabled_or_locked"}:
            raise RuntimeError("Default admission policy allowed enrollment")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.text(f"UPDATE {POLICY_TABLE} SET enabled=true WHERE business_id=:bid"),dict(bid=bid))
        if admit("allowed",business=other_bid)!={"status":"admission_disabled_or_locked"}:
            raise RuntimeError("Admission ignored disabled business")
        if admit("foreign")!={"status":"sequence_unavailable_or_locked"}:
            raise RuntimeError("Admission accepted foreign sequence")
        for label in ("empty","optout"):
            if admit(label)!={"status":"sequence_unsupported"}:
                raise RuntimeError("Admission accepted unsupported sequence: "+label)
        if admit("allowed",parent="foreign_person")!={"status":"deal_ineligible"}:
            raise RuntimeError("Admission accepted foreign customer")
        if admit("allowed",parent="closed")!={"status":"deal_ineligible"}:
            raise RuntimeError("Admission accepted closed deal")
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.text(f"SELECT enabled FROM {POLICY_TABLE} WHERE business_id=:bid FOR UPDATE"),
                dict(bid=bid)).one()
            if admit("allowed")!={"status":"admission_disabled_or_locked"}:
                raise RuntimeError("Admission bypassed locked business policy")
            blocker.rollback()
        with worker.connect().execution_options(isolation_level="REPEATABLE READ") as isolated:
            result=isolated.execute(sa.text("SELECT public.arc_admit_deal_sequence_candidate(:bid,:sid,:did)"),
                dict(bid=bid,sid=admission_sequences["allowed"],did=cases["concurrent"][1])).scalar_one()
            if result!={"status":"unsupported_isolation"}:
                raise RuntimeError("SQL admission accepted stale snapshot isolation")
            isolated.rollback()
        with patch.object(triggers,"trigger_deal_stage_changed") as dispatch, \
                patch.object(triggers,"trigger_deal_closed") as close_dispatch:
            if tick("concurrent",other_bid)!="not_due_or_locked":
                raise RuntimeError("Deal enrollment tenant scope bypass")
            for label,expected in (
                ("missing","invalid_close_reason"),("inactive","invalid_close_reason"),
                ("foreign_reason","invalid_close_reason"),("wrong_kind","invalid_close_reason"),
                ("both","invalid_close_reason"),("foreign_stage","unsupported_or_ineligible"),
                ("foreign_person","unsupported_or_ineligible"),("denied","transition_denied"),
            ):
                if tick(label)!=expected:
                    raise RuntimeError("Invalid deal transition accepted: "+label)
                unchanged(label)
            if tick("closed")!="unsupported_or_ineligible":
                raise RuntimeError("Closed deal reopened")
            row,record,claims,intents=snapshot("closed")
            if row.current_step_order!=0 or record.closed_at!=now or record.stage_id!=source or claims or intents:
                raise RuntimeError("Closed deal modified")

            with fixture.connect() as blocker:
                check_fixture(blocker,marker,require_empty=False)
                blocker.execute(sa.select(deal.c.id).where(deal.c.id==cases["concurrent"][1]).with_for_update()).one()
                if tick("concurrent")!="unsupported_or_ineligible":
                    raise RuntimeError("Locked deal not skipped")
                blocker.rollback()

            unchanged("concurrent")
            # Hold an actual admission transaction open to prove both competing
            # admission and closure refuse the locked deal.
            with worker.connect() as admitting:
                result=admitting.execute(sa.text("SELECT public.arc_admit_deal_sequence_candidate(:bid,:sid,:did)"),
                    dict(bid=bid,sid=admission_sequences["allowed"],did=cases["concurrent"][1])).scalar_one()
                if result.get("status")!="admitted" or type(result.get("enrollment_id")) is not int:
                    raise RuntimeError("Enabled candidate admission failed")
                peers["admitted"]=result["enrollment_id"]
                if admit("allowed")!={"status":"deal_unavailable_or_locked"}:
                    raise RuntimeError("Concurrent admission bypassed deal lock")
                if tick("concurrent")!="unsupported_or_ineligible":
                    raise RuntimeError("Closure bypassed in-flight admission lock")
                unchanged("concurrent")
                admitting.commit()
            row=peer_snapshot("admitted")
            if (row.status!="candidate_ready" or row.current_step_order!=0
                    or row.next_run_at<now+timedelta(hours=1,minutes=59)
                    or row.completed_at is not None or row.last_error is not None):
                raise RuntimeError("Admitted enrollment state mismatch")
            if admit("allowed")!={"status":"enrollment_exists"}:
                raise RuntimeError("Duplicate enrollment admitted")
            peer_before={label:peer_snapshot(label) for label in peers}
            if tick("concurrent")!="closure_cohort_conflict":
                raise RuntimeError("Deal closure adopted legacy active sibling")
            unchanged("concurrent")
            if any(peer_snapshot(label)!=before for label,before in peer_before.items()):
                raise RuntimeError("Legacy cohort refusal mutated sibling")
            # Synthetic fixture transition, not a production adoption path.
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.update(enr).where(enr.c.id==peers["legacy"])
                    .values(status="candidate_ready"))
            peer_before["legacy"]=peer_snapshot("legacy")
            with fixture.connect() as blocker:
                check_fixture(blocker,marker,require_empty=False)
                blocker.execute(sa.select(enr.c.id).where(enr.c.id==peers["ready"])
                    .with_for_update()).one()
                if tick("concurrent")!="closure_busy":
                    raise RuntimeError("Deal closure ignored locked stop-on-close sibling")
                unchanged("concurrent")
                if any(peer_snapshot(label)!=before for label,before in peer_before.items()):
                    raise RuntimeError("Locked sibling caused partial cancellation")
                blocker.rollback()
            entered=Event()
            release=Event()
            class PausingSession(Session):
                def flush(self,objects=None):
                    super().flush(objects)
                    if not entered.is_set():
                        entered.set()
                        if not release.wait(15):
                            raise RuntimeError("Deal stage worker release timeout")
            with ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(tick,"concurrent",bid,PausingSession)
                try:
                    if not entered.wait(15):
                        raise RuntimeError("Deal stage worker did not flush")
                    unchanged("concurrent")
                    if any(peer_snapshot(label)!=before for label,before in peer_before.items()):
                        raise RuntimeError("Uncommitted group cancellation became visible")
                    if admit("second")!={"status":"deal_unavailable_or_locked"}:
                        raise RuntimeError("Admission bypassed in-flight closure")
                    if pool.submit(tick,"concurrent").result(timeout=15)!="not_due_or_locked":
                        raise RuntimeError("Concurrent deal enrollment double claim")
                finally:
                    release.set()
                if first.result(timeout=15)!="deal_closed":
                    raise RuntimeError("Won closure failed")
            for label in ("ready","legacy"):
                row=peer_snapshot(label)
                if (row.status!="cancelled" or row.current_step_order!=1
                        or row.next_run_at is not None or row.completed_at is None
                        or row.last_error!="deal_closed"):
                    raise RuntimeError("Eligible deal sibling not cancelled: "+label)
            row=peer_snapshot("admitted")
            if (row.status!="cancelled" or row.current_step_order!=0 or row.next_run_at is not None
                    or row.completed_at is None or row.last_error!="deal_closed"):
                raise RuntimeError("Admission committed before closure escaped sibling cancellation")
            if admit("second")!={"status":"deal_ineligible"}:
                raise RuntimeError("Admission accepted a committed closed deal")
            processing=peer_snapshot("processing")
            if (processing.status!="processing" or processing.current_step_order!=1
                    or processing.next_run_at is not None or processing.completed_at is not None
                    or processing.last_error!="cancel_requested:deal_closed"):
                raise RuntimeError("In-flight sibling claim discarded")
            for label in ("prior_cancel","optout","terminal","review","foreign","other_type",
                          "rollback_ready","rollback_processing"):
                if peer_snapshot(label)!=peer_before[label]:
                    raise RuntimeError("Unrelated or protected sibling mutated: "+label)
            if tick("lost")!="deal_closed":
                raise RuntimeError("Lost closure failed")
            for label,dest,kind,reason_code in (
                ("concurrent",won,"won","ci-won"),("lost",lost,"lost","ci-lost"),
            ):
                row,record,claims,intents=snapshot(label)
                if (row.status!="completed" or row.current_step_order!=1 or row.next_run_at is not None
                        or row.completed_at is None or record.stage_id!=dest or record.closed_at is None
                        or record.stage_entered_at!=record.closed_at or record.document_id is not None
                        or record.won_reason_code!=(reason_code if kind=="won" else None)
                        or record.lost_reason_code!=(reason_code if kind=="lost" else None)
                        or claims!=1 or intents!=[(cases[label][1],source,dest,kind,reason_code,"pending")]
                        or tick(label)!="not_due_or_locked"):
                    raise RuntimeError("Terminal deal state or outbox mismatch: "+label)
            if tick("open")!="stage_changed":
                raise RuntimeError("Nonterminal stage transition failed")
            row,record,claims,intents=snapshot("open")
            if (row.status!="candidate_ready" or row.current_step_order!=1 or row.next_run_at<=now+timedelta(hours=23)
                    or record.stage_id!=target or record.closed_at is not None or claims!=1
                    or intents!=[(cases["open"][1],source,target,None,None,"pending")]):
                raise RuntimeError("Nonterminal stage state mismatch")
            if tick("noop")!="no_change":
                raise RuntimeError("Deal no-op failed")
            row,record,claims,intents=snapshot("noop")
            if row.status!="completed" or record.stage_id!=source or record.stage_entered_at!=now or claims!=1 or intents:
                raise RuntimeError("Deal no-op emitted an event")
            try:
                tick("collision")
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23505":
                    raise
            else:
                raise RuntimeError("Historical deal intent adopted")
            row,record,claims,intents=snapshot("collision")
            if (row.current_step_order!=0 or record.stage_id!=source or record.closed_at is not None or claims
                    or intents!=[(cases["collision"][1],source,target,None,None,"pending")]):
                raise RuntimeError("Historical deal intent or closure mutated")
            try:
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                        ADD CONSTRAINT arc_ci_deal_progress_failure CHECK (status<>'completed') NOT VALID""")
                try:
                    tick("rollback")
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="23514":
                        raise
                else:
                    raise RuntimeError("Deal progress fault did not surface")
                unchanged("rollback")
                for label in ("rollback_ready","rollback_processing"):
                    if peer_snapshot(label)!=peer_before[label]:
                        raise RuntimeError("Deal closure rollback lost sibling state")
            finally:
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                        DROP CONSTRAINT IF EXISTS arc_ci_deal_progress_failure""")
            if tick("rollback")!="deal_closed" or tick("rollback")!="not_due_or_locked":
                raise RuntimeError("Deal closure retry failed")
            row,record,claims,intents=snapshot("rollback")
            if (row.status!="completed" or record.stage_id!=won or record.closed_at is None
                    or record.won_reason_code!="ci-won" or claims!=1
                    or intents!=[(cases["rollback"][1],source,won,"won","ci-won","pending")]):
                raise RuntimeError("Deal closure retry not atomic")
            ready=peer_snapshot("rollback_ready")
            processing=peer_snapshot("rollback_processing")
            if (ready.status!="cancelled" or ready.current_step_order!=1
                    or ready.last_error!="deal_closed" or ready.next_run_at is not None
                    or ready.completed_at is None
                    or processing.status!="processing"
                    or processing.last_error!="cancel_requested:deal_closed"
                    or processing.current_step_order!=1 or processing.next_run_at is not None):
                raise RuntimeError("Deal closure retry did not atomically cancel siblings")
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                if observer.scalar(sa.select(sa.func.count()).select_from(dedup)
                        .where(dedup.c.id.in_(peer_claim_ids)))!=len(peer_claim_ids):
                    raise RuntimeError("Deal closure discarded in-flight dedup claims")
            if dispatch.called or close_dispatch.called:
                raise RuntimeError("Workflow directly invoked during deal transaction")
        with fixture.connect() as observer:
            if observer.scalar(sa.select(sa.func.count()).select_from(reason))!=reason_count:
                raise RuntimeError("Close reason validation seeded data")
        receipt["crm_deal_stage_candidate_concurrent_verified"]=True
        receipt["crm_deal_stage_candidate_won_lost_verified"]=True
        receipt["crm_deal_stage_candidate_readonly_reasons_verified"]=True
        receipt["crm_deal_stage_candidate_atomic_outbox_verified"]=True
        receipt["crm_deal_stage_candidate_rollback_retry_verified"]=True
        receipt["crm_deal_stage_candidate_scope_verified"]=True
        receipt["crm_deal_stage_candidate_sql_denials_verified"]=13
        receipt["crm_unified_deal_stage_route_verified"]=True
        receipt["crm_deal_stage_candidate_fixtures_verified"]=15
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.text(f"UPDATE {POLICY_TABLE} SET enabled=false WHERE business_id=:bid"),dict(bid=bid))
        if admit("second",parent="open")!={"status":"admission_disabled_or_locked"}:
            raise RuntimeError("Admission disable did not block new enrollment")
        receipt["crm_deal_admission_default_disabled_verified"]=True
        receipt["crm_deal_admission_duplicate_refusal_verified"]=True
        receipt["crm_deal_admission_closure_lock_order_verified"]=True
        receipt["crm_deal_admission_restricted_routine_verified"]=True
        receipt["crm_deal_admission_read_committed_verified"]=True
        receipt["crm_deal_admission_scope_and_policy_verified"]=True
        receipt["crm_deal_sibling_cancellation_fixtures_verified"]=12
        receipt["crm_deal_sibling_legacy_conflict_verified"]=True
        receipt["crm_deal_sibling_lock_refusal_verified"]=True
        receipt["crm_deal_sibling_scope_and_policy_verified"]=True
        receipt["crm_deal_sibling_processing_claim_preserved_verified"]=True
        receipt["crm_deal_sibling_atomic_rollback_retry_verified"]=True
        # These processing siblings are synthetic cancellation fixtures. Their
        # durable state has already been checked; remove only those fixtures
        # before testing the independent outbox-only drain blocker.
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.delete(enr).where(enr.c.id.in_(
                [peers[label] for label in ("processing","prior_cancel","rollback_processing")])))
        rehearse_stage_outbox_dispatch_candidate(fixture,marker,worker,bid,other_bid,"deal",
            cases["concurrent"][0],cases["lost"][0],receipt)
        rehearse_lifecycle_admin_api(fixture,marker,ids,cases["open"][0],receipt)
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP FUNCTION {ADMISSION_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {POLICY_TABLE}")
                owner.exec_driver_sql(f"DROP TABLE {outbox}")
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_type=="deal",
                    dedup.c.entity_id.in_([did for _,did in cases.values()]),
                    dedup.c.reminder_key.in_([key(label) for label in cases])))
                owner.execute(sa.delete(dedup).where(dedup.c.id.in_(peer_claim_ids)))
                owner.execute(sa.delete(enr).where(enr.c.id.in_(
                    [eid for eid,_ in cases.values()]+list(peers.values()))))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(seq_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(seq_ids)))
                owner.execute(sa.delete(deal).where(deal.c.id.in_([did for _,did in cases.values()])))
                owner.execute(sa.delete(stage).where(stage.c.process_definition_id.in_(proc_ids)))
                owner.execute(sa.delete(proc).where(proc.c.id.in_(proc_ids)))
                owner.execute(sa.delete(person).where(person.c.id.in_(person_ids)))
                owner.execute(sa.delete(reason).where(reason.c.id.in_(reason_ids)))
                for privilege,table in reversed(grants):
                    if table!=outbox:
                        owner.exec_driver_sql(f"REVOKE {privilege} ON TABLE {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Deal stage candidate schema or ACL cleanup mismatch")
    receipt["crm_deal_stage_candidate_verified"]=True
    receipt["crm_deal_stage_candidate_outbox_migration_applied"]=False
    receipt["crm_deal_stage_candidate_workflow_dispatch_verified"]=False
    receipt["crm_deal_stage_candidate_cross_enrollment_cancel_verified"]=True
    receipt["crm_deal_sibling_concurrent_admission_fence_verified"]=True
    receipt["crm_deal_admission_database_wide_fence_verified"]=False
    receipt["crm_deal_admission_live_policy_migration_applied"]=False
    receipt["crm_deal_sibling_live_legacy_coordination_verified"]=False
    receipt["crm_deal_stage_candidate_default_scheduler_wired"]=False




def rehearse_sms_sequence_candidate(fixture,marker,worker,ids,receipt):
    """Real PostgreSQL quota reservations; synthetic callbacks only."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup,Lead)
    from app.services import crm_automation_service as service

    receipt["phase"]="crm_sms_sequence_candidate"
    bid,uid,base_lead,_=ids["enabled"]
    other_bid,_,_,_=ids["disabled"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    leads=Lead.__table__
    grants=[("SELECT","public.crm_sequences"),
            ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments")]
    seqs={}
    cases={}
    committed=False
    now=datetime.utcnow()
    def key(label):
        eid,sid=cases[label]
        return f"seq_sms_candidate:{sid}:{eid}:1"
    def tick(label,dispatch,business=bid):
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            if label in ("first","second","independent"):
                return service.tick_one_sequence_candidate(db,business_id=business,
                    enrollment_id=cases[label][0],notify_dispatch=lambda *_: False,
                    sms_dispatch=dispatch)
            return service.tick_sms_sequence_candidate(db,business_id=business,
                enrollment_id=cases[label][0],dispatch=dispatch)
    def cancel(label):
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            return service.cancel_sequence_candidate(db,business_id=bid,
                enrollment_id=cases[label][0],entity_type="lead",entity_id=lid,when="reply")
    def snapshot(label):
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            row=observer.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,
                enr.c.completed_at,enr.c.last_error).where(enr.c.id==cases[label][0])).one()
            claims=observer.execute(sa.select(dedup.c.sent_at).where(
                dedup.c.business_id==bid,dedup.c.entity_type=="lead",dedup.c.entity_id==lid,
                dedup.c.reminder_key==key(label))).scalars().all()
            return row,claims
    def untouched(label):
        row,claims=snapshot(label)
        if row.status!=("candidate_ready" if label in ("first","second","independent") else "active") or row.current_step_order!=0 or row.next_run_at is None or claims:
            raise RuntimeError("SMS rejected enrollment changed: "+label)
    calls=[]
    rejected=[]
    def forbidden(mobile,message):
        rejected.append(True)
        return False
    def success(mobile,message):
        if mobile!="0000000000" or message!="CI SMS Synthetic":
            raise RuntimeError("SMS synthetic payload mismatch")
        calls.append(True)
        return True
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            base=owner.execute(sa.select(leads.c.process_definition_id,leads.c.stage_id)
                .where(leads.c.id==base_lead)).one()
            lid=owner.execute(sa.insert(leads).values(business_id=bid,process_definition_id=base[0],
                stage_id=base[1],code="CI-sms-lead",name="Synthetic",mobile="0000000000",
                created_by_user_id=uid).returning(leads.c.id)).scalar_one()
            for group,cap,action,template in (
                ("limited",1,"send_sms","CI SMS {{name}}"),
                ("independent",1,"send_sms","CI SMS {{name}}"),
                ("historical",1,"send_sms","CI SMS {{name}}"),
                ("fault",1,"send_sms","CI SMS {{name}}"),
                ("cancel",1,"send_sms","CI SMS {{name}}"),
                ("invalid",0,"send_sms","CI SMS {{name}}"),
                ("blank",1,"send_sms","{{missing}}"),
                ("unsupported",1,"create_task","CI SMS {{name}}"),
            ):
                sid=owner.execute(sa.insert(seq).values(business_id=bid,name="CI SMS "+group,
                    is_active=True,sms_daily_cap=cap,stop_on_reply=True).returning(seq.c.id)).scalar_one()
                seqs[group]=sid
                owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                    action_type=action,action_config={"message":template}))
                if group=="cancel":
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=2,delay_hours=24,
                        action_type="send_sms",action_config={"message":template}))
            for label,group in (
                ("first","limited"),("second","limited"),("independent","independent"),
                ("old_claim","historical"),("new_day","historical"),("fault","fault"),
                ("fault_peer","fault"),("cancel","cancel"),("invalid","invalid"),
                ("blank","blank"),("unsupported","unsupported"),
            ):
                sid=seqs[group]
                eid=owner.execute(sa.insert(enr).values(business_id=bid,sequence_id=sid,
                    entity_type="lead",entity_id=lid,status="candidate_ready" if label in ("first","second","independent") else "active",current_step_order=0,
                    next_run_at=now-timedelta(minutes=1)).returning(enr.c.id)).scalar_one()
                cases[label]=(eid,sid)
            owner.execute(sa.insert(dedup).values(business_id=bid,entity_type="lead",entity_id=lid,
                reminder_key=key("old_claim"),sent_at=now-timedelta(days=2)))
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON TABLE {table} TO arc_clean_worker")
        committed=True
        with worker.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_worker_login":
                raise RuntimeError("SMS worker login mismatch")
            for sql in ("DELETE FROM public.crm_reminder_dedup WHERE false",
                        "UPDATE public.crm_reminder_dedup SET sent_at=now() WHERE false",
                        "UPDATE public.crm_sequences SET sms_daily_cap=100 WHERE false",
                        "UPDATE public.crm_leads SET mobile='0' WHERE false"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("SMS worker unauthorized write allowed")
        if tick("first",forbidden,other_bid)!="not_due_or_locked":
            raise RuntimeError("SMS business scope bypass")
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.text("SELECT pg_advisory_xact_lock(1095910227,:sid)"),
                dict(sid=seqs["limited"]))
            if tick("first",forbidden)!="quota_busy":
                raise RuntimeError("SMS quota lock not enforced")
            blocker.rollback()
        untouched("first")
        def batch(limit=100):
            return service.tick_sequence_batch_candidate(
                lambda: Session(worker,autoflush=False,expire_on_commit=False),
                business_id=bid,limit=limit,notify_dispatch=lambda *_: False,
                sms_dispatch=forbidden)
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.text("SELECT pg_advisory_xact_lock(1095910227,:sid)"),
                dict(sid=seqs["limited"]))
            if batch(limit=1)!={"selected":1,"outcomes":{"quota_busy":1},"scheduling":{"rescheduled":1}}:
                raise RuntimeError("SMS quota contention backoff mismatch")
            row,claims=snapshot("first")
            if row.next_run_at<now+timedelta(seconds=29) or row.last_error!="scheduler_quota_busy" or claims:
                raise RuntimeError("SMS busy backoff changed claim")
            blocker.rollback()
        # Fixture owner restores the due timestamp to continue existing race tests.
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.update(enr).where(enr.c.id==cases["first"][0]).values(
                next_run_at=now-timedelta(minutes=1),last_error=None))
        for label,expected in (("invalid","invalid_cap"),("blank","invalid_config"),
                               ("unsupported","unsupported_or_ineligible")):
            if tick(label,forbidden)!=expected:
                raise RuntimeError("Invalid SMS action accepted: "+label)
            untouched(label)
        entered=Event()
        release=Event()
        def uncertain(mobile,message):
            row,claims=snapshot("first")
            if (row.status!="processing" or row.current_step_order!=0 or row.next_run_at is not None
                    or len(claims)!=1 or mobile!="0000000000" or message!="CI SMS Synthetic"):
                raise RuntimeError("SMS reservation not committed before callback")
            calls.append(True)
            entered.set()
            if not release.wait(15):
                raise RuntimeError("SMS callback release timeout")
            return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(tick,"first",uncertain)
            try:
                if not entered.wait(15):
                    raise RuntimeError("SMS first worker did not dispatch")
                if pool.submit(tick,"second",forbidden).result(timeout=15)!="quota_exhausted":
                    raise RuntimeError("Concurrent SMS cap exceeded")
                untouched("second")
                if tick("first",forbidden)!="not_due_or_locked":
                    raise RuntimeError("SMS same enrollment reclaimed")
                if tick("independent",success)!="reported_success":
                    raise RuntimeError("Independent sequence quota incorrectly blocked")
            finally:
                release.set()
            if first.result(timeout=15)!="review_required":
                raise RuntimeError("Ambiguous SMS incorrectly confirmed")
        row,claims=snapshot("first")
        if row.status!="review_required" or row.last_error!="sms_outcome_unconfirmed" or len(claims)!=1:
            raise RuntimeError("Uncertain SMS reservation not retained")
        if tick("second",forbidden)!="quota_exhausted":
            raise RuntimeError("Uncertain SMS freed quota")
        if tick("old_claim",forbidden)!="already_claimed":
            raise RuntimeError("Historical SMS claim replayed across day boundary")
        if tick("new_day",success)!="reported_success":
            raise RuntimeError("Historical day incorrectly charged to current quota")
        row,claims=snapshot("new_day")
        if row.status!="completed" or row.current_step_order!=1 or len(claims)!=1:
            raise RuntimeError("New day SMS outcome mismatch")

        def cancelled_sender(mobile,message):
            if cancel("cancel")!="cancel_requested":
                raise RuntimeError("SMS cancellation not recorded")
            return success(mobile,message)
        if tick("cancel",cancelled_sender)!="cancelled_after_dispatch":
            raise RuntimeError("In-flight SMS cancellation ignored")
        row,claims=snapshot("cancel")
        if (row.status!="cancelled" or row.current_step_order!=1 or row.next_run_at is not None
                or row.last_error!="customer_reply" or len(claims)!=1):
            raise RuntimeError("SMS cancellation outcome mismatch")
        try:
            def final_fault(mobile,message):
                success(mobile,message)
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                        ADD CONSTRAINT arc_ci_sms_outcome_fault CHECK (status<>'completed') NOT VALID""")
                return True
            try:
                tick("fault",final_fault)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="23514":
                    raise
            else:
                raise RuntimeError("SMS outcome write fault not surfaced")
            row,claims=snapshot("fault")
            if (row.status!="processing" or row.current_step_order!=0 or len(claims)!=1
                    or tick("fault",forbidden)!="not_due_or_locked"
                    or tick("fault_peer",forbidden)!="quota_exhausted"):
                raise RuntimeError("SMS final write fault lost reservation")
        finally:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql("""ALTER TABLE public.crm_sequence_enrollments
                    DROP CONSTRAINT IF EXISTS arc_ci_sms_outcome_fault""")
        if batch()!= {"selected":1,"outcomes":{"quota_exhausted":1},"scheduling":{"rescheduled":1}}:
            raise RuntimeError("SMS exhausted quota scheduling mismatch")
        row,claims=snapshot("second")
        if (row.status!="candidate_ready" or row.current_step_order!=0 or claims
                or row.next_run_at<=datetime.utcnow()
                or row.last_error!="scheduler_quota_exhausted"):
            raise RuntimeError("SMS quota defer altered enrollment claim")
        if batch()!= {"selected":0,"outcomes":{},"scheduling":{}}:
            raise RuntimeError("SMS quota-deferred enrollment repeatedly selected")
        receipt["crm_scheduler_sms_quota_busy_backoff_verified"]=True
        receipt["crm_scheduler_sms_quota_exhaustion_backoff_verified"]=True
        if rejected or len(calls)!=5:
            raise RuntimeError("SMS callback count mismatch")
        receipt["crm_unified_sms_route_verified"]=True
        receipt["crm_sms_candidate_concurrent_cap_verified"]=True
        receipt["crm_sms_candidate_committed_reservation_verified"]=True
        receipt["crm_sms_candidate_uncertain_quota_retained_verified"]=True
        receipt["crm_sms_candidate_independent_sequence_verified"]=True
        receipt["crm_sms_candidate_historical_day_and_replay_verified"]=True
        receipt["crm_sms_candidate_final_write_failure_verified"]=True
        receipt["crm_sms_candidate_cancellation_verified"]=True
        receipt["crm_sms_candidate_sql_denials_verified"]=4
        receipt["crm_sms_candidate_enrollments_verified"]=11
        receipt["crm_sms_candidate_simulated_dispatches"]=5
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_id==lid,
                    dedup.c.reminder_key.in_([key(label) for label in cases])))
                owner.execute(sa.delete(enr).where(enr.c.id.in_([eid for eid,_ in cases.values()])))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(list(seqs.values()))))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(list(seqs.values()))))
                owner.execute(sa.delete(leads).where(leads.c.id==lid))
                for privilege,table in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON TABLE {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("SMS quota schema or ACL cleanup mismatch")
    receipt["crm_sms_candidate_verified"]=True
    receipt["crm_sms_candidate_real_provider_verified"]=False
    receipt["crm_sms_candidate_default_scheduler_wired"]=False
    receipt["crm_sms_candidate_mixed_mode_qualified"]=False




def rehearse_unified_sequence_batch(fixture,marker,worker,ids,receipt):
    """Verify cohort separation and bounded batch behavior with real SQL."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from unittest.mock import patch
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup)
    from app.services import crm_automation_service as service
    receipt["phase"]="crm_unified_sequence_batch"
    bid,uid,lid,_=ids["enabled"]
    other_bid,_,_,_=ids["disabled"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    grants=[("SELECT","public.crm_sequences"),
            ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments")]
    cases={}
    seq_ids=[]
    committed=False
    now=datetime.utcnow()
    def session_factory():
        return Session(worker,autoflush=False,expire_on_commit=False)
    def snapshot(label):
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            return observer.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,enr.c.last_error)
                .where(enr.c.id==cases[label])).one()
    sent=[]
    rejected=[]
    def notify(payload):
        sent.append(payload["title"])
        if payload["business_id"]!=bid or payload["user_id"]!=uid or payload["entity_id"]!=lid:
            raise RuntimeError("Unified batch payload scope mismatch")
        return payload["title"]=="batch-success"
    def sms(*args):
        rejected.append(True)
        return False
    def batch(limit=100,business=bid):
        return service.tick_sequence_batch_candidate(session_factory,business_id=business,limit=limit,
            notify_dispatch=notify,sms_dispatch=sms)
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            for label,state,due,action in (
                ("success","candidate_ready",now-timedelta(minutes=5),"notify_assignee"),
                ("unsupported","candidate_ready",now-timedelta(minutes=4),"unknown_action"),
                ("uncertain","candidate_ready",now-timedelta(minutes=3),"notify_assignee"),
                ("future","candidate_ready",now+timedelta(days=1),"notify_assignee"),
                ("legacy","active",now-timedelta(minutes=2),None),
                ("locked","candidate_ready",now+timedelta(days=2),"unknown_action"),
                ("peer","candidate_ready",now+timedelta(days=2),"unknown_action"),
                ("historical","candidate_ready",now+timedelta(days=2),"notify_assignee"),
                ("error","candidate_ready",now+timedelta(days=2),"notify_assignee"),
                ("stale","candidate_ready",now+timedelta(days=2),"notify_assignee"),
            ):
                sid=owner.execute(sa.insert(seq).values(business_id=bid,name="CI unified "+label,
                    is_active=True).returning(seq.c.id)).scalar_one()
                seq_ids.append(sid)
                if action:
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                        action_type=action,action_config={"title":"batch-"+label,"message":"CI"}))
                cases[label]=owner.execute(sa.insert(enr).values(business_id=bid,sequence_id=sid,
                    entity_type="lead",entity_id=lid,status=state,current_step_order=0,
                    next_run_at=due).returning(enr.c.id)).scalar_one()
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON TABLE {table} TO arc_clean_worker")
        committed=True
        with session_factory() as db:
            if service.tick_one_sequence_candidate(db,business_id=bid,enrollment_id=cases["legacy"],
                    notify_dispatch=notify,sms_dispatch=sms)!="not_due_or_locked":
                raise RuntimeError("Unified scheduler adopted legacy enrollment")
        with session_factory() as db:
            if service.tick_notification_sequence_candidate(db,business_id=bid,
                    enrollment_id=cases["success"])!="not_due_or_locked":
                raise RuntimeError("Default notification candidate adopted isolated enrollment")
        with patch.object(service,"_execute_sequence_step") as legacy_dispatch:
            with session_factory() as db:
                if service.tick_sequences(db)!={"processed":0,"completed":1,"errors":0}:
                    raise RuntimeError("Legacy scheduler processed isolated cohort")
            if legacy_dispatch.called:
                raise RuntimeError("Legacy scheduler dispatched candidate action")
        if snapshot("legacy").status!="completed" or snapshot("success").status!="candidate_ready":
            raise RuntimeError("Legacy scheduler changed wrong cohort")
        if batch(business=other_bid)!={"selected":0,"outcomes":{},"scheduling":{}}:
            raise RuntimeError("Unified batch tenant scope bypass")
        if batch(limit=1)!={"selected":1,"outcomes":{"reported_success":1},"scheduling":{}}:
            raise RuntimeError("Unified batch ordering or bound mismatch")
        if sent!=["batch-success"] or snapshot("success").status!="completed":
            raise RuntimeError("Unified batch success mismatch")
        if batch(limit=2)!={"selected":2,"outcomes":{"unsupported_or_ineligible":1,"review_required":1},"scheduling":{"rescheduled":1}}:
            raise RuntimeError("Unified batch unsupported outcome blocked later item")
        if (snapshot("unsupported").status!="candidate_ready"
                or snapshot("unsupported").next_run_at<now+timedelta(minutes=14)
                or snapshot("unsupported").last_error!="scheduler_unsupported_or_ineligible"
                or snapshot("uncertain").status!="review_required"
                or snapshot("future").status!="candidate_ready"
                or sent!=["batch-success","batch-uncertain"] or rejected):
            raise RuntimeError("Unified batch status or dispatch mismatch")
        if batch()!= {"selected":0,"outcomes":{},"scheduling":{}}:
            raise RuntimeError("Unified batch replayed terminal or uncertain action")
        if sent!=["batch-success","batch-uncertain"]:
            raise RuntimeError("Unified batch dispatched duplicate")
        # Activate a second cohort only after the first bounded pass is complete.
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            for offset,label in enumerate(("locked","peer","historical","error")):
                owner.execute(sa.update(enr).where(enr.c.id==cases[label]).values(
                    next_run_at=now-timedelta(minutes=10-offset)))
            owner.execute(sa.insert(dedup).values(business_id=bid,entity_type="lead",entity_id=lid,
                reminder_key=f"seq_notify:{cases['historical']}:1",sent_at=now-timedelta(days=1)))
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.select(enr.c.id).where(enr.c.id==cases["locked"]).with_for_update()).one()
            if batch(limit=1)!={"selected":1,"outcomes":{"unsupported_or_ineligible":1},
                                "scheduling":{"rescheduled":1}}:
                raise RuntimeError("Locked oldest row blocked a later enrollment")
            if (snapshot("locked").next_run_at!=now-timedelta(minutes=10)
                    or snapshot("peer").next_run_at<now+timedelta(minutes=14)):
                raise RuntimeError("Locked or deferred peer changed incorrectly")
            blocker.rollback()
        original_tick=service.tick_one_sequence_candidate
        def fault_tick(db,**kwargs):
            if kwargs["enrollment_id"]==cases["error"]:
                raise RuntimeError("CI synthetic scheduler fault")
            return original_tick(db,**kwargs)
        with patch.object(service,"tick_one_sequence_candidate",side_effect=fault_tick):
            if batch(limit=3)!={"selected":3,"outcomes":{"unsupported_or_ineligible":1,
                    "already_claimed":1,"error":1},"scheduling":{"rescheduled":1,"quarantined":2}}:
                raise RuntimeError("Scheduler refusal quarantine mismatch")
        for label,reason in (("historical","scheduler_already_claimed"),("error","scheduler_error")):
            row=snapshot(label)
            if (row.status!="review_required" or row.current_step_order!=0
                    or row.next_run_at is not None or row.last_error!=reason):
                raise RuntimeError("Unsafe scheduler retry state: "+label)
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            owner.execute(sa.update(enr).where(enr.c.id==cases["stale"]).values(
                next_run_at=now-timedelta(minutes=1)))
        def cancel_then_refuse(db,**kwargs):
            if kwargs["enrollment_id"]!=cases["stale"]:
                raise RuntimeError("Unexpected stale fixture")
            with session_factory() as canceller:
                if service.cancel_sequence_candidate(canceller,business_id=bid,
                        enrollment_id=cases["stale"],entity_type="lead",entity_id=lid,
                        when="manual")!="cancelled":
                    raise RuntimeError("Stale fixture cancellation failed")
            return "unsupported_or_ineligible"
        with patch.object(service,"tick_one_sequence_candidate",side_effect=cancel_then_refuse):
            if batch()!= {"selected":1,"outcomes":{"unsupported_or_ineligible":1},
                          "scheduling":{"stale_or_locked":1}}:
                raise RuntimeError("Scheduler stale refusal overwrote cancellation")
        row=snapshot("stale")
        if row.status!="cancelled" or row.last_error!="manual_stop" or row.next_run_at is not None:
            raise RuntimeError("Stale scheduler maintenance corrupted cancellation")
        if batch()!={"selected":0,"outcomes":{},"scheduling":{}} or sent!=["batch-success","batch-uncertain"] or rejected:
            raise RuntimeError("Scheduler deferred or quarantined enrollment replayed")
        receipt["crm_scheduler_locked_head_skip_verified"]=True
        receipt["crm_scheduler_invalid_action_backoff_verified"]=True
        receipt["crm_scheduler_historical_claim_quarantine_verified"]=True
        receipt["crm_scheduler_error_quarantine_verified"]=True
        receipt["crm_scheduler_stale_cancellation_preserved_verified"]=True
        receipt["crm_unified_batch_cohort_separation_verified"]=True
        receipt["crm_unified_batch_limit_order_scope_verified"]=True
        receipt["crm_unified_batch_unsupported_and_uncertain_verified"]=True
        receipt["crm_unified_batch_fixtures_verified"]=10
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_id==lid,
                    dedup.c.reminder_key.in_([f"seq_notify:{eid}:1" for eid in cases.values()])))
                owner.execute(sa.delete(enr).where(enr.c.id.in_(list(cases.values()))))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(seq_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(seq_ids)))
                for privilege,table in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON TABLE {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Unified batch schema or ACL cleanup mismatch")
    receipt["crm_unified_batch_verified"]=True
    receipt["crm_unified_default_scheduler_wired"]=False
    receipt["crm_unified_live_enrollment_adoption_verified"]=False




def rehearse_sequence_lifecycle_candidate(fixture,marker,worker,ids,receipt):
    """Exercise actual candidate claims during owner-controlled lifecycle transitions."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup)
    from app.services import crm_automation_service as service
    from app.services.crm_sequence_lifecycle_candidate import (LIFECYCLE_TABLE,
        RUN_SIGNATURE,TRANSITION_SIGNATURE,candidate_can_run)
    from app.services.crm_sequence_admission_candidate import (POLICY_DDL,ADMISSION_DDL,
        POLICY_TABLE,ADMISSION_SIGNATURE,admit_deal_sequence_candidate)

    receipt["phase"]="crm_sequence_lifecycle_candidate"
    bid,uid,lid,_=ids["enabled"]
    missing_bid,_,_,_=ids["missing"]
    seq=CrmSequence.__table__
    step=CrmSequenceStep.__table__
    enr=CrmSequenceEnrollment.__table__
    dedup=CrmReminderDedup.__table__
    grants=[("SELECT","public.crm_sequences"),
            ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments")]
    cases={}
    seq_ids=[]
    committed=False
    now=datetime.utcnow()
    def factory():
        return Session(worker,autoflush=False,expire_on_commit=False)
    def transition(expected,target,business=bid):
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            return owner.execute(sa.text("SELECT public.arc_sequence_candidate_transition(:bid,:old,:new)"),
                dict(bid=business,old=expected,new=target)).scalar_one()
    def snapshot(label):
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            return owner.execute(sa.select(enr.c.status,enr.c.current_step_order,
                enr.c.next_run_at,enr.c.last_error).where(enr.c.id==cases[label])).one()
    calls=[]
    def forbidden(*args):
        calls.append("forbidden")
        return False
    def tick(label,notify=forbidden):
        with factory() as db:
            return service.tick_one_sequence_candidate(db,business_id=bid,enrollment_id=cases[label],
                notify_dispatch=notify,sms_dispatch=forbidden)
    def batch():
        return service.tick_sequence_batch_candidate(factory,business_id=bid,
            notify_dispatch=forbidden,sms_dispatch=forbidden)
    def admit():
        with factory() as db:
            return admit_deal_sequence_candidate(db,business_id=bid,sequence_id=2147483647,
                deal_id=2147483647)
    empty=dict(selected=0,outcomes={},scheduling={})
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            for label in ("first","peer"):
                sid=owner.execute(sa.insert(seq).values(business_id=bid,name="CI lifecycle "+label,
                    is_active=True).returning(seq.c.id)).scalar_one()
                seq_ids.append(sid)
                for order,delay in ((1,0),(2,24)):
                    owner.execute(sa.insert(step).values(sequence_id=sid,step_order=order,delay_hours=delay,
                        action_type="notify_assignee",action_config={"title":"CI "+label,"message":"CI"}))
                cases[label]=owner.execute(sa.insert(enr).values(business_id=bid,sequence_id=sid,
                    entity_type="lead",entity_id=lid,status="candidate_ready",current_step_order=0,
                    next_run_at=now-timedelta(minutes=1)).returning(enr.c.id)).scalar_one()
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON TABLE {table} TO arc_clean_worker")
            owner.exec_driver_sql(POLICY_DDL)
            owner.exec_driver_sql(ADMISSION_DDL)
            owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {ADMISSION_SIGNATURE} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {ADMISSION_SIGNATURE} TO arc_clean_worker")
            owner.execute(sa.text(f"INSERT INTO {POLICY_TABLE}(business_id,enabled) VALUES (:bid,true)"),
                dict(bid=bid))
        committed=True
        with worker.connect() as conn:
            for sql in (f"SELECT state FROM {LIFECYCLE_TABLE} WHERE false",
                        f"UPDATE {LIFECYCLE_TABLE} SET state='running' WHERE false",
                        f"INSERT INTO {LIFECYCLE_TABLE}(business_id) SELECT 0 WHERE false",
                        "SELECT public.arc_sequence_candidate_transition(0,'disabled','running')"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Unauthorized lifecycle operation allowed")
            if conn.scalar(sa.text("SELECT public.arc_sequence_candidate_can_run(:bid)"),
                    dict(bid=missing_bid)) is not False:
                raise RuntimeError("Missing lifecycle policy enabled execution")
        with worker.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            if conn.scalar(sa.text("SELECT public.arc_sequence_candidate_can_run(:bid)"),
                    dict(bid=bid)) is not False:
                raise RuntimeError("Lifecycle accepted stale isolation")
        with factory() as holder:
            if not candidate_can_run(holder,bid):
                raise RuntimeError("Running lifecycle denied shared claim lock")
            if transition("running","draining")!="missing_or_locked":
                raise RuntimeError("Drain bypassed claim transaction lock")
            holder.rollback()
        if (transition("disabled","running")!="stale_state"
                or transition("running","paused")!="invalid_transition"
                or transition("running","draining")!="transitioned"):
            raise RuntimeError("Lifecycle transition checks failed")
        if (tick("first")!="scheduler_disabled_or_locked" or batch()!=empty
                or admit()!={"status":"admission_disabled_or_locked"}):
            raise RuntimeError("Draining lifecycle admitted new work")
        if (transition("draining","paused")!="transitioned"
                or transition("paused","disabled")!="transitioned"):
            raise RuntimeError("Quiescent lifecycle could not pause and disable")
        if tick("first")!="scheduler_disabled_or_locked" or batch()!=empty:
            raise RuntimeError("Disabled lifecycle executed action")
        if transition("disabled","admission_enabled")!="transitioned":
            raise RuntimeError("Explicit admission lifecycle activation failed")
        if (tick("first")!="scheduler_disabled_or_locked" or batch()!=empty
                or admit()!={"status":"deal_unavailable_or_locked"}):
            raise RuntimeError("Admission-only lifecycle mixed admission and execution")
        if transition("admission_enabled","running")!="transitioned":
            raise RuntimeError("Lifecycle start failed")
        entered=Event()
        release=Event()
        def sender(payload):
            row=snapshot("first")
            if row.status!="processing" or row.next_run_at is not None or row.current_step_order!=0:
                raise RuntimeError("Lifecycle claim not committed before callback")
            if payload["business_id"]!=bid or payload["user_id"]!=uid:
                raise RuntimeError("Lifecycle callback scope mismatch")
            calls.append("first")
            entered.set()
            if not release.wait(15):
                raise RuntimeError("Lifecycle callback release timeout")
            return True
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(tick,"first",sender)
            try:
                if not entered.wait(15):
                    raise RuntimeError("Lifecycle callback not entered")
                if transition("running","draining")!="transitioned":
                    raise RuntimeError("Committed claim prevented drain")
                if (transition("draining","paused")!="processing_unresolved"
                        or tick("peer")!="scheduler_disabled_or_locked"
                        or batch()!=empty or admit()!={"status":"admission_disabled_or_locked"}):
                    raise RuntimeError("Drain did not block new work or preserve processing")
            finally:
                release.set()
            if first.result(timeout=15)!="reported_success":
                raise RuntimeError("In-flight claim could not settle during drain")
        row=snapshot("first")
        if row.status!="candidate_ready" or row.current_step_order!=1 or row.next_run_at is None:
            raise RuntimeError("Drain lost successful next-step state")
        if transition("draining","paused")!="transitioned":
            raise RuntimeError("Settled drain could not pause")
        with factory() as db:
            if service.tick_notification_sequence_candidate(db,business_id=bid,
                    enrollment_id=cases["peer"],ready_status="candidate_ready",
                    dispatch=forbidden)!="scheduler_disabled_or_locked":
                raise RuntimeError("Direct action bypassed paused lifecycle")
        if batch()!=empty or calls!=["first"] or snapshot("peer").status!="candidate_ready":
            raise RuntimeError("Paused lifecycle changed ready cohort")
        if transition("paused","running")!="transitioned":
            raise RuntimeError("Lifecycle resume failed")
        def uncertain(payload):
            calls.append("peer")
            return False
        if tick("peer",uncertain)!="review_required":
            raise RuntimeError("Resumed lifecycle did not preserve uncertain result")
        if (transition("running","draining")!="transitioned"
                or transition("draining","paused")!="transitioned"
                or transition("paused","disabled")!="transitioned"):
            raise RuntimeError("Uncertain terminal review prevented safe pause")
        if (snapshot("peer").status!="review_required" or snapshot("first").status!="candidate_ready"
                or batch()!=empty or calls!=["first","peer"]):
            raise RuntimeError("Disabled lifecycle reopened or adopted candidate work")
        receipt["crm_candidate_lifecycle_default_denied_verified"]=True
        receipt["crm_candidate_lifecycle_owner_transitions_verified"]=True
        receipt["crm_candidate_lifecycle_claim_lock_verified"]=True
        receipt["crm_candidate_lifecycle_admission_only_verified"]=True
        receipt["crm_candidate_lifecycle_drain_and_settle_verified"]=True
        receipt["crm_candidate_lifecycle_pause_resume_verified"]=True
        receipt["crm_candidate_lifecycle_review_and_cohort_preserved_verified"]=True
        receipt["crm_candidate_lifecycle_sql_denials_verified"]=4
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP FUNCTION {ADMISSION_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {POLICY_TABLE}")
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_id==lid,
                    dedup.c.reminder_key.in_([f"seq_notify:{eid}:1" for eid in cases.values()])))
                owner.execute(sa.delete(enr).where(enr.c.id.in_(list(cases.values()))))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(seq_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(seq_ids)))
                for privilege,table in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON TABLE {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Lifecycle schema or ACL cleanup mismatch")
    receipt["crm_candidate_lifecycle_verified"]=True
    receipt["crm_candidate_lifecycle_production_wired"]=False
    receipt["crm_candidate_lifecycle_outbox_dispatch_gated"]=True
    receipt["crm_candidate_lifecycle_outbox_production_schema_verified"]=False




def rehearse_processing_recovery_candidate(fixture,marker,worker,ids,receipt):
    """Real reservations, SQL admin quarantine, synthetic external callbacks."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session,sessionmaker
    from unittest.mock import patch
    from secrets import token_hex
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from adapters.api.v1.arc_crm_lifecycle_candidate import router
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.business_permission import BusinessPermission
    from app.core.security import hash_api_key
    import adapters.db.session as db_session
    from sqlalchemy.exc import DBAPIError
    from datetime import datetime,timedelta
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup,Lead,CrmProcessStage)
    from app.services import crm_automation_service as service
    from app.services.crm_sequence_processing_recovery_candidate import (
        CLAIMS_TABLE,AUDIT_TABLE,AUDIT_DDL,RESOLVE_DDL,RESOLVE_SIGNATURE)
    from app.services.crm_sequence_recovery_inventory_candidate import INVENTORY_DDL,INVENTORY_SIGNATURE
    receipt["phase"]="crm_processing_recovery_candidate"
    bid,uid,base_lid,_=ids["enabled"]
    other_bid,other_uid,_,_=ids["disabled"]
    _,reader_uid,_,_=ids["missing"]
    keys={u:token_hex(32) for u in (uid,other_uid,reader_uid)}
    lead_table="public.crm_sequence_stage_outbox"
    deal_table="public.crm_sequence_deal_stage_outbox"
    auth_grants=[("SELECT","public."+n) for n in ("users","api_keys","businesses","business_permissions")]+[("UPDATE (last_used_at)","public.api_keys")]
    seq,step,enr,dedup,leads=[m.__table__ for m in
        (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,CrmReminderDedup,Lead)]
    runtime=sa.create_engine(sa.URL.create("postgresql+psycopg2",username="arc_clean_login",
        password="arc-clean-runtime-fixture-only",host=HOST,port=PORT,database=DATABASE),
        poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    grants=[("SELECT","public.crm_sequences"),
            ("UPDATE (next_run_at,last_error,current_step_order)","public.crm_sequence_enrollments")]
    factory=sessionmaker(bind=runtime,autoflush=False,expire_on_commit=False)
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.include_router(router,prefix="/api/v1")
    def reject_owner(*args):
        raise RuntimeError("Processing recovery API attempted owner SQL")
    http_count=0
    def http(method,suffix,expected,actor=uid,business=bid,params=None,payload=None):
        nonlocal http_count
        headers={"Authorization":"ApiKey "+keys[actor],"Accept-Language":"fa","X-Calendar-Type":"gregorian"} if actor is not None else {}
        url=f"/api/v1/crm/businesses/{business}/automation/lifecycle/"+suffix
        sa.event.listen(db_session.engine,"before_cursor_execute",reject_owner)
        try:
            with patch.object(db_session,"SessionLocal",factory),TestClient(app) as client:
                response=client.request(method,url,headers=headers,params=params,json=payload)
        finally:
            sa.event.remove(db_session.engine,"before_cursor_execute",reject_owner)
        if response.status_code!=expected:
            receipt["crm_processing_recovery_unexpected_http_status"]=response.status_code
            receipt["crm_processing_recovery_expected_http_status"]=expected
            raise RuntimeError("Processing recovery HTTP mismatch")
        http_count+=1
        return response.json().get("data") if expected==200 else None
    def quarantine_http(label,expected,attested=True,actor=uid,business=bid,step_order=1):
        return http("POST","processing/quarantine",expected,actor=actor,business=business,
            payload={"enrollment_id":cases[label],"step_order":step_order,"worker_stopped_attested":attested})
    def inventory(expected=200,**params):
        return http("GET","recovery",expected,params=params)
    cases={}
    seq_ids=[]
    committed=False
    now=datetime.utcnow()
    def transition(old,new):
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            return owner.scalar(sa.text("SELECT public.arc_sequence_candidate_transition(:bid,:old,:new)"),
                dict(bid=bid,old=old,new=new))
    def resolve(label,actor=uid,attested=True,step_order=1,business=bid):
        with runtime.begin() as conn:
            return conn.scalar(sa.text("""SELECT public.arc_sequence_candidate_quarantine_processing(
                :bid,:actor,:eid,:step,:attested)"""),dict(bid=business,actor=actor,
                eid=cases[label],step=step_order,attested=attested))
    def tick(label,notify,sms):
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            return service.tick_one_sequence_candidate(db,business_id=bid,enrollment_id=cases[label],
                notify_dispatch=notify,sms_dispatch=sms)
    def snapshot(label):
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            row=owner.execute(sa.select(enr.c.status,enr.c.current_step_order,enr.c.next_run_at,
                enr.c.completed_at,enr.c.last_error).where(enr.c.id==cases[label])).one()
            claim=owner.execute(sa.text(f"""SELECT c.*,d.sent_at,d.reminder_key
                FROM {CLAIMS_TABLE} c JOIN public.crm_reminder_dedup d ON d.id=c.dedup_id
                WHERE c.enrollment_id=:eid"""),dict(eid=cases[label])).mappings().one_or_none()
            audit=owner.execute(sa.text(f"SELECT * FROM {AUDIT_TABLE} WHERE enrollment_id=:eid"),
                dict(eid=cases[label])).mappings().all()
            return row,dict(claim) if claim else None,[dict(a) for a in audit]
    rejected=[]
    def forbidden(*args):
        rejected.append(True)
        return False
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=security_manifest(owner,marker)
            structure=schema_manifest(owner)
            def seed(table,**values):
                return owner.execute(sa.insert(table).values(**values).returning(table.c.id)).scalar_one()
            base=owner.execute(sa.select(leads.c.process_definition_id,leads.c.stage_id)
                .where(leads.c.id==base_lid)).one()
            lid=seed(leads,business_id=bid,process_definition_id=base[0],stage_id=base[1],
                code="CI-processing-recovery",name="Synthetic",mobile="0000000000",created_by_user_id=uid)
            for label,action in (("notify","notify_assignee"),("sms","send_sms"),("legacy","notify_assignee")):
                sid=seed(seq,business_id=bid,name="CI processing "+label,is_active=True,
                    sms_daily_cap=1,stop_on_reply=True)
                seq_ids.append(sid)
                owner.execute(sa.insert(step).values(sequence_id=sid,step_order=1,delay_hours=0,
                    action_type=action,action_config={"message":"CI synthetic","title":"CI"}))
                cases[label]=seed(enr,business_id=bid,sequence_id=sid,entity_type="lead",entity_id=lid,
                    status="processing" if label=="legacy" else "candidate_ready",current_step_order=0,
                    next_run_at=None if label=="legacy" else now-timedelta(minutes=1))
            # Historical-looking reservation without isolated provenance.
            seed(dedup,business_id=bid,entity_type="lead",entity_id=lid,
                reminder_key=f"seq_notify:{cases['legacy']}:1",sent_at=now-timedelta(hours=2))
            cases["sms_peer"]=seed(enr,business_id=bid,sequence_id=seq_ids[1],entity_type="lead",
                entity_id=lid,status="candidate_ready",current_step_order=0,next_run_at=now-timedelta(minutes=1))
            owner.exec_driver_sql(f"""CREATE TABLE {lead_table} (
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
            )""")
            owner.exec_driver_sql(f"""CREATE TABLE {deal_table} (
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
            )""")
            owner.exec_driver_sql(INVENTORY_DDL)
            owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {INVENTORY_SIGNATURE} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {INVENTORY_SIGNATURE} TO arc_clean_runtime")
            for u,key in keys.items():
                owner.execute(sa.insert(ApiKey.__table__).values(user_id=u,key_hash=hash_api_key(key),key_type="session"))
            owner.execute(sa.insert(BusinessPermission.__table__).values(
                business_id=bid,user_id=reader_uid,business_permissions={"join":True,"crm":{"view":True}}))
            for privilege,table in auth_grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {table} TO arc_clean_runtime")
            synthetic_stage=seed(CrmProcessStage.__table__,process_definition_id=base[0],stage_code="ci_recovery",
                name="CI recovery stage",order_index=1,is_win=False,is_lost=False)
            # An independent terminal review intent exercises the Lead branch.
            lead_eid=seed(enr,business_id=bid,sequence_id=seq_ids[0],entity_type="lead",entity_id=lid,
                status="completed",current_step_order=1,completed_at=now)
            cases["lead_outbox"]=lead_eid
            owner.execute(sa.text(f"""INSERT INTO {lead_table}
                (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at,
                 status,claim_token,claimed_at,finished_at,error_code)
                VALUES (:bid,:eid,1,:lid,:old,:new,:now,'review_required',
                    '0123456789abcdef0123456789abcdef',:now,:now,'dispatch_outcome_unconfirmed')"""),
                dict(bid=bid,eid=lead_eid,lid=lid,old=base[1],new=synthetic_stage,now=now))
            for privilege,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON TABLE {table} TO arc_clean_worker")
            owner.exec_driver_sql(AUDIT_DDL)
            owner.exec_driver_sql(RESOLVE_DDL)
            owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {RESOLVE_SIGNATURE} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {RESOLVE_SIGNATURE} TO arc_clean_runtime")
        committed=True
        with runtime.connect() as conn:
            if conn.scalar(sa.text("SELECT current_user"))!="arc_clean_login":
                raise RuntimeError("Processing admin login mismatch")
            for sql in (f"SELECT * FROM {CLAIMS_TABLE}",f"SELECT * FROM {AUDIT_TABLE}",
                        f"UPDATE {CLAIMS_TABLE} SET claimed_at=now() WHERE false",
                        f"INSERT INTO {AUDIT_TABLE} (business_id) VALUES (0)",
                        "UPDATE public.crm_sequence_enrollments SET status='review_required' WHERE false"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501": raise
                else: raise RuntimeError("Processing admin unauthorized SQL allowed")
        with worker.connect() as conn:
            for sql in (f"UPDATE {CLAIMS_TABLE} SET claimed_at=now() WHERE false",
                        f"DELETE FROM {CLAIMS_TABLE} WHERE false",
                        "SELECT public.arc_sequence_candidate_quarantine_processing(0,0,0,0,true)"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501": raise
                else: raise RuntimeError("Processing worker unauthorized SQL allowed")
        # Previous lifecycle rehearsal ended disabled. Synthetic legacy row
        # blocks disabling, but must never be adopted by the recovery routine.
        if transition("disabled","admission_enabled")!="transitioned" or transition("admission_enabled","running")!="transitioned":
            raise RuntimeError("Processing fixture lifecycle activation failed")
        class SyntheticCrash(BaseException): pass
        def crash(mobile,message):
            if mobile!="0000000000" or message!="CI synthetic": raise RuntimeError("SMS fixture payload")
            row,claim,audit=snapshot("sms")
            if row.status!="processing" or claim is None or claim["action_type"]!="send_sms" or audit:
                raise RuntimeError("SMS provenance not committed before callback")
            raise SyntheticCrash()
        try:
            tick("sms",forbidden,crash)
        except SyntheticCrash: pass
        else: raise RuntimeError("Processing SMS crash not surfaced")
        if tick("sms_peer",forbidden,forbidden)!="quota_exhausted":
            raise RuntimeError("Interrupted SMS reservation did not consume quota")
        with Session(worker,autoflush=False,expire_on_commit=False) as db:
            if service.cancel_sequence_candidate(db,business_id=bid,enrollment_id=cases["sms"],
                    entity_type="lead",entity_id=lid,when="reply")!="cancel_requested":
                raise RuntimeError("SMS cancellation marker not recorded")
        entered=Event()
        release=Event()
        def late_sender(payload):
            row,claim,audit=snapshot("notify")
            if row.status!="processing" or claim is None or claim["action_type"]!="notify_assignee" or audit:
                raise RuntimeError("Notification provenance not committed before callback")
            entered.set()
            if not release.wait(90): raise RuntimeError("Synthetic callback release timeout")
            return True
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(tick,"notify",late_sender,forbidden)
            try:
                if not entered.wait(15): raise RuntimeError("Notification callback not entered")
                http("GET","recovery",401,actor=None)
                http("GET","recovery",403,actor=reader_uid)
                http("GET","recovery",403,actor=other_uid)
                http("GET","recovery",403,business=other_bid)
                if http("GET","recovery",200,actor=other_uid,business=other_bid)["items"]:
                    raise RuntimeError("Unified inventory leaked another business")
                quarantine_http("notify",403,actor=reader_uid)
                quarantine_http("notify",403,actor=other_uid)
                quarantine_http("notify",409)
                inventory(422,after_enrollment_id=1)
                inventory(422,limit=101)
                initial=inventory(status="unresolved")
                expected_sources={"notification":cases["notify"],"sms":cases["sms"],"unproven_processing":cases["legacy"]}
                if ({item["source"]:item["enrollment_id"] for item in initial["items"]}!=expected_sources
                        or any(item["eligible_for_quarantine"] for item in initial["items"])):
                    raise RuntimeError("Unified processing inventory scope mismatch")
                if resolve("notify")!="drain_required_or_locked":
                    raise RuntimeError("Running recovery allowed")
                if transition("running","draining")!="transitioned":
                    raise RuntimeError("Processing drain failed")
                if (resolve("notify")!="claim_not_stale" or resolve("notify",attested=False)!="attestation_required"
                        or resolve("notify",actor=other_uid)!="forbidden" or resolve("legacy")!="not_claimed_or_locked"
                        or resolve("notify",step_order=2)!="not_claimed_or_locked"):
                    raise RuntimeError("Processing recovery guards failed")
                # Artificially age only provenance; no change to the actual
                # dedup reservation timestamp or quota day.
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.execute(sa.text(f"""UPDATE {CLAIMS_TABLE} SET claimed_at=
                        (pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')-interval '2 hours'
                        WHERE enrollment_id IN (:a,:b)"""),dict(a=cases["notify"],b=cases["sms"]))
                first_page=inventory(limit=1)
                items=list(first_page["items"])
                page=first_page
                while page["has_more"]:
                    page=inventory(limit=1,**page["next_cursor"])
                    items.extend(page["items"])
                    if len(items)>4: raise RuntimeError("Unified inventory cursor loop")
                if [item["source"] for item in items]!=["lead_outbox","notification","sms","unproven_processing"]:
                    raise RuntimeError("Unified inventory cross-source pagination mismatch")
                expected_fields={"source","enrollment_id","step_order","status","claimed_at","stale",
                    "cancellation_requested","eligible_for_quarantine"}
                if (any(set(item)!=expected_fields for item in items)
                        or not items[1]["eligible_for_quarantine"] or not items[2]["eligible_for_quarantine"]
                        or not items[2]["cancellation_requested"]
                        or items[0]["eligible_for_quarantine"] or items[3]["eligible_for_quarantine"]
                        or items[3]["step_order"] is not None or items[3]["claimed_at"] is not None):
                    raise RuntimeError("Unified inventory redaction or eligibility mismatch")
                quarantine_http("sms",409,attested=False)
                quarantine_http("sms",422,attested="true")
                quarantine_http("sms",409,step_order=2)
                quarantine_http("legacy",409)
                before=snapshot("sms")
                with fixture.connect() as blocker:
                    check_fixture(blocker,marker,require_empty=False)
                    blocker.execute(sa.select(enr.c.id).where(enr.c.id==cases["sms"]).with_for_update()).one()
                    if resolve("sms")!="not_claimed_or_locked": raise RuntimeError("Locked processing row adopted")
                    blocker.rollback()
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    owner.exec_driver_sql(f"ALTER TABLE {AUDIT_TABLE} ADD CONSTRAINT arc_ci_processing_audit_fault CHECK (false) NOT VALID")
                try:
                    try: resolve("sms")
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="23514": raise
                    else: raise RuntimeError("Processing audit fault not surfaced")
                    if snapshot("sms")!=before: raise RuntimeError("Processing audit fault lost reservation")
                finally:
                    with fixture.begin() as owner:
                        check_fixture(owner,marker,require_empty=False)
                        owner.exec_driver_sql(f"ALTER TABLE {AUDIT_TABLE} DROP CONSTRAINT arc_ci_processing_audit_fault")
                result=quarantine_http("sms",200)
                if result!={"enrollment_id":cases["sms"],"step_order":1,"status":"review_required",
                            "delivery_confirmed":False,"replay_authorized":False,"quota_refunded":False}:
                    raise RuntimeError("Processing quarantine HTTP response mismatch")
                quarantine_http("sms",409)
                if resolve("sms")!="not_claimed_or_locked":
                    raise RuntimeError("SMS duplicate SQL resolution not refused")
                row,claim,audit=snapshot("sms")
                if (row.status!="review_required" or row.current_step_order!=0 or row.next_run_at is not None
                        or row.completed_at is not None or row.last_error!="processing_outcome_unconfirmed_after_cancel_requested:customer_reply"
                        or claim!=before[1] or len(audit)!=1 or audit[0]["dedup_id"]!=claim["dedup_id"]
                        or audit[0]["cancellation_marker"]!="cancel_requested:customer_reply"):
                    raise RuntimeError("SMS quarantine lost provenance or cancellation")
                quarantine_http("notify",200)
                review=inventory(status="review_required")
                if {item["source"] for item in review["items"]}!={"lead_outbox","notification","sms"} or any(
                        item["eligible_for_quarantine"] for item in review["items"]):
                    raise RuntimeError("Unified inventory lost processing review")
                if [item["source"] for item in inventory(status="unresolved")["items"]]!=["unproven_processing"]:
                    raise RuntimeError("Unified inventory did not retain unproven blocker")
            finally:
                release.set()
            try: future.result(timeout=15)
            except RuntimeError as exc:
                if str(exc)!="Sequence outcome compare-and-set refused": raise
            else: raise RuntimeError("Late notification outcome rewrote quarantine")
        row,claim,audit=snapshot("notify")
        if row.status!="review_required" or row.current_step_order!=0 or len(audit)!=1 or not claim:
            raise RuntimeError("Notification quarantine not retained")
        if transition("draining","paused")!="processing_unresolved":
            raise RuntimeError("Unproven legacy processing was silently resolved")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            # Only synthetic legacy fixture removal, not an operational recovery.
            owner.execute(sa.delete(enr).where(enr.c.id==cases["legacy"]))
        if transition("draining","paused")!="transitioned" or transition("paused","running")!="transitioned":
            raise RuntimeError("Resolved candidate could not pause and resume")
        if (tick("sms",forbidden,forbidden)!="not_due_or_locked"
                or tick("notify",forbidden,forbidden)!="not_due_or_locked"
                or tick("sms_peer",forbidden,forbidden)!="quota_exhausted" or rejected):
            raise RuntimeError("Quarantine replayed or refunded SMS quota")
        receipt["crm_processing_provenance_atomic_verified"]=True
        receipt["crm_processing_recovery_sms_quota_retained_verified"]=True
        receipt["crm_processing_recovery_cancellation_retained_verified"]=True
        receipt["crm_processing_recovery_late_finish_refused_verified"]=True
        receipt["crm_processing_recovery_audit_rollback_verified"]=True
        receipt["crm_processing_recovery_unproven_legacy_refused_verified"]=True
        receipt["crm_processing_recovery_sql_denials_verified"]=8
        receipt["crm_processing_recovery_http_cases_verified"]=http_count
        receipt["crm_unified_recovery_processing_and_lead_inventory_verified"]=True
        receipt["crm_unified_recovery_keyset_pagination_verified"]=True
    finally:
        runtime.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP FUNCTION {INVENTORY_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {lead_table}")
                owner.exec_driver_sql(f"DROP TABLE {deal_table}")
                owner.execute(sa.delete(ApiKey.__table__).where(ApiKey.user_id.in_(list(keys))))
                owner.execute(sa.delete(BusinessPermission.__table__).where(
                    BusinessPermission.business_id==bid,BusinessPermission.user_id==reader_uid))
                for privilege,table in reversed(auth_grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {table} FROM arc_clean_runtime")
                owner.exec_driver_sql(f"DROP FUNCTION {RESOLVE_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {AUDIT_TABLE}")
                owner.execute(sa.delete(dedup).where(dedup.c.business_id==bid,dedup.c.entity_id==lid))
                owner.execute(sa.delete(enr).where(enr.c.id.in_(list(cases.values()))))
                owner.execute(sa.delete(step).where(step.c.sequence_id.in_(seq_ids)))
                owner.execute(sa.delete(seq).where(seq.c.id.in_(seq_ids)))
                owner.execute(sa.delete(leads).where(leads.c.id==lid))
                owner.execute(sa.delete(CrmProcessStage.__table__).where(CrmProcessStage.__table__.c.id==synthetic_stage))
                for privilege,table in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON TABLE {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("Processing recovery cleanup mismatch")
    receipt["crm_processing_recovery_sql_contract_verified"]=True
    receipt["crm_processing_recovery_http_verified"]=True
    receipt["crm_unified_recovery_inventory_verified"]=True
    receipt["crm_unified_recovery_production_router_mounted"]=False
    receipt["crm_processing_recovery_external_worker_stop_verified"]=False




def rehearse_candidate_schema_migration(fixture,marker,ids,receipt):
    """Atomic installation, retained history and empty-only downgrade."""
    import sqlalchemy as sa
    from sqlalchemy.exc import DBAPIError
    from app.services.crm_sequence_schema_migration_candidate import (
        TABLES,ROUTINES,CORE_SCOPE_TABLES,install_candidate_schema,remove_empty_candidate_schema)
    from app.services.crm_sequence_lifecycle_candidate import LIFECYCLE_TABLE
    from app.services.crm_sequence_processing_recovery_candidate import CLAIMS_TABLE
    receipt["phase"]="crm_candidate_schema_migration"
    bid,_,lid,_=ids["enabled"]
    eid=ids["due_enrollment"]
    class SyntheticMigrationFault(Exception):
        pass
    with fixture.begin() as owner:
        check_fixture(owner,marker,require_empty=False)
        structure=schema_manifest(owner)
        security=security_manifest(owner,marker)
        try:
            with owner.begin_nested():
                install_candidate_schema(owner)
                raise SyntheticMigrationFault()
        except SyntheticMigrationFault:
            pass
        if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=security:
            raise RuntimeError("Candidate installation rollback mismatch")
        try:
            with owner.begin_nested():
                owner.exec_driver_sql("ALTER TABLE public.crm_leads ENABLE ROW LEVEL SECURITY")
                owner.exec_driver_sql("CREATE POLICY arc_ci_existing ON public.crm_leads FOR SELECT USING (false)")
                prior_structure=schema_manifest(owner)
                try:
                    with owner.begin_nested():
                        install_candidate_schema(owner)
                except RuntimeError as exc:
                    if str(exc)!="Candidate core RLS refused: existing policies or RLS flags": raise
                else: raise RuntimeError("Candidate install adopted preexisting RLS")
                if schema_manifest(owner)!=prior_structure:
                    raise RuntimeError("Candidate refusal changed preexisting RLS")
                raise SyntheticMigrationFault()
        except SyntheticMigrationFault:
            pass
        install_candidate_schema(owner)
        for table,commands in CORE_SCOPE_TABLES.items():
            flags=owner.execute(sa.text("""SELECT c.relrowsecurity,c.relforcerowsecurity,
                (SELECT count(*) FROM pg_policy p WHERE p.polrelid=c.oid)
                FROM pg_class c WHERE c.oid=CAST(:table AS regclass)"""),dict(table=table)).one()
            if tuple(flags)!=(True,False,len(commands)):
                raise RuntimeError("Candidate core RLS inventory mismatch")
        for sig,_,role in ROUTINES:
            flags=owner.execute(sa.text("""SELECT
                NOT EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                    WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),
                has_function_privilege('arc_clean_worker',p.oid,'EXECUTE'),
                has_function_privilege('arc_clean_runtime',p.oid,'EXECUTE'),
                has_function_privilege('arc_clean_dispatcher',p.oid,'EXECUTE'),
                p.proconfig
                FROM pg_proc p WHERE p.oid=CAST(:sig AS regprocedure)"""),dict(sig=sig)).one()
            if tuple(flags[:4])!=(True,role=="arc_clean_worker",role=="arc_clean_runtime",role=="arc_clean_dispatcher") or flags[4]!=["search_path=pg_catalog, pg_temp"]:
                raise RuntimeError("Candidate migration routine ACL mismatch")
        if any(owner.exec_driver_sql(f"SELECT EXISTS (SELECT 1 FROM {name})").scalar_one()
               for name,_ in TABLES):
            raise RuntimeError("Candidate install unexpectedly seeded data")
        retained=owner.execute(sa.text("""SELECT confdeltype FROM pg_constraint
            WHERE conrelid=CAST(:table AS regclass) AND contype='f'
              AND confrelid IN ('public.crm_sequence_enrollments'::regclass,
                                'public.crm_reminder_dedup'::regclass)"""),
            dict(table=CLAIMS_TABLE)).scalars().all()
        if sorted(retained)!=["r","r"]:
            raise RuntimeError("Candidate provenance foreign keys allow deletion")
        try:
            with owner.begin_nested():
                owner.exec_driver_sql("CREATE POLICY arc_ci_unrelated ON public.crm_leads FOR SELECT USING (false)")
                prior_structure=schema_manifest(owner)
                try:
                    with owner.begin_nested():
                        remove_empty_candidate_schema(owner)
                except RuntimeError as exc:
                    if str(exc)!="Candidate core RLS downgrade refused: policy inventory changed": raise
                else: raise RuntimeError("Candidate downgrade removed unrelated policy")
                if schema_manifest(owner)!=prior_structure:
                    raise RuntimeError("Candidate downgrade refusal changed unrelated policy")
                raise SyntheticMigrationFault()
        except SyntheticMigrationFault:
            pass
        remove_empty_candidate_schema(owner)
        if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=security:
            raise RuntimeError("Empty candidate downgrade mismatch")
        install_candidate_schema(owner)
        installed_structure=schema_manifest(owner)
        installed_security=security_manifest(owner,marker)
        def refuse_downgrade():
            try:
                with owner.begin_nested():
                    remove_empty_candidate_schema(owner)
            except RuntimeError as exc:
                if str(exc)!="Candidate downgrade refused: retained data or policy":
                    raise
            else:
                raise RuntimeError("Candidate downgrade removed retained history")
        # Synthetic records are removed only by rolling back the savepoint.
        try:
            with owner.begin_nested():
                seq_id=owner.scalar(sa.text("""SELECT sequence_id FROM public.crm_sequence_enrollments
                    WHERE id=:eid AND business_id=:bid"""),dict(eid=eid,bid=bid))
                dedup_id=owner.scalar(sa.text("""INSERT INTO public.crm_reminder_dedup
                    (business_id,entity_type,entity_id,reminder_key,sent_at)
                    VALUES (:bid,'lead',:lid,:key,pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')
                    RETURNING id"""),dict(bid=bid,lid=lid,key=f"seq_notify:{eid}:1"))
                owner.execute(sa.text(f"""INSERT INTO {CLAIMS_TABLE}
                    (business_id,enrollment_id,sequence_id,entity_id,prior_order,step_order,dedup_id,action_type)
                    VALUES (:bid,:eid,:sid,:lid,0,1,:did,'notify_assignee')"""),
                    dict(bid=bid,eid=eid,sid=seq_id,lid=lid,did=dedup_id))
                for sql,params in (("DELETE FROM public.crm_reminder_dedup WHERE id=:id",dict(id=dedup_id)),
                                   ("DELETE FROM public.crm_sequence_enrollments WHERE id=:id",dict(id=eid))):
                    try:
                        with owner.begin_nested():
                            owner.execute(sa.text(sql),params)
                    except DBAPIError as exc:
                        if getattr(exc.orig,"pgcode",None)!="23503":
                            raise
                    else:
                        raise RuntimeError("Candidate parent deletion removed provenance")
                refuse_downgrade()
                if owner.scalar(sa.text(f"SELECT count(*) FROM {CLAIMS_TABLE}"))!=1:
                    raise RuntimeError("Refused downgrade lost provenance")
                if schema_manifest(owner)!=installed_structure or security_manifest(owner,marker)!=installed_security:
                    raise RuntimeError("Refused downgrade changed schema or ACL")
                raise SyntheticMigrationFault()
        except SyntheticMigrationFault:
            pass
        try:
            with owner.begin_nested():
                owner.execute(sa.text(f"INSERT INTO {LIFECYCLE_TABLE}(business_id) VALUES (:bid)"),dict(bid=bid))
                if owner.scalar(sa.text(f"SELECT state FROM {LIFECYCLE_TABLE} WHERE business_id=:bid"),
                        dict(bid=bid))!="disabled":
                    raise RuntimeError("Candidate migration default not disabled")
                refuse_downgrade()
                raise SyntheticMigrationFault()
        except SyntheticMigrationFault:
            pass
        remove_empty_candidate_schema(owner)
        if schema_manifest(owner)!=structure or security_manifest(owner,marker)!=security:
            raise RuntimeError("Candidate migration final cleanup mismatch")
    receipt["crm_candidate_core_rls_preexisting_refusal_verified"]=True
    receipt["crm_candidate_core_rls_changed_inventory_refusal_verified"]=True
    receipt["crm_candidate_core_rls_table_count_verified"]=len(CORE_SCOPE_TABLES)
    receipt["crm_candidate_migration_tables_verified"]=len(TABLES)
    receipt["crm_candidate_migration_routines_verified"]=len(ROUTINES)
    receipt["crm_candidate_migration_transactional_rollback_verified"]=True
    receipt["crm_candidate_migration_empty_downgrade_verified"]=True
    receipt["crm_candidate_migration_retained_provenance_verified"]=True
    receipt["crm_candidate_migration_nonempty_downgrade_refusal_verified"]=True
    receipt["crm_candidate_migration_default_disabled_verified"]=True
    receipt["crm_candidate_migration_production_applied"]=False
    receipt["crm_candidate_migration_alembic_head_changed"]=False





def rehearse_full_scheduler_under_rls(fixture,marker,worker,dispatcher,ids,receipt):
    """Run all five candidate actions through the installed integrated schema."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from adapters.db.models.crm import (CrmSequence,CrmSequenceStep,CrmSequenceEnrollment,
        CrmReminderDedup,CrmActivity,CrmProcessDefinition,CrmProcessStage,CrmCloseReason,Lead,Deal)
    from adapters.db.models.person import Person
    from app.services import crm_automation_service as service
    from app.services.crm_stage_outbox_candidate import dispatch_stage_intent_candidate
    from app.services.crm_sequence_schema_migration_candidate import (
        SCHEDULER_SCOPE_TABLE,LEAD_TABLE,DEAL_TABLE)
    from app.services.crm_sequence_processing_recovery_candidate import CLAIMS_TABLE
    receipt["phase"]="crm_full_scheduler_under_rls"
    bid,uid,base_lid,_=ids["enabled"]
    other_bid,other_uid,other_lid,_=ids["disabled"]
    parents=[]
    cases={}
    now=datetime.utcnow()
    grants=[
        ("UPDATE (next_run_at,last_error,current_step_order)","TABLE","public.crm_sequence_enrollments"),
        ("INSERT","TABLE","public.crm_activities"),
        ("USAGE","SEQUENCE","public.crm_activities_id_seq"),
        ("SELECT","TABLE","public.crm_process_definitions"),
        ("SELECT","TABLE","public.crm_process_stages"),
        ("SELECT","TABLE","public.crm_close_reasons"),
        ("SELECT (id,business_id)","TABLE","public.persons"),
        ("UPDATE (stage_id,updated_at)","TABLE","public.crm_leads"),
        ("UPDATE (stage_id,stage_entered_at,closed_at,won_reason_code,lost_reason_code,updated_at)","TABLE","public.crm_deals"),
    ]
    committed=False
    notifications=[]
    messages=[]
    events=[]
    def session_factory():
        return Session(worker,autoflush=False,expire_on_commit=False)
    def notify(payload):
        if (payload["business_id"]!=bid or payload["user_id"]!=uid
                or payload["entity_id"]!=lid or payload["title"]!="CI RLS notify"):
            raise RuntimeError("Integrated notification payload mismatch")
        notifications.append(True)
        return True
    def sms(mobile,message):
        if mobile!="0000000000" or message!="CI RLS SMS":
            raise RuntimeError("Integrated SMS payload mismatch")
        messages.append(True)
        return True
    def batch(business=bid):
        return service.tick_sequence_batch_candidate(session_factory,business_id=business,
            limit=10,notify_dispatch=notify,sms_dispatch=sms)
    def dispatch(kind):
        label="lead_stage" if kind=="lead" else "deal_stage"
        def callback(event):
            if ("claim_token" in event or event["business_id"]!=bid
                    or event["enrollment_id"]!=cases[label] or event["entity_type"]!=kind
                    or event["entity_id"]!=(lid if kind=="lead" else did)
                    or event["new_stage_id"]!=(lead_target if kind=="lead" else won)
                    or (kind=="deal" and (event["closure_kind"]!="won" or event["reason_code"]!="ci-rls-won"))):
                raise RuntimeError("Integrated outbox payload mismatch")
            events.append(kind)
            return True
        with Session(dispatcher,autoflush=False,expire_on_commit=False) as db:
            return dispatch_stage_intent_candidate(db,business_id=bid,entity_type=kind,
                enrollment_id=cases[label],step_order=1,dispatch=callback)
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=schema_manifest(owner)
            security=security_manifest(owner,marker)
            def seed(model,**values):
                t=model.__table__
                ident=owner.execute(sa.insert(t).values(**values).returning(t.c.id)).scalar_one()
                parents.append((t,ident))
                return ident
            lead_proc,lead_old=owner.execute(sa.select(Lead.process_definition_id,Lead.stage_id)
                .where(Lead.id==base_lid)).one()
            lead_target=seed(CrmProcessStage,process_definition_id=lead_proc,stage_code="ci_rls_next",
                name="CI RLS next",order_index=1,is_win=False,is_lost=False)
            lid=seed(Lead,business_id=bid,process_definition_id=lead_proc,stage_id=lead_old,
                code="CI-rls-five-actions",name="CI RLS",mobile="0000000000",created_by_user_id=uid)
            proc=seed(CrmProcessDefinition,business_id=bid,process_type="sales_pipeline",
                code="CI-rls-sales",name="CI RLS sales",created_by_user_id=uid,is_active=True)
            source=seed(CrmProcessStage,process_definition_id=proc,stage_code="ci_rls_open",
                name="CI RLS open",order_index=0,is_win=False,is_lost=False)
            won=seed(CrmProcessStage,process_definition_id=proc,stage_code="ci_rls_won",
                name="CI RLS won",order_index=1,is_win=True,is_lost=False)
            person=seed(Person,business_id=bid,alias_name="CI RLS person",person_types="[]")
            did=seed(Deal,business_id=bid,person_id=person,process_definition_id=proc,
                stage_id=source,code="CI-rls-deal",title="CI RLS deal",amount=0,
                created_by_user_id=uid,stage_entered_at=now)
            own_reason=seed(CrmCloseReason,business_id=bid,reason_type="won",code="ci-rls-won",
                name="CI RLS won",is_active=True)
            foreign_proc,foreign_stage=owner.execute(sa.select(Lead.process_definition_id,Lead.stage_id)
                .where(Lead.id==other_lid)).one()
            foreign_reason=seed(CrmCloseReason,business_id=other_bid,reason_type="won",
                code="ci-rls-foreign-won",name="CI foreign",is_active=True)
            foreign_person=seed(Person,business_id=other_bid,alias_name="CI foreign person",person_types="[]")
            foreign_activity=seed(CrmActivity,business_id=other_bid,lead_id=other_lid,
                code="CI-rls-foreign-task",activity_type="task",subject="CI foreign",
                activity_date=now,is_task=True,status="open",created_by_user_id=other_uid)
            for label,action,config in (
                ("notify","notify_assignee",{"title":"CI RLS notify","message":"CI"}),
                ("sms","send_sms",{"message":"CI RLS SMS"}),
                ("task","create_task",{"subject":"CI RLS task","due_in_hours":2,"priority":"normal"}),
                ("lead_stage","update_lead_stage",{"stage_id":lead_target}),
                ("deal_stage","update_deal_stage",{"stage_id":won,"won_reason_code":"ci-rls-won"}),
                ("foreign","notify_assignee",{"title":"CI foreign","message":"CI"}),
            ):
                tenant=other_bid if label=="foreign" else bid
                kind="deal" if label=="deal_stage" else "lead"
                entity=did if kind=="deal" else other_lid if label=="foreign" else lid
                sid=seed(CrmSequence,business_id=tenant,name="CI RLS "+label,is_active=True,
                    stop_on_close=True,sms_daily_cap=1)
                seed(CrmSequenceStep,sequence_id=sid,step_order=1,delay_hours=0,
                    action_type=action,action_config=config)
                cases[label]=seed(CrmSequenceEnrollment,business_id=tenant,sequence_id=sid,
                    entity_type=kind,entity_id=entity,status="candidate_ready",
                    current_step_order=0,next_run_at=now-timedelta(minutes=1))
            for privilege,kind,table in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {kind} {table} TO arc_clean_worker")
            owner.execute(sa.text(f"""INSERT INTO {SCHEDULER_SCOPE_TABLE}(login_oid,business_id)
                SELECT oid,:bid FROM pg_roles WHERE rolname='arc_clean_worker_login'"""),dict(bid=bid))
        committed=True
        pairs=(("crm_process_definitions",lead_proc,foreign_proc),
            ("crm_process_stages",lead_target,foreign_stage),
            ("crm_close_reasons",own_reason,foreign_reason),
            ("persons",person,foreign_person))
        def check_related(conn,authorized):
            for table,own,foreign in pairs:
                rows=conn.execute(sa.text(f"""SELECT id FROM public.{table}
                    WHERE id IN (:own,:foreign) ORDER BY id"""),
                    dict(own=own,foreign=foreign)).scalars().all()
                if rows!=([own] if authorized else []):
                    raise RuntimeError("Related table RLS visibility mismatch: "+table)
            if conn.scalar(sa.text("SELECT count(*) FROM public.crm_activities WHERE id=:id"),
                    dict(id=foreign_activity))!=0:
                raise RuntimeError("Foreign activity visible to scheduler")
        with worker.begin() as conn:
            check_related(conn,True)
            valid_task=dict(business_id=bid,lead_id=lid,code="CI-rls-rejected-task",
                activity_type="task",subject="CI reject",activity_date=now,is_task=True,
                status="open",created_by_user_id=uid)
            # Test direct SQL in addition to the actual ORM task action below.
            changes=(
                dict(business_id=other_bid,lead_id=other_lid,created_by_user_id=other_uid),
                dict(lead_id=other_lid),
                dict(created_by_user_id=other_uid),
                dict(assigned_to_user_id=other_uid),
                dict(person_id=foreign_person),
                dict(deal_id=did),
                dict(activity_type="note",is_task=False),
                dict(status="done"),
            )
            for change in changes:
                try:
                    with conn.begin_nested():
                        conn.execute(sa.insert(CrmActivity.__table__).values(**{**valid_task,**change}))
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501": raise
                else: raise RuntimeError("Invalid related activity insert escaped RLS")
            # Keep positive insert as an actual ORM scheduler action, not a
            # direct owner mutation. Check metadata privileges stay read-only.
            for sql in ("UPDATE public.crm_process_definitions SET name='forbidden' WHERE false",
                        "UPDATE public.crm_process_stages SET name='forbidden' WHERE false",
                        "DELETE FROM public.crm_close_reasons WHERE false",
                        "UPDATE public.persons SET business_id=0 WHERE false",
                        "UPDATE public.crm_activities SET subject='forbidden' WHERE false"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501": raise
                else: raise RuntimeError("Related metadata mutation unexpectedly granted")
        if batch(other_bid)!={"selected":0,"outcomes":{},"scheduling":{}}:
            raise RuntimeError("Integrated scheduler selected unauthorized tenant")
        result=batch()
        expected={"reported_success":2,"task_created":1,"stage_changed":1,"deal_closed":1}
        if result!={"selected":5,"outcomes":expected,"scheduling":{}}:
            receipt["crm_full_rls_batch_selected"]=result["selected"]
            receipt["crm_full_rls_batch_outcomes"]=result["outcomes"]
            receipt["crm_full_rls_batch_scheduling"]=result["scheduling"]
            raise RuntimeError("Integrated RLS batch outcome mismatch")
        if batch()!={"selected":0,"outcomes":{},"scheduling":{}}:
            raise RuntimeError("Integrated scheduler replayed completed actions")
        if dispatch("lead")!="reported_success" or dispatch("deal")!="reported_success":
            raise RuntimeError("Integrated produced intent did not settle")
        if dispatch("lead")!="not_pending_or_locked" or dispatch("deal")!="not_pending_or_locked":
            raise RuntimeError("Integrated dispatcher replayed completed intent")
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            for label,eid in cases.items():
                row=owner.execute(sa.select(CrmSequenceEnrollment.status,CrmSequenceEnrollment.current_step_order,
                    CrmSequenceEnrollment.completed_at,CrmSequenceEnrollment.next_run_at)
                    .where(CrmSequenceEnrollment.id==eid)).one()
                if label=="foreign":
                    if row.status!="candidate_ready" or row.current_step_order!=0 or row.completed_at is not None:
                        raise RuntimeError("Integrated scheduler changed unauthorized enrollment")
                elif row.status!="completed" or row.current_step_order!=1 or row.completed_at is None or row.next_run_at is not None:
                    raise RuntimeError("Integrated completed enrollment state mismatch")
            if owner.scalar(sa.select(Lead.stage_id).where(Lead.id==lid))!=lead_target:
                raise RuntimeError("Integrated lead stage not committed")
            deal=owner.execute(sa.select(Deal.stage_id,Deal.closed_at,Deal.won_reason_code,Deal.document_id)
                .where(Deal.id==did)).one()
            if deal.stage_id!=won or deal.closed_at is None or deal.won_reason_code!="ci-rls-won" or deal.document_id is not None:
                raise RuntimeError("Integrated deal closure mismatch")
            task=owner.execute(sa.select(CrmActivity.subject,CrmActivity.is_task,CrmActivity.status)
                .where(CrmActivity.business_id==bid,CrmActivity.lead_id==lid,
                    CrmActivity.code==f"SEQ-TASK-{cases['task']}-1")).one()
            if tuple(task)!=("CI RLS task",True,"open"):
                raise RuntimeError("Integrated task persistence mismatch")
            provenance=owner.execute(sa.text(f"""SELECT action_type FROM {CLAIMS_TABLE}
                WHERE enrollment_id IN (:notify,:sms) ORDER BY action_type"""),
                dict(notify=cases["notify"],sms=cases["sms"])).scalars().all()
            if provenance!=["notify_assignee","send_sms"]:
                raise RuntimeError("Integrated provenance missing")
            dedup=owner.execute(sa.select(CrmReminderDedup.reminder_key)
                .where(CrmReminderDedup.business_id==bid,sa.or_(
                    sa.and_(CrmReminderDedup.entity_type=="lead",CrmReminderDedup.entity_id==lid),
                    sa.and_(CrmReminderDedup.entity_type=="deal",CrmReminderDedup.entity_id==did)))).scalars().all()
            if len(dedup)!=5 or notifications!=[True] or messages!=[True] or events!=["lead","deal"]:
                raise RuntimeError("Integrated reservation or callback inventory mismatch")
            for table,label in ((LEAD_TABLE,"lead_stage"),(DEAL_TABLE,"deal_stage")):
                if owner.scalar(sa.text(f"SELECT status FROM {table} WHERE business_id=:bid AND enrollment_id=:eid"),
                        dict(bid=bid,eid=cases[label]))!="reported_success":
                    raise RuntimeError("Integrated outbox terminal status mismatch")
        with worker.begin() as conn:
            if conn.scalar(sa.text("""SELECT count(*) FROM public.crm_activities
                WHERE business_id=:bid AND lead_id=:lid AND code=:code"""),
                dict(bid=bid,lid=lid,code=f"SEQ-TASK-{cases['task']}-1"))!=1:
                raise RuntimeError("Authorized task not visible under RLS")
        # Exercise negative notification outcomes through the same restricted
        # worker, real reservation/provenance, and unified batch as above.
        def seed_notification_case(label):
            sid=seed(CrmSequence,business_id=bid,name="CI RLS "+label,is_active=True,
                stop_on_close=True,sms_daily_cap=1)
            seed(CrmSequenceStep,sequence_id=sid,step_order=1,delay_hours=0,
                action_type="notify_assignee",action_config={"title":"CI RLS "+label,"message":"CI"})
            cases[label]=seed(CrmSequenceEnrollment,business_id=bid,sequence_id=sid,
                entity_type="lead",entity_id=lid,status="candidate_ready",
                current_step_order=0,next_run_at=now-timedelta(minutes=1))
        def enrollment_snapshot(conn,labels):
            return conn.execute(sa.select(CrmSequenceEnrollment.__table__)
                .where(CrmSequenceEnrollment.id.in_([cases[label] for label in labels]))
                .order_by(CrmSequenceEnrollment.id)).all()
        def reservation_snapshot(conn):
            dedup=conn.execute(sa.select(CrmReminderDedup.__table__).where(
                CrmReminderDedup.business_id==bid,CrmReminderDedup.entity_type=="lead",
                CrmReminderDedup.entity_id==lid).order_by(CrmReminderDedup.id)).all()
            claims=conn.execute(sa.text(f"""SELECT * FROM {CLAIMS_TABLE}
                WHERE business_id=:bid AND entity_id=:lid ORDER BY enrollment_id,prior_order"""),
                dict(bid=bid,lid=lid)).all()
            return dedup,claims
        negative_labels=("truthy","lost_ack")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            for label in negative_labels:
                seed_notification_case(label)
        synthetic_effects=[]
        unexpected_callbacks=[]
        def forbidden(*args):
            unexpected_callbacks.append(True)
            return False
        def negative_notify(payload):
            # Record the synthetic effect before the result is returned/lost.
            synthetic_effects.append((payload["title"],payload["business_id"],
                payload["user_id"],payload["entity_id"],payload["entity_type"]))
            if payload["title"]=="CI RLS truthy":
                return "truthy, not a boolean"
            if payload["title"]=="CI RLS lost_ack":
                raise TimeoutError("CI synthetic acknowledgment lost")
            raise RuntimeError("Unexpected integrated negative callback")
        result=service.tick_sequence_batch_candidate(session_factory,business_id=bid,
            limit=10,notify_dispatch=negative_notify,sms_dispatch=forbidden)
        if result!={"selected":2,"outcomes":{"review_required":2},"scheduling":{}}:
            raise RuntimeError("Integrated negative notification outcome mismatch")
        if (sorted(synthetic_effects)!=sorted([("CI RLS "+label,bid,uid,lid,"lead")
                for label in negative_labels]) or unexpected_callbacks):
            raise RuntimeError("Integrated negative callback inventory mismatch")
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            for label in negative_labels:
                eid=cases[label]
                row=owner.execute(sa.select(CrmSequenceEnrollment.status,
                    CrmSequenceEnrollment.current_step_order,CrmSequenceEnrollment.completed_at,
                    CrmSequenceEnrollment.next_run_at,CrmSequenceEnrollment.last_error)
                    .where(CrmSequenceEnrollment.id==eid)).one()
                if tuple(row)!=("review_required",0,None,None,"notification_outcome_unconfirmed"):
                    raise RuntimeError("Integrated negative enrollment state mismatch")
                claim=owner.execute(sa.text(f"""SELECT c.prior_order,c.step_order,c.action_type,d.reminder_key
                    FROM {CLAIMS_TABLE} c JOIN public.crm_reminder_dedup d ON d.id=c.dedup_id
                    WHERE c.enrollment_id=:eid AND c.business_id=:bid AND c.entity_id=:lid
                        AND d.business_id=:bid AND d.entity_id=:lid AND d.entity_type='lead'"""),
                    dict(eid=eid,bid=bid,lid=lid)).one()
                if tuple(claim)!=(0,1,"notify_assignee",f"seq_notify:{eid}:1"):
                    raise RuntimeError("Integrated negative reservation/provenance mismatch")
            negative_snapshot=(enrollment_snapshot(owner,negative_labels),reservation_snapshot(owner))
        if service.tick_sequence_batch_candidate(session_factory,business_id=bid,
                limit=10,notify_dispatch=forbidden,sms_dispatch=forbidden)!={
                    "selected":0,"outcomes":{},"scheduling":{}} or unexpected_callbacks:
            raise RuntimeError("Integrated negative notification replayed")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            if (enrollment_snapshot(owner,negative_labels),reservation_snapshot(owner))!=negative_snapshot:
                raise RuntimeError("Integrated negative replay mutated durable state")
        # Integrated SMS ambiguity must retain the actual reservation and
        # processing provenance under the same restricted scheduler login.
        sms_sequences={}
        def seed_sms_case(label,sid=None,offset=1):
            if sid is None:
                sid=seed(CrmSequence,business_id=bid,name="CI RLS "+label,is_active=True,
                    stop_on_close=True,sms_daily_cap=1)
                seed(CrmSequenceStep,sequence_id=sid,step_order=1,delay_hours=0,
                    action_type="send_sms",action_config={"message":"CI RLS SMS "+label})
            sms_sequences[label]=sid
            cases[label]=seed(CrmSequenceEnrollment,business_id=bid,sequence_id=sid,
                entity_type="lead",entity_id=lid,status="candidate_ready",
                current_step_order=0,next_run_at=datetime.utcnow()-timedelta(minutes=offset))
            return sid
        def sms_provenance(conn,label):
            eid=cases[label]
            sid=sms_sequences[label]
            row=conn.execute(sa.text(f"""SELECT c.prior_order,c.step_order,c.action_type,
                    c.sequence_id,c.dedup_id,d.reminder_key,d.sent_at,c.claimed_at
                FROM {CLAIMS_TABLE} c JOIN public.crm_reminder_dedup d ON d.id=c.dedup_id
                WHERE c.enrollment_id=:eid AND c.business_id=:bid AND c.entity_id=:lid
                    AND d.business_id=:bid AND d.entity_id=:lid AND d.entity_type='lead'"""),
                dict(eid=eid,bid=bid,lid=lid)).one()
            if (tuple(row[:4])!=(0,1,"send_sms",sid)
                    or row.reminder_key!=f"seq_sms_candidate:{sid}:{eid}:1"
                    or row.sent_at is None or row.claimed_at is None):
                raise RuntimeError("Integrated SMS reservation/provenance mismatch")
            return row
        def sms_batch(callback):
            return service.tick_sequence_batch_candidate(session_factory,business_id=bid,
                limit=10,notify_dispatch=forbidden,sms_dispatch=callback)
        sms_negative_count=0
        sms_quota_count=0
        sms_midnight_crossings=0
        for scenario in ("truthy","lost_ack"):
            # The database, not the fixture's initial Python timestamp,
            # defines the reservation day. If midnight falls between the
            # two reservations, allow only a verified next-day synthetic
            # success and repeat with a fresh sequence (never reset a claim).
            for attempt in range(2):
                label=f"sms_{scenario}_{attempt}"
                peer=label+"_peer"
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    sid=seed_sms_case(label,offset=2)
                    seed_sms_case(peer,sid=sid)
                observed=[]
                def negative_sms(mobile,message):
                    callback_label=label if not observed else peer
                    if (len(observed)>=2 or mobile!="0000000000"
                            or message!="CI RLS SMS "+label):
                        unexpected_callbacks.append(True)
                        return False
                    with fixture.connect() as observer:
                        check_fixture(observer,marker,require_empty=False)
                        row=enrollment_snapshot(observer,(callback_label,))[0]
                        claim=sms_provenance(observer,callback_label)
                        if (row.status,row.current_step_order,row.next_run_at,
                                row.completed_at,row.last_error)!=("processing",0,None,None,None):
                            raise RuntimeError("Integrated SMS claim not committed before callback")
                    observed.append((callback_label,claim))
                    if callback_label==peer:
                        # Legitimate only if the DB reservation crossed UTC midnight.
                        return True
                    if scenario=="truthy":
                        return "truthy, not a boolean"
                    raise TimeoutError("CI synthetic SMS acknowledgment lost")
                batch_started_at=datetime.utcnow()
                result=sms_batch(negative_sms)
                batch_finished_at=datetime.utcnow()
                if unexpected_callbacks or not observed or observed[0][0]!=label:
                    raise RuntimeError("Integrated SMS callback inventory mismatch")
                with fixture.connect() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    row=enrollment_snapshot(owner,(label,))[0]
                    if (row.status,row.current_step_order,row.next_run_at,
                            row.completed_at,row.last_error)!=(
                                "review_required",0,None,None,"sms_outcome_unconfirmed"):
                        raise RuntimeError("Integrated SMS uncertain enrollment state mismatch")
                    claim=sms_provenance(owner,label)
                    if claim!=observed[0][1]:
                        raise RuntimeError("Integrated SMS lost committed provenance")
                    peer_row=enrollment_snapshot(owner,(peer,))[0]
                    if result=={"selected":2,"outcomes":{"review_required":1,"quota_exhausted":1},
                            "scheduling":{"rescheduled":1}}:
                        # The scheduler derives the next day from selection time,
                        # which may differ from the database reservation day.
                        def backoff_bound(at):
                            return max(at.replace(hour=0,minute=0,second=0,microsecond=0)
                                +timedelta(days=1),at+timedelta(seconds=30))
                        if (len(observed)!=1 or peer_row.status!="candidate_ready"
                                or peer_row.current_step_order!=0 or peer_row.completed_at is not None
                                or peer_row.last_error!="scheduler_quota_exhausted"
                                or peer_row.next_run_at is None
                                or not backoff_bound(batch_started_at)<=peer_row.next_run_at
                                    <=backoff_bound(batch_finished_at)):
                            raise RuntimeError("Integrated SMS quota backoff mismatch")
                        peer_claims=owner.scalar(sa.text(f"""SELECT count(*) FROM {CLAIMS_TABLE}
                            WHERE enrollment_id=:eid"""),dict(eid=cases[peer]))
                        prefix=f"seq_sms_candidate:{sid}:"
                        reservations=owner.execute(sa.select(CrmReminderDedup.reminder_key,
                            CrmReminderDedup.sent_at).where(CrmReminderDedup.business_id==bid,
                            CrmReminderDedup.reminder_key.startswith(prefix,autoescape=True))).all()
                        if peer_claims!=0 or reservations!=[(claim.reminder_key,claim.sent_at)]:
                            raise RuntimeError("Integrated SMS quota reservation inventory mismatch")
                        quota_verified=True
                    elif result=={"selected":2,"outcomes":{"review_required":1,"reported_success":1},
                            "scheduling":{}}:
                        peer_claim=sms_provenance(owner,peer)
                        if (len(observed)!=2 or observed[1]!=(peer,peer_claim)
                                or peer_claim.sent_at.date()!=claim.sent_at.date()+timedelta(days=1)
                                or peer_row.status!="completed" or peer_row.current_step_order!=1
                                or peer_row.completed_at is None or peer_row.next_run_at is not None
                                or peer_row.last_error is not None):
                            raise RuntimeError("Integrated SMS quota cap exceeded on the same UTC day")
                        quota_verified=False
                    else:
                        raise RuntimeError("Integrated SMS batch outcome mismatch: "+str(result))
                    sms_snapshot=(enrollment_snapshot(owner,(label,peer)),reservation_snapshot(owner))
                with session_factory() as db:
                    if service.tick_sms_sequence_candidate(db,business_id=bid,
                            enrollment_id=cases[label],ready_status="candidate_ready",
                            dispatch=forbidden)!="not_due_or_locked":
                        raise RuntimeError("Integrated direct SMS replay was not refused")
                # A deferred peer may become due at midnight after the quota
                # assertion. Keep the batch replay focused on the uncertain
                # row by parking only that synthetic peer after verifying backoff.
                with fixture.begin() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    if (enrollment_snapshot(owner,(label,peer)),reservation_snapshot(owner))!=sms_snapshot:
                        raise RuntimeError("Integrated direct SMS replay mutated durable state")
                    if quota_verified:
                        owner.execute(sa.update(CrmSequenceEnrollment.__table__).where(
                            CrmSequenceEnrollment.id==cases[peer]).values(
                            next_run_at=datetime.utcnow()+timedelta(days=2)))
                    sms_snapshot=(enrollment_snapshot(owner,(label,peer)),reservation_snapshot(owner))
                if sms_batch(forbidden)!={"selected":0,"outcomes":{},"scheduling":{}} or unexpected_callbacks:
                    raise RuntimeError("Integrated uncertain SMS replayed")
                with fixture.connect() as owner:
                    check_fixture(owner,marker,require_empty=False)
                    if (enrollment_snapshot(owner,(label,peer)),reservation_snapshot(owner))!=sms_snapshot:
                        raise RuntimeError("Integrated SMS batch replay mutated durable state")
                if quota_verified:
                    sms_negative_count+=1
                    sms_quota_count+=1
                    break
                sms_midnight_crossings+=1
            else:
                raise RuntimeError("Integrated SMS could not qualify same-day quota after UTC rollover")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            seed_notification_case("revoked")
            seed_sms_case("sms_revoked")
        # Both fresh due rows must be visible before revocation; completed
        # or quota-deferred rows cannot establish refusal of new work.
        revoked_labels=("revoked","sms_revoked")
        with worker.begin() as conn:
            for label in revoked_labels:
                if conn.scalar(sa.select(CrmSequenceEnrollment.id).where(
                        CrmSequenceEnrollment.id==cases[label],
                        CrmSequenceEnrollment.business_id==bid,
                        CrmSequenceEnrollment.status=="candidate_ready",
                        CrmSequenceEnrollment.next_run_at<=datetime.utcnow()))!=cases[label]:
                    raise RuntimeError("Fresh revocation case not eligible before scope removal")
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            snapshot_labels=(*negative_labels,*sms_sequences,"revoked")
            snapshot=(enrollment_snapshot(owner,snapshot_labels),reservation_snapshot(owner))
            owner.execute(sa.text(f"DELETE FROM {SCHEDULER_SCOPE_TABLE} WHERE business_id=:bid"),dict(bid=bid))
        if sms_batch(forbidden)!={"selected":0,"outcomes":{},"scheduling":{}}:
            raise RuntimeError("Revoked integrated scheduler selected fresh work")
        with session_factory() as db:
            if service.tick_notification_sequence_candidate(db,business_id=bid,
                    enrollment_id=cases["revoked"],ready_status="candidate_ready",
                    dispatch=forbidden)!="scheduler_disabled_or_locked":
                raise RuntimeError("Revoked direct notification did not refuse")
        with session_factory() as db:
            if service.tick_sms_sequence_candidate(db,business_id=bid,
                    enrollment_id=cases["sms_revoked"],ready_status="candidate_ready",
                    dispatch=forbidden)!="scheduler_disabled_or_locked":
                raise RuntimeError("Revoked direct SMS did not refuse")
        if unexpected_callbacks:
            raise RuntimeError("Revoked integrated scheduler invoked a callback")
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            if (enrollment_snapshot(owner,snapshot_labels),reservation_snapshot(owner))!=snapshot:
                raise RuntimeError("Revoked integrated scheduler mutated durable state")
        receipt["crm_full_rls_truthy_sms_refused_verified"]=True
        receipt["crm_full_rls_lost_ack_sms_no_replay_verified"]=True
        receipt["crm_full_rls_sms_uncertain_cases_verified"]=sms_negative_count
        receipt["crm_full_rls_sms_quota_retained_cases_verified"]=sms_quota_count
        receipt["crm_full_rls_sms_utc_rollover_retries"]=sms_midnight_crossings
        receipt["crm_full_rls_fresh_revoked_sms_no_effect_verified"]=True
        receipt["crm_full_rls_sms_unauthorized_callbacks"]=len(unexpected_callbacks)
        receipt["crm_full_rls_truthy_notification_refused_verified"]=True
        receipt["crm_full_rls_lost_ack_notification_no_replay_verified"]=True
        receipt["crm_full_rls_fresh_revoked_notification_no_effect_verified"]=True
        with worker.begin() as conn:
            check_related(conn,False)
            if conn.scalar(sa.text("SELECT count(*) FROM public.crm_activities WHERE business_id=:bid AND lead_id=:lid"),
                    dict(bid=bid,lid=lid))!=0:
                raise RuntimeError("Revoked related activity visibility retained")
        receipt["crm_extended_rls_related_tables_verified"]=5
        receipt["crm_extended_rls_activity_insert_denials_verified"]=8
        receipt["crm_extended_rls_metadata_mutation_denials_verified"]=5
        receipt["crm_extended_rls_scope_revocation_verified"]=True
        receipt["crm_full_rls_scheduler_actions_verified"]=5
        receipt["crm_full_rls_dispatcher_intents_verified"]=2
        receipt["crm_full_rls_foreign_batch_refused_verified"]=True
        receipt["crm_full_rls_no_replay_verified"]=True
    finally:
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                # Synthetic data only: delete fixture children before retained parents.
                for table,label in ((LEAD_TABLE,"lead_stage"),(DEAL_TABLE,"deal_stage")):
                    owner.execute(sa.text(f"DELETE FROM {table} WHERE business_id=:bid AND enrollment_id=:eid"),
                        dict(bid=bid,eid=cases[label]))
                for label in cases:
                    if label in cases:
                        owner.execute(sa.text(f"DELETE FROM {CLAIMS_TABLE} WHERE enrollment_id=:eid"),
                            dict(eid=cases[label]))
                owner.execute(sa.delete(CrmActivity.__table__).where(
                    CrmActivity.business_id==bid,CrmActivity.lead_id==lid))
                owner.execute(sa.delete(CrmReminderDedup.__table__).where(
                    CrmReminderDedup.business_id==bid,sa.or_(
                        sa.and_(CrmReminderDedup.entity_type=="lead",CrmReminderDedup.entity_id==lid),
                        sa.and_(CrmReminderDedup.entity_type=="deal",CrmReminderDedup.entity_id==did))))
                owner.execute(sa.text(f"DELETE FROM {SCHEDULER_SCOPE_TABLE} WHERE business_id=:bid"),dict(bid=bid))
                for table,ident in reversed(parents):
                    owner.execute(sa.delete(table).where(table.c.id==ident))
                for privilege,kind,table in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {kind} {table} FROM arc_clean_worker")
                if schema_manifest(owner)!=baseline or security_manifest(owner,marker)!=security:
                    raise RuntimeError("Integrated scheduler fixture cleanup mismatch")
    receipt["crm_full_rls_scheduler_provider_delivery_verified"]=False



def rehearse_candidate_dispatcher_role(fixture,marker,worker,ids,receipt):
    """Independent login, effective ACLs and actual synthetic outbox settlement."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from app.services.crm_sequence_schema_migration_candidate import (
        TABLES,ROUTINES,LEAD_TABLE,DEAL_TABLE,DISPATCHER_SCOPE_TABLE,
        SCHEDULER_SCOPE_TABLE,PRODUCER_POLICIES,CORE_SCOPE_TABLES,install_candidate_schema,remove_empty_candidate_schema)
    from app.services.crm_sequence_processing_recovery_candidate import CLAIMS_TABLE
    from app.services.crm_sequence_admission_candidate import POLICY_TABLE
    from app.services.crm_sequence_lifecycle_candidate import LIFECYCLE_TABLE
    from app.services.crm_stage_outbox_candidate import dispatch_stage_intent_candidate
    from adapters.db.models.crm import (CrmProcessStage,CrmProcessDefinition,CrmSequence,
        CrmSequenceEnrollment,CrmSequenceStep,Lead,Deal)
    from adapters.db.models.person import Person
    receipt["phase"]="crm_candidate_dispatcher_role"
    bid,uid,lid,_=ids["enabled"]
    other_bid,other_uid,other_lid,_=ids["disabled"]
    eid=ids["due_enrollment"]
    login="arc_clean_dispatcher_login"
    dispatcher=sa.create_engine(sa.URL.create("postgresql+psycopg2",username=login,
        password="arc-clean-dispatcher-fixture-only",host=HOST,port=PORT,database=DATABASE),
        poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    committed=False
    calls=[]
    parents=[]
    def bind(business,enabled=True):
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            if enabled:
                owner.execute(sa.text(f"""INSERT INTO {DISPATCHER_SCOPE_TABLE}(login_oid,business_id)
                    SELECT oid,:bid FROM pg_roles WHERE rolname=:login"""),dict(bid=business,login=login))
            else:
                owner.execute(sa.text(f"""DELETE FROM {DISPATCHER_SCOPE_TABLE}
                    WHERE business_id=:bid AND login_oid=(SELECT oid FROM pg_roles WHERE rolname=:login)"""),
                    dict(bid=business,login=login))
    def scheduler_bind(business,enabled=True):
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            if enabled:
                owner.execute(sa.text(f"""INSERT INTO {SCHEDULER_SCOPE_TABLE}(login_oid,business_id)
                    SELECT oid,:bid FROM pg_roles WHERE rolname='arc_clean_worker_login'"""),dict(bid=business))
            else:
                owner.execute(sa.text(f"""DELETE FROM {SCHEDULER_SCOPE_TABLE} WHERE business_id=:bid
                    AND login_oid=(SELECT oid FROM pg_roles WHERE rolname='arc_clean_worker_login')"""),dict(bid=business))
    def can_run(business):
        with worker.begin() as conn:
            return conn.scalar(sa.text("SELECT public.arc_sequence_candidate_can_run(:bid)"),dict(bid=business))
    def admit(business):
        with worker.begin() as conn:
            return conn.scalar(sa.text("SELECT public.arc_admit_deal_sequence_candidate(:bid,2147483647,2147483647)"),dict(bid=business))
    def assert_denials(conn,statements):
        for sql in statements:
            try:
                with conn.begin_nested():
                    conn.exec_driver_sql(sql)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="42501":
                    raise
            else:
                raise RuntimeError("Candidate role boundary allowed forbidden SQL")
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            baseline=schema_manifest(owner)
            security=security_manifest(owner,marker)
            install_candidate_schema(owner)
            for table in PRODUCER_POLICIES:
                row=owner.execute(sa.text("""SELECT c.relrowsecurity,c.relforcerowsecurity,
                    (SELECT count(*) FROM pg_policy p WHERE p.polrelid=c.oid AND p.polcmd='a')
                    FROM pg_class c WHERE c.oid=CAST(:table AS regclass)"""),dict(table=table)).one()
                if tuple(row)!=(True,False,1):
                    raise RuntimeError("Producer INSERT policy missing")
            for business in (bid,other_bid):
                owner.execute(sa.text(f"INSERT INTO {POLICY_TABLE}(business_id,enabled) VALUES (:bid,true)"),dict(bid=business))
            owner.execute(sa.text(f"INSERT INTO {LIFECYCLE_TABLE}(business_id,state) VALUES (:bid,'running')"),
                dict(bid=bid))
            owner.execute(sa.text(f"INSERT INTO {LIFECYCLE_TABLE}(business_id,state) VALUES (:bid,'running')"),
                dict(bid=other_bid))
            def seed(model,**values):
                t=model.__table__
                ident=owner.execute(sa.insert(t).values(**values).returning(t.c.id)).scalar_one()
                parents.append((t,ident))
                return ident
            base=owner.execute(sa.select(Lead.process_definition_id,Lead.stage_id)
                .where(Lead.id==lid)).one()
            stage=CrmProcessStage.__table__
            new_stage=owner.execute(sa.insert(stage).values(process_definition_id=base[0],
                stage_code="ci_dispatcher",name="CI dispatcher",order_index=1,is_win=False,is_lost=False)
                .returning(stage.c.id)).scalar_one()
            other_base=owner.execute(sa.select(Lead.process_definition_id,Lead.stage_id)
                .where(Lead.id==other_lid)).one()
            other_stage=seed(CrmProcessStage,process_definition_id=other_base[0],
                stage_code="ci_dispatcher_foreign",name="CI foreign",order_index=1,is_win=False,is_lost=False)
            other_seq=seed(CrmSequence,business_id=other_bid,name="CI foreign dispatcher",is_active=True)
            other_eid=seed(CrmSequenceEnrollment,business_id=other_bid,sequence_id=other_seq,
                entity_type="lead",entity_id=other_lid,status="completed",current_step_order=1)
            proc=seed(CrmProcessDefinition,business_id=bid,process_type="sales_pipeline",
                code="CI-dispatcher-deal",name="CI dispatcher deal",created_by_user_id=uid,is_active=True)
            person=seed(Person,business_id=bid,alias_name="CI dispatcher person",person_types="[]")
            deal_old=seed(CrmProcessStage,process_definition_id=proc,stage_code="ci_open",
                name="CI open",order_index=0,is_win=False,is_lost=False)
            deal_new=seed(CrmProcessStage,process_definition_id=proc,stage_code="ci_won",
                name="CI won",order_index=1,is_win=True,is_lost=False)
            did=seed(Deal,business_id=bid,person_id=person,process_definition_id=proc,
                stage_id=deal_new,code="CI-dispatcher-deal",title="CI dispatcher deal",
                amount=0,created_by_user_id=uid)
            deal_seq=seed(CrmSequence,business_id=bid,name="CI dispatcher deal",is_active=True)
            deal_eid=seed(CrmSequenceEnrollment,business_id=bid,sequence_id=deal_seq,
                entity_type="deal",entity_id=did,status="completed",current_step_order=1)
            seq_id=owner.scalar(sa.text("SELECT sequence_id FROM public.crm_sequence_enrollments WHERE id=:eid"),dict(eid=eid))
            from adapters.db.models.crm import CrmReminderDedup
            dedup_id=seed(CrmReminderDedup,business_id=bid,entity_type="lead",entity_id=lid,
                reminder_key=f"seq_notify:{eid}:1")
            other_dedup=seed(CrmReminderDedup,business_id=other_bid,entity_type="lead",entity_id=other_lid,
                reminder_key=f"seq_notify:{other_eid}:1")
            own_step=seed(CrmSequenceStep,sequence_id=seq_id,step_order=1,delay_hours=0,
                action_type="notify_assignee",action_config={"message":"CI"})
            foreign_step=seed(CrmSequenceStep,sequence_id=other_seq,step_order=1,delay_hours=0,
                action_type="notify_assignee",action_config={"message":"CI"})
            # Temporary ACL for the read test; policies themselves grant nothing.
            owner.exec_driver_sql("GRANT SELECT ON public.crm_sequences TO arc_clean_worker")
        committed=True
        core_pairs=(("crm_sequence_enrollments",eid,other_eid),
            ("crm_sequences",seq_id,other_seq),("crm_sequence_steps",own_step,foreign_step),
            ("crm_reminder_dedup",dedup_id,other_dedup),("crm_leads",lid,other_lid))
        def check_core(conn,allowed,denied):
            for table,own,foreign in core_pairs:
                rows=conn.execute(sa.text(f"SELECT id FROM public.{table} WHERE id IN (:own,:foreign) ORDER BY id"),
                    dict(own=own,foreign=foreign)).scalars().all()
                expected=sorted(([own] if allowed else [])+([foreign] if denied else []))
                if rows!=expected:
                    raise RuntimeError("Core RLS visibility mismatch: "+table)
            if conn.scalar(sa.text("SELECT count(*) FROM public.crm_deals WHERE id=:id"),dict(id=did))!=int(allowed):
                raise RuntimeError("Core deal RLS visibility mismatch")
        with worker.begin() as conn:
            check_core(conn,False,False)
        lead_insert=sa.text(f"""INSERT INTO {LEAD_TABLE}
            (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at)
            VALUES (:bid,:eid,:ord,:lid,:old,:new,pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')""")
        deal_insert=sa.text(f"""INSERT INTO {DEAL_TABLE}
            (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,closure_kind,reason_code,created_at)
            VALUES (:bid,:eid,:ord,:did,:old,:new,'won','ci-won',pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')""")
        claim_insert=sa.text(f"""INSERT INTO {CLAIMS_TABLE}
            (business_id,enrollment_id,sequence_id,entity_id,prior_order,step_order,dedup_id,action_type)
            VALUES (:bid,:eid,:sid,:lid,0,1,:dedup,'notify_assignee')""")
        own_lead=dict(bid=bid,eid=eid,ord=2,lid=lid,old=base[1],new=new_stage)
        foreign_lead=dict(bid=other_bid,eid=other_eid,ord=2,lid=other_lid,old=other_base[1],new=other_stage)
        own_deal=dict(bid=bid,eid=deal_eid,ord=2,did=did,old=deal_old,new=deal_new)
        own_claim=dict(bid=bid,eid=eid,sid=seq_id,lid=lid,dedup=dedup_id)
        def refuse_insert(conn,statement,params):
            try:
                with conn.begin_nested():
                    conn.execute(statement,params)
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="42501": raise
            else: raise RuntimeError("Unbound scheduler producer insert succeeded")
        if can_run(bid) is not False or admit(bid)!={"status":"admission_disabled_or_locked"}:
            raise RuntimeError("Unbound scheduler passed lifecycle or admission")
        with worker.begin() as conn:
            for statement,params in ((lead_insert,own_lead),(deal_insert,own_deal),(claim_insert,own_claim)):
                refuse_insert(conn,statement,params)
            assert_denials(conn,(f"SELECT * FROM {SCHEDULER_SCOPE_TABLE}",
                f"DELETE FROM {SCHEDULER_SCOPE_TABLE} WHERE false",
                "SELECT public.arc_sequence_candidate_lifecycle_running(0)"))
        scheduler_bind(bid)
        with worker.begin() as conn:
            check_core(conn,True,False)
            if conn.execute(sa.text("UPDATE public.crm_sequence_enrollments SET status='completed' WHERE id=:id"),
                    dict(id=other_eid)).rowcount!=0:
                raise RuntimeError("Cross-tenant enrollment update escaped RLS")
            with conn.begin_nested() as savepoint:
                if conn.execute(sa.text("UPDATE public.crm_sequence_enrollments SET status='completed' WHERE id=:id"),
                        dict(id=eid)).rowcount!=1:
                    raise RuntimeError("Authorized enrollment update blocked")
                savepoint.rollback()
            try:
                with conn.begin_nested():
                    conn.execute(sa.text("""INSERT INTO public.crm_reminder_dedup
                        (business_id,entity_type,entity_id,reminder_key,sent_at)
                        VALUES (:bid,'lead',:lid,'ci_core_rls_foreign',now())"""),
                        dict(bid=other_bid,lid=other_lid))
            except DBAPIError as exc:
                if getattr(exc.orig,"pgcode",None)!="42501": raise
            else: raise RuntimeError("Foreign core dedup insert escaped RLS")
            with conn.begin_nested() as savepoint:
                inserted=conn.scalar(sa.text("""INSERT INTO public.crm_reminder_dedup
                    (business_id,entity_type,entity_id,reminder_key,sent_at)
                    VALUES (:bid,'lead',:lid,'ci_core_rls_own',now()) RETURNING id"""),
                    dict(bid=bid,lid=lid))
                if inserted is None: raise RuntimeError("Authorized dedup reservation blocked")
                savepoint.rollback()
            assert_denials(conn,("UPDATE public.crm_sequence_enrollments SET business_id=0 WHERE false",
                "DELETE FROM public.crm_reminder_dedup WHERE false",
                "UPDATE public.crm_leads SET stage_id=0 WHERE false"))
        if can_run(bid) is not True or can_run(other_bid) is not False:
            raise RuntimeError("Scheduler tenant binding lifecycle mismatch")
        if admit(bid)!={"status":"deal_unavailable_or_locked"} or admit(other_bid)!={"status":"admission_disabled_or_locked"}:
            raise RuntimeError("Scheduler admission scope mismatch")
        with worker.begin() as conn:
            conn.execute(sa.text("SELECT set_config('arc.business_id',:bid,true)"),dict(bid=str(other_bid)))
            refuse_insert(conn,lead_insert,foreign_lead)
            if conn.scalar(sa.text("SELECT public.arc_sequence_candidate_can_run(:bid)"),dict(bid=other_bid)) is not False:
                raise RuntimeError("Scheduler tenant GUC spoof allowed")
            # A permitted business ID cannot disguise a foreign parent,
            # cross-process stage or unrelated dedup reservation.
            refuse_insert(conn,lead_insert,dict(own_lead,eid=other_eid))
            refuse_insert(conn,lead_insert,dict(own_lead,lid=other_lid))
            refuse_insert(conn,lead_insert,dict(own_lead,new=other_stage))
            refuse_insert(conn,deal_insert,dict(own_deal,eid=eid))
            refuse_insert(conn,claim_insert,dict(own_claim,sid=other_seq))
            refuse_insert(conn,claim_insert,dict(own_claim,lid=other_lid))
            refuse_insert(conn,claim_insert,dict(own_claim,dedup=other_dedup))
            conn.execute(claim_insert,own_claim)
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.text(f"SELECT business_id FROM {SCHEDULER_SCOPE_TABLE} WHERE business_id=:bid FOR UPDATE"),
                dict(bid=bid)).one()
            if can_run(bid) is not False: raise RuntimeError("Scheduler bypassed locked scope")
            with worker.begin() as conn:
                refuse_insert(conn,lead_insert,own_lead)
            blocker.rollback()
        scheduler_bind(other_bid)
        with worker.begin() as conn:
            check_core(conn,True,True)
            assert_denials(conn,(
                "SELECT public.arc_lead_stage_claim_candidate(0,0,0)",
                "SELECT public.arc_deal_stage_claim_candidate(0,0,0)",
                "SELECT public.arc_lead_stage_finish_candidate(0,0,0,'',false)",
                "SELECT public.arc_deal_stage_finish_candidate(0,0,0,'',false)",
                "SET ROLE arc_clean_dispatcher",
            ))
            conn.execute(sa.text(f"""INSERT INTO {LEAD_TABLE}
                (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at)
                VALUES (:bid,:eid,1,:lid,:old,:new,pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')"""),
                dict(bid=bid,eid=eid,lid=lid,old=base[1],new=new_stage))
            conn.execute(sa.text(f"""INSERT INTO {LEAD_TABLE}
                (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at)
                VALUES (:bid,:eid,1,:lid,:old,:new,pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')"""),
                dict(bid=other_bid,eid=other_eid,lid=other_lid,old=other_base[1],new=other_stage))
            conn.execute(sa.text(f"""INSERT INTO {DEAL_TABLE}
                (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,closure_kind,reason_code,created_at)
                VALUES (:bid,:eid,1,:did,:old,:new,'won','ci-won',pg_catalog.clock_timestamp() AT TIME ZONE 'UTC')"""),
                dict(bid=bid,eid=deal_eid,did=did,old=deal_old,new=deal_new))
        scheduler_bind(other_bid,False)
        scheduler_bind(bid,False)
        with worker.begin() as conn:
            check_core(conn,False,False)
        if can_run(bid) is not False or can_run(other_bid) is not False:
            raise RuntimeError("Revoked scheduler scope retained access")
        with worker.begin() as conn:
            refuse_insert(conn,lead_insert,own_lead)
            refuse_insert(conn,deal_insert,own_deal)
        with dispatcher.connect() as conn:
            identity=conn.execute(sa.text("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database'),
                pg_has_role(current_user,'arc_clean_dispatcher','USAGE'),
                pg_has_role(current_user,'arc_clean_worker','MEMBER'),
                pg_has_role(current_user,'arc_clean_runtime','MEMBER'),
                pg_has_role(current_user,'arc_clean_owner','MEMBER')
                FROM pg_database d WHERE d.datname=current_database()""")).one()
            if tuple(identity)!=(DATABASE,login,login,OWNER,marker,True,False,False,False):
                raise RuntimeError("Dispatcher identity or membership mismatch")
            matrix=runtime_permission_matrix(conn)
            expected_names=sorted(sig.split(".")[1].split("(")[0] for sig,_,role in ROUTINES
                if role=="arc_clean_dispatcher")
            if (sorted(r[0] for r in matrix["routines"])!=expected_names
                    or matrix["tables"] or matrix["columns"] or matrix["sequences"]
                    or matrix["grant_options"]):
                raise RuntimeError("Dispatcher has unexpected effective permissions")
            assert_denials(conn,(
                f"SELECT claim_token FROM {LEAD_TABLE}",
                f"SELECT * FROM {DISPATCHER_SCOPE_TABLE}",
                f"INSERT INTO {DISPATCHER_SCOPE_TABLE} (business_id,login_oid) SELECT 0,0::oid WHERE false",
                f"DELETE FROM {DISPATCHER_SCOPE_TABLE} WHERE false",
                f"SELECT * FROM {DEAL_TABLE}",
                f"INSERT INTO {LEAD_TABLE} (business_id) SELECT 0 WHERE false",
                f"INSERT INTO {DEAL_TABLE} (business_id) SELECT 0 WHERE false",
                f"UPDATE {LEAD_TABLE} SET status='pending' WHERE false",
                f"DELETE FROM {LEAD_TABLE} WHERE false",
                "SELECT id FROM public.crm_sequence_enrollments WHERE false",
                "UPDATE public.crm_sequence_enrollments SET status='active' WHERE false",
                "INSERT INTO public.crm_reminder_dedup (business_id) SELECT 0 WHERE false",
                "SELECT public.arc_sequence_candidate_can_run(0)",
                "SELECT public.arc_admit_deal_sequence_candidate(0,0,0)",
                "SELECT public.arc_sequence_candidate_admin_transition(0,0,'disabled','running')",
                "SET ROLE arc_clean_worker",
                "SET ROLE arc_clean_runtime",
                "SET ROLE arc_clean_owner",
                "CREATE TABLE public.arc_ci_dispatcher_forbidden(id integer)",
            ))
        def callback(event):
            kind=event["entity_type"]
            target_table,target_eid,target_entity,target_stage=(
                (LEAD_TABLE,eid,lid,new_stage) if kind=="lead" else
                (DEAL_TABLE,deal_eid,did,deal_new))
            if ("claim_token" in event or event["business_id"]!=bid or event["enrollment_id"]!=target_eid
                    or event["entity_id"]!=target_entity or event["new_stage_id"]!=target_stage
                    or (kind=="deal" and (event["closure_kind"]!="won" or event["reason_code"]!="ci-won"))):
                raise RuntimeError("Dispatcher synthetic callback payload mismatch")
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                if observer.scalar(sa.text(f"""SELECT status FROM {target_table}
                    WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"""),
                    dict(bid=bid,eid=target_eid))!="claimed":
                    raise RuntimeError("Dispatcher claim was not committed")
            calls.append(kind)
            return True
        def tick(kind="lead",business=bid,enrollment=None):
            target=eid if kind=="lead" else deal_eid
            if enrollment is not None:
                target=enrollment
            with Session(dispatcher,autoflush=False,expire_on_commit=False) as db:
                return dispatch_stage_intent_candidate(db,business_id=business,entity_type=kind,
                    enrollment_id=target,step_order=1,dispatch=callback)
        # Both tenants are running and have real pending intents. No mapping
        # is installed by default, and a caller-set GUC cannot grant access.
        if tick()!="not_pending_or_locked" or tick("deal")!="not_pending_or_locked" or calls:
            raise RuntimeError("Unbound dispatcher accepted an intent")
        bind(bid)
        with dispatcher.begin() as conn:
            conn.execute(sa.text("SELECT set_config('arc.business_id',:bid,true)"),dict(bid=str(other_bid)))
            if conn.scalar(sa.text("SELECT public.arc_lead_stage_claim_candidate(:bid,:eid,1)"),
                    dict(bid=other_bid,eid=other_eid)) is not None:
                raise RuntimeError("Dispatcher tenant GUC spoof allowed")
        if tick(business=other_bid,enrollment=other_eid)!="not_pending_or_locked" or calls:
            raise RuntimeError("Dispatcher crossed tenant binding")
        with fixture.connect() as blocker:
            check_fixture(blocker,marker,require_empty=False)
            blocker.execute(sa.text(f"SELECT business_id FROM {DISPATCHER_SCOPE_TABLE} WHERE business_id=:bid FOR UPDATE"),
                dict(bid=bid)).one()
            if tick()!="not_pending_or_locked":
                raise RuntimeError("Dispatcher bypassed locked binding")
            blocker.rollback()
        if (tick()!="reported_success" or tick()!="not_pending_or_locked"
                or tick("deal")!="reported_success" or tick("deal")!="not_pending_or_locked"
                or tick("deal",enrollment=eid)!="not_pending_or_locked"):
            raise RuntimeError("Separated dispatcher outcome or replay refusal mismatch")
        # Test FINISH authorization with a real token acquired while explicitly
        # bound to the other tenant. Revocation must prevent even a valid token.
        bind(other_bid)
        with dispatcher.begin() as conn:
            claimed=conn.scalar(sa.text("SELECT public.arc_lead_stage_claim_candidate(:bid,:eid,1)"),
                dict(bid=other_bid,eid=other_eid))
            if claimed is None:
                raise RuntimeError("Explicit second tenant binding failed")
            token=claimed["claim_token"]
        bind(other_bid,False)
        with dispatcher.begin() as conn:
            if conn.scalar(sa.text("SELECT public.arc_lead_stage_finish_candidate(:bid,:eid,1,:token,true)"),
                    dict(bid=other_bid,eid=other_eid,token=token)) is not False:
                raise RuntimeError("Revoked tenant binding accepted finish")
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            if owner.scalar(sa.text(f"SELECT status FROM {LEAD_TABLE} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"),
                    dict(bid=other_bid,eid=other_eid))!="claimed":
                raise RuntimeError("Revoked finish mutated claim")
        bind(other_bid)
        with dispatcher.begin() as conn:
            if conn.scalar(sa.text("SELECT public.arc_lead_stage_finish_candidate(:bid,:eid,1,:token,false)"),
                    dict(bid=other_bid,eid=other_eid,token=token)) is not True:
                raise RuntimeError("Authorized settlement could not resume")
        bind(other_bid,False)
        with fixture.connect() as owner:
            check_fixture(owner,marker,require_empty=False)
            row=owner.execute(sa.text(f"""SELECT status,claimed_at,finished_at FROM {LEAD_TABLE}
                WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"""),
                dict(bid=bid,eid=eid)).one()
            deal_row=owner.execute(sa.text(f"SELECT status,claimed_at,finished_at FROM {DEAL_TABLE} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"),dict(bid=bid,eid=deal_eid)).one()
            if (row.status!="reported_success" or row.claimed_at is None or row.finished_at is None
                    or deal_row.status!="reported_success" or deal_row.claimed_at is None
                    or deal_row.finished_at is None or calls!=["lead","deal"]):
                raise RuntimeError("Separated dispatcher did not settle durable intent")
        receipt["crm_candidate_scheduler_scope_default_denied_verified"]=True
        receipt["crm_candidate_scheduler_scope_admission_and_run_verified"]=True
        receipt["crm_candidate_scheduler_producer_insert_rls_verified"]=True
        receipt["crm_candidate_scheduler_mixed_parent_denials_verified"]=7
        receipt["crm_candidate_scheduler_scope_lock_and_revocation_verified"]=True
        rehearse_full_scheduler_under_rls(fixture,marker,worker,dispatcher,ids,receipt)
        receipt["crm_candidate_scheduler_base_table_rls_verified"]=True
        receipt["crm_candidate_core_rls_read_write_and_revocation_verified"]=True
        receipt["crm_candidate_core_rls_full_scheduler_action_execution_verified"]=True
        receipt["crm_candidate_dispatcher_effective_acl_verified"]=True
        receipt["crm_candidate_dispatcher_real_login_verified"]=True
        receipt["crm_candidate_scheduler_dispatch_denials_verified"]=5
        receipt["crm_candidate_dispatcher_sql_denials_verified"]=19
        receipt["crm_candidate_dispatcher_tenant_scope_verified"]=True
        receipt["crm_candidate_dispatcher_revoked_finish_refused_verified"]=True
        receipt["crm_candidate_dispatcher_synthetic_deal_dispatch_verified"]=True
        receipt["crm_candidate_dispatcher_synthetic_lead_dispatch_verified"]=True
        receipt["crm_candidate_dispatcher_deal_missing_claim_verified"]=True
    finally:
        dispatcher.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                # Explicit fixture cleanup only; this is not an approved
                # production history purge or a populated-schema downgrade.
                owner.execute(sa.text(f"DELETE FROM {LEAD_TABLE} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"),
                    dict(bid=bid,eid=eid))
                owner.execute(sa.text(f"DELETE FROM {LEAD_TABLE} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"),dict(bid=other_bid,eid=other_eid))
                owner.execute(sa.text(f"DELETE FROM {DEAL_TABLE} WHERE business_id=:bid AND enrollment_id=:eid AND step_order=1"),dict(bid=bid,eid=deal_eid))
                owner.execute(sa.text(f"DELETE FROM {DISPATCHER_SCOPE_TABLE} WHERE business_id IN (:bid,:other)"),dict(bid=bid,other=other_bid))
                owner.execute(sa.text(f"DELETE FROM {LIFECYCLE_TABLE} WHERE business_id IN (:bid,:other)"),dict(bid=bid,other=other_bid))
                owner.execute(sa.text(f"DELETE FROM {CLAIMS_TABLE} WHERE enrollment_id=:eid"),dict(eid=eid))
                owner.execute(sa.text(f"DELETE FROM {SCHEDULER_SCOPE_TABLE} WHERE business_id IN (:bid,:other)"),dict(bid=bid,other=other_bid))
                owner.execute(sa.text(f"DELETE FROM {POLICY_TABLE} WHERE business_id IN (:bid,:other)"),dict(bid=bid,other=other_bid))
                for table,ident in reversed(parents):
                    owner.execute(sa.delete(table).where(table.c.id==ident))
                owner.execute(sa.delete(CrmProcessStage.__table__).where(CrmProcessStage.__table__.c.id==new_stage))
                owner.exec_driver_sql("REVOKE SELECT ON public.crm_sequences FROM arc_clean_worker")
                remove_empty_candidate_schema(owner)
                if schema_manifest(owner)!=baseline or security_manifest(owner,marker)!=security:
                    raise RuntimeError("Separated dispatcher fixture cleanup mismatch")
    receipt["crm_candidate_dispatcher_role_verified"]=True
    receipt["crm_candidate_dispatcher_production_role_applied"]=False
    receipt["crm_candidate_dispatcher_actual_delivery_verified"]=False



def rehearse_crm_worker_contract(fixture,marker,tables,receipt):
    """Concurrent reminder claims and empty-sequence completion; no provider delivery."""
    import sqlalchemy as sa
    from datetime import datetime,timedelta
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import DBAPIError
    from unittest.mock import patch
    from adapters.db.models.user import User
    from adapters.db.models.business import Business,BusinessType,BusinessField
    from adapters.db.models.business_crm_settings import BusinessCrmSettings
    from adapters.db.models.crm import (CrmProcessDefinition,CrmProcessStage,Lead,
        CrmActivity,CrmReminderDedup,CrmSequence,CrmSequenceEnrollment)
    from app.services import crm_automation_service as service
    from app.services.crm_sequence_lifecycle_candidate import (LIFECYCLE_DDL,RUN_DDL,
        TRANSITION_DDL,LIFECYCLE_TABLE,RUN_SIGNATURE,TRANSITION_SIGNATURE)
    from app.services.crm_sequence_processing_recovery_candidate import CLAIMS_TABLE,CLAIMS_DDL

    receipt["phase"]="crm_worker_contract"
    reads=("businesses","business_crm_settings","crm_leads","crm_deals","crm_activities",
           "crm_reminder_dedup","crm_sequence_enrollments","crm_sequence_steps")
    updates=("completed_at","status")
    grants=([("SELECT","TABLE","public."+n) for n in reads]+[
        ("INSERT","TABLE","public.crm_reminder_dedup"),
        ("UPDATE ("+",".join(updates)+")","TABLE","public.crm_sequence_enrollments"),
        ("USAGE","SEQUENCE","public.crm_reminder_dedup_id_seq"),
    ])
    login="arc_clean_worker_login"
    url=sa.URL.create("postgresql+psycopg2",username=login,
        password="arc-clean-worker-fixture-only",host=HOST,port=PORT,database=DATABASE)
    worker=sa.create_engine(url,poolclass=sa.pool.NullPool,connect_args={"connect_timeout":5})
    parents=[]
    committed=False
    ids={}
    now=datetime.utcnow()
    try:
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            before=check_reference_rows(owner,tables)
            baseline=security_manifest(owner,marker)
            currency=owner.scalar(sa.text("SELECT id FROM public.currencies WHERE code='IRR'"))
            def seed(model,**values):
                t=model.__table__
                key=list(t.primary_key.columns)[0]
                ident=owner.execute(sa.insert(t).values(**values).returning(key)).scalar_one()
                parents.append((t,key,ident))
                return ident
            for label,enabled in (("enabled",True),("disabled",False),("missing",None)):
                uid=seed(User,first_name="CI",email=f"arc-crm-worker-{label}@example.invalid",
                    password_hash="not-a-login-hash",referral_code=f"arc-crm-worker-{label}")
                bid=seed(Business,name="CI worker "+label,owner_id=uid,
                    business_type=BusinessType.COMPANY,business_field=BusinessField.SERVICE,
                    default_currency_id=currency)
                if enabled is not None:
                    seed(BusinessCrmSettings,business_id=bid,follow_up_notify_enabled=enabled)
                proc=seed(CrmProcessDefinition,business_id=bid,process_type="lead_funnel",
                    code="CI-worker-funnel",name="CI worker funnel",created_by_user_id=uid,
                    is_default=False,is_active=True)
                stage=seed(CrmProcessStage,process_definition_id=proc,stage_code="new",
                    name="CI new",order_index=0,is_win=False,is_lost=False)
                lead=seed(Lead,business_id=bid,process_definition_id=proc,stage_id=stage,
                    code="CI-due",name="CI due",created_by_user_id=uid,
                    next_follow_up_at=now-timedelta(minutes=10),sla_due_at=now-timedelta(hours=2))
                task=seed(CrmActivity,business_id=bid,lead_id=lead,code="CI-task",
                    activity_type="call",activity_date=now,is_task=True,status="open",
                    due_at=now-timedelta(hours=1),created_by_user_id=uid)
                ids[label]=(bid,uid,lead,task)
                if enabled:
                    future=seed(Lead,business_id=bid,process_definition_id=proc,stage_id=stage,
                        code="CI-future",name="CI future",created_by_user_id=uid,
                        next_follow_up_at=now+timedelta(days=2),sla_due_at=now+timedelta(days=2))
                    seq=seed(CrmSequence,business_id=bid,name="CI empty sequence",is_active=True)
                    for label2,due in (("due_enrollment",now-timedelta(minutes=1)),
                                       ("future_enrollment",now+timedelta(days=2))):
                        ids[label2]=seed(CrmSequenceEnrollment,business_id=bid,sequence_id=seq,
                            entity_type="lead",entity_id=lead if label2=="due_enrollment" else future,
                            status="active",next_run_at=due,current_step_order=0)
            for privilege,kind,target in grants:
                owner.exec_driver_sql(f"GRANT {privilege} ON {kind} {target} TO arc_clean_worker")
        committed=True
        with worker.connect() as conn:
            identity=conn.execute(sa.text("""SELECT current_database(),current_user,session_user,
                pg_get_userbyid(d.datdba),shobj_description(d.oid,'pg_database'),
                pg_has_role(current_user,'arc_clean_worker','USAGE'),
                pg_has_role(current_user,'arc_clean_owner','MEMBER'),
                pg_has_role(current_user,'arc_clean_runtime','MEMBER')
                FROM pg_database d WHERE d.datname=current_database()""")).one()
            if tuple(identity)!=(DATABASE,login,login,OWNER,marker,True,False,False):
                raise RuntimeError("CRM worker identity mismatch")
            matrix=runtime_permission_matrix(conn)
            if matrix["tables"]!=sorted([[n,"SELECT"] for n in reads]+[["crm_reminder_dedup","INSERT"]]):
                raise RuntimeError("CRM worker table access mismatch")
            if matrix["sequences"]!=[["crm_reminder_dedup_id_seq","USAGE"]] or matrix["grant_options"] or matrix["routines"]:
                raise RuntimeError("CRM worker extra privileges")
            if [r for r in matrix["columns"] if r[-1]=="UPDATE"]!=sorted(
                [["crm_sequence_enrollments",c,"UPDATE"] for c in updates]
            ):
                raise RuntimeError("CRM worker update scope mismatch")
            for sql in ("SELECT id FROM public.users LIMIT 1",
                        "SELECT id FROM public.api_keys LIMIT 1",
                        "UPDATE public.crm_leads SET score=0 WHERE false",
                        "UPDATE public.business_crm_settings SET follow_up_notify_enabled=true WHERE false",
                        "DELETE FROM public.crm_reminder_dedup WHERE false",
                        "UPDATE public.crm_sequence_enrollments SET entity_id=0 WHERE false",
                        "CREATE TABLE public.arc_ci_crm_worker_forbidden(id integer)",
                        "SET ROLE arc_clean_runtime"):
                try:
                    with conn.begin_nested():
                        conn.exec_driver_sql(sql)
                except DBAPIError as exc:
                    if getattr(exc.orig,"pgcode",None)!="42501":
                        raise
                else:
                    raise RuntimeError("Forbidden CRM worker operation allowed")

        # Mock only the external notification boundary. Queries, business
        # settings, dedup records, and commits are the real service code.
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event,Lock
        entered=Event()
        release=Event()
        counter_lock=Lock()
        calls=[]
        def simulated_notify(db,**kwargs):
            # Confirm the claim is visible on a separate owner connection
            # before any simulated delivery. No external service is called.
            with fixture.connect() as observer:
                check_fixture(observer,marker,require_empty=False)
                count=observer.scalar(sa.select(sa.func.count()).select_from(CrmReminderDedup).where(
                    CrmReminderDedup.business_id==kwargs["business_id"],
                    CrmReminderDedup.entity_type==kwargs["entity_type"],
                    CrmReminderDedup.entity_id==kwargs["entity_id"],
                    CrmReminderDedup.reminder_key.like({
                        "crm.follow_up_due":"follow_up:%",
                        "crm.task_overdue":"task_overdue:%",
                        "crm.lead_sla_breach":"sla_breach:%",
                    }[kwargs["event_key"]])))
                if count!=1:
                    raise RuntimeError("CRM reminder not committed before dispatch")
            with counter_lock:
                calls.append(kwargs)
                first=len(calls)==1
            if first:
                entered.set()
                if not release.wait(15):
                    raise RuntimeError("CRM concurrent worker release timed out")
            # Treat one result as ambiguous: the durable reservation must
            # remain, so a subsequent tick cannot silently resend it.
            return kwargs["event_key"]!="crm.task_overdue"

        def tick():
            with Session(worker,autoflush=False,expire_on_commit=False) as session:
                return service.process_follow_up_reminders(session)

        with patch.object(service,"_notify",side_effect=simulated_notify) as notify:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(tick)
                try:
                    if not entered.wait(15):
                        raise RuntimeError("CRM first worker did not enter dispatch")
                    second=pool.submit(tick)
                    second_stats=second.result(timeout=15)
                finally:
                    release.set()
                first_stats=first.result(timeout=15)
            stats={k:first_stats[k]+second_stats[k] for k in first_stats}
            if stats!={"follow_up":1,"task_overdue":0,"sla_breach":1}:
                raise RuntimeError("CRM concurrent reminder stats mismatch")
            bid,uid,lead,task=ids["enabled"]
            expected={(bid,uid,"lead",lead,"crm.follow_up_due"),
                      (bid,uid,"lead",lead,"crm.lead_sla_breach"),
                      (bid,uid,"activity",task,"crm.task_overdue")}
            actual={(c.kwargs["business_id"],c.kwargs["user_id"],c.kwargs["entity_type"],
                     c.kwargs["entity_id"],c.kwargs["event_key"]) for c in notify.call_args_list}
            if actual!=expected or notify.call_count!=3:
                raise RuntimeError("CRM worker recipient or disabled-business mismatch")
            with Session(worker,autoflush=False,expire_on_commit=False) as session:
                if service.process_follow_up_reminders(session)!={"follow_up":0,"task_overdue":0,"sla_breach":0}:
                    raise RuntimeError("CRM sequential reminder dedup failed")
                if service.tick_sequences(session)!={"processed":0,"completed":1,"errors":0}:
                    raise RuntimeError("CRM empty sequence completion mismatch")
                if service.tick_sequences(session)!={"processed":0,"completed":0,"errors":0}:
                    raise RuntimeError("CRM sequence completion repeated")
            if notify.call_count!=3:
                raise RuntimeError("Unexpected repeated CRM delivery")
        with fixture.connect() as observer:
            check_fixture(observer,marker,require_empty=False)
            dedup=observer.execute(sa.select(CrmReminderDedup.business_id,
                CrmReminderDedup.entity_type,CrmReminderDedup.entity_id,
                CrmReminderDedup.reminder_key)).all()
            if len(dedup)!=3 or {(r.business_id,r.entity_type,r.entity_id) for r in dedup}!={
                (bid,"lead",lead),(bid,"activity",task)
            } or {r.reminder_key.split(":",1)[0] for r in dedup}!={"follow_up","task_overdue","sla_breach"}:
                raise RuntimeError("CRM committed dedup inventory mismatch")
            rows={r.id:(r.status,r.completed_at,r.next_run_at) for r in observer.execute(
                sa.select(CrmSequenceEnrollment.id,CrmSequenceEnrollment.status,
                    CrmSequenceEnrollment.completed_at,CrmSequenceEnrollment.next_run_at))}
            if rows[ids["due_enrollment"]][0]!="completed" or rows[ids["due_enrollment"]][1] is None or rows[ids["future_enrollment"]][0]!="active" or rows[ids["future_enrollment"]][1] is not None:
                raise RuntimeError("CRM committed enrollment state mismatch")
        rehearse_crm_recovery_candidate(fixture,marker,worker,ids,receipt)
        with fixture.begin() as owner:
            check_fixture(owner,marker,require_empty=False)
            lifecycle_structure=schema_manifest(owner)
            lifecycle_security=security_manifest(owner,marker)
            owner.exec_driver_sql(LIFECYCLE_DDL)
            owner.exec_driver_sql(CLAIMS_DDL)
            owner.exec_driver_sql(f"""GRANT INSERT (business_id,enrollment_id,sequence_id,entity_id,
                prior_order,step_order,dedup_id,action_type) ON {CLAIMS_TABLE} TO arc_clean_worker""")
            owner.exec_driver_sql(RUN_DDL)
            owner.exec_driver_sql(TRANSITION_DDL)
            for sig in (RUN_SIGNATURE,TRANSITION_SIGNATURE):
                owner.exec_driver_sql(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
            owner.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {RUN_SIGNATURE} TO arc_clean_worker")
            # Explicit fixture activation for previously qualified isolated routes.
            for label in ("enabled","disabled"):
                owner.execute(sa.text(f"INSERT INTO {LIFECYCLE_TABLE}(business_id,state) VALUES (:bid,'running')"),
                    dict(bid=ids[label][0]))
        try:
            rehearse_notification_sequence_candidate(fixture,marker,worker,ids,receipt)
            rehearse_task_sequence_candidate(fixture,marker,worker,ids,receipt)
            rehearse_lead_stage_sequence_candidate(fixture,marker,worker,ids,receipt)
            rehearse_deal_stage_sequence_candidate(fixture,marker,worker,ids,receipt)
            rehearse_sms_sequence_candidate(fixture,marker,worker,ids,receipt)
            rehearse_unified_sequence_batch(fixture,marker,worker,ids,receipt)
            rehearse_sequence_lifecycle_candidate(fixture,marker,worker,ids,receipt)
            rehearse_processing_recovery_candidate(fixture,marker,worker,ids,receipt)
        finally:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.exec_driver_sql(f"DROP FUNCTION {TRANSITION_SIGNATURE}")
                owner.exec_driver_sql(f"DROP FUNCTION {RUN_SIGNATURE}")
                owner.exec_driver_sql(f"DROP TABLE {CLAIMS_TABLE}")
                owner.exec_driver_sql(f"DROP TABLE {LIFECYCLE_TABLE}")
                if schema_manifest(owner)!=lifecycle_structure or security_manifest(owner,marker)!=lifecycle_security:
                    raise RuntimeError("Lifecycle gate cleanup mismatch")
        rehearse_candidate_schema_migration(fixture,marker,ids,receipt)
        rehearse_candidate_dispatcher_role(fixture,marker,worker,ids,receipt)
        receipt["crm_worker_reminder_cases_verified"]=3
        receipt["crm_worker_disabled_and_future_exclusion_verified"]=True
        receipt["crm_worker_sequential_dedup_verified"]=True
        receipt["crm_worker_empty_sequence_completion_verified"]=True
        receipt["crm_worker_sql_denials_verified"]=8
    finally:
        worker.dispose()
        if committed:
            with fixture.begin() as owner:
                check_fixture(owner,marker,require_empty=False)
                owner.execute(sa.delete(CrmReminderDedup.__table__).where(
                    CrmReminderDedup.business_id.in_([ids["enabled"][0],ids["disabled"][0],ids["missing"][0]])))
                for table,key,ident in reversed(parents):
                    if owner.execute(sa.delete(table).where(key==ident)).rowcount!=1:
                        raise RuntimeError("CRM worker seed cleanup mismatch")
                for privilege,kind,target in reversed(grants):
                    owner.exec_driver_sql(f"REVOKE {privilege} ON {kind} {target} FROM arc_clean_worker")
                if check_reference_rows(owner,tables)!=before or security_manifest(owner,marker)!=baseline:
                    raise RuntimeError("CRM worker grant or data cleanup mismatch")
    receipt["crm_worker_contract_verified"]=True
    receipt["crm_worker_cleanup_verified"]=True
    receipt["crm_worker_concurrent_dedup_verified"]=True
    receipt["crm_worker_claim_before_dispatch_verified"]=True
    receipt["crm_worker_ambiguous_claim_retained_verified"]=True
    receipt["crm_worker_missing_settings_exclusion_verified"]=True
    receipt["crm_worker_full_sequence_execution_verified"]=False
    receipt["crm_worker_external_delivery_qualified"]=False


def run(receipt, marker):
    import sqlalchemy as sa
    # Independent fixed local connection before importing application models.
    url = sa.URL.create("postgresql+psycopg2", username=OWNER, password=PASSWORD,
                        host=HOST, port=PORT, database=DATABASE)
    fixture = sa.create_engine(url, poolclass=sa.pool.NullPool,
                               connect_args={"connect_timeout": 5})
    try:
        receipt["phase"] = "fixture_identity"
        with fixture.connect() as conn:
            check_fixture(conn, marker, require_empty=True)
        receipt["fixture_verified"] = True
        receipt["phase"] = "model_import"
        from adapters.db.session import Base, engine
        import adapters.db.models
        import adapters.db.models.crm_chat
        import adapters.db.models.business_crm_settings
        from alembic.script import ScriptDirectory
        from alembic.migration import MigrationContext
        from alembic.autogenerate import compare_metadata
        if (engine.url.host, engine.url.port, engine.url.database,
            engine.url.username, engine.url.password) != (HOST, PORT, DATABASE, OWNER, PASSWORD):
            raise RuntimeError("Application settings diverge from local fixture")
        if ScriptDirectory("migrations").get_heads() != [EXPECTED_HEAD]:
            raise RuntimeError("Unexpected migration graph head")
        metadata = Base.metadata
        tables = {t.name: t for t in metadata.tables.values()}
        if len(tables) != len(metadata.tables) or any(t.schema not in (None, "public") for t in tables.values()):
            raise RuntimeError("Unexpected table namespace")
        if not all(name in tables and cols <= set(tables[name].c.keys()) for name, cols in REQUIRED.items()):
            raise RuntimeError("Required application model contract missing")
        receipt["model_tables"] = len(tables)
        receipt["phase"] = "router_registry_preflight"
        # Import the exercised routers before DDL, but do not use their side
        # effects to fill gaps in the canonical registry.
        from adapters.api.v1 import accounts, crm, currencies, ping_pong, invoices
        from app.services import warehouse_service, document_list_sort
        added = set(t.name for t in metadata.tables.values()) - set(tables)
        receipt["router_import_extra_models"] = sorted(added)
        if added:
            raise RuntimeError("Router imports added unregistered model tables")
        receipt["router_registry_preflight_verified"] = True
        receipt["phase"] = "foreign_key_resolution"
        issues = foreign_key_issues(metadata)
        receipt["foreign_key_count"] = sum(len(t.foreign_keys) for t in tables.values())
        receipt["unresolved_foreign_key_count"] = len(issues)
        receipt["unresolved_foreign_keys"] = issues
        if issues:
            raise RuntimeError("Unresolved model foreign keys; DDL refused")
        receipt["phase"] = "create_metadata"
        with fixture.begin() as conn:
            check_fixture(conn, marker, require_empty=True)
            metadata.create_all(conn, checkfirst=False)
        receipt["metadata_created"] = True
        receipt["phase"] = "inspect_schema"
        with fixture.connect() as conn:
            check_fixture(conn, marker, require_empty=False)
            ins = sa.inspect(conn)
            actual = set(ins.get_table_names(schema="public"))
            missing = set(tables) - actual
            extra = actual - set(tables)
            receipt["database_tables"] = len(actual)
            receipt["missing_table_count"] = len(missing)
            receipt["extra_table_count"] = len(extra)
            receipt["missing_tables"] = sorted(missing)
            receipt["extra_tables"] = sorted(extra)
            if missing or extra:
                raise RuntimeError("Table inventory mismatch")
            column_mismatch = []
            nonempty = []
            for name, table in sorted(tables.items()):
                if set(table.c.keys()) != {c["name"] for c in ins.get_columns(name, schema="public")}:
                    column_mismatch.append(name)
                if conn.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
                    nonempty.append(name)
            receipt["column_mismatch_tables"] = column_mismatch
            receipt["all_model_tables_empty"] = not nonempty
            receipt["alembic_version_absent"] = conn.scalar(sa.text("SELECT to_regclass('public.alembic_version') IS NULL")) is True
            receipt["public_indexes"] = conn.scalar(sa.text("SELECT count(*) FROM pg_indexes WHERE schemaname='public'"))
            receipt["public_constraints"] = conn.scalar(sa.text("SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public'"))
            if column_mismatch or nonempty or not receipt["alembic_version_absent"]:
                raise RuntimeError("Clean schema contract mismatch")
            receipt["phase"] = "foreign_key_catalog_contract"
            verify_catalog_foreign_keys(conn, metadata, receipt)
            receipt["phase"] = "descending_index_contract"
            # Check actual PostgreSQL catalog ordering independently of Alembic.
            index_ok = conn.execute(sa.text("""
                SELECT i.indisvalid AND i.indisready AND NOT i.indisunique
                       AND i.indnkeyatts = 1 AND i.indnatts = 1
                       AND i.indpred IS NULL AND i.indexprs IS NULL
                       AND a.attname = 'score' AND am.amname = 'btree'
                       AND (i.indoption[0] & 1) = 1
                  FROM pg_index i
                  JOIN pg_class t ON t.oid = i.indrelid
                  JOIN pg_namespace n ON n.oid = t.relnamespace
                  JOIN pg_class idx ON idx.oid = i.indexrelid
                  JOIN pg_am am ON am.oid = idx.relam
                  JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = i.indkey[0]
                 WHERE n.nspname = 'public' AND t.relname = 'ping_pong_scores'
                   AND idx.relname = 'idx_ping_pong_score'
            """)).scalar_one_or_none()
            receipt["ping_pong_score_descending_index_verified"] = index_ok is True
            if index_ok is not True:
                raise RuntimeError("Descending score index contract not confirmed")
            receipt["phase"] = "migration_object_inventory"
            inspect_known_migration_gaps(conn, receipt)
            receipt["phase"] = "server_default_catalog_presence"
            verify_explicit_default_presence(conn, metadata, receipt)
            receipt["phase"] = "metadata_roundtrip"
            context = MigrationContext.configure(conn, opts={"compare_type": True, "compare_server_default": True})
            diffs = compare_metadata(context, metadata)
            # No SQL is emitted; report kinds and safe catalog identifiers.
            kinds = {}
            def count_diff(diff):
                if isinstance(diff, list):
                    for item in diff:
                        count_diff(item)
                elif isinstance(diff, tuple) and diff and isinstance(diff[0], str):
                    kinds[diff[0]] = kinds.get(diff[0], 0) + 1
                else:
                    kinds["unclassified"] = kinds.get("unclassified", 0) + 1
            for diff in diffs:
                count_diff(diff)
            receipt["index_diff_details"] = index_diff_details(diffs)
            receipt["metadata_diff_kinds"] = kinds
            receipt["metadata_diff_count"] = sum(kinds.values())
            receipt["metadata_roundtrip_matches"] = not diffs
            receipt["server_defaults_compared"] = True
            receipt["server_default_diff_details"] = server_default_diff_details(diffs)
            receipt["server_default_diff_count"] = kinds.get("modify_default", 0)
            receipt["server_default_roundtrip_verified"] = not diffs
            if diffs:
                raise RuntimeError("Metadata roundtrip differences require review")
        baseline_manifest = rehearse_schema_manifest(fixture, marker, receipt)
        baseline_security = rehearse_security_manifest(fixture, marker, receipt)
        rehearse_effective_runtime_matrix(fixture, marker, receipt)
        receipt["phase"] = "performance_overlay_preflight"
        rehearse_performance_objects(fixture, marker, receipt)
        rehearse_alembic_lock_contention(fixture, marker, receipt)
        rehearse_schema_coordination(fixture, marker, receipt)
        rehearse_committed_schema_coordination(fixture, marker, receipt)
        rehearse_candidate_revision_graph(fixture, marker, receipt)
        rehearse_json_embedding_fallback(fixture, marker, receipt)
        receipt["phase"] = "reference_seed_preflight"
        rehearse_reference_seed(fixture, marker, tables, receipt)
        rehearse_account_reference_overlay(fixture, marker, tables, receipt)
        rehearse_notification_reference_overlay(fixture, marker, tables, receipt)
        rehearse_ai_reference_overlay(fixture, marker, tables, receipt)
        rehearse_ai_catalog_reference_overlay(fixture, marker, tables, receipt)
        rehearse_support_marketplace_overlay(fixture, marker, tables, receipt)
        rehearse_firewall_fx_reference_overlay(fixture, marker, tables, receipt)
        rehearse_unified_reference_overlay(fixture, marker, tables, receipt)
        rehearse_orm_operations(fixture, marker, tables, receipt)
        rehearse_api_routes(fixture, marker, tables, receipt)
        rehearse_restricted_api_routes(fixture, marker, tables, receipt)
        rehearse_notification_worker_contract(fixture,marker,tables,receipt)
        rehearse_crm_worker_contract(fixture,marker,tables,receipt)
        rehearse_tenant_routes(fixture, marker, tables, receipt)
        receipt["phase"] = "final_schema_manifest"
        with fixture.connect() as conn:
            check_fixture(conn,marker,require_empty=False)
            if schema_manifest(conn)!=baseline_manifest:
                raise RuntimeError("Final structural manifest differs from clean baseline")
            if security_manifest(conn,marker)!=baseline_security:
                raise RuntimeError("Final security manifest differs from clean baseline")
        receipt["security_manifest_final_parity_verified"]=True
        receipt["schema_manifest_final_parity_verified"] = True
        if os.environ.get("ARC_CLEAN_EXPORT_MANIFEST")=="1":
            from pathlib import Path
            export={"source_sha":receipt["source_sha"],"schema":baseline_manifest,
                    "reference_values":receipt["reference_value_manifest"],
                    "security":baseline_security,
                    "unified_reference_table_counts":receipt["unified_reference_table_counts"],
                    "unified_reference_candidate_rows":receipt["unified_reference_candidate_rows"],
                    "unified_reference_synthetic_dependency_rows":receipt["unified_reference_synthetic_dependency_rows"],
                    "historical_schema_equivalence_verified":False,
                    "reference_data_complete":False,"live_bootstrap_authorized":False}
            with Path("arc-clean-schema-manifest.json").open("x",encoding="utf-8") as output:
                json.dump(export,output,ensure_ascii=True,sort_keys=True,indent=2)
        receipt["phase"] = "complete"
        receipt["rehearsal_passed"] = True
    finally:
        fixture.dispose()


def main():
    receipt = {"schema":"arc-clean-schema-rehearsal-v1", "phase":"environment_guard",
               "fixture_verified":False,"metadata_created":False,
               "metadata_roundtrip_matches":False,"rehearsal_passed":False,
               "historical_schema_equivalence_verified":False,
               "reference_seed_verified":False,"migration_history_verified":False,
               "orm_smoke_verified":False,"orm_mappers_configured":False,
               "api_router_smoke_verified":False,"tenant_router_smoke_verified":False,"catalog_fk_contract_verified":False,
               "server_defaults_compared":False,"server_default_roundtrip_verified":False,
               "performance_overlay_verified":False,"performance_data_contract_verified":False,
               "safe_expression_candidate_verified":False,"guarded_expression_verified":False,
               "live_bootstrap_authorized":False,"production_ready":False}
    try:
        marker, commit = validate_environment(os.environ)
        receipt["source_sha"] = commit
        run(receipt, marker)
    except Exception as exc:
        receipt["error_type"] = type(exc).__name__
        orig = getattr(exc, "orig", None)
        code = getattr(orig, "pgcode", None)
        if isinstance(code,str) and re.fullmatch(r"[0-9A-Z]{5}",code):
            receipt["sqlstate"] = code
        diag = getattr(orig,"diag",None)
        for key in ("table_name","column_name","constraint_name"):
            value = getattr(diag,key,None)
            if isinstance(value,str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}",value):
                receipt[key] = value
        print(json.dumps(receipt,sort_keys=True))
        return 1 if receipt["phase"]=="environment_guard" else 2
    print(json.dumps(receipt,sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
