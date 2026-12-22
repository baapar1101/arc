from __future__ import annotations

from typing import Any, Dict
from datetime import datetime
from sqlalchemy.orm import Session
import logging

from app.services.messenger_ai_channel import (
	channel_for_platform,
	messenger_bot_command,
	session_repo_for_platform,
)
from app.services.messenger_bot_ux import (
	action_from_command,
	home_action_from_text,
	persist_messenger_locale,
)
from app.services.telegram_ai_chat_service import MessengerAIChatService, TelegramAIChatService
from adapters.db.repositories.user_repo import UserRepository
from adapters.db.repositories.support.ticket_repository import TicketRepository
from adapters.db.repositories.support.message_repository import MessageRepository
from app.core.auth_dependency import AuthContext
from app.core.i18n import get_translator
from app.services.messenger_operator.crm_callback_map import crm_callback_data_to_command
from app.services.messenger_operator.dispatch import dispatch_operator_messenger_message
from app.services.ai.prompt_service import get_prompt_by_key
from app.services.telegram_ai_chat_text import telegram_locale_from, tg_t

logger = logging.getLogger(__name__)


async def handle_telegram_message(
	message: Dict[str, Any],
	db: Session,
	telegram_provider: Any,
	*,
	session_repo: Any = None,
	chat_id_field: str = "telegram_chat_id",
	platform: str = "telegram",
) -> bool:
	"""پردازش پیام متنی از تلگرام یا بله."""
	chat = message.get("chat", {})
	chat_id = chat.get("id")
	text: str = (message.get("text") or message.get("caption") or "").strip()
	from app.services.messenger_ai_media import extract_messenger_media

	media = extract_messenger_media(message)
	
	logger.info(f"Processing {platform} message: chat_id={chat_id}, text={text[:50] if text else 'empty'}")
	
	if not chat_id or (not text and media is None):
		logger.warning(f"Invalid message: chat_id={chat_id}, text={text[:50] if text else 'empty'}")
		return False

	cfg = channel_for_platform(platform)
	user = get_user_by_messenger_chat_id(db, chat_id, chat_id_field or cfg.chat_id_field)
	locale = telegram_locale_from(message, user=user)
	tr = get_translator(locale)
	if not user:
		logger.warning(f"User not found for chat_id: {chat_id} ({platform})")
		telegram_provider.send_text(
			chat_id=chat_id,
			text=tr.t(cfg.not_linked_key, default=cfg.not_linked_default),
		)
		return False
	
	# ایجاد service
	try:
		service = MessengerAIChatService(
			db,
			user.id,
			chat_id,
			telegram_provider,
			locale=locale,
			session_repo=session_repo or session_repo_for_platform(db, platform),
			platform=platform,
		)
		user_context = service._create_auth_context()
		logger.info(f"Service created for user_id={user.id}, chat_id={chat_id}")
	except Exception as e:
		logger.error(f"Error creating service: {e}", exc_info=True)
		if chat_id:
			telegram_provider.send_text(
				chat_id=chat_id,
				text=tr.t("TG_SERVICE_CREATE_ERROR", default="❌ Could not create the service. Please try again.")
			)
		return False
	
	cmd = messenger_bot_command(text)
	action = action_from_command(cmd) or home_action_from_text(text, locale)
	if action:
		logger.info(f"Handling home action {action} for chat_id={chat_id}")
		return await dispatch_home_action(service, user_context, action, from_user=message.get("from"))
	
	if media is not None and media.kind in ("voice", "audio"):
		return await handle_voice_message(service, user_context, media, tr)
	if media is not None and media.kind in ("photo", "document_image", "document"):
		return await handle_invoice_photo(service, user_context, media, tr)

	# پردازش پیام متنی به عنوان سوال از AI
	logger.info(f"Processing AI message for chat_id={chat_id}, text={text[:50]}")
	try:
		result = await service.process_message(text, user_context)
		logger.info(f"process_message result for chat_id={chat_id}: {result}")
		return result
	except Exception as e:
		logger.error(f"Error in process_message: {e}", exc_info=True)
		if chat_id:
			telegram_provider.send_text(
				chat_id=chat_id,
				text=tr.t("TG_MESSAGE_PROCESS_ERROR", default="❌ Error processing your message. Please try again.")
			)
		return False


