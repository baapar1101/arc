import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "person_group_service": {
        "خطا در دریافت گروه‌های اشخاص": "Error loading person groups",
        "خطا در دریافت گروه": "Error loading the group",
        "خطا در ایجاد گروه": "Error creating the group",
        "خطا در ویرایش گروه": "Error updating the group",
        "خطا در حذف گروه": "Error deleting the group",
    },
    "public_invoice_share_service": {
        "پاسخ نامعتبر": "Invalid response",
        "خطا در دریافت اطلاعات": "Error loading information",
        "PDF خالی دریافت شد": "An empty PDF was received",
        "خطا در شروع پرداخت": "Error starting payment",
    },
    "business_pay_page_service": {
        "خطا در دریافت وضعیت لینک واریز": "Error loading pay-link status",
        "خطا در دریافت تنظیمات لینک واریز": "Error loading pay-link settings",
        "خطا در ذخیره تنظیمات لینک واریز": "Error saving pay-link settings",
        "خطا در ساخت لینک واریز": "Error creating the pay link",
        "خطا در بررسی نام کاربری": "Error checking the username",
    },
    "ping_pong_service": {
        "خطا در ذخیره امتیاز": "Error saving the score",
        "خطا در دریافت آمار": "Error loading statistics",
        "خطا در ارتباط با سرور": "Error connecting to the server",
        "زمان اتصال به سرور به پایان رسید": "The server connection timed out",
        "خطای شبکه": "Network error",
    },
    "voice_chat_controller_web": {
        "کلید API موجود نیست.": "The API key is missing.",
        "اتصال صوت قطع شد.": "The voice connection was dropped.",
        "AudioContext آماده نیست.": "AudioContext is not ready.",
        "خطا در دسترسی به میکروفون: {p0}": "Microphone access error: {p0}",
    },
}

for stem, mapping in MAPS.items():
    src = json.loads((OUT / f"{stem}_fa.json").read_text(encoding="utf-8"))
    out = {row["fa"]: mapping[row["fa"]] for row in src if row["fa"] in mapping}
    (OUT / f"{stem}_en.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(stem, len(out))
