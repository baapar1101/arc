import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "user_support_page_header": {
        "مدیریت، پیگیری و ارتباط با تیم پشتیبانی": "Manage, track, and communicate with the support team",
        "{p0} تیکت": "{p0} tickets",
        "{p0} باز": "{p0} open",
    },
    "embedded_pdf_iframe_web": {
        "پاسخ سرور فایل PDF معتبر نیست": "The server response is not a valid PDF file",
    },
    "person_groups_manage_dialog": {
        "حذف گروه «{p0}»؟": "Delete group “{p0}”?",
        "گروه جدید": "New group",
    },
    "hscript_plan_banner": {
        "برای سقف بالاتر، افزونه گزارش‌ساز اسکریپتی را فعال کنید.": "Enable the scripted report builder add-on for a higher limit.",
    },
    "report_currency_filter_dropdown": {
        "{p0} — پایه": "{p0} — base",
    },
    "column_settings_dialog": {
        "پین": "Pin",
        "پین چپ": "Pin left",
        "پین راست": "Pin right",
    },
    "ai_copyable_code_block": {
        "کپی کد": "Copy code",
    },
    "ai_chat_home_view": {
        "امروز چه کمکی از دستم برمی‌آید؟": "How can I help you today?",
        "{p0} هشدار مالی · {p1}": "{p0} finance alerts · {p1}",
    },
    "warehouse_location_dropdown": {
        "— بدون محل —": "— No location —",
    },
    "unique_product_selector_dialog": {
        "لطفاً دقیقاً {p0} کالا انتخاب کنید": "Please select exactly {p0} items",
    },
    "ticket_attachment_picker": {
        "افزودن پیوست": "Add attachment",
    },
    "access_denied_page": {
        "شما دسترسی لازم برای مشاهده این بخش را ندارید": "You do not have permission to view this section",
    },
    "fx_data_quality_banner": {
        "کیفیت داده چندارزی": "Multi-currency data quality",
        "{p0} خط در {p1} سند بدون معادل پایه (*_base)": "{p0} lines in {p1} documents without a base equivalent (*_base)",
    },
    "distribution_setup_wizard_sheet": {
        "منطقه ۱": "Territory 1",
        "مسیر ۱": "Route 1",
    },
    "web_barcode_scan_screen_stub": {
        "اسکن وب فقط در خروجی وب در دسترس است.": "Web scanning is only available in the web build.",
    },
    "ai_chat_thread_view": {
        "حالت خودکار فعال است — تغییرات معمولی بدون تأیید اجرا می‌شوند.": "Autonomous mode is on — ordinary changes run without approval.",
    },
    "ai_chat_onboarding_banner": {
        "با / دستورات سریع · میکروفون · تأیید قبل از ثبت": "Use / for shortcuts · microphone · confirm before saving",
    },
    "ai_chat_model_chip": {
        "انتخاب مدل هوش مصنوعی": "Choose AI model",
    },
    "ai_chat_context_bar": {
        "ظرفیت گفت‌وگو: {p0}٪": "Conversation capacity: {p0}%",
        "تاریخچه خلاصه شد": "History summarized",
    },
    "support_activity_chart": {
        "داده‌ای برای نمایش وجود ندارد": "No data to display",
    },
    "report_template_studio_gallery": {
        "قالبی برای این کاربرد یافت نشد.": "No template was found for this use.",
    },
}

for stem, mapping in MAPS.items():
    (OUT / f"{stem}_en.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", stem, len(mapping))
