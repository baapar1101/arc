"""
جمع‌آوری usage چند نوبت LLM برای صورتحساب دقیق.

در حلقهٔ agent هر نوبت جداگانه به provider می‌زند؛ اگر فقط usage آخرین
پاسخ شارژ شود، توکن‌های نوبت‌های میانی روی حساب آروان می‌سوزد ولی از
سهمیه/کیف پول کسب‌وکار کم نمی‌شود.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

_USAGE_INT_KEYS = (
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "cached_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)


def empty_usage() -> Dict[str, int]:
    return {key: 0 for key in _USAGE_INT_KEYS}


def _as_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def normalize_usage(usage: Optional[Dict[str, Any]]) -> Optional[Dict[str, int]]:
    if not usage or not isinstance(usage, dict):
        return None
    normalized = empty_usage()
    for key in _USAGE_INT_KEYS:
        normalized[key] = _as_int(usage.get(key))
    if normalized["total_tokens"] <= 0:
        normalized["total_tokens"] = normalized["input_tokens"] + normalized["output_tokens"]
    if (
        normalized["input_tokens"] <= 0
        and normalized["output_tokens"] <= 0
        and normalized["total_tokens"] <= 0
    ):
        return None
    return normalized


def merge_usage(
    accumulated: Optional[Dict[str, Any]],
    addition: Optional[Dict[str, Any]],
) -> Dict[str, int]:
    """جمع دو usage؛ کلیدهای ناشناختهٔ عددی هم در صورت وجود جمع می‌شوند."""
    base = normalize_usage(accumulated) or empty_usage()
    extra = normalize_usage(addition)
    if not extra:
        return base
    merged = dict(base)
    for key in _USAGE_INT_KEYS:
        merged[key] = _as_int(base.get(key)) + _as_int(extra.get(key))
    if merged["total_tokens"] < merged["input_tokens"] + merged["output_tokens"]:
        merged["total_tokens"] = merged["input_tokens"] + merged["output_tokens"]
    return merged


def cache_read_tokens(usage: Optional[Dict[str, Any]]) -> int:
    if not usage:
        return 0
    return max(
        _as_int(usage.get("cache_read_input_tokens")),
        _as_int(usage.get("cached_tokens")),
    )


def prompt_tokens(usage: Optional[Dict[str, Any]], *, cache_included_in_input: bool) -> int:
    normalized = normalize_usage(usage) or empty_usage()
    inp = normalized["input_tokens"]
    cached = cache_read_tokens(normalized)
    if cache_included_in_input:
        return inp
    return inp + cached


def apply_loop_cache(
    round_usage: Optional[Dict[str, Any]],
    *,
    prev_prompt_tokens: int,
    cache_included_in_input: bool,
) -> Optional[Dict[str, int]]:
    """نوبت‌های بعدی حلقه را مثل cache حساب کن اگر provider خودش cache نداده باشد.

    پیشوند تکراری گفت‌وگو با نرخ cache خوانده می‌شود و فقط توکن‌های جدید
    با نرخ کامل ورودی حساب می‌شوند.
    """
    usage = normalize_usage(round_usage)
    if not usage:
        return None
    prev = max(0, int(prev_prompt_tokens or 0))
    if prev <= 0 or cache_read_tokens(usage) > 0:
        return usage

    inp = usage["input_tokens"]
    if inp <= 0:
        return usage

    if cache_included_in_input:
        overlap = min(inp, prev)
        usage["cached_tokens"] = overlap
        usage["cache_read_input_tokens"] = overlap
        return usage

    if inp >= prev:
        usage["input_tokens"] = inp - prev
        usage["cached_tokens"] = prev
        usage["cache_read_input_tokens"] = prev
        usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
        return usage

    usage["cached_tokens"] = prev
    usage["cache_read_input_tokens"] = prev
    return usage


class LoopUsageAccumulator:
    """جمع usage حلقهٔ agent با صورتحساب شبیه cache برای نوبت‌های تکراری."""

    def __init__(self, *, cache_included_in_input: bool = False):
        self.cache_included_in_input = bool(cache_included_in_input)
        self.usage = empty_usage()
        self.prev_prompt_tokens = 0
        self.rounds = 0

    def add(self, round_usage: Optional[Dict[str, Any]]) -> Dict[str, int]:
        prepared = apply_loop_cache(
            round_usage,
            prev_prompt_tokens=self.prev_prompt_tokens if self.rounds else 0,
            cache_included_in_input=self.cache_included_in_input,
        )
        if not prepared:
            return self.usage
        self.usage = merge_usage(self.usage, prepared)
        self.prev_prompt_tokens = prompt_tokens(
            prepared, cache_included_in_input=self.cache_included_in_input
        )
        self.rounds += 1
        return self.usage


def estimate_chat_tokens(user_text: str, *, minimum: int = 2000) -> int:
    """تخمین محافظه‌کارانه برای پیش‌چک؛ agent معمولاً چند نوبت می‌زند."""
    text_est = max(0, len(user_text or "") * 2)
    return max(minimum, text_est)


def plain_chat_title(raw: str, *, max_len: int = 80) -> str:
    """عنوان گفت‌وگو فقط متن ساده است؛ نشانهٔ مارک‌داون در نوار عنوان دیده می‌شود."""
    import re

    text = (raw or "").replace("\n", " ").strip().strip("\"'«»“”")
    text = re.sub(r"^#+\s*", "", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = text.replace("*", "")
    text = re.sub(r"\s+", " ", text).strip(" *_`")
    return text[:max_len]


def heuristic_chat_title(user_message: str, *, max_len: int = 60) -> Optional[str]:
    """عنوان بدون LLM؛ برای جلوگیری از مصرف provider وقتی سهمیه نیست."""
    text = plain_chat_title(user_message or "", max_len=max_len)
    return text or None


def opening_title_should_replace(
    current: Optional[str],
    user_message: str,
    *,
    default_title: str,
) -> bool:
    """عنوان پیش‌فرض یا همان برش اول پیام هنوز باید با عنوان مدل عوض شود."""
    title = (current or "").strip()
    if not title or title == default_title:
        return True
    hint = (heuristic_chat_title(user_message) or "").strip()[:80]
    return bool(hint) and title == hint
