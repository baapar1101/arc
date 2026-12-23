from app.services.voice.conversation_mode import (
	DEFAULT_REALTIME_MODEL,
	choose_conversation,
	normalize_realtime_model,
)
from app.services.voice.realtime_connect import realtime_ws_url, session_update_payload


def test_pipeline_is_the_default():
	choice = choose_conversation(
		mode=None,
		upstream="auto",
		allow_cloud=True,
		chatgpt_ready=True,
		api_ready=True,
	)
	assert choice.engine == "pipeline"
	assert choice.reason == "policy"
	assert choice.uses_realtime is False


def test_realtime_prefers_chatgpt_then_gpt_api():
	chatgpt = choose_conversation(
		mode="realtime",
		upstream="auto",
		allow_cloud=True,
		chatgpt_ready=True,
		api_ready=True,
	)
	assert chatgpt.provider == "chatgpt"
	assert chatgpt.model == DEFAULT_REALTIME_MODEL

	api = choose_conversation(
		mode="realtime",
		upstream="auto",
		allow_cloud=True,
		chatgpt_ready=False,
		api_ready=True,
	)
	assert api.provider == "api"
	assert api.uses_realtime is True


def test_realtime_auto_prefers_cursor_when_oauth_ready():
	from app.services.voice.conversation_mode import GROK_VOICE_MODEL

	choice = choose_conversation(
		mode="realtime",
		upstream="auto",
		allow_cloud=True,
		chatgpt_ready=True,
		api_ready=True,
		cursor_ready=True,
	)
	assert choice.provider == "cursor"
	assert choice.model == GROK_VOICE_MODEL
	assert choice.uses_realtime is True

	forced = choose_conversation(
		mode="realtime",
		upstream="cursor",
		allow_cloud=True,
		chatgpt_ready=True,
		api_ready=True,
		cursor_ready=False,
	)
	assert forced.engine == "pipeline"
	assert forced.reason == "realtime_unavailable"


def test_realtime_falls_back_when_cloud_or_credentials_missing():
	cloud = choose_conversation(
		mode="realtime",
		upstream="auto",
		allow_cloud=False,
		chatgpt_ready=True,
		api_ready=True,
	)
	assert cloud.engine == "pipeline"
	assert cloud.reason == "cloud_disabled"

	missing = choose_conversation(
		mode="realtime",
		upstream="chatgpt",
		allow_cloud=True,
		chatgpt_ready=False,
		api_ready=True,
	)
	assert missing.engine == "pipeline"
	assert missing.reason == "realtime_unavailable"


def test_unknown_model_uses_harmony_default():
	assert normalize_realtime_model("grok-voice-latest") == DEFAULT_REALTIME_MODEL
	assert normalize_realtime_model("gpt-realtime-2.1-mini") == "gpt-realtime-2.1-mini"


def test_idle_cancel_is_not_a_voice_error():
	from app.services.voice.realtime_lane import benign_realtime_error

	assert benign_realtime_error(
		{
			"type": "error",
			"error": {
				"code": "response_cancel_not_active",
				"message": "Cancellation failed: no active response found",
			},
		}
	)
	assert benign_realtime_error(
		{"type": "error", "error": {"code": "invalid_api_key", "message": "bad key"}}
	) is False


def test_codex_access_token_carries_account_id():
	import base64
	import json

	from app.services.voice.realtime_connect import bearer_web_session

	payload = {
		"https://api.openai.com/auth": {
			"chatgpt_account_id": "acc-1",
			"chatgpt_plan_type": "plus",
		}
	}
	body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
	web = bearer_web_session(f"eyJhbGciOiJub25lIn0.{body}.sig")
	assert web["account_id"] == "acc-1"
	assert web["plan_type"] == "plus"
	assert web["access_token"].startswith("eyJ")


def test_realtime_url_pins_gpt_model():
	url = realtime_ws_url("https://api.openai.com/v1", "gpt-realtime-2.1")
	assert url.startswith("wss://api.openai.com/v1/realtime?")
	assert "model=gpt-realtime-2.1" in url


def test_rewrite_host_replaces_openai():
	url = realtime_ws_url(
		"https://api.openai.com/v1",
		"gpt-realtime-2.1",
		rewrite_host="openai.hesabix.ir",
	)
	assert url.startswith("wss://openai.hesabix.ir/v1/realtime?")
	assert "model=gpt-realtime-2.1" in url


def test_direct_openai_without_proxy_is_refused():
	from app.services.voice.voice_proxy import VoiceProxyConfig, assert_proxy_ready
	from app.services.voice.realtime_connect import RealtimeConnectError

	try:
		assert_proxy_ready(VoiceProxyConfig(), "https://api.openai.com/v1/realtime")
	except RealtimeConnectError as exc:
		assert str(exc) == "VOICE_PROXY_REQUIRED"
	else:
		raise AssertionError("direct openai should fail closed")
	rewritten = assert_proxy_ready(
		VoiceProxyConfig(rewrite_host="openai.hesabix.ir"),
		"https://openai.hesabix.ir/v1/realtime",
	)
	assert rewritten == ""
	payload = session_update_payload(instructions="speak", model="gpt-realtime-2.1")
	tools = payload["session"]["tools"]
	assert tools[0]["name"] == "ask_hesabix"
	assert payload["session"]["model"] == "gpt-realtime-2.1"
	assert payload["session"]["audio"]["input"]["transcription"]["language"] == "fa"
	english = session_update_payload(instructions="speak", model="gpt-realtime-2.1", language="en")
	assert english["session"]["audio"]["input"]["transcription"]["language"] == "en"


def test_cursor_mint_payload_and_grok_session_update():
	from app.services.voice.cursor_voice_mint import grok_voice_ws_url, parse_mint_payload
	from app.services.voice.realtime_connect import grok_session_update_payload

	mint = parse_mint_payload(
		{
			"clientSecret": "secret-1",
			"model": "grok-voice-latest",
			"websocketUrl": "wss://api.x.ai/v1/realtime",
			"voiceId": "eve",
			"useServerVoiceTools": False,
			"sessionPlan": {"instructions": "plan"},
		}
	)
	assert mint.client_secret == "secret-1"
	assert grok_voice_ws_url(mint.websocket_url, mint.model).startswith("wss://api.x.ai/v1/realtime?")
	assert "model=grok-voice-latest" in grok_voice_ws_url(mint.websocket_url, mint.model)
	payload = grok_session_update_payload(
		instructions="speak persian",
		voice_id="eve",
		language="fa",
		session_plan=mint.session_plan,
	)
	assert payload["session"]["voice"] == "eve"
	assert payload["session"]["tools"][0]["name"] == "ask_hesabix"
	assert payload["session"]["audio"]["input"]["transcription"]["model"] == "grok-transcribe"
	assert "plan" in payload["session"]["instructions"]


def test_cursor_mint_rejects_foreign_websocket_host():
	from app.services.voice.cursor_voice_mint import grok_voice_ws_url
	from app.services.voice.realtime_connect import RealtimeConnectError

	try:
		grok_voice_ws_url("wss://evil.example/v1/realtime", "grok-voice-latest")
	except RealtimeConnectError as exc:
		assert str(exc) == "CURSOR_VOICE_HOST_DENIED"
	else:
		raise AssertionError("foreign host should fail")