async def handle_telegram_callback_query(
	callback_query: Dict[str, Any],
	db: Session,
	telegram_provider: Any,
	*,
	session_repo: Any = None,
	chat_id_field: str = "telegram_chat_id",
	platform: str = "telegram",
) -> bool:
	"""پردازش Callback Query از دکمه‌ها"""
	msg = callback_query.get("message") or {}
	chat = msg.get("chat") or {}
	chat_id = chat.get("id")
	# اگر پیام حذف شده باشد، در چت خصوصی معمولاً chat_id == from.id است
	if chat_id is None:
		from_cb = callback_query.get("from") or {}
		chat_id = from_cb.get("id")
	callback_data = (callback_query.get("data") or "").strip()
	query_id = callback_query.get("id", "")
	
	if chat_id is None or not callback_data:
		return False

	try:
		chat_id = int(chat_id)
	except (TypeError, ValueError):
		return False

	cfg = channel_for_platform(platform)
	user = get_user_by_messenger_chat_id(db, chat_id, chat_id_field or cfg.chat_id_field)
	locale = telegram_locale_from(callback_query, user=user)
	tr = get_translator(locale)
	
	# پاسخ به callback query (برای حذف loading)
	telegram_provider.answer_callback_query(query_id)
	
	if not user:
		logger.warning(f"User not found for chat_id: {chat_id} ({platform})")
		return False
	
	service = MessengerAIChatService(
		db,
		user.id,
		chat_id,
		telegram_provider,
		locale=locale,
		session_repo=session_repo or session_repo_for_platform(db, platform),
		platform=platform,
	)
	user_context = service._create_auth_context()
	
	# تجزیه callback_data
	parts = callback_data.split(":")
	
	try:
		if parts[0] == "crm":
			cmd = crm_callback_data_to_command(parts[1:])
			if not cmd:
				return bool(
					service.telegram_provider.send_text(
						chat_id=chat_id, text=user_context.get_translator().t("TG_INVALID_BUTTON", default="This button is invalid or expired."), parse_mode=None
					)
				)

			def _crm_send(msg: str, inline_keyboard: Any = None) -> Any:
				rm = {"inline_keyboard": inline_keyboard} if inline_keyboard else None
				return telegram_provider.send_text(chat_id, msg, parse_mode=None, reply_markup=rm)

			return bool(
				dispatch_operator_messenger_message(
					db,
					platform=platform,
					message={"chat": {"id": chat_id}, "text": cmd, "from": callback_query.get("from")},
					send=_crm_send,
				)
			)
		if parts[0] == "ai":
			action = parts[1] if len(parts) > 1 else ""
			approval_id = parts[2] if len(parts) > 2 else ""
			if action == "approve":
				return await service.confirm_pending_write(
					approval_id, user_context, approved=True
				)
			if action == "reject":
				return await service.confirm_pending_write(
					approval_id, user_context, approved=False
				)
			logger.warning(f"Unknown ai callback_data: {callback_data}")
			return False
		if parts[0] == "menu":
			return await handle_menu_callback(service, user_context, parts[1:])
		elif parts[0] == "chat":
			return await handle_chat_callback(service, user_context, parts[1:])
		elif parts[0] == "plan":
			return await handle_plan_callback(service, user_context, parts[1:])
		elif parts[0] == "report":
			return await handle_report_callback(service, user_context, parts[1:])
		elif parts[0] == "ticket":
			return await handle_ticket_callback(service, user_context, parts[1:], db)
		elif parts[0] == "admin":
			return await handle_admin_callback(service, user_context, parts[1:], db)
		elif parts[0] == "back":
			return await handle_back_callback(service, user_context, parts[1:])
		elif parts[0] == "lang":
			return await handle_lang_callback(service, user_context, parts[1:], db)
		else:
			logger.warning(f"Unknown callback_data: {callback_data}")
			return False
	except Exception as e:
		logger.error(f"Error handling callback query: {e}", exc_info=True)
		return telegram_provider.send_text(
			chat_id=chat_id,
			text=tg_t(tr, "TG_REQUEST_ERROR", "❌ Error processing the request: {error}", error=str(e))
		)


async def dispatch_home_action(
	service: TelegramAIChatService,
	user_context: AuthContext,
	action: str,
	*,
	from_user: Any = None,
) -> bool:
	"""دستور اسلاش یا دکمهٔ پایین صفحه را به همان منوی اینلاین می‌برد."""
	if action in ("menu", "start"):
		return service.send_main_menu(user_context)
	if action == "help":
		return service.send_help(user_context)
	if action == "chat":
		return service.send_chat_menu(user_context)
	if action == "reports":
		return service.send_reports_menu(user_context)
	if action == "plans":
		return service.send_plans_menu(user_context)
	if action == "sessions":
		return service.send_sessions_menu(user_context)
	if action == "tickets":
		return await handle_menu_callback(service, user_context, ["tickets"])
	if action == "admin":
		return await handle_menu_callback(service, user_context, ["admin"])
	if action == "settings":
		return service.send_language_menu(user_context)
	if action == "crm":
		from app.services.messenger_operator.crm_web_chat_access import (
			user_has_crm_web_chat_messenger_access,
		)

		u = user_context.user
		if u is None or not user_has_crm_web_chat_messenger_access(service.db, u):
			return bool(
				service.telegram_provider.send_text(
					chat_id=service.chat_id,
					text=user_context.get_translator().t(
						"TG_NO_ACCESS",
						default="❌ You do not have access to this section.",
					),
				)
			)

		def _crm_send(msg: str, inline_keyboard: Any = None) -> Any:
			rm = {"inline_keyboard": inline_keyboard} if inline_keyboard else None
			return service.telegram_provider.send_text(
				service.chat_id, msg, parse_mode=None, reply_markup=rm
			)

		return bool(
			dispatch_operator_messenger_message(
				service.db,
				platform=service.platform,
				message={
					"chat": {"id": service.chat_id},
					"text": "/crmchat",
					"from": from_user or {},
				},
				send=_crm_send,
			)
		)
	return False


