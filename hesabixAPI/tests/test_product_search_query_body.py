"""جستجوی کالا نباید با take بالای سقف، فیلتر دسته را دور بریزد."""

from adapters.api.v1.schemas import coerce_product_search_body


def test_take_above_cap_keeps_category_filter() -> None:
    query = coerce_product_search_body(
        {
            "take": 1000,
            "skip": 0,
            "filters": [
                {"property": "category_id", "operator": "in", "value": ["41", "42"]},
            ],
            "category_ids": [41, 42],
        }
    )
    assert query.take == 100
    assert query.skip == 0
    assert query.category_ids == [41, 42]
    assert query.filters is not None
    assert len(query.filters) == 1
    assert query.filters[0].property == "category_id"
    assert query.filters[0].operator == "in"
    assert query.filters[0].value == ["41", "42"]


def test_take_and_skip_are_clamped() -> None:
    query = coerce_product_search_body({"take": 0, "skip": -5, "categoryIds": [7]})
    assert query.take == 1
    assert query.skip == 0
    assert query.category_ids == [7]


def test_missing_take_uses_schema_default() -> None:
    query = coerce_product_search_body({"search": "کابل"})
    assert query.take == 10
    assert query.search == "کابل"
