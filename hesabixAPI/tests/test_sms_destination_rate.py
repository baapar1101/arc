from unittest.mock import MagicMock, patch

from app.services.providers.sms_provider import SmsProvider


def _provider() -> SmsProvider:
	svc = SmsProvider.__new__(SmsProvider)
	svc.provider_name = "behinsms"
	svc.username = "u"
	svc.password = "p"
	svc.sender = "3000"
	svc.api_key = None
	svc.is_flash = False
	svc._provider = MagicMock()
	return svc


@patch("app.services.sms_destination_rate_limit.record_destination_sms_send")
@patch("app.services.sms_destination_rate_limit.check_destination_sms_rate", return_value=None)
def test_successful_send_records_rate(check_fn, record_fn) -> None:
	svc = _provider()
	svc._provider.send_text.return_value = (True, "123", None)
	ok, message_id, err = svc.send_text_with_details(to_phone="09121234567", text="سلام")
	assert ok is True
	assert message_id == "123"
	assert err is None
	record_fn.assert_called_once()
	check_fn.assert_called_once()


@patch("app.services.sms_destination_rate_limit.record_destination_sms_send")
@patch(
	"app.services.sms_destination_rate_limit.check_destination_sms_rate",
	return_value="تعداد ارسال پیامک به این شماره در 60 دقیقه اخیر بیش از حد مجاز (5) است. لطفاً بعداً تلاش کنید.",
)
def test_rate_limit_does_not_record_or_call_panel(check_fn, record_fn) -> None:
	svc = _provider()
	ok, message_id, err = svc.send_text_with_details(to_phone="09121234567", text="سلام")
	assert ok is False
	assert message_id is None
	assert "حد مجاز" in (err or "")
	svc._provider.send_text.assert_not_called()
	record_fn.assert_not_called()


@patch("app.services.sms_destination_rate_limit.record_destination_sms_send")
@patch("app.services.sms_destination_rate_limit.check_destination_sms_rate", return_value=None)
def test_failed_panel_send_does_not_record_rate(check_fn, record_fn) -> None:
	svc = _provider()
	svc._provider.send_text.return_value = (False, None, "timeout")
	ok, _, err = svc.send_text_with_details(to_phone="09121234567", text="سلام")
	assert ok is False
	assert err == "timeout"
	record_fn.assert_not_called()
