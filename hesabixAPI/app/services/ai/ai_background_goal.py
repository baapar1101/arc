"""هدف پس‌زمینه، شبیه /goal: مدل خودش آن را روشن می‌کند.

اجرای عامل از قبل روی هاب سرور است و با بستن صفحه قطع نمی‌شود.
این ماژول سقف چندساعته، ضربان وضعیت، و خبر پایان را اضافه می‌کند.
نوشتن در دفتر همچنان تأیید روی صفحه می‌خواهد.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Optional

from app.services.ai.ai_budget import AgentBudget

logger = logging.getLogger(__name__)

BACKGROUND_GOAL_WALL_CLOCK_SEC = 4 * 60 * 60
BACKGROUND_GOAL_MAX_ITERATIONS = 40
GOAL_TOOL_NAME = "start_background_goal"


def open_background_goal_title(db: Any, session_id: int) -> Optional[str]:
	"""اگر برنامهٔ باز همین جلسه هدف پس‌زمینه باشد، عنوانش را برمی‌گرداند."""
	from app.services.ai.ai_session_todo_service import list_session_todos

	try:
		rows = list_session_todos(db, int(session_id), include_completed=False)
	except Exception:
		logger.debug("goal_lookup_failed", exc_info=True)
		return None
	for row in rows:
		raw = getattr(row, "extra_json", None)
		if not raw:
			continue
		try:
			data = json.loads(raw)
		except (TypeError, ValueError):
			continue
		if isinstance(data, dict) and data.get("background_goal"):
			return str(data.get("title") or getattr(row, "title", "") or "هدف")
	return None


def apply_background_goal_budget(budget: AgentBudget) -> None:
	"""سقف تماس کوتاه را برای همین اجرا برمی‌دارد تا کار ساعت‌ها بماند."""
	budget.wall_clock_sec = float(BACKGROUND_GOAL_WALL_CLOCK_SEC)
	budget.max_iterations = max(int(budget.max_iterations or 0), BACKGROUND_GOAL_MAX_ITERATIONS)
	budget.base_max_iterations = budget.max_iterations
	budget.absolute_max_iterations = max(
		int(budget.absolute_max_iterations or 0),
		BACKGROUND_GOAL_MAX_ITERATIONS,
	)
	budget.max_extensions = max(int(budget.max_extensions or 0), 8)
	budget.extension_iterations = max(int(budget.extension_iterations or 0), 4)


def mark_plan_as_background_goal(rows: list[Any], title: str) -> None:
	payload = json.dumps({"background_goal": True, "title": title}, ensure_ascii=False)
	pending = [
		row
		for row in rows
		if getattr(row, "status", "") in ("pending", "in_progress")
	]
	target = next((row for row in pending if getattr(row, "title", "") == title), None)
	if target is None and pending:
		target = pending[0]
	if target is not None:
		target.extra_json = payload


def agent_run_still_going(run_id: Optional[str]) -> bool:
	"""اگر کاربر اجرا را لغو کرده باشد ردیف دیگر running نیست. ردیفِ نساخته را قطع نکن."""
	if not run_id:
		return True
	from adapters.db.models.ai_agent_run import AIAgentRun, AIAgentRunStatus
	from adapters.db.session import get_db_session

	try:
		with get_db_session() as db:
			row = db.query(AIAgentRun).filter(AIAgentRun.run_id == str(run_id)).first()
			if row is None:
				return True
			return row.status == AIAgentRunStatus.RUNNING
	except Exception:
		logger.debug("goal_cancel_check_failed run=%s", run_id, exc_info=True)
		return True


def touch_agent_run(run_id: Optional[str], iteration: int) -> None:
	"""پت بعد از سه دقیقه سکوت اجرا را متوقف نشان می‌دهد. ضربان این را تازه نگه می‌دارد."""
	if not run_id:
		return
	from adapters.db.models.ai_agent_run import AIAgentRun, AIAgentRunStatus
	from adapters.db.session import get_db_session

	try:
		with get_db_session() as db:
			row = db.query(AIAgentRun).filter(AIAgentRun.run_id == str(run_id)).first()
			if row is None or row.status != AIAgentRunStatus.RUNNING:
				return
			row.updated_at = datetime.utcnow()
			row.iteration = int(iteration or 0)
			row.phase = "agent_loop"
			db.commit()
	except Exception:
		logger.debug("goal_heartbeat_failed run=%s", run_id, exc_info=True)


def schedule_goal_notice(
	*,
	user_id: int,
	title: str,
	body: str,
	awaiting_approval: bool,
	stop_reason: Optional[str],
) -> None:
	text = _notice_text(
		title=title,
		body=body,
		awaiting_approval=awaiting_approval,
		stop_reason=stop_reason,
	)
	payload = {"user_id": int(user_id), "text": text}
	try:
		from app.core.queue import QUEUE_DEFAULT, get_queue_service

		queue = get_queue_service()
		if queue and queue.enabled:
			job = queue.enqueue(
				deliver_goal_notice,
				payload,
				queue_name=QUEUE_DEFAULT,
				timeout=120,
				result_ttl=3600,
			)
			if job is not None:
				return
	except Exception:
		logger.warning("goal_notice_enqueue_failed", exc_info=True)
	try:
		deliver_goal_notice(payload)
	except Exception:
		logger.warning("goal_notice_send_failed", exc_info=True)


def deliver_goal_notice(payload: dict[str, Any]) -> None:
	"""تابع سطح ماژول تا RQ بتواند آن را اجرا کند."""
	if not isinstance(payload, dict):
		return
	user_id = int(payload.get("user_id") or 0)
	text = str(payload.get("text") or "").strip()
	if user_id <= 0 or not text:
		return
	from adapters.db.models.user import User
	from adapters.db.session import get_db_session
	from app.services.voice.voice_delivery import _send
	from app.services.voice.voice_handoff import linked_channels

	with get_db_session() as db:
		user = db.get(User, user_id)
		channels = linked_channels(user)
		if not channels:
			return
		_send(channels[0], user_id, text)


def _notice_text(
	*,
	title: str,
	body: str,
	awaiting_approval: bool,
	stop_reason: Optional[str],
) -> str:
	name = (title or "کار درخواستی").strip()
	if awaiting_approval:
		return (
			f"هدف «{name}» منتظر تأیید توست. "
			"برای ادامه، گفتگو را در حسابیکس باز کن و همان‌جا تأیید کن."
		)
	if stop_reason:
		return (
			f"هدف «{name}» هنوز تمام نشده ({stop_reason}). "
			"ادامه و نتیجه در همان گفتگوی حسابیکس است."
		)
	preview = " ".join((body or "").split())
	if len(preview) > 280:
		preview = preview[:280].rstrip() + "…"
	if preview:
		return f"هدف «{name}» تمام شد.\n{preview}\nمتن کامل در گفتگوی حسابیکس است."
	return f"هدف «{name}» تمام شد. نتیجه در گفتگوی حسابیکس است."
