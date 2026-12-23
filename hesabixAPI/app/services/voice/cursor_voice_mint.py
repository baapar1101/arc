"""Mint a Cursor Grok Voice secret with the server Grok Build OAuth session."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from app.services.voice.realtime_connect import RealtimeConnectError

logger = logging.getLogger(__name__)

_MINT_URL = "https://api2.cursor.sh/aiserver.v1.AiService/MintRealtimeVoiceSecret"
_ALLOWED_WS_PREFIX = "wss://api.x.ai/"
GROK_VOICE_MODEL = "grok-voice-latest"
REQUEST_CHAR_LIMIT = 2000


@dataclass(frozen=True)
class CursorVoiceMint:
	client_secret: str
	model: str
	websocket_url: str
	voice_id: str
	idle_seconds: int | None = None
	use_server_voice_tools: bool = False
	session_plan: dict[str, Any] = field(default_factory=dict)


def grok_voice_ws_url(websocket_url: str, model: str) -> str:
	url = (websocket_url or "").strip()
	if not url.startswith(_ALLOWED_WS_PREFIX):
		raise RealtimeConnectError("CURSOR_VOICE_HOST_DENIED")
	parsed = urlparse(url)
	query = dict(parse_qsl(parsed.query, keep_blank_values=True))
	query["model"] = (model or GROK_VOICE_MODEL).strip() or GROK_VOICE_MODEL
	return urlunparse(parsed._replace(query=urlencode(query)))


def parse_session_plan(raw: Any) -> dict[str, Any]:
	if isinstance(raw, dict):
		return raw
	if isinstance(raw, str) and raw.strip():
		try:
			parsed = json.loads(raw)
		except json.JSONDecodeError:
			return {}
		return parsed if isinstance(parsed, dict) else {}
	return {}


def parse_mint_payload(data: Any) -> CursorVoiceMint:
	if not isinstance(data, dict):
		raise RealtimeConnectError("CURSOR_VOICE_MINT_INVALID")
	secret = str(data.get("clientSecret") or data.get("client_secret") or "").strip()
	websocket_url = str(data.get("websocketUrl") or data.get("websocket_url") or "").strip()
	model = str(data.get("model") or GROK_VOICE_MODEL).strip() or GROK_VOICE_MODEL
	voice_id = str(data.get("voiceId") or data.get("voice_id") or "").strip()
	if not secret or not websocket_url:
		raise RealtimeConnectError("CURSOR_VOICE_MINT_INCOMPLETE")
	idle_raw = data.get("idleSeconds", data.get("idle_seconds"))
	idle_seconds = int(idle_raw) if isinstance(idle_raw, (int, float)) else None
	tools_flag = data.get("useServerVoiceTools", data.get("use_server_voice_tools"))
	return CursorVoiceMint(
		client_secret=secret,
		model=model,
		websocket_url=websocket_url,
		voice_id=voice_id,
		idle_seconds=idle_seconds,
		use_server_voice_tools=bool(tools_flag),
		session_plan=parse_session_plan(data.get("sessionPlan") or data.get("session_plan")),
	)


def mint_error_code(status_code: int, payload: Any) -> str:
	text = ""
	if isinstance(payload, dict):
		text = json.dumps(payload, ensure_ascii=False).lower()
	if status_code in (401, 403) or "not_logged_in" in text or "unauthenticated" in text:
		return "CURSOR_VOICE_SIGN_IN_REQUIRED"
	if "daily" in text:
		return "CURSOR_VOICE_DAILY_LIMIT"
	if "not-enabled" in text or "not_enabled" in text or "voice chat" in text:
		return "CURSOR_VOICE_NOT_ENABLED"
	return "CURSOR_VOICE_MINT_FAILED"


def mint_realtime_voice_secret(
	*,
	access_token: str,
	agent_id: str | None = None,
	language: str | None = None,
	skip_context: bool = True,
	proxy: str | None = None,
) -> CursorVoiceMint:
	token = (access_token or "").strip()
	if not token:
		raise RealtimeConnectError("CURSOR_VOICE_SIGN_IN_REQUIRED")
	body: dict[str, Any] = {"skipContext": bool(skip_context)}
	if language:
		body["language"] = str(language).strip()
	if agent_id and str(agent_id).strip():
		body["agentId"] = str(agent_id).strip()
	headers = {
		"Authorization": f"Bearer {token}",
		"Content-Type": "application/json",
		"Connect-Protocol-Version": "1",
	}
	try:
		with httpx.Client(proxy=proxy or None, timeout=40.0) as client:
			response = client.post(_MINT_URL, json=body, headers=headers)
	except httpx.HTTPError as exc:
		raise RealtimeConnectError("CURSOR_VOICE_MINT_NETWORK") from exc
	payload: Any
	try:
		payload = response.json()
	except ValueError:
		payload = {}
	if response.status_code != 200:
		code = mint_error_code(response.status_code, payload)
		logger.warning("cursor_voice_mint_failed status=%s code=%s", response.status_code, code)
		raise RealtimeConnectError(code)
	return parse_mint_payload(payload)


def mint_for_db(db: Any, *, agent_id: str | None, language: str | None) -> CursorVoiceMint:
	from app.services.ai.grok_build_login import ensure_grok_access_token, grok_proxy_url

	try:
		token = ensure_grok_access_token(db)
	except Exception as exc:
		raise RealtimeConnectError("CURSOR_VOICE_SIGN_IN_REQUIRED") from exc
	return mint_realtime_voice_secret(
		access_token=token,
		agent_id=agent_id,
		language=language,
		skip_context=True,
		proxy=grok_proxy_url(),
	)
