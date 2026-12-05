import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "crm_custom_field_form_left.json": {
        "فیلدهای سفارشی": "Custom fields",
        "فیلد سفارشی": "Custom field",
        "کلید لاتین": "Latin key",
        "برچسب": "Label",
        "هر گزینه در یک خط": "One option per line",
        "کلید و برچسب الزامی است": "Key and label are required",
        "برای فیلد انتخابی حداقل یک گزینه بنویسید": "Write at least one option for a select field",
        "فیلدی تعریف نشده است. فیلدهای متن، عدد، تاریخ و بله/خیر روی سرنخ و فرصت دیده می‌شوند.": "No fields yet. Text, number, date, and yes/no fields appear on leads and deals.",
        "افزودن فیلد": "Add field",
    },
    "android_system_notification_settings_section_left.json": {
        "سرویس پس‌زمینه فعال نشد. مجوز ناتیفیکیشن و محدودیت باتری دستگاه را بررسی کنید.": "The background service did not start. Check notification permission and battery restrictions.",
        "اعلان سیستم اندروید": "Android system notification",
        "شخصی‌سازی ظاهر اعلان‌های دریافتی و اعلان دائمی پس‌زمینه (ساعت، تاریخ، برند و آیکون حسابیکس).": "Customize incoming notifications and the persistent background notification (clock, date, brand, and Hesabix icon).",
        "دریافت اعلان در پس‌زمینه": "Receive notifications in the background",
        "سرویس فعال است (یک اعلان دائمی کم‌اهمیت در سینی نمایش داده می‌شود).": "The service is active (a low-priority persistent notification is shown in the tray).",
        "فعال شده؛ در حال راه‌اندازی سرویس…": "Enabled; starting the service…",
        "با روشن کردن این گزینه، اتصال اعلان‌ها در پس‌زمینه حفظ می‌شود.": "Turning this on keeps the notification connection in the background.",
        "مجوز بدون محدودیت باتری": "Unrestricted battery permission",
        "رنگ تاکید اعلان": "Notification accent color",
        "محتوای اعلان (دریافتی و دائمی)": "Notification content (incoming and persistent)",
        "نمایش تاریخ": "Show date",
        "شمسی و میلادی": "Jalali and Gregorian",
        "فقط شمسی": "Jalali only",
        "فقط میلادی": "Gregorian only",
        "مطابق تقویم برنامه": "Match the app calendar",
        "بدون تاریخ": "No date",
        "نمایش ساعت": "Show time",
        "روی اعلان‌های دریافتی و اعلان دائمی پس‌زمینه": "On incoming notifications and the persistent background notification",
        "برچسب نوع رویداد (مثلاً تیکت)": "Event-type label (for example ticket)",
        "فقط برای اعلان‌های دریافتی": "Incoming notifications only",
        "نام برند «{p0}» در عنوان": "Brand name «{p0}» in the title",
        "چراغ LED اعلان": "Notification LED",
        "لرزش اعلان سیستم": "System notification vibration",
        "آیکون اعلان: سیلوئت سفید حسابیکس در نوار وضعیت؛ لوگوی رنگی مطابق تم روشن/تاریک گوشی در پنل اعلان. Force Stop یا قاتل‌باتری برخی گوشی‌ها سرویس را متوقف می‌کند.": "Notification icon: white Hesabix silhouette in the status bar; colored logo in the notification panel matching the phone light/dark theme. Force Stop or a battery killer on some phones stops the service.",
    },
    "ai_chat_skills_sheet_left.json": {
        "ابتدا یک کسب‌وکار انتخاب کنید": "Select a business first",
        "مهارت وارد شد": "Skill imported",
        "وارد کردن از گیت‌هاب": "Import from GitHub",
        "وارد کردن": "Import",
        "مهارت از گیت‌هاب وارد شد": "Skill imported from GitHub",
        "محلی": "Local",
        "مهارت Anthropic نصب شد": "Anthropic skill installed",
        "وارد کردن ZIP": "Import ZIP",
        "گیت‌هاب": "GitHub",
        "نصب‌شده": "Installed",
        "مهارتی نصب نشده است.": "No skill is installed.",
        "مهارت‌های من": "My skills",
        "مهارتی وارد نشده. ZIP یا گیت‌هاب را امتحان کنید.": "No skill imported. Try ZIP or GitHub.",
        "کتابخانه Anthropic": "Anthropic library",
    },
    "production_orders_page_left.json": {
        "خطا در بارگذاری سفارش‌ها: {p0}": "Error loading orders: {p0}",
        "برنامهٔ مواد سفارش‌های فعال": "Materials plan for active orders",
        "برای سفارش‌های آزادشده یا در حال اجرا نیازی ثبت نشده است.": "No requirements are recorded for released or in-progress orders.",
        "نیاز باقی‌مانده": "Remaining need",
        "رزروشده": "Reserved",
        "کسری تأمین": "Supply shortfall",
        "کافی": "Enough",
        "ردیابی بچ/لات تولید": "Production batch/lot tracking",
        "کد بچ/لات": "Batch/lot code",
        "جست‌وجو": "Search",
        "نتیجهٔ ردیابی: {p0}": "Tracking result: {p0}",
        "سفارشی با این کد بچ/لات پیدا نشد.": "No order was found with this batch/lot code.",
        "{p0} از ": "{p0} of ",
        "آزادسازی": "Release",
        "سفارش آزادسازی شد": "Order released",
        "دسترسی مشاهده موجودی/تولید را ندارید": "You do not have permission to view inventory/production",
        "ردیابی بچ/لات": "Batch/lot tracking",
        "برنامهٔ مواد": "Materials plan",
        "آزادسازی‌شده": "Released",
        "مجموع: {p0}": "Total: {p0}",
    },
    "product_movement_history_report_page_left.json": {
        "هیچ کالایی موجود نیست": "No products available",
        "لطفاً ابتدا کالایی به سیستم اضافه کنید": "Please add a product first",
    },
    "document_monetization_page_left.json": {
        "موجودی کافی": "Sufficient balance",
        "موجودی کیف‌پول کافی نیست": "Wallet balance is not enough",
        "آیا می‌خواهید کیف‌پول را شارژ کنید؟": "Do you want to top up the wallet?",
        "نتیجه: {p0} دوره نهایی شد": "Result: {p0} periods finalized",
        "موجودی کم است. لطفاً کیف‌پول را شارژ کنید.": "Balance is low. Please top up the wallet.",
        "به زودی منقضی می‌شود": "Expires soon",
        "{p0} روز تا انقضا": "{p0} days until expiry",
        "{p0} (کد: {p1})": "{p0} (code: {p1})",
        "هزینه هر سند: {p0} | کسر خودکار: {p1}": "Cost per document: {p0} | auto-debit: {p1}",
        "دوره: {p0} | هر {p1}: {p2}": "Period: {p0} | every {p1}: {p2}",
        " | رایگان تا: {p0}": " | free until: {p0}",
        "دوره/متعلق": "Period/belongs",
        "{p0} ({p1} سند)": "{p0} ({p1} documents)",
        "مشاهده سند حسابداری": "View accounting document",
    },
    "cash_flow_report_page_left.json": {
        "روش مستقیم + غیرمستقیم (IAS 7)": "Direct + indirect method (IAS 7)",
        "روش غیرمستقیم": "Indirect method",
        "نمایش گزارش": "Show report",
        "تغییر خالص نقد": "Net cash change",
        "مانده پایان دوره": "Closing balance",
        "فعالیت‌های عملیاتی (روش مستقیم)": "Operating activities (direct method)",
        "فعالیت‌های سرمایه‌گذاری (IAS 7)": "Investing activities (IAS 7)",
        "فعالیت‌های تأمین مالی (IAS 7)": "Financing activities (IAS 7)",
        "انتقالات": "Transfers",
        "تسعیر و سایر": "Revaluation and other",
        "روش مستقیم — گردش نقد بر اساس طرف مقابل": "Direct method — cash flow by counterparty",
        "ورودی: {p0}  •  خروجی: {p1}": "In: {p0}  •  Out: {p1}",
        "روش غیرمستقیم — از سود خالص به جریان عملیاتی": "Indirect method — from net income to operating cash flow",
        "IAS 7 · تعدیل سرمایه در گردش و استهلاک": "IAS 7 · working-capital and depreciation adjustments",
        "جریان نقد عملیاتی (غیرمستقیم)": "Operating cash flow (indirect)",
        "اختلاف با روش مستقیم (bridge)": "Difference vs direct method (bridge)",
        "گردش بر اساس نوع سند": "Flow by document type",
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
            missing.append(fa[:80])
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
