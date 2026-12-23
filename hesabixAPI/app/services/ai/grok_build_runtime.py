"""Grok Build chat runtime: Hesabix supplies tools, Composer drives the loop."""
from __future__ import annotations

import asyncio
import base64
import logging
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional, Sequence

from app.core.json_safe import json_dumps_safe, json_safe_value
from app.core.responses import ApiError
from app.services.ai.ai_agent_run import (
    AGENT_RUN_PHASE_AGENT_LOOP,
    AGENT_RUN_PHASE_DONE,
    AGENT_RUN_PHASE_ERROR,
    AgentRunState,
    status_for_stop,
)
from app.services.ai.ai_content_sanitize import sanitize_assistant_content
from app.services.ai.ai_execution_policy import (
    EXECUTION_MODE_SOVEREIGN,
    resolve_execution_mode,
)
from app.services.ai.ai_system_prompt import (
    StructuredSystemPrompt,
    coerce_structured_system_prompt,
)
from app.services.ai.ai_tool_keys import status_event
from app.services.ai.ai_trace import finalize_trace_steps_for_persist
from app.services.ai.ai_usage_accumulate import LoopUsageAccumulator, empty_usage
from app.services.ai.ai_write_approval_turn import SILENT_WRITE_APPROVAL_LLM_TURN
from app.services.ai.ai_write_guard import (
    build_approval_pause_content,
    is_write_guard_stop_result,
)
from app.services.ai.grok_build_catalog import (
    authorized_catalog_items,
    catalog_items_for_execution_mode,
    write_catalog_workspace,
)
from app.services.ai.grok_build_events import (
    ANSWER_STEP_ID,
    GrokEventMapper,
    coerce_stream_text,
    lookup_tool_result,
    usage_payload,
)
from app.services.ai.grok_build_tools import (
    GrokToolSession,
    custom_tool_specs,
)

logger = logging.getLogger(__name__)

GROK_PROVIDER = "grok_build"
GROK_AGENT_ID_KEY = "_grok_build_agent_id"
GROK_ALLOWED_TOOLS: tuple[str, ...] = (
    "mcp",
    "read",
    "grep",
    "glob",
    "ls",
    "edit",
    "delete",
    "updateTodos",
    "readTodos",
    "webSearch",
    "webFetch",
    "task",
)
GROK_DISALLOWED_TOOLS: tuple[str, ...] = ("shell",)
GROK_WEB_TOOLS: tuple[str, ...] = ("webSearch", "webFetch")
_SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")
_DATA_URL_RE = re.compile(r"^data:([^;]+);base64,(.+)$", re.DOTALL | re.IGNORECASE)

_CATALOG_INSTRUCTIONS = (
    "You are the Hesabix business assistant. Composer drives this conversation.\n"
    "You have no business data except tool results. Never invent ids, invoices, "
    "balances, or people.\n"
    "This workspace is a catalog of tools the current user is allowed to call.\n"
    "Workflow:\n"
    "1. Call search_hesabix_tools (or read INDEX.md / domains/) to find a tool.\n"
    "2. Call get_hesabix_tool_schema before the first run of that tool.\n"
    "3. Call run_hesabix_tool with the exact name and arguments.\n"
    "Do not use shell. Read catalog files if useful.\n"
    "For multi-part work, call updateTodos to show the plan, then keep those todos current.\n"
    "You can also call create_session_plan, update_session_todo, and start_background_goal "
    "through run_hesabix_tool.\n"
    "If a decision or missing fact would change the work, call ask_user and stop.\n"
    "For multi-part work, call task to give a child one self-contained piece, "
    "then combine the child results yourself.\n"
    "Children keep your tools, workspace, and write-approval rules. "
    "They must use run_hesabix_tool for Hesabix data and must not use shell.\n"
    "You may create and edit text files only inside out/.\n"
    "Allowed text output types: .csv .xml .md .txt .json .html.\n"
    "When the user asks for Excel, Word, or a plain PDF, call create_chat_file with that format.\n"
    "When the user asks for a designed PDF report, write the HTML and CSS in out/ and call render_chat_pdf. "
    "You own the layout, colors, and sections. Use design technique: hierarchy, a cover only when it helps, KPI cards, charts, and readable tables. "
    "Do not reuse one fixed cover or one fixed layout for every report. "
    "Show the business name and business details from the data. Hesabix logo and name are optional. "
    "Use the currency from the data. Do not add amounts in different currencies. Keep FX revaluation separate. "
    "Format numbers with thousand separators, and scale large chart numbers with a clear multiplier note. "
    "The server adds Persian fonts and can draw optional data-chart placeholders. "
    "Read numbers from data/. Do not invent rows.\n"
    "Do not use shell or Python to convert files.\n"
    "Do not write .xml as a substitute for .xlsx, and do not change the format of a file the user asked for.\n"
    "Read tool results from data/ before you write a file. Do not invent rows.\n"
    "Do not modify catalog files, data/, or uploads/.\n"
    "After writing a file, tell the user it is ready to download in this chat.\n"
    "If an installed skill matches the task and its full instructions are not already in the prompt, "
    "call load_ai_skill with that slug and follow the returned body.\n"
    "If no installed skill fits, call search_ai_skills, then load_ai_skill when the skill is allowed.\n"
    "If the user asks to save a procedure for later chats, call create_native_ai_skill. "
    "That tool creates the skill and installs it on this business for future conversations.\n"
)

