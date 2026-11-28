import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db.models.product import Product
from adapters.db.models.product_general_barcode_alias import ProductGeneralBarcodeAlias
from adapters.db.models.product_variant import ProductVariant
from app.services.quick_sales_service import lookup_quick_sale_variant_token


@pytest.fixture
def catalog():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        for model in (Product, ProductGeneralBarcodeAlias, ProductVariant):
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine) as db:
        for pid, business_id, code, mode in (
            (1, 7, "SHIRT", "inventory"),
            (2, 7, "MUG", "none"),
            (3, 8, "SHIRT", "inventory"),
            (4, 7, "DRAFT", "none"),
        ):
            db.add(
                Product(
                    id=pid,
                    business_id=business_id,
                    name=code,
                    code=code,
                    main_unit="each",
                    variant_mode=mode,
                )
            )
        for vid, pid, bid, code, barcode, title, active in (
            (11, 1, 7, "BLUE", "111000", "آبی", True),
            (12, 1, 7, "RED", "BLUE", "قرمز", True),
            (13, 1, 7, "INACTIVE", "222000", "خاکستری", False),
            (14, 3, 8, "BLUE", "333000", "آبی", True),
            (15, 4, 7, "DRAFT-VARIANT", "444000", "سبز", True),
        ):
            db.add(
                ProductVariant(
                    id=vid,
                    product_id=pid,
                    business_id=bid,
                    code=code,
                    barcode=barcode,
                    display_title=title,
                    is_active=active,
                    combination_key=str(vid),
                )
            )
        db.add(ProductGeneralBarcodeAlias(business_id=7, product_id=2, token_normalized="blue"))
        db.commit()
        yield db
    engine.dispose()


def test_exact_barcode_resolves_active_variant_and_returns_display_title(catalog):
    assert lookup_quick_sale_variant_token(catalog, 7, " 111000 ") == [
        {"id": 1, "name": "SHIRT", "code": "SHIRT", "variant_id": 11, "variant_title": "آبی"}
    ]
    assert [row["variant_id"] for row in lookup_quick_sale_variant_token(catalog, 8, "blue")] == [
        14
    ]


def test_code_and_barcode_collision_keeps_both_variants_and_alias_candidate(catalog):
    matches = lookup_quick_sale_variant_token(catalog, 7, " blue ")
    assert [(row["id"], row.get("variant_id")) for row in matches] == [(1, 11), (1, 12), (2, None)]


@pytest.mark.parametrize(
    "token", ["", "BLU", "INACTIVE", "222000", "DRAFT-VARIANT", "SHIRT", "MUG"]
)
def test_inexact_or_unsellable_variant_leaves_existing_lookup_in_control(catalog, token):
    assert lookup_quick_sale_variant_token(catalog, 7, token) == []
