from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.invoice_profit_costing import (
    inventory_line_unit_cost_main_base,
    stamp_sales_return_in_layer_costs,
)
from app.services.invoice_service import (
    warehouse_inbound_layer_unit_cost_raw,
    _allocate_global_discount_to_lines,
    _build_cost_layers_from_movements,
    _consume_cost_layers_for_quantity,
    _document_adjustments_net_for_profit,
    _document_global_discount_amount_for_profit,
    _invoice_line_net_before_global_discount,
    _main_cost_to_line_unit,
    _movement_sort_key,
    _normalize_invoice_profit_basis,
    _normalize_invoice_profit_fifo_shortage_mode,
    _normalize_invoice_profit_method,
    _normalize_invoice_profit_overhead_type,
    _normalize_invoice_profit_type,
    _unit_cost_at_target_outbound_line,
    _unit_cost_fifo_jbfn_at_target_outbound_line,
    _unit_wma_cost_at_target_outbound_line,
)


def _movement(doc_id: int, d: str, movement: str, qty: str, cost: str | None = None):
    return {
        "document_id": doc_id,
        "document_date": d,
        "movement": movement,
        "quantity": Decimal(qty),
        "cost_price": Decimal(cost) if cost is not None else None,
    }


def test_fifo_layers_respect_historical_outgoing() -> None:
    movements = [
        _movement(1, "2026-01-01", "in", "100", "10"),
        _movement(2, "2026-01-02", "in", "50", "20"),
        _movement(3, "2026-01-03", "out", "80"),
    ]
    layers = _build_cost_layers_from_movements(movements, reverse=False)
    unit_cost = _consume_cost_layers_for_quantity(layers, Decimal("20"))
    assert unit_cost == Decimal("10")


def test_lifo_layers_respect_historical_outgoing() -> None:
    movements = [
        _movement(1, "2026-01-01", "in", "100", "10"),
        _movement(2, "2026-01-02", "in", "50", "20"),
        _movement(3, "2026-01-03", "out", "30"),
    ]
    layers = _build_cost_layers_from_movements(movements, reverse=True)
    unit_cost = _consume_cost_layers_for_quantity(layers, Decimal("10"))
    assert unit_cost == Decimal("20")


def test_consume_layers_fallback_to_last_known_cost() -> None:
    movements = [
        _movement(1, "2026-01-01", "in", "2", "15"),
    ]
    layers = _build_cost_layers_from_movements(movements, reverse=False)
    unit_cost = _consume_cost_layers_for_quantity(layers, Decimal("5"))
    assert unit_cost == Decimal("15")


def test_consume_layers_average_on_shortage() -> None:
    """بخش بدون لایه با average_purchase_on_shortage."""
    movements = [
        _movement(1, "2026-01-01", "in", "2", "15"),
    ]
    layers = _build_cost_layers_from_movements(movements, reverse=False)
    unit_cost = _consume_cost_layers_for_quantity(
        layers,
        Decimal("5"),
        fifo_shortage_mode="average_purchase_on_shortage",
        average_unit_for_shortage=Decimal("20"),
    )
    # 2*15 + 3*20 = 90 / 5 = 18
    assert unit_cost == Decimal("18")


def test_movement_sort_same_day_registered_at_before_document_id() -> None:
    """در یک روز، زمان ثبت سند از شناسهٔ سند برای ترتیب FIFO مهم‌تر است."""
    later_id_earlier_time = {
        "document_date": "2026-01-01",
        "registered_at": datetime(2026, 1, 1, 9, 0, 0),
        "document_id": 99,
        "invoice_item_line_id": 1,
        "movement": "in",
        "quantity": Decimal("1"),
        "cost_price": Decimal("150"),
    }
    earlier_id_later_time = {
        "document_date": "2026-01-01",
        "registered_at": datetime(2026, 1, 1, 11, 0, 0),
        "document_id": 50,
        "invoice_item_line_id": 1,
        "movement": "in",
        "quantity": Decimal("1"),
        "cost_price": Decimal("999"),
    }
    ordered = sorted([earlier_id_later_time, later_id_earlier_time], key=_movement_sort_key)
    assert ordered[0]["document_id"] == 99


def _mv_wma(
    doc_id: int,
    line_id: int,
    d: str,
    movement: str,
    qty: str,
    cost: str | None = None,
    reg_at: datetime | None = None,
):
    return {
        "document_id": doc_id,
        "document_date": d,
        "registered_at": reg_at or datetime.min,
        "invoice_item_line_id": line_id,
        "movement": movement,
        "quantity": Decimal(qty),
        "cost_price": Decimal(cost) if cost is not None else None,
    }


