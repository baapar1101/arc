import inspect
from types import SimpleNamespace

import pytest

from adapters.api.v1.ai.chat import (
    ChatMessageRequest,
    _produce_agent_stream,
    _resolve_request_web_search,
    _session_web_search_enabled,
    _stream_message_response,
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


def test_produce_agent_stream_declares_web_search_flag():
    params = inspect.signature(_produce_agent_stream).parameters
    assert "web_search_enabled" in params
    assert params["web_search_enabled"].default is True


@pytest.mark.asyncio
async def test_stream_message_response_forwards_web_search_flag(monkeypatch):
    captured = {}

    async def fake_produce(live, **kwargs):
        captured["kwargs"] = kwargs

    class FakeHub:
        def is_live(self, run_id):
            return False

        async def attach_or_start(self, **kwargs):
            await kwargs["producer"](
                SimpleNamespace(run_id=kwargs["run_id"], watch_presence=False)
            )
            return SimpleNamespace(watch_presence=False)

        async def iter_formatted(self, run_id, start_id):
            if False:
                yield ""

    monkeypatch.setattr(
        "app.services.ai.ai_agent_run_store.persist_agent_run_checkpoint",
        lambda **kwargs: None,
    )
    monkeypatch.setattr("app.services.ai.ai_run_hub.agent_run_hub", FakeHub())
    monkeypatch.setattr(
        "adapters.api.v1.ai.chat._produce_agent_stream",
        fake_produce,
    )

    async for _sse in _stream_message_response(
        session_id=1,
        messages=[],
        ctx=SimpleNamespace(get_user_id=lambda: 1),
        business_id=1,
        previous_messages=[],
        message_content="سلام",
        web_search_enabled=False,
    ):
        pass

    assert captured["kwargs"]["web_search_enabled"] is False
