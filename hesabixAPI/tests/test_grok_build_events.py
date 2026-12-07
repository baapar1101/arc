from __future__ import annotations

from types import SimpleNamespace

from app.services.ai.grok_build_events import GrokEventMapper, coerce_stream_text, usage_payload


def test_thinking_and_assistant_deltas_map_to_trace_and_content():
    mapper = GrokEventMapper(chat_language="en")
    thinking = mapper.map({"type": "thinking", "text": "Checking invoices"})
    assert any(ev.get("event") == "status" and ev.get("phase") == "thinking" for ev in thinking)
    assert any(ev.get("kind") == "reasoning" for ev in thinking)
    more = mapper.map({"type": "thinking", "text": "Checking invoices in sales"})
    body = next(ev.get("body_markdown") for ev in more if ev.get("kind") == "reasoning")
    assert "sales" in body
    first = mapper.map({"type": "assistant", "text": "Hello "})
    second = mapper.map({"type": "assistant", "text": "Hello world"})
    assert first[0]["delta"]["content"] == "Hello "
    assert second[0]["delta"]["content"] == "world"
    done = mapper.finish_reasoning()
    assert done[0]["state"] == "done"


def test_run_hesabix_tool_events_use_inner_name():
    mapper = GrokEventMapper(chat_language="fa")
    start = mapper.map(
        {
            "type": "tool_call",
            "name": "run_hesabix_tool",
            "status": "running",
            "call_id": "c1",
            "args": {"name": "search_invoices", "arguments": {"q": "A"}},
        }
    )
    assert start[-1]["event"] == "tool_start"
    assert start[-1]["tool"] == "search_invoices"
    end = mapper.map(
        {
            "type": "tool_call",
            "name": "run_hesabix_tool",
            "status": "completed",
            "call_id": "c1",
            "args": {"name": "search_invoices", "arguments": {"q": "A"}},
            "result": {"rows": [1, 2], "_elapsed_ms": 12},
        }
    )
    tool_end = next(ev for ev in end if ev.get("event") == "tool_end")
    assert tool_end["success"] is True
    assert tool_end["tool"] == "search_invoices"
    assert any(ev.get("kind") == "observation" for ev in end)


def test_approval_required_sets_tool_end_flag():
    mapper = GrokEventMapper(chat_language="fa")
    mapper.map(
        {
            "type": "tool_call",
            "name": "run_hesabix_tool",
            "status": "running",
            "call_id": "w1",
            "args": {"name": "create_invoice", "arguments": {"person_id": 1}},
        }
    )
    end = mapper.map(
        {
            "type": "tool_call",
            "name": "run_hesabix_tool",
            "status": "completed",
            "call_id": "w1",
            "args": {"name": "create_invoice", "arguments": {"person_id": 1}},
            "result": {
                "error": "APPROVAL_REQUIRED",
                "function": "create_invoice",
                "label": "ایجاد فاکتور",
                "arguments": {"person_id": 1},
                "message": "need approval",
            },
        }
    )
    tool_end = next(ev for ev in end if ev.get("event") == "tool_end")
    assert tool_end["approval_required"] is True
    assert tool_end["approval_detail"]["function"] == "create_invoice"


def test_usage_payload_aliases():
    payload = usage_payload({"prompt_tokens": 10, "completion_tokens": 4})
    assert payload["input_tokens"] == 10
    assert payload["output_tokens"] == 4
    assert payload["total_tokens"] == 14
    mapped = GrokEventMapper().map({"type": "usage", "usage": payload})
    assert mapped[0]["usage"]["total_tokens"] == 14


class _TextBlock:
    def __init__(self, text: str):
        self.type = "text"
        self.text = text

    def __repr__(self) -> str:
        return f"TextBlock(type='text', text={self.text!r})"


def test_coerce_text_blocks_never_uses_repr():
    block = _TextBlock("در")
    assert coerce_stream_text((block,)) == "در"
    assert "TextBlock" not in coerce_stream_text((block,))
    joined = coerce_stream_text((_TextBlock("در"), _TextBlock("ود")))
    assert joined == "درود"


def test_assistant_tuple_text_blocks_stream_as_plain_text():
    mapper = GrokEventMapper(chat_language="fa")
    event = SimpleNamespace(
        type="assistant",
        message=SimpleNamespace(
            role="assistant",
            content=(_TextBlock("در"),),
        ),
    )
    first = mapper.map(event)
    assert first[0]["delta"]["content"] == "در"
    second = mapper.map(
        SimpleNamespace(
            type="assistant",
            message=SimpleNamespace(
                role="assistant",
                content=(_TextBlock("در"), _TextBlock("ود")),
            ),
        )
    )
    assert second[0]["delta"]["content"] == "ود"
    assert mapper.assistant_text == "درود"
    assert "TextBlock" not in mapper.assistant_text
