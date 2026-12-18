from types import SimpleNamespace

from adapters.api.v1.ai.chat import (
    ChatMessageRequest,
    _resolve_request_web_search,
    _session_web_search_enabled,
)


def test_missing_web_search_flag_defaults_on():
    assert ChatMessageRequest(content="سلام").web_search_enabled is None
    session = SimpleNamespace(web_search_enabled=None)
    assert _session_web_search_enabled(session) is True
    assert _resolve_request_web_search(session, None) is True


def test_user_can_turn_web_search_off_and_session_keeps_it():
    session = SimpleNamespace(web_search_enabled=True)
    assert _resolve_request_web_search(session, False) is False
    assert session.web_search_enabled is False
    assert _resolve_request_web_search(session, None) is False
    assert _resolve_request_web_search(session, True) is True
    assert session.web_search_enabled is True
