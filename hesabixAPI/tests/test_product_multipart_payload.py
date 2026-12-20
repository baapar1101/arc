"""Multipart product save must keep text fields as text when a photo is attached."""

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from adapters.api.v1.helpers import product_request_helper
from adapters.api.v1.helpers.product_request_helper import (
    _parse_form_data,
    process_product_request,
)
from adapters.api.v1.schema_models.product import ProductCreateRequest, ProductUpdateRequest


def test_numeric_text_fields_stay_strings_in_multipart_form():
    parsed = _parse_form_data({
        "name": "123",
        "code": "1001",
        "general_barcodes": "6260123456789",
        "tax_code": "1234567890",
        "description": "100",
        "catalog_brand": "42",
        "catalog_model": "true",
    })
    assert parsed == {
        "name": "123",
        "code": "1001",
        "general_barcodes": "6260123456789",
        "tax_code": "1234567890",
        "description": "100",
        "catalog_brand": "42",
        "catalog_model": "true",
    }
    ProductCreateRequest(**parsed)
    ProductUpdateRequest(**parsed)


def test_multipart_json_objects_and_lists_still_decode():
    parsed = _parse_form_data({
        "name": "کالا",
        "attribute_ids": "[1, 2]",
        "suppliers": '[{"name": "تأمین", "is_preferred": false, "sort_order": 0, "social_contacts": []}]',
        "opening_balance": '{"quantity": 1, "cost_price": 100, "clear": false}',
        "track_inventory": "true",
        "base_sales_price": "1500",
    })
    assert parsed["attribute_ids"] == [1, 2]
    assert parsed["suppliers"][0]["name"] == "تأمین"
    assert parsed["opening_balance"]["quantity"] == 1
    assert parsed["track_inventory"] is True
    assert parsed["base_sales_price"] == 1500
    payload = ProductCreateRequest(**parsed)
    assert payload.code is None
    assert payload.attribute_ids == [1, 2]
    assert payload.suppliers[0].name == "تأمین"
    assert payload.opening_balance.quantity == 1


def test_process_product_request_accepts_numeric_code_with_photo_fields(monkeypatch):
    async def fake_upload(**kwargs):
        return "uploaded-image-id"

    monkeypatch.setattr(product_request_helper, "_upload_product_image", fake_upload)

    class _Ctx:
        def get_user_id(self):
            return 1

    app = FastAPI()

    @app.put("/")
    async def echo_product(request: Request):
        payload, _, image_file_id = await process_product_request(
            request, 1, _Ctx(), None, is_update=True
        )
        data = payload.model_dump(mode="json", exclude_unset=True)
        data["uploaded_image_file_id"] = image_file_id
        return data

    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00"
        b"\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x00\x03\x00\x01"
        b"\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    with TestClient(app) as client:
        response = client.put(
            "/",
            data={
                "name": "کالای تست",
                "code": "1001",
                "general_barcodes": "6260123456789",
                "tax_code": "987654",
                "attribute_ids": "[]",
                "suppliers": "[]",
                "track_inventory": "false",
            },
            files={"file": ("photo.png", png, "image/png")},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["code"] == "1001"
        assert body["name"] == "کالای تست"
        assert body["general_barcodes"] == "6260123456789"
        assert body["tax_code"] == "987654"
        assert body["image_file_id"] == "uploaded-image-id"
        assert body["uploaded_image_file_id"] == "uploaded-image-id"
