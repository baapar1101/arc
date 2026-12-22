"""Product gallery destinations stay compatible with the single product photo."""

from types import SimpleNamespace

from app.services.product_media_service import (
    catalog_cover_enabled,
    catalog_gallery_ids_for_public,
    effective_product_media,
    legacy_fields_from_media,
    media_file_ids_for_channel,
    normalize_product_media,
)


def test_normalize_product_media_dedupes_and_marks_first_primary():
    media = normalize_product_media(
        [
            {"file_id": "a", "channels": ["basalam", "nope"]},
            {"file_id": "a", "channels": ["catalog"]},
            {"file_id": "b", "is_primary": True, "channels": ["woocommerce"]},
        ]
    )
    assert media is not None
    assert [item["file_id"] for item in media] == ["a", "b"]
    assert media[0]["channels"] == ["basalam"]
    assert media[0]["is_primary"] is False
    assert media[1]["is_primary"] is True


def test_legacy_single_photo_enables_all_channels():
    product = SimpleNamespace(image_file_id="main", catalog_gallery_file_ids=["extra"], product_media=None)
    media = effective_product_media(product)
    assert media[0] == {"file_id": "main", "is_primary": True, "channels": ["catalog", "woocommerce", "basalam"]}
    assert media[1]["file_id"] == "extra"
    assert media[1]["channels"] == ["catalog"]
    assert media_file_ids_for_channel(product, "woocommerce") == ["main"]
    assert catalog_gallery_ids_for_public(product) == ["extra"]
    assert catalog_cover_enabled(product) is True


def test_channel_filter_keeps_primary_first():
    product = SimpleNamespace(
        image_file_id="b",
        catalog_gallery_file_ids=[],
        product_media=[
            {"file_id": "a", "channels": ["woocommerce", "basalam"]},
            {"file_id": "b", "is_primary": True, "channels": ["woocommerce"]},
        ],
    )
    assert media_file_ids_for_channel(product, "woocommerce") == ["b", "a"]
    assert media_file_ids_for_channel(product, "catalog") == []
    assert catalog_cover_enabled(product) is False
    synced = legacy_fields_from_media(effective_product_media(product))
    assert synced["image_file_id"] == "b"
    assert synced["catalog_gallery_file_ids"] is None
