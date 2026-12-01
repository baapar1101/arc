"""
نرمال‌سازی و اعتبارسنجی filters/search برای ابزارهای AI.
"""
from __future__ import annotations

from app.services.ai.ai_mcp_tool_util import mcp_fmt

from typing import Any, Dict, List, Optional

from app.core.calendar import CalendarType
from app.core.date_input import DateParseError
from app.services.ai.ai_date_resolver import normalize_query_dates
from app.services.ai.ai_query_filter_catalog import (
    STANDARD_OPERATORS,
    get_entity_query_spec,
    resolve_filter_property,
)

_MAX_FILTER_ITEMS = 12
_ALLOWED_OPS = frozenset(STANDARD_OPERATORS) | frozenset({"is_null", "is_not_null", "not_in"})


def normalize_filter_items(
    raw_filters: Any,
    *,
    entity: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """تبدیل filters ورودی AI به لیست dict استاندارد FilterItem."""
    if not raw_filters:
        return []
    if not isinstance(raw_filters, list):
        raise ValueError(mcp_fmt("AI_VF_bfbf12bbb6ad"))

    spec = get_entity_query_spec(entity) if entity else None
    allowed_props = (
        {f.property for f in spec.filterable_fields} if spec else None
    )

    out: List[Dict[str, Any]] = []
    for i, item in enumerate(raw_filters[:_MAX_FILTER_ITEMS]):
        if not isinstance(item, dict):
            raise ValueError(mcp_fmt("AI_VF_f5ee92077c7f", i=i))
        prop = str(item.get("property") or "").strip()
        op = str(item.get("operator") or "").strip().rstrip(",;").strip()
        if not prop or not op:
            raise ValueError(mcp_fmt("AI_VF_29edb3d3947b", i=i))
        if op not in _ALLOWED_OPS:
            raise ValueError(
                mcp_fmt(
                    "AI_VF_INVALID_FILTER_OP",
                    op=op,
                    allowed=", ".join(sorted(_ALLOWED_OPS)),
                )
            )
        try:
            prop = resolve_filter_property(entity, prop)
        except ValueError:
            raise
        if allowed_props is not None and prop not in allowed_props:
            allowed = ", ".join(sorted(allowed_props))
            raise ValueError(
                mcp_fmt(
                    "AI_VF_FILTER_NOT_ALLOWED",
                    prop=prop,
                    entity=entity,
                    allowed=allowed,
                )
            )
        out.append({"property": prop, "operator": op, "value": item.get("value")})
    return out


def merge_into_query_dict(
    filters: Dict[str, Any],
    *,
    entity: Optional[str] = None,
    calendar_type: CalendarType = "jalali",
) -> Dict[str, Any]:
    """
    غنی‌سازی dict فیلتر AI برای ارسال به سرویس‌های list:
    - forward filters[], search_fields, sort
    - نرمال‌سازی advanced filters
    - تبدیل تاریخ‌ها به ISO میلادی
    """
    q = dict(filters or {})
    if "filters" in q and q["filters"] is not None:
        q["filters"] = normalize_filter_items(q["filters"], entity=entity)

    if q.get("search") and not q.get("search_fields"):
        spec = get_entity_query_spec(entity) if entity else None
        if spec:
            q["search_fields"] = list(spec.search_fields_default)

    if q.get("sort") and isinstance(q["sort"], list):
        pass  # multi-sort — سرویس‌های پشتیبان
    try:
        q = normalize_query_dates(q, calendar_type=calendar_type, entity=entity)
    except (DateParseError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    return q


def entity_query_schema_for_ai(entity: str) -> Dict[str, Any]:
    """خروجی list_queryable_fields."""
    spec = get_entity_query_spec(entity)
    if not spec:
        raise ValueError(mcp_fmt("AI_VF_87d53c20f614", entity=entity))
    return {
        "entity": spec.entity,
        "label_fa": spec.label_fa,
        "search_fields_default": list(spec.search_fields_default),
        "flat_filters": list(spec.flat_filters),
        "operators": list(STANDARD_OPERATORS),
        "filterable_fields": [
            {
                "property": f.property,
                "label_fa": f.label_fa,
                "type": f.type,
                "operators": list(f.operators),
                "enum_values": list(f.enum_values) if f.enum_values else None,
                "notes": f.notes or None,
            }
            for f in spec.filterable_fields
        ],
        "example": {
            "search": "علی",
            "search_fields": list(spec.search_fields_default[:3]),
            "filters": [
                {"property": spec.filterable_fields[0].property, "operator": "*", "value": "نمونه"},
            ],
            "take": 20,
            "skip": 0,
        },
    }