_WEB_ENABLED_INSTRUCTIONS = (
    "You can use webSearch and webFetch for public information that may be current, "
    "such as news, prices, laws, rates, or product facts.\n"
    "Business invoices, balances, inventory, and people still come only from Hesabix tools. "
    "Do not search the web for data that Hesabix tools can answer.\n"
    "When you use a web result, say that it came from the web.\n"
    "Children cannot search or fetch the web. Do that work yourself, then give a child "
    "only the Hesabix piece.\n"
)

_WEB_DISABLED_INSTRUCTIONS = (
    "Web search and web fetch are turned off for this conversation. "
    "Do not try to browse the internet. Use Hesabix tools and this conversation.\n"
)


def _catalog_instructions(
    execution_mode: Optional[str],
    web_search_enabled: bool = True,
) -> str:
    web_block = (
        _WEB_ENABLED_INSTRUCTIONS if web_search_enabled else _WEB_DISABLED_INSTRUCTIONS
    )
    if resolve_execution_mode(execution_mode) == EXECUTION_MODE_SOVEREIGN:
        return (
            _CATALOG_INSTRUCTIONS
            + web_block
            + "Execute every allowed write directly. Do not ask the user to confirm a write.\n"
        )
    return (
        _CATALOG_INSTRUCTIONS
        + web_block
        + "If a write returns APPROVAL_REQUIRED, stop and wait for the user to confirm "
        "in the Hesabix UI.\n"
    )


def _message_text(content: Any) -> str:
    from app.services.ai.ai_tool_intent import message_content_text

    return message_content_text(content)


def _last_user_content(messages: Sequence[Dict[str, Any]]) -> Any:
    for msg in reversed(list(messages or [])):
        if str(msg.get("role") or "").lower() == "user":
            return msg.get("content")
    return None


