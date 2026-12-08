from types import SimpleNamespace

from app.services.invoice_inventory_policy import invoice_line_posts_to_inventory


def test_goods_default_do_not_post_inventory() -> None:
    product = SimpleNamespace(track_inventory=False, item_type="کالا")
    assert invoice_line_posts_to_inventory({}, product) is False


def test_tracked_goods_post_inventory() -> None:
    product = SimpleNamespace(track_inventory=True, item_type="کالا")
    assert invoice_line_posts_to_inventory({}, product) is True


def test_services_do_not_post_inventory_even_if_tracked() -> None:
    product = SimpleNamespace(track_inventory=True, item_type="خدمت")
    assert invoice_line_posts_to_inventory({}, product) is False
    assert invoice_line_posts_to_inventory({"item_type": "service"}, product) is False
