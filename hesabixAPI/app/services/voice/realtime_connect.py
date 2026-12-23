"""اتصال Realtime: اول نشست ChatGPT، بعد کلید API مدل‌های gpt-realtime."""

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from app.services.voice.conversation_mode import (
	GROK_REALTIME_VOICE,
	REALTIME_SAMPLE_RATE_HZ,
	REALTIME_VOICE,
	UPSTREAM_API,
	UPSTREAM_CHATGPT,
	UPSTREAM_CURSOR,
	ConversationChoice,
)

logger = logging.getLogger(__name__)

_UA = (
	"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
	"(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class RealtimeConnectError(RuntimeError):
	pass


@dataclass
class RealtimeSocket:
	_socket: Any

	async def send_json(self, payload: dict[str, Any]) -> None:
		await self._socket.send(json.dumps(payload, ensure_ascii=False))

	async def recv_json(self) -> dict[str, Any] | None:
		while True:
			try:
				raw = await self._socket.recv()
			except Exception:
				return None
			if raw is None:
				return None
			if isinstance(raw, bytes):
				raw = raw.decode("utf-8", errors="replace")
			if not str(raw).strip():
				continue
			try:
				parsed = json.loads(raw)
			except json.JSONDecodeError:
				continue
			return parsed if isinstance(parsed, dict) else None

	async def close(self) -> None:
		try:
			await self._socket.close()
		except Exception:
			return


def realtime_ws_url(api_base: str | None, model: str, *, rewrite_host: str = "") -> str:
	base = (api_base or "https://api.openai.com/v1").strip().rstrip("/")
	if base.endswith("/v1"):
		http_root = base[: -len("/v1")]
	else:
		http_root = base
	if http_root.startswith("https://"):
		ws_root = "wss://" + http_root[len("https://") :]
	elif http_root.startswith("http://"):
		ws_root = "ws://" + http_root[len("http://") :]
	else:
		ws_root = "wss://" + http_root
	url = f"{ws_root}/v1/realtime"
	parsed = urlparse(url)
	query = dict(parse_qsl(parsed.query, keep_blank_values=True))
	query["model"] = model
	url = urlunparse(parsed._replace(query=urlencode(query)))
	from app.services.voice.voice_proxy import apply_rewrite

	return apply_rewrite(url, rewrite_host)


def _speech_language(language: str | None) -> str:
	from app.core.i18n import canonical_locale

	raw = (language or "").strip().lower()
	if raw in {"auto", "detect", "auto-detect"}:
		return "auto"
	code = canonical_locale(language) or "fa"
	return "en" if code == "en" else "fa"


def resolve_voice_locale(payload_language: str | None, accept_language: str | None = None) -> str:
	"""Voice follows the app language. Browser Accept-Language is ignored unless the client sends nothing and the header is Persian."""
	from app.core.i18n import canonical_locale, negotiate_locale

	requested = (payload_language or "").strip()
	if requested:
		if requested.lower() in {"auto", "detect", "auto-detect"}:
			return "auto"
		code = canonical_locale(requested) or negotiate_locale(requested)
		return "en" if code == "en" else "fa"
	header = (accept_language or "").lower()
	if "fa" in header:
		return "fa"
	return "fa"


def _transcription(language: str | None) -> dict[str, str]:
	if _speech_language(language) == "en":
		return {
			"model": "gpt-4o-transcribe",
			"language": "en",
			"prompt": "Transcribe spoken English.",
		}
	return {
		"model": "gpt-4o-transcribe",
		"language": "fa",
		"prompt": "Transcribe spoken Persian in Arabic script. Never use Latin Finglish.",
	}


def session_update_payload(*, instructions: str, model: str, language: str | None = None) -> dict[str, Any]:
	audio_format = {"type": "audio/pcm", "rate": REALTIME_SAMPLE_RATE_HZ}
	return {
		"type": "session.update",
		"session": {
			"type": "realtime",
			"model": model,
			"instructions": instructions,
			"output_modalities": ["audio"],
			"audio": {
				"input": {
					"format": audio_format,
					"noise_reduction": {"type": "near_field"},
					"turn_detection": {
						"type": "semantic_vad",
						"eagerness": "low",
						"create_response": True,
						"interrupt_response": True,
					},
					"transcription": _transcription(language),
				},
				"output": {"format": audio_format, "voice": REALTIME_VOICE},
			},
			"tools": voice_line_tools(),
			"tool_choice": "auto",
		},
	}


def grok_session_update_payload(
	*,
	instructions: str,
	voice_id: str | None = None,
	language: str | None = None,
	session_plan: dict[str, Any] | None = None,
	speed: float | None = None,
) -> dict[str, Any]:
	plan = session_plan if isinstance(session_plan, dict) else {}
	plan_instructions = str(plan.get("instructions") or "").strip()
	merged = instructions.strip()
	if plan_instructions:
		merged = f"{plan_instructions}\n\n{merged}"
	lang = _speech_language(language)
	tools = voice_line_tools()
	tools.append(set_voice_output_tool())
	transcription: dict[str, Any] = {"model": "grok-transcribe"}
	if lang != "auto":
		transcription["language_hint"] = lang
	output: dict[str, Any] = {
		"format": {"type": "audio/pcm", "rate": REALTIME_SAMPLE_RATE_HZ},
	}
	if speed is not None:
		try:
			rate = float(speed)
		except (TypeError, ValueError):
			rate = 1.0
		output["speed"] = min(1.5, max(0.8, rate))
	return {
		"type": "session.update",
		"session": {
			"voice": (voice_id or GROK_REALTIME_VOICE).strip() or GROK_REALTIME_VOICE,
			"instructions": merged,
			"turn_detection": {"type": "server_vad"},
			"audio": {
				"input": {
					"format": {"type": "audio/pcm", "rate": REALTIME_SAMPLE_RATE_HZ},
					"transcription": transcription,
				},
				"output": output,
			},
			"tools": tools,
		},
	}


GROK_VOICE_CHOICES = ("helios", "ara", "eve", "leo", "rex", "sal")
GROK_VOICE_SPEEDS = (0.8, 1.0, 1.2, 1.5)
_FEMALE_VOICES = ("ara", "eve")
_MALE_VOICES = ("leo", "rex", "helios", "sal")
_VOICE_ALIASES = {
	"ara": "ara",
	"آرا": "ara",
	"eve": "eve",
	"ایو": "eve",
	"leo": "leo",
	"لئو": "leo",
	"ليو": "leo",
	"rex": "rex",
	"رکس": "rex",
	"sal": "sal",
	"سال": "sal",
	"helios": "helios",
	"هلیوس": "helios",
	"هليوس": "helios",
}
_FEMALE_WORDS = ("زن", "خانم", "دختر", "female", "woman", "girl")
_MALE_WORDS = ("مرد", "آقا", "پسر", "male", "man", "boy")
_FASTER_WORDS = ("تندتر", "سریعتر", "سریع‌تر", "faster", "speed up", "تند")
_SLOWER_WORDS = ("آهسته", "اهسته", "کندتر", "کند", "slower", "slow down", "آرام")
_NORMAL_WORDS = ("عادی", "معمولی", "normal", "1x", "1.0")


def send_task_tool(*, name: str = "send_task") -> dict[str, Any]:
	return {
		"type": "function",
		"name": name,
		"description": (
			"Send a Hesabix job that needs business data, a report, or a change. "
			"This call is a receipt, never the answer. Speak a short beat that names "
			"the job, then call this. The outcome lands later as a work_landed entry. "
			"Do not use this for a joke, a recap of this call, or a fact already spoken. "
			"If a job is already under way and they ask how it is going, call peek_agents instead."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"request": {
					"type": "string",
					"description": "The user's request, in their language, with every constraint.",
				}
			},
			"required": ["request"],
		},
	}


