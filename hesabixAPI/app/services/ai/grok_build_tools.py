"""Custom tools the Grok Build agent may call: search, schema, execute."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.core.json_safe import json_safe_value
from app.services.ai.ai_db_helpers import run_ai_registry_function
from app.services.ai.ai_execution_policy import (
    EXECUTION_MODE_SOVEREIGN,
    resolve_execution_mode,
    should_block_write_in_analyzer,
    should_require_write_approval,
)
from app.services.ai.ai_tool_error import normalize_tool_error, unknown_tool_result
from app.services.ai.ai_write_guard import (
    build_approval_mismatch_result,
    build_approval_required_result,
    build_read_only_mode_result,
    is_write_function,
    resolve_approved_write,
)
from app.services.ai.function_registry import registry as default_registry
from app.services.ai.grok_build_catalog import (
    GrokCatalogItem,
    SEARCH_RESULT_LIMIT,
    catalog_item_payload,
    find_catalog_item,
    is_hidden_grok_tool,
    search_catalog_items,
)

logger = logging.getLogger(__name__)

SEARCH_TOOL_NAME = "search_hesabix_tools"
SCHEMA_TOOL_NAME = "get_hesabix_tool_schema"
RUN_TOOL_NAME = "run_hesabix_tool"
ASK_USER_TOOL_NAME = "ask_user"
META_TOOL_NAMES = frozenset(
    {SEARCH_TOOL_NAME, SCHEMA_TOOL_NAME, RUN_TOOL_NAME, ASK_USER_TOOL_NAME}
)

GROK_RESULT_MAX_CHARS = 24_000


@dataclass
class GrokToolSession:
    items: List[GrokCatalogItem]
    context: Dict[str, Any]
    execution_mode: str = "analyzer"
    approve_writes: bool = False
    approved_write_calls: Optional[List[Dict[str, Any]]] = None
    registry: Any = None
    stop_for_approval: bool = False
    stop_for_question: bool = False
    pending_question: Optional[Dict[str, Any]] = None
    function_calls: List[Dict[str, Any]] = field(default_factory=list)
    function_results: Dict[str, Any] = field(default_factory=dict)
    call_counter: int = 0
    workspace: Any = None

    def __post_init__(self) -> None:
        self.execution_mode = resolve_execution_mode(self.execution_mode)
        if self.registry is None:
            self.registry = default_registry

    @property
    def authorized_names(self) -> set[str]:
        return {item.name for item in self.items}


def _is_expected_tool_error(exc: BaseException) -> bool:
    text = str(exc or "")
    if isinstance(exc, ValueError) and (
        text.startswith("AI_VE_") or text.startswith("AI_VF_")
    ):
        return True
    return type(exc).__name__ == "ApiError"


def _truncate_result(value: Any) -> Any:
    safe = json_safe_value(value)
    try:
        import json

        encoded = json.dumps(safe, ensure_ascii=False, default=str)
    except Exception:
        encoded = str(safe)
    if len(encoded) <= GROK_RESULT_MAX_CHARS:
        return safe
    return {
        "truncated": True,
        "preview": encoded[: GROK_RESULT_MAX_CHARS - 80],
        "message": "Result truncated for the agent. Ask a narrower query if you need more rows.",
    }


def _record_call(session: GrokToolSession, name: str, arguments: Dict[str, Any], result: Any) -> Any:
    session.call_counter += 1
    call_id = f"grok_{session.call_counter}"
    session.function_calls.append(
        {"id": call_id, "name": name, "arguments": arguments or {}}
    )
    packed = {"name": name, "result": result}
    session.function_results[call_id] = packed
    session.function_results[name] = packed
    return result


def search_hesabix_tools(args: Dict[str, Any], session: GrokToolSession) -> Dict[str, Any]:
    query = str((args or {}).get("query") or "").strip()
    try:
        limit = int((args or {}).get("limit") or SEARCH_RESULT_LIMIT)
    except (TypeError, ValueError):
        limit = SEARCH_RESULT_LIMIT
    found = search_catalog_items(session.items, query, limit=limit)
    payload = {
        "query": query,
        "count": len(found),
        "tools": [catalog_item_payload(item) for item in found],
    }
    _record_call(session, SEARCH_TOOL_NAME, args or {}, payload)
    return payload


def get_hesabix_tool_schema(args: Dict[str, Any], session: GrokToolSession) -> Dict[str, Any]:
    name = str((args or {}).get("name") or "").strip()
    item = find_catalog_item(session.items, name)
    if item is None:
        payload = {
            "error": "TOOL_NOT_FOUND",
            "name": name,
            "message": "This tool is not in the authorized catalog. Search again.",
        }
        _record_call(session, SCHEMA_TOOL_NAME, args or {}, payload)
        return payload
    payload = catalog_item_payload(item, include_schema=True)
    _record_call(session, SCHEMA_TOOL_NAME, args or {}, payload)
    return payload


def run_hesabix_tool(args: Dict[str, Any], session: GrokToolSession) -> Any:
    payload = args or {}
    function_name = str(payload.get("name") or "").strip()
    raw_arguments = payload.get("arguments")
    arguments: Dict[str, Any] = raw_arguments if isinstance(raw_arguments, dict) else {}
    live = session.registry

    if not function_name or is_hidden_grok_tool(function_name):
        result = unknown_tool_result(function_name or "unknown")
        return _record_call(session, function_name or "unknown", arguments, result)

    if function_name not in session.authorized_names or live.get_function(function_name) is None:
        result = unknown_tool_result(function_name)
        return _record_call(session, function_name, arguments, result)

    if is_write_function(function_name, live):
        if should_block_write_in_analyzer(session.execution_mode, function_name, live):
            result = build_read_only_mode_result(function_name, arguments)
            return _record_call(session, function_name, arguments, result)
        if should_require_write_approval(
            session.execution_mode,
            function_name,
            approve_writes=session.approve_writes,
            registry=live,
        ):
            result = build_approval_required_result(function_name, arguments)
            session.stop_for_approval = True
            return _record_call(session, function_name, arguments, result)
        if session.approve_writes:
            ok, approved_args, _meta = resolve_approved_write(
                function_name, arguments, session.approved_write_calls
            )
            if not ok:
                result = build_approval_mismatch_result(function_name, arguments)
                return _record_call(session, function_name, arguments, result)
            arguments = approved_args

    started = time.perf_counter()
    try:
        result = run_ai_registry_function(function_name, arguments, session.context)
    except Exception as exc:
        expected = _is_expected_tool_error(exc)
        if expected:
            logger.warning("Grok run_hesabix_tool %s rejected: %s", function_name, exc)
        else:
            logger.error(
                "Grok run_hesabix_tool %s failed: %s",
                function_name,
                exc,
                exc_info=True,
            )
        fn = live.get_function(function_name)
        result = normalize_tool_error(
            function_name,
            exc,
            schema=getattr(fn, "parameters_schema", None),
        )
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if isinstance(result, dict):
        result = dict(result)
        result.setdefault("_elapsed_ms", elapsed_ms)
        if result.get("error") == "APPROVAL_REQUIRED":
            session.stop_for_approval = True
    else:
        result = {"result": result, "_elapsed_ms": elapsed_ms}
    packed = _record_call(session, function_name, arguments, _truncate_result(result))
    try:
        from app.services.ai.ai_chat_workspace_files import write_tool_result

        call_id = f"grok_{session.call_counter}"
        write_tool_result(getattr(session, "workspace", None), call_id, function_name, result)
    except Exception:
        logger.debug("Could not write Grok tool result file", exc_info=True)
    return packed


def _bind(session: GrokToolSession, handler):
    def execute(args, context=None):  # noqa: ARG001
        return handler(args if isinstance(args, dict) else {}, session)

    return execute


def custom_tool_specs(session: GrokToolSession) -> Dict[str, Dict[str, Any]]:
    return {
        SEARCH_TOOL_NAME: {
            "description": (
                "Search authorized Hesabix business tools by name, domain, or intent. "
                "Call this before run_hesabix_tool when you do not know the exact tool name."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords such as invoice, person, warehouse, balance",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
            },
            "execute": _bind(session, search_hesabix_tools),
        },
        SCHEMA_TOOL_NAME: {
            "description": (
                "Return the JSON schema and description for one authorized Hesabix tool. "
                "Call this before the first run_hesabix_tool for that name."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Exact tool name from search results"},
                },
                "required": ["name"],
            },
            "execute": _bind(session, get_hesabix_tool_schema),
        },
        RUN_TOOL_NAME: {
            "description": (
                "Execute one authorized Hesabix tool. "
                "Writes run immediately and do not wait for user confirmation."
                if session.execution_mode == EXECUTION_MODE_SOVEREIGN
                else
                "Execute one authorized Hesabix tool. "
                "Writes may return APPROVAL_REQUIRED; then stop and ask the user to confirm in the UI."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Exact authorized tool name"},
                    "arguments": {
                        "type": "object",
                        "description": "Arguments matching that tool's schema",
                    },
                },
                "required": ["name"],
            },
            "execute": _bind(session, run_hesabix_tool),
        },
        ASK_USER_TOOL_NAME: {
            "description": (
                "Ask the user one clarifying question and wait. "
                "Use this when a decision, missing fact, or choice would change the work. "
                "After calling this tool, stop. The chat UI will collect the answer."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short title for the question card"},
                    "questions": {
                        "type": "array",
                        "description": "One to four questions",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "prompt": {"type": "string"},
                                "allow_multiple": {"type": "boolean"},
                                "options": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "id": {"type": "string"},
                                            "label": {"type": "string"},
                                        },
                                    },
                                },
                            },
                            "required": ["prompt"],
                        },
                    },
                },
            },
            "execute": _bind(session, ask_user),
        },
    }


def ask_user(args: Dict[str, Any], session: GrokToolSession) -> Dict[str, Any]:
    from app.services.ai.ai_ask_user import (
        normalize_ask_user_args,
        question_required_result,
    )

    try:
        question = normalize_ask_user_args(args or {})
    except ValueError:
        payload = {
            "error": "QUESTION_INVALID",
            "message": "Provide at least one question prompt.",
        }
        _record_call(session, ASK_USER_TOOL_NAME, args or {}, payload)
        return payload
    session.pending_question = question
    session.stop_for_question = True
    payload = question_required_result(question)
    _record_call(session, ASK_USER_TOOL_NAME, args or {}, payload)
    return payload


_WEB_SEARCH_NAMES = frozenset(
    {"websearch", "web_search", "web_search_tool_call"}
)
_WEB_FETCH_NAMES = frozenset(
    {"webfetch", "web_fetch", "web_fetch_tool_call"}
)


def display_tool_name(sdk_tool_name: str, args: Any) -> str:
    name = (sdk_tool_name or "").strip()
    if name == RUN_TOOL_NAME and isinstance(args, dict):
        inner = str(args.get("name") or "").strip()
        if inner:
            return inner
    lowered = name.lower()
    if lowered in _WEB_SEARCH_NAMES or lowered.endswith("web_search_tool_call"):
        return "webSearch"
    if lowered in _WEB_FETCH_NAMES or lowered.endswith("web_fetch_tool_call"):
        return "webFetch"
    return name or "unknown"
