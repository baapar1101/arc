"""Per-model input token budget from known context windows.

No DB migration: prefix-match catalog keyed by model_id / model_code.
Unknown models keep CONTEXT_INPUT_TOKEN_BUDGET as fallback, not as the sole cap.
"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

from app.services.ai.ai_constants import (
    CONTEXT_BUDGET_MAX_INPUT,
    CONTEXT_BUDGET_MIN_INPUT,
    CONTEXT_BUDGET_OUTPUT_RESERVE,
    CONTEXT_INPUT_TOKEN_BUDGET,
)

# Longest prefix first. Values are total context windows, not output caps.
_CONTEXT_WINDOWS: Tuple[Tuple[str, int], ...] = (
    ("gpt-4.1", 1_047_576),
    ("gpt-4o", 128_000),
    ("gpt-4-turbo", 128_000),
    ("gpt-4", 128_000),
    ("gpt-5", 400_000),
    ("o4-mini", 200_000),
    ("o3-mini", 200_000),
    ("o1-mini", 128_000),
    ("o1", 200_000),
    ("o3", 200_000),
    ("o4", 200_000),
    ("claude-3-haiku", 200_000),
    ("claude-3-5-haiku", 200_000),
    ("claude-3-5-sonnet", 200_000),
    ("claude-3-7", 200_000),
    ("claude-sonnet-4", 200_000),
    ("claude-opus-4", 200_000),
    ("claude-3-opus", 200_000),
    ("claude", 200_000),
    ("gemini-1.5", 1_000_000),
    ("gemini-2.0", 1_000_000),
    ("gemini-2.5", 1_000_000),
    ("gemini", 1_000_000),
    ("llama-3.1", 128_000),
    ("llama3.1", 128_000),
    ("llama-3.3", 128_000),
    ("llama3.3", 128_000),
    ("llama3", 8_192),
    ("llama-3", 8_192),
    ("llama", 8_192),
)


def lookup_context_window(
    *identifiers: Optional[str],
    catalog: Sequence[Tuple[str, int]] = _CONTEXT_WINDOWS,
) -> Optional[int]:
    haystacks = [str(item or "").strip().lower() for item in identifiers if item]
    if not haystacks:
        return None
    for prefix, window in catalog:
        for raw in haystacks:
            if raw == prefix or raw.startswith(prefix):
                return int(window)
    return None


def resolve_input_token_budget(
    *,
    model_id: Optional[str] = None,
    model_code: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    fallback: int = CONTEXT_INPUT_TOKEN_BUDGET,
) -> int:
    window = lookup_context_window(model_id, model_code)
    if window is None:
        return max(CONTEXT_BUDGET_MIN_INPUT, int(fallback or CONTEXT_INPUT_TOKEN_BUDGET))
    output = max(int(max_output_tokens or 0), 4_000)
    reserve = max(0, int(CONTEXT_BUDGET_OUTPUT_RESERVE))
    budget = int(window) - output - reserve
    return max(CONTEXT_BUDGET_MIN_INPUT, min(CONTEXT_BUDGET_MAX_INPUT, budget))
