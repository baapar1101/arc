from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime
from sqlalchemy.orm import Session
import logging

from app.core.auth_dependency import AuthContext
from app.services.ai.ai_service import AIService
from app.services.ai.ai_content_sanitize import sanitize_assistant_content
from app.core.json_safe import json_dumps_safe
from adapters.db.repositories.ai_chat_repository import AIChatSessionRepository, AIChatMessageRepository
from adapters.db.repositories.business_repo import BusinessRepository
from adapters.db.repositories.business_permission_repo import BusinessPermissionRepository
from app.services.business_service import get_user_businesses
from app.services.messenger_operator.crm_web_chat_access import user_has_crm_web_chat_messenger_access

from app.core.i18n import canonical_locale, get_translator
from app.services.messenger_bot_ux import (
	MESSENGER_DEFAULT_LOCALE,
	home_reply_keyboard,
	language_inline_keyboard,
)
from app.services.messenger_ai_channel import (
	channel_for_platform,
	send_messenger_typing,
	session_repo_for_platform,
)
from app.services.telegram_ai_chat_text import (
	TELEGRAM_LEGACY_CHAT_TITLE_TOKEN,
	TELEGRAM_NEW_CHAT_TITLE_TOKEN,
	split_messenger_text,
	telegram_approval_hint,
	telegram_approval_inline_rows,
	tg_t,
)
from app.services.ai.ai_write_guard import extract_pending_approval_ops

logger = logging.getLogger(__name__)


