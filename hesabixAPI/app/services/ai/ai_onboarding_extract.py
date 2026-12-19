"""استخراج اختیاری JSON کسب‌وکار با مدل سیستم؛ در صورت خطا نادیده گرفته می‌شود."""

from __future__ import annotations

import json
import re
from typing import Any, Optional


_PROMPT = """از توضیح کاربر یک کسب‌وکار حسابداری بساز.
فقط JSON برگردان با کلیدهای name, business_type, business_field, city.
business_type یکی از: شرکت، مغازه، فروشگاه، اتحادیه، باشگاه، موسسه، شخصی.
business_field یکی از: تولیدی، بازرگانی، خدماتی، سایر.
توضیح:
{description}
"""


def extract_business_json(description: str) -> Optional[dict[str, Any]]:
    text = (description or "").strip()
    if len(text) < 8:
        return None
    raw = _complete(_PROMPT.format(description=text[:1500]))
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    data = json.loads(match.group(0))
    return data if isinstance(data, dict) else None


def _complete(prompt: str) -> Optional[str]:
    try:
        from app.core.config import settings
    except Exception:
        settings = None
    api_key = ""
    base = ""
    model = "gpt-4o-mini"
    if settings is not None:
        api_key = str(getattr(settings, "OPENAI_API_KEY", "") or getattr(settings, "openai_api_key", "") or "")
        base = str(getattr(settings, "OPENAI_BASE_URL", "") or getattr(settings, "openai_base_url", "") or "")
        model = str(getattr(settings, "OPENAI_MODEL", "") or getattr(settings, "openai_model", "") or model)
    if not api_key:
        return None
    try:
        from openai import OpenAI
    except Exception:
        return None
    kwargs: dict[str, Any] = {"api_key": api_key}
    if base:
        kwargs["base_url"] = base
    client = OpenAI(**kwargs)
    response = client.chat.completions.create(
        model=model or "gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=200,
        timeout=12,
    )
    choice = (response.choices or [None])[0]
    if choice is None or choice.message is None:
        return None
    return (choice.message.content or "").strip()