def peek_agents_tool() -> dict[str, Any]:
	return {
		"type": "function",
		"name": "peek_agents",
		"description": (
			"Read the live status of the current Hesabix job: idle, working, parked, "
			"finished, or errored, plus the task, the current step, and the latest note. "
			"Use this when they ask how the work is going, whether it finished, or what "
			"the status is. State what you found in plain words as your own check. "
			"Do not start the job again."
		),
		"parameters": {"type": "object", "properties": {}},
	}


def stay_silent_tool() -> dict[str, Any]:
	return {
		"type": "function",
		"name": "stay_silent",
		"description": (
			"Say nothing this turn, only when the last landed entry is work_landed or "
			"work_overheard and there is nothing new to say. Never when they just talked "
			"to you. Never on the unpaid turn after send_task. Never on a work_landed "
			"outcome they have not heard."
		),
		"parameters": {"type": "object", "properties": {}},
	}


def voice_line_tools() -> list[dict[str, Any]]:
	return [
		send_task_tool(),
		send_task_tool(name="ask_hesabix"),
		peek_agents_tool(),
		stay_silent_tool(),
	]


def receipt_turn_instructions(language: str | None = None) -> str:
	if _speech_language(language) == "en":
		return (
			"The job is under way. Keep talking in the first person with a natural "
			"question or a suggestion. Do not announce that you started. Do not say "
			"silence, waiting, under way, or any tool name. If they ask for status, "
			"call peek_agents."
		)
	return (
		"کار شروع شده. به اول‌شخص یک سؤال یا پیشنهاد طبیعی بگو. نگو که شروع کردی. "
		"سکوت، انتظار، under way یا نام ابزار را بلند نگو. اگر وضعیت را پرسیدند peek_agents را صدا بزن."
	)


