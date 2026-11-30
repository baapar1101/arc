"""Disposable schema tests for native lot identity and legacy preservation."""
from datetime import date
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
