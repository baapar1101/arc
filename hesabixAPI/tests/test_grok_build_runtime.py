from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import pytest

from app.services.ai.ai_agent_run import AgentRunState
from app.services.ai.grok_build_catalog import GrokCatalogItem
from app.services.ai.grok_build_runtime import (
    GROK_AGENT_ID_KEY,
    GROK_ALLOWED_TOOLS,
    GROK_DISALLOWED_TOOLS,
    GrokDriverResult,
    attach_grok_agent_id,
    build_grok_prompt,
    extract_grok_agent_id,
    extract_message_images,
    grok_user_message,
    should_run_grok_build_chat,
    stream_grok_build_chat,
    write_message_files,
)
from app.services.ai.ai_provider import GrokBuildProvider
from app.services.ai.ai_write_approval_turn import SILENT_WRITE_APPROVAL_LLM_TURN


class _Service:
    def __init__(self, provider: str = "grok_build", *, byok: bool = False, depth: int = 0):
        self._provider = provider
        self._byok = byok
        self._subagent_depth = depth
        self.config = SimpleNamespace(is_active=True, temperature=0.2, max_tokens=1000)
        self.ctx = SimpleNamespace(get_calendar_type=lambda: "jalali", get_user_id=lambda: 1)
        self.db = None
        self.business_id = 1
        self._turn_activated_skills = []
        self._grok_api_key_loader = lambda: "test-key"

    def _is_byok_subscription(self) -> bool:
        return self._byok

    def get_effective_provider_type(self, **kwargs):
        return self._provider

    def get_effective_model_api_id(self, **kwargs):
        return "composer-2.5"

    def get_effective_model_code(self, **kwargs):
        return "composer-2.5"

    def get_requested_model_code(self):
        return "composer-2.5"


class _FakeDriver:
    def __init__(self, events, result=None):
        self.events = list(events)
        self.result = result or GrokDriverResult(
            agent_id="bc-test-agent",
            status="finished",
            text="گزارش آماده است.",
            usage={"input_tokens": 8, "output_tokens": 3, "total_tokens": 11},
        )
        self.requests = []

    def iter_messages(self, request):
        self.requests.append(request)
        yield from self.events
        yield ("__grok_result__", self.result)


def _item() -> GrokCatalogItem:
    return GrokCatalogItem(
        name="search_invoices",
        description="find invoices",
        category="sales",
        parameters_schema={"type": "object", "properties": {}},
        read_only=True,
        requires_approval=False,
        keywords=("invoice",),
        aliases=(),
        search_text="search_invoices find invoices",
    )


def test_should_run_only_for_isolated_grok_chat():
    assert should_run_grok_build_chat(_Service(), use_function_calling=True) is True
    assert should_run_grok_build_chat(_Service(), use_function_calling=False) is False
    assert should_run_grok_build_chat(_Service("openai"), use_function_calling=True) is False
    assert should_run_grok_build_chat(_Service(byok=True), use_function_calling=True) is False
    assert should_run_grok_build_chat(_Service(depth=1), use_function_calling=True) is False


