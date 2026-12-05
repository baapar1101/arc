"""Per-model input token budget."""
from app.services.ai.ai_constants import (
    CONTEXT_BUDGET_MAX_INPUT,
    CONTEXT_BUDGET_MIN_INPUT,
    CONTEXT_INPUT_TOKEN_BUDGET,
)
from app.services.ai.ai_context_window import lookup_context_window, resolve_input_token_budget


def test_lookup_matches_model_prefixes():
    assert lookup_context_window("gpt-4o-mini") == 128_000
    assert lookup_context_window("claude-3-5-sonnet-20241022") == 200_000
    assert lookup_context_window("gemini-2.0-flash") == 1_000_000
    assert lookup_context_window("unknown-model") is None


def test_unknown_model_uses_fallback_not_below_floor():
    budget = resolve_input_token_budget(model_id="custom-local", fallback=CONTEXT_INPUT_TOKEN_BUDGET)
    assert budget == max(CONTEXT_BUDGET_MIN_INPUT, CONTEXT_INPUT_TOKEN_BUDGET)


def test_gpt4o_budget_is_window_minus_output_and_capped():
    budget = resolve_input_token_budget(
        model_id="gpt-4o",
        max_output_tokens=4000,
    )
    assert CONTEXT_BUDGET_MIN_INPUT <= budget <= CONTEXT_BUDGET_MAX_INPUT
    assert budget == 128_000 - 4000 - 1024


def test_gemini_budget_clamps_to_max_input():
    budget = resolve_input_token_budget(model_id="gemini-1.5-pro", max_output_tokens=8000)
    assert budget == CONTEXT_BUDGET_MAX_INPUT
