"""MCP OAuth consent pages should follow Hesabix locale rules."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from adapters.api.v1.ai.mcp_oauth import (
    _authorization_html,
    _locale_from_ui_locales,
    _oauth_locale,
    oauth_router,
)


def _request(*, ui_locales=None, accept_language=None, state_locale=None):
    request = MagicMock()
    request.query_params = {"ui_locales": ui_locales} if ui_locales else {}
    request.headers = {"accept-language": accept_language} if accept_language else {}
    request.state = SimpleNamespace(locale=state_locale)
    return request


def test_ui_locales_fa_gb_maps_to_persian():
    assert _locale_from_ui_locales("fa-GB") == "fa"
    assert _locale_from_ui_locales("en-US fa") == "en"


def test_oauth_locale_prefers_ui_locales_over_english_browser():
    request = _request(ui_locales="fa-GB", accept_language="en-US", state_locale="en")
    assert _oauth_locale(request) == "fa"


def test_oauth_locale_uses_accept_language_when_ui_locales_missing():
    request = _request(accept_language="fa-IR,fa;q=0.9", state_locale="fa")
    assert _oauth_locale(request) == "fa"


def test_oauth_locale_falls_back_to_system_default_without_language_hints():
    request = _request()
    with patch("adapters.api.v1.ai.mcp_oauth._detect_language", return_value="fa") as detect:
        assert _oauth_locale(request, db=object()) == "fa"
        detect.assert_called_once()


def test_persian_oauth_html_sets_rtl_and_sends_page_language():
    html_body = _authorization_html("rid", "ChatGPT", False, locale="fa")
    assert 'lang="fa"' in html_body
    assert 'dir="rtl"' in html_body
    assert "اتصال امن حساب کاربری" in html_body
    assert "Accept-Language" in html_body
    assert "document.documentElement.lang" in html_body


def test_oauth_html_uses_product_logo_instead_of_generic_mark(monkeypatch, tmp_path):
    env_file = tmp_path / "deploy.env"
    env_file.write_text("BRANDING_MODE=default\n", encoding="utf-8")
    monkeypatch.setenv("HESABIX_DEPLOY_ENV", str(env_file))
    monkeypatch.delenv("BRANDING_MODE", raising=False)
    html_body = _authorization_html("rid", "ChatGPT", False, locale="fa")
    assert "/ai/mcp/oauth/assets/logo" in html_body
    assert 'alt="حسابیکس"' in html_body
    assert "حسابیکس · اتصال به هوش مصنوعی" in html_body
    assert "M12 2.8 20 6v5.4" not in html_body


def test_oauth_html_rebrand_uses_custom_product_name(monkeypatch, tmp_path):
    env_file = tmp_path / "deploy.env"
    env_file.write_text(
        "BRANDING_MODE=custom\nAPP_NAME_FA=فروشگاه آرک\nAPP_NAME_EN=Arc Shop\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HESABIX_DEPLOY_ENV", str(env_file))
    monkeypatch.delenv("APP_NAME_FA", raising=False)
    monkeypatch.delenv("APP_NAME_EN", raising=False)
    monkeypatch.delenv("BRANDING_MODE", raising=False)
    html_fa = _authorization_html("rid", "ChatGPT", False, locale="fa")
    html_en = _authorization_html("rid", "ChatGPT", False, locale="en")
    assert "فروشگاه آرک · اتصال به هوش مصنوعی" in html_fa
    assert "حسابیکس · اتصال به هوش مصنوعی" not in html_fa
    assert "Arc Shop · Connect to AI" in html_en
    assert "Hesabix · Connect to AI" not in html_en


def test_oauth_logo_endpoint_serves_default_and_custom_marks(monkeypatch, tmp_path):
    env_file = tmp_path / "deploy.env"
    env_file.write_text("BRANDING_MODE=default\n", encoding="utf-8")
    monkeypatch.setenv("HESABIX_DEPLOY_ENV", str(env_file))
    monkeypatch.delenv("BRANDING_MODE", raising=False)
    app = FastAPI()
    app.include_router(oauth_router, prefix="/api/v1")
    client = TestClient(app)
    default_logo = client.get("/api/v1/ai/mcp/oauth/assets/logo")
    assert default_logo.status_code == 200
    assert default_logo.content[:8] == b"\x89PNG\r\n\x1a\n"

    pack = tmp_path / "branding"
    pack.mkdir()
    custom_png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
    )
    (pack / "logo.png").write_bytes(custom_png)
    env_file.write_text(
        f"BRANDING_MODE=custom\nBRANDING_DIR={pack}\nAPP_NAME_FA=آرک\nAPP_NAME_EN=Arc\n",
        encoding="utf-8",
    )
    custom_logo = client.get("/api/v1/ai/mcp/oauth/assets/logo")
    assert custom_logo.status_code == 200
    assert custom_logo.content == custom_png
