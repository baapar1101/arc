import asyncio
import base64

from app.services.voice.realtime_lane import RealtimeLane
from app.services.voice.voice_handoff import linked_channels, offer_sentence, parse_channel_choice


class _User:
	def __init__(self, telegram=None, bale=None, email=None):
		self.telegram_chat_id = telegram
		self.bale_chat_id = bale
		self.email = email


def test_bare_bale_is_not_the_messenger():
	assert parse_channel_choice("بله", ["telegram", "bale"]) is None


def test_to_bale_selects_the_messenger():
	assert parse_channel_choice("به بله بفرست", ["telegram", "bale"]) == "bale"


def test_yes_uses_the_only_linked_channel():
	assert parse_channel_choice("آره", ["email"]) == "email"


def test_yes_with_several_channels_asks_again():
	assert parse_channel_choice("آره", ["telegram", "email"]) is None


def test_decline_is_short_refusal():
	assert parse_channel_choice("نه لازم نیست", ["email"]) == "decline"


def test_a_new_question_is_not_a_channel_choice():
	text = "نه، لیست بدهی‌های قابل پرداخت این ماه را با جزئیات نشان بده و جمع را هم بگو"
	assert parse_channel_choice(text, ["telegram"]) is None


def test_telegram_name_wins_when_it_is_linked():
	assert parse_channel_choice("به تلگرام بفرست", ["telegram", "email"]) == "telegram"


def test_unlinked_channel_is_ignored():
	assert parse_channel_choice("به تلگرام بفرست", ["email"]) is None


def test_offer_names_only_linked_channels():
	user = _User(telegram=10, email="a@b.c")
	sentence = offer_sentence(linked_channels(user))
	assert "تلگرام" in sentence
	assert "ایمیل" in sentence
	assert "بله" not in sentence.split("به")[-1]


class _Socket:
	def __init__(self):
		self.sent = []

	async def send_json(self, payload):
		self.sent.append(payload)

	async def close(self):
		return None


def test_messenger_chunks_stay_under_the_limit():
	from app.services.voice.voice_delivery import _chunks

	parts = _chunks("ا" * 8000)
	assert len(parts) == 3
	assert all(len(part) < 4096 for part in parts)
	assert parts[0].startswith("بخش ۱ از ۳")


def test_function_call_does_not_drop_live_audio():
	asyncio.run(_function_call_keeps_audio())


async def _function_call_keeps_audio():
	socket = _Socket()
	heard = []

	async def on_tool(text):
		assert text == "لیست بدهی"
		return {
			"ok": True,
			"speak": "دو بدهی",
			"display": "| نام | مبلغ |\n| الف | ۱۰۰۰ |",
		}

	async def send_event(_event):
		return None

	async def send_pcm(pcm):
		heard.append(pcm)

	lane = RealtimeLane(
		socket,
		client_rate=24000,
		on_tool=on_tool,
		send_event=send_event,
		send_pcm=send_pcm,
	)
	pcm = b"\x00\x01" * 80
	await lane._on_upstream(
		{
			"type": "response.output_audio.delta",
			"delta": base64.b64encode(pcm).decode("ascii"),
		}
	)
	await lane._on_upstream(
		{
			"type": "response.function_call_arguments.done",
			"call_id": "call-1",
			"name": "ask_hesabix",
			"arguments": '{"request":"لیست بدهی"}',
		}
	)
	if lane._tool_tasks:
		await asyncio.gather(*list(lane._tool_tasks))
	if lane._job_task is not None:
		await lane._job_task
	await lane._on_upstream({"type": "response.created"})
	await lane._on_upstream({"type": "response.done"})
	assert heard
	assert lane._mode != "drop"
	kinds = [item.get("type") for item in socket.sent]
	assert "conversation.item.create" in kinds
	assert "response.create" in kinds
	outputs = [
		item["item"]["output"]
		for item in socket.sent
		if item.get("type") == "conversation.item.create" and item.get("item", {}).get("type") == "function_call_output"
	]
	assert outputs
	assert "under way" in outputs[0]
	assert "۱۰۰۰" not in outputs[0]
	landed = [
		item["item"]
		for item in socket.sent
		if item.get("type") == "conversation.item.create" and item.get("item", {}).get("name") == "work_landed"
	]
	assert landed
	landed_out = next(
		item["item"]["output"]
		for item in socket.sent
		if item.get("type") == "conversation.item.create"
		and item.get("item", {}).get("type") == "function_call_output"
		and "landed" in str(item.get("item", {}).get("output") or "")
	)
	assert "دو بدهی" in landed_out


def test_tool_output_waits_until_the_current_response_ends():
	asyncio.run(_tool_output_waits())


async def _tool_output_waits():
	socket = _Socket()

	async def on_tool(_text):
		return {"ok": True, "speak": "دو بدهی", "display": "دو بدهی"}

	async def send_event(_event):
		return None

	async def send_pcm(_pcm):
		return None

	lane = RealtimeLane(
		socket,
		client_rate=24000,
		on_tool=on_tool,
		send_event=send_event,
		send_pcm=send_pcm,
	)
	lane._response_open = True
	await lane._on_upstream(
		{
			"type": "response.function_call_arguments.done",
			"call_id": "call-2",
			"name": "ask_hesabix",
			"arguments": '{"request":"مانده"}',
		}
	)
	if lane._tool_tasks:
		await asyncio.gather(*list(lane._tool_tasks))
	if lane._job_task is not None:
		await lane._job_task
	assert socket.sent == []
	await lane._on_upstream({"type": "response.done"})
	kinds = [item.get("type") for item in socket.sent]
	assert kinds[:2] == ["conversation.item.create", "response.create"]
	assert "under way" in socket.sent[0]["item"]["output"]
