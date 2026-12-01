"""Add native lot identity without guessing legacy van stock mappings.

Native lot IDs distinguish variants and manufacturing-date identities.
Existing rows stay unresolved (NULL). Separate filtered uniqueness preserves
the legacy key while allowing distinct native lots with the same label.
"""
import sqlalchemy as sa
from alembic import op

revision = "20261130_000001_van_identity"
down_revision = "20261128_000001_plan_snapshot"
branch_labels = None
depends_on = None

TABLE = "distribution_van_lots"
LEGACY_INDEX = "uq_dist_van_lot_legacy"
NATIVE_INDEX = "uq_dist_van_lot_native"


def upgrade():
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(sa.Column("native_lot_id", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("variant_id", sa.BigInteger(), nullable=True))
        batch.create_foreign_key("fk_dist_van_lot_native", "inventory_lots", ["native_lot_id"], ["id"])
        batch.create_foreign_key("fk_dist_van_lot_variant", "product_variants", ["variant_id"], ["id"])
        batch.create_check_constraint("ck_dist_van_lot_variant_identity",
                                      "variant_id IS NULL OR native_lot_id IS NOT NULL")
        batch.drop_constraint("uq_dist_van_lot_key", type_="unique")
    legacy = sa.text("native_lot_id IS NULL")
    native = sa.text("native_lot_id IS NOT NULL")
    op.create_index(LEGACY_INDEX, TABLE, ["van_id", "product_id", "lot_code", "expiry_date"],
                    unique=True, postgresql_where=legacy, mssql_where=legacy, sqlite_where=legacy)
    op.create_index(NATIVE_INDEX, TABLE, ["van_id", "product_id", "native_lot_id"],
                    unique=True, postgresql_where=native, mssql_where=native, sqlite_where=native)


def downgrade():
    table = sa.table(TABLE, sa.column("native_lot_id"), sa.column("variant_id"))
    count = op.get_bind().execute(sa.select(sa.func.count()).select_from(table).where(
        sa.or_(table.c.native_lot_id.is_not(None), table.c.variant_id.is_not(None))
    )).scalar_one()
    if count:
        raise RuntimeError("Cannot downgrade: native van lot identities exist")
    op.drop_index(NATIVE_INDEX, table_name=TABLE)
    op.drop_index(LEGACY_INDEX, table_name=TABLE)
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint("ck_dist_van_lot_variant_identity", type_="check")
        batch.drop_constraint("fk_dist_van_lot_variant", type_="foreignkey")
        batch.drop_constraint("fk_dist_van_lot_native", type_="foreignkey")
        batch.drop_column("variant_id")
        batch.drop_column("native_lot_id")
        batch.create_unique_constraint("uq_dist_van_lot_key", ["van_id", "product_id", "lot_code", "expiry_date"])
