from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from adapters.db.models.notification import NotificationOutbox
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


class NotificationProcessor:
	def __init__(self, db: Session) -> None:
		self.db = db
		self.svc = NotificationService(db)

	def claim_due(self) -> NotificationOutbox | None:
		"""Commit ownership before any provider call.

		An interrupted claim stays retrying with no due date. Without provider
		idempotency evidence it must not be reclaimed automatically.
		"""
		stmt = (
			select(NotificationOutbox)
			.where(
				NotificationOutbox.status == "failed",
				NotificationOutbox.next_attempt_at.is_not(None),
				NotificationOutbox.next_attempt_at <= datetime.utcnow(),
			)
			.order_by(NotificationOutbox.next_attempt_at.asc(), NotificationOutbox.id.asc())
			.limit(1)
			.with_for_update(skip_locked=True)
			.execution_options(populate_existing=True)
		)
		item = self.db.execute(stmt).scalars().first()
		if item is None:
			self.db.rollback()
			return None
		item.status = "retrying"
		item.next_attempt_at = None
		item.error_message = "retry_claimed_review_if_interrupted"
		self.db.commit()
		return item

	def process_once(self) -> int:
		count = 0
		for _ in range(50):
			item = self.claim_due()
			if item is None:
				break
			item_id = item.id
			try:
				self.svc.send(
					user_id=item.user_id,
					event_key=item.event_key,
					context=item.payload,
					preferred_channels=[item.channel],
					locale=item.locale,
					reuse_outbox=item,
				)
				count += 1
			except Exception:
				# The provider may already have accepted the message. Roll back
				# only uncommitted DB changes; never requeue an ambiguous retry.
				self.db.rollback()
				logger.warning("Notification retry interrupted; review required for outbox id=%s", item_id)
			finally:
				self.db.rollback()
				current = self.db.get(NotificationOutbox, item_id, populate_existing=True)
				if current is not None and current.status == "retrying":
					current.status = "review_required"
					current.next_attempt_at = None
					current.error_message = "retry_delivery_unconfirmed"
					self.db.commit()
				else:
					self.db.rollback()
		return count


async def background_loop(interval_seconds: int = 30) -> None:
	import asyncio

	def _process_due_notifications() -> None:
		from adapters.db.session import get_db_session
		with get_db_session() as db:
			NotificationProcessor(db).process_once()

	while True:
		try:
			await asyncio.to_thread(_process_due_notifications)
		except Exception:
			logger.warning("Notification retry loop failed")
		await asyncio.sleep(interval_seconds)