class MessengerAIChatService:
	"""چت AI روی ربات پلتفرم (تلگرام یا بله) — همان AIService و گیت اشتراک."""
	
	def __init__(
		self,
		db: Session,
		user_id: int,
		chat_id: int,
		telegram_provider: Any,
		locale: str | None = None,
		session_repo: Any = None,
		platform: str = "telegram",
	):
		self.db = db
		self.user_id = user_id
		self.chat_id = chat_id
		self.platform = platform or "telegram"
		self.telegram_provider = telegram_provider
		self.provider = telegram_provider
		self.locale = canonical_locale(locale) or MESSENGER_DEFAULT_LOCALE
		self.ai_channel = channel_for_platform(self.platform).ai_channel
		self.session_repo = session_repo or session_repo_for_platform(db, self.platform)
		self.ai_chat_repo = AIChatSessionRepository(db)
		self.ai_message_repo = AIChatMessageRepository(db)
		self.business_repo = BusinessRepository(db)
		self.permission_repo = BusinessPermissionRepository(db)
	
	def _create_auth_context(self) -> AuthContext:
		"""ایجاد AuthContext برای کاربر"""
		from adapters.db.repositories.user_repo import UserRepository
		user_repo = UserRepository(self.db)
		user = user_repo.get_by_id(self.user_id)
		if not user:
			raise ValueError(f"User {self.user_id} not found")
		
		from app.core.auth_dependency import AuthContext
		# برای تلگرام، api_key_id را 0 می‌گذاریم (نشان می‌دهد از طریق تلگرام است)
		return AuthContext(
			db=self.db,
			user=user,
			api_key_id=0,
			language=self.locale,
			calendar_type="gregorian",
		)

	def _t(self, key: str, default: str, **kwargs: Any) -> str:
		return tg_t(get_translator(self.locale), key, default, **kwargs)
	
	def _build_inline_keyboard(self, buttons: List[List[Dict[str, str]]]) -> Dict[str, Any]:
		"""ساخت Inline Keyboard از لیست دکمه‌ها"""
		return {"inline_keyboard": buttons}
	
	def send_main_menu(self, user_context: AuthContext) -> bool:
		"""ارسال منوی اصلی: اینلاین برای انتخاب + کیبورد پایین به‌عنوان میانبر پایدار."""
		buttons: List[List[Dict[str, str]]] = []
		
		# دکمه‌های عمومی
		buttons.append([{"text": self._t("TG_MENU_CHAT", "💬 Chat with AI"), "callback_data": "menu:chat"}])
		
		# دکمه تیکت‌ها (فقط برای اپراتورها)
		if user_context.can_access_support_operator():
			buttons.append([{"text": self._t("TG_MENU_TICKETS", "🎫 Support tickets"), "callback_data": "menu:tickets"}])

		# چت وب CRM (ویجت) — کاربران با مجوز پاسخ
		u = user_context.user
		has_crm = u is not None and user_has_crm_web_chat_messenger_access(self.db, u)
		if has_crm:
			buttons.append([{"text": self._t("TG_MENU_CRM_WEB", "🖥 CRM web chat"), "callback_data": "crm:start"}])

		# دکمه مدیریت (فقط برای SuperAdmin)
		if user_context.is_superadmin():
			buttons.append([{"text": self._t("TG_MENU_ADMIN", "👥 System admin"), "callback_data": "menu:admin"}])
		
		buttons.append([{"text": self._t("TG_MENU_REPORTS", "📊 Quick reports"), "callback_data": "menu:reports"}])
		buttons.append([{"text": self._t("TG_MENU_PLANS", "💳 AI plans"), "callback_data": "menu:plans"}])
		# دکمه جلسات
		buttons.append([{"text": self._t("TG_MENU_SESSIONS", "📋 My sessions"), "callback_data": "menu:sessions"}])
		buttons.append(
			[
				{"text": self._t("TG_MENU_SETTINGS", "🌐 Language"), "callback_data": "menu:settings"},
				{"text": self._t("TG_MENU_HELP", "❓ Help"), "callback_data": "menu:help"},
			]
		)
		
		keyboard = self._build_inline_keyboard(buttons)
		ok_inline = bool(
			self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t(
					"TG_MAIN_MENU",
					"Main menu:\n\nUse the buttons, the bar below, or /help.",
				),
				reply_markup=keyboard,
			)
		)
		ok_bar = bool(
			self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_HOME_BAR", "Shortcuts:"),
				reply_markup=home_reply_keyboard(
					self.locale,
					has_crm=has_crm,
					has_tickets=bool(user_context.can_access_support_operator()),
					has_admin=bool(user_context.is_superadmin()),
				),
			)
		)
		return ok_inline or ok_bar

	def send_language_menu(self, user_context: AuthContext) -> bool:
		return bool(
			self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_LANG_PICK", "Choose the bot language:"),
				reply_markup=language_inline_keyboard(self.locale),
			)
		)

	def send_help(self, user_context: AuthContext) -> bool:
		from app.services.messenger_bot_ux import help_text

		return bool(
			self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=help_text(self.locale),
			)
		)
	
	def send_chat_menu(self, user_context: AuthContext) -> bool:
		"""ارسال منوی انتخاب کسب‌وکار برای گفت‌وگو"""
		# دریافت کسب‌وکارهای کاربر
		query_info = {"skip": 0, "take": 100}
		businesses_result = get_user_businesses(self.db, self.user_id, query_info)
		businesses = businesses_result.get("items", [])
		
		buttons: List[List[Dict[str, str]]] = []
		
		# دکمه‌های کسب‌وکارها (حداکثر 2 در هر ردیف)
		for i in range(0, len(businesses), 2):
			row: List[Dict[str, str]] = []
			for j in range(2):
				if i + j < len(businesses):
					business = businesses[i + j]
					business_name = business.get("name") or self._t("TG_BUSINESS_N", "Business {id}", id=business.get("id"))
					# محدود کردن طول نام برای دکمه
					if len(business_name) > 20:
						business_name = business_name[:17] + "..."
					row.append({
						"text": f"🏢 {business_name}",
						"callback_data": f"chat:business:{business.get('id')}"
					})
			if row:
				buttons.append(row)
		
		buttons.append([{"text": self._t("TG_NEW_CHAT", "➕ New chat"), "callback_data": "chat:new"}])
		buttons.append([{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}])
		
		keyboard = self._build_inline_keyboard(buttons)
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=self._t("TG_SELECT_BUSINESS", "Please select your business:"),
			reply_markup=keyboard
		)
	
	def send_sessions_menu(self, user_context: AuthContext) -> bool:
		"""ارسال منوی جلسات"""
		sessions = self.session_repo.get_user_sessions(self.user_id, self.chat_id, limit=10)
		
		if not sessions:
			buttons = [
				[{"text": self._t("TG_NEW_CHAT", "➕ New chat"), "callback_data": "chat:new"}],
				[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}]
			]
			keyboard = self._build_inline_keyboard(buttons)
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_NO_SESSIONS", "There are no sessions. Tap below to start a new chat:"),
				reply_markup=keyboard
			)
		
		buttons: List[List[Dict[str, str]]] = []
		
		# دکمه‌های جلسات (3 در هر ردیف)
		for i in range(0, len(sessions), 3):
			row: List[Dict[str, str]] = []
			for j in range(3):
				if i + j < len(sessions):
					session = sessions[i + j]
					session_id = session.session_id or 0
					emoji = "1️⃣" if j == 0 else ("2️⃣" if j == 1 else "3️⃣")
					row.append({
						"text": f"{emoji}",
						"callback_data": f"chat:session:{session_id}"
					})
			if row:
				buttons.append(row)
		
		buttons.append([{"text": self._t("TG_NEW_CHAT", "➕ New chat"), "callback_data": "chat:new"}])
		buttons.append([{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}])
		
		keyboard = self._build_inline_keyboard(buttons)
		
		# ساخت متن لیست جلسات
		sessions_text = self._t("TG_ACTIVE_SESSIONS", "Your active sessions:") + "\n\n"
		for idx, session in enumerate(sessions[:10], 1):
			title = self._t("TG_NEW_CHAT_TITLE", "New chat")
			if session.session_id:
				ai_session = self.ai_chat_repo.get_by_id(session.session_id)
				if ai_session:
					title = ai_session.title
			sessions_text += f"{idx}. {title}\n"
		
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=sessions_text,
			reply_markup=keyboard
		)
	
	def handle_business_selection(self, business_id: int, user_context: AuthContext) -> bool:
		"""مدیریت انتخاب کسب‌وکار"""
		# بررسی دسترسی به کسب‌وکار
		business = self.business_repo.get_by_id(business_id)
		if not business:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_BUSINESS_NOT_FOUND", "❌ Business not found.")
			)
		
		# بررسی دسترسی کاربر
		if business.owner_id != self.user_id:
			permission = self.permission_repo.get_by_user_and_business(self.user_id, business_id)
			if not permission:
				return self.telegram_provider.send_text(
					chat_id=self.chat_id,
					text=self._t("TG_NO_BUSINESS_ACCESS", "❌ You do not have access to this business.")
				)
		
		# دریافت یا ایجاد جلسه AI
		ai_sessions = self.ai_chat_repo.get_user_sessions(
			user_id=self.user_id,
			business_id=business_id,
			limit=1
		)
		
		if ai_sessions:
			ai_session = ai_sessions[0]
		else:
			# ایجاد جلسه جدید
			from adapters.db.models.ai_chat_session import AIChatSession
			ai_session = AIChatSession(
				user_id=self.user_id,
				business_id=business_id,
				title=TELEGRAM_NEW_CHAT_TITLE_TOKEN
			)
			self.db.add(ai_session)
			self.db.commit()
			self.db.refresh(ai_session)
		
		# ایجاد یا به‌روزرسانی جلسه تلگرام
		telegram_session = self.session_repo.create_or_update_session(
			user_id=self.user_id,
			chat_id=self.chat_id,
			session_id=ai_session.id,
			business_id=business_id
		)
		
		# ارسال پیام تایید
		buttons = [
			[{"text": self._t("TG_ASK_QUESTION", "💬 Ask a question"), "callback_data": "chat:ask"}],
			[{"text": self._t("TG_MENU_REPORTS", "📊 Quick reports"), "callback_data": "menu:reports"}],
			[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:chat"}]
		]
		keyboard = self._build_inline_keyboard(buttons)
		
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=self._t("TG_CHAT_STARTED", "✅ Chat with {name} started.\n\nHow can I help?", name=business.name),
			reply_markup=keyboard
		)
	
	def _auth_for_business(self, user_context: AuthContext, business_id: int) -> AuthContext:
		return AuthContext(
			db=self.db,
			user=user_context.user,
			api_key_id=user_context.api_key_id,
			language=user_context.language or self.locale,
			calendar_type=getattr(user_context, "calendar_type", "gregorian") or "gregorian",
			business_id=int(business_id),
		)

	def _require_active_session(self, user_context: AuthContext):
		active_session = self.session_repo.get_active_session(self.user_id, self.chat_id)
		if not active_session or not active_session.session_id or not active_session.business_id:
			self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_SELECT_BUSINESS_FIRST", "❌ Select a business first."),
				reply_markup=self._build_inline_keyboard([
					[{"text": self._t("TG_CHOOSE_BUSINESS", "🏢 Choose business"), "callback_data": "menu:chat"}]
				]),
			)
			return None
		return active_session

	async def process_message(
		self,
		text: str,
		user_context: AuthContext,
		*,
		llm_content: Any = None,
		estimated_tokens: int | None = None,
	) -> bool:
		"""پردازش پیام متنی و ارسال به AI"""
		# دریافت جلسه فعال
		active_session = self.session_repo.get_active_session(self.user_id, self.chat_id)
		if not active_session or not active_session.session_id:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_SELECT_BUSINESS_FIRST", "❌ Select a business first."),
				reply_markup=self._build_inline_keyboard([
					[{"text": self._t("TG_CHOOSE_BUSINESS", "🏢 Choose business"), "callback_data": "menu:chat"}]
				])
			)
		
		# بررسی اجباری business_id (چون کیف پول‌ها business-specific هستند)
		if not active_session.business_id:
			logger.warning(f"Session without business_id for user {self.user_id}, chat {self.chat_id}")
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_INVALID_BUSINESS", "❌ The selected business is invalid. Please choose a business again."),
				reply_markup=self._build_inline_keyboard([
					[{"text": self._t("TG_CHOOSE_BUSINESS", "🏢 Choose business"), "callback_data": "menu:chat"}]
				])
			)
		
		# ایجاد AI Service یکبار
		ai_service = AIService(self.db, user_context, active_session.business_id)
		
		# چک اعتبار قبل از ارسال (بدون try-except گسترده)
		token_guess = estimated_tokens if estimated_tokens is not None else max(len(text) * 2, 80)
		availability = ai_service.check_availability(estimated_tokens=token_guess)
		
		if not availability["can_use"]:
			return self._send_availability_error(availability)
		
		send_messenger_typing(self.telegram_provider, self.chat_id)
		
		try:
			
			# دریافت پیام‌های قبلی
			previous_messages = self.ai_message_repo.get_session_messages(
				active_session.session_id,
				limit=50
			)
			
			# ساخت messages برای AI
			messages = []
			for msg in previous_messages:
				messages.append({
					"role": msg.role if isinstance(msg.role, str) else getattr(msg.role, "value", msg.role),
					"content": msg.content
				})
			
			# اضافه کردن پیام جدید
			messages.append({
				"role": "user",
				"content": llm_content if llm_content is not None else text,
			})
			
			# ذخیره پیام کاربر
			from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
			user_message = AIChatMessage(
				session_id=active_session.session_id,
				role=MessageRole.USER.value,
				content=text,
				tokens_used=0
			)
			self.db.add(user_message)
			self.db.commit()
			self.db.refresh(user_message)
			
			# ارسال به AI (async)
			response = await ai_service.chat_completion(
				messages=messages,
				use_function_calling=True,
				session_business_id=active_session.business_id,
				session_id=active_session.session_id,
				execution_mode="supervised",
				approve_writes=False,
				channel=self.ai_channel,
			)
			
			# بررسی سهمیه و شارژ
			usage = response.get("usage", {})
			input_tokens = usage.get("input_tokens", 0)
			output_tokens = usage.get("output_tokens", 0)
			
			charge_result = ai_service.check_quota_and_charge(
				input_tokens, output_tokens, usage=usage
			)

			assistant_content = sanitize_assistant_content(
				response["message"]["content"] or ""
			)
			if response.get("awaiting_approval"):
				assistant_content = (assistant_content or "").rstrip() + telegram_approval_hint(get_translator(self.locale))

			# ذخیره پاسخ AI
			assistant_message = AIChatMessage(
				session_id=active_session.session_id,
				role=MessageRole.ASSISTANT.value,
				content=assistant_content,
				tokens_used=input_tokens + output_tokens,
				function_calls=json_dumps_safe(response.get("_function_calls"))
				if response.get("_function_calls")
				else None,
				function_results=json_dumps_safe(response.get("_function_results"))
				if response.get("_function_results")
				else None,
			)
			self.db.add(assistant_message)
			
			# ثبت لاگ استفاده
			ai_service.log_usage(
				provider=ai_service.config.provider if ai_service.config else "openai",
				model=ai_service.config.model_name if ai_service.config else "gpt-4",
				input_tokens=input_tokens,
				output_tokens=output_tokens,
				cost=charge_result.get("cost", 0),
				payment_method=charge_result.get("payment_method", "free"),
				wallet_transaction_id=charge_result.get("wallet_transaction_id"),
				document_id=charge_result.get("document_id")
			)
			
			# به‌روزرسانی زمان جلسه
			ai_session = self.ai_chat_repo.get_by_id(active_session.session_id)
			if ai_session:
				ai_session.updated_at = datetime.utcnow()
				# اگر عنوان پیش‌فرض است و این اولین پیام است، عنوان هوشمند بساز
				if ai_session.title in (TELEGRAM_NEW_CHAT_TITLE_TOKEN, TELEGRAM_LEGACY_CHAT_TITLE_TOKEN):
					generated_title = await ai_service.generate_chat_title(text)
					if generated_title:
						ai_session.title = generated_title[:80]
			
			self.db.commit()

			from app.services.ai.ai_memory_hooks import schedule_memory_update_after_chat

			if active_session.business_id:
				schedule_memory_update_after_chat(
					active_session.session_id,
					int(active_session.business_id),
					user_context,
				)

			# ارسال پاسخ (صفحه‌بندی به‌جای برش ۴۰۰۰ کاراکتر)
			chunks = split_messenger_text(assistant_content)
			pending_ops = extract_pending_approval_ops(
				response.get("_function_results")
			)
			buttons = telegram_approval_inline_rows(pending_ops, tr=get_translator(self.locale))
			buttons.extend(
				[
					[{"text": self._t("TG_ANOTHER_QUESTION", "💬 Another question"), "callback_data": "chat:ask"}],
					[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:chat"}],
				]
			)
			keyboard = self._build_inline_keyboard(buttons)
			sent_ok = True
			for index, chunk in enumerate(chunks):
				ok = self.telegram_provider.send_text(
					chat_id=self.chat_id,
					text=chunk,
					parse_mode=None,
					reply_markup=keyboard if index == len(chunks) - 1 else None,
				)
				sent_ok = sent_ok and bool(ok)
			return sent_ok
			
		except Exception as e:
			logger.error(f"Error processing AI message: {e}", exc_info=True)
			
			# بررسی نوع خطا و نمایش پیام مناسب
			error_message = self._t("TG_PROCESS_ERROR", "❌ Error processing the message")
			from app.core.responses import ApiError
			
			if isinstance(e, ApiError):
				error_code = e.error_code
				
				if error_code == "NO_ACTIVE_SUBSCRIPTION":
					error_message = self._t(
						"TG_NO_SUBSCRIPTION",
						"❌ You do not have an active subscription.\n\nChoose a plan in the app to use AI.",
					)
				
				elif error_code == "QUOTA_EXCEEDED":
					extra_data = getattr(e, 'extra_data', {})
					tokens_used = extra_data.get('tokens_used', 0)
					tokens_limit = extra_data.get('tokens_limit', 0)
					error_message = self._t(
						"TG_QUOTA_EXCEEDED",
						"⚠️ Your quota is used up.\n\nUsed: {used}\nLimit: {limit}",
						used=f"{tokens_used:,}",
						limit=f"{tokens_limit:,}",
					)
				
				elif error_code == "INSUFFICIENT_FUNDS":
					extra_data = getattr(e, 'extra_data', {})
					wallet = extra_data.get('wallet', {})
					balance = wallet.get('balance', 0)
					estimated_cost = wallet.get('estimated_cost', 0)
					error_message = self._t(
						"TG_INSUFFICIENT_FUNDS",
						"💰 Insufficient wallet balance.\n\nCurrent balance: {balance}\nEstimated cost: {cost}",
						balance=f"{balance:,.0f}",
						cost=f"{estimated_cost:,.0f}",
					)
				
				else:
					error_message = self._t("TG_ERROR_WITH_MSG", "❌ Error: {message}", message=e.message)
			else:
				error_message = self._t("TG_PROCESS_ERROR_DETAIL", "❌ Error processing the message: {error}", error=str(e))
			
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=error_message
			)

	async def confirm_pending_write(
		self,
		approval_id: str,
		user_context: AuthContext,
		*,
		approved: bool,
	) -> bool:
		"""تأیید یا رد کارت نوشتن از دکمهٔ inline تلگرام (CHN-01)."""
		aid = (approval_id or "").strip()
		if not aid:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_INVALID_APPROVAL_ID", "❌ Invalid approval id."),
			)

		active_session = self.session_repo.get_active_session(self.user_id, self.chat_id)
		if not active_session or not active_session.session_id or not active_session.business_id:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_SELECT_BUSINESS_FIRST", "❌ Select a business first."),
				reply_markup=self._build_inline_keyboard([
					[{"text": self._t("TG_CHOOSE_BUSINESS", "🏢 Choose business"), "callback_data": "menu:chat"}]
				]),
			)

		if not approved:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_OPERATION_REJECTED", "The operation was rejected. Nothing was changed."),
				reply_markup=self._build_inline_keyboard([
					[{"text": self._t("TG_ANOTHER_QUESTION", "💬 Another question"), "callback_data": "chat:ask"}],
					[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:chat"}],
				]),
			)

		from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
		import json

		last_assistant = (
			self.db.query(AIChatMessage)
			.filter(
				AIChatMessage.session_id == active_session.session_id,
				AIChatMessage.role == MessageRole.ASSISTANT.value,
			)
			.order_by(AIChatMessage.created_at.desc())
			.first()
		)
		if not last_assistant or not last_assistant.function_results:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_APPROVAL_EXPIRED", "❌ This approval card has expired. Send the request again."),
			)
		try:
			stored = json.loads(last_assistant.function_results)
		except (TypeError, ValueError, json.JSONDecodeError):
			stored = {}
		matched = [
			op
			for op in extract_pending_approval_ops(stored)
			if str(op.get("approval_id") or "") == aid
		]
		if not matched:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_APPROVAL_INVALID", "❌ This approval is no longer valid."),
			)

		send_messenger_typing(self.telegram_provider, self.chat_id)
		confirm_text = "The user approved the operation from Telegram. Execute the approved operation."
		previous_messages = self.ai_message_repo.get_session_messages(
			active_session.session_id,
			limit=50,
		)
		messages = []
		for msg in previous_messages:
			messages.append({
				"role": msg.role if isinstance(msg.role, str) else getattr(msg.role, "value", msg.role),
				"content": msg.content,
			})
		messages.append({"role": "user", "content": confirm_text})

		user_message = AIChatMessage(
			session_id=active_session.session_id,
			role=MessageRole.USER.value,
			content=confirm_text,
			tokens_used=0,
		)
		self.db.add(user_message)
		self.db.commit()

		ai_service = AIService(self.db, user_context, active_session.business_id)
		availability = ai_service.check_availability(estimated_tokens=400)
		if not availability["can_use"]:
			return self._send_availability_error(availability)

		try:
			response = await ai_service.chat_completion(
				messages=messages,
				use_function_calling=True,
				session_business_id=active_session.business_id,
				session_id=active_session.session_id,
				execution_mode="supervised",
				approve_writes=True,
				approved_write_calls=matched,
				channel=self.ai_channel,
			)
			usage = response.get("usage") or {}
			input_tokens = usage.get("input_tokens", 0)
			output_tokens = usage.get("output_tokens", 0)
			charge_result = ai_service.check_quota_and_charge(
				input_tokens, output_tokens, usage=usage
			)
			assistant_content = sanitize_assistant_content(
				response["message"]["content"] or ""
			)
			assistant_message = AIChatMessage(
				session_id=active_session.session_id,
				role=MessageRole.ASSISTANT.value,
				content=assistant_content,
				tokens_used=input_tokens + output_tokens,
				function_calls=json_dumps_safe(response.get("_function_calls"))
				if response.get("_function_calls")
				else None,
				function_results=json_dumps_safe(response.get("_function_results"))
				if response.get("_function_results")
				else None,
			)
			self.db.add(assistant_message)
			ai_service.log_usage(
				provider=ai_service.config.provider if ai_service.config else "openai",
				model=ai_service.config.model_name if ai_service.config else "gpt-4",
				input_tokens=input_tokens,
				output_tokens=output_tokens,
				cost=charge_result.get("cost", 0),
				payment_method=charge_result.get("payment_method", "free"),
				wallet_transaction_id=charge_result.get("wallet_transaction_id"),
				document_id=charge_result.get("document_id"),
			)
			self.db.commit()
			from app.services.ai.ai_memory_hooks import schedule_memory_update_after_chat

			if active_session.business_id:
				schedule_memory_update_after_chat(
					active_session.session_id,
					int(active_session.business_id),
					user_context,
				)
			chunks = split_messenger_text(assistant_content)
			keyboard = self._build_inline_keyboard([
				[{"text": self._t("TG_ANOTHER_QUESTION", "💬 Another question"), "callback_data": "chat:ask"}],
				[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:chat"}],
			])
			sent_ok = True
			for index, chunk in enumerate(chunks):
				ok = self.telegram_provider.send_text(
					chat_id=self.chat_id,
					text=chunk,
					parse_mode=None,
					reply_markup=keyboard if index == len(chunks) - 1 else None,
				)
				sent_ok = sent_ok and bool(ok)
			return sent_ok
		except Exception as e:
			logger.error(f"Error confirming telegram write: {e}", exc_info=True)
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_APPROVAL_EXEC_ERROR", "❌ Could not run the approved operation. Please try again."),
			)
	
	def _send_availability_error(self, availability: Dict[str, Any]) -> bool:
		"""ارسال پیام خطای عدم امکان استفاده از AI"""
		reason = availability.get("reason")
		details = availability.get("details", {})
		message = details.get("message") or self._t("TG_UNKNOWN_ERROR", "Unknown error")
		suggestions = details.get("suggestions", [])
		
		if reason == "NO_ACTIVE_SUBSCRIPTION":
			text = self._t(
				"TG_NO_SUBSCRIPTION",
				"❌ You do not have an active subscription.\n\nChoose a plan below or from the app.",
			)
		
		elif reason == "QUOTA_EXCEEDED":
			subscription = details.get("subscription", {})
			tokens_used = subscription.get("tokens_used", 0)
			tokens_limit = subscription.get("tokens_limit", 0)
			text = self._t(
				"TG_QUOTA_EXCEEDED",
				"⚠️ Your quota is used up.\n\nUsed: {used}\nLimit: {limit}",
				used=f"{tokens_used:,}",
				limit=f"{tokens_limit:,}",
			)
		
		elif reason == "INSUFFICIENT_FUNDS":
			wallet = details.get("wallet", {})
			balance = wallet.get("balance", 0)
			estimated_cost = wallet.get("estimated_cost", 0)
			text = self._t(
				"TG_INSUFFICIENT_FUNDS",
				"💰 Insufficient wallet balance.\n\nCurrent balance: {balance}\nEstimated cost: {cost}",
				balance=f"{balance:,.0f}",
				cost=f"{estimated_cost:,.0f}",
			)
		
		else:
			text = self._t("TG_GENERIC_ERROR", "❌ {message}", message=message)
			if suggestions:
				text += "\n\n" + "\n".join(f"• {s}" for s in suggestions)
		
		buttons = []
		if reason in ("NO_ACTIVE_SUBSCRIPTION", "QUOTA_EXCEEDED"):
			buttons.append([{"text": self._t("TG_CHOOSE_PLAN", "💳 Choose a plan"), "callback_data": "menu:plans"}])
		buttons.append([{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}])
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=text,
			reply_markup=self._build_inline_keyboard(buttons),
		)

	def send_plans_menu(self, user_context: AuthContext) -> bool:
		from app.services.messenger_ai_plans import can_subscribe_ai_plan, format_plan_line, list_plans_for_user

		active = self._require_active_session(user_context)
		if active is None:
			return True
		biz_ctx = self._auth_for_business(user_context, int(active.business_id))
		if not can_subscribe_ai_plan(biz_ctx, int(active.business_id)):
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_NO_ACCESS", "❌ You do not have access to this section."),
			)
		payload = list_plans_for_user(self.db, self.user_id, int(active.business_id))
		plans = payload.get("plans") or []
		current_id = payload.get("current_plan_id")
		if not plans:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_NO_PLANS", "No AI plans are available right now."),
				reply_markup=self._build_inline_keyboard([
					[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}]
				]),
			)
		lines = [self._t("TG_PLANS_MENU", "AI plans:")]
		if current_id:
			lines.append(self._t("TG_PLAN_CURRENT", "Current plan id: {id}", id=current_id))
		else:
			lines.append(self._t("TG_PLAN_NONE_CURRENT", "No active plan for this business."))
		lines.append("")
		buttons: List[List[Dict[str, str]]] = []
		for plan in plans[:8]:
			lines.append(format_plan_line(plan, current_id=current_id))
			pid = plan.get("id")
			name = str(plan.get("name") or plan.get("code") or pid)
			if len(name) > 28:
				name = name[:25] + "..."
			if pid is not None:
				buttons.append([{"text": f"💳 {name}", "callback_data": f"plan:{int(pid)}"}])
		buttons.append([{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}])
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text="\n".join(lines)[:3500],
			reply_markup=self._build_inline_keyboard(buttons),
		)

	def send_plan_periods(self, user_context: AuthContext, plan_id: int) -> bool:
		from adapters.db.repositories.ai_plan_repository import AIPlanRepository
		from app.services.messenger_ai_plans import can_subscribe_ai_plan, plan_period_amount

		active = self._require_active_session(user_context)
		if active is None:
			return True
		biz_ctx = self._auth_for_business(user_context, int(active.business_id))
		if not can_subscribe_ai_plan(biz_ctx, int(active.business_id)):
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_NO_ACCESS", "❌ You do not have access to this section."),
			)
		plan = AIPlanRepository(self.db).get_by_id(int(plan_id))
		if not plan or not plan.is_active:
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_NO_PLANS", "No AI plans are available right now."),
			)
		monthly = plan_period_amount(plan, "monthly")
		yearly = plan_period_amount(plan, "yearly")
		text = self._t(
			"TG_PLAN_CONFIRM",
			"Plan: {name}\n\nChoose the billing period. Paid plans are charged from the business wallet.",
			name=plan.name,
		)
		buttons = [
			[{"text": self._t("TG_PLAN_MONTHLY", "📅 Monthly ({amount})", amount=f"{monthly:,.0f}"), "callback_data": f"plan:{plan.id}:m"}],
			[{"text": self._t("TG_PLAN_YEARLY", "📅 Yearly ({amount})", amount=f"{yearly:,.0f}"), "callback_data": f"plan:{plan.id}:y"}],
			[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "menu:plans"}],
		]
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=text,
			reply_markup=self._build_inline_keyboard(buttons),
		)

	def confirm_plan_subscribe(self, user_context: AuthContext, plan_id: int, period: str) -> bool:
		from app.core.responses import ApiError
		from app.services.messenger_ai_plans import can_subscribe_ai_plan, subscribe_plan_for_messenger

		active = self._require_active_session(user_context)
		if active is None:
			return True
		biz_ctx = self._auth_for_business(user_context, int(active.business_id))
		if not can_subscribe_ai_plan(biz_ctx, int(active.business_id)):
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_NO_ACCESS", "❌ You do not have access to this section."),
			)
		try:
			result = subscribe_plan_for_messenger(
				self.db,
				user_id=self.user_id,
				business_id=int(active.business_id),
				plan_id=int(plan_id),
				period=period,
			)
		except ApiError as e:
			if e.error_code in ("INSUFFICIENT_FUNDS", "WALLET_INSUFFICIENT"):
				return self.telegram_provider.send_text(
					chat_id=self.chat_id,
					text=self._t(
						"TG_INSUFFICIENT_FUNDS",
						"💰 Insufficient wallet balance.\n\nCurrent balance: {balance}\nEstimated cost: {cost}",
						balance="—",
						cost="—",
					),
				)
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_ERROR_WITH_MSG", "❌ Error: {message}", message=e.message),
			)
		except Exception as e:
			logger.error("messenger plan subscribe failed: %s", e, exc_info=True)
			return self.telegram_provider.send_text(
				chat_id=self.chat_id,
				text=self._t("TG_PROCESS_ERROR", "❌ Error processing the message"),
			)
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=self._t(
				"TG_PLAN_CONFIRMED",
				"✅ Plan {name} ({period}) is active.",
				name=result.get("plan_name") or plan_id,
				period=period,
			),
			reply_markup=self._build_inline_keyboard([
				[{"text": self._t("TG_ASK_QUESTION", "💬 Ask a question"), "callback_data": "chat:ask"}],
				[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}],
			]),
		)

	def send_reports_menu(self, user_context: AuthContext) -> bool:
		if self._require_active_session(user_context) is None:
			return True
		keyboard = self._build_inline_keyboard([
			[{"text": self._t("TG_REPORT_TODAY", "📅 Today"), "callback_data": "report:today"}],
			[{"text": self._t("TG_REPORT_WEEK", "📆 This week"), "callback_data": "report:week"}],
			[{"text": self._t("TG_REPORT_MONTH", "📆 This month"), "callback_data": "report:month"}],
			[{"text": self._t("TG_REPORT_YEAR", "📆 This year"), "callback_data": "report:year"}],
			[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "back:main"}],
		])
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=self._t("TG_REPORTS_MENU", "Quick reports:"),
			reply_markup=keyboard,
		)

	def send_period_report(self, user_context: AuthContext, period: str) -> bool:
		from app.services.messenger_ai_reports import REPORT_PERIODS, build_quick_report, format_quick_report

		active = self._require_active_session(user_context)
		if active is None:
			return True
		key = (period or "").strip().lower()
		if key not in REPORT_PERIODS:
			key = "today"
		biz_ctx = self._auth_for_business(user_context, int(active.business_id))
		send_messenger_typing(self.telegram_provider, self.chat_id)
		data = build_quick_report(self.db, int(active.business_id), key, biz_ctx)
		labels = {
			"today": self._t("TG_REPORT_TODAY", "📅 Today"),
			"week": self._t("TG_REPORT_WEEK", "📆 This week"),
			"month": self._t("TG_REPORT_MONTH", "📆 This month"),
			"year": self._t("TG_REPORT_YEAR", "📆 This year"),
		}
		title = self._t("TG_REPORT_HEADER", "📊 Report — {period}", period=labels.get(key, key))
		body = format_quick_report(data, title=title)
		if not data.get("has_any"):
			body = self._t("TG_REPORT_NONE", "{title}\n\nNo report data for this period (or no access).", title=title)
		return self.telegram_provider.send_text(
			chat_id=self.chat_id,
			text=body,
			reply_markup=self._build_inline_keyboard([
				[{"text": self._t("TG_REPORT_MORE", "📋 Ask AI for details"), "callback_data": "chat:ask"}],
				[{"text": self._t("TG_BACK", "⬅️ Back"), "callback_data": "menu:reports"}],
			]),
		)


TelegramAIChatService = MessengerAIChatService

