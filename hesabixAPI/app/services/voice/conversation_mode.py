"""انتخاب موتور گفت‌وگوی صوتی: خط لولهٔ فعلی یا Realtime به سبک هارمونی.

Realtime فقط ChatGPT و مدل‌های gpt-realtime است. گروک در این مسیر نیست.
پیش‌فرض خط لوله است تا قابلیت فعلی بدون تصمیم مدیر عوض نشود.
"""

from __future__ import annotations

from dataclasses import dataclass

CONVERSATION_PIPELINE = "pipeline"
CONVERSATION_REALTIME = "realtime"
CONVERSATION_MODES = (CONVERSATION_PIPELINE, CONVERSATION_REALTIME)

UPSTREAM_AUTO = "auto"
UPSTREAM_CHATGPT = "chatgpt"
UPSTREAM_API = "api"
REALTIME_UPSTREAMS = (UPSTREAM_AUTO, UPSTREAM_CHATGPT, UPSTREAM_API)

DEFAULT_REALTIME_MODEL = "gpt-realtime-2.1"
REALTIME_MODELS = (
	"gpt-realtime-2.1",
	"gpt-realtime-2.1-mini",
	"gpt-realtime",
)
REALTIME_SAMPLE_RATE_HZ = 24000
REALTIME_VOICE = "marin"


@dataclass(frozen=True)
class ConversationChoice:
	engine: str
	provider: str | None
	model: str
	reason: str

	@property
	def uses_realtime(self) -> bool:
		return self.engine == CONVERSATION_REALTIME


def normalize_conversation_mode(value: str | None) -> str:
	raw = (value or CONVERSATION_PIPELINE).strip().lower()
	if raw in CONVERSATION_MODES:
		return raw
	return CONVERSATION_PIPELINE


def normalize_realtime_upstream(value: str | None) -> str:
	raw = (value or UPSTREAM_AUTO).strip().lower()
	if raw in REALTIME_UPSTREAMS:
		return raw
	return UPSTREAM_AUTO


def normalize_realtime_model(value: str | None) -> str:
	raw = (value or "").strip()
	if raw in REALTIME_MODELS:
		return raw
	return DEFAULT_REALTIME_MODEL


def choose_conversation(
	*,
	mode: str | None,
	upstream: str | None,
	allow_cloud: bool,
	chatgpt_ready: bool,
	api_ready: bool,
	model: str | None = None,
) -> ConversationChoice:
	"""اگر Realtime ممکن نباشد، همان خط لوله برمی‌گردد و دلیل در reason است."""
	chosen_model = normalize_realtime_model(model)
	selected = normalize_conversation_mode(mode)
	if selected != CONVERSATION_REALTIME:
		return ConversationChoice(
			engine=CONVERSATION_PIPELINE,
			provider=None,
			model=chosen_model,
			reason="policy",
		)
	if not allow_cloud:
		return ConversationChoice(
			engine=CONVERSATION_PIPELINE,
			provider=None,
			model=chosen_model,
			reason="cloud_disabled",
		)
	route = normalize_realtime_upstream(upstream)
	provider = _pick_provider(route, chatgpt_ready=chatgpt_ready, api_ready=api_ready)
	if provider is None:
		return ConversationChoice(
			engine=CONVERSATION_PIPELINE,
			provider=None,
			model=chosen_model,
			reason="realtime_unavailable",
		)
	return ConversationChoice(
		engine=CONVERSATION_REALTIME,
		provider=provider,
		model=chosen_model,
		reason="selected",
	)


def _pick_provider(route: str, *, chatgpt_ready: bool, api_ready: bool) -> str | None:
	"""ترتیب هارمونی: نشست ChatGPT اول، بعد کلید API مدل GPT."""
	if route == UPSTREAM_CHATGPT:
		return UPSTREAM_CHATGPT if chatgpt_ready else None
	if route == UPSTREAM_API:
		return UPSTREAM_API if api_ready else None
	if chatgpt_ready:
		return UPSTREAM_CHATGPT
	if api_ready:
		return UPSTREAM_API
	return None