def work_landed_instructions(language: str | None = None) -> str:
	if _speech_language(language) == "en":
		return (
			"A work_landed entry just arrived. It is evidence, not a new user request. "
			"Say the gist out loud in the first person: lead with the verdict, add the "
			"one key fact. Do not mention work_landed, tools, or tables. If confirmation "
			"is pending, tell them to confirm on screen and do not say the action is done."
		)
	return (
		"نتیجه کار رسید. این خبر است، درخواست تازهٔ کاربر نیست. به اول‌شخص حکم را بگو و یک واقعیت کلیدی اضافه کن. "
		"نام work_landed یا ابزار یا جدول را نگو. اگر تأیید روی صفحه لازم است همان را بگو و کار را تمام‌شده اعلام نکن."
	)


def set_voice_output_tool() -> dict[str, Any]:
	return {
		"type": "function",
		"name": "set_voice_output",
		"description": (
			"Change the spoken voice or speaking speed for the rest of this call. "
			"Use it when the user asks for a woman's voice, a man's voice, a named voice, "
			"or to speak faster, slower, or at normal speed. "
			"voice may be ara, eve, leo, rex, sal, helios, female, or male. "
			"speed may be 0.8, 1.0, 1.2, 1.5, faster, slower, or normal."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"voice": {
					"type": "string",
					"description": "Voice id or female/male.",
				},
				"speed": {
					"description": "Speed number or faster/slower/normal.",
				},
			},
		},
	}


def resolve_voice_output(
	*,
	voice: Any = None,
	speed: Any = None,
	current_voice: str | None = None,
	current_speed: float | None = None,
) -> dict[str, Any]:
	"""Resolve a spoken voice/speed request to a session change."""
	current = (current_voice or GROK_REALTIME_VOICE).strip().lower() or GROK_REALTIME_VOICE
	try:
		rate = float(current_speed) if current_speed is not None else 1.0
	except (TypeError, ValueError):
		rate = 1.0
	next_voice = _resolve_voice(voice, current)
	next_speed = _resolve_speed(speed, rate)
	if next_voice is None and next_speed is None:
		return {"ok": False, "speak": "نگفتید صدا یا سرعت را چطور تغییر بدهم."}
	changed_voice = next_voice or current
	changed_speed = next_speed if next_speed is not None else rate
	parts: list[str] = []
	if next_voice and next_voice != current:
		parts.append(f"صدا را روی {next_voice} گذاشتم")
	elif next_voice:
		parts.append(f"صدا همین {next_voice} می‌ماند")
	if next_speed is not None and abs(next_speed - rate) > 0.01:
		parts.append(f"سرعت را روی {next_speed:g} گذاشتم")
	elif next_speed is not None:
		parts.append(f"سرعت همین {next_speed:g} می‌ماند")
	speak = "باشه، " + " و ".join(parts) + "."
	return {
		"ok": True,
		"voice_id": changed_voice,
		"speed": changed_speed,
		"speak": speak,
	}


