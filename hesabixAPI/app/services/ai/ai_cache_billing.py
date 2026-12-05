"""Bill cached prompt tokens at provider rates, not full input price.

OpenAI counts cached tokens inside ``input_tokens`` (~10% of input).
Anthropic reports uncached ``input_tokens`` plus separate cache read/create.
Cache create uses the 5-minute write rate (25%) matching our default TTL.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional, Tuple

CACHE_READ_RATIO = Decimal("0.10")
CACHE_CREATION_RATIO = Decimal("0.25")


def _as_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def cache_tokens_from_usage(usage: Optional[Dict[str, Any]]) -> Tuple[int, int]:
    if not isinstance(usage, dict):
        return 0, 0
    read = _as_int(usage.get("cache_read_input_tokens") or usage.get("cached_tokens"))
    created = _as_int(usage.get("cache_creation_input_tokens"))
    return read, created


def cached_included_in_input(provider_type: Optional[str]) -> bool:
    return (provider_type or "").strip().lower() == "openai"


def _scale(tokens: int, ratio: Decimal) -> int:
    if tokens <= 0 or ratio <= 0:
        return 0
    return int((Decimal(tokens) * ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def billed_input_tokens(
    input_tokens: int,
    *,
    cache_read_tokens: int = 0,
    cache_creation_tokens: int = 0,
    cached_included_in_input: bool = False,
) -> int:
    raw = max(0, int(input_tokens or 0))
    read = max(0, int(cache_read_tokens or 0))
    created = max(0, int(cache_creation_tokens or 0))
    if cached_included_in_input:
        read = min(read, raw)
        uncached = raw - read
        return uncached + _scale(read, CACHE_READ_RATIO) + _scale(created, CACHE_CREATION_RATIO)
    return raw + _scale(read, CACHE_READ_RATIO) + _scale(created, CACHE_CREATION_RATIO)
