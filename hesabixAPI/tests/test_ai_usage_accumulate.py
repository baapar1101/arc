"""Tests for AI usage accumulation and billing helpers."""
from __future__ import annotations

from app.core.responses import ApiError
from app.services.ai.ai_cache_billing import billed_input_tokens
from app.services.ai.ai_usage_accumulate import (
    LoopUsageAccumulator,
    apply_loop_cache,
    empty_usage,
    estimate_chat_tokens,
    heuristic_chat_title,
    merge_usage,
    normalize_usage,
)


def test_merge_usage_sums_rounds():
    a = {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150}
    b = {"input_tokens": 200, "output_tokens": 80, "total_tokens": 280}
    merged = merge_usage(a, b)
    assert merged["input_tokens"] == 300
    assert merged["output_tokens"] == 130
    assert merged["total_tokens"] == 430


def test_loop_cache_openai_second_round_marks_overlap():
    second = apply_loop_cache(
        {"input_tokens": 1400, "output_tokens": 40, "total_tokens": 1440},
        prev_prompt_tokens=1000,
        cache_included_in_input=True,
    )
    assert second is not None
    assert second["input_tokens"] == 1400
    assert second["cache_read_input_tokens"] == 1000
    assert billed_input_tokens(
        second["input_tokens"],
        cache_read_tokens=second["cache_read_input_tokens"],
        cached_included_in_input=True,
    ) == 500


def test_loop_cache_grok_second_round_moves_overlap_to_cache():
    second = apply_loop_cache(
        {"input_tokens": 1400, "output_tokens": 40, "total_tokens": 1440},
        prev_prompt_tokens=1000,
        cache_included_in_input=False,
    )
    assert second is not None
    assert second["input_tokens"] == 400
    assert second["cache_read_input_tokens"] == 1000
    assert billed_input_tokens(
        second["input_tokens"],
        cache_read_tokens=second["cache_read_input_tokens"],
        cached_included_in_input=False,
    ) == 500


def test_loop_accumulator_keeps_provider_cache():
    acc = LoopUsageAccumulator(cache_included_in_input=False)
    acc.add({"input_tokens": 800, "output_tokens": 20, "cache_read_input_tokens": 0})
    acc.add({"input_tokens": 120, "output_tokens": 30, "cache_read_input_tokens": 800})
    assert acc.rounds == 2
    assert acc.usage["input_tokens"] == 920
    assert acc.usage["cache_read_input_tokens"] == 800
    assert billed_input_tokens(
        acc.usage["input_tokens"],
        cache_read_tokens=acc.usage["cache_read_input_tokens"],
        cached_included_in_input=False,
    ) == 1000


def test_loop_accumulator_synthesizes_cache_across_rounds():
    acc = LoopUsageAccumulator(cache_included_in_input=False)
    acc.add({"input_tokens": 1000, "output_tokens": 50})
    acc.add({"input_tokens": 1300, "output_tokens": 40})
    acc.add({"input_tokens": 1500, "output_tokens": 20})
    # round1 full 1000; round2 new 300 + cache 1000; round3 new 200 + cache 1300
    assert acc.usage["input_tokens"] == 1500
    assert acc.usage["cache_read_input_tokens"] == 2300
    billed = billed_input_tokens(
        acc.usage["input_tokens"],
        cache_read_tokens=acc.usage["cache_read_input_tokens"],
        cached_included_in_input=False,
    )
    assert billed == 1730


def test_merge_usage_with_none():
    assert merge_usage(None, None) == empty_usage()
    one = merge_usage(None, {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
    assert one["input_tokens"] == 10
    assert one["total_tokens"] == 15


def test_normalize_usage_fills_total():
    n = normalize_usage({"input_tokens": 7, "output_tokens": 3})
    assert n is not None
    assert n["total_tokens"] == 10


def test_estimate_chat_tokens_has_floor():
    assert estimate_chat_tokens("hi") == 2000
    assert estimate_chat_tokens("x" * 5000) == 10000


def test_heuristic_chat_title():
    assert heuristic_chat_title("  سلام دنیا  ") == "سلام دنیا"
    assert heuristic_chat_title("") is None
    long = "الف" * 100
    assert len(heuristic_chat_title(long) or "") == 60


def test_plain_chat_title_drops_markdown():
    from app.services.ai.ai_usage_accumulate import plain_chat_title

    assert plain_chat_title("** عنوان گفتگو **") == "عنوان گفتگو"
    assert plain_chat_title("*مانده اشخاص*") == "مانده اشخاص"
    assert plain_chat_title("`فاکتور` فروش") == "فاکتور فروش"
    assert "*" not in plain_chat_title("**لیست اشخاص**")


def test_availability_raise_contract():
    """قرارداد ensure_availability_or_raise بدون بارگذاری AIService."""

    def ensure(availability):
        if availability.get("can_use"):
            return availability
        details = availability.get("details") or {}
        reason = availability.get("reason") or "AI_UNAVAILABLE"
        message = details.get("message") or "امکان استفاده از هوش مصنوعی وجود ندارد"
        raise ApiError(reason, message, http_status=400, details=details)

    ok = {"can_use": True, "reason": None, "details": {}}
    assert ensure(ok) is ok

    try:
        ensure(
            {
                "can_use": False,
                "reason": "NO_ACTIVE_SUBSCRIPTION",
                "details": {"message": "اشتراک فعالی وجود ندارد"},
            }
        )
        assert False, "expected ApiError"
    except ApiError as exc:
        assert exc.detail["error"]["code"] == "NO_ACTIVE_SUBSCRIPTION"