def test_wma_unit_cost_at_target_after_two_purchases() -> None:
    movements = [
        _mv_wma(1, 1, "2026-01-01", "in", "100", "10"),
        _mv_wma(2, 2, "2026-01-02", "in", "50", "20"),
        _mv_wma(3, 3, "2026-01-03", "out", "60"),
    ]
    unit = _unit_wma_cost_at_target_outbound_line(
        movements,
        Decimal("60"),
        3,
        3,
        fifo_shortage_mode="perpetual_mixed",
    )
    assert unit == Decimal("40") / Decimal("3")


def test_wma_after_partial_sale_and_new_purchase() -> None:
    movements = [
        _mv_wma(1, 1, "2026-01-01", "in", "100", "10"),
        _mv_wma(2, 2, "2026-01-02", "out", "80"),
        _mv_wma(3, 3, "2026-01-03", "in", "50", "20"),
        _mv_wma(4, 4, "2026-01-04", "out", "10"),
    ]
    unit = _unit_wma_cost_at_target_outbound_line(
        movements,
        Decimal("10"),
        4,
        4,
        fifo_shortage_mode="perpetual_mixed",
    )
    assert unit == Decimal("1200") / Decimal("70")


def test_wma_shortage_uses_last_wac_perpetual() -> None:
    movements = [
        _mv_wma(1, 1, "2026-01-01", "in", "100", "10"),
        _mv_wma(2, 2, "2026-01-02", "out", "120"),
    ]
    unit = _unit_wma_cost_at_target_outbound_line(
        movements,
        Decimal("120"),
        2,
        2,
        fifo_shortage_mode="perpetual_mixed",
    )
    assert unit == Decimal("10")


def test_wma_shortage_uses_average_purchase_when_configured() -> None:
    movements = [
        _mv_wma(1, 1, "2026-01-01", "in", "100", "10"),
        _mv_wma(2, 2, "2026-01-02", "out", "120"),
    ]
    unit = _unit_wma_cost_at_target_outbound_line(
        movements,
        Decimal("120"),
        2,
        2,
        fifo_shortage_mode="average_purchase_on_shortage",
        average_unit_for_shortage=Decimal("25"),
    )
    assert unit == (Decimal("1000") + Decimal("20") * Decimal("25")) / Decimal("120")


def _mv_jbfn(
    doc_id: int,
    line_id: int,
    d: str,
    movement: str,
    qty: str,
    cost: str | None = None,
    reg_at: datetime | None = None,
):
    return {
        "document_id": doc_id,
        "document_date": d,
        "registered_at": reg_at or datetime.min,
        "invoice_item_line_id": line_id,
        "movement": movement,
        "quantity": Decimal(qty),
        "cost_price": Decimal(cost) if cost is not None else None,
    }


def test_fifo_jbfn_sale_before_purchase_borrows_future_in() -> None:
    """خروج پیش از ورود: هزینه از خرید بعدی در همان زنجیره."""
    movements = [
        _mv_jbfn(1, 101, "2026-01-02", "out", "10"),
        _mv_jbfn(2, 201, "2026-01-05", "in", "10", "100"),
    ]
    unit = _unit_cost_fifo_jbfn_at_target_outbound_line(
        movements,
        Decimal("10"),
        1,
        101,
        fifo_shortage_mode="perpetual_mixed",
    )
    assert unit == Decimal("100")


def test_fifo_jbfn_two_sales_then_one_purchase() -> None:
    movements = [
        _mv_jbfn(1, 1, "2026-01-01", "out", "5"),
        _mv_jbfn(2, 2, "2026-01-02", "out", "7"),
        _mv_jbfn(3, 3, "2026-01-03", "in", "15", "40"),
    ]
    u1 = _unit_cost_fifo_jbfn_at_target_outbound_line(
        movements, Decimal("5"), 1, 1, fifo_shortage_mode="perpetual_mixed"
    )
    u2 = _unit_cost_fifo_jbfn_at_target_outbound_line(
        movements, Decimal("7"), 2, 2, fifo_shortage_mode="perpetual_mixed"
    )
    assert u1 == Decimal("40")
    assert u2 == Decimal("40")


def test_fifo_jbfn_end_chain_shortage_perpetual_zero_without_layer() -> None:
    """بدون هیچ ورودی در دنباله؛ کسری مانند FIFO دائمی بدون لایه → صفر برای باقیمانده."""
    movements = [
        _mv_jbfn(1, 1, "2026-01-01", "out", "10"),
    ]
    unit = _unit_cost_fifo_jbfn_at_target_outbound_line(
        movements,
        Decimal("10"),
        1,
        1,
        fifo_shortage_mode="perpetual_mixed",
    )
    assert unit == Decimal("0")


