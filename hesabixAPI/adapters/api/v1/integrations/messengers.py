from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from adapters.db.session import get_db
from adapters.db.repositories.user_repo import UserRepository
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.responses import success_response
from app.services.messenger_link_prompt import (
	build_messenger_link_prompt,
	set_messenger_link_prompt_dismissed,
)

router = APIRouter(prefix="/integrations/messengers", tags=["integrations.messengers"])


class MessengerLinkPromptDismissPayload(BaseModel):
	dismissed: bool


def _current_user_row(db: Session, ctx: AuthContext):
	user = UserRepository(db).db.get(UserRepository(db).model_class, ctx.get_user_id())
	if user is None:
		raise HTTPException(status_code=404, detail="User not found")
	return user


@router.get(
	"/link-prompt",
	summary="وضعیت دیالوگ اتصال تلگرام و بله",
	description="وضعیت حساب شخصی است و در MCP ثبت نشده.",
)
def get_link_prompt(
	request: Request,
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	user = _current_user_row(db, ctx)
	return success_response(build_messenger_link_prompt(db, user), request)


@router.put(
	"/link-prompt",
	summary="خاموش یا روشن کردن دیالوگ اتصال تلگرام و بله",
	description="ترجیح شخصی کاربر است و در MCP ثبت نشده.",
)
def put_link_prompt(
	payload: MessengerLinkPromptDismissPayload,
	request: Request,
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	user = _current_user_row(db, ctx)
	data = set_messenger_link_prompt_dismissed(db, user, payload.dismissed)
	return success_response(data, request)
