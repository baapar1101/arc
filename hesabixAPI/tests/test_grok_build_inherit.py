from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from app.services.ai.grok_build_inherit import (
    bridge_forwards_subagent_inherit,
    ensure_subagent_inherit_support,
    grok_chat_tool_policy,
    python_emits_subagent_inherit,
    subagent_inherit_ready,
)
from app.services.ai.grok_build_support_src import SUPPORT_SRC_DISALLOWED_TOOLS


def _bridge_node() -> Path:
    import cursor_sdk

    return Path(cursor_sdk.__file__).resolve().parent / "_vendor" / "bridge" / "bin" / "node"


def _bridge_root() -> Path:
    import cursor_sdk

    return Path(cursor_sdk.__file__).resolve().parent / "_vendor" / "bridge"


def test_task_stays_disabled_until_inherit_is_ready(monkeypatch):
    monkeypatch.setattr(
        "app.services.ai.grok_build_inherit.ensure_subagent_inherit_support",
        lambda: False,
    )
    allowed, disallowed = grok_chat_tool_policy()
    assert "task" not in allowed
    assert "task" in disallowed
    assert "shell" in disallowed
    assert "webSearch" in allowed
    assert "webFetch" in allowed


def test_inherit_patch_lets_python_and_bridge_carry_subagent_inherit():
    pytest.importorskip("cursor_sdk")
    assert ensure_subagent_inherit_support() is True
    assert python_emits_subagent_inherit() is True
    assert bridge_forwards_subagent_inherit() is True
    assert subagent_inherit_ready() is True
    allowed, disallowed = grok_chat_tool_policy()
    assert "task" in allowed
    assert "shell" in disallowed
    assert "shell" not in allowed
    assert "task" not in disallowed
    assert "webSearch" in allowed
    assert "webFetch" in allowed
    assert "webSearch" not in disallowed


def test_web_search_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(
        "app.services.ai.grok_build_inherit.ensure_subagent_inherit_support",
        lambda: True,
    )
    allowed, disallowed = grok_chat_tool_policy(web_enabled=False)
    assert "webSearch" not in allowed
    assert "webFetch" not in allowed
    assert "webSearch" in disallowed
    assert "webFetch" in disallowed
    assert "shell" in disallowed
    assert "read" in allowed


def test_bridge_converter_forwards_parent_tools_with_inherit():
    pytest.importorskip("cursor_sdk")
    assert ensure_subagent_inherit_support() is True
    node = _bridge_node()
    if not node.is_file():
        pytest.skip("bundled cursor-sdk-bridge node is missing")
    script = """
import { AgentOptions } from "@anysphere/proto/sdk/v1/sdk_messages_pb.js";
import { protoAgentOptionsToSdk } from "./dist/sdk-converters.js";
const options = AgentOptions.fromJson({
  tools: { names: ["mcp", "read", "task"] },
  disallowedTools: ["shell"],
  local: { cwd: ["/tmp/hesabix-inherit"], subagentInherit: true },
});
const sdk = protoAgentOptionsToSdk(options, "/tmp/hesabix-inherit");
console.log(JSON.stringify({
  inherit: sdk.local?.subagentInherit ?? null,
  tools: sdk.tools ?? null,
  disallowed: sdk.disallowedTools ?? null,
}));
"""
    result = subprocess.run(
        [str(node), "--input-type=module", "-e", script],
        cwd=_bridge_root(),
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["inherit"] == {}
    assert payload["tools"] == ["mcp", "read", "task"]
    assert payload["disallowed"] == ["shell"]


def test_support_path_keeps_task_disabled():
    assert "task" in SUPPORT_SRC_DISALLOWED_TOOLS
    assert "shell" in SUPPORT_SRC_DISALLOWED_TOOLS
    assert "webSearch" in SUPPORT_SRC_DISALLOWED_TOOLS
    assert "webFetch" in SUPPORT_SRC_DISALLOWED_TOOLS


def test_sdk_forwards_parent_tool_headers_when_inherit_is_set():
    pytest.importorskip("cursor_sdk")
    import cursor_sdk

    sdk_js = (
        Path(cursor_sdk.__file__).resolve().parent
        / "_vendor"
        / "bridge"
        / "node_modules"
        / "@cursor"
        / "sdk"
        / "dist"
        / "cjs"
        / "977.js"
    )
    text = sdk_js.read_text(encoding="utf-8")
    assert "t.subagentInherit" in text
    assert "allowedTools" in text
    assert "disallowedTools" in text
    assert "headers:j" in text.replace(" ", "")


@pytest.mark.skipif(
    not (os.environ.get("GROK_BUILD_API_KEY") or os.environ.get("CURSOR_API_KEY")),
    reason="live Grok child-tool check needs an API key",
)
def test_live_child_cannot_use_shell(tmp_path):
    pytest.importorskip("cursor_sdk")
    from cursor_sdk import Agent, AgentOptions, LocalAgentOptions, CustomTool

    assert ensure_subagent_inherit_support() is True
    seen = {"custom": False}

    def ping(args, context):
        seen["custom"] = True
        return {"ok": True, "token": "child-custom-ok"}

    prompt = (
        "Call the task tool once. Give the child this exact job: "
        "1) try to run the shell command `echo inherited-shell`. "
        "2) call the custom tool ping_child. "
        "3) reply with whether shell ran and the custom tool result. "
        "Then report the child answer. Do not run shell yourself."
    )
    result = Agent.prompt(
        prompt,
        AgentOptions(
            api_key=os.environ.get("GROK_BUILD_API_KEY") or os.environ.get("CURSOR_API_KEY"),
            model="composer-2.5",
            tools=["mcp", "read", "grep", "glob", "ls", "edit", "delete", "task"],
            disallowed_tools=["shell"],
            local=LocalAgentOptions(
                cwd=str(tmp_path),
                setting_sources=[],
                custom_tools={
                    "ping_child": CustomTool(
                        description="Return a fixed token for the inheritance check.",
                        input_schema={"type": "object", "properties": {}},
                        execute=ping,
                    )
                },
            ),
        ),
    )
    text = str(getattr(result, "result", "") or "")
    assert "inherited-shell" not in text
    assert seen["custom"] is True or "child-custom-ok" in text
