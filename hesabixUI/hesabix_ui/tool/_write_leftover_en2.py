import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "trial_balance_report_page_left.json": {
        "نوع حساب": "Account type",
        "جمع بدهکار دوره": "Period debit total",
        "جمع بستانکار دوره": "Period credit total",
        "مانده ابتدای دوره (بدهکار)": "Opening balance (debit)",
        "مانده ابتدای دوره (بستانکار)": "Opening balance (credit)",
        "مانده انتهای دوره (بدهکار)": "Closing balance (debit)",
        "مانده انتهای دوره (بستانکار)": "Closing balance (credit)",
        "جمع مانده ابتدای دوره (بدهکار)": "Opening balance total (debit)",
        "جمع مانده ابتدای دوره (بستانکار)": "Opening balance total (credit)",
        "جمع مانده انتهای دوره (بدهکار)": "Closing balance total (debit)",
        "جمع مانده انتهای دوره (بستانکار)": "Closing balance total (credit)",
        "{p0}\nپایه: {p1}": "{p0}\nBase: {p1}",
        "نمایش معادل پایه": "Show base equivalent",
        "۲ ستونی": "2 columns",
        "۴ ستونی": "4 columns",
        "۶ ستونی": "6 columns",
        "۸ ستونی": "8 columns",
        "نحوه نمایش": "Display mode",
        "لیست تخت": "Flat list",
        "سطح حساب": "Account level",
        "مانده صفر": "Zero balance",
        "برای مشاهده دفتر کل روی هر سطر کلیک کنید": "Click a row to open the general ledger",
    },
    "general_ledger_report_page_left.json": {
        "خروجی دفتر کل الکترونیکی مطابق قالب سازمان امور مالیاتی (تمام حساب‌ها)": "Electronic ledger export in the tax-authority template (all accounts)",
        "انتخاب همه معین‌ها": "Select all subsidiary accounts",
        "حساب معینی برای انتخاب یافت نشد.": "No subsidiary account was found.",
        "پاسخ خالی از سرور": "Empty server response",
        "{p0} بدهکار": "{p0} debit",
        "{p0} بستانکار": "{p0} credit",
        "دفتر کل الکترونیکی": "Electronic ledger",
        "همه معین‌ها ({p0} حساب)": "All subsidiary accounts ({p0} accounts)",
        "{p0} حساب انتخاب‌شده": "{p0} accounts selected",
        "پروژه (همه)": "Project (all)",
        "شامل اسناد پیش‌نویس": "Include draft documents",
        "پاک کردن انتخاب": "Clear selection",
        "هیچ حسابی انتخاب نشده": "No account selected",
        "مانده ابتدای دوره": "Opening balance",
        "مانده انتهای دوره": "Closing balance",
        "({p0} حساب)": "({p0} accounts)",
        "حداقل یک حساب انتخاب کنید": "Select at least one account",
        "لطفاً حداقل یک حساب انتخاب کنید": "Please select at least one account",
    },
    "currency_revaluation_page_left.json": {
        "ابتدا از تنظیمات کسب‌وکار، ارزهای جانبی به کسب‌وکار اضافه کنید.": "First add extra currencies to the business from business settings.",
        "ثبت سریع از نرخ روز": "Quick save from daily rate",
        "بارگذاری ارزها: {p0}": "Loading currencies: {p0}",
        "نرخ اسنپ‌شات برای ارزهای این کسب‌وکار یافت نشد. از مدیریت کل، واکشی نرخ را انجام دهید.": "No snapshot rate was found for this business. Fetch rates from central admin.",
        "نرخ‌ها از اسنپ‌شات مرکزی سیستم خوانده می‌شوند (بدون درخواست به API خارجی).": "Rates are read from the central snapshot (no external API call).",
        "{p0} — نرخ به پایه: ": "{p0} — rate to base: ",
        "اسنپ‌شات: {p0} · {p1}": "Snapshot: {p0} · {p1}",
        "ثبت نرخ‌ها": "Save rates",
        "{p0} نرخ تسعیر ثبت شد": "{p0} revaluation rates saved",
        "۱ واحد ارز = نرخ × ۱ واحد از ارز اصلی کسب‌وکار": "1 currency unit = rate × 1 unit of the business base currency",
        "ساعت مؤثر": "Effective time",
        "مثال: 58,500.25": "Example: 58,500.25",
        "نرخ را وارد کنید": "Enter the rate",
        "نرخ معتبر نیست": "The rate is not valid",
        "ثبت شد": "Saved",
        "این نرخ حذف شود؟": "Delete this rate?",
        "ارز جانبی فعال نیست. از تنظیمات کسب‌وکار، ارز اضافه کنید.": "Extra currency is not enabled. Add a currency from business settings.",
        "فیلتر ارز": "Currency filter",
        "۱ واحد ارز = نرخ × ۱ واحد ارز اصلی کسب‌وکار": "1 currency unit = rate × 1 unit of the base currency",
        "زمان مؤثر": "Effective at",
        "نرخ به پایه": "Rate to base",
    },
    "notification_history_page_left.json": {
        "درون برنامه": "In-app",
        "نوع رویداد": "Event type",
        "مشاهده تمام ناتیفیکیشن‌های ارسال شده به شما": "View all notifications sent to you",
        "ناتیفیکیشنی یافت نشد": "No notifications found",
        "جزئیات ناتیفیکیشن": "Notification details",
        "پیام خطا:": "Error message:",
        "کد OTP:": "OTP code:",
        "اعتبار: {p0} دقیقه": "Valid for {p0} minutes",
    },
    "permission_info_widget_left.json": {
        "دسترسی‌های موجود:": "Available permissions:",
        "ویژگی‌های کالا": "Product attributes",
        "انتقال‌ها": "Transfers",
        "انبارها": "Warehouses",
        "حواله‌ها": "Delivery notes",
        "تغییر بهای واحد": "Unit cost change",
    },
}

for name, mapping in MAPS.items():
    src = json.loads((OUT / name).read_text(encoding="utf-8"))
    en_path = OUT / name.replace("_left.json", "_en.json")
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        en = mapping.get(fa)
        if not en:
            missing.append(fa)
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