def test_fifo_jbfn_end_chain_shortage_uses_average_when_configured() -> None:
    movements = [
        _mv_jbfn(1, 1, "2026-01-01", "out", "10"),
    ]
    unit = _unit_cost_fifo_jbfn_at_target_outbound_line(
        movements,
        Decimal("10"),
        1,
        1,
        fifo_shortage_mode="average_purchase_on_shortage",
        average_unit_for_shortage=Decimal("25"),
    )
    assert unit == Decimal("25")


def test_profit_setting_normalizers() -> None:
    assert _normalize_invoice_profit_method("MANUAL") == "manual"
    assert _normalize_invoice_profit_method("weird") == "automatic"

    assert _normalize_invoice_profit_basis("FIFO") == "fifo"
    assert _normalize_invoice_profit_basis("fifo_jbfn") == "fifo_jbfn"
    assert _normalize_invoice_profit_basis("wma") == "moving_weighted_average"
    assert _normalize_invoice_profit_basis("unknown") == "purchase_price"

    assert _normalize_invoice_profit_fifo_shortage_mode(None) == "perpetual_mixed"
    assert _normalize_invoice_profit_fifo_shortage_mode("AVERAGE_purchase_on_shortage") == (
        "average_purchase_on_shortage"
    )

    assert _normalize_invoice_profit_overhead_type("CUSTOM_PERCENT") == "custom_percent"
    assert _normalize_invoice_profit_overhead_type("bad") == "none"

    assert _normalize_invoice_profit_type("BOTH") == "both"
    assert _normalize_invoice_profit_type("none") == "gross"


def test_invoice_line_net_before_global_discount_mock() -> None:
    ln = MagicMock()
    ln.quantity = 2
    ln.extra_info = {"unit_price": 50, "line_discount": 10}
    assert _invoice_line_net_before_global_discount(ln) == Decimal("90")


def test_allocate_global_discount_proportional_sales() -> None:
    ln1 = MagicMock(id=1, quantity=2, extra_info={"unit_price": 100, "line_discount": 0})
    ln2 = MagicMock(id=2, quantity=2, extra_info={"unit_price": 50, "line_discount": 0})
    m = _allocate_global_discount_to_lines([ln1, ln2], Decimal("30"), is_sales_return=False)
    assert sum(m.values()) == Decimal("30")
    assert m[1] == Decimal("20")
    assert m[2] == Decimal("10")


def test_allocate_global_discount_equal_when_no_positive_weight() -> None:
    ln1 = MagicMock(id=1, quantity=1, extra_info={"unit_price": 0, "line_discount": 0})
    ln2 = MagicMock(id=2, quantity=1, extra_info={"unit_price": 0, "line_discount": 0})
    m = _allocate_global_discount_to_lines([ln1, ln2], Decimal("10"), is_sales_return=False)
    assert sum(m.values()) == Decimal("10")


def test_document_adjustments_net_for_profit() -> None:
    doc = MagicMock()
    doc.extra_info = {"totals": {"adjustments_net": -15}}
    assert _document_adjustments_net_for_profit(doc) == Decimal("-15")


def test_document_global_discount_amount_prefers_extra_amount() -> None:
    doc = MagicMock()
    doc.extra_info = {"global_discount": {"amount": 42}, "totals": {"discount": 99}}
    ln = MagicMock(extra_info={"line_discount": 0})
    assert _document_global_discount_amount_for_profit(doc, [ln]) == Decimal("42")


def test_document_global_discount_amount_from_totals_minus_lines() -> None:
    doc = MagicMock()
    doc.extra_info = {"totals": {"discount": 130}}
    ln1 = MagicMock(extra_info={"line_discount": 30})
    ln2 = MagicMock(extra_info={"line_discount": 0})
    assert _document_global_discount_amount_for_profit(doc, [ln1, ln2]) == Decimal("100")


def _carton_product():
    return SimpleNamespace(
        main_unit="کارتن",
        secondary_unit="عدد",
        unit_conversion_factor=Decimal("20"),
    )


