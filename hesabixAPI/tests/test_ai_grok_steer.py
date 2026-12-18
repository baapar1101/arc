"""ارسال وسط کار و قفل اجرای زنده."""
from __future__ import annotations

from types import SimpleNamespace

from app.services.ai.ai_grok_steer import (
    bind_live_grok_run,
    steer_live_grok_run,
    unbind_live_grok_run,
)
from app.services.ai.ai_run_hub import AgentRunHub


class _Run:
    def __init__(self, outcome):
        self.outcome = outcome
        self.seen = ""

    def steer(self, text):
        self.seen = text
        return self.outcome


def test_steer_delivers_user_text_into_live_run():
    run = _Run("complete_delivered")
    bind_live_grok_run(7, run, "run-live")
    try:
        assert steer_live_grok_run(7, "این را هم اضافه کن") == "delivered"
        assert "این را هم اضافه کن" in run.seen
        assert steer_live_grok_run(7, "   ") == "fallback"
    finally:
        unbind_live_grok_run(7, run)
    assert steer_live_grok_run(7, "بعد از پایان") == "fallback"


def test_steer_treats_sdk_queued_followup_as_accepted():
    class _Queued:
        outcome = "queued"

    run = _Run(_Queued())
    bind_live_grok_run(9, run)
    try:
        assert steer_live_grok_run(9, "بعداً هم این را ببین") == "queued"
    finally:
        unbind_live_grok_run(9)


def test_steer_falls_back_when_run_cannot_accept_text():
    run = _Run("revert_to_followup")
    bind_live_grok_run(8, run)
    try:
        assert steer_live_grok_run(8, "ادامه بده") == "fallback"
    finally:
        unbind_live_grok_run(8)


def test_hub_finds_live_run_for_session():
    hub = AgentRunHub()
    live = SimpleNamespace(session_id=4, finished=False, run_id="abc")
    hub._runs["abc"] = live
    assert hub.live_for_session(4) is live
    live.finished = True
    assert hub.live_for_session(4) is None
