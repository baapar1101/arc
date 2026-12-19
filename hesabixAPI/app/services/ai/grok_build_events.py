"""Map Cursor SDK stream messages onto Hesabix SSE / agent-trace events."""
from __future__ import annotations

from typing import Any, Dict, List

from app.services.ai.ai_content_sanitize import sanitize_assistant_content
from app.services.ai.ai_language_prompt import visible_reasoning_markdown
from app.services.ai.ai_tool_keys import status_event, tool_label_fa, tool_l10n_key
from app.services.ai.ai_trace import (
    extract_result_count,
    summarize_tool_result,
    trace_record_from_event,
    trace_step,
)
from app.services.ai.ai_write_guard import is_approval_required_result
from app.services.ai.grok_build_tools import (
    META_TOOL_NAMES,
    RUN_TOOL_NAME,
    display_tool_name,
)

REASONING_STEP_ID = "grok_reason"
ANSWER_STEP_ID = "grok_answer"


def _get(obj: Any, *names: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        for name in names:
            if name in obj and obj[name] is not None:
                return obj[name]
        return default
    for name in names:
        if hasattr(obj, name):
            value = getattr(obj, name)
            if value is not None:
                return value
    return default


def event_type(event: Any) -> str:
    raw = _get(event, "type", "kind", default="")
    return str(raw or "").strip().lower()


def _as_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if value is None:
        return {}
    if hasattr(value, "items"):
        try:
            return dict(value)
        except Exception:
            return {}
    out: Dict[str, Any] = {}
    for key in (
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "prompt_tokens",
        "completion_tokens",
        "cached_tokens",
        "cache_read_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "cache_write_tokens",
    ):
        if hasattr(value, key):
            out[key] = getattr(value, key)
    return out


def usage_payload(usage: Any) -> Dict[str, int]:
    src = _as_dict(usage)
    if not src and usage is not None and not isinstance(usage, dict):
        nested = _get(usage, "usage")
        if nested is not None:
            src = _as_dict(nested)

    def _int(*keys: str) -> int:
        for key in keys:
            if src.get(key) is None:
                continue
            try:
                return max(0, int(src.get(key) or 0))
            except (TypeError, ValueError):
                continue
        return 0

    input_tokens = _int("input_tokens", "prompt_tokens")
    output_tokens = _int("output_tokens", "completion_tokens")
    cached = _int(
        "cached_tokens",
        "cache_read_tokens",
        "cache_read_input_tokens",
    )
    cache_created = _int("cache_creation_input_tokens", "cache_write_tokens")
    total = _int("total_tokens")
    if total <= 0:
        total = input_tokens + output_tokens
    payload = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total,
    }
    if cached:
        payload["cached_tokens"] = cached
        payload["cache_read_input_tokens"] = cached
    if cache_created:
        payload["cache_creation_input_tokens"] = cache_created
    return payload


_SKIP_BLOCK_TYPES = frozenset({"tool_use", "tool", "tool_call", "image"})


def coerce_stream_text(value: Any, *, _depth: int = 0) -> str:
    """Extract visible text from Cursor SDK blocks; never str() the objects."""
    if value is None or _depth > 8:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except Exception:
            return value.decode("utf-8", "replace")
    if isinstance(value, (int, float, bool)):
        return ""
    if isinstance(value, dict):
        btype = str(value.get("type") or value.get("kind") or "").strip().lower()
        if btype in _SKIP_BLOCK_TYPES:
            return ""
        if "text" in value:
            return coerce_stream_text(value.get("text"), _depth=_depth + 1)
        if "content" in value:
            return coerce_stream_text(value.get("content"), _depth=_depth + 1)
        if "message" in value:
            return coerce_stream_text(value.get("message"), _depth=_depth + 1)
        return ""
    if isinstance(value, (list, tuple)):
        return "".join(coerce_stream_text(item, _depth=_depth + 1) for item in value)
    btype = str(getattr(value, "type", None) or getattr(value, "kind", None) or "").strip().lower()
    if btype in _SKIP_BLOCK_TYPES:
        return ""
    text = getattr(value, "text", None)
    if isinstance(text, str):
        return text
    if text is not None and not isinstance(text, str):
        nested = coerce_stream_text(text, _depth=_depth + 1)
        if nested:
            return nested
    for attr in ("content", "message", "thinking"):
        nested_val = getattr(value, attr, None)
        if nested_val is None or nested_val is value:
            continue
        nested = coerce_stream_text(nested_val, _depth=_depth + 1)
        if nested:
            return nested
    return ""


