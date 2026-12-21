from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional, List
import secrets

from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from adapters.db.models.bale import BaleLinkToken, BaleAISession
from adapters.db.repositories.base_repo import BaseRepository


class BaleRepository:
	def __init__(self, db: Session) -> None:
		self.db = db

	def create_link_token(
		self,
		*,
		user_id: int,
		ttl_seconds: int,
		created_ip: str | None,
		user_agent: str | None,
	) -> BaleLinkToken:
		token = secrets.token_urlsafe(32)
		expires_at = datetime.utcnow() + timedelta(seconds=ttl_seconds)
		obj = BaleLinkToken(
			user_id=user_id,
			token=token,
			expires_at=expires_at,
			created_ip=created_ip,
			user_agent=user_agent,
		)
		self.db.add(obj)
		self.db.commit()
		self.db.refresh(obj)
		return obj

	def get_by_token(self, token: str) -> Optional[BaleLinkToken]:
		stmt = select(BaleLinkToken).where(BaleLinkToken.token == token)
		return self.db.execute(stmt).scalars().first()

	def mark_used(self, obj: BaleLinkToken) -> None:
		obj.used_at = datetime.utcnow()
		self.db.add(obj)
		self.db.commit()
		self.db.refresh(obj)


class BaleAISessionRepository(BaseRepository[BaleAISession]):
	"""جلسات چت AI روی ربات بله — همان قرارداد TelegramAISessionRepository."""

	def __init__(self, db: Session):
		super().__init__(db, BaleAISession)

	def get_active_session(
		self,
		user_id: int,
		chat_id: int,
	) -> Optional[BaleAISession]:
		return self.db.query(self.model_class).filter(
			and_(
				self.model_class.user_id == user_id,
				self.model_class.chat_id == chat_id,
				self.model_class.is_active == True,  # noqa: E712
			)
		).order_by(self.model_class.updated_at.desc()).first()

	def get_user_sessions(
		self,
		user_id: int,
		chat_id: int,
		limit: int = 50,
		skip: int = 0,
	) -> List[BaleAISession]:
		return self.db.query(self.model_class).filter(
			and_(
				self.model_class.user_id == user_id,
				self.model_class.chat_id == chat_id,
			)
		).order_by(self.model_class.updated_at.desc()).offset(skip).limit(limit).all()

	def create_or_update_session(
		self,
		user_id: int,
		chat_id: int,
		session_id: Optional[int] = None,
		business_id: Optional[int] = None,
	) -> BaleAISession:
		self.db.query(self.model_class).filter(
			and_(
				self.model_class.user_id == user_id,
				self.model_class.chat_id == chat_id,
				self.model_class.is_active == True,  # noqa: E712
			)
		).update({"is_active": False})

		if session_id:
			existing = self.db.query(self.model_class).filter(
				and_(
					self.model_class.user_id == user_id,
					self.model_class.chat_id == chat_id,
					self.model_class.session_id == session_id,
				)
			).first()
			if existing:
				existing.is_active = True
				existing.business_id = business_id
				existing.updated_at = datetime.utcnow()
				self.db.add(existing)
				self.db.commit()
				self.db.refresh(existing)
				return existing

		new_session = BaleAISession(
			user_id=user_id,
			chat_id=chat_id,
			session_id=session_id,
			business_id=business_id,
			is_active=True,
		)
		self.db.add(new_session)
		self.db.commit()
		self.db.refresh(new_session)
		return new_session

	def deactivate_session(
		self,
		user_id: int,
		chat_id: int,
		session_id: Optional[int] = None,
	) -> bool:
		query = self.db.query(self.model_class).filter(
			and_(
				self.model_class.user_id == user_id,
				self.model_class.chat_id == chat_id,
			)
		)
		if session_id:
			query = query.filter(self.model_class.session_id == session_id)
		else:
			query = query.filter(self.model_class.is_active == True)  # noqa: E712
		updated = query.update({"is_active": False, "updated_at": datetime.utcnow()})
		self.db.commit()
		return updated > 0