async def handle_lang_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str],
	db: Session,
) -> bool:
	if not parts:
		return service.send_language_menu(user_context)
	loc = persist_messenger_locale(user_context.user, parts[0])
	try:
		db.add(user_context.user)
		db.commit()
	except Exception:
		logger.exception("persist messenger_locale failed")
	service.locale = loc
	user_context = service._create_auth_context()
	service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=user_context.get_translator().t("TG_LANG_SET", default="✅ Language updated."),
	)
	return service.send_main_menu(user_context)


async def handle_menu_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str]
) -> bool:
	"""پردازش callback منو"""
	if not parts:
		return False
	
	menu_type = parts[0]
	
	if menu_type == "main":
		return service.send_main_menu(user_context)
	elif menu_type == "chat":
		return service.send_chat_menu(user_context)
	elif menu_type == "sessions":
		return service.send_sessions_menu(user_context)
	elif menu_type == "tickets":
		# بررسی دسترسی
		if not user_context.can_access_support_operator():
			return service.telegram_provider.send_text(
				chat_id=service.chat_id,
				text=user_context.get_translator().t("TG_NO_ACCESS", default="❌ You do not have access to this section.")
			)
		return await send_tickets_menu(service, user_context)
	elif menu_type == "admin":
		# بررسی دسترسی
		if not user_context.is_superadmin():
			return service.telegram_provider.send_text(
				chat_id=service.chat_id,
				text=user_context.get_translator().t("TG_NO_ACCESS", default="❌ You do not have access to this section.")
			)
		return send_admin_menu(service, user_context)
	elif menu_type == "reports":
		return service.send_reports_menu(user_context)
	elif menu_type == "plans":
		return service.send_plans_menu(user_context)
	elif menu_type == "settings":
		return service.send_language_menu(user_context)
	elif menu_type == "help":
		return service.send_help(user_context)
	
	return False


async def handle_chat_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str]
) -> bool:
	"""پردازش callback گفت‌وگو"""
	if not parts:
		return False
	
	action = parts[0]
	
	if action == "business" and len(parts) > 1:
		business_id = int(parts[1])
		return service.handle_business_selection(business_id, user_context)
	elif action == "new":
		return service.send_chat_menu(user_context)
	elif action == "session" and len(parts) > 1:
		session_id = int(parts[1])
		return await handle_session_selection(service, user_context, session_id)
	elif action == "ask":
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_TYPE_QUESTION", default="Please type your question:")
		)
	
	return False


async def handle_ticket_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str],
	db: Session
) -> bool:
	"""پردازش callback تیکت"""
	# بررسی دسترسی
	if not user_context.can_access_support_operator():
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_NO_ACCESS", default="❌ You do not have access to this section.")
		)
	
	if len(parts) < 2:
		return False
	
	ticket_id = int(parts[1])
	
	if len(parts) == 2:
		# مشاهده تیکت
		return await send_ticket_details(service, user_context, ticket_id, db)
	elif len(parts) == 3:
		action = parts[2]
		if action == "suggest_reply":
			return await handle_suggest_reply(service, user_context, ticket_id, db)
		elif action == "auto_reply":
			return await handle_auto_reply(service, user_context, ticket_id, db)
	
	return False


async def handle_admin_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str],
	db: Session
) -> bool:
	"""پردازش callback مدیریت"""
	# بررسی دسترسی
	if not user_context.is_superadmin():
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_NO_ACCESS", default="❌ You do not have access to this section.")
		)
	
	if not parts:
		return False
	
	action = parts[0]
	
	if action == "stats":
		return await send_admin_stats(service, user_context, db)
	
	return False


async def handle_back_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str]
) -> bool:
	"""پردازش callback بازگشت"""
	if not parts:
		return False
	
	back_to = parts[0]
	
	if back_to == "main":
		return service.send_main_menu(user_context)
	elif back_to == "chat":
		return service.send_chat_menu(user_context)
	elif back_to == "tickets":
		return await send_tickets_menu(service, user_context)
	elif back_to == "admin":
		return await send_admin_menu(service, user_context)
	elif back_to == "reports":
		return service.send_reports_menu(user_context)
	elif back_to == "plans":
		return service.send_plans_menu(user_context)
	elif back_to == "settings":
		return service.send_language_menu(user_context)
	
	return False


