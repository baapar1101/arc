from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from adapters.api.v1 import product_instances, quick_sales
from adapters.db.models.product import Product
from adapters.db.models.product_general_barcode_alias import ProductGeneralBarcodeAlias
from adapters.db.models.product_instance import ProductInstance
from adapters.db.models.product_variant import ProductVariant
from adapters.db.session import get_db
from app.core.auth_dependency import get_current_user
from app.services.quick_sales_service import lookup_quick_sale_variant_token


@pytest.fixture
def catalog():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    with engine.begin() as connection:
        for model in (Product, ProductGeneralBarcodeAlias, ProductVariant, ProductInstance):
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine) as db:
        for pid, business_id, code, mode in (
            (1, 7, "SHIRT", "inventory"),
            (2, 7, "MUG", "none"),
            (3, 8, "SHIRT", "inventory"),
            (4, 7, "DRAFT", "none"),
            (16, 7, "30016", "inventory"),
            (52, 7, "520097", "none"),
            (53, 7, "530016", "none"),
            (63, 7, "630016", "none"),
            (66, 7, "LEGACY", "none"),
        ):
            db.add(
                Product(
                    id=pid,
                    business_id=business_id,
                    name=code,
                    code=code,
                    main_unit="each",
                    variant_mode=mode,
                    general_barcodes="780001، OVERLAP" if pid == 66 else None,
                )
            )
        for vid, pid, bid, code, barcode, title, active in (
            (11, 1, 7, "BLUE", "111000", "آبی", True),
            (12, 1, 7, "RED", "BLUE", "قرمز", True),
            (13, 1, 7, "INACTIVE", "222000", "خاکستری", False),
            (14, 3, 8, "BLUE", "333000", "آبی", True),
            (15, 4, 7, "DRAFT-VARIANT", "444000", "سبز", True),
            (16, 16, 7, "OVERLAP", "900016", "آبی", True),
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


@pytest.mark.parametrize("code,product_id", [("30016", 16), ("520097", 52), ("780001", 66)])
def test_enter_lookup_returns_exact_parent_without_partial_matches(catalog, code, product_id):
    matches = lookup_quick_sale_variant_token(catalog, 7, code, include_products=True)
    assert [(row["id"], row.get("variant_id")) for row in matches] == [(product_id, None)]
    assert lookup_quick_sale_variant_token(catalog, 7, code) == []


def test_enter_lookup_preserves_exact_overlap_with_unindexed_general_barcode(catalog):
    matches = lookup_quick_sale_variant_token(catalog, 7, "OVERLAP", include_products=True)
    assert [(row["id"], row.get("variant_id")) for row in matches] == [(16, 16), (66, None)]


def test_enter_route_returns_exact_product_and_competing_serial(catalog, monkeypatch):
    # This tests lookup behavior for a licensed tenant. Licensing denials have
    # separate HTTP coverage in test_quick_sales_marketplace.py.
    monkeypatch.setattr(
        'app.core.quick_sales_plugin_dependency.is_plugin_active',
        lambda db, business_id, code: business_id == 7,
    )
    entry_date = date(2026, 11, 28)
    catalog.add(
        ProductInstance(
            id=80, business_id=7, product_id=52, serial_number="30016", entry_date=entry_date
        )
    )
    catalog.commit()
    monkeypatch.setattr(product_instances, "business_today", lambda *_: entry_date)
    auth = SimpleNamespace(
        get_user_id=lambda: 1,
        can_access_business=lambda bid: bid == 7,
        is_superadmin=lambda: True,
        has_business_permission=lambda section, action: (section, action) == ("inventory", "read"),
    )
    app = FastAPI()
    app.include_router(quick_sales.router)
    app.dependency_overrides[get_db] = lambda: catalog
    app.dependency_overrides[get_current_user] = lambda: auth
    with TestClient(app) as client:
        endpoint = "/businesses/7/quick-sales/variant-lookup"
        assert client.get(endpoint, params={"token": "30016"}).json()["data"] == []
        response = client.get(endpoint, params={"token": "30016", "include_products": True})
        assert response.status_code == 200
        assert [(row["id"], row.get("instance_id")) for row in response.json()["data"]] == [
            (16, None),
            (52, 80),
        ]