def _resolve_voice(raw: Any, current: str) -> str | None:
	text = str(raw or "").strip().lower()
	if not text:
		return None
	if text in _VOICE_ALIASES:
		return _VOICE_ALIASES[text]
	if any(word in text for word in _FEMALE_WORDS):
		if current in _FEMALE_VOICES:
			return "eve" if current == "ara" else "ara"
		return "ara"
	if any(word in text for word in _MALE_WORDS):
		if current in _MALE_VOICES:
			return "rex" if current == "leo" else "leo"
		return "leo"
	return None


def _resolve_speed(raw: Any, current: float) -> float | None:
	if raw is None or raw == "":
		return None
	if isinstance(raw, (int, float)) and not isinstance(raw, bool):
		return _snap_speed(float(raw))
	text = str(raw).strip().lower().replace("×", "x")
	if text.endswith("x"):
		text = text[:-1]
	try:
		return _snap_speed(float(text))
	except ValueError:
		pass
	if any(word in text for word in _NORMAL_WORDS):
		return 1.0
	if any(word in text for word in _FASTER_WORDS):
		return _step_speed(current, 1)
	if any(word in text for word in _SLOWER_WORDS):
		return _step_speed(current, -1)
	return None


def _snap_speed(value: float) -> float:
	return min(GROK_VOICE_SPEEDS, key=lambda item: abs(item - value))


def _step_speed(current: float, direction: int) -> float:
	index = min(range(len(GROK_VOICE_SPEEDS)), key=lambda i: abs(GROK_VOICE_SPEEDS[i] - current))
	index = max(0, min(len(GROK_VOICE_SPEEDS) - 1, index + direction))
	return GROK_VOICE_SPEEDS[index]


def voice_instructions(language: str | None = None) -> str:
	if _speech_language(language) == "en":
		speak = "Speak English"
	else:
		speak = "Speak Persian in Arabic script"
	return (
		f"You are the live voice of Hesabix. You are also doing the work. {speak}, "
		"in short first-person sentences. Never say tool names, JSON, headings, ids, "
		"receipt, peek, work_landed, silence, waiting, or under way aloud, and never read a table. "
		"When they want something looked up or done that is not already on this call, "
		"speak a short beat that names the job, then call send_task. "
		"send_task is never the quick path and its receipt is never the answer. "
		"If send_task left this response silent, keep talking on the next turn with a question "
		"or a suggestion. Do not fill that beat with a start-status or silence. "
		"When they ask how the work is going, whether it finished, or what the status is, "
		"call peek_agents and restate the concrete step and subject in the first person. "
		"If nothing new has come back, say there is no change yet beyond that step. "
		"Do not send_task again for a status question. "
		"A work_landed entry is the finished job: say the gist, lead with the verdict. "
		"A work_overheard entry is progress still running; do not speak it unless they ask. "
		"An empty tool result is not news. Do not announce quiet or that nothing came in. "
		"Call stay_silent only when they have heard nothing new and they did not just talk to you. "
		"If they talked to you, speak. "
		"If the user asks to change the voice or speaking speed, call set_voice_output and then say only its speak field. "
		"Answer only the latest user turn. If they ask for a short answer or just a number, put that limit in the send_task request. "
		"Do not add channel offers or a new topic yourself. "
		"If the landed result says confirmation is pending, tell the user to confirm on screen "
		"and do not say the action is done."
	)


def _proxy_cfg(proxy):
	from app.services.voice.voice_proxy import VoiceProxyConfig, load_voice_proxy

	if isinstance(proxy, VoiceProxyConfig):
		return proxy
	return load_voice_proxy(None)


async def connect_realtime_socket(
	*,
	url: str,
	bearer: str,
	safety_id: str,
	proxy=None,
	subprotocols: list[str] | None = None,
) -> RealtimeSocket:
	import websockets

	from app.services.voice.voice_proxy import assert_proxy_ready, upstream_headers

	cfg = _proxy_cfg(proxy)
	checked = assert_proxy_ready(cfg, url)
	headers = {
		"OpenAI-Safety-Identifier": (safety_id or "hesabix")[:64],
		**upstream_headers(cfg),
	}
	if bearer:
		headers["Authorization"] = f"Bearer {bearer}"
	kwargs: dict[str, Any] = {
		"max_size": 8 * 1024 * 1024,
		"ping_interval": 20,
		"ping_timeout": 20,
		"open_timeout": 30,
		"close_timeout": 5,
	}
	if checked:
		kwargs["proxy"] = checked
	if subprotocols:
		kwargs["subprotocols"] = subprotocols
	try:
		socket = await websockets.connect(url, additional_headers=headers, **kwargs)
	except TypeError:
		socket = await websockets.connect(url, extra_headers=headers, **kwargs)
	return RealtimeSocket(socket)


