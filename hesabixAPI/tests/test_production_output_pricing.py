from decimal import Decimal
from types import SimpleNamespace

from app.services.invoice_product_price_sync_service import (
    BASIS_COST_PRICE,
    INVOICE_PRODUCTION,
    _per_unit_line_currency,
)
from app.services.invoice_service import apply_production_output_unit_price_from_cost


def test_blank_finished_good_price_is_filled_from_production_cost():
    filled = apply_production_output_unit_price_from_cost(
        {
            "movement": "in",
            "unit_price": 0,
            "cost_price": 143048.75,
            "line_discount": 0,
            "tax_amount": 0,
            "line_total": 0,
        },
        Decimal("60"),
    )
    assert filled["unit_price"] == 143048.75
    assert filled["line_total"] == 8582925.0
    assert filled["cost_price"] == 143048.75


def test_manual_finished_good_price_is_not_overwritten():
    filled = apply_production_output_unit_price_from_cost(
        {
            "movement": "in",
            "unit_price": 150000,
            "cost_price": 143048.75,
            "line_total": 9000000,
        },
        Decimal("60"),
    )
    assert filled["unit_price"] == 150000
    assert filled["line_total"] == 9000000


def test_material_lines_keep_their_own_price():
    original = {
        "movement": "out",
        "unit_price": 0,
        "cost_price": 195000,
        "line_total": 0,
    }
    assert apply_production_output_unit_price_from_cost(original, Decimal("1.2")) == original


def test_production_sync_uses_finished_good_cost():
    assert _per_unit_line_currency(
        {"movement": "in", "cost_price": 143048.75, "unit_price": 0},
        Decimal("60"),
        BASIS_COST_PRICE,
        INVOICE_PRODUCTION,
    ) == Decimal("143048.75")


def test_zero_catalog_purchase_price_is_still_a_present_catalog_value():
    from app.services.invoice_purchase_price_snapshot_service import (
        resolve_catalog_purchase_price_main_base,
    )

    product = SimpleNamespace(
        base_purchase_price=Decimal("0"),
        purchase_price_fx=None,
        price_fx_currency_id=None,
    )
    main, source = resolve_catalog_purchase_price_main_base(None, None, product)
    assert main == Decimal("0")
    assert source == "product_base_purchase_price"
