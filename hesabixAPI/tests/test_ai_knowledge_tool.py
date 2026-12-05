"""Knowledge is a retrieval tool, not a system-prompt stuffing path."""
from __future__ import annotations

from pathlib import Path

from app.services.ai.ai_function_extensions_knowledge import KNOWLEDGE_TOOL_NAME
from app.services.ai.ai_knowledge_service import search_knowledge_for_tool
from app.services.ai.ai_tool_capability import resolve_tool_capability
from app.services.ai.ai_tool_catalog_quality import parse_registered_tool_fields
from app.services.ai.ai_tool_manifest import get_manifest_entry
from app.services.ai.ai_tool_keys import TOOL_L10N_KEYS, TOOL_LABELS_FA


def test_knowledge_tool_is_registered_and_readonly():
    parsed = parse_registered_tool_fields()
    assert KNOWLEDGE_TOOL_NAME in parsed
    assert parsed[KNOWLEDGE_TOOL_NAME]["is_readonly"] is True
    entry = get_manifest_entry(KNOWLEDGE_TOOL_NAME)
    assert entry is not None
    assert entry.capability == "agent.knowledge"
    assert resolve_tool_capability(KNOWLEDGE_TOOL_NAME, entry.domains) == "agent.knowledge"
    assert KNOWLEDGE_TOOL_NAME in TOOL_L10N_KEYS
    assert KNOWLEDGE_TOOL_NAME in TOOL_LABELS_FA


def test_empty_knowledge_query_does_not_search():
    out = search_knowledge_for_tool(None, 1, "   ")
    assert out["ok"] is False
    assert out["records"] == []


def test_system_prompt_does_not_stuff_knowledge():
    text = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "services"
        / "ai"
        / "ai_service.py"
    ).read_text(encoding="utf-8")
    assert "format_knowledge_for_prompt" not in text
    assert "_load_knowledge" not in text
