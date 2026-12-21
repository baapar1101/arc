from adapters.api.v1.schemas import BusinessField, BusinessType
from app.services.business_from_description import extract_business_profile


def test_extracts_store_clothing_in_tehran():
    profile = extract_business_profile("فروشگاه پوشاک گل‌پوش در تهران")
    assert profile["business_type"] == BusinessType.STORE
    assert profile["business_field"] == BusinessField.COMMERCIAL
    assert profile["city"] == "تهران"
    assert "گل‌پوش" in profile["name"] or "پوشاک" in profile["name"]


def test_extracts_named_company():
    profile = extract_business_profile("شرکت تولیدی قطعات، اسمش پارس‌صنعت")
    assert profile["business_type"] == BusinessType.COMPANY
    assert profile["business_field"] == BusinessField.MANUFACTURING
    assert "پارس‌صنعت" in profile["name"]
