from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

from app.services.ai.grok_build_support_src import (
    SUPPORT_SRC_ALLOWED_TOOLS,
    SUPPORT_SRC_DISALLOWED_TOOLS,
    SUPPORT_SRC_INSTRUCTIONS,
    looks_like_hesabix_source,
    resolve_support_src_dir,
)
from app.services.ai.ai_provider import GrokBuildProvider
from app.services.support.ticket_auto_reply_service import TicketAutoReplyService

REPO_ROOT = Path(__file__).resolve().parents[2]
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync_support_src.sh"


def _init_git_repo(path: Path, message: str) -> str:
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@hesabix.local"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", message], cwd=path, check=True, capture_output=True)
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()


def _stub_cursor_sdk(monkeypatch):
    captured = {}

    class Agent:
        @staticmethod
        def prompt(prompt, options):
            captured["prompt"] = prompt
            captured["tools"] = getattr(options, "tools", "missing")
            captured["disallowed_tools"] = getattr(options, "disallowed_tools", None)
            captured["name"] = getattr(options, "name", None)
            return SimpleNamespace(status="finished", result="ok", error_message=None)

    class AgentOptions:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.tools = kwargs.get("tools")
            self.disallowed_tools = kwargs.get("disallowed_tools")
            self.api_key = kwargs.get("api_key")
            self.model = kwargs.get("model")
            self.name = kwargs.get("name")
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
    monkeypatch.setattr("app.services.ai.grok_build_login.apply_grok_runtime_env", lambda: None)
    return captured


def test_missing_support_src_resolves_to_none(tmp_path, monkeypatch):
    monkeypatch.setenv("HESABIX_SUPPORT_SRC_DIR", str(tmp_path / "missing"))
    assert resolve_support_src_dir() is None


def test_empty_dir_is_not_hesabix_source(tmp_path, monkeypatch):
    monkeypatch.setenv("HESABIX_SUPPORT_SRC_DIR", str(tmp_path))
    assert looks_like_hesabix_source(tmp_path) is False
    assert resolve_support_src_dir() is None


def test_ui_tree_is_accepted_as_support_src(tmp_path, monkeypatch):
    root = tmp_path / "support-src"
    (root / "hesabixUI").mkdir(parents=True)
    monkeypatch.setenv("HESABIX_SUPPORT_SRC_DIR", str(root))
    assert resolve_support_src_dir() == root.resolve()


def test_provider_without_source_stays_tool_free(monkeypatch, tmp_path):
    monkeypatch.setenv("HESABIX_SUPPORT_SRC_DIR", str(tmp_path / "missing"))
    captured = _stub_cursor_sdk(monkeypatch)
    provider = GrokBuildProvider("key")
    result = provider.chat_completion(
        [{"role": "user", "content": "سلام"}],
        model="composer-2.5",
        max_tokens=32,
        temperature=0.2,
        tools=[{"type": "function", "function": {"name": "search_invoices"}}],
    )
    assert captured["tools"] == []
    assert "mcp" in (captured.get("disallowed_tools") or [])
    assert "shell" in (captured.get("disallowed_tools") or [])
    cwd = captured["local_kwargs"]["cwd"]
    assert not str(cwd).endswith("support-src")
    assert SUPPORT_SRC_INSTRUCTIONS.strip() not in captured["prompt"]
    assert result["message"]["content"] == "ok"


def test_provider_with_source_uses_read_tools(monkeypatch, tmp_path):
    root = tmp_path / "support-src"
    (root / "hesabixUI").mkdir(parents=True)
    (root / "docs" / "help-content").mkdir(parents=True)
    monkeypatch.setenv("HESABIX_SUPPORT_SRC_DIR", str(root))
    captured = _stub_cursor_sdk(monkeypatch)
    provider = GrokBuildProvider("key")
    provider.chat_completion(
        [{"role": "user", "content": "کالا را چطور ثبت کنم؟"}],
        model="composer-2.5",
        max_tokens=32,
        temperature=0.2,
        tools=[{"type": "function", "function": {"name": "search_invoices"}}],
    )
    assert captured["tools"] == list(SUPPORT_SRC_ALLOWED_TOOLS)
    assert "search_invoices" not in captured["tools"]
    assert captured["disallowed_tools"] == list(SUPPORT_SRC_DISALLOWED_TOOLS)
    assert "task" in captured["disallowed_tools"]
    assert captured["local_kwargs"]["cwd"] == str(root.resolve())
    assert captured["local_kwargs"]["setting_sources"] == []
    assert SUPPORT_SRC_INSTRUCTIONS.strip() in captured["prompt"]
    assert "کالا را چطور ثبت کنم؟" in captured["prompt"]
    assert os.path.isdir(root)
    assert (root / "hesabixUI").is_dir()


def test_ticket_system_prompt_asks_to_grep_source():
    prompt = TicketAutoReplyService._system_prompt(SimpleNamespace(), "ثبت کالا")
    assert "ثبت کالا" in prompt
    assert "help-content" in prompt
    assert "grep" in prompt
    assert "حدس نزن" in prompt


def test_sync_script_tracks_deployed_commit(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / "hesabixUI").mkdir()
    (app / "hesabixUI" / "README.md").write_text("ui v1\n", encoding="utf-8")
    sha1 = _init_git_repo(app, "v1")

    env = {**os.environ, "APP_ROOT": str(tmp_path)}
    first = subprocess.run(
        ["bash", str(SYNC_SCRIPT)],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    support = tmp_path / "support-src"
    assert support.is_dir()
    assert (support / "hesabixUI" / "README.md").read_text(encoding="utf-8") == "ui v1\n"
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=support, text=True).strip()
    assert head == sha1
    assert "already at" not in first.stdout or sha1 in first.stdout

    (app / "hesabixUI" / "README.md").write_text("ui v2\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=app, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "v2"], cwd=app, check=True, capture_output=True)
    sha2 = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=app, text=True).strip()
    assert sha2 != sha1

    subprocess.run(["bash", str(SYNC_SCRIPT)], env=env, check=True, capture_output=True, text=True)
    assert (support / "hesabixUI" / "README.md").read_text(encoding="utf-8") == "ui v2\n"
    head2 = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=support, text=True).strip()
    assert head2 == sha2

    again = subprocess.run(
        ["bash", str(SYNC_SCRIPT)],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "already at" in again.stdout
    assert sha2 in again.stdout
