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
	assert payload["session"]["tools"][1]["name"] == "set_voice_output"
	assert payload["session"]["turn_detection"] == {"type": "server_vad"}
	assert payload["session"]["audio"]["input"]["transcription"]["model"] == "grok-transcribe"
	assert payload["session"]["audio"]["input"]["transcription"]["language_hint"] == "fa"
	assert "plan" in payload["session"]["instructions"]
	auto = grok_session_update_payload(instructions="speak", language="auto")
	assert "language_hint" not in auto["session"]["audio"]["input"]["transcription"]


def test_spoken_voice_and_speed_requests_resolve():
	from app.services.voice.realtime_connect import resolve_voice_output

	woman = resolve_voice_output(voice="با صدای زن", current_voice="helios", current_speed=1.0)
	assert woman["ok"] is True
	assert woman["voice_id"] == "ara"

	named = resolve_voice_output(voice="Eve", current_voice="ara", current_speed=1.0)
	assert named["voice_id"] == "eve"

	faster = resolve_voice_output(speed="تندتر", current_voice="ara", current_speed=1.0)
	assert faster["speed"] == 1.2

	slower = resolve_voice_output(speed="آهسته‌تر", current_voice="ara", current_speed=1.2)
	assert slower["speed"] == 1.0

	exact = resolve_voice_output(speed="1.5x", current_voice="leo", current_speed=1.0)
	assert exact["speed"] == 1.5


def test_grok_in_progress_transcription_stays_one_partial_turn():
	from app.services.voice.realtime_lane import client_transcript_event

	growing = [
		client_transcript_event(
			"conversation.item.input_audio_transcription.completed",
			{"item_id": "item_1", "status": "in_progress", "transcript": "نه لازم"},
		),
		client_transcript_event(
			"conversation.item.input_audio_transcription.updated",
			{"item_id": "item_1", "transcript": "نه لازم نیست هیچ کاری انجام"},
		),
		client_transcript_event(
			"conversation.item.input_audio_transcription.completed",
			{
				"item_id": "item_1",
				"status": "in_progress",
				"transcript": "نه لازم نیست هیچ کاری انجام بده",
			},
		),
	]
	assert [event["type"] for event in growing] == [
		"transcript_partial",
		"transcript_partial",
		"transcript_partial",
	]
	assert [event["text"] for event in growing] == [
		"نه لازم",
		"نه لازم نیست هیچ کاری انجام",
		"نه لازم نیست هیچ کاری انجام بده",
	]
	assert all(event["item_id"] == "item_1" for event in growing)

	final = client_transcript_event(
		"conversation.item.input_audio_transcription.completed",
		{
			"item_id": "item_1",
			"status": "completed",
			"transcript": "نه لازم نیست هیچ کاری انجام بده",
		},
	)
	assert final == {
		"type": "transcript_final",
		"text": "نه لازم نیست هیچ کاری انجام بده",
		"item_id": "item_1",
	}


def test_barge_in_only_after_assistant_audio_started():
	import asyncio
	import base64

	from app.services.voice.realtime_lane import RealtimeLane

	class FakeSocket:
		def __init__(self) -> None:
			self.sent: list[dict] = []

		async def send_json(self, payload: dict) -> None:
			self.sent.append(payload)

		async def close(self) -> None:
			return None

	async def run() -> None:
		events: list[dict] = []
		pcm: list[bytes] = []

		async def on_tool(text: str) -> dict:
			return {"ok": True, "speak": text}

		async def send_event(event: dict) -> None:
			events.append(event)

		async def send_pcm(chunk: bytes) -> None:
			pcm.append(chunk)

		lane = RealtimeLane(
			FakeSocket(),
			client_rate=24000,
			on_tool=on_tool,
			send_event=send_event,
			send_pcm=send_pcm,
		)
		await lane._on_upstream({"type": "input_audio_buffer.speech_started"})
		assert not any(item.get("type") == "response.cancel" for item in lane._socket.sent)
		assert not any(item.get("type") == "playback_clear" for item in events)

		await lane._on_upstream({"type": "response.created"})
		await lane._on_upstream({"type": "input_audio_buffer.speech_started"})
		assert not any(item.get("type") == "response.cancel" for item in lane._socket.sent)

		silence = base64.b64encode(b"\x00\x00" * 240).decode("ascii")
		await lane._on_upstream({"type": "response.output_audio.delta", "delta": silence})
		assert pcm
		await lane._on_upstream({"type": "input_audio_buffer.speech_started"})
		assert any(item.get("type") == "response.cancel" for item in lane._socket.sent)
		assert any(item.get("type") == "playback_clear" for item in events)

	asyncio.run(run())


def test_voice_locale_defaults_to_persian_not_browser_english():
	from app.services.voice.realtime_connect import resolve_voice_locale

	assert resolve_voice_locale(None, "en-US,en;q=0.8") == "fa"
	assert resolve_voice_locale("fa", "en-US") == "fa"
	assert resolve_voice_locale("en", "fa-IR") == "en"
	assert resolve_voice_locale("auto", "en-US") == "auto"


def test_cursor_mint_rejects_foreign_websocket_host():
	from app.services.voice.cursor_voice_mint import grok_voice_ws_url
	from app.services.voice.realtime_connect import RealtimeConnectError

	try:
		grok_voice_ws_url("wss://evil.example/v1/realtime", "grok-voice-latest")
	except RealtimeConnectError as exc:
		assert str(exc) == "CURSOR_VOICE_HOST_DENIED"
	else:
		raise AssertionError("foreign host should fail")
