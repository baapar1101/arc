"""Disposable schema tests for native lot identity and legacy preservation."""
from datetime import date, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.dialects import mssql, postgresql, sqlite
from sqlalchemy.schema import CreateIndex

from adapters.db.models.distribution import DistributionVanLot

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "migrations/versions/20261130_000001_distribution_van_lot_identity.py"


def _migration():
    spec = spec_from_file_location("van_identity_migration", PATH)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_migration_preserves_unresolved_legacy_rows_and_native_uniqueness(monkeypatch):
    migration = _migration()
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE inventory_lots (id BIGINT PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE product_variants (id BIGINT PRIMARY KEY)"))
        conn.execute(sa.text("""
            CREATE TABLE distribution_van_lots (
                id INTEGER PRIMARY KEY, van_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL, lot_code VARCHAR(64) NOT NULL,
                expiry_date DATE, quantity NUMERIC(18,3) NOT NULL,
                CONSTRAINT uq_dist_van_lot_key UNIQUE (van_id, product_id, lot_code, expiry_date)
            )
        """))
        conn.execute(sa.text("INSERT INTO distribution_van_lots VALUES (1, 31, 4, 'BATCH', '2027-01-01', 3.125)"))
        conn.execute(sa.text("INSERT INTO inventory_lots VALUES (101), (102)"))
        conn.execute(sa.text("INSERT INTO product_variants VALUES (51), (52)"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))
        migration.upgrade()
        assert conn.execute(sa.text("SELECT id, quantity, native_lot_id, variant_id FROM distribution_van_lots")).one() == (1, 3.125, None, None)
        insert = sa.text("""
            INSERT INTO distribution_van_lots
            (id, van_id, product_id, lot_code, expiry_date, quantity, native_lot_id, variant_id)
            VALUES (:id, 31, 4, 'BATCH', '2027-01-01', 2, :native, :variant)
        """)
        conn.execute(insert, {"id": 2, "native": 101, "variant": 51})
        conn.execute(insert, {"id": 3, "native": 102, "variant": 52})
        for values in (
            {"id": 4, "native": 101, "variant": 51},
            {"id": 4, "native": None, "variant": None},
            {"id": 4, "native": None, "variant": 51},
        ):
            with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
                conn.execute(insert, values)
        with pytest.raises(RuntimeError, match="native van lot identities exist"):
            migration.downgrade()
        assert conn.execute(sa.text("SELECT count(*) FROM distribution_van_lots")).scalar_one() == 3
        conn.execute(sa.text("DELETE FROM distribution_van_lots WHERE id IN (2,3)"))
        migration.downgrade()
        assert "native_lot_id" not in {c["name"] for c in sa.inspect(conn).get_columns("distribution_van_lots")}
        assert conn.execute(sa.text("SELECT id, quantity FROM distribution_van_lots")).one() == (1, 3.125)
    engine.dispose()


@pytest.mark.parametrize("dialect", [postgresql.dialect(), mssql.dialect(), sqlite.dialect()])
def test_filtered_identity_indexes_compile_for_supported_dialects(dialect):
    indexes = {idx.name: idx for idx in DistributionVanLot.__table__.indexes}
    native = str(CreateIndex(indexes["uq_dist_van_lot_native"]).compile(dialect=dialect)).upper()
    legacy = str(CreateIndex(indexes["uq_dist_van_lot_legacy"]).compile(dialect=dialect)).upper()
    assert "CREATE UNIQUE INDEX" in native and "WHERE NATIVE_LOT_ID IS NOT NULL" in native
    assert "CREATE UNIQUE INDEX" in legacy and "WHERE NATIVE_LOT_ID IS NULL" in legacy

def test_approval_migration_is_non_destructive_and_preserves_audit_history(monkeypatch):
    path = ROOT / "migrations/versions/20261130_000002_distribution_lot_approval.py"
    spec = spec_from_file_location("van_approval_migration", path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.down_revision == _migration().revision
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE businesses (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO businesses VALUES (1)"))
        conn.execute(sa.text("CREATE TABLE distribution_van_lots (id INTEGER PRIMARY KEY, quantity NUMERIC, native_lot_id BIGINT)"))
        conn.execute(sa.text("INSERT INTO distribution_van_lots VALUES (1, 3.125, NULL)"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))
        migration.upgrade()
        table = sa.Table(migration.TABLE, sa.MetaData(), autoload_with=conn)
        values = dict(business_id=1, van_id=31, legacy_row_id=1, native_lot_id=101,
                      approved_by_user_id=1, review_hash="a" * 64, reason="signed manifest",
                      evidence_allocation_ids=[10], review_snapshot={"read_only": True},
                      created_at=datetime(2026, 11, 30))
        conn.execute(table.insert().values(**values))
        with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
            conn.execute(table.insert().values(**values))
        with pytest.raises(RuntimeError, match="approval audit history exists"):
            migration.downgrade()
        assert conn.execute(sa.select(sa.func.count()).select_from(table)).scalar_one() == 1
        assert conn.execute(sa.text("SELECT * FROM distribution_van_lots")).one() == (1, 3.125, None)
        conn.execute(table.delete())
        migration.downgrade()
        assert not sa.inspect(conn).has_table(migration.TABLE)
        assert conn.execute(sa.text("SELECT * FROM distribution_van_lots")).one() == (1, 3.125, None)
    engine.dispose()

def test_remediation_migration_is_one_time_and_preserves_approval_audit(monkeypatch):
    path = ROOT / "migrations/versions/20261130_000003_distribution_lot_remediation.py"
    spec = spec_from_file_location("van_remediation_migration", path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    approval_path = ROOT / "migrations/versions/20261130_000002_distribution_lot_approval.py"
    approval_spec = spec_from_file_location("van_approval_migration_for_remediation", approval_path)
    approval_migration = module_from_spec(approval_spec)
    approval_spec.loader.exec_module(approval_migration)
    assert migration.down_revision == approval_migration.revision

    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE businesses (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO businesses VALUES (1)"))
        conn.execute(sa.text("CREATE TABLE distribution_van_lot_approvals (id INTEGER PRIMARY KEY, business_id INTEGER NOT NULL)"))
        conn.execute(sa.text("INSERT INTO distribution_van_lot_approvals VALUES (5, 1)"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))
        migration.upgrade()
        table = sa.Table(migration.TABLE, sa.MetaData(), autoload_with=conn)
        values = dict(business_id=1, approval_id=5, van_id=31, legacy_row_id=8,
                      native_lot_id=101, applied_by_user_id=1,
                      before_snapshot={"native_lot_id": None, "quantity": "2.000"},
                      after_snapshot={"native_lot_id": 101, "quantity": "2.000"},
                      created_at=datetime(2026, 11, 30))
        conn.execute(table.insert().values(**values))
        for duplicate in (
            dict(values),
            {**values, "approval_id": 6, "legacy_row_id": 8},
        ):
            with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
                conn.execute(table.insert().values(**duplicate))
        with pytest.raises(RuntimeError, match="remediation audit history exists"):
            migration.downgrade()
        assert conn.execute(sa.select(sa.func.count()).select_from(table)).scalar_one() == 1
        assert conn.execute(sa.text("SELECT * FROM distribution_van_lot_approvals")).one() == (5, 1)
        conn.execute(table.delete())
        migration.downgrade()
        assert not sa.inspect(conn).has_table(migration.TABLE)
        assert conn.execute(sa.text("SELECT * FROM distribution_van_lot_approvals")).one() == (5, 1)
    engine.dispose()
