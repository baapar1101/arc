from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.ai.ai_chat_completion_notify import (
    EVENT_KEY,
    completion_notify_settings,
    maybe_notify_chat_completion,
)
from app.services.ai.ai_chat_presence import (
    PRESENCE_STALE_SEC,
    begin_watch,
    clear_session,
    is_user_present,
    mark_client_disconnected,
    update_presence,
)


def test_presence_visible_is_fresh_then_goes_stale():
    clear_session(41)
    begin_watch(session_id=41, user_id=7, visible=True)
    assert is_user_present(41, 7) is True
    update_presence(session_id=41, user_id=7, visible=False)
    assert is_user_present(41, 7) is False
    update_presence(session_id=41, user_id=7, visible=True)
    assert is_user_present(41, 7, now=__import__("time").time() + PRESENCE_STALE_SEC + 1) is False
    clear_session(41)


def test_untracked_session_counts_as_present():
    clear_session(42)
    assert is_user_present(42, 7) is True


def test_notify_skips_when_user_is_on_page():
    clear_session(43)
    begin_watch(session_id=43, user_id=7, visible=True)
    live = SimpleNamespace(
        cancel_requested=False,
        notify_kind="ready",
        watch_presence=True,
        session_id=43,
        user_id=7,
        run_id="abc12345",
    )
    with patch(
        "app.services.ai.ai_chat_completion_notify.enqueue_chat_completion_notify"
    ) as enqueue:
        maybe_notify_chat_completion(live)
        enqueue.assert_not_called()
    clear_session(43)


def test_sse_disconnect_marks_user_away_even_if_last_report_was_visible():
    clear_session(46)
    begin_watch(session_id=46, user_id=7, visible=True)
    assert is_user_present(46, 7) is True
    mark_client_disconnected(session_id=46, user_id=7)
    assert is_user_present(46, 7) is False
    live = SimpleNamespace(
        cancel_requested=False,
        notify_kind="ready",
        watch_presence=True,
        session_id=46,
        user_id=7,
        run_id="abc12345",
    )
    with patch(
        "app.services.ai.ai_chat_completion_notify.enqueue_chat_completion_notify"
    ) as enqueue:
        maybe_notify_chat_completion(live)
        enqueue.assert_called_once()
    clear_session(46)


def test_notify_sends_when_user_left_page():
    clear_session(44)
    begin_watch(session_id=44, user_id=7, visible=False)
    live = SimpleNamespace(
        cancel_requested=False,
        notify_kind="ready",
        watch_presence=True,
        session_id=44,
        user_id=7,
        run_id="abc12345",
    )
    with patch(
        "app.services.ai.ai_chat_completion_notify.enqueue_chat_completion_notify"
    ) as enqueue:
        maybe_notify_chat_completion(live)
        enqueue.assert_called_once()
        payload = enqueue.call_args[0][0]
        assert payload["session_id"] == 44
        assert payload["kind"] == "ready"
    clear_session(44)


def test_notify_skips_cancelled_run():
    live = SimpleNamespace(
        cancel_requested=True,
        notify_kind="cancelled",
        watch_presence=True,
        session_id=45,
        user_id=7,
        run_id="abc12345",
    )
    with patch(
        "app.services.ai.ai_chat_completion_notify.enqueue_chat_completion_notify"
    ) as enqueue:
        maybe_notify_chat_completion(live)
        enqueue.assert_not_called()


def test_completion_settings_default_on_when_email_verified():
    user = SimpleNamespace(
        id=7,
        email="user@example.com",
        email_verified=True,
        telegram_chat_id=11,
        bale_chat_id=22,
    )
    repo = MagicMock()
    repo.get.return_value = None
    db = MagicMock()
    with patch(
        "adapters.db.repositories.notification_repo.UserNotificationSettingRepository",
        return_value=repo,
    ):
        data = completion_notify_settings(db, user)
    assert data["telegram_enabled"] is True
    assert data["bale_enabled"] is True
    assert data["email_enabled"] is True
    assert data["telegram_linked"] is True
    repo.get.assert_any_call(user_id=7, channel="telegram", event_key=EVENT_KEY)
