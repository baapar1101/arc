from app.core.i18n import apply_format


def test_quota_message_fills_remaining_credits():
    template = "سهمیه رایگان تمام شده است. باقیمانده: {detail} توکن"
    filled = apply_format(template, detail=0, credits_remaining=0, window="daily")
    assert "{detail}" not in filled
    assert "0" in filled


def test_new_quota_template_uses_credits_remaining():
    template = "سهمیه این پلن تمام شده است. باقی‌مانده: {credits_remaining} کردیت. تا ریست سهمیه صبر کنید یا پلن را ارتقا دهید."
    filled = apply_format(template, credits_remaining=0, window="daily")
    assert "{credits_remaining}" not in filled
    assert "0" in filled
