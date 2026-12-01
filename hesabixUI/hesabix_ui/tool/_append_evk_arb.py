import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "lib" / "l10n"

NEW_EN = {
    "evkOtpTitle": "OTP login",
    "evkOtpDesc": "This event fires when a one-time login code is sent.",
    "evkOtpWhen": "When OTP login is requested",
    "evkOtpRecipient": "The requesting user",
    "evkPwdTitle": "Forgot password",
    "evkPwdDesc": "This event fires when a user requests a password reset.",
    "evkPwdWhen": "When a password reset is requested",
    "evkPwdRecipient": "The requesting user",
    "evkTktTitle": "New ticket created",
    "evkTktDesc": "This event fires when a user creates a new ticket.",
    "evkTktWhen": "When a new ticket is created",
    "evkTktRecipient": "All support operators",
    "evkUsrTitle": "User replied to ticket",
    "evkUsrDesc": "This event fires when a user replies to an existing ticket.",
    "evkUsrWhen": "When a user replies to a ticket",
    "evkUsrRecipient": "The assigned operator or all operators",
    "evkOpTitle": "Operator replied to ticket",
    "evkOpDesc": "This event fires when an operator replies to a ticket.",
    "evkOpWhen": "When an operator replies to a ticket",
    "evkOpRecipient": "The ticket owner",
    "evkSamplePaymentProblem": "Payment problem",
    "evkSamplePriorityHigh": "High",
    "evkSampleTicketMessage": "Ticket message text...",
    "evkSamplePleaseReview": "Please review...",
    "evkSampleIssueReviewed": "Your issue was reviewed...",
    "evkSampleSupport": "Support",
    "evkTplOtp": "Your login code: %code%\nThis code is valid for %expiry_minutes% minutes.",
    "evkTplPwd": "Hello %user_name%,\nUse the link below to reset your password:\n%token%\nThis link is valid for %expiry_hours% hours.",
    "evkTplTkt": "New ticket: %ticket_title%\nUser: %user_name%\nTicket number: #%ticket_id%",
    "evkTplUsr": "User %user_name% replied to ticket #%ticket_id%:\n%message_preview%",
    "evkTplOp": "Operator %operator_name% replied to ticket #%ticket_id%:\n%message_preview%",
    "evkTplDefault": "%param1%\n%param2%",
}

NEW_FA = {
    "evkOtpTitle": "ورود با OTP",
    "evkOtpDesc": "این رویداد هنگام ارسال کد یک‌بارمصرف برای ورود کاربر فعال می‌شود.",
    "evkOtpWhen": "هنگام درخواست ورود با OTP",
    "evkOtpRecipient": "کاربر درخواست‌دهنده",
    "evkPwdTitle": "فراموشی کلمه عبور",
    "evkPwdDesc": "این رویداد هنگام درخواست بازیابی کلمه عبور توسط کاربر فعال می‌شود.",
    "evkPwdWhen": "هنگام درخواست فراموشی کلمه عبور",
    "evkPwdRecipient": "کاربر درخواست‌دهنده",
    "evkTktTitle": "ایجاد تیکت جدید",
    "evkTktDesc": "این رویداد هنگام ایجاد تیکت جدید توسط کاربر فعال می‌شود.",
    "evkTktWhen": "هنگام ایجاد تیکت جدید",
    "evkTktRecipient": "تمام اپراتورهای پشتیبانی",
    "evkUsrTitle": "پاسخ کاربر به تیکت",
    "evkUsrDesc": "این رویداد هنگام پاسخ کاربر به تیکت موجود فعال می‌شود.",
    "evkUsrWhen": "هنگام پاسخ کاربر به تیکت",
    "evkUsrRecipient": "اپراتور تخصیص‌یافته یا تمام اپراتورها",
    "evkOpTitle": "پاسخ اپراتور به تیکت",
    "evkOpDesc": "این رویداد هنگام پاسخ اپراتور به تیکت فعال می‌شود.",
    "evkOpWhen": "هنگام پاسخ اپراتور به تیکت",
    "evkOpRecipient": "کاربر صاحب تیکت",
    "evkSamplePaymentProblem": "مشکل در پرداخت",
    "evkSamplePriorityHigh": "بالا",
    "evkSampleTicketMessage": "متن پیام تیکت...",
    "evkSamplePleaseReview": "لطفاً بررسی کنید...",
    "evkSampleIssueReviewed": "مشکل شما بررسی شد...",
    "evkSampleSupport": "پشتیبانی",
    "evkTplOtp": "کد ورود شما: %code%\nاین کد تا %expiry_minutes% دقیقه اعتبار دارد.",
    "evkTplPwd": "سلام %user_name% عزیز،\nبرای بازیابی کلمه عبور خود از لینک زیر استفاده کنید:\n%token%\nاین لینک تا %expiry_hours% ساعت معتبر است.",
    "evkTplTkt": "تیکت جدید: %ticket_title%\nکاربر: %user_name%\nشماره تیکت: #%ticket_id%",
    "evkTplUsr": "کاربر %user_name% به تیکت #%ticket_id% پاسخ داد:\n%message_preview%",
    "evkTplOp": "اپراتور %operator_name% به تیکت #%ticket_id% پاسخ داد:\n%message_preview%",
    "evkTplDefault": "%param1%\n%param2%",
}


def append_arb(path: Path, keys: dict[str, object]) -> None:
    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    items = list(keys.items())
    lines = []
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    payload = head + "\n" + "\n".join(lines) + "\n}\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    last_err: OSError | None = None
    for _ in range(8):
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(path)
            return
        except OSError as exc:
            last_err = exc
            time.sleep(0.25)
    if last_err:
        raise last_err


append_arb(ROOT / "app_en.arb", NEW_EN)
append_arb(ROOT / "app_fa.arb", NEW_FA)
print("appended", len(NEW_EN), "evk keys")