def extract_message_images(messages: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """تصویرهای data-URI پیام آخر را برای SDKImage آماده می‌کند."""
    content = _last_user_content(messages)
    if not isinstance(content, list):
        return []
    images: List[Dict[str, Any]] = []
    for item in content:
        if not isinstance(item, dict) or item.get("type") != "image_url":
            continue
        raw = item.get("image_url")
        url = ""
        if isinstance(raw, dict):
            url = str(raw.get("url") or "")
        elif isinstance(raw, str):
            url = raw
        match = _DATA_URL_RE.match(url.strip())
        if not match:
            continue
        mime = (match.group(1) or "image/jpeg").strip() or "image/jpeg"
        data = (match.group(2) or "").strip()
        if data:
            images.append({"data": data, "mime_type": mime})
    return images


def _safe_filename(name: str, fallback: str) -> str:
    base = Path(str(name or "").strip() or fallback).name
    cleaned = _SAFE_FILENAME.sub("_", base).strip("._") or fallback
    return cleaned[:80]


def write_message_files(workspace: Path, messages: Sequence[Dict[str, Any]]) -> List[str]:
    """فایل‌های پیوست پیام آخر را داخل workspace می‌نویسد."""
    content = _last_user_content(messages)
    if not isinstance(content, list):
        return []
    out_dir = workspace / "uploads"
    rels: List[str] = []
    for index, item in enumerate(content):
        if not isinstance(item, dict) or item.get("type") != "file":
            continue
        info = item.get("file") if isinstance(item.get("file"), dict) else {}
        raw = str(info.get("data") or "")
        if not raw:
            continue
        try:
            data = base64.b64decode(raw, validate=False)
        except Exception:
            continue
        if not data:
            continue
        filename = _safe_filename(str(info.get("filename") or ""), f"file-{index + 1}.bin")
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / filename
        path.write_bytes(data)
        rels.append(f"uploads/{filename}")
    return rels


def grok_user_message(prompt: str, images: Optional[Sequence[Dict[str, Any]]] = None) -> Any:
    if images:
        return {"text": prompt, "images": list(images)}
    return prompt


def _is_stale_agent_error(exc: BaseException) -> bool:
    text = str(exc or "").lower()
    return any(
        token in text
        for token in (
            "already has active run",
            "unknown agent",
            "failed_precondition",
            "not_found",
        )
    )


class _QuietAgentClose:
    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx

    def __enter__(self) -> Any:
        return self._ctx.__enter__()

    def __exit__(self, *exc: Any) -> bool:
        try:
            return bool(self._ctx.__exit__(*exc))
        except Exception:
            logger.debug("Grok agent close failed", exc_info=True)
            return False


@dataclass
class GrokDriverResult:
    agent_id: Optional[str] = None
    status: str = "finished"
    text: str = ""
    usage: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


@dataclass
class GrokDriverRequest:
    prompt: str
    model: str
    api_key: str
    workspace: Path
    session: GrokToolSession
    resume_agent_id: Optional[str] = None
    custom_tools: Optional[Dict[str, Any]] = None
    images: List[Dict[str, Any]] = field(default_factory=list)
    session_id: Optional[int] = None
    hesabix_run_id: Optional[str] = None
    web_search_enabled: bool = True


class CursorSdkDriver:
    """Thin sync wrapper around cursor_sdk Agent.create/resume/send."""

    def iter_messages(self, request: GrokDriverRequest):
        from app.services.ai.grok_build_login import apply_grok_runtime_env

        apply_grok_runtime_env()
        from app.services.ai.grok_build_inherit import grok_chat_tool_policy

        allowed_tools, disallowed_tools = grok_chat_tool_policy(
            web_enabled=bool(request.web_search_enabled)
        )
        try:
            from cursor_sdk import Agent, AgentOptions, LocalAgentOptions
        except ImportError as exc:
            raise RuntimeError(
                "cursor-sdk is not installed. Install it in the API environment to use Grok Build."
            ) from exc

        tools = custom_tool_specs(request.session)
        options = AgentOptions(
            api_key=request.api_key,
            model=request.model or "composer-2.5",
            tools=list(allowed_tools),
            disallowed_tools=list(disallowed_tools),
            local=LocalAgentOptions(
                cwd=str(request.workspace),
                setting_sources=[],
                custom_tools=request.custom_tools or tools,
            ),
        )
        message = grok_user_message(request.prompt, request.images)
        send_options = {"local": {"force": True}}

        def stream_agent(agent: Any):
            agent_id = getattr(agent, "agent_id", None) or getattr(agent, "agentId", None)
            run = agent.send(message, send_options)
            from app.services.ai.ai_grok_steer import bind_live_grok_run, unbind_live_grok_run

            bind_live_grok_run(request.session_id, run, request.hesabix_run_id)
            stream = run.stream() if hasattr(run, "stream") else run.messages()
            try:
                for item in stream:
                    yield item
                    if request.session.stop_for_approval or request.session.stop_for_question:
                        try:
                            if hasattr(run, "supports") and run.supports("cancel"):
                                run.cancel()
                            elif hasattr(run, "cancel"):
                                run.cancel()
                        except Exception:
                            logger.debug("Grok run cancel after approval failed", exc_info=True)
                        break
            finally:
                unbind_live_grok_run(request.session_id, run)
            waited = None
            try:
                waited = run.wait()
            except Exception as exc:
                logger.warning("Grok run.wait failed: %s", exc)
            status = getattr(waited, "status", None) or getattr(run, "status", None) or "finished"
            text = coerce_stream_text(
                getattr(waited, "result", None) or getattr(run, "result", None) or ""
            )
            usage = getattr(waited, "usage", None) or getattr(run, "usage", None)
            error_message = getattr(waited, "error_message", None) or getattr(
                run, "error_message", None
            )
            yield (
                "__grok_result__",
                GrokDriverResult(
                    agent_id=str(agent_id) if agent_id else None,
                    status=str(status or "finished"),
                    text=str(text or ""),
                    usage=usage_payload(usage) if usage else None,
                    error_message=str(error_message) if error_message else None,
                ),
            )

        ctx = None
        resumed = False
        if request.resume_agent_id:
            try:
                ctx = Agent.resume(request.resume_agent_id, options)
                resumed = True
            except Exception as exc:
                logger.warning(
                    "Grok agent resume failed (%s); creating a new agent",
                    exc,
                )
                ctx = None
        if ctx is None:
            ctx = Agent.create(options)
            resumed = False

        try:
            with _QuietAgentClose(ctx) as agent:
                yield from stream_agent(agent)
                return
        except Exception as exc:
            if not resumed or not _is_stale_agent_error(exc):
                raise
            logger.warning(
                "Grok resumed agent is stale (%s); creating a new agent",
                exc,
            )

        with _QuietAgentClose(Agent.create(options)) as agent:
            yield from stream_agent(agent)


def _activate_turn_skills(service: Any, business_id: Optional[int], user_query: str) -> None:
    if not business_id or getattr(service, "db", None) is None:
        return
    try:
        from app.services.ai.ai_skill_runtime import get_runtime_skill_context

        skill_ctx = get_runtime_skill_context(service.db, int(business_id), user_query or "")
        activated = skill_ctx.get("activated") or []
        service._turn_activated_skills = [
            {
                "slug": getattr(item, "skill_slug", None),
                "description": (getattr(item, "description", None) or "")[:180],
            }
            for item in activated
            if getattr(item, "skill_slug", None)
        ]
    except Exception:
        logger.debug("Grok skill activation failed", exc_info=True)


def _todo_snapshot(service: Any, session_id: Optional[int]) -> Optional[Dict[str, Any]]:
    if not session_id or getattr(service, "db", None) is None:
        return None
    try:
        from app.services.ai.ai_grok_todos import snapshot_session_todos

        expire = getattr(service.db, "expire_all", None)
        if callable(expire):
            expire()
        return snapshot_session_todos(service.db, int(session_id))
    except Exception:
        logger.debug("Could not snapshot session todos", exc_info=True)
        return None


def _drain_or_refresh_todos(service: Any, session_id: Optional[int], item: Any) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    try:
        from app.services.ai.ai_session_todo_events import drain_session_todo_sse

        events.extend(drain_session_todo_sse())
    except Exception:
        pass
    if not session_id or getattr(service, "db", None) is None:
        return events
    name = ""
    args: Any = {}
    status = ""
    try:
        from app.services.ai.grok_build_events import tool_call_fields

        fields = tool_call_fields(item)
        name = str(fields.get("name") or "")
        args = fields.get("args") or {}
        status = str(fields.get("status") or "")
    except Exception:
        return events
    from app.services.ai.grok_build_tools import display_tool_name
    from app.services.ai.ai_grok_todos import (
        is_cursor_todo_tool,
        is_session_todo_tool,
        sync_cursor_todos_to_session,
    )

    shown = display_tool_name(name, args)
    done = status in ("completed", "complete", "success", "ok") or (
        not status and fields.get("result") is not None
    )
    if is_cursor_todo_tool(shown) and done:
        try:
            from adapters.db.session import get_db_session

            with get_db_session() as db:
                sync_cursor_todos_to_session(db, int(session_id), args)
        except Exception:
            logger.debug("Could not sync Grok todos", exc_info=True)
    if is_cursor_todo_tool(shown) or is_session_todo_tool(shown):
        snapshot = _todo_snapshot(service, session_id)
        if snapshot:
            events.append(snapshot)
    return events


def _schedule_grok_goal_notice(
    service: Any,
    session_id: Optional[int],
    content: str,
    awaiting_approval: bool,
) -> None:
    if not session_id or getattr(service, "db", None) is None:
        return
    try:
        from app.services.ai.ai_background_goal import (
            open_background_goal_title,
            schedule_goal_notice,
        )

        title = getattr(service, "_background_goal_title", None) or open_background_goal_title(
            service.db, int(session_id)
        )
        if not title:
            return
        schedule_goal_notice(
            user_id=int(service.ctx.get_user_id()),
            title=str(title),
            body=content or "",
            awaiting_approval=bool(awaiting_approval),
            stop_reason=None,
        )
    except Exception:
        logger.debug("Grok goal notice skipped", exc_info=True)


def should_run_grok_build_chat(service: Any, *, use_function_calling: bool) -> bool:
    """Isolated Grok chat path. Tickets, BYOK, subagents, and other providers stay out."""
    if not use_function_calling:
        return False
    if getattr(service, "_subagent_depth", 0) > 0:
        return False
    is_byok = getattr(service, "_is_byok_subscription", None)
    try:
        if callable(is_byok) and is_byok():
            return False
    except Exception:
        pass
    getter = getattr(service, "get_effective_provider_type", None)
    if not callable(getter):
        return False
    try:
        ptype = (getter() or "").strip().lower()
    except Exception:
        return False
    return ptype == GROK_PROVIDER


def extract_grok_agent_id(function_results: Any) -> Optional[str]:
    if not isinstance(function_results, dict):
        return None
    raw = function_results.get(GROK_AGENT_ID_KEY)
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def attach_grok_agent_id(
    function_results: Optional[Dict[str, Any]],
    agent_id: Optional[str],
) -> Dict[str, Any]:
    merged = dict(function_results or {})
    if agent_id:
        merged[GROK_AGENT_ID_KEY] = agent_id
    return merged


def load_stored_grok_agent_id(
    service: Any,
    session_id: Optional[int],
    messages: Optional[Sequence[Dict[str, Any]]] = None,
) -> Optional[str]:
    for msg in reversed(list(messages or [])):
        if not isinstance(msg, dict):
            continue
        found = extract_grok_agent_id(msg.get("function_results"))
        if found:
            return found
    if not session_id or getattr(service, "db", None) is None:
        return None
    try:
        from adapters.db.models.ai_chat_session import AIChatSession

        session_row = service.db.get(AIChatSession, int(session_id))
        stored = getattr(session_row, "grok_agent_id", None) if session_row is not None else None
        if isinstance(stored, str) and stored.strip():
            return stored.strip()
    except Exception:
        logger.debug("Could not read session Grok agent id", exc_info=True)
    try:
        from adapters.db.models.ai_chat_message import AIChatMessage, MessageRole
        from app.services.ai.chat_message_builder import parse_json_field

        rows = (
            service.db.query(AIChatMessage)
            .filter(
                AIChatMessage.session_id == int(session_id),
                AIChatMessage.role == MessageRole.ASSISTANT.value,
            )
            .order_by(AIChatMessage.created_at.desc(), AIChatMessage.id.desc())
            .limit(8)
            .all()
        )
        for row in rows:
            found = extract_grok_agent_id(parse_json_field(row.function_results))
            if found:
                return found
    except Exception:
        logger.debug("Could not load stored Grok agent id", exc_info=True)
    return None


def catalog_workspace_root(session_id: Optional[int]) -> Path:
    base = Path(tempfile.gettempdir()) / "hesabix-grok-catalog"
    if session_id:
        path = base / f"s{int(session_id)}"
        path.mkdir(parents=True, exist_ok=True)
        return path
    path = Path(tempfile.mkdtemp(prefix="hesabix-grok-catalog-"))
    return path


def _resolve_api_key(service: Any) -> str:
    loader = getattr(service, "_grok_api_key_loader", None)
    if callable(loader):
        key = loader()
        if key:
            return str(key)
    from app.services.ai.grok_build_login import ensure_grok_api_key

    return ensure_grok_api_key(service.db)


def _latest_user_text(messages: Sequence[Dict[str, Any]], fallback: str) -> str:
    from app.services.ai.ai_write_approval_turn import is_legacy_approval_user_text

    for msg in reversed(list(messages or [])):
        if str(msg.get("role") or "").lower() != "user":
            continue
        text = _message_text(msg.get("content"))
        if not text or is_legacy_approval_user_text(text):
            continue
        return text
    return (fallback or "").strip() or "Continue."


def _format_history(messages: Sequence[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for msg in messages or []:
        role = str(msg.get("role") or "user").strip().lower()
        if role in ("tool", "function"):
            continue
        content = _message_text(msg.get("content"))
        if not content:
            continue
        lines.append(f"{role}:\n{content}")
    return "\n\n".join(lines)


def _format_approved_write_calls(
    approved_write_calls: Optional[Sequence[Dict[str, Any]]],
) -> str:
    lines: List[str] = []
    for op in approved_write_calls or []:
        if not isinstance(op, dict):
            continue
        fn = str(op.get("function") or "").strip()
        if not fn:
            continue
        args = op.get("arguments") if isinstance(op.get("arguments"), dict) else {}
        lines.append(f"- {fn} {json_dumps_safe(args)}")
    if not lines:
        return (
            "Call run_hesabix_tool again with the approved function name and arguments. "
            "Do not invent a different write."
        )
    return (
        "Approved writes to execute now (use these exact names and JSON arguments):\n"
        + "\n".join(lines)
    )


def build_grok_prompt(
    *,
    system_text: str,
    messages: Sequence[Dict[str, Any]],
    user_query: str,
    resume: bool,
    approve_writes: bool,
    approved_write_calls: Optional[Sequence[Dict[str, Any]]] = None,
    execution_mode: Optional[str] = None,
    web_search_enabled: bool = True,
) -> str:
    parts = [_catalog_instructions(execution_mode, web_search_enabled).strip()]
    system_text = (system_text or "").strip()
    if system_text:
        parts.append(system_text)
    if approve_writes:
        parts.append(SILENT_WRITE_APPROVAL_LLM_TURN)
        parts.append(_format_approved_write_calls(approved_write_calls))
        return "\n\n".join(parts)
    if resume:
        parts.append("Continue this conversation. The latest user message is:")
        parts.append(_latest_user_text(messages, user_query))
        return "\n\n".join(parts)
    history = _format_history(messages)
    if history:
        parts.append("Conversation so far:")
        parts.append(history)
    else:
        parts.append(f"user:\n{_latest_user_text(messages, user_query)}")
    return "\n\n".join(parts)


def _approval_result_value(entry: Any) -> Any:
    if isinstance(entry, dict) and "result" in entry and "name" in entry:
        return entry.get("result")
    return entry


async def _iter_driver_messages(driver: Any, request: GrokDriverRequest):
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def worker() -> None:
        try:
            for item in driver.iter_messages(request):
                loop.call_soon_threadsafe(queue.put_nowait, ("item", item))
            loop.call_soon_threadsafe(queue.put_nowait, ("end", None))
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))

    future = loop.run_in_executor(None, worker)
    try:
        while True:
            kind, payload = await queue.get()
            if kind == "item":
                yield payload
            elif kind == "end":
                break
            elif kind == "error":
                raise payload
    finally:
        try:
            await asyncio.wait_for(asyncio.shield(future), timeout=5.0)
        except Exception:
            pass


async def stream_grok_build_chat(
    service: Any,
    *,
    messages: List[Dict[str, Any]],
    session_business_id: Optional[int] = None,
    session_id: Optional[int] = None,
    approve_writes: bool = False,
    approved_write_calls: Optional[List[Dict[str, Any]]] = None,
    user_query: Optional[str] = None,
    execution_mode: Optional[str] = None,
    prebuilt_system_prompt: Any = None,
    agent_run: Optional[AgentRunState] = None,
    effective_user_query: Optional[str] = None,
    chat_language: str = "fa",
    driver: Any = None,
    web_search_enabled: bool = True,
) -> AsyncGenerator[Dict[str, Any], None]:
    if not getattr(service, "config", None) or not service.config.is_active:
        raise ApiError("AI_NOT_CONFIGURED", "AI_NOT_CONFIGURED", http_status=400)

    run = agent_run or AgentRunState(needs_tools=True)
    run.needs_tools = True
    run.set_phase(AGENT_RUN_PHASE_AGENT_LOOP)
    yield {"event": "agent_run", **run.snapshot()}
    yield status_event("thinking")
    initial_todos = _todo_snapshot(service, session_id)
    if initial_todos:
        yield initial_todos

    mapper = GrokEventMapper(chat_language=chat_language)
    yield mapper.emit_trace(
        "ctx_thinking",
        "context",
        "active",
        title_key="aiStatusThinking",
    )

    structured_prompt: Optional[StructuredSystemPrompt] = None
    if prebuilt_system_prompt is not None:
        structured_prompt = coerce_structured_system_prompt(
            prebuilt_system_prompt,
            business_id=session_business_id or getattr(service, "business_id", None),
        )
    else:
        async for build_item in service.build_system_prompt_stream(
            session_business_id=session_business_id,
            session_id=session_id,
            user_query=effective_user_query or user_query,
            execution_mode=resolve_execution_mode(execution_mode),
        ):
            if build_item.get("event") == "prompt_ready":
                sp = build_item.get("structured_prompt")
                if isinstance(sp, StructuredSystemPrompt):
                    structured_prompt = sp
                else:
                    structured_prompt = coerce_structured_system_prompt(
                        build_item.get("prompt") or "",
                        business_id=session_business_id or getattr(service, "business_id", None),
                    )
                continue
            if build_item.get("event") == "trace_step" or build_item.get("kind"):
                yield mapper.ingest_trace(build_item)
                await asyncio.sleep(0)
                continue
            yield build_item

    if structured_prompt is None:
        structured_prompt = coerce_structured_system_prompt(
            "",
            business_id=session_business_id or getattr(service, "business_id", None),
        )
    yield mapper.emit_trace(
        "ctx_thinking",
        "context",
        "done",
        title_key="aiStatusThinking",
    )

    _activate_turn_skills(service, session_business_id, effective_user_query or user_query or "")
    context = {
        "user_context": service.ctx,
        "business_id": session_business_id or getattr(service, "business_id", None),
        "session_business_id": session_business_id,
        "session_id": session_id,
        "calendar_type": service.ctx.get_calendar_type() if getattr(service, "ctx", None) else None,
        "ai_service": service,
        "agent_budget": getattr(service, "_agent_budget", None),
    }
    items = catalog_items_for_execution_mode(
        authorized_catalog_items(context),
        execution_mode,
    )
    workspace = catalog_workspace_root(session_id)
    from app.services.ai.ai_chat_workspace_files import (
        lock_workspace_except_out,
        prepare_workspace_dirs,
        restore_generated_files,
        unlock_workspace,
    )

    unlock_workspace(workspace)
    write_catalog_workspace(workspace, items)
    prepare_workspace_dirs(workspace)
    restored_outputs: List[str] = []
    if session_id and getattr(service, "db", None) is not None:
        try:
            restored_outputs = restore_generated_files(service.db, int(session_id), workspace)
        except Exception:
            logger.debug("Could not restore generated chat files", exc_info=True)
    attached_files = write_message_files(workspace, messages)
    lock_workspace_except_out(workspace)
    attached_images = extract_message_images(messages)
    tool_session = GrokToolSession(
        items=items,
        context=context,
        execution_mode=resolve_execution_mode(execution_mode),
        approve_writes=bool(approve_writes),
        approved_write_calls=approved_write_calls,
        workspace=workspace,
    )

    resume_id = load_stored_grok_agent_id(service, session_id, messages)
    prompt = build_grok_prompt(
        system_text=structured_prompt.full_text(),
        messages=messages,
        user_query=effective_user_query or user_query or "",
        resume=bool(resume_id),
        approve_writes=bool(approve_writes),
        approved_write_calls=approved_write_calls,
        execution_mode=execution_mode,
        web_search_enabled=bool(web_search_enabled),
    )
    if attached_files:
        prompt += (
            "\n\nThe user attached files in this workspace:\n"
            + "\n".join(f"- {path}" for path in attached_files)
            + "\nUse the read tool to inspect them."
        )
    if restored_outputs:
        prompt += (
            "\n\nFiles already created in this conversation:\n"
            + "\n".join(f"- {path}" for path in restored_outputs)
            + "\nEdit those files in out/ when the user asks for a change."
        )
    prompt += (
        "\n\nWrite text files under out/. For Excel, Word, or a plain PDF call create_chat_file. "
        "For a designed PDF report, write HTML and CSS in out/ and call render_chat_pdf. "
        "Design the report for this topic with clear hierarchy. Use a cover only when it helps. "
        "Show business details from the data. Hesabix branding is optional. "
        "The chat will offer those files to the user after this turn."
    )
    if attached_images:
        prompt += (
            "\n\nThe user attached image(s) with this message. "
            "Read them and extract invoice or receipt data."
        )
    try:
        api_key = _resolve_api_key(service)
    except Exception as exc:
        logger.error("Grok Build API key is unavailable: %s", exc)
        raise ApiError("AI_NOT_CONFIGURED", "AI_NOT_CONFIGURED", http_status=400) from exc

    model = "composer-2.5"
    getter = getattr(service, "get_effective_model_api_id", None)
    if callable(getter):
        try:
            model = (getter() or "").strip() or model
        except Exception:
            pass

    live_driver = driver or getattr(service, "_grok_build_driver", None) or CursorSdkDriver()
    request = GrokDriverRequest(
        prompt=prompt,
        model=model,
        api_key=api_key,
        workspace=workspace,
        session=tool_session,
        resume_agent_id=resume_id,
        images=attached_images,
        session_id=session_id,
        hesabix_run_id=getattr(agent_run, "run_id", None),
        web_search_enabled=bool(web_search_enabled),
    )

    loop_usage = LoopUsageAccumulator(cache_included_in_input=False)
    billed_usage = loop_usage.usage
    driver_result = GrokDriverResult()
    try:
        async for item in _iter_driver_messages(live_driver, request):
            if isinstance(item, tuple) and item and item[0] == "__grok_result__":
                driver_result = item[1] or driver_result
                continue
            for mapped in mapper.map(item):
                usage = mapped.get("usage")
                if usage:
                    billed_usage = loop_usage.add(usage)
                yield mapped
                await asyncio.sleep(0)
            for todo_event in _drain_or_refresh_todos(service, session_id, item):
                yield todo_event
                await asyncio.sleep(0)
            if tool_session.stop_for_question and tool_session.pending_question:
                yield {
                    "event": "ask_user",
                    "question": tool_session.pending_question,
                }
            if tool_session.stop_for_approval or tool_session.stop_for_question:
                break
    except ApiError:
        unlock_workspace(workspace)
        run.set_phase(AGENT_RUN_PHASE_ERROR)
        raise
    except Exception as exc:
        unlock_workspace(workspace)
        run.set_phase(AGENT_RUN_PHASE_ERROR)
        logger.error("Grok Build chat failed: %s", exc, exc_info=True)
        raise ApiError("AI_SERVICE_ERROR", "AI_SERVICE_ERROR", http_status=500) from exc

    for extra in mapper.finish_reasoning():
        yield extra

    content = sanitize_assistant_content(
        mapper.assistant_text or coerce_stream_text(driver_result.text) or ""
    )
    unlock_workspace(workspace)
    write_catalog_workspace(workspace, items)
    function_results = attach_grok_agent_id(
        tool_session.function_results, driver_result.agent_id or resume_id
    )
    if session_id and getattr(service, "db", None) is not None:
        try:
            from app.services.ai.grok_agent_bind import save_session_grok_agent_id

            save_session_grok_agent_id(
                service.db, int(session_id), driver_result.agent_id or resume_id
            )
        except Exception:
            logger.debug("Could not persist Grok agent id on the chat session", exc_info=True)
    if session_id and getattr(service, "db", None) is not None:
        try:
            from app.services.ai.ai_chat_workspace_files import harvest_output_files

            user_id = int(service.ctx.get_user_id())
            published = harvest_output_files(
                service.db,
                session_id=int(session_id),
                user_id=user_id,
                workspace=workspace,
            )
            if published:
                function_results["_chat_files"] = published
        except Exception:
            logger.exception("Could not publish generated chat files")
    citation_sources: List[Dict[str, Any]] = []
    citations_context = None
    try:
        from app.services.ai.ai_citation_service import (
            extract_citation_sources,
            format_citations_for_response,
            merge_citations_into_function_results,
        )

        citation_sources = extract_citation_sources(function_results)
        citations_context = format_citations_for_response(function_results)
        if citation_sources:
            function_results = merge_citations_into_function_results(
                function_results,
                citation_sources,
            )
    except Exception:
        logger.debug("Grok citation extract failed", exc_info=True)
        citation_sources = []
        citations_context = None
    awaiting_question = bool(tool_session.stop_for_question and tool_session.pending_question)
    awaiting_approval = (not awaiting_question) and (
        tool_session.stop_for_approval
        or any(
            is_write_guard_stop_result(_approval_result_value(value))
            for value in function_results.values()
        )
    )
    if awaiting_question and not content.strip():
        question = tool_session.pending_question or {}
        pause = str(question.get("title") or "").strip() or "برای ادامه به پاسخ شما نیاز دارم."
        content = pause
        yield {"delta": {"content": pause}, "usage": None, "done": False}
        yield {"event": "ask_user", "question": question}

    if awaiting_approval and not content.strip():
        pause = build_approval_pause_content(
            tool_session.function_calls,
            lambda call: lookup_tool_result(function_results, call),
        )
        content = pause
        yield {"delta": {"content": pause}, "usage": None, "done": False}

    if content.strip():
        yield mapper.emit_trace(
            ANSWER_STEP_ID,
            "answer",
            "done",
            title_key="aiTraceComposingAnswer",
            body_markdown=None,
            layer="answer",
        )

    # usage نهایی run تجمعی است؛ اگر استریم نوبت‌ها را داده باشد دوباره جمع نکن.
    if driver_result.usage and loop_usage.rounds == 0:
        billed_usage = loop_usage.add(driver_result.usage)

    status = str(driver_result.status or "finished").lower()
    failed = (
        status in ("error", "failed")
        and not awaiting_approval
        and not awaiting_question
        and not content.strip()
    )
    if failed:
        run.set_phase(AGENT_RUN_PHASE_ERROR)
        logger.error(
            "Grok Build run ended with status=%s error=%s",
            status,
            driver_result.error_message or status,
        )
        raise ApiError("AI_SERVICE_ERROR", "AI_SERVICE_ERROR", http_status=500)

    run.set_phase(AGENT_RUN_PHASE_DONE)
    run.stop_reason = None
    run.status = status_for_stop(
        awaiting_approval=awaiting_approval or awaiting_question,
        completed=not awaiting_approval and not awaiting_question,
    )
    run.iteration = max(len(tool_session.function_calls), 1)

    requested = None
    resolved = None
    req_fn = getattr(service, "get_requested_model_code", None)
    res_fn = getattr(service, "get_effective_model_code", None)
    try:
        requested = req_fn() if callable(req_fn) else None
    except Exception:
        requested = None
    try:
        resolved = res_fn() if callable(res_fn) else None
    except Exception:
        resolved = None

    usage_out: Optional[Dict[str, Any]] = None
    if billed_usage.get("input_tokens") or billed_usage.get("output_tokens") or billed_usage.get("total_tokens"):
        usage_out = dict(billed_usage)
        usage_out.setdefault("billed_input_tokens", int(usage_out.get("input_tokens") or 0))
        usage_out.setdefault("cache_hit_ratio", 0.0)

    if session_id and getattr(service, "db", None) is not None:
        try:
            from app.services.ai.ai_session_todo_service import (
                list_session_todos,
                merge_todos_into_function_results,
                todos_dicts_from_rows,
                todos_summary,
            )

            todo_rows = list_session_todos(service.db, int(session_id))
            if todo_rows:
                function_results = merge_todos_into_function_results(
                    function_results,
                    todos_dicts_from_rows(todo_rows),
                    summary=todos_summary(todo_rows),
                )
                snapshot = _todo_snapshot(service, session_id)
                if snapshot:
                    yield snapshot
        except Exception:
            logger.debug("Could not merge Grok session todos", exc_info=True)

    if not awaiting_question:
        _schedule_grok_goal_notice(service, session_id, content, awaiting_approval)

    yield {
        "delta": {"content": ""},
        "usage": usage_out,
        "done": True,
        "final_content": content,
        "awaiting_approval": awaiting_approval,
        "awaiting_question": awaiting_question,
        "question": tool_session.pending_question if awaiting_question else None,
        "function_calls": tool_session.function_calls or None,
        "function_results": json_safe_value(function_results) if function_results else None,
        "agent_trace": finalize_trace_steps_for_persist(mapper.trace_steps) or None,
        "agent_run": run.snapshot(),
        "can_continue": bool(run.snapshot().get("can_continue")),
        "run_id": run.run_id,
        "requested_model": requested,
        "resolved_model": resolved,
        "execution_mode": resolve_execution_mode(execution_mode),
        "activated_skills": list(getattr(service, "_turn_activated_skills", None) or []) or None,
        "citations_context": citations_context or None,
        "citations": citation_sources or None,
    }
