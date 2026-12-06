from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.services.realtime import realtime_manager, run_on_main_loop


class InAppProvider:
	def __init__(self, db: Session) -> None:
		self.db = db

	def push_realtime(
		self,
		*,
		user_id: int,
		title: str,
		body: str,
		level: str = "info",
		announcement_id: Optional[int] = None,
		deep_link: Optional[str] = None,
		ticket_id: Optional[int] = None,
		event_key: Optional[str] = None,
	) -> bool:
		payload: Dict[str, Any] = {"type": "notification", "title": title, "body": body, "level": level}
		if announcement_id is not None:
			payload["announcement_id"] = announcement_id
		if deep_link:
			payload["deep_link"] = deep_link
		if ticket_id is not None:
			payload["ticket_id"] = ticket_id
		if event_key:
			payload["event_key"] = event_key
		delivered = run_on_main_loop(
			realtime_manager.send_to_user(user_id, payload),
			timeout=4.0,
			default=None,
		)
		if delivered is None:
			# Already on the API loop: the send was scheduled. Treat as queued.
			return True
		return bool(delivered)


