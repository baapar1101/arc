"""Exercise the four distribution migrations on disposable CI databases.

These tests deliberately use a minimal historical schema. They do not run
against production or claim to validate unrelated upstream migrations.
"""
from datetime import date, datetime
from decimal import Decimal
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

ROOT = Path(__file__).resolve().parents[1] / "migrations" / "versions"
MIGRATIONS = (
    "20261128_000001_distribution_plan_snapshot.py",
    "20261130_000001_distribution_van_lot_identity.py",
    "20261130_000002_distribution_lot_approval.py",
    "20261130_000003_distribution_lot_remediation.py",
)
BASE_TABLES = ("businesses", "inventory_lots", "product_variants",
               "distribution_daily_plan_locks", "distribution_van_lots")
ALL_TABLES = BASE_TABLES + ("distribution_van_lot_approvals", "distribution_van_lot_remediations")


@pytest.fixture(params=["postgresql", "mssql"])
def live_engine(request):
    dialect = request.param
    raw = os.getenv("TEST_POSTGRES_URL" if dialect == "postgresql" else "TEST_MSSQL_URL")
    if not raw:
        pytest.skip("Disposable database not configured")
    url = sa.engine.make_url(raw)
    assert os.getenv("GITHUB_ACTIONS") == "true", "Live schema test is CI-only"
    assert url.host == "127.0.0.1" and url.database == ("postgres" if dialect == "postgresql" else "master")
    engine = sa.create_engine(url)
    assert engine.dialect.name == dialect
    try:
        with engine.connect() as conn:
            assert not set(sa.inspect(conn).get_table_names()).intersection(ALL_TABLES), (
                "Refusing to modify existing tables"
            )
        # DDL is only executed after confirming these tables do not exist.
        try:
            with engine.begin() as conn:
                for name in ("businesses", "inventory_lots", "product_variants", "distribution_daily_plan_locks"):
                    conn.execute(sa.text(f"CREATE TABLE {name} (id BIGINT PRIMARY KEY)" if
                        name in ("inventory_lots", "product_variants") else f"CREATE TABLE {name} (id INTEGER PRIMARY KEY)"))
                conn.execute(sa.text("""
                    CREATE TABLE distribution_van_lots (
                        id INTEGER PRIMARY KEY, van_id INTEGER NOT NULL,
                        product_id INTEGER NOT NULL, lot_code VARCHAR(64) NOT NULL,
                        expiry_date DATE, quantity NUMERIC(18,3) NOT NULL,
                        CONSTRAINT uq_dist_van_lot_key UNIQUE (van_id, product_id, lot_code, expiry_date)
                    )
                """))
                conn.execute(sa.text("INSERT INTO businesses VALUES (1)"))
                conn.execute(sa.text("INSERT INTO inventory_lots VALUES (101), (102)"))
                conn.execute(sa.text("INSERT INTO product_variants VALUES (51), (52)"))
                conn.execute(sa.text("INSERT INTO distribution_daily_plan_locks VALUES (1)"))
                conn.execute(sa.text("INSERT INTO distribution_van_lots VALUES (1,31,4,'BATCH','2027-01-01',3.125)"))
            yield engine
        finally:
            with engine.begin() as conn:
                for name in reversed(ALL_TABLES):
                    if sa.inspect(conn).has_table(name):
                        conn.execute(sa.text(f"DROP TABLE {name}"))
    finally:
        engine.dispose()


def _load(name):
    spec = spec_from_file_location(name.removesuffix(".py"), ROOT / name)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(engine, module, direction, monkeypatch):
    with engine.begin() as conn:
        monkeypatch.setattr(module, "op", Operations(MigrationContext.configure(conn)))
        getattr(module, direction)()


def _rejected_insert(engine, statement, values):
    # Use independent transactions; PostgreSQL aborts transactions on errors,
    # and SQL Server must not inherit a failed statement's transaction state.
    with pytest.raises(sa.exc.IntegrityError):
        with engine.begin() as conn:
            conn.execute(statement, values)


