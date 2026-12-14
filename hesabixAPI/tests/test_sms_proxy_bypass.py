"""پنل پیامک ایران‌محور نباید از HTTPS_PROXY محیطی (Xray) رد شود."""
from unittest.mock import MagicMock, patch

from app.services.providers.behin_sms_provider import BehinSmsProvider
from app.services.providers.sunway_sms_provider import SunwaySmsProvider


def _ok_client(mock_client_cls: MagicMock) -> MagicMock:
	mock_response = MagicMock()
	mock_response.text = "1234567"
	mock_response.status_code = 200
	mock_client = MagicMock()
	mock_client.__enter__.return_value = mock_client
	mock_client.get.return_value = mock_response
	mock_client_cls.return_value = mock_client
	return mock_client


@patch("app.services.providers.behin_sms_provider.httpx.Client")
def test_behin_ignores_env_https_proxy(mock_client_cls: MagicMock, monkeypatch) -> None:
	monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:10809")
	monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:10809")
	_ok_client(mock_client_cls)
	BehinSmsProvider(username="u", password="p", sender="3000").send_text(
		to_phone="09121234567", text="سلام"
	)
	assert mock_client_cls.call_args.kwargs["trust_env"] is False


@patch("app.services.providers.sunway_sms_provider.httpx.Client")
def test_sunway_ignores_env_https_proxy(mock_client_cls: MagicMock, monkeypatch) -> None:
	monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:10809")
	_ok_client(mock_client_cls)
	SunwaySmsProvider(username="u", password="p", sender="3000").send_text(
		to_phone="09121234567", text="سلام"
	)
	assert mock_client_cls.call_args.kwargs["trust_env"] is False
