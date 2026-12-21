"""Cursor / Grok Build MCP OAuth redirect URIs must be accepted in production."""
from __future__ import annotations

from adapters.api.v1.ai.mcp_oauth import _trusted_redirect_uri


CURSOR_DCR_REDIRECTS = (
    "cursor://anysphere.cursor-mcp/oauth/callback",
    "https://www.cursor.com/agents/mcp/oauth/callback",
    "http://localhost:8787/callback",
)


def test_production_trusts_cursor_grok_build_dcr_redirects(monkeypatch):
    monkeypatch.setattr("adapters.api.v1.ai.mcp_oauth._is_production", lambda: True)
    for uri in CURSOR_DCR_REDIRECTS:
        assert _trusted_redirect_uri(uri) is True, uri
    assert _trusted_redirect_uri("http://127.0.0.1:8787/callback") is True
    assert _trusted_redirect_uri("https://cursor.com/agents/mcp/oauth/callback") is True


def test_untrusted_redirects_remain_rejected(monkeypatch):
    monkeypatch.setattr("adapters.api.v1.ai.mcp_oauth._is_production", lambda: True)
    assert _trusted_redirect_uri("http://evil.example/callback") is False
    assert _trusted_redirect_uri("https://evil.example/callback") is False
    assert _trusted_redirect_uri("cursor://evil-app/oauth/callback") is False
    assert _trusted_redirect_uri("cursor://anysphere.cursor-mcp/oauth/other") is False
