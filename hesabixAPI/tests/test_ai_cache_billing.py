"""Cached prompt tokens must be billed at provider rates, not full input."""
from __future__ import annotations

from app.services.ai.ai_cache_billing import (
    billed_input_tokens,
    cache_tokens_from_usage,
    cached_included_in_input,
)


def test_openai_cached_subset_of_input():
    assert cached_included_in_input("openai") is True
    assert billed_input_tokens(
        2000,
        cache_read_tokens=500,
        cached_included_in_input=True,
    ) == 1550


def test_anthropic_adds_cache_read_and_create():
    assert cached_included_in_input("anthropic") is False
    assert billed_input_tokens(
        1500,
        cache_read_tokens=500,
        cache_creation_tokens=400,
        cached_included_in_input=False,
    ) == 1650


def test_no_cache_is_passthrough():
    assert billed_input_tokens(120, cache_read_tokens=0, cached_included_in_input=True) == 120
    assert billed_input_tokens(120, cached_included_in_input=False) == 120


def test_cache_tokens_from_usage_aliases():
    assert cache_tokens_from_usage(
        {"cache_read_input_tokens": 10, "cache_creation_input_tokens": 4}
    ) == (10, 4)
    assert cache_tokens_from_usage({"cached_tokens": 8}) == (8, 0)
    assert cache_tokens_from_usage(None) == (0, 0)