async def handle_plan_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str],
) -> bool:
	from app.services.messenger_ai_plans import period_from_token

	if not parts:
		return service.send_plans_menu(user_context)
	try:
		plan_id = int(parts[0])
	except (TypeError, ValueError):
		return False
	if len(parts) == 1:
		return service.send_plan_periods(user_context, plan_id)
	period = period_from_token(parts[1])
	if not period:
		return False
	return service.confirm_plan_subscribe(user_context, plan_id, period)


async def handle_report_callback(
	service: TelegramAIChatService,
	user_context: AuthContext,
	parts: list[str],
) -> bool:
	if not parts:
		return service.send_reports_menu(user_context)
	return service.send_period_report(user_context, parts[0])


async def handle_voice_message(
	service: TelegramAIChatService,
	user_context: AuthContext,
	media: Any,
	tr,
) -> bool:
	from app.services.messenger_ai_media import download_bot_file
	from app.services.messenger_ai_voice import transcribe_messenger_audio

	active = service._require_active_session(user_context)
	if active is None:
		return True
	try:
		data, _path = download_bot_file(service.telegram_provider, media.file_id)
	except Exception as e:
		logger.error("messenger voice download failed: %s", e, exc_info=True)
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tr.t("TG_MEDIA_FAILED", default="❌ Could not download the file. Please try again."),
		)
	try:
		result = await transcribe_messenger_audio(
			service.db,
			int(active.business_id),
			data,
			language=service.locale,
		)
	except Exception as e:
		logger.error("messenger voice stt failed: %s", e, exc_info=True)
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tr.t("TG_VOICE_FAILED", default="❌ Could not transcribe the voice message. Please type instead."),
		)
	text = (result.text or "").strip()
	if media.caption:
		text = f"{media.caption}\n{text}".strip() if text else media.caption
	if not text:
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tr.t("TG_VOICE_EMPTY", default="❌ I could not hear any words in that voice message."),
		)
	return await service.process_message(text, user_context)


