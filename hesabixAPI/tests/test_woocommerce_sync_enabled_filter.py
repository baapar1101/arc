from app.services.woocommerce_stock_push_hook import (
    filter_product_ids_for_woocommerce_sync,
    woocommerce_sync_enabled_value,
)


def test_woocommerce_sync_enabled_value_treats_falsey_as_off():
    assert woocommerce_sync_enabled_value(False) is False
    assert woocommerce_sync_enabled_value(0) is False
    assert woocommerce_sync_enabled_value("0") is False
    assert woocommerce_sync_enabled_value(True) is True
    assert woocommerce_sync_enabled_value(1) is True
    assert woocommerce_sync_enabled_value(None) is True


def test_filter_product_ids_skips_disabled_and_keeps_legacy_none():
    assert filter_product_ids_for_woocommerce_sync(
        [
            (1, True),
            (2, False),
            (3, 0),
            (4, None),
            (5, 1),
            (0, True),
            ("6", "0"),
        ]
    ) == [1, 4, 5]
