import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "user_signature_page_left.json": {
        "امضا با موفقیت ذخیره شد": "Signature saved",
        "خطا در آپلود امضا": "Error uploading signature",
        "خطا در آپلود امضا: {p0}": "Error uploading signature: {p0}",
        "امضای شخصی شما": "Your personal signature",
        "در این بخش می‌توانید تصویر امضای خود را بارگذاری کنید تا در فاکتورها و اسناد استفاده شود.": "Upload your signature image to use it on invoices and documents.",
        "هیچ امضایی ثبت نشده است": "No signature is recorded",
        "انتخاب و آپلود امضا": "Select and upload signature",
    },
    "api_keys_page_left.json": {
        'آیا مطمئن هستید که می‌خواهید کلید "{p0}" را حذف کنید؟': "Delete API key {p0}?",
        "جدا شده با کاما": "Comma-separated",
    },
    "user_notifications_page_left.json": {
        "{p0} دقیقه و {p1} ثانیه باقیمانده": "{p0} minutes and {p1} seconds remaining",
        "{p0} ثانیه باقیمانده": "{p0} seconds remaining",
        "برای فعال کردن نوتیفیکیشن ایمیل، ابتدا باید ایمیل خود را تایید کنید": "Verify your email before enabling email notifications",
        "برای فعال کردن نوتیفیکیشن پیامک، ابتدا باید شماره موبایل خود را تایید کنید": "Verify your mobile number before enabling SMS notifications",
    },
    "password_strength_meter_left.json": {
        "ضعیف": "Weak",
        "خوب": "Good",
        "قوی": "Strong",
    },
    "support_ticket_detail_page_left.json": {
        "تیکت #{p0}": "Ticket #{p0}",
        "بازگشت به صندوق ورودی": "Back to inbox",
        "بازگشت به پشتیبانی": "Back to support",
    },
    "marketing_page_left.json": {
        "هیچ معرفی‌ای یافت نشد": "No referrals found",
        "در حال بارگذاری معرفی‌ها...": "Loading referrals...",
        "خطا در بارگذاری معرفی‌ها": "Error loading referrals",
    },
    "auth_password_field_left.json": {
        "مخفی کردن رمز": "Hide password",
        "نمایش رمز": "Show password",
    },
    "profile_dashboard_page_left.json": {
        "شناسه: {p0} • وضعیت: {p1}": "Id: {p0} • status: {p1}",
    },
    "otp_input_dialog_left.json": {
        "کد تایید باید ۶ رقم باشد": "The verification code must be 6 digits",
        "کد تایید اشتباه است": "The verification code is incorrect",
        "کد را دریافت نکردید؟": "Did not receive the code?",
        "ارسال مجدد ({p0}s)": "Resend ({p0}s)",
        "ارسال مجدد": "Resend",
    },
    "payment_result_page_left.json": {
        "پرداخت موفق!": "Payment successful!",
        "تراکنش شما با موفقیت انجام شد و کیف پول شما شارژ گردید.": "Your transaction completed and the wallet was topped up.",
        "متأسفانه تراکنش شما با موفقیت انجام نشد.": "Your transaction did not complete.",
        "بازگشت به داشبورد": "Back to dashboard",
    },
    "adjustment_documents_report_page_left.json": {
        "خالص تعدیل": "Net adjustment",
    },
    "hscript_run_page_left.json": {
        "فقط گزارش‌های منتشرشده قابل اجرا در این حالت هستند": "Only published reports can run in this mode",
        "گام‌ها: {p0} · {p1}ms": "Steps: {p0} · {p1}ms",
    },
    "report_template_html_editor_page_left.json": {
        "تبدیل از استودیو": "Convert from studio",
    },
    "price_list_items_page_left.json": {
        "تکی": "Retail",
        "نام پله (مثلاً: تکی/عمده/همکار)": "Tier name (for example: retail/wholesale/partner)",
    },
    "wallet_page_left.json": {
        "خرید اشتراک ذخیره‌سازی": "Buy storage subscription",
        "پرداخت استفاده بیش از حد ذخیره‌سازی": "Pay storage overage",
        "تمدید اشتراک ذخیره‌سازی": "Renew storage subscription",
        "پرداخت ذخیره‌سازی": "Storage payment",
        "خطا در بارگذاری wallet: {p0}": "Error loading wallet: {p0}",
        "خطا در بارگذاری اطلاعات: {p0}": "Error loading data: {p0}",
    },
    "installment_plans_page_left.json": {
        "طرح اقساط با موفقیت حذف شد": "Installment plan deleted",
        "طرح اقساط با موفقیت ذخیره شد": "Installment plan saved",
    },
    "fx_revaluation_settings_page_left.json": {
        "واحد نمایش نرخ (فقط UI)": "Rate display unit (UI only)",
        "نرخ ذخیره‌شده همیشه نسبت به ارز پایه است؛ این فقط برچسب نمایش را تغییر می‌دهد": "The stored rate is always against the base currency; this only changes the display label",
        "همان ارز پایه کسب‌وکار": "Same as the business base currency",
        "نمایش به‌صورت ریال": "Show as rial",
        "نمایش به‌صورت تومان": "Show as toman",
    },
    "debtors_report_page_left.json": {
        "تاریخ آخرین تراکنش": "Last transaction date",
        "{p0} (پایه)": "{p0} (base)",
        "حداقل بدهی": "Minimum debit",
    },
    "creditors_report_page_left.json": {
        "تاریخ آخرین تراکنش": "Last transaction date",
        "{p0} (پایه)": "{p0} (base)",
        "حداقل بستانکاری": "Minimum credit",
    },
    "expiry_stock_report_page_left.json": {
        "مقدار اصلی": "Primary quantity",
        "مقدار فرعی": "Secondary quantity",
    },
    "tax_settings_page_left.json": {
        "۱۳۷۰/۰۱/۰۱": "1370/01/01",
        "خطا در تست اتصال: {p0}": "Connection test error: {p0}",
        "{p0} مورد نیازمند اصلاح": "{p0} items need correction",
    },
    "project_selector_widget_left.json": {
        "ایجاد پروژه جدید": "Create project",
        "خطا در بارگذاری پروژه‌ها": "Error loading projects",
        "بدون پروژه": "No project",
    },
    "ai_chat_toolbar_left.json": {
        "مهارت‌ها": "Skills",
        "تمرکز": "Focus",
    },
    "product_form_controller_fa.json": {
        "تعداد اولیه باید بزرگتر از صفر باشد": "Opening quantity must be greater than zero",
        "بهای تمام‌شده نمی‌تواند منفی باشد": "Cost cannot be negative",
        "برای ثبت تعداد اولیه، انتخاب انبار الزامی است": "A warehouse is required to record opening quantity",
        "کد کالا/خدمت تکراری است. لطفاً کد دیگری انتخاب کنید.": "This product/service code is already used. Choose another code.",
        "برای حذف تعداد اولیه، انبار پیش‌فرض کالا یا انبار ثبت‌شده در تراز افتتاحیه لازم است": "To remove opening quantity, the product default warehouse or the warehouse stored on the opening balance is required",
        " (کپی)": " (copy)",
        "کالای مبدأ یافت نشد یا حذف شده است": "The source product was not found or has been deleted",
        "خطا در بارگذاری اطلاعات مرجع: {p0}": "Error loading reference data: {p0}",
        "بارگذاری اطلاعات تماس کسب‌وکار ناموفق بود. قبل از انتشار در شبکهٔ تأمین، تنظیمات کسب‌وکار را بررسی کنید.": "Business contact data could not be loaded. Check business settings before publishing to the supply network.",
    },
}

SKIP_FILES = {"business_shell_left.json", "ai_usage_page_left.json", "hscript_studio_page_left.json"}

for name, mapping in MAPS.items():
    src_path = OUT / name
    if not src_path.exists():
        print("missing source", name)
        continue
    src = json.loads(src_path.read_text(encoding="utf-8"))
    stem = name.replace("_left.json", "").replace("_fa.json", "")
    en_path = OUT / f"{stem}_en.json"
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa == "کالا":
            continue
        en = mapping.get(fa)
        if not en:
            missing.append(fa[:80])
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