async def handle_invoice_photo(
	service: TelegramAIChatService,
	user_context: AuthContext,
	media: Any,
	tr,
) -> bool:
	import base64

	from app.services.messenger_ai_media import download_bot_file, guess_image_mime

	active = service._require_active_session(user_context)
	if active is None:
		return True
	try:
		data, _path = download_bot_file(service.telegram_provider, media.file_id)
	except Exception as e:
		logger.error("messenger photo download failed: %s", e, exc_info=True)
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tr.t("TG_MEDIA_FAILED", default="❌ Could not download the file. Please try again."),
		)
	caption = (media.caption or "").strip() or "—"
	filename = (getattr(media, "filename", None) or "").strip() or "attachment"
	prompt = tg_t(
		tr,
		"TG_PHOTO_HINT",
		"The user sent a photo or file of an invoice or receipt.\n"
		"Caption: {caption}\n"
		"Filename: {filename}\n\n"
		"Read the attachment and extract counterparty, date, line items (name, qty, unit price), "
		"totals, and sales vs purchase. Then use invoice tools. "
		"Follow the session execution policy for writes; do not invent extra confirmation steps.",
		caption=caption,
		filename=filename,
	)
	b64 = base64.b64encode(data).decode("ascii")
	if media.kind == "document":
		mime = str(media.mime or "application/octet-stream")
		llm_content = [
			{"type": "text", "text": prompt},
			{"type": "file", "file": {"filename": filename, "mime": mime, "data": b64}},
		]
	else:
		mime = guess_image_mime(media)
		llm_content = [
			{"type": "text", "text": prompt},
			{"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
		]
	return await service.process_message(
		prompt,
		user_context,
		llm_content=llm_content,
		estimated_tokens=2500,
	)


def get_user_by_messenger_chat_id(db: Session, chat_id: int | None, chat_id_field: str = "telegram_chat_id"):
	"""پیدا کردن کاربر از chat_id تلگرام یا بله."""
	from sqlalchemy import select
	from adapters.db.models.user import User

	if chat_id is None:
		return None
	try:
		cid = int(chat_id)
	except (TypeError, ValueError):
		return None

	column = getattr(User, chat_id_field, None)
	if column is None:
		return None
	return db.execute(select(User).where(column == cid)).scalars().first()


def get_user_by_telegram_chat_id(db: Session, chat_id: int | None):
	"""پیدا کردن کاربر از chat_id تلگرام"""
	return get_user_by_messenger_chat_id(db, chat_id, "telegram_chat_id")


async def handle_messenger_message(
	message: Dict[str, Any],
	db: Session,
	provider: Any,
	*,
	platform: str = "telegram",
) -> bool:
	cfg = channel_for_platform(platform)
	return await handle_telegram_message(
		message,
		db,
		provider,
		chat_id_field=cfg.chat_id_field,
		platform=platform,
	)


async def handle_messenger_callback_query(
	callback_query: Dict[str, Any],
	db: Session,
	provider: Any,
	*,
	platform: str = "telegram",
) -> bool:
	cfg = channel_for_platform(platform)
	return await handle_telegram_callback_query(
		callback_query,
		db,
		provider,
		chat_id_field=cfg.chat_id_field,
		platform=platform,
	)


async def handle_bale_message(message: Dict[str, Any], db: Session, provider: Any) -> bool:
	return await handle_messenger_message(message, db, provider, platform="bale")


async def handle_bale_callback_query(callback_query: Dict[str, Any], db: Session, provider: Any) -> bool:
	return await handle_messenger_callback_query(callback_query, db, provider, platform="bale")


async def send_tickets_menu(
	service: TelegramAIChatService,
	user_context: AuthContext
) -> bool:
	"""ارسال منوی تیکت‌ها"""
	from adapters.api.v1.schemas import QueryInfo
	
	ticket_repo = TicketRepository(service.db)
	query_info = QueryInfo(skip=0, take=20, filters=None, sort_by="last_message_at", sort_desc=True)
	tickets, total = ticket_repo.get_operator_tickets(query_info)
	
	if not tickets:
		buttons = [
			[{"text": user_context.get_translator().t("TG_REFRESH", default="🔄 Refresh"), "callback_data": "menu:tickets"}],
			[{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": "back:main"}]
		]
		keyboard = service._build_inline_keyboard(buttons)
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_NO_OPEN_TICKETS", default="There are no open tickets."),
			reply_markup=keyboard
		)
	
	buttons: list[list[dict[str, str]]] = []
	
	# دکمه‌های تیکت‌ها (3 در هر ردیف)
	for i in range(0, min(len(tickets), 9), 3):  # حداکثر 9 تیکت
		row: list[dict[str, str]] = []
		for j in range(3):
			if i + j < len(tickets):
				ticket = tickets[i + j]
				priority_emoji = _get_priority_emoji(ticket.priority.name if ticket.priority else "medium")
				row.append({
					"text": f"{priority_emoji} #{ticket.id}",
					"callback_data": f"ticket:{ticket.id}"
				})
		if row:
			buttons.append(row)
	
	buttons.append([{"text": user_context.get_translator().t("TG_REFRESH", default="🔄 Refresh"), "callback_data": "menu:tickets"}])
	buttons.append([{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": "back:main"}])
	
	keyboard = service._build_inline_keyboard(buttons)
	
	text = tg_t(user_context.get_translator(), "TG_OPEN_TICKETS", "Open tickets ({total}):", total=total) + "\n\n"
	for ticket in tickets[:9]:
		priority_emoji = _get_priority_emoji(ticket.priority.name if ticket.priority else "medium")
		text += f"{priority_emoji} #{ticket.id} - {ticket.title}\n"
	
	return service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=text,
		reply_markup=keyboard
	)


async def send_ticket_details(
	service: TelegramAIChatService,
	user_context: AuthContext,
	ticket_id: int,
	db: Session
) -> bool:
	"""ارسال جزئیات تیکت"""
	ticket_repo = TicketRepository(db)
	ticket = ticket_repo.get_operator_ticket_with_details(ticket_id)
	
	if not ticket:
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_TICKET_NOT_FOUND", default="❌ Ticket not found.")
		)
	
	priority_emoji = _get_priority_emoji(ticket.priority.name if ticket.priority else "medium")
	user_name = f"{ticket.user.first_name or ''} {ticket.user.last_name or ''}".strip() if ticket.user else user_context.get_translator().t("TG_UNKNOWN", default="Unknown")
	
	unknown = user_context.get_translator().t("TG_UNKNOWN", default="Unknown")
	text = tg_t(
		user_context.get_translator(),
		"TG_TICKET_DETAILS",
		"Ticket #{id}:\n\n👤 User: {user}\n📌 Subject: {subject}\n{emoji} Priority: {priority}\n📅 Date: {date}\n\n📝 Description:\n{description}",
		id=ticket.id,
		user=user_name,
		subject=ticket.title,
		emoji=priority_emoji,
		priority=ticket.priority.name if ticket.priority else unknown,
		date=ticket.created_at.strftime("%Y/%m/%d %H:%M") if ticket.created_at else unknown,
		description=ticket.description[:500] + ("..." if len(ticket.description) > 500 else ""),
	)
	
	buttons = [
		[{"text": user_context.get_translator().t("TG_SUGGEST_REPLY", default="🤖 AI suggested reply"), "callback_data": f"ticket:{ticket_id}:suggest_reply"}],
		[{"text": user_context.get_translator().t("TG_AUTO_REPLY", default="✉️ AI auto-reply"), "callback_data": f"ticket:{ticket_id}:auto_reply"}],
		[{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": "back:tickets"}]
	]
	keyboard = service._build_inline_keyboard(buttons)
	
	return service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=text,
		reply_markup=keyboard
	)


async def handle_suggest_reply(
	service: TelegramAIChatService,
	user_context: AuthContext,
	ticket_id: int,
	db: Session
) -> bool:
	"""پیشنهاد پاسخ AI برای تیکت"""
	from adapters.db.repositories.support.ticket_repository import TicketRepository
	from adapters.db.repositories.support.message_repository import MessageRepository
	from app.services.ai.ai_service import AIService
	from app.core.responses import ApiError
	
	# ارسال پیام "در حال پردازش..."
	service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=user_context.get_translator().t("TG_FETCHING_SUGGESTION", default="⏳ Getting an AI suggested reply...")
	)
	
	try:
		ticket_repo = TicketRepository(db)
		ticket = ticket_repo.get_operator_ticket_with_details(ticket_id)
		
		if not ticket:
			return service.telegram_provider.send_text(
				chat_id=service.chat_id,
				text=user_context.get_translator().t("TG_TICKET_NOT_FOUND", default="❌ Ticket not found.")
			)
		
		# دریافت تاریخچه تیکت
		ticket_messages = ticket.messages if ticket.messages else []
		
		# ساخت context برای AI
		context_messages = []
		for msg in ticket_messages:
			sender_type_str = msg.sender_type.value if hasattr(msg.sender_type, 'value') else str(msg.sender_type)
			context_messages.append({
				"role": "user" if sender_type_str == "user" else "assistant",
				"content": msg.content
			})
		
		# ایجاد AI Service
		# توجه: برای اپراتورها نیازی به business_id نیست چون دسترسی سیستمی دارند
		ai_service = AIService(db, user_context)
		ai_service.ensure_availability_or_raise(estimated_tokens=1500)
		
		user_name = f"{ticket.user.first_name or ''} {ticket.user.last_name or ''}".strip()
		system_prompt = get_prompt_by_key(
			db,
			"support.ticket_suggest.system",
			{
				"user_name": user_name,
				"ticket_title": ticket.title,
				"category": ticket.category.name if ticket.category else user_context.get_translator().t("TG_UNKNOWN", default="Unknown"),
				"priority": ticket.priority.name if ticket.priority else user_context.get_translator().t("TG_UNKNOWN", default="Unknown"),
			},
		)
		
		ai_messages = [
			{"role": "system", "content": system_prompt},
			*context_messages,
			{
				"role": "user",
				"content": get_prompt_by_key(
					db,
					"support.ticket_suggest.user",
					{"ticket_description": ticket.description},
				),
			},
		]
		
		response = await ai_service.chat_completion(ai_messages, use_function_calling=True)
		
		# بررسی سهمیه و شارژ
		usage = response.get("usage", {})
		input_tokens = usage.get("input_tokens", 0)
		output_tokens = usage.get("output_tokens", 0)
		
		charge_result = ai_service.check_quota_and_charge(
			input_tokens, output_tokens, usage=usage
		)
		
		# ثبت لاگ استفاده
		ai_service.log_usage(
			provider=ai_service.config.provider if ai_service.config else "openai",
			model=ai_service.config.model_name if ai_service.config else "gpt-4",
			input_tokens=input_tokens,
			output_tokens=output_tokens,
			cost=charge_result.get("cost", 0),
			payment_method=charge_result.get("payment_method", "free"),
			wallet_transaction_id=charge_result.get("wallet_transaction_id"),
			document_id=charge_result.get("document_id"),
			context={"ticket_id": ticket_id, "type": "suggest_reply"}
		)
		
		suggested_reply = response["message"]["content"]
		
		if not suggested_reply:
			return service.telegram_provider.send_text(
				chat_id=service.chat_id,
				text=user_context.get_translator().t("TG_NO_SUGGESTION", default="❌ No suggestion was received.")
			)
		
		# محدود کردن طول
		if len(suggested_reply) > 4000:
			suggested_reply = suggested_reply[:4000] + user_context.get_translator().t("TG_TRUNCATED", default="\n\n... (full text is available in the app)")
		
		buttons = [
			[{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": f"ticket:{ticket_id}"}]
		]
		keyboard = service._build_inline_keyboard(buttons)
		
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tg_t(user_context.get_translator(), "TG_SUGGESTION_BODY", "✅ Suggested reply:\n\n{text}", text=suggested_reply),
			reply_markup=keyboard
		)
	except Exception as e:
		logger.error(f"Error suggesting reply: {e}", exc_info=True)
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tg_t(user_context.get_translator(), "TG_SUGGEST_ERROR", "❌ Error getting the suggestion: {error}", error=str(e))
		)


async def handle_auto_reply(
	service: TelegramAIChatService,
	user_context: AuthContext,
	ticket_id: int,
	db: Session
) -> bool:
	"""پاسخ خودکار AI به تیکت"""
	from adapters.db.repositories.support.ticket_repository import TicketRepository
	from adapters.db.repositories.support.message_repository import MessageRepository
	from app.services.ai.ai_service import AIService
	from app.services.notification_service import NotificationService
	
	# ارسال پیام "در حال پردازش..."
	service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=user_context.get_translator().t("TG_SENDING_AUTO_REPLY", default="⏳ Sending the automatic reply...")
	)
	
	try:
		# دریافت پیشنهاد پاسخ (از handle_suggest_reply استفاده می‌کنیم)
		# اما این بار مستقیماً ارسال می‌کنیم
		ticket_repo = TicketRepository(db)
		ticket = ticket_repo.get_operator_ticket_with_details(ticket_id)
		
		if not ticket:
			return service.telegram_provider.send_text(
				chat_id=service.chat_id,
				text=user_context.get_translator().t("TG_TICKET_NOT_FOUND", default="❌ Ticket not found.")
			)
		
		# دریافت تاریخچه تیکت
		ticket_messages = ticket.messages if ticket.messages else []
		
		# ساخت context برای AI
		context_messages = []
		for msg in ticket_messages:
			sender_type_str = msg.sender_type.value if hasattr(msg.sender_type, 'value') else str(msg.sender_type)
			context_messages.append({
				"role": "user" if sender_type_str == "user" else "assistant",
				"content": msg.content
			})
		
		# ایجاد AI Service
		# توجه: برای اپراتورها نیازی به business_id نیست چون دسترسی سیستمی دارند
		ai_service = AIService(db, user_context)
		ai_service.ensure_availability_or_raise(estimated_tokens=1500)
		
		user_name = f"{ticket.user.first_name or ''} {ticket.user.last_name or ''}".strip()
		system_prompt = get_prompt_by_key(
			db,
			"support.ticket_suggest.system",
			{
				"user_name": user_name,
				"ticket_title": ticket.title,
				"category": ticket.category.name if ticket.category else user_context.get_translator().t("TG_UNKNOWN", default="Unknown"),
				"priority": ticket.priority.name if ticket.priority else user_context.get_translator().t("TG_UNKNOWN", default="Unknown"),
			},
		)
		
		ai_messages = [
			{"role": "system", "content": system_prompt},
			*context_messages,
			{
				"role": "user",
				"content": get_prompt_by_key(
					db,
					"support.ticket_suggest.user",
					{"ticket_description": ticket.description},
				),
			},
		]
		
		response = await ai_service.chat_completion(ai_messages, use_function_calling=True)
		
		# بررسی سهمیه و شارژ
		usage = response.get("usage", {})
		input_tokens = usage.get("input_tokens", 0)
		output_tokens = usage.get("output_tokens", 0)
		
		charge_result = ai_service.check_quota_and_charge(
			input_tokens, output_tokens, usage=usage
		)
		
		# ثبت لاگ استفاده
		ai_service.log_usage(
			provider=ai_service.config.provider if ai_service.config else "openai",
			model=ai_service.config.model_name if ai_service.config else "gpt-4",
			input_tokens=input_tokens,
			output_tokens=output_tokens,
			cost=charge_result.get("cost", 0),
			payment_method=charge_result.get("payment_method", "free"),
			wallet_transaction_id=charge_result.get("wallet_transaction_id"),
			document_id=charge_result.get("document_id"),
			context={"ticket_id": ticket_id, "type": "auto_reply"}
		)
		
		suggested_reply = response["message"]["content"]
		
		# ارسال پیام
		message_repo = MessageRepository(db)
		message = message_repo.create_message(
			ticket_id=ticket_id,
			sender_id=user_context.get_user_id(),
			sender_type="operator",
			content=suggested_reply,
			is_internal=False
		)
		
		# تخصیص تیکت به اپراتور (اگر هنوز تخصیص نشده)
		if ticket and not ticket.assigned_operator_id:
			ticket_repo.assign_ticket(ticket_id, user_context.get_user_id())
		
		db.commit()

		if ticket and message:
			try:
				from app.services.support.support_mail_outbound import fanout_ticket_message

				fanout_ticket_message(db, ticket, message, auto_reply=False)
			except Exception:
				logger.exception("email fan-out failed for telegram auto-reply ticket %s", ticket_id)
		
		# ارسال ناتیفیکیشن به کاربر
		if ticket and ticket.user_id:
			try:
				notification_service = NotificationService(db)
				operator_name = f"{user_context.user.first_name or ''} {user_context.user.last_name or ''}".strip() or "اپراتور پشتیبانی"
				message_preview = suggested_reply[:200] + ("..." if len(suggested_reply) > 200 else "")
				
				from app.services.support.notification_helpers import support_notification_context

				context = support_notification_context({
					"subject": f"پاسخ جدید به تیکت #{ticket_id}",
					"message": f"اپراتور {operator_name} به تیکت شما پاسخ داد:\n\n{message_preview}",
					"ticket_title": ticket.title if hasattr(ticket, 'title') else "تیکت",
					"operator_name": operator_name,
					"message_preview": message_preview,
					"user_id": ticket.user_id,
				}, ticket_id)

				from app.services.support.support_mail_policy import ticket_user_notify_channels

				notification_service.send(
					user_id=ticket.user_id,
					event_key="support.operator_reply",
					context=context,
					preferred_channels=ticket_user_notify_channels(ticket),
					broadcast_mode=False
				)
			except Exception as e:
				logger.error(f"خطا در ارسال ناتیفیکیشن برای پاسخ AI به تیکت {ticket_id}: {e}")
		
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_AUTO_REPLY_SENT", default="✅ The AI reply was sent to the ticket.\nThe user was notified.")
		)
	except Exception as e:
		logger.error(f"Error auto replying: {e}", exc_info=True)
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=tg_t(user_context.get_translator(), "TG_SEND_REPLY_ERROR", "❌ Error sending the reply: {error}", error=str(e))
		)


