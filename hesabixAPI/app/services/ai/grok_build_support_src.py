"""Read-only Hesabix source checkout used by Grok Build ticket replies."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

DEFAULT_SUPPORT_SRC_DIR = "/opt/hesabix/support-src"

SUPPORT_SRC_ALLOWED_TOOLS: tuple[str, ...] = ("read", "grep", "glob", "ls")
SUPPORT_SRC_DISALLOWED_TOOLS: tuple[str, ...] = (
    "shell",
    "edit",
    "task",
    "mcp",
    "webSearch",
    "webFetch",
)

SUPPORT_SRC_INSTRUCTIONS = (
    "You are answering a Hesabix support ticket. This workspace is a read-only "
    "checkout of the same commit that is deployed. It is not live customer data.\n"
    "For how-to questions (where is a button, which menu, how to register a "
    "product), inspect the source before you answer:\n"
    "1. docs/help-content — published help with exact menu paths.\n"
    "2. hesabixUI/hesabix_ui/lib/l10n/app_localizations_fa.dart — Persian UI labels.\n"
    "3. hesabixUI/hesabix_ui/lib/pages and widgets — screens and buttons.\n"
    "4. hesabixAPI only when the ticket is about an error or backend behavior.\n"
    "Name the real menu, page, and button from those files. Do not invent a path.\n"
    "If grep finds nothing, ask one clarifying question instead of guessing.\n"
    "Account data, balances, invoices, and prices are not in this workspace; "
    "do not invent them.\n"
    "Do not use shell. Do not edit or write files. Do not call MCP.\n"
)


def configured_support_src_dir() -> Path:
    raw = (os.environ.get("HESABIX_SUPPORT_SRC_DIR") or "").strip()
    if not raw:
        try:
            from app.core.settings import get_settings

            raw = (getattr(get_settings(), "hesabix_support_src_dir", None) or "").strip()
        except Exception:
            raw = ""
    return Path(raw or DEFAULT_SUPPORT_SRC_DIR).expanduser()


def looks_like_hesabix_source(path: Path) -> bool:
    if not path.is_dir():
        return False
    return (
        (path / "hesabixUI").is_dir()
        or (path / "hesabixAPI").is_dir()
        or (path / "docs" / "help-content").is_dir()
    )


def resolve_support_src_dir() -> Optional[Path]:
    path = configured_support_src_dir()
    if looks_like_hesabix_source(path):
        try:
            return path.resolve()
        except OSError:
            return path
    return None