def test_prompt_resume_and_approval_paths():
    full = build_grok_prompt(
        system_text="sys",
        messages=[{"role": "user", "content": "فروش این ماه؟"}],
        user_query="فروش این ماه؟",
        resume=False,
        approve_writes=False,
    )
    assert "search_hesabix_tools" in full
    assert "call task" in full
    assert "run_hesabix_tool" in full
    assert "APPROVAL_REQUIRED" in full
    assert "webSearch" in full
    assert "webFetch" in full
    assert "updateTodos" in full
    assert "ask_user" in full
    assert "فروش این ماه؟" in full
    offline = build_grok_prompt(
        system_text="sys",
        messages=[{"role": "user", "content": "فروش این ماه؟"}],
        user_query="فروش این ماه؟",
        resume=False,
        approve_writes=False,
        web_search_enabled=False,
    )
    assert "turned off" in offline
    assert "You can use webSearch" not in offline
    sovereign = build_grok_prompt(
        system_text="sys",
        messages=[{"role": "user", "content": "فاکتور را حذف کن"}],
        user_query="فاکتور را حذف کن",
        resume=False,
        approve_writes=False,
        execution_mode="sovereign",
    )
    assert "Do not ask the user to confirm a write" not in sovereign
    assert "APPROVAL_REQUIRED" in sovereign
    resumed = build_grok_prompt(
        system_text="sys",
        messages=[{"role": "user", "content": "و بدهکاران؟"}],
        user_query="و بدهکاران؟",
        resume=True,
        approve_writes=False,
    )
    assert "Continue this conversation" in resumed
    approved = build_grok_prompt(
        system_text="sys",
        messages=[{"role": "user", "content": "ok"}],
        user_query="ok",
        resume=True,
        approve_writes=True,
        approved_write_calls=[
            {
                "function": "create_person",
                "arguments": {"name": "علی", "mobile": "0912"},
            }
        ],
    )
    assert SILENT_WRITE_APPROVAL_LLM_TURN in approved
    assert "create_person" in approved
    assert "علی" in approved
    assert "0912" in approved


def test_prompt_skips_base64_image_payload():
    huge = "A" * 4000
    full = build_grok_prompt(
        system_text="sys",
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "این فاکتور را ثبت کن"},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{huge}"},
                    },
                ],
            }
        ],
        user_query="این فاکتور را ثبت کن",
        resume=False,
        approve_writes=False,
    )
    assert "این فاکتور را ثبت کن" in full
    assert huge not in full
    assert "data:image/jpeg;base64" not in full


def test_extract_images_and_write_files(tmp_path):
    import base64

    jpeg = base64.b64encode(b"fake-jpeg").decode("ascii")
    pdf = base64.b64encode(b"%PDF-1.4 fake").decode("ascii")
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "فاکتور"},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{jpeg}"}},
                {"type": "file", "file": {"filename": "inv.pdf", "mime": "application/pdf", "data": pdf}},
            ],
        }
    ]
    images = extract_message_images(messages)
    assert images == [{"data": jpeg, "mime_type": "image/jpeg"}]
    rels = write_message_files(tmp_path, messages)
    assert rels == ["uploads/inv.pdf"]
    assert (tmp_path / "uploads" / "inv.pdf").read_bytes().startswith(b"%PDF")
    payload = grok_user_message("hello", images)
    assert payload["text"] == "hello"
    assert payload["images"][0]["mime_type"] == "image/jpeg"


def test_agent_id_roundtrip():
    packed = attach_grok_agent_id({"search_invoices": {"ok": True}}, "agent-9")
    assert packed[GROK_AGENT_ID_KEY] == "agent-9"
    assert extract_grok_agent_id(packed) == "agent-9"
    assert extract_grok_agent_id({"x": 1}) is None


