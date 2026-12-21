"""Sandbox catalog of authorized Hesabix tools for the Grok Build agent.

The agent does not receive ~1000 JSON schemas on the wire. It searches this
index (and optional domain/schema files) then calls run_hesabix_tool.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from app.services.ai.ai_execution_policy import (
    EXECUTION_MODE_AUTONOMOUS,
    EXECUTION_MODE_SOVEREIGN,
    resolve_execution_mode,
)
from app.services.ai.ai_mcp_discovery import AGENT_TOOL_NAME
from app.services.ai.ai_subagent import SUBAGENT_TOOL_NAMES
from app.services.ai.ai_write_guard import is_write_function
from app.services.ai.function_registry import registry as default_registry

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u0600-\u06FF]+")
_SAFE_FILE = re.compile(r"^[A-Za-z0-9._\-]+$")

HIDDEN_GROK_TOOL_NAMES: frozenset[str] = frozenset(SUBAGENT_TOOL_NAMES | {AGENT_TOOL_NAME})

SEARCH_RESULT_LIMIT = 25


@dataclass(frozen=True)
class GrokCatalogItem:
    name: str
    description: str
    category: str
    parameters_schema: Dict[str, Any]
    read_only: bool
    requires_approval: bool
    keywords: tuple[str, ...]
    aliases: tuple[str, ...]
    search_text: str
    high_risk: bool = False


@dataclass(frozen=True)
class GrokCatalogWorkspace:
    root: Path
    items: List[GrokCatalogItem]

    @property
    def names(self) -> Set[str]:
        return {item.name for item in self.items}


def _safe_category(value: str | None) -> str:
    raw = (value or "misc").strip().lower() or "misc"
    cleaned = re.sub(r"[^a-z0-9._\-]+", "-", raw).strip("-") or "misc"
    return cleaned[:40]


def _safe_tool_filename(name: str) -> str:
    raw = (name or "tool").strip()
    if not _SAFE_FILE.match(raw):
        raw = re.sub(r"[^A-Za-z0-9._\-]+", "_", raw).strip("_") or "tool"
    return raw[:80]


def hidden_grok_tool_names() -> frozenset[str]:
    return HIDDEN_GROK_TOOL_NAMES


def is_hidden_grok_tool(name: str) -> bool:
    return (name or "").strip() in HIDDEN_GROK_TOOL_NAMES


def authorized_catalog_items(
    context: Dict[str, Any],
    *,
    registry: Any = None,
) -> List[GrokCatalogItem]:
    live = registry or default_registry
    items: List[GrokCatalogItem] = []
    for name in live.get_authorized_function_names(context):
        func = live.get_function(name)
        if func is None:
            continue
        name = str(getattr(func, "name", "") or "").strip()
        if not name or is_hidden_grok_tool(name):
            continue
        if not getattr(func, "enabled", True) or getattr(func, "deprecated", False):
            continue
        description = str(getattr(func, "description", "") or "").strip()
        category = _safe_category(getattr(func, "category", None))
        schema = getattr(func, "parameters_schema", None)
        if not isinstance(schema, dict):
            schema = {"type": "object", "properties": {}}
        keywords = tuple(str(x) for x in (getattr(func, "keywords", ()) or ()) if x)
        aliases = tuple(str(x) for x in (getattr(func, "aliases", ()) or ()) if x)
        search_text = ""
        if hasattr(func, "search_text"):
            try:
                search_text = str(func.search_text() or "")
            except Exception:
                search_text = ""
        if not search_text:
            search_text = " ".join(
                part for part in (name, description, category, *keywords, *aliases) if part
            )
        items.append(
            GrokCatalogItem(
                name=name,
                description=description,
                category=category,
                parameters_schema=schema,
                read_only=not is_write_function(name, live),
                requires_approval=bool(getattr(func, "requires_approval", False))
                or bool(getattr(func, "always_confirm", False)),
                keywords=keywords,
                aliases=aliases,
                search_text=search_text.lower(),
                high_risk=bool(getattr(func, "always_confirm", False))
                or str(getattr(func, "risk_level", "") or "") == "high",
            )
        )
    items.sort(key=lambda item: (item.category, item.name))
    return items


def write_catalog_workspace(root: Path, items: Sequence[GrokCatalogItem]) -> GrokCatalogWorkspace:
    root = Path(root)
    domains_dir = root / "domains"
    schemas_dir = root / "schemas"
    domains_dir.mkdir(parents=True, exist_ok=True)
    schemas_dir.mkdir(parents=True, exist_ok=True)

    by_category: Dict[str, List[GrokCatalogItem]] = {}
    for item in items:
        by_category.setdefault(item.category, []).append(item)

    index_lines = [
        "# Hesabix tools",
        "",
        "You have no business data except tool results.",
        "Search with `search_hesabix_tools`, read `get_hesabix_tool_schema` before the first call,",
        "then execute with `run_hesabix_tool`.",
        "Do not invent ids, balances, or invoices.",
        f"Authorized tools: {len(items)}.",
        "",
    ]
    for category in sorted(by_category):
        group = by_category[category]
        index_lines.append(f"## {category} ({len(group)})")
        domain_lines = [
            f"# {category}",
            "",
            "Use `get_hesabix_tool_schema` then `run_hesabix_tool`.",
            "",
        ]
        for item in group:
            flag = "read" if item.read_only else "write"
            line = f"- `{item.name}` ({flag}) — {item.description or item.name}"
            index_lines.append(line)
            domain_lines.append(line)
            schema_path = schemas_dir / f"{_safe_tool_filename(item.name)}.json"
            schema_path.write_text(
                json.dumps(
                    {
                        "name": item.name,
                        "description": item.description,
                        "category": item.category,
                        "read_only": item.read_only,
                        "requires_approval": item.requires_approval,
                        "parameters": item.parameters_schema,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        index_lines.append("")
        (domains_dir / f"{category}.md").write_text(
            "\n".join(domain_lines) + "\n",
            encoding="utf-8",
        )

    (root / "INDEX.md").write_text("\n".join(index_lines).rstrip() + "\n", encoding="utf-8")
    (root / "README.md").write_text(
        "This workspace holds the tool catalog, tool result files in data/, "
        "and downloadable outputs in out/. Do not use shell. "
        "Call search_hesabix_tools / get_hesabix_tool_schema / run_hesabix_tool. "
        "Create or edit text files only under out/. "
        "For Excel, Word, or a plain PDF call create_chat_file and keep the format the user asked for. "
        "For a designed PDF report, write HTML and CSS in out/ and call render_chat_pdf. "
        "Design the report for this topic with clear hierarchy. Use a cover only when it helps. "
        "Show business details from the data. Hesabix branding is optional.\n",
        encoding="utf-8",
    )
    return GrokCatalogWorkspace(root=root, items=list(items))


def _tokens(text: str) -> List[str]:
    return [part.lower() for part in _TOKEN_RE.findall(text or "") if part]


def search_catalog_items(
    items: Iterable[GrokCatalogItem],
    query: str,
    *,
    limit: int = SEARCH_RESULT_LIMIT,
) -> List[GrokCatalogItem]:
    q = (query or "").strip().lower()
    if not q:
        return list(items)[: max(1, int(limit))]
    tokens = _tokens(q)
    scored: List[tuple[int, GrokCatalogItem]] = []
    for item in items:
        hay = item.search_text
        score = 0
        if q == item.name.lower():
            score += 200
        elif q in item.name.lower():
            score += 80
        if q in (item.description or "").lower():
            score += 40
        if q == item.category or q in item.category:
            score += 20
        for token in tokens:
            if token in item.name.lower():
                score += 12
            if token in hay:
                score += 6
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: (-pair[0], pair[1].name))
    return [item for _score, item in scored[: max(1, int(limit))]]


def catalog_item_payload(item: GrokCatalogItem, *, include_schema: bool = False) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "name": item.name,
        "description": item.description,
        "category": item.category,
        "read_only": item.read_only,
        "requires_approval": item.requires_approval,
    }
    if item.aliases:
        payload["aliases"] = list(item.aliases)
    if include_schema:
        payload["parameters"] = item.parameters_schema
    return payload


def catalog_items_for_execution_mode(
    items: Sequence[GrokCatalogItem],
    execution_mode: Optional[str],
) -> List[GrokCatalogItem]:
    """در حالت خودکار و خودمختار، کاتالوگ نباید تأیید غیرلازم نشان دهد."""
    mode = resolve_execution_mode(execution_mode)
    if mode == EXECUTION_MODE_SOVEREIGN:
        return [replace(item, requires_approval=False) for item in items]
    if mode == EXECUTION_MODE_AUTONOMOUS:
        return [
            replace(item, requires_approval=False)
            if item.requires_approval and not item.high_risk
            else item
            for item in items
        ]
    return list(items)


def find_catalog_item(
    items: Iterable[GrokCatalogItem],
    name: str,
) -> Optional[GrokCatalogItem]:
    wanted = (name or "").strip()
    if not wanted:
        return None
    for item in items:
        if item.name == wanted:
            return item
    lowered = wanted.lower()
    for item in items:
        if item.name.lower() == lowered:
            return item
    return None
