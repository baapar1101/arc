"""Publish the approved monthly and yearly Quick Sales plans in IRR."""

import sqlalchemy as sa
from alembic import op

revision = "20261128_000002_quick_sales_pricing"
down_revision = "20261128_000001_quick_sales_marketplace"
branch_labels = None
depends_on = None

PRICES_IN_RIALS = {"monthly": 2_000_000, "yearly": 9_900_000}


def upgrade() -> None:
    connection = op.get_bind()
    plugin_id = connection.execute(sa.text(
        "SELECT id FROM marketplace_plugins WHERE code = 'quick_sales'"
    )).scalar_one()
    currencies = connection.execute(sa.text("""
        SELECT id, code FROM currencies
        WHERE upper(btrim(code)) = 'IRR'
        ORDER BY id
    """)).all()
    if len(currencies) != 1 or currencies[0].code != "IRR":
        raise RuntimeError(f"Expected one canonical IRR currency (id, code); found {currencies!r}")
    currency_id = currencies[0].id

    connection.execute(sa.text("LOCK TABLE marketplace_plugin_plans IN SHARE ROW EXCLUSIVE MODE"))
    plans = connection.execute(sa.text("""
        SELECT id, period, currency_id, price FROM marketplace_plugin_plans
        WHERE plugin_id = :plugin_id AND lower(btrim(period)) IN ('monthly', 'yearly')
        ORDER BY id
    """), {"plugin_id": plugin_id}).all()
    existing = {}
    for plan in plans:
        if plan.period not in PRICES_IN_RIALS or plan.period in existing:
            raise RuntimeError(
                f"Ambiguous Quick Sales plans for plugin {plugin_id} "
                f"(id, period, currency_id, price): {plans!r}"
            )
        existing[plan.period] = plan.id

    for period, price in PRICES_IN_RIALS.items():
        if period in existing:
            connection.execute(sa.text("""
                UPDATE marketplace_plugin_plans
                SET price = :price, currency_id = :currency_id, is_active = true, updated_at = now()
                WHERE id = :plan_id
                    AND (price, currency_id, is_active) IS DISTINCT FROM (:price, :currency_id, true)
            """), {"price": price, "currency_id": currency_id, "plan_id": existing[period]})
        else:
            connection.execute(sa.text("""
                INSERT INTO marketplace_plugin_plans
                    (plugin_id, period, price, currency_id, is_active, created_at, updated_at)
                VALUES (:plugin_id, :period, :price, :currency_id, true, now(), now())
            """), {
                "plugin_id": plugin_id, "period": period, "price": price, "currency_id": currency_id
            })


def downgrade() -> None:
    # Preserve plan IDs referenced by purchases and licenses, and any later price changes.
    pass