def test_purchase_line_cost_converts_document_currency_and_secondary_unit() -> None:
    """۲۰ عدد با فی ۱۰ دلار (هر عدد) و نرخ ۱۵۰٬۰۰۰ → بهای هر کارتن ۳۰٬۰۰۰٬۰۰۰ پایه."""
    product = _carton_product()
    unit = inventory_line_unit_cost_main_base(
        product,
        {"unit": "عدد", "unit_price": "10"},
        Decimal("20"),
        document_type="invoice_purchase",
        fx_rate=Decimal("150000"),
        movement="in",
    )
    assert unit == Decimal("30000000")
    sale_line = SimpleNamespace(extra_info={"unit": "عدد"})
    line_unit_cost = _main_cost_to_line_unit(unit, product, sale_line)
    assert line_unit_cost == Decimal("1500000")
    assert Decimal("20") * line_unit_cost == Decimal("30000000")


def test_purchase_carton_in_usd_converts_to_base_main_unit() -> None:
    product = _carton_product()
    unit = inventory_line_unit_cost_main_base(
        product,
        {"unit": "کارتن", "unit_price": "10"},
        Decimal("1"),
        document_type="invoice_purchase",
        fx_rate=Decimal("150000"),
        movement="in",
    )
    assert unit == Decimal("1500000")
    sale_line = SimpleNamespace(extra_info={"unit": "عدد"})
    assert _main_cost_to_line_unit(unit, product, sale_line) == Decimal("75000")
    assert Decimal("20") * _main_cost_to_line_unit(unit, product, sale_line) == Decimal("1500000")


def test_sales_return_does_not_use_selling_price_as_inventory_cost() -> None:
    product = _carton_product()
    assert inventory_line_unit_cost_main_base(
        product,
        {"unit": "کارتن", "unit_price": "2000000"},
        Decimal("1"),
        document_type="invoice_sales_return",
        fx_rate=Decimal("1"),
        movement="in",
    ) is None
    assert inventory_line_unit_cost_main_base(
        product,
        {"unit": "کارتن", "unit_price": "2000000"},
        Decimal("1"),
        document_type="invoice_sales",
        fx_rate=Decimal("1"),
        movement="out",
    ) is None


def test_explicit_cost_price_on_purchase_is_converted_by_fx() -> None:
    product = _carton_product()
    unit = inventory_line_unit_cost_main_base(
        product,
        {"unit": "کارتن", "cost_price": "10"},
        Decimal("1"),
        document_type="invoice_purchase",
        fx_rate=Decimal("150000"),
        movement="in",
    )
    assert unit == Decimal("1500000")


def test_sales_return_layer_restores_prior_sale_fifo_cost() -> None:
    movements = [
        {
            "document_id": 1,
            "document_date": "2026-01-01",
            "registered_at": datetime(2026, 1, 1),
            "invoice_item_line_id": 1,
            "document_type": "invoice_purchase",
            "movement": "in",
            "quantity": Decimal("10"),
            "cost_price": Decimal("100"),
        },
        {
            "document_id": 2,
            "document_date": "2026-01-02",
            "registered_at": datetime(2026, 1, 2),
            "invoice_item_line_id": 2,
            "document_type": "invoice_sales",
            "movement": "out",
            "quantity": Decimal("4"),
            "cost_price": None,
        },
        {
            "document_id": 3,
            "document_date": "2026-01-03",
            "registered_at": datetime(2026, 1, 3),
            "invoice_item_line_id": 3,
            "document_type": "invoice_sales_return",
            "movement": "in",
            "quantity": Decimal("2"),
            "cost_price": None,
        },
        {
            "document_id": 4,
            "document_date": "2026-01-04",
            "registered_at": datetime(2026, 1, 4),
            "invoice_item_line_id": 4,
            "document_type": "invoice_sales",
            "movement": "out",
            "quantity": Decimal("8"),
            "cost_price": None,
        },
    ]
    stamp_sales_return_in_layer_costs(movements, reverse=False)
    assert movements[2]["cost_price"] == Decimal("100")
    unit = _unit_cost_at_target_outbound_line(
        movements, Decimal("8"), 4, 4, reverse=False
    )
    assert unit == Decimal("100")


def test_fifo_after_fx_purchase_and_piece_sale() -> None:
    """لایه خرید تسعیرشده به ارز پایه، برای خروج بعدی همان بها را می‌دهد."""
    movements = [
        _movement(1, "2026-01-01", "in", "1", "1500000"),
    ]
    layers = _build_cost_layers_from_movements(movements, reverse=False)
    assert _consume_cost_layers_for_quantity(layers, Decimal("1")) == Decimal("1500000")


def test_warehouse_inbound_layer_uses_opening_cost_price() -> None:
    assert warehouse_inbound_layer_unit_cost_raw({"cost_price": 1320000.0}) == 1320000.0
    assert warehouse_inbound_layer_unit_cost_raw({"unit_cost": 218750.0, "cost_price": 1}) == 218750.0
    assert warehouse_inbound_layer_unit_cost_raw({}) == 0
