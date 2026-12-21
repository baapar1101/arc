from app.services.ai.ai_background_goal import agent_run_still_going
from app.services.ai.ai_usage_accumulate import opening_title_should_replace

_DEFAULT = "گفت‌وگوی جدید"


def test_default_title_is_replaced():
    assert opening_title_should_replace(
        _DEFAULT,
        "موجودی صندوق",
        default_title=_DEFAULT,
    )


def test_heuristic_title_is_still_replaced():
    assert opening_title_should_replace(
        "موجودی صندوق",
        "موجودی صندوق",
        default_title=_DEFAULT,
    )


def test_custom_title_stays():
    assert not opening_title_should_replace(
        "گزارش فروش",
        "موجودی صندوق",
        default_title=_DEFAULT,
    )


def test_missing_run_id_is_not_a_cancel():
    assert agent_run_still_going(None) is True
    assert agent_run_still_going("") is True