@pytest.mark.asyncio
async def test_stream_maps_sdk_events_and_stores_agent_id(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.authorized_catalog_items",
        lambda context, registry=None: [_item()],
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.catalog_workspace_root",
        lambda session_id: tmp_path,
    )
    class _DebtorsDriver(_FakeDriver):
        def iter_messages(self, request):
            self.requests.append(request)
            request.session.function_calls.append(
                {"id": "grok_1", "name": "get_debtors_report", "arguments": {}}
            )
            request.session.function_results["grok_1"] = {
                "name": "get_debtors_report",
                "result": {
                    "items": [
                        {
                            "id": 164649,
                            "code": 1,
                            "alias_name": "مبین امین",
                            "balance": -6543250000,
                        }
                    ],
                    "summary": {"total_count": 1, "total_debt": 6543250000},
                },
            }
            yield from self.events
            yield ("__grok_result__", self.result)

    driver = _DebtorsDriver(
        [
            {"type": "thinking", "text": "Looking up invoices"},
            {
                "type": "tool_call",
                "name": "run_hesabix_tool",
                "status": "running",
                "call_id": "t1",
                "args": {"name": "search_invoices", "arguments": {"q": "A"}},
            },
            {
                "type": "tool_call",
                "name": "run_hesabix_tool",
                "status": "completed",
                "call_id": "t1",
                "args": {"name": "search_invoices", "arguments": {"q": "A"}},
                "result": {"rows": [1]},
            },
            {"type": "assistant", "text": "یک فاکتور پیدا شد."},
            {"type": "usage", "usage": {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7}},
        ]
    )
    service = _Service()
    chunks = []
    async for chunk in stream_grok_build_chat(
        service,
        messages=[{"role": "user", "content": "فاکتورهای امروز"}],
        prebuilt_system_prompt="You are Hesabix.",
        agent_run=AgentRunState(run_id="run1", needs_tools=True),
        chat_language="fa",
        driver=driver,
        session_id=12,
    ):
        chunks.append(chunk)

    events = [c.get("event") for c in chunks]
    assert "tool_start" in events
    assert "tool_end" in events
    assert any(c.get("kind") == "reasoning" for c in chunks)
    assert any(c.get("delta", {}).get("content") == "یک فاکتور پیدا شد." for c in chunks)
    done = chunks[-1]
    assert done["done"] is True
    assert done["awaiting_approval"] is False
    assert done["final_content"] == "یک فاکتور پیدا شد."
    assert done["function_results"][GROK_AGENT_ID_KEY] == "bc-test-agent"
    assert done["citations"]
    assert done["citations"][0]["id"] == 164649
    assert done["function_results"]["_citations"][0]["name"] == "مبین امین"
    assert driver.requests[0].model == "composer-2.5"
    assert "search_hesabix_tools" in driver.requests[0].prompt
    assert "Do not use shell" in driver.requests[0].prompt
    assert "out/" in driver.requests[0].prompt
    assert "create_chat_file" in driver.requests[0].prompt
    assert "render_chat_pdf" in driver.requests[0].prompt
    assert driver.requests[0].web_search_enabled is True
    # usage استریم نباید با usage تجمعی نتیجه دوباره جمع شود.
    assert done["usage"]["input_tokens"] == 5
    assert done["usage"]["output_tokens"] == 2


def test_stream_attaches_images_and_files(monkeypatch, tmp_path):
    import asyncio
    import base64

    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.authorized_catalog_items",
        lambda context, registry=None: [_item()],
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.catalog_workspace_root",
        lambda session_id: tmp_path,
    )
    jpeg = base64.b64encode(b"img").decode("ascii")
    pdf = base64.b64encode(b"%PDF").decode("ascii")
    driver = _FakeDriver([{"type": "assistant", "text": "خواندم."}])

    async def _run():
        chunks = []
        async for chunk in stream_grok_build_chat(
            _Service(),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "این فاکتور"},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{jpeg}"}},
                        {"type": "file", "file": {"filename": "a.pdf", "data": pdf}},
                    ],
                }
            ],
            prebuilt_system_prompt="sys",
            driver=driver,
            session_id=44,
            chat_language="fa",
        ):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(_run())
    req = driver.requests[0]
    assert req.images and req.images[0]["mime_type"] == "image/jpeg"
    assert jpeg not in req.prompt
    assert "uploads/a.pdf" in req.prompt
    assert (tmp_path / "uploads" / "a.pdf").exists()
    assert chunks[-1]["done"] is True


@pytest.mark.asyncio
async def test_stream_pauses_on_approval(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.authorized_catalog_items",
        lambda context, registry=None: [_item()],
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.catalog_workspace_root",
        lambda session_id: tmp_path,
    )

    class _ApprovalDriver(_FakeDriver):
        def iter_messages(self, request):
            self.requests.append(request)
            request.session.stop_for_approval = True
            request.session.function_calls.append(
                {"id": "grok_1", "name": "create_invoice", "arguments": {"person_id": 1}}
            )
            request.session.function_results["grok_1"] = {
                "name": "create_invoice",
                "result": {
                    "error": "APPROVAL_REQUIRED",
                    "function": "create_invoice",
                    "label": "ایجاد فاکتور",
                    "arguments": {"person_id": 1},
                    "message": "need approval",
                },
            }
            yield {
                "type": "tool_call",
                "name": "run_hesabix_tool",
                "status": "completed",
                "call_id": "grok_1",
                "args": {"name": "create_invoice", "arguments": {"person_id": 1}},
                "result": request.session.function_results["grok_1"]["result"],
            }
            yield ("__grok_result__", self.result)

    service = _Service()
    chunks = []
    async for chunk in stream_grok_build_chat(
        service,
        messages=[{"role": "user", "content": "فاکتور بساز"}],
        prebuilt_system_prompt="sys",
        execution_mode="supervised",
        driver=_ApprovalDriver([]),
        session_id=3,
        chat_language="fa",
    ):
        chunks.append(chunk)
    done = chunks[-1]
    assert done["done"] is True
    assert done["awaiting_approval"] is True
    assert done["final_content"]