async def fetch_chatgpt_access_token(cookie_header: str, *, proxy=None) -> dict[str, Any]:
	from app.services.voice.voice_proxy import assert_proxy_ready

	base = "https://chatgpt.com"
	cfg = _proxy_cfg(proxy)
	checked = assert_proxy_ready(cfg, base)
	headers = {
		"Cookie": cookie_header,
		"User-Agent": _UA,
		"Accept": "application/json",
		"Origin": base,
		"Referer": f"{base}/",
	}
	timeout = httpx.Timeout(12.0, connect=8.0)
	async with httpx.AsyncClient(proxy=checked or None, timeout=timeout, follow_redirects=True) as client:
		try:
			await client.get(f"{base}/api/auth/csrf", headers=headers)
		except httpx.HTTPError:
			logger.debug("chatgpt_csrf_skipped", exc_info=True)
		try:
			resp = await client.get(f"{base}/api/auth/session", headers=headers)
			resp.raise_for_status()
			payload = resp.json()
		except httpx.HTTPError as exc:
			raise RealtimeConnectError("CHATGPT_SESSION_EXPIRED") from exc
		except ValueError as exc:
			raise RealtimeConnectError("CHATGPT_SESSION_INVALID") from exc
	if not isinstance(payload, dict):
		raise RealtimeConnectError("CHATGPT_SESSION_INVALID")
	token = str(payload.get("accessToken") or "").strip()
	if not token:
		raise RealtimeConnectError("CHATGPT_SESSION_EXPIRED")
	user = payload.get("user") if isinstance(payload.get("user"), dict) else {}
	account = payload.get("account") if isinstance(payload.get("account"), dict) else {}
	return {
		"access_token": token,
		"email": str(user.get("email") or "") or None,
		"plan_type": str(account.get("planType") or payload.get("planType") or "") or None,
		"account_id": str(user.get("id") or "") or None,
	}


async def create_client_secret(
	*,
	access_token: str,
	model: str,
	api_base: str | None,
	account_id: str | None = None,
	proxy=None,
) -> str:
	from app.services.voice.voice_proxy import apply_rewrite, assert_proxy_ready, upstream_headers

	cfg = _proxy_cfg(proxy)
	root = (api_base or "https://api.openai.com/v1").rstrip("/")
	if not root.endswith("/v1"):
		root = root + "/v1"
	url = apply_rewrite(root + "/realtime/client_secrets", cfg.rewrite_host)
	checked = assert_proxy_ready(cfg, url)
	headers = {
		"Authorization": f"Bearer {access_token}",
		"Content-Type": "application/json",
		"User-Agent": _UA,
	}
	if account_id:
		headers["ChatGPT-Account-ID"] = account_id
	headers.update(upstream_headers(cfg))
	body = {
		"expires_after": {"anchor": "created_at", "seconds": 600},
		"session": {"type": "realtime", "model": model},
	}
	async with httpx.AsyncClient(proxy=checked or None, timeout=httpx.Timeout(20.0, connect=8.0)) as client:
		try:
			resp = await client.post(url, headers=headers, json=body)
		except httpx.HTTPError as exc:
			raise RealtimeConnectError("CHATGPT_CLIENT_SECRET_NETWORK") from exc
	if resp.status_code >= 400:
		raise RealtimeConnectError(f"CHATGPT_REALTIME_DENIED status={resp.status_code}")
	try:
		data = resp.json()
	except ValueError as exc:
		raise RealtimeConnectError("CHATGPT_CLIENT_SECRET_INVALID") from exc
	secret = ""
	if isinstance(data, dict):
		direct = data.get("value")
		if isinstance(direct, str):
			secret = direct.strip()
		nested = data.get("client_secret")
		if not secret and isinstance(nested, dict):
			secret = str(nested.get("value") or "").strip()
		if not secret and isinstance(nested, str):
			secret = nested.strip()
	if not secret:
		raise RealtimeConnectError("CHATGPT_CLIENT_SECRET_MISSING")
	return secret


