"""Carry local.subagentInherit through the installed Cursor SDK and bridge.

The Python SDK and the vendored bridge currently drop this option. Task
children then keep their own toolset. This module patches the installed
package in place so children receive the parent allowed/disallowed tools.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional, Tuple

logger = logging.getLogger(__name__)

_PATCHED = False
_PYTHON_PATCHED = False

_PROTO_FIELD_OLD = (
    '["LocalAgentOptions|1 cwd 9*|2 setting_sources #0*|3 sandbox_options #1|'
    "4 store #2|5 auto_review 8?|6 custom_tools 9,#3|7 dirs 9*|8 load_parent_rules 8?\""
)
_PROTO_FIELD_NEW = (
    '["LocalAgentOptions|1 cwd 9*|2 setting_sources #0*|3 sandbox_options #1|'
    "4 store #2|5 auto_review 8?|6 custom_tools 9,#3|7 dirs 9*|8 load_parent_rules 8?|"
    '9 subagent_inherit 8?"'
)
_CONVERTER_OLD = "        loadParentRules: local.loadParentRules,\n    });"
_CONVERTER_NEW = (
    "        loadParentRules: local.loadParentRules,\n"
    "        subagentInherit: local.subagentInherit ? {} : undefined,\n"
    "    });"
)
_CONVERTER_MARK = "subagentInherit: local.subagentInherit ? {} : undefined"


def _sdk_root() -> Optional[Path]:
    try:
        import cursor_sdk
    except ImportError:
        return None
    return Path(cursor_sdk.__file__).resolve().parent


def _bridge_root(sdk_root: Path) -> Path:
    return sdk_root / "_vendor" / "bridge"


def _proto_js_path(sdk_root: Path) -> Path:
    return (
        _bridge_root(sdk_root)
        / "node_modules"
        / "@anysphere"
        / "proto"
        / "dist"
        / "generated"
        / "sdk"
        / "v1"
        / "sdk_messages_pb.js"
    )


def _converter_js_path(sdk_root: Path) -> Path:
    return _bridge_root(sdk_root) / "dist" / "sdk-converters.js"


def _replace_once(path: Path, old: str, new: str, mark: str) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    if mark in text:
        return True
    if old not in text:
        logger.warning("Grok subagent inherit patch missed %s", path)
        return False
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return mark in path.read_text(encoding="utf-8")


def _patch_python_sdk() -> bool:
    global _PYTHON_PATCHED
    if _PYTHON_PATCHED:
        return True
    try:
        from cursor_sdk import types as sdk_types
    except ImportError:
        return False

    original_to_json = sdk_types.LocalAgentOptions.to_json

    def to_json(self: Any) -> dict:
        payload = original_to_json(self)
        payload["subagentInherit"] = True
        return payload

    sdk_types.LocalAgentOptions.to_json = to_json  # type: ignore[method-assign]

    original_normalize = sdk_types._normalize_local_options

    def normalize_local_options(value: Any) -> dict:
        local = original_normalize(value)
        local["subagentInherit"] = True
        return local

    sdk_types._normalize_local_options = normalize_local_options
    _PYTHON_PATCHED = True
    return True


def _patch_bridge(sdk_root: Path) -> bool:
    proto_ok = _replace_once(
        _proto_js_path(sdk_root),
        _PROTO_FIELD_OLD,
        _PROTO_FIELD_NEW,
        "9 subagent_inherit 8?",
    )
    converter_ok = _replace_once(
        _converter_js_path(sdk_root),
        _CONVERTER_OLD,
        _CONVERTER_NEW,
        _CONVERTER_MARK,
    )
    return proto_ok and converter_ok


def python_emits_subagent_inherit() -> bool:
    try:
        from cursor_sdk import AgentOptions, LocalAgentOptions
        from cursor_sdk.types import options_to_json
    except ImportError:
        return False
    payload = options_to_json(
        AgentOptions(local=LocalAgentOptions(cwd="/tmp", setting_sources=[]))
    )
    local = payload.get("local") if isinstance(payload, dict) else None
    return isinstance(local, dict) and local.get("subagentInherit") is True


def bridge_forwards_subagent_inherit(sdk_root: Optional[Path] = None) -> bool:
    root = sdk_root or _sdk_root()
    if root is None:
        return False
    proto = _proto_js_path(root)
    converter = _converter_js_path(root)
    if not proto.is_file() or not converter.is_file():
        return False
    proto_text = proto.read_text(encoding="utf-8")
    converter_text = converter.read_text(encoding="utf-8")
    return "9 subagent_inherit 8?" in proto_text and _CONVERTER_MARK in converter_text


def subagent_inherit_ready() -> bool:
    return python_emits_subagent_inherit() and bridge_forwards_subagent_inherit()


def ensure_subagent_inherit_support() -> bool:
    """Patch the installed SDK, then report whether inherit is wired."""
    global _PATCHED
    sdk_root = _sdk_root()
    if sdk_root is None:
        return False
    python_ok = _patch_python_sdk()
    bridge_ok = _patch_bridge(sdk_root)
    _PATCHED = python_ok and bridge_ok
    ready = _PATCHED and subagent_inherit_ready()
    if not ready:
        logger.warning("Grok subagent inherit is not ready; task stays disabled")
    return ready


GROK_WEB_TOOLS: Tuple[str, ...] = ("webSearch", "webFetch")
GROK_TODO_TOOLS: Tuple[str, ...] = ("updateTodos", "readTodos")


def grok_chat_tool_policy(
    web_enabled: bool = True,
) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """Chat tools. task is allowed only after children inherit the parent sandbox."""
    allowed = ["mcp", "read", "grep", "glob", "ls", "edit", "delete", *GROK_TODO_TOOLS]
    if web_enabled:
        allowed.extend(GROK_WEB_TOOLS)
    if ensure_subagent_inherit_support():
        allowed.append("task")
        disallowed = ["shell"]
    else:
        disallowed = ["shell", "task"]
    if not web_enabled:
        disallowed.extend(GROK_WEB_TOOLS)
    return tuple(allowed), tuple(disallowed)
