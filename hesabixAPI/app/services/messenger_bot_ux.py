"""منوی استاندارد ربات تلگرام/بله: دستورها، کیبورد پایین، زبان، setMyCommands."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from app.core.i18n import SUPPORTED_LOCALES, canonical_locale, get_translator
from app.services.telegram_ai_chat_text import tg_t

MESSENGER_DEFAULT_LOCALE = "fa"

HOME_ACTIONS = (
	"menu",
	"help",
	"chat",
	"reports",
	"plans",
	"sessions",
	"tickets",
	"admin",
	"settings",
	"crm",
)

COMMAND_TO_ACTION: dict[str, str] = {
	"/start": "menu",
	"/menu": "menu",
	"/help": "help",
	"/chat": "chat",
	"/ai": "chat",
	"/reports": "reports",
	"/plans": "plans",
	"/sessions": "sessions",
	"/tickets": "tickets",
	"/admin": "admin",
	"/settings": "settings",
	"/lang": "settings",
	"/language": "settings",
}

MESSENGER_HOME_COMMANDS = frozenset(COMMAND_TO_ACTION.keys())

# دستورهایی که اول به CRM می‌روند (اینجا ثبت منوی / می‌شوند اما به AI route نمی‌شوند)
MESSENGER_CRM_COMMANDS = frozenset({"/crm", "/crmchat", "/crmhelp", "/bizpick"})

BOT_COMMAND_DEFS: tuple[tuple[str, str, str, str], ...] = (
	("start", "TG_CMD_START", "شروع و منوی اصلی", "Start and main menu"),
	("menu", "TG_CMD_MENU", "منوی اصلی", "Main menu"),
	("help", "TG_CMD_HELP", "راهنمای ربات", "Help"),
	("chat", "TG_CMD_CHAT", "گفت‌وگو با هوش مصنوعی", "Chat with AI"),
	("reports", "TG_CMD_REPORTS", "گزارش‌های سریع", "Quick reports"),
	("plans", "TG_CMD_PLANS", "پلن‌های هوش مصنوعی", "AI plans"),
	("sessions", "TG_CMD_SESSIONS", "جلسات چت", "My sessions"),
	("tickets", "TG_CMD_TICKETS", "تیکت‌های پشتیبانی", "Support tickets"),
	("crm", "TG_CMD_CRM", "چت وب CRM", "CRM web chat"),
	("crmchat", "TG_CMD_CRMCHAT", "شروع چت وب CRM", "Start CRM web chat"),
	("crmhelp", "TG_CMD_CRMHELP", "راهنمای CRM", "CRM help"),
	("bizpick", "TG_CMD_BIZPICK", "انتخاب کسب‌وکار CRM", "CRM business picker"),
	("settings", "TG_CMD_SETTINGS", "زبان و تنظیمات", "Language and settings"),
)

LANG_NATIVE_LABELS: dict[str, str] = {
	"fa": "فارسی",
	"en": "English",
	"ar": "العربية",
	"tr": "Türkçe",
	"fa-AF": "دری",
	"ps": "پښتو",
	"ckb": "کوردی",
}

_BUTTON_KEYS: dict[str, tuple[str, str]] = {
	"chat": ("TG_MENU_CHAT", "💬 Chat with AI"),
	"reports": ("TG_MENU_REPORTS", "📊 Quick reports"),
	"crm": ("TG_MENU_CRM_WEB", "🖥 CRM web chat"),
	"tickets": ("TG_MENU_TICKETS", "🎫 Support tickets"),
	"sessions": ("TG_MENU_SESSIONS", "📋 My sessions"),
	"plans": ("TG_MENU_PLANS", "💳 AI plans"),
	"settings": ("TG_MENU_SETTINGS", "🌐 Language"),
	"help": ("TG_MENU_HELP", "❓ Help"),
	"admin": ("TG_MENU_ADMIN", "👥 System admin"),
}

HELP_DEFAULT = (
	"🤖 Hesabix assistant\n\n"
	"Use the buttons below, the / menu, or these commands:\n\n"
	"/menu — main menu\n"
	"/chat — chat with AI\n"
	"/reports — quick reports\n"
	"/plans — AI plans\n"
	"/sessions — my sessions\n"
	"/tickets — support tickets\n"
	"/crm — CRM web chat (operators)\n"
	"/settings — language\n"
	"/help — this help\n"
	"/unlink — disconnect this chat\n\n"
	"You can type a question, send a voice message, or send an invoice photo."
)

HELP_DEFAULT_FA = (
	"🤖 دستیار Hesabix\n\n"
	"از دکمه‌های پایین، منوی / یا این دستورها استفاده کنید:\n\n"
	"/menu — منوی اصلی\n"
	"/chat — گفت‌وگو با هوش مصنوعی\n"
	"/reports — گزارش‌های سریع\n"
	"/plans — پلن‌های هوش مصنوعی\n"
	"/sessions — جلسات من\n"
	"/tickets — تیکت‌های پشتیبانی\n"
	"/crm — چت وب CRM (اپراتور)\n"
	"/settings — زبان\n"
	"/help — همین راهنما\n"
	"/unlink — قطع اتصال این گفت‌وگو\n\n"
	"می‌توانید سوال بنویسید، پیام صوتی بفرستید، یا عکس فاکتور ارسال کنید."
)


def messenger_fallback_locale(tag: str | None) -> str:
	return canonical_locale(tag) or MESSENGER_DEFAULT_LOCALE


def button_label(locale: str, action: str) -> str:
	key, default = _BUTTON_KEYS[action]
	return tg_t(get_translator(locale), key, default)


def home_button_actions(locale: str) -> dict[str, str]:
	return {button_label(locale, action): action for action in _BUTTON_KEYS}


def home_action_from_text(text: str, locale: str | None = None) -> str | None:
	"""برچسب کیبورد پایین را به اکشن تبدیل می‌کند (همهٔ زبان‌ها، چون کیبورد قدیمی می‌ماند)."""
	plain = (text or "").strip()
	if not plain:
		return None
	order: List[str] = []
	if locale:
		loc = canonical_locale(locale)
		if loc:
			order.append(loc)
	for loc in SUPPORTED_LOCALES:
		if loc not in order:
			order.append(loc)
	for loc in order:
		action = home_button_actions(loc).get(plain)
		if action:
			return action
	return None


def action_from_command(cmd: str) -> str | None:
	return COMMAND_TO_ACTION.get((cmd or "").strip().lower())


def help_text(locale: str) -> str:
	loc = canonical_locale(locale) or MESSENGER_DEFAULT_LOCALE
	default = HELP_DEFAULT_FA if loc.startswith("fa") else HELP_DEFAULT
	return tg_t(get_translator(loc), "TG_HELP", default)


def home_reply_keyboard(
	locale: str,
	*,
	has_crm: bool,
	has_tickets: bool,
	has_admin: bool,
) -> Dict[str, Any]:
	rows: List[List[Dict[str, str]]] = [
		[{"text": button_label(locale, "chat")}, {"text": button_label(locale, "reports")}],
	]
	mid: List[Dict[str, str]] = []
	if has_crm:
		mid.append({"text": button_label(locale, "crm")})
	if has_tickets:
		mid.append({"text": button_label(locale, "tickets")})
	if mid:
		rows.append(mid)
	rows.append(
		[{"text": button_label(locale, "sessions")}, {"text": button_label(locale, "plans")}]
	)
	rows.append(
		[{"text": button_label(locale, "settings")}, {"text": button_label(locale, "help")}]
	)
	if has_admin:
		rows.append([{"text": button_label(locale, "admin")}])
	return {
		"keyboard": rows,
		"resize_keyboard": True,
		"is_persistent": True,
	}


def language_inline_keyboard(locale: str) -> Dict[str, Any]:
	buttons: List[List[Dict[str, str]]] = []
	codes = [c for c in SUPPORTED_LOCALES]
	for i in range(0, len(codes), 2):
		row: List[Dict[str, str]] = []
		for code in codes[i : i + 2]:
			mark = " ✓" if code == locale else ""
			row.append(
				{
					"text": f"{LANG_NATIVE_LABELS.get(code, code)}{mark}",
					"callback_data": f"lang:{code}",
				}
			)
		buttons.append(row)
	buttons.append(
		[
			{
				"text": tg_t(get_translator(locale), "TG_BACK", "⬅️ Back"),
				"callback_data": "back:main",
			}
		]
	)
	return {"inline_keyboard": buttons}


def persist_messenger_locale(user: Any, locale: str) -> str:
	loc = messenger_fallback_locale(locale)
	if user is not None:
		try:
			user.messenger_locale = loc
		except Exception:
			pass
	return loc


def bot_commands_for_locale(locale: str) -> List[Dict[str, str]]:
	loc = canonical_locale(locale) or MESSENGER_DEFAULT_LOCALE
	tr = get_translator(loc)
	use_fa = loc.startswith("fa")
	out: List[Dict[str, str]] = []
	for command, key, fa_default, en_default in BOT_COMMAND_DEFS:
		out.append(
			{
				"command": command,
				"description": tg_t(tr, key, fa_default if use_fa else en_default)[:256],
			}
		)
	return out


_global_command_menu_ready = False


def reset_global_command_menu_state() -> None:
	global _global_command_menu_ready
	_global_command_menu_ready = False


def register_messenger_bot_commands(provider: Any) -> bool:
	"""ثبت منوی دستور / . تلگرام به ازای هر زبان؛ بله فقط یک فهرست سراسری."""
	fn = getattr(provider, "set_my_commands", None)
	if not callable(fn):
		return False
	if getattr(provider, "command_menu_is_global", False):
		try:
			return bool(fn(bot_commands_for_locale(MESSENGER_DEFAULT_LOCALE)))
		except Exception:
			return False
	ok = True
	# پیش‌فرض بدون language_code = همه؛ سپس زبان‌های رایج
	targets: Sequence[Optional[str]] = (None, "fa", "en", "ar", "tr")
	for lang in targets:
		payload_locale = lang or MESSENGER_DEFAULT_LOCALE
		try:
			if not fn(bot_commands_for_locale(payload_locale), language_code=lang):
				ok = False
		except TypeError:
			try:
				if not fn(bot_commands_for_locale(payload_locale)):
					ok = False
			except Exception:
				ok = False
		except Exception:
			ok = False
	return ok


def ensure_global_command_menu(provider: Any) -> bool:
	"""یک‌بار فهرست فرمان بله را ثبت می‌کند تا /chat و بقیه در منو بیایند."""
	global _global_command_menu_ready
	if not getattr(provider, "command_menu_is_global", False):
		return False
	if _global_command_menu_ready:
		return True
	if register_messenger_bot_commands(provider):
		_global_command_menu_ready = True
		return True
	return False