def test_live_migration_chain_preserves_rows_and_enforces_audit_guards(live_engine, monkeypatch):
    engine = live_engine
    migrations = [_load(name) for name in MIGRATIONS]
    for before, after in zip(migrations, migrations[1:]):
        assert after.down_revision == before.revision
    for module in migrations:
        _run(engine, module, "upgrade", monkeypatch)

    with engine.begin() as conn:
        assert conn.execute(sa.text("SELECT id, quantity, native_lot_id, variant_id FROM distribution_van_lots")).one() == (
            1, Decimal("3.125"), None, None
        )
        assert conn.execute(sa.text("SELECT plan_snapshot FROM distribution_daily_plan_locks")).scalar_one() is None
        insert = sa.text("""
            INSERT INTO distribution_van_lots
                (id, van_id, product_id, lot_code, expiry_date, quantity, native_lot_id, variant_id)
            VALUES (:id, 31, 4, 'BATCH', '2027-01-01', 2, :native, :variant)
        """)
        conn.execute(insert, {"id": 2, "native": 101, "variant": 51})
        conn.execute(insert, {"id": 3, "native": 102, "variant": 52})

    for native, variant in ((101, 51), (None, None), (None, 51), (999, 51)):
        _rejected_insert(engine, insert, {"id": 4, "native": native, "variant": variant})
    with pytest.raises(RuntimeError, match="native van lot identities exist"):
        _run(engine, migrations[1], "downgrade", monkeypatch)

    with engine.begin() as conn:
        # MSSQL reflects JSON columns as NVARCHAR; retain JSON bind semantics
        # explicitly, as the application's declared ORM columns do.
        approvals = sa.Table(ALL_TABLES[-2], sa.MetaData(),
            sa.Column("evidence_allocation_ids", sa.JSON),
            sa.Column("review_snapshot", sa.JSON), autoload_with=conn)
        remediations = sa.Table(ALL_TABLES[-1], sa.MetaData(),
            sa.Column("before_snapshot", sa.JSON),
            sa.Column("after_snapshot", sa.JSON), autoload_with=conn)
        locks = sa.Table("distribution_daily_plan_locks", sa.MetaData(),
            sa.Column("plan_snapshot", sa.JSON), autoload_with=conn)
        approval = dict(business_id=1, van_id=31, legacy_row_id=1, native_lot_id=101,
                        approved_by_user_id=1, review_hash="a" * 64, reason="CI evidence",
                        evidence_allocation_ids=[10], review_snapshot={"read_only": True},
                        created_at=datetime(2026, 11, 30))
        conn.execute(approvals.insert(), approval)
        aid = conn.execute(sa.select(approvals.c.id)).scalar_one()
        remediation = dict(business_id=1, approval_id=aid, van_id=31, legacy_row_id=1,
                           native_lot_id=101, applied_by_user_id=1,
                           before_snapshot={"native_lot_id": None, "quantity": "3.125"},
                           after_snapshot={"native_lot_id": 101, "quantity": "3.125"},
                           created_at=datetime(2026, 11, 30))
        conn.execute(remediations.insert(), remediation)
        conn.execute(locks.update().values(plan_snapshot={"items": []}))

    _rejected_insert(engine, approvals.insert(), approval)
    _rejected_insert(engine, remediations.insert(), remediation)
    for index, error in ((3, "remediation audit history exists"),
                         (2, "approval audit history exists"),
                         (0, "stored distribution plan snapshots exist")):
        with pytest.raises(RuntimeError, match=error):
            _run(engine, migrations[index], "downgrade", monkeypatch)

    # Empty audit tables permit downgrade; existing historical rows survive.
    with engine.begin() as conn:
        conn.execute(remediations.delete())
        conn.execute(approvals.delete())
        conn.execute(sa.text("DELETE FROM distribution_van_lots WHERE id IN (2,3)"))
        conn.execute(locks.update().values(plan_snapshot=sa.null()))
    for module in reversed(migrations):
        _run(engine, module, "downgrade", monkeypatch)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT id, quantity FROM distribution_van_lots")).one() == (1, Decimal("3.125"))
        assert conn.execute(sa.text("SELECT id FROM distribution_daily_plan_locks")).scalar_one() == 1
        assert not sa.inspect(conn).has_table(ALL_TABLES[-1])
        assert not sa.inspect(conn).has_table(ALL_TABLES[-2])