async def send_admin_menu(
	service: TelegramAIChatService,
	user_context: AuthContext
) -> bool:
	"""ارسال منوی مدیریت"""
	buttons = [
		[{"text": user_context.get_translator().t("TG_SYSTEM_STATS", default="📊 System stats"), "callback_data": "admin:stats"}],
		[{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": "back:main"}]
	]
	keyboard = service._build_inline_keyboard(buttons)
	
	return service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=user_context.get_translator().t("TG_ADMIN_MENU", default="System admin:"),
		reply_markup=keyboard
	)


async def send_admin_stats(
	service: TelegramAIChatService,
	user_context: AuthContext,
	db: Session
) -> bool:
	"""ارسال آمار سیستم"""
	from sqlalchemy import func, select
	from adapters.db.models.user import User
	from adapters.db.models.support.ticket import Ticket
	from adapters.db.models.ai_usage_log import AIUsageLog
	
	# شمارش کاربران فعال
	active_users = db.execute(
		select(func.count(User.id)).where(User.is_active == True)  # noqa: E712
	).scalar() or 0
	
	# شمارش تیکت‌های باز
	open_tickets = db.execute(
		select(func.count(Ticket.id)).where(Ticket.status_id.is_(None))
	).scalar() or 0
	
	# استفاده AI (آخرین 30 روز)
	from datetime import timedelta
	thirty_days_ago = datetime.utcnow() - timedelta(days=30)
	ai_usage = db.execute(
		select(func.sum(AIUsageLog.input_tokens + AIUsageLog.output_tokens))
		.where(AIUsageLog.created_at >= thirty_days_ago)
	).scalar() or 0
	
	text = tg_t(
		user_context.get_translator(),
		"TG_ADMIN_STATS",
		"📊 System stats:\n\n👥 Active users: {users}\n🎫 Open tickets: {tickets}\n🤖 AI usage (30 days): {usage} tokens",
		users=active_users,
		tickets=open_tickets,
		usage=f"{ai_usage:,}",
	)
	
	buttons = [
		[{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": "back:admin"}]
	]
	keyboard = service._build_inline_keyboard(buttons)
	
	return service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=text,
		reply_markup=keyboard
	)


async def handle_session_selection(
	service: TelegramAIChatService,
	user_context: AuthContext,
	session_id: int
) -> bool:
	"""مدیریت انتخاب جلسه"""
	ai_session = service.ai_chat_repo.get_by_id(session_id)
	if not ai_session:
		return service.telegram_provider.send_text(
			chat_id=service.chat_id,
			text=user_context.get_translator().t("TG_SESSION_NOT_FOUND", default="❌ Session not found.")
		)
	
	# به‌روزرسانی جلسه تلگرام
	service.session_repo.create_or_update_session(
		user_id=service.user_id,
		chat_id=service.chat_id,
		session_id=session_id,
		business_id=ai_session.business_id
	)
	
	# دریافت آخرین پیام‌ها
	messages = service.ai_message_repo.get_session_messages(session_id, limit=5)
	
	tr = user_context.get_translator()
	text = tg_t(tr, "TG_SESSION_SELECTED", "✅ Session '{title}' selected.\n\n", title=ai_session.title)
	if messages:
		text += tr.t("TG_LAST_MESSAGES", default="Latest messages:") + "\n"
		for msg in messages[-3:]:
			role = tr.t("TG_YOU", default="You") if msg.role == "user" else "AI"
			content = msg.content[:100] + "..." if len(msg.content) > 100 else msg.content
			text += f"\n{role}: {content}\n"
	
	buttons = [
		[{"text": user_context.get_translator().t("TG_CONTINUE_CHAT", default="💬 Continue chat"), "callback_data": "chat:ask"}],
		[{"text": user_context.get_translator().t("TG_BACK", default="⬅️ Back"), "callback_data": "back:chat"}]
	]
	keyboard = service._build_inline_keyboard(buttons)
	
	return service.telegram_provider.send_text(
		chat_id=service.chat_id,
		text=text,
		reply_markup=keyboard
	)


def _get_priority_emoji(priority: str) -> str:
	"""تبدیل اولویت به emoji"""
	priority_map = {
		"high": "🔴",
		"medium": "🟡",
		"low": "🟢"
	}
	return priority_map.get(priority.lower(), "⚪")

