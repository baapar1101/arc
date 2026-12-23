"""Keep one Grok Build agent id on each chat session for text and voice."""

from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


def load_session_grok_agent_id(db: Any, session_id: Optional[int]) -> Optional[str]:
	if not db or not session_id:
		return None
	try:
		from adapters.db.models.ai_chat_session import AIChatSession

		row = db.get(AIChatSession, int(session_id))
		raw = getattr(row, "grok_agent_id", None) if row is not None else None
		if isinstance(raw, str) and raw.strip():
			return raw.strip()
	except Exception:
		logger.debug("Could not read session grok agent id", exc_info=True)
	from app.services.ai.grok_build_runtime import load_stored_grok_agent_id

	class _Svc:
		def __init__(self, session):
			self.db = session

	return load_stored_grok_agent_id(_Svc(db), session_id, None)


def save_session_grok_agent_id(db: Any, session_id: Optional[int], agent_id: Optional[str]) -> None:
	value = (agent_id or "").strip()
	if not db or not session_id or not value:
		return
	try:
		from adapters.db.models.ai_chat_session import AIChatSession

		row = db.get(AIChatSession, int(session_id))
		if row is None:
			return
		if getattr(row, "grok_agent_id", None) == value:
			return
		row.grok_agent_id = value
		db.add(row)
		db.commit()
	except Exception:
		logger.debug("Could not save session grok agent id", exc_info=True)
		try:
			db.rollback()
		except Exception:
			pass


def ensure_session_grok_agent(db: Any, session_id: int) -> Optional[str]:
	"""Resume the stored agent, or create one so voice mint can bind to this chat."""
	existing = load_session_grok_agent_id(db, session_id)
	if existing:
		return existing
	try:
		from app.services.ai.grok_build_login import apply_grok_runtime_env, ensure_grok_api_key
		from app.services.ai.grok_build_runtime import catalog_workspace_root

		apply_grok_runtime_env()
		api_key = ensure_grok_api_key(db)
		from cursor_sdk import Agent, AgentOptions, LocalAgentOptions

		workspace = catalog_workspace_root(session_id)
		options = AgentOptions(
			api_key=api_key,
			model="composer-2.5",
			local=LocalAgentOptions(cwd=str(workspace), setting_sources=[]),
		)
		created = Agent.create(options)
		agent_id = getattr(created, "agent_id", None) or getattr(created, "agentId", None)
		close = getattr(created, "close", None)
		if callable(close):
			try:
				close()
			except Exception:
				logger.debug("Grok agent close after create failed", exc_info=True)
		if isinstance(agent_id, str) and agent_id.strip():
			save_session_grok_agent_id(db, session_id, agent_id.strip())
			return agent_id.strip()
	except Exception:
		logger.warning("Could not create a Grok agent for voice session %s", session_id, exc_info=True)
	return None
