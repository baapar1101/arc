# noqa: D100
"""هندلر فلو چت وب CRM در تلگرام/بله."""
from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from adapters.db.models.crm_chat import CrmChatConversation
from adapters.db.models.user import User
from app.services import crm_chat_service as chat_svc
from app.services.async_isolated import run_coroutine_isolated
from app.services.messenger_operator.crm_web_chat_access import (
	iter_messenger_crm_business_page,
	user_can_reply_crm_web_chat,
)
from adapters.db.models.messenger_operator_session import MessengerOperatorSession
from app.services.messenger_operator.session_store import (
	FLOW_CRM_WEB_CHAT,
	MODE_BROWSING,
	MODE_IN_CONVERSATION,
	MODE_READY,
	MODE_SELECT_BUSINESS,
	MODE_IDLE,
	ctx_get,
	ctx_set,
	get_or_create_session,
	reset_session,
	touch_session,
)
from app.services.messenger_ai_channel import messenger_bot_command
from app.services.messenger_bot_ux import action_from_command, home_action_from_text
from app.services.messenger_operator.i18n import bind_messenger_locale, reset_messenger_locale, t

logger = logging.getLogger(__name__)

LIST_PAGE_SIZE = 7
MESSAGES_CHUNK = 15
SEND_CHUNK = 3500
BIZ_PICK_PAGE = 10

# امضای send: (text: str, inline_keyboard: Optional[list[list[dict]]] = None)
MessengerSend = Callable[..., Any]


def _chunk_send(send: MessengerSend, text: str, inline_keyboard: Optional[List[List[Dict[str, str]]]] = None) -> None:
	body = text or ""
	if not body:
		if inline_keyboard:
			send("▫️", inline_keyboard=inline_keyboard)
		return
	while len(body) > SEND_CHUNK:
		part = body[:SEND_CHUNK]
		body = body[SEND_CHUNK:]
		send(part)
	send(body, inline_keyboard=inline_keyboard)


def _kb_nav_common() -> List[List[Dict[str, str]]]:
	return [
		[{"text": t("CRM_BTN_LIST", "📋 Conversations"), "callback_data": "crm:list"}, {"text": t("CRM_BTN_START", "▶️ Start web chat"), "callback_data": "crm:start"}],
		[{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}, {"text": t("CRM_BTN_STATUS", "📌 Status"), "callback_data": "crm:stat"}],
	]


def _kb_in_conversation() -> List[List[Dict[str, str]]]:
	return [
		[{"text": t("CRM_BTN_MORE_HISTORY", "📜 More history"), "callback_data": "crm:hist"}, {"text": t("CRM_BTN_LEAVE", "✖️ Leave conversation"), "callback_data": "crm:cancel"}],
		[{"text": t("CRM_BTN_LIST", "📋 Conversations"), "callback_data": "crm:list"}],
	]


def _kb_superadmin_hint() -> List[List[Dict[str, str]]]:
	return [
		[{"text": t("CRM_BTN_PICK_BUSINESS", "🏢 Choose business"), "callback_data": "crm:pb:0"}],
		[{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}, {"text": t("CRM_BTN_STATUS", "📌 Status"), "callback_data": "crm:stat"}],
	]


def _truncate_btn_label(s: str, max_len: int = 28) -> str:
	t = (s or "").strip()
	if len(t) <= max_len:
		return t or "—"
	return t[: max_len - 1] + "…"


