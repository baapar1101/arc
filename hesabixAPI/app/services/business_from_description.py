"""ساخت کسب‌وکار از توضیح زبان طبیعی (بدون کسب‌وکار فعلی)."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from adapters.api.v1.schemas import BusinessCreateRequest, BusinessField, BusinessType, FiscalYearCreate
from adapters.db.models.currency import Currency
from app.core.responses import ApiError
from app.services.business_service import create_business

_TYPE_KEYWORDS = (
    ("فروشگاه", BusinessType.STORE),
    ("مغازه", BusinessType.SHOP),
    ("شرکت", BusinessType.COMPANY),
    ("موسسه", BusinessType.INSTITUTE),
    ("مؤسسه", BusinessType.INSTITUTE),
    ("باشگاه", BusinessType.CLUB),
    ("اتحادیه", BusinessType.UNION),
    ("شخصی", BusinessType.INDIVIDUAL),
    ("store", BusinessType.STORE),
    ("shop", BusinessType.SHOP),
    ("company", BusinessType.COMPANY),
)

_FIELD_KEYWORDS = (
    ("تولیدی", BusinessField.MANUFACTURING),
    ("تولید", BusinessField.MANUFACTURING),
    ("خدماتی", BusinessField.SERVICE),
    ("خدمات", BusinessField.SERVICE),
    ("بازرگانی", BusinessField.COMMERCIAL),
    ("تجاری", BusinessField.COMMERCIAL),
    ("پوشاک", BusinessField.COMMERCIAL),
    ("خرده", BusinessField.COMMERCIAL),
    ("manufactur", BusinessField.MANUFACTURING),
    ("service", BusinessField.SERVICE),
    ("commercial", BusinessField.COMMERCIAL),
)

_NAME_PATTERNS = (
    re.compile(r"اسم(?:ش|‌اش)?\s+(?:هست\s+)?[«\"']?([^«»\"'\n،,]+)[»\"']?", re.I),
    re.compile(r"به\s+نام\s+[«\"']?([^«»\"'\n،,]+)[»\"']?", re.I),
    re.compile(r"named\s+[\"']?([^\"'\n,]+)[\"']?", re.I),
    re.compile(r"[«\"']([^«»\"']{2,80})[»\"']"),
)


class BusinessFromDescriptionRequest(BaseModel):
    description: str = Field(..., min_length=2, max_length=2000)


def _pick_keyword(text: str, table: tuple[tuple[str, Any], ...], default: Any) -> Any:
    lowered = text.lower()
    for keyword, value in table:
        if keyword.lower() in lowered:
            return value
    return default


def _extract_name(text: str) -> str:
    for pattern in _NAME_PATTERNS:
        match = pattern.search(text)
        if match:
            name = match.group(1).strip(" .-،,")
            if 2 <= len(name) <= 255:
                return name
    leftover = text
    for keyword, _ in _TYPE_KEYWORDS + _FIELD_KEYWORDS:
        leftover = re.sub(re.escape(keyword), " ", leftover, flags=re.I)
    leftover = re.sub(r"\b(در|یه|یک|این|اون|راه‌اندازی|راه اندازی|کسب‌وکار|کسب و کار)\b", " ", leftover)
    leftover = re.sub(r"\s+", " ", leftover).strip(" .-،,")
    if 2 <= len(leftover) <= 255:
        return leftover
    return text.strip()[:80]


def extract_business_profile(description: str) -> dict[str, Any]:
    text = (description or "").strip()
    if len(text) < 2:
        raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", http_status=400)
    name = _extract_name(text)
    return {
        "name": name[:255],
        "business_type": _pick_keyword(text, _TYPE_KEYWORDS, BusinessType.STORE),
        "business_field": _pick_keyword(text, _FIELD_KEYWORDS, BusinessField.COMMERCIAL),
        "city": _extract_city(text),
    }


def _extract_city(text: str) -> Optional[str]:
    cities = (
        "تهران",
        "کرج",
        "اصفهان",
        "مشهد",
        "شیراز",
        "تبریز",
        "اهواز",
        "قم",
        "رشت",
        "کرمان",
        "یزد",
        "ارومیه",
        "همدان",
        "کرمانشاه",
    )
    for city in cities:
        if city in text:
            return city
    match = re.search(r"در\s+([آا-ی]{2,20})", text)
    if match:
        return match.group(1)
    return None


def _default_fiscal_year() -> FiscalYearCreate:
    import jdatetime

    today = jdatetime.date.today()
    start = jdatetime.date(today.year, 1, 1).togregorian()
    try:
        end = jdatetime.date(today.year, 12, 30).togregorian()
    except ValueError:
        end = jdatetime.date(today.year, 12, 29).togregorian()
    return FiscalYearCreate(
        title=f"سال مالی {today.year}",
        start_date=date(start.year, start.month, start.day),
        end_date=date(end.year, end.month, end.day),
        is_last=True,
    )


def _default_currency_id(db: Session) -> int:
    row = (
        db.query(Currency)
        .filter(Currency.code.in_(("IRR", "IRT", "RIAL")))
        .order_by(Currency.id.asc())
        .first()
    )
    if row is None:
        row = db.query(Currency).order_by(Currency.id.asc()).first()
    if row is None:
        raise ApiError("CURRENCY_NOT_FOUND", "CURRENCY_NOT_FOUND", http_status=400)
    return int(row.id)


def _try_llm_profile(description: str) -> Optional[dict[str, Any]]:
    try:
        from app.services.ai.ai_onboarding_extract import extract_business_json
    except Exception:
        return None
    try:
        raw = extract_business_json(description)
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()
    if len(name) < 2:
        return None
    profile = extract_business_profile(description)
    profile["name"] = name[:255]
    type_text = f"{raw.get('business_type') or ''} {description}"
    field_text = f"{raw.get('business_field') or ''} {description}"
    profile["business_type"] = _pick_keyword(type_text, _TYPE_KEYWORDS, profile["business_type"])
    profile["business_field"] = _pick_keyword(field_text, _FIELD_KEYWORDS, profile["business_field"])
    city = str(raw.get("city") or "").strip()
    if city:
        profile["city"] = city[:100]
    return profile


def create_business_from_description(db: Session, description: str, owner_id: int) -> dict[str, Any]:
    profile = _try_llm_profile(description) or extract_business_profile(description)
    payload = BusinessCreateRequest(
        name=profile["name"],
        business_type=profile["business_type"],
        business_field=profile["business_field"],
        city=profile.get("city"),
        country="ایران" if profile.get("city") else None,
        default_currency_id=_default_currency_id(db),
        fiscal_years=[_default_fiscal_year()],
    )
    created = create_business(db, payload, owner_id)
    if isinstance(created, dict):
        created["extracted"] = {
            "name": profile["name"],
            "business_type": profile["business_type"].value if hasattr(profile["business_type"], "value") else profile["business_type"],
            "business_field": profile["business_field"].value if hasattr(profile["business_field"], "value") else profile["business_field"],
            "city": profile.get("city"),
        }
    return created
