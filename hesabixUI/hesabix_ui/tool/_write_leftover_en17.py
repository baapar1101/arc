import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "hesabix_developers_memorial_dialog_left.json": {
        "یاد و گرامیداشت": "In remembrance",
        "یاد": "Memory",
        "برای آنان که در این پروژه بودند،\n": "For those who were part of this project,\n",
        "مشارکت داشتند،\n": "who contributed,\n",
        "برای تغییر تلاش کردند\n": "who worked for change\n",
        "و اکنون در میان ما نیستند.": "and are no longer with us.",
        "آنچه ساختند، در این مسیر مانده است.": "What they built remains on this path.",
    },
    "public_storage_file_share_page_left.json": {
        "امکان باز کردن لینک وجود ندارد": "The link cannot be opened",
        "اشتراک فایل": "File share",
        "حجم: {p0} بایت": "Size: {p0} bytes",
        "رمز لینک": "Link password",
        "تأیید رمز": "Confirm password",
        "برای پخش ویدئو آن را در مرورگر باز کنید.": "Open the video in a browser to play it.",
        "باز کردن ویدئو": "Open video",
        "برای دانلود یا پیش‌نمایش (مثلاً PDF) فایل را در تب جدید باز کنید.": "Open the file in a new tab to download or preview it (for example PDF).",
        "باز کردن / دانلود": "Open / download",
    },
    "announcements_page_left.json": {
        "خطا در بارگذاری اعلان‌ها": "Error loading announcements",
        "اعلان‌های سیستمی": "System announcements",
        "اعلانی یافت نشد": "No announcements found",
        "همه اعلان‌ها نمایش داده شد": "All announcements have been shown",
        "این اعلان مقصد مشخصی ندارد": "This announcement has no destination",
    },
    "backup_page_left.json": {
        "خطا در ایجاد پشتیبان": "Error creating backup",
        "پکیج ذخیره‌سازی فعال نیست": "Storage package is not active",
        "هیچ پکیج ذخیره‌سازی فعالی برای این کسب‌وکار وجود ندارد. لطفاً ابتدا یک پکیج ذخیره‌سازی فعال کنید.": "This business has no active storage package. Activate one first.",
        "برای ایجاد پشتیبان، لطفاً پلن ذخیره‌سازی خود را ارتقا دهید.": "Upgrade your storage plan to create a backup.",
    },
    "operator_command_palette_left.json": {
        "باز کردن تیکت با شماره…": "Open ticket by number...",
        "بروزرسانی لیست": "Refresh list",
        "علامت حل‌شده": "Mark resolved",
        "نمای: {p0}": "View: {p0}",
        "باز کردن تیکت": "Open ticket",
        "دستور سریع… (Ctrl+K)": "Quick command... (Ctrl+K)",
        "Esc بستن": "Esc close",
    },
    "notification_bell_button_left.json": {
        "مرکز اعلان‌ها": "Notification center",
        "مشاهده همه اعلان‌ها": "View all notifications",
    },
    "ai_chat_connectors_sheet_left.json": {
        "کانکتور HTTP": "HTTP connector",
        "متد": "Method",
        "توضیح برای AI": "Description for AI",
        "کانکتور اضافه شد": "Connector added",
        "کانکتورهای خارجی": "External connectors",
        "دستیار می‌تواند با invoke_business_connector این APIها را صدا بزند.": "The assistant can call these APIs with invoke_business_connector.",
        "کانکتور جدید": "New connector",
        "کانکتوری تعریف نشده است.": "No connector is defined.",
    },
    "storage_share_link_settings_card_left.json": {
        "آدرس لینک‌های عمومی ذخیره شد": "Public link URL saved",
        "آدرس اپ برای لینک‌های عمومی": "App URL for public links",
        "برای اشتراک فایل از فضای ذخیره‌سازی و لینک کارت حساب (شخص) استفاده می‌شود. ": "Used for storage file shares and person account-card links. ",
        "مقدار در تنظیمات سیستم ذخیره می‌شود؛ نیازی به درج /public در انتهای آدرس نیست.": "The value is stored in system settings; do not append /public to the URL.",
        "پسوند /public را ننویسید": "Do not write the /public suffix",
        "صفحهٔ کامل تنظیمات لینک": "Full link settings page",
    },
    "invoice_print_options_bottom_sheet_left.json": {
        "در صورت فعال بودن، کد QR بالای فاکتور درج می‌شود": "When enabled, a QR code is placed at the top of the invoice",
    },
    "invoice_line_attributes_dialog_left.json": {
        "ویژگی‌های کالا: {p0}": "Product attributes: {p0}",
        "ویژگی‌ای برای این کالا تعریف نشده است.": "No attributes are defined for this product.",
        "این کالا ویژگی تعریف‌شده‌ای ندارد": "This product has no defined attributes",
        "برای کالای یونیک ویژگی‌ها از طریق انتخاب سریال/نمونه ثبت می‌شود": "For unique products, attributes are set by selecting a serial/instance",
        "خطا در بارگذاری ویژگی‌ها: {p0}": "Error loading attributes: {p0}",
        "تعریف ویژگی‌ها یافت نشد": "Attribute definitions were not found",
    },
    "data_table_search_dialog_left.json": {
        "فیلتر دسته‌بندی درختی": "Tree category filter",
        "برای استفاده از فیلتر دسته‌بندی، businessId لازم است": "businessId is required to use the category filter",
        "انتخاب دسته‌بندی (کالاهای زیرمجموعه‌ها نیز نمایش داده می‌شوند)": "Select a category (products in subcategories are included)",
        "{p0} دسته‌بندی انتخاب شده": "{p0} categories selected",
        "جستجو در دسته‌بندی‌ها...": "Search categories...",
    },
    "ai_write_approval_banner_left.json": {
        "و {p0} فیلد دیگر…": "and {p0} more fields...",
    },
}

for name, mapping in MAPS.items():
    src = json.loads((OUT / name).read_text(encoding="utf-8"))
    en_path = OUT / name.replace("_left.json", "_en.json")
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa in {"محمد رضایی جم", "مصطفی شادمان", "blocked: definitions empty after filter (permission یا id اشتباه؟)"}:
            continue
        en = mapping.get(fa)
        if not en:
            missing.append(fa)
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
