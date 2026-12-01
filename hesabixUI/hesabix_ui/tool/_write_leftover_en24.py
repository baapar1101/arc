import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "mobile_barcode_scan_screen": {
        "روشن کردن فلش": "Turn flash on",
        "فلش در دسترس نیست": "Flash is not available",
        "تعویض دوربین (جلو / عقب)": "Switch camera (front / back)",
        "بارکد یا کیوآرکد را در مقابل دوربین قرار دهید": "Place the barcode or QR code in front of the camera",
    },
    "workflow_analytics_dialog": {
        "توزیع خطاها": "Error distribution",
        "جزئیات خطاها": "Error details",
        "بازه زمانی:": "Time range:",
        "آخرین رخداد: {p0}": "Last occurrence: {p0}",
    },
    "user_support_tab_bar": {
        "منتظر پاسخ": "Awaiting reply",
    },
    "ticket_csat_dialog": {
        "رضایت از پشتیبانی": "Support satisfaction",
        "از پاسخگویی تیم پشتیبانی چقدر راضی بودید؟": "How satisfied were you with the support team's response?",
    },
    "ai_ticket_assistant": {
        "پاسخی ارسال نشد": "No reply was sent",
        "پاسخ با موفقیت ارسال شد": "Reply sent successfully",
        "خطا در ارسال پاسخ: {p0}": "Error sending reply: {p0}",
    },
    "person_balances_by_currency_card": {
        "مانده به تفکیک ارز": "Balance by currency",
        "معادل ریالی بر اساس نرخ مرجع ثبت‌شده در اسناد محاسبه شده است.": "The base-currency equivalent is calculated from the reference rate stored on documents.",
    },
    "commission_percentage_field": {
        "لطفا عدد معتبر وارد کنید": "Please enter a valid number",
    },
    "calculator_dialog": {
        "نتیجه کپی شد": "Result copied",
        "کپی نتیجه": "Copy result",
    },
    "ticket_action_bar": {
        "بدون تخصیص": "Unassigned",
    },
    "label_pdf_preview_embed_web": {
        "فایل PDF خالی است": "PDF file is empty",
        "خطای داخلی رندر پیش‌نمایش. لطفاً تنظیمات چاپ را بررسی کنید یا دوباره تلاش کنید.": "Internal preview rendering error. Check print settings or try again.",
        "در حال آماده‌سازی پیش‌نمایش…": "Preparing preview…",
        "پیش‌نمایش باز نشد.": "Preview did not open.",
    },
    "hscript_params_form": {
        'پارامتری تعریف نشده. با `# @param name type "برچسب"` در ابتدای اسکریپت پارامتر بسازید.': 'No parameters defined. Add `# @param name type "label"` at the start of the script.',
        "انتخاب…": "Select…",
    },
    "ai_workflow_chat_actions": {
        "[AI] پیش‌نمایش آزمایشی": "[AI] Test preview",
        "مشاهده پیش‌نمایش در ادیتور": "View preview in editor",
        "ادیتور: {p0}": "Editor: {p0}",
        "باز کردن در ادیتور اتوماسیون": "Open in automation editor",
    },
    "ai_skill_marketplace_card": {
        "رسمی": "Official",
        "نصب": "Install",
    },
}

for stem, mapping in MAPS.items():
    (OUT / f"{stem}_en.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", stem, len(mapping))
