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
    "businesses": {"id", "deleted_at"},
    "documents": {"id"},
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
            receipt["phase"] = "metadata_roundtrip"
            context = MigrationContext.configure(conn, opts={"compare_type": True, "compare_server_default": False})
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
            receipt["server_defaults_compared"] = False
            if diffs:
                raise RuntimeError("Metadata roundtrip differences require review")
        receipt["phase"] = "reference_seed_preflight"
        rehearse_reference_seed(fixture, marker, tables, receipt)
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
