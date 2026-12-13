"""حالت اجرای جلسه و تأیید نوشتن از تلگرام."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.ai.ai_execution_policy import EXECUTION_MODE_AUTONOMOUS
from app.services.ai.ai_write_guard import build_approval_required_result
from app.services.telegram_ai_chat_service import MessengerAIChatService


class _Provider:
	def __init__(self):
		self.sent: list[dict] = []

	def send_text(self, chat_id, text, parse_mode=None, reply_markup=None):
		self.sent.append(
			{"chat_id": chat_id, "text": text, "reply_markup": reply_markup}
		)
		return True

	def send_chat_action(self, *args, **kwargs):
		return True


def _service(*, ai_session=None, messages=None):
	db = MagicMock()
	repo = MagicMock()
	repo.get_active_session.return_value = SimpleNamespace(
		session_id=11, business_id=22
	)
	svc = MessengerAIChatService(
		db,
		user_id=1,
		chat_id=99,
		telegram_provider=_Provider(),
		locale="en",
		session_repo=repo,
		platform="telegram",
	)
	svc.ai_chat_repo = MagicMock()
	svc.ai_chat_repo.get_by_id.return_value = ai_session
	svc.ai_message_repo = MagicMock()
	svc.ai_message_repo.get_session_messages.return_value = messages or []
	return svc


def test_messenger_uses_session_execution_mode():
	svc = _service(ai_session=SimpleNamespace(execution_mode="autonomous"))
	assert svc._execution_mode_for_session(11) == EXECUTION_MODE_AUTONOMOUS
	svc.ai_chat_repo.get_by_id.assert_called_once_with(11)


def test_messenger_confirm_executes_stored_write():
	required = build_approval_required_result(
		"create_person", {"name": "علی", "mobile": "0912"}
	)
	aid = required["approval_id"]
	now = datetime.utcnow()
	history = [
		SimpleNamespace(
			role="assistant",
			created_at=now - timedelta(minutes=2),
			function_results={
				"call-1": {"name": "create_person", "result": required}
			},
		)
	]
	svc = _service(messages=history)
	ctx = SimpleNamespace(
		user=SimpleNamespace(id=1, app_permissions={}),
		api_key_id=0,
		language="en",
		calendar_type="gregorian",
		get_calendar_type=lambda: "gregorian",
	)
	svc._auth_for_business = lambda user_context, business_id: user_context

	with patch(
		"app.services.ai.ai_db_helpers.run_ai_registry_function",
		return_value={"id": 7, "name": "علی"},
	) as run_fn, patch(
		"app.services.ai.ai_memory_hooks.schedule_memory_update_after_chat"
	):
		ok = asyncio.run(
			svc.confirm_pending_write(aid, ctx, approved=True)  # type: ignore[arg-type]
		)

	assert ok is True
	run_fn.assert_called_once()
	fn_name, args, tool_ctx = run_fn.call_args.args
	assert fn_name == "create_person"
	assert args == {"name": "علی", "mobile": "0912"}
	assert tool_ctx["business_id"] == 22
	assert tool_ctx["session_id"] == 11
	assert any("completed" in (item["text"] or "").lower() for item in svc.telegram_provider.sent)