def _block_text(block: Any) -> str:
    return coerce_stream_text(block)


def assistant_text(event: Any) -> str:
    return coerce_stream_text(event)


def thinking_text(event: Any) -> str:
    return coerce_stream_text(event)


def _parse_args(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            import json

            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def tool_call_fields(event: Any) -> Dict[str, Any]:
    args = _parse_args(_get(event, "args", "arguments", "input"))
    name = str(_get(event, "name", "tool", default="") or "").strip()
    for meta in META_TOOL_NAMES:
        if name == meta or name.endswith(meta):
            name = meta
            break
    return {
        "call_id": str(_get(event, "call_id", "id", "tool_call_id", default="") or ""),
        "name": name,
        "status": str(_get(event, "status", default="") or "").strip().lower(),
        "args": args,
        "result": _get(event, "result"),
    }


def _sanitize_stream_text(text: str) -> str:
    if not text:
        return ""
    cleaned = sanitize_assistant_content(text)
    if text.strip() == cleaned:
        return text
    return cleaned


def _merge_snapshot(previous: str, incoming: str) -> tuple[str, str]:
    """Return (full, newly_visible_delta)."""
    incoming = incoming or ""
    if not incoming:
        return previous, ""
    if previous and incoming.startswith(previous):
        return incoming, incoming[len(previous) :]
    if previous and previous.endswith(incoming):
        return previous, ""
    if previous:
        return previous + incoming, incoming
    return incoming, incoming


class GrokEventMapper:
    """Stateful mapper: one instance per Grok chat turn."""

    def __init__(self, *, chat_language: str = "fa") -> None:
        self.chat_language = chat_language or "fa"
        self.trace_steps: List[Dict[str, Any]] = []
        self.reasoning_text = ""
        self.assistant_text = ""
        self._emitted_assistant = 0
        self._reasoning_open = False
        self._tool_steps: Dict[str, str] = {}
        self._tool_seq = 0
        self._subagent_steps: Dict[str, str] = {}
        self._subagent_goals: Dict[str, str] = {}
        self._active_subagent_id: str = ""

    def ingest_trace(self, event: Dict[str, Any]) -> Dict[str, Any]:
        record = trace_record_from_event(event)
        sid = record.get("step_id")
        if sid:
            for i, existing in enumerate(self.trace_steps):
                if existing.get("step_id") == sid:
                    self.trace_steps[i] = record
                    break
            else:
                self.trace_steps.append(record)
        return event

    def emit_trace(self, step_id: str, kind: str, state: str = "done", **kwargs: Any) -> Dict[str, Any]:
        return self.ingest_trace(trace_step(step_id, kind, state, **kwargs))

    def map(self, event: Any) -> List[Dict[str, Any]]:
        nested = _get(event, "sdk_message")
        if nested is not None and event_type(event) in ("", "sdk_message"):
            event = nested
        kind = event_type(event)
        if kind in ("thinking", "thinking_delta", "reasoning"):
            return self._map_thinking(event)
        if kind in ("assistant", "assistant_message", "text", "text_delta"):
            return self._map_assistant(event)
        if kind in ("tool_call", "tool", "tool_use"):
            return self._map_tool(event)
        if kind == "task":
            return self._map_task_message(event)
        if kind == "usage":
            usage = usage_payload(_get(event, "usage", default=event))
            if not any(usage.values()):
                return []
            return [{"delta": {"content": ""}, "usage": usage, "done": False}]
        if kind == "status":
            phase = str(_get(event, "status", "message", default="") or "").strip().lower()
            if phase in ("thinking", "running", "in_progress"):
                return [status_event("thinking")]
            return []
        return []

    def finish_reasoning(self) -> List[Dict[str, Any]]:
        if not self._reasoning_open:
            return []
        self._reasoning_open = False
        return [
            self.emit_trace(
                REASONING_STEP_ID,
                "reasoning",
                "done",
                title_key="aiTraceReasoning",
                body_markdown=visible_reasoning_markdown(
                    self.reasoning_text, self.chat_language
                )
                if self.reasoning_text
                else None,
                layer="reasoning",
            )
        ]

    def _map_thinking(self, event: Any) -> List[Dict[str, Any]]:
        full, _delta = _merge_snapshot(self.reasoning_text, thinking_text(event))
        if not full:
            return []
        self.reasoning_text = full
        out: List[Dict[str, Any]] = []
        if not self._reasoning_open:
            self._reasoning_open = True
            out.append(status_event("thinking"))
        out.append(
            self.emit_trace(
                REASONING_STEP_ID,
                "reasoning",
                "active",
                title_key="aiTraceReasoning",
                body_markdown=visible_reasoning_markdown(full, self.chat_language),
                layer="reasoning",
            )
        )
        return out

    def _map_assistant(self, event: Any) -> List[Dict[str, Any]]:
        raw = _sanitize_stream_text(assistant_text(event))
        if not raw:
            return []
        full, delta = _merge_snapshot(self.assistant_text, raw)
        self.assistant_text = full
        if not delta:
            return []
        self._emitted_assistant += len(delta)
        return [{"delta": {"content": delta}, "usage": None, "done": False}]

    def _map_tool(self, event: Any) -> List[Dict[str, Any]]:
        fields = tool_call_fields(event)
        sdk_name = fields["name"]
        args = fields["args"]
        if _is_task_tool(sdk_name):
            return self._map_task_tool(fields)
        shown = display_tool_name(sdk_name, args)
        status = fields["status"]
        call_id = fields["call_id"] or f"tool_{self._tool_seq}"
        if call_id not in self._tool_steps:
            self._tool_seq += 1
            self._tool_steps[call_id] = f"grok_tool_{self._tool_seq}"
        step_id = self._tool_steps[call_id]
        label = tool_label_fa(shown)
        out: List[Dict[str, Any]] = []

        running = status in ("", "running", "started", "in_progress", "pending")
        done = status in ("completed", "complete", "success", "ok", "error", "failed")
        if running and not done:
            out.append(
                self.emit_trace(
                    step_id,
                    "tool",
                    "active",
                    title_key="aiTraceRunningTool",
                    title_params={"toolName": label},
                    tool=shown,
                    tool_key=tool_l10n_key(shown),
                )
            )
            out.append(
                {
                    "event": "tool_start",
                    "tool": shown,
                    "tool_key": tool_l10n_key(shown),
                    "label": label,
                }
            )
            return out

        result = fields["result"]
        needs_approval = is_approval_required_result(result)
        success = not (
            status in ("error", "failed")
            or (isinstance(result, dict) and result.get("error") and not needs_approval)
        )
        elapsed_ms = result.get("_elapsed_ms") if isinstance(result, dict) else None
        result_count = extract_result_count(result) if isinstance(result, dict) else None
        end_payload: Dict[str, Any] = {
            "event": "tool_end",
            "tool": shown,
            "tool_key": tool_l10n_key(shown),
            "label": label,
            "success": success,
            "approval_required": needs_approval,
            "elapsed_ms": elapsed_ms,
            "result_count": result_count,
        }
        if needs_approval and isinstance(result, dict):
            end_payload["approval_detail"] = {
                "function": shown,
                "label": result.get("label") or label,
                "arguments": result.get("arguments") or args.get("arguments") or args,
                "message": result.get("message"),
                "error": result.get("error"),
            }
        out.append(end_payload)
        out.append(
            self.emit_trace(
                step_id,
                "tool",
                "done" if success else "error",
                title_key="aiTraceRunningTool",
                title_params={"toolName": label},
                tool=shown,
                tool_key=tool_l10n_key(shown),
                elapsed_ms=elapsed_ms,
                result_count=result_count,
            )
        )
        if shown not in META_TOOL_NAMES and shown != RUN_TOOL_NAME:
            out.append(
                self.emit_trace(
                    f"obs_{step_id}",
                    "observation",
                    "done" if success else "error",
                    title_key="aiTraceObservation",
                    title_params={"toolName": label},
                    body_markdown=summarize_tool_result(shown, result),
                    tool=shown,
                    tool_key=tool_l10n_key(shown),
                )
            )
        return out

    def _map_task_tool(self, fields: Dict[str, Any]) -> List[Dict[str, Any]]:
        args = fields["args"] if isinstance(fields.get("args"), dict) else {}
        status = str(fields.get("status") or "")
        call_id = str(fields.get("call_id") or f"task_{self._tool_seq}")
        result = _task_result_payload(fields.get("result"))
        subagent_id = call_id
        if call_id not in self._subagent_steps:
            self._tool_seq += 1
            self._subagent_steps[call_id] = f"subagent_{call_id}"
        goal = _task_goal(args)
        if goal:
            self._subagent_goals[subagent_id] = goal
            self._subagent_goals[call_id] = goal
        running = status in ("", "running", "started", "in_progress", "pending")
        failed = status in ("error", "failed") or (
            isinstance(fields.get("result"), dict)
            and str(fields["result"].get("status") or "").lower() == "error"
        )
        if running and not failed and status not in ("completed", "complete", "success", "ok"):
            self._active_subagent_id = subagent_id
            return [
                self._emit_subagent_card(
                    subagent_id,
                    goal or self._subagent_goals.get(subagent_id, ""),
                    "active",
                )
            ]
        self._active_subagent_id = ""
        body = _task_result_text(result) or goal
        elapsed = result.get("durationMs") or result.get("duration_ms")
        try:
            elapsed_ms = int(elapsed) if elapsed is not None else None
        except (TypeError, ValueError):
            elapsed_ms = None
        return [
            self._emit_subagent_card(
                subagent_id,
                goal or self._subagent_goals.get(subagent_id, ""),
                "error" if failed else "done",
                body=body,
                elapsed_ms=elapsed_ms,
            )
        ]

    def _map_task_message(self, event: Any) -> List[Dict[str, Any]]:
        status = str(_get(event, "status", default="") or "").strip().lower()
        text = str(_get(event, "text", default="") or "").strip()
        subagent_id = self._active_subagent_id or str(
            _get(event, "agent_id", "agentId", default="") or ""
        ).strip()
        if not subagent_id:
            return []
        if status in ("error", "failed"):
            state = "error"
        elif status in ("completed", "complete", "success", "done", "finished"):
            state = "done"
        else:
            state = "active"
            self._active_subagent_id = subagent_id
        if state != "active":
            self._active_subagent_id = ""
        goal = self._subagent_goals.get(subagent_id, "") or text
        return [self._emit_subagent_card(subagent_id, goal, state, body=text or goal)]

    def _emit_subagent_card(
        self,
        subagent_id: str,
        goal: str,
        state: str,
        *,
        body: str = "",
        elapsed_ms: Any = None,
    ) -> Dict[str, Any]:
        from app.services.ai.ai_subagent_sse import subagent_card_event

        event = subagent_card_event(
            subagent_id=subagent_id,
            goal=goal,
            state=state,
            body=body,
            elapsed_ms=elapsed_ms if isinstance(elapsed_ms, int) else None,
        )
        step_id = self._subagent_steps.get(subagent_id)
        if step_id:
            event["step_id"] = step_id
        event["tool"] = "task"
        return self.ingest_trace(event)


def _is_task_tool(name: str) -> bool:
    raw = (name or "").strip().lower()
    return raw == "task" or raw.endswith(".task") or raw.endswith("/task")


def _task_goal(args: Dict[str, Any]) -> str:
    for key in ("description", "prompt", "goal"):
        value = str(args.get(key) or "").strip()
        if value:
            return value[:120]
    return ""


def _task_result_payload(result: Any) -> Dict[str, Any]:
    if not isinstance(result, dict):
        return {}
    value = result.get("value")
    if isinstance(value, dict):
        return value
    success = result.get("success")
    if isinstance(success, dict):
        return success
    return result


def _task_result_text(result: Dict[str, Any]) -> str:
    for key in ("resultSuffix", "result_suffix", "text", "message"):
        value = str(result.get(key) or "").strip()
        if value:
            return value[:800]
    return ""


def lookup_tool_result(function_results: Dict[str, Any], call: Dict[str, Any]) -> Any:
    tc_id = call.get("id")
    if tc_id and tc_id in function_results:
        val = function_results[tc_id]
        if isinstance(val, dict) and "result" in val:
            return val["result"]
        return val
    name = call.get("name")
    if name and name in function_results:
        val = function_results[name]
        if isinstance(val, dict) and "result" in val and "name" in val:
            return val.get("result")
        return val
    return {}