class CrmWebChatMessengerFlow:
	"""دستورات و حالت‌های گفت‌وگوی چت وب از پیام‌رسان."""

	flow_key = FLOW_CRM_WEB_CHAT

	def handle(
		self,
		db: Session,
		user: User,
		platform: str,
		text_raw: str,
		send: MessengerSend,
		raw_message: Optional[Dict[str, Any]] = None,
	) -> bool:
		token = bind_messenger_locale(raw_message, getattr(user, "messenger_locale", None))
		try:
			return self._handle_bound(db, user, platform, text_raw, send, raw_message)
		finally:
			reset_messenger_locale(token)

	def _handle_bound(
		self,
		db: Session,
		user: User,
		platform: str,
		text_raw: str,
		send: MessengerSend,
		raw_message: Optional[Dict[str, Any]],
	) -> bool:
		text = (text_raw or "").strip()
		sess = get_or_create_session(db, user.id, platform)
		if sess.flow_key != self.flow_key:
			sess.flow_key = self.flow_key
			touch_session(db, sess)

		if not text and raw_message and (
			raw_message.get("photo")
			or raw_message.get("document")
			or raw_message.get("voice")
			or raw_message.get("audio")
		):
			if sess.mode == MODE_IN_CONVERSATION:
				_chunk_send(
					send,
					t("CRM_TEXT_ONLY", "Only text replies are supported for now."),
					inline_keyboard=_kb_in_conversation(),
				)
				return True
			return False

		home_action = action_from_command(messenger_bot_command(text)) or home_action_from_text(text)
		if home_action:
			if sess.mode == MODE_IN_CONVERSATION:
				_chunk_send(
					send,
					t(
						"CRM_UNKNOWN_CMD_IN_CHAT",
						"Unknown command. To reply to the visitor, send text only (no /).\nUse the button or /cancel to leave the conversation.",
					),
					inline_keyboard=_kb_in_conversation(),
				)
				return True
			return False

		# میانبر عددی: در حالت انتخاب کسب‌وکار = /biz؛ در آماده/مرور = /open
		if text and text.isdigit() and not text.startswith("/"):
			if sess.mode == MODE_SELECT_BUSINESS:
				return self._handle_command(db, user, sess, f"/biz {text}", send)
			if sess.mode in (MODE_READY, MODE_BROWSING) and sess.business_id:
				return self._handle_command(db, user, sess, f"/open {text}", send)

		if text.startswith("/"):
			return self._handle_command(db, user, sess, text, send)

		if sess.mode == MODE_IN_CONVERSATION and sess.business_id and sess.active_conversation_id:
			return self._send_agent_reply(db, user, sess, text, send)

		return False

	def _handle_command(
		self,
		db: Session,
		user: User,
		sess: MessengerOperatorSession,
		text: str,
		send: MessengerSend,
	) -> bool:
		parts = text.split(maxsplit=1)
		cmd = messenger_bot_command(text) or parts[0].lower()
		arg = parts[1].strip() if len(parts) > 1 else ""

		if cmd in ("/crmhelp", "/چت_وب", "/crm_chat_help"):
			self._help(send)
			return True
		if cmd in ("/crmchat", "/crm"):
			self._cmd_crmchat(db, user, sess, send)
			return True
		if cmd == "/bizpick":
			if not arg.isdigit():
				self._send_business_picker(db, user, sess, send, offset=0)
				return True
			self._send_business_picker(db, user, sess, send, offset=int(arg))
			return True
		if cmd == "/biz":
			self._cmd_biz(db, user, sess, arg, send)
			return True
		if cmd == "/list":
			self._cmd_list(db, user, sess, send, reset_offset=True)
			return True
		if cmd == "/more":
			self._cmd_list(db, user, sess, send, reset_offset=False)
			return True
		if cmd == "/open":
			self._cmd_open(db, user, sess, arg, send)
			return True
		if cmd == "/history":
			self._cmd_history(db, user, sess, send)
			return True
		if cmd == "/cancel":
			self._cmd_cancel(db, sess, send)
			return True
		if cmd == "/exit":
			reset_session(db, sess, full=True)
			_chunk_send(
				send,
				t("CRM_SESSION_CLEARED", "Session cleared. Use Start web chat or /crmchat to begin again."),
				inline_keyboard=_kb_nav_common(),
			)
			return True
		if cmd == "/status":
			self._cmd_status(sess, send)
			return True

		if sess.mode == MODE_IN_CONVERSATION:
			_chunk_send(
				send,
				t(
					"CRM_UNKNOWN_CMD_IN_CHAT",
					"Unknown command. To reply to the visitor, send text only (no /).\nUse the button or /cancel to leave the conversation.",
				),
				inline_keyboard=_kb_in_conversation(),
			)
			return True
		return False

	def _help(self, send: MessengerSend) -> None:
		msg = t(
			"CRM_HELP",
			"🖥 CRM web chat (operator)\n\nUse the buttons, or these commands:\n\n/crmchat — start and pick a business\n/bizpick — business picker\n/biz id — pick a business by id\n/list — conversations\n/more — next page\n/open id — open a conversation\n/history — older messages\n/status — current status\n/cancel — leave conversation\n/exit — clear session\n/crmhelp — this help\n\n💡 In ready mode you can send just the conversation id.",
		)
		_chunk_send(send, msg, inline_keyboard=_kb_nav_common())

	def _send_business_picker(
		self,
		db: Session,
		user: User,
		sess: MessengerOperatorSession,
		send: MessengerSend,
		*,
		offset: int,
	) -> None:
		page_size = BIZ_PICK_PAGE
		items, has_more = iter_messenger_crm_business_page(db, user, offset=offset, limit=page_size)
		if not items:
			hint = t("CRM_NO_BUSINESSES", "There are no businesses to choose.") if offset == 0 else t("CRM_NO_MORE_PAGES", "There is no page here; go back to the start.")
			kb = [[{"text": t("CRM_BTN_FROM_START", "🔄 From the start"), "callback_data": "crm:pb:0"}], [{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}]]
			_chunk_send(send, hint, inline_keyboard=kb)
			return

		if len(items) == 1 and offset == 0:
			bid, name = items[0]
			sess.business_id = bid
			sess.mode = MODE_READY
			sess.active_conversation_id = None
			ctx_set(db, sess, {"list_offset": 0})
			kb = [
				[{"text": t("CRM_BTN_LIST", "📋 Conversations"), "callback_data": "crm:list"}],
				[{"text": t("CRM_BTN_CHANGE_BUSINESS", "🏢 Change business"), "callback_data": "crm:pb:0"}],
				[{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}, {"text": t("CRM_BTN_STATUS", "📌 Status"), "callback_data": "crm:stat"}],
				[{"text": t("CRM_BTN_CLEAR_SESSION", "🚪 Clear session"), "callback_data": "crm:exit"}],
			]
			_chunk_send(
				send,
				t("CRM_BUSINESS_READY", "Business: {name} (#{id})\nTap below to see conversations.", name=name, id=bid),
				inline_keyboard=kb,
			)
			return

		sess.mode = MODE_SELECT_BUSINESS
		sess.business_id = None
		sess.active_conversation_id = None
		ctx = ctx_get(sess)
		ctx["list_offset"] = 0
		ctx["biz_pick_offset"] = offset
		ctx_set(db, sess, ctx)

		header = t("CRM_PICK_BUSINESS_HEADER", "Businesses you can use for CRM web chat — tap one:")
		lines = [header, ""]
		buttons: List[List[Dict[str, str]]] = []
		for bid, name in items:
			lines.append(f"#{bid} — {name}")
			buttons.append(
				[{"text": f"🏢 {_truncate_btn_label(name)} (#{bid})", "callback_data": f"crm:biz:{bid}"}]
			)
		nav_row: List[Dict[str, str]] = []
		if offset > 0:
			prev_off = max(0, offset - page_size)
			nav_row.append({"text": t("CRM_BTN_PREV", "⏮ Previous"), "callback_data": f"crm:pb:{prev_off}"})
		if has_more:
			nav_row.append({"text": t("CRM_BTN_NEXT", "⏭ Next"), "callback_data": f"crm:pb:{offset + page_size}"})
		if nav_row:
			buttons.append(nav_row)
		buttons.append(
			[{"text": t("CRM_BTN_FROM_START", "🔄 From the start"), "callback_data": "crm:pb:0"}, {"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}]
		)
		_chunk_send(send, "\n".join(lines), inline_keyboard=buttons)

	def _cmd_crmchat(self, db: Session, user: User, sess: MessengerOperatorSession, send: MessengerSend) -> None:
		self._send_business_picker(db, user, sess, send, offset=0)

	def _cmd_biz(
		self,
		db: Session,
		user: User,
		sess: MessengerOperatorSession,
		arg: str,
		send: MessengerSend,
	) -> None:
		if not arg.isdigit():
			_chunk_send(
				send,
				t("CRM_BIZ_FORMAT", "Format: /biz business_id — or use Choose from list."),
				inline_keyboard=[
					[{"text": t("CRM_BTN_PICK_FROM_LIST", "🏢 Choose from list"), "callback_data": "crm:pb:0"}],
					[{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}],
				],
			)
			return
		bid = int(arg)
		if not user_can_reply_crm_web_chat(db, user, bid):
			_chunk_send(
				send,
				t("CRM_NO_REPLY_ACCESS", "You cannot reply to web chat for this business."),
				inline_keyboard=[
					[{"text": t("CRM_BTN_PICK_OTHER_BUSINESS", "🏢 Choose another business"), "callback_data": "crm:pb:0"}],
					[{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}],
				],
			)
			return
		sess.business_id = bid
		sess.mode = MODE_READY
		sess.active_conversation_id = None
		ctx_set(db, sess, {"list_offset": 0})
		kb = [
			[{"text": t("CRM_BTN_LIST", "📋 Conversations"), "callback_data": "crm:list"}],
			[{"text": t("CRM_BTN_CHANGE_BUSINESS", "🏢 Change business"), "callback_data": "crm:pb:0"}],
			[{"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}, {"text": t("CRM_BTN_STATUS", "📌 Status"), "callback_data": "crm:stat"}],
		]
		_chunk_send(
			send,
			t("CRM_BUSINESS_SELECTED", "Business #{id} selected.\nOpen conversations from the button or send /open id.", id=bid),
			inline_keyboard=kb,
		)

	def _cmd_list(
		self,
		db: Session,
		user: User,
		sess: MessengerOperatorSession,
		send: MessengerSend,
		*,
		reset_offset: bool,
	) -> None:
		if not sess.business_id:
			_chunk_send(send, t("CRM_START_FIRST", "Start web chat first (/crmchat) or choose a business."), inline_keyboard=_kb_nav_common())
			return
		if not user_can_reply_crm_web_chat(db, user, int(sess.business_id)):
			send(t("CRM_NO_ACCESS", "You do not have access."))
			return
		ctx = ctx_get(sess)
		offset = 0 if reset_offset else int(ctx.get("list_offset", 0))
		from app.services.crm_enterprise_service import acl_actor

		items, has_more = chat_svc.list_conversations_agent(
			db,
			int(sess.business_id),
			limit=LIST_PAGE_SIZE,
			offset=offset,
			search=None,
			ctx=acl_actor(db, int(user.id)),
		)
		if not items:
			send(t("CRM_NO_CONVERSATIONS", "There are no conversations."), inline_keyboard=_kb_nav_common())
			sess.mode = MODE_BROWSING
			touch_session(db, sess)
			return
		lines = [t("CRM_CONVERSATIONS_HEADER", "Conversations (from #{n}) — tap to open or send /open id:", n=offset + 1) + "\n"]
		buttons: List[List[Dict[str, str]]] = []
		for c in items:
			fn = (c.get("visitor_first_name") or "").strip()
			ln = (c.get("visitor_last_name") or "").strip()
			name = (fn + " " + ln).strip() or "—"
			st = c.get("status") or ""
			cid = c.get("id")
			lines.append(f"#{cid} — {name} — {st}")
			btn_label = f"#{cid} {_truncate_btn_label(name, 22)}"
			buttons.append([{"text": btn_label, "callback_data": f"crm:open:{cid}"}])
		nav_row: List[Dict[str, str]] = []
		if has_more:
			lines.append("\n" + t("CRM_MORE_PAGE_HINT", "Next page with More or /more"))
			ctx["list_offset"] = offset + LIST_PAGE_SIZE
			nav_row.append({"text": t("CRM_BTN_MORE", "⏭ More"), "callback_data": "crm:more"})
		else:
			ctx["list_offset"] = 0
			lines.append("\n" + t("CRM_LIST_END", "End of list. /list from the start"))
			nav_row.append({"text": t("CRM_BTN_FROM_START", "🔄 From the start"), "callback_data": "crm:list"})
		buttons.append(nav_row)
		buttons.append([{"text": t("CRM_BTN_STATUS", "📌 Status"), "callback_data": "crm:stat"}, {"text": t("CRM_BTN_HELP", "❓ Help"), "callback_data": "crm:help"}])
		sess.mode = MODE_BROWSING
		ctx_set(db, sess, ctx)
		_chunk_send(send, "\n".join(lines), inline_keyboard=buttons)

	def _cmd_open(
		self,
		db: Session,
		user: User,
		sess: MessengerOperatorSession,
		arg: str,
		send: MessengerSend,
	) -> None:
		if not sess.business_id:
			_chunk_send(send, t("CRM_PICK_BUSINESS_FIRST", "Choose a business first."), inline_keyboard=_kb_nav_common())
			return
		if not arg.isdigit():
			_chunk_send(send, t("CRM_OPEN_FORMAT", "Format: /open conversation_id, or send just the conversation number."), inline_keyboard=_kb_nav_common())
			return
		cid = int(arg)
		c = db.get(CrmChatConversation, cid)
		if not c or int(c.business_id) != int(sess.business_id):
			send(t("CRM_CONVERSATION_NOT_FOUND", "Conversation not found."), inline_keyboard=_kb_nav_common())
			return
		if not user_can_reply_crm_web_chat(db, user, int(sess.business_id)):
			send(t("CRM_NO_ACCESS", "You do not have access."))
			return
		sess.active_conversation_id = cid
		sess.mode = MODE_IN_CONVERSATION
		ctx = ctx_get(sess)
		ctx["history_before_id"] = None
		ctx_set(db, sess, ctx)
		items, _ = chat_svc.list_messages_agent(db, int(sess.business_id), cid, limit=MESSAGES_CHUNK, before_message_id=None)
		self._format_and_send_messages(send, items, title=t("CRM_CONVERSATION_TITLE", "Conversation #{id}", id=cid))
		if items:
			ids = [int(m["id"]) for m in items if m.get("id") is not None]
			if ids:
				ctx = ctx_get(sess)
				ctx["history_before_id"] = min(ids)
				ctx_set(db, sess, ctx)
		_chunk_send(
			send,
			t("CRM_REPLY_HINT", "To reply, send text (no /). Shortcuts: the buttons below."),
			inline_keyboard=_kb_in_conversation(),
		)

	def _cmd_history(self, db: Session, user: User, sess: MessengerOperatorSession, send: MessengerSend) -> None:
		if sess.mode != MODE_IN_CONVERSATION or not sess.business_id or not sess.active_conversation_id:
			_chunk_send(send, t("CRM_OPEN_FIRST", "Open a conversation first (/open or a button)."), inline_keyboard=_kb_nav_common())
			return
		ctx = ctx_get(sess)
		before_id = ctx.get("history_before_id")
		if not before_id:
			send(t("CRM_NO_MORE_HISTORY", "There is no more history."), inline_keyboard=_kb_in_conversation())
			return
		items, has_more = chat_svc.list_messages_agent(
			db,
			int(sess.business_id),
			int(sess.active_conversation_id),
			limit=MESSAGES_CHUNK,
			before_message_id=int(before_id),
		)
		if not items:
			send(t("CRM_NO_OLDER_MESSAGES", "There are no older messages."), inline_keyboard=_kb_in_conversation())
			return
		self._format_and_send_messages(send, items, title=t("CRM_OLDER_TITLE", "Older ↓"))
		ids = [int(m["id"]) for m in items if m.get("id") is not None]
		if ids:
			ctx["history_before_id"] = min(ids)
			ctx_set(db, sess, ctx)
		tail = t("CRM_HISTORY_START", "You reached the start of the conversation.") if not has_more else t("CRM_HISTORY_MORE", "Tap History again for more.")
		_chunk_send(send, tail, inline_keyboard=_kb_in_conversation())

	def _format_and_send_messages(self, send: MessengerSend, items: list, *, title: str) -> None:
		lines = [title, ""]
		for m in items:
			role = m.get("sender_role") or "?"
			label = t("CRM_VISITOR", "Visitor") if role == "visitor" else t("CRM_AGENT", "Agent")
			body = (m.get("body") or "").replace("\n", " ")
			if len(body) > 500:
				body = body[:497] + "..."
			mid = m.get("id")
			lines.append(f"[{label}] (#{mid}) {body}")
		_chunk_send(send, "\n".join(lines))

	def _cmd_cancel(self, db: Session, sess: MessengerOperatorSession, send: MessengerSend) -> None:
		sess.active_conversation_id = None
		sess.mode = MODE_READY if sess.business_id else MODE_IDLE
		ctx = ctx_get(sess)
		ctx.pop("history_before_id", None)
		ctx_set(db, sess, ctx)
		kb = _kb_nav_common() if sess.business_id else _kb_superadmin_hint()
		_chunk_send(
			send,
			t("CRM_LEFT_CONVERSATION", "You left the conversation. You can view the list or open another one."),
			inline_keyboard=kb,
		)

	def _cmd_status(self, sess: MessengerOperatorSession, send: MessengerSend) -> None:
		mode_fa = {
			MODE_IDLE: t("CRM_MODE_IDLE", "Ready to start"),
			MODE_SELECT_BUSINESS: t("CRM_MODE_SELECT_BUSINESS", "Waiting for a business"),
			MODE_READY: t("CRM_MODE_READY", "Business selected — ready to open a conversation"),
			MODE_BROWSING: t("CRM_MODE_BROWSING", "Browsing conversations"),
			MODE_IN_CONVERSATION: t("CRM_MODE_IN_CONVERSATION", "In a conversation — any text you send goes to the visitor"),
		}.get(sess.mode or "", sess.mode or "—")
		none_biz = t("CRM_NONE_SELECTED", "(not selected)")
		none_conv = t("CRM_NONE_OPEN", "(none)")
		lines = [
			t("CRM_STATUS_TITLE", "📌 CRM web chat status"),
			"",
			t("CRM_STATUS_MODE", "• Mode: {mode}", mode=mode_fa),
			t("CRM_STATUS_BUSINESS", "• Business id: {id}", id=sess.business_id or none_biz),
			t("CRM_STATUS_CONVERSATION", "• Open conversation: {id}", id=sess.active_conversation_id or none_conv),
			"",
			t("CRM_STATUS_FOOTER", "Use the buttons to continue."),
		]
		kb = _kb_in_conversation() if sess.mode == MODE_IN_CONVERSATION else _kb_nav_common()
		_chunk_send(send, "\n".join(lines), inline_keyboard=kb)

	def _send_agent_reply(
		self,
		db: Session,
		user: User,
		sess: MessengerOperatorSession,
		body: str,
		send: MessengerSend,
	) -> bool:
		if not body.strip():
			send(t("CRM_EMPTY_REPLY", "The reply text is empty."), inline_keyboard=_kb_in_conversation())
			return True
		bid = int(sess.business_id) if sess.business_id else None
		cid = int(sess.active_conversation_id) if sess.active_conversation_id else None
		if not bid or not cid:
			return False
		if not user_can_reply_crm_web_chat(db, user, bid):
			send(t("CRM_NO_ACCESS", "You do not have access."), inline_keyboard=_kb_in_conversation())
			return True

		async def _run():
			return await chat_svc.post_agent_message(
				db,
				business_id=bid,
				conversation_id=cid,
				body=body.strip(),
				user_id=int(user.id),
				file_storage_id=None,
				fire_workflow_trigger_message_sent=True,
				automation_context={"operator_relay": True, "operator_relay_channel": sess.platform},
			)

		try:
			run_coroutine_isolated(lambda: _run())
		except Exception as e:
			logger.exception("crm web chat relay reply failed")
			send(t("CRM_REPLY_FAILED", "Could not send the reply: {error}", error=e), inline_keyboard=_kb_in_conversation())
			return True
		_chunk_send(send, t("CRM_REPLY_SAVED", "✅ Reply saved in web chat. You can continue or leave the conversation."), inline_keyboard=_kb_in_conversation())
		return True