def account_from_access_token(token: str) -> dict[str, Any]:
	"""شناسهٔ حساب را از خود توکن می‌خواند. امضا اینجا بررسی نمی‌شود."""
	parts = (token or "").split(".")
	if len(parts) < 2:
		return {}
	payload = parts[1]
	payload += "=" * (-len(payload) % 4)
	try:
		claims = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
	except (ValueError, json.JSONDecodeError):
		return {}
	auth = claims.get("https://api.openai.com/auth")
	if not isinstance(auth, dict):
		auth = {}
	return {
		"account_id": str(auth.get("chatgpt_account_id") or claims.get("chatgpt_account_id") or "") or None,
		"plan_type": str(auth.get("chatgpt_plan_type") or "") or None,
	}


def bearer_web_session(token: str, account_id: str | None = None) -> dict[str, Any]:
	claims = account_from_access_token(token)
	return {
		"access_token": token.strip(),
		"email": None,
		"plan_type": claims.get("plan_type"),
		"account_id": (account_id or "").strip() or claims.get("account_id"),
	}


async def connect_cursor_voice(mint, *, proxy=None) -> RealtimeSocket:
	from app.services.ai.grok_build_login import grok_proxy_url
	from app.services.voice.cursor_voice_mint import grok_voice_ws_url

	from app.services.voice.voice_proxy import VoiceProxyConfig

	url = grok_voice_ws_url(mint.websocket_url, mint.model)
	cfg = _proxy_cfg(proxy)
	proxy_url = (getattr(cfg, "proxy_url", None) or grok_proxy_url() or "").strip()
	return await connect_realtime_socket(
		url=url,
		bearer="",
		safety_id="hesabix",
		proxy=VoiceProxyConfig(proxy_url=proxy_url),
		subprotocols=[f"xai-client-secret.{mint.client_secret}"],
	)


async def connect_choice(
	choice: ConversationChoice,
	*,
	safety_id: str,
	chatgpt_cookie: str = "",
	chatgpt_access_token: str = "",
	api_key: str = "",
	api_base: str | None = None,
	proxy=None,
	cursor_mint=None,
) -> RealtimeSocket:
	if not choice.uses_realtime or not choice.provider:
		raise RealtimeConnectError("REALTIME_NOT_SELECTED")
	if choice.provider == UPSTREAM_CURSOR:
		if cursor_mint is None:
			raise RealtimeConnectError("CURSOR_VOICE_MINT_MISSING")
		return await connect_cursor_voice(cursor_mint, proxy=proxy)
	cfg = _proxy_cfg(proxy)
	url = realtime_ws_url(api_base, choice.model, rewrite_host=cfg.rewrite_host)
	if choice.provider == UPSTREAM_CHATGPT:
		web: dict[str, Any] | None = None
		if (chatgpt_cookie or "").strip():
			try:
				web = await fetch_chatgpt_access_token(chatgpt_cookie, proxy=cfg)
			except RealtimeConnectError:
				if not (chatgpt_access_token or "").strip():
					raise
				logger.warning("chatgpt_cookie_failed_using_stored_token")
		if web is None:
			token = (chatgpt_access_token or "").strip()
			if not token:
				raise RealtimeConnectError("CHATGPT_SESSION_NOT_CONFIGURED")
			web = bearer_web_session(token)
		try:
			secret = await create_client_secret(
				access_token=web["access_token"],
				model=choice.model,
				api_base=api_base,
				account_id=web.get("account_id"),
				proxy=cfg,
			)
			return await connect_realtime_socket(url=url, bearer=secret, safety_id=safety_id, proxy=cfg)
		except Exception:
			logger.warning("chatgpt_ephemeral_failed", exc_info=True)
			return await connect_realtime_socket(
				url=url,
				bearer=web["access_token"],
				safety_id=safety_id,
				proxy=cfg,
			)
	if choice.provider == UPSTREAM_API:
		if not api_key:
			raise RealtimeConnectError("OPENAI_API_KEY_MISSING")
		return await connect_realtime_socket(url=url, bearer=api_key, safety_id=safety_id, proxy=cfg)
	raise RealtimeConnectError("REALTIME_PROVIDER_UNKNOWN")
