import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "tax_settings_service": {
        "پاسخ نامعتبر از سرور": "Invalid response from the server",
        "خطا در دریافت تنظیمات سامانه مودیان": "Error loading tax authority settings",
        "خطا در ذخیره تنظیمات سامانه مودیان": "Error saving tax authority settings",
        "خطا در تولید کلید سامانه مودیان": "Error generating the tax authority key",
        "خطا در دریافت گزارش کیفیت داده": "Error loading the data-quality report",
        "خطا در تست اتصال به سامانه مودیان": "Error testing the tax authority connection",
        "تغییر روش ارسال مالیاتی ناموفق بود": "Changing the tax submission method failed",
        "بررسی اتصال فن‌آوا ناموفق بود": "Fanava connection check failed",
        "بررسی اتصال معتمد آسا ناموفق بود": "Motamed Asa connection check failed",
        "دریافت لینک ثبت‌نام معتمد آسا ناموفق بود": "Could not load the Motamed Asa registration link",
        "ثبت کلید API معتمد آسا ناموفق بود": "Saving the Motamed Asa API key failed",
    },
    "person_service": {
        "خطا در دریافت لیست اشخاص": "Error loading the person list",
        "خطا در دریافت لیست اشخاص: {p0}": "Error loading the person list: {p0}",
        "خطا در دریافت جزئیات شخص": "Error loading person details",
        "خطا در دریافت جزئیات شخص: {p0}": "Error loading person details: {p0}",
        "خطا در دریافت مانده ارزی شخص": "Error loading the person's currency balances",
        "خطا در دریافت مانده ارزی شخص: {p0}": "Error loading the person's currency balances: {p0}",
        "خطا در ایجاد شخص": "Error creating the person",
        "خطا در ایجاد شخص: {p0}": "Error creating the person: {p0}",
        "خطا در ویرایش شخص": "Error updating the person",
        "خطا در ویرایش شخص: {p0}": "Error updating the person: {p0}",
        "خطا در حذف شخص": "Error deleting the person",
        "خطا در حذف شخص: {p0}": "Error deleting the person: {p0}",
        "خطا در دریافت خلاصه اشخاص": "Error loading the persons summary",
        "خطا در دریافت خلاصه اشخاص: {p0}": "Error loading the persons summary: {p0}",
        "خطا در دریافت لینک اشتراک: {p0}": "Error loading the share link: {p0}",
        "خطا در ایجاد لینک اشتراک: {p0}": "Error creating the share link: {p0}",
        "خطا در لغو لینک اشتراک: {p0}": "Error revoking the share link: {p0}",
    },
    "android_notification_content_builder": {
        "اعلان": "Notification",
        "شمسی {p0}": "Jalali {p0}",
        "میلادی {p0}": "Gregorian {p0}",
        "{p0} · دریافت اعلان‌ها": "{p0} · receiving notifications",
        "دریافت اعلان‌ها": "Receiving notifications",
        "اتصال پس‌زمینه فعال است": "Background connection is active",
        "توقف از تنظیمات ناتیفیکیشن": "Stop from notification settings",
        "تیکت جدید": "New ticket",
        "پاسخ کاربر": "User reply",
        "پاسخ پشتیبانی": "Support reply",
        "اختصاص تیکت": "Ticket assigned",
        "تغییر وضعیت تیکت": "Ticket status changed",
        "تست سیستم": "System test",
        "پشتیبانی": "Support",
        "شمسی {p0} | میلادی {p1}": "Jalali {p0} | Gregorian {p1}",
    },
    "expense_income_service": {
        "خطا در ارتباط با سرور": "Error connecting to the server",
        "درآمد": "Income",
        "هزینه": "Expense",
        "بانک": "Bank",
        "صندوق": "Cash register",
        "تنخواهگردان": "Petty cash",
        "چک": "Check",
        "خرج چک": "Check expenditure",
        "شخص": "Person",
        "حساب": "Account",
    },
    "email_service": {
        "خوش آمدید به حسابیکس": "Welcome to Hesabix",
        "سلام {p0}،\n\nبه حسابیکس خوش آمدید! امیدواریم تجربه خوبی داشته باشید.\n\nبا احترام\nتیم حسابیکس": "Hello {p0},\n\nWelcome to Hesabix! We hope you have a great experience.\n\nRegards\nThe Hesabix team",
        "بازیابی رمز عبور": "Password recovery",
        "برای بازیابی رمز عبور روی لینک زیر کلیک کنید:\n\n{p0}\n\nاین لینک تا 1 ساعت معتبر است.": "Click the link below to reset your password:\n\n{p0}\n\nThis link is valid for 1 hour.",
        "خطا در ارتباط با سرور: {p0}": "Server communication error: {p0}",
        "خطا در اتصال به سرور - لطفاً اتصال اینترنت خود را بررسی کنید": "Could not connect to the server — check your internet connection",
        "زمان دریافت پاسخ از سرور به پایان رسید": "The server response timed out",
        "خطای نامشخص: {p0}": "Unknown error: {p0}",
        "بدنه درخواست": "Request body",
        "نام کانفیگ": "Config name",
        "میزبان SMTP": "SMTP host",
        "پورت SMTP": "SMTP port",
        "نام کاربری SMTP": "SMTP username",
        "رمز عبور SMTP": "SMTP password",
        "ایمیل فرستنده": "Sender email",
        "نام فرستنده": "Sender name",
        "وضعیت فعال": "Enabled",
    },
}

for stem, mapping in MAPS.items():
    src = json.loads((OUT / f"{stem}_fa.json").read_text(encoding="utf-8"))
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa in mapping:
            out[fa] = mapping[fa]
        else:
            missing.append(fa[:80])
    (OUT / f"{stem}_en.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(stem, "mapped", len(out), "missing", len(missing))
    for m in missing:
        print("  MISSING", m)
