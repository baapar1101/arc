"""تصمیم Realtime برای یک کسب‌وکار، بدون باز نگه‌داشتن سوکت."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.responses import ApiError
from app.services.ai.ai_provider_service import resolve_provider_connection
from app.services.ai.grok_build_login import grok_oauth_ready
from app.services.voice.chatgpt_voice_store import (
	chatgpt_cookie_configured,
	load_chatgpt_access_token,
	load_chatgpt_cookie,
)
from app.services.voice.conversation_mode import ConversationChoice, choose_conversation
from app.services.voice.cursor_voice_mint import CursorVoiceMint
from app.services.voice.voice_catalog import cloud_audio_allowed
from adapters.db.repositories.ai_voice_model_repository import AIVoicePolicyRepository


@dataclass(frozen=True)
class RealtimePlan:
	choice: ConversationChoice
	chatgpt_cookie: str
	chatgpt_access_token: str
	api_key: str
	api_base: str | None
	proxy: object | None = None
	cursor_mint: CursorVoiceMint | None = None
	grok_agent_id: str = ""


def _policy_fields(db: Session) -> tuple[str, str, str | None]:
	policy = AIVoicePolicyRepository(db).get_or_create()
	mode = getattr(policy, "conversation_mode", None)
	upstream = getattr(policy, "realtime_upstream", None)
	model = getattr(policy, "realtime_model_code", None)
	return mode, upstream, model


def openai_api_ready(db: Session) -> tuple[bool, str, str | None]:
	try:
		_ptype, api_key, api_base, _fc = resolve_provider_connection(db, "openai")
	except ApiError:
		return False, "", None
	key = (api_key or "").strip()
	return bool(key), key, api_base


def plan_realtime(db: Session, business_id: int) -> RealtimePlan:
	mode, upstream, model = _policy_fields(db)
	allow_cloud = cloud_audio_allowed(db, business_id)
	cookie = load_chatgpt_cookie(db)
	access_token = load_chatgpt_access_token(db)
	api_ready, api_key, api_base = openai_api_ready(db)
	choice = choose_conversation(
		mode=mode,
		upstream=upstream,
		allow_cloud=allow_cloud,
		chatgpt_ready=bool(cookie or access_token),
		api_ready=api_ready,
		model=model,
		cursor_ready=grok_oauth_ready(db),
	)
	from app.services.voice.voice_proxy import load_voice_proxy

	use_chatgpt = choice.provider == "chatgpt"
	return RealtimePlan(
		choice=choice,
		chatgpt_cookie=cookie if use_chatgpt else "",
		chatgpt_access_token=access_token if use_chatgpt else "",
		api_key=api_key if choice.provider == "api" else "",
		api_base=api_base if choice.provider == "api" else None,
		proxy=load_voice_proxy(db),
	)


def admin_voice_runtime_status(db: Session) -> dict:
	mode, upstream, model = _policy_fields(db)
	api_ready, _key, _base = openai_api_ready(db)
	return {
		"conversation_mode": mode or "pipeline",
		"realtime_upstream": upstream or "auto",
		"realtime_model_code": model,
		"openai_api_ready": api_ready,
		"chatgpt_configured": chatgpt_cookie_configured(db),
		"cursor_oauth_ready": grok_oauth_ready(db),
	}