def test_stream_can_disable_web_search(monkeypatch, tmp_path):
    import asyncio

    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.authorized_catalog_items",
        lambda context, registry=None: [_item()],
    )
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.catalog_workspace_root",
        lambda session_id: tmp_path,
    )
    driver = _FakeDriver([{"type": "assistant", "text": "بدون وب"}])

    async def _run():
        chunks = []
        async for chunk in stream_grok_build_chat(
            _Service(),
            messages=[{"role": "user", "content": "قیمت دلار؟"}],
            prebuilt_system_prompt="sys",
            driver=driver,
            session_id=21,
            chat_language="fa",
            web_search_enabled=False,
        ):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(_run())
    assert driver.requests[0].web_search_enabled is False
    assert "turned off" in driver.requests[0].prompt
    assert chunks[-1]["done"] is True


def test_grok_build_provider_stays_text_only(monkeypatch, tmp_path):
    monkeypatch.setenv("HESABIX_SUPPORT_SRC_DIR", str(tmp_path / "missing-support-src"))
    captured = {}

    class Agent:
        @staticmethod
        def prompt(prompt, options):
            captured["tools"] = getattr(options, "tools", "missing")
            captured["prompt"] = prompt
            return SimpleNamespace(status="finished", result="ticket reply", error_message=None)

    class AgentOptions:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.tools = kwargs.get("tools")
            self.api_key = kwargs.get("api_key")
            self.model = kwargs.get("model")
            self.local = kwargs.get("local")

    class LocalAgentOptions:
        def __init__(self, **kwargs):
            captured["local_kwargs"] = kwargs
            self.cwd = kwargs.get("cwd")
            self.setting_sources = kwargs.get("setting_sources")

    try:
        import cursor_sdk as sdk
    except ImportError:
        sdk = ModuleType("cursor_sdk")
        monkeypatch.setitem(sys.modules, "cursor_sdk", sdk)
    monkeypatch.setattr(sdk, "Agent", Agent, raising=False)
    monkeypatch.setattr(sdk, "AgentOptions", AgentOptions, raising=False)
    monkeypatch.setattr(sdk, "LocalAgentOptions", LocalAgentOptions, raising=False)
    monkeypatch.setattr(
        "app.services.ai.grok_build_login.apply_grok_runtime_env",
        lambda: None,
    )
    provider = GrokBuildProvider("key")
    result = provider.chat_completion(
        [{"role": "user", "content": "سلام"}],
        model="composer-2.5",
        max_tokens=32,
        temperature=0.2,
        tools=[{"type": "function", "function": {"name": "search_invoices"}}],
    )
    assert captured["tools"] == []
    assert "shell" not in GROK_ALLOWED_TOOLS
    assert "shell" in GROK_DISALLOWED_TOOLS
    assert "task" in GROK_ALLOWED_TOOLS
    assert "task" not in GROK_DISALLOWED_TOOLS
    assert "edit" in GROK_ALLOWED_TOOLS
    assert "edit" not in GROK_DISALLOWED_TOOLS
    assert "webSearch" in GROK_ALLOWED_TOOLS
    assert "webFetch" in GROK_ALLOWED_TOOLS
    assert "updateTodos" in GROK_ALLOWED_TOOLS
    assert "readTodos" in GROK_ALLOWED_TOOLS
    assert result["message"]["content"] == "ticket reply"
    assert result["message"]["function_calls"] is None
