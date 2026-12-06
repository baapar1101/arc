from app.services.ai.grok_build_login import _session_needs_refresh
from app.services.support.ticket_auto_reply_service import user_requests_human


def test_human_handoff_phrases():
    assert user_requests_human("لطفاً من را به پشتیبان انسانی وصل کنید")
    assert user_requests_human("I want to talk to a human")
    assert user_requests_human("Please connect me to a real person")


def test_ordinary_ticket_text_stays_with_auto_reply():
    assert not user_requests_human("موجودی فاکتور فروش من را چک کنید")
    assert not user_requests_human("")


def test_stored_session_is_refreshed_only_when_it_is_near_expiry():
    assert _session_needs_refresh({"access_expires_at_ms": 1_000_000}, 1_000_000)
    assert not _session_needs_refresh({"access_expires_at_ms": 10_000_000}, 1_000_000)
