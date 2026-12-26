"""سامانه مودیان نباید از HTTPS_PROXY محیطی (Xray) رد شود."""
from __future__ import annotations

from types import SimpleNamespace

from app.integrations.moadian.http import moadian_http_client
from app.integrations.moadian.v1_client import MoadianV1Client
from app.integrations.moadian.v2_client import MoadianV2Client


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        tax_system_sandbox_base_url="https://sandboxrc.tax.gov.ir",
        tax_system_production_base_url="https://tp.tax.gov.ir",
        tax_system_timeout_seconds=45,
        tax_system_user_agent="HesabixTaxClient/1.0",
        tax_system_force_simulation=True,
    )


def _tax_setting() -> SimpleNamespace:
    return SimpleNamespace(
        sandbox_mode=False,
        tax_memory_id="A4AX35",
        economic_code="14014665279",
        private_key=None,
        public_key=None,
        certificate=None,
    )


def test_moadian_http_client_ignores_env_proxy(monkeypatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:10809")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:10809")
    client = moadian_http_client(timeout=45, base_url="https://tp.tax.gov.ir")
    try:
        assert client.trust_env is False
    finally:
        client.close()


def test_moadian_v1_client_ignores_env_proxy(monkeypatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:10809")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:10809")
    client = MoadianV1Client(_settings(), _tax_setting())
    try:
        http_client = client._get_http_client()
        assert http_client.trust_env is False
    finally:
        client.close()


def test_moadian_v2_client_ignores_env_proxy(monkeypatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:10809")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:10809")
    client = MoadianV2Client(_settings(), _tax_setting())
    try:
        http_client = client._get_http_client()
        assert http_client.trust_env is False
    finally:
        client.close()
