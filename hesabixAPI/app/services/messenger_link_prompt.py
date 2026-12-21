from __future__ import annotations

from typing import Any, Dict

from sqlalchemy.orm import Session

from adapters.db.models.user import User
from app.services.system_settings_service import (
	get_effective_notifications_settings,
	is_messenger_link_prompt_enabled,
)


def _bot_configured(settings: Dict[str, Any], token_key: str) -> bool:
	token = settings.get(token_key)
	return bool(token and str(token).strip())


def build_messenger_link_prompt(db: Session, user: User) -> Dict[str, Any]:
	"""وضعیت دیالوگ اتصال تلگرام/بله برای کاربر جاری."""
	settings = get_effective_notifications_settings(db)
	prompt_enabled = is_messenger_link_prompt_enabled(db)
	telegram_configured = _bot_configured(settings, "telegram_bot_token")
	bale_configured = _bot_configured(settings, "bale_bot_token")
	telegram_linked = bool(getattr(user, "telegram_chat_id", None))
	bale_linked = bool(getattr(user, "bale_chat_id", None))
	dismissed = bool(getattr(user, "messenger_link_prompt_dismissed", False))
	neither_linked = (not telegram_linked) and (not bale_linked)
	any_configured = telegram_configured or bale_configured
	should_prompt = bool(prompt_enabled and (not dismissed) and neither_linked and any_configured)
	return {
		"prompt_enabled": prompt_enabled,
		"telegram_configured": telegram_configured,
		"bale_configured": bale_configured,
		"telegram_linked": telegram_linked,
		"bale_linked": bale_linked,
		"dismissed": dismissed,
		"should_prompt": should_prompt,
	}


def set_messenger_link_prompt_dismissed(db: Session, user: User, dismissed: bool) -> Dict[str, Any]:
	user.messenger_link_prompt_dismissed = bool(dismissed)
	db.add(user)
	db.commit()
	db.refresh(user)
	return build_messenger_link_prompt(db, user)
