import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "quick_sales_default_shortcuts_dialog_left.json": {
        "در بخش {p0} یک میانبر برای چند دکمه انتخاب شده است.": "Section {p0} has the same shortcut assigned to several buttons.",
        "میانبرهای پیش‌فرض کسب‌وکار": "Business default shortcuts",
        "هنوز دکمه مشترکی تعریف نشده است. ابتدا در فروش سریع یک دکمه با گزینه «نمایش برای همه کاربران» بسازید.": "No shared button is defined yet. First create a quick-sales button with Show for all users.",
        "این میانبرها برای همه کاربران پیش‌فرض هستند. تنظیم شخصی هر کاربر اولویت دارد.": "These shortcuts are the default for all users. Each users personal setting takes priority.",
        "در وب از ترکیب Ctrl یا Alt با یک حرف یا عدد استفاده کنید؛ میانبرهای مرورگر پذیرفته نمی‌شوند.": "On the web use Ctrl or Alt with a letter or number; browser shortcuts are not accepted.",
        "در ویندوز کلیدهای F1 تا F12 و ترکیب‌هایی مانند Alt+R قابل استفاده‌اند.": "On Windows you can use F1 to F12 and combinations such as Alt+R.",
        "ذخیره همه": "Save all",
        "میانبر": "Shortcut",
        "کلید میانبر {p0}": "Shortcut key {p0}",
    },
    "product_basic_info_section_left.json": {
        "۱ واحد اصلی = ضریب × واحد فرعی؛ مثال: ۱ کارتن = ۲۰ عدد، ضریب ۲۰": "1 main unit = factor x subunit; example: 1 carton = 20 items, factor 20",
        "ویژگی {p0}": "Attribute {p0}",
        "واحدهای کالا دریافت نشد. برای ورود اندازه‌ها فرم را دوباره باز کنید.": "Product units were not loaded. Reopen the form to enter measurements.",
        "نمایش تقریبی": "Approximate display",
        "کد کالا توسط سیستم به‌صورت یکتا تولید می‌شود": "The product code is generated uniquely by the system",
        "{p0} (اختیاری)": "{p0} (optional)",
        "کد پس از ثبت به‌صورت خودکار تولید می‌شود": "The code is generated automatically after save",
    },
    "bom_explosion_widget_left.json": {
        "خطا در بارگذاری فرمول سفارش: {p0}": "Error loading order formula: {p0}",
        "انفجار فرمول تولید": "Explode production formula",
        "برای افزودن مواد اولیه و محصولات نهایی به فاکتور، فرمول تولید را منفجر کنید": "Explode the production formula to add materials and finished goods to the invoice",
        "برای این کالا فرمول تولیدی تعریف نشده است": "No production formula is defined for this product",
        "فرمول را انتخاب کنید": "Select a formula",
        "محصول سفارش": "Order product",
        "فرمول سفارش {p0} · مقدار مبنای باقی‌مانده: {p1}": "Order formula {p0} · remaining base qty: {p1}",
        "مقدار تولید": "Production quantity",
        "مثال: 100": "Example: 100",
        "در حال انفجار...": "Exploding...",
        "انفجار و افزودن به فاکتور": "Explode and add to invoice",
        "خطا در بارگذاری فرمول‌ها: {p0}": "Error loading formulas: {p0}",
        "فرمول با موفقیت منفجر شد و {p0} ردیف به فاکتور اضافه شد": "Formula exploded and {p0} rows were added to the invoice",
        "خطا در انفجار فرمول: {p0}": "Error exploding formula: {p0}",
    },
    "crm_deal_quick_create_dialog_left.json": {
        "فرصت فروش ایجاد شد": "Deal created",
        "مشتری، عنوان و مرحله را مشخص کنید.": "Specify the customer, title, and stage.",
        "مشتری و عنوان": "Customer and title",
        "مشتری *": "Customer *",
    },
    "attached_files_widget_left.json": {
        "خطا در بارگذاری فایل‌ها: {p0}": "Error loading files: {p0}",
        "خطا در حذف فایل: {p0}": "Error deleting file: {p0}",
        'آیا از حذف فایل "{p0}" اطمینان دارید؟': "Delete file {p0}?",
        "این فایل در هیچ بخش دیگری استفاده نشده است.": "This file is not used in any other section.",
        "با حذف فایل، لینک‌های مرتبط نیز پاک می‌شوند.": "Deleting the file also removes related links.",
        "هیچ فایلی الصاق نشده است": "No files are attached",
    },
    "public_warranty_activation_page_left.json": {
        "خطا در بارگذاری اطلاعات کسب و کار": "Error loading business information",
        "خطا در فعال‌سازی گارانتی: {p0}": "Error activating warranty: {p0}",
        "کد گارانتی شما: {p0}": "Your warranty code: {p0}",
        "کد رهگیری: {p0}": "Tracking code: {p0}",
        "می‌توانید با استفاده از این کد، وضعیت گارانتی خود را رهگیری کنید": "You can use this code to track your warranty status",
        "فعال‌سازی گارانتی دیگر": "Activate another warranty",
        "لطفاً اطلاعات گارانتی خود را وارد کنید": "Please enter your warranty information",
        "کد گارانتی الزامی است": "Warranty code is required",
        "سریال گارانتی الزامی است": "Warranty serial is required",
        "در صورت وجود سریال کالا، وارد کنید": "Enter the product serial if available",
        "نام مشتری الزامی است": "Customer name is required",
        "شماره تماس الزامی است": "Phone number is required",
    },
    "public_warranty_tracking_page_left.json": {
        "خطا در رهگیری گارانتی: {p0}": "Error tracking warranty: {p0}",
        "کد گارانتی یا سریال را وارد کنید": "Enter the warranty code or serial",
        "کد گارانتی یا سریال": "Warranty code or serial",
        "برای رهگیری گارانتی، کد یا سریال را وارد کنید": "Enter the code or serial to track the warranty",
        "اطلاعات گارانتی": "Warranty information",
    },
    "operator_tickets_page_left.json": {
        "لطفاً حداقل یک تیکت انتخاب کنید": "Please select at least one ticket",
        "{p0} تیکت به شما تخصیص داده شد": "{p0} tickets were assigned to you",
        "حل": "Resolve",
        "{p0} تیکت حل‌شده شد": "{p0} tickets were resolved",
        "آیا مطمئن هستید که می‌خواهید این تیکت را حذف کنید؟": "Delete this ticket?",
        "انتخاب چندتایی": "Multi-select",
        "فیلترهای بیشتر": "More filters",
        "{p0} انتخاب‌شده": "{p0} selected",
        "تخصیص به من": "Assign to me",
        "تیکتی انتخاب نشده": "No ticket selected",
        "از لیست یک تیکت را انتخاب کنید": "Select a ticket from the list",
    },
    "zohal_result_widget_left.json": {
        "استعلام موفق": "Inquiry succeeded",
        "استعلام ناموفق": "Inquiry failed",
        "هزینه:": "Cost:",
        "موجودی باقیمانده:": "Remaining balance:",
    },
    "vehicle_inquiry_result_widget_left.json": {
        "هیچ داده‌ای یافت نشد.": "No data was found.",
        "پلاک: {p0}": "Plate: {p0}",
        "مبلغ هشدار": "Alert amount",
        "تعداد صفحات": "Page count",
        "شماره پیگیری اجرایی": "Enforcement tracking number",
        "هیچ تخلفی ثبت نشده است": "No violations are recorded",
        "تخلفات ثبت شده: {p0} مورد": "Recorded violations: {p0}",
        "مبلغ جریمه": "Fine amount",
        "مکان تخلف": "Violation location",
        "شناسه مدرک": "Document id",
        "دارای تصویر": "Has image",
        "قابل رسیدگی": "Can be appealed",
    },
    "company_inquiry_result_widget_left.json": {
        "اطلاعات شرکت یافت نشد.": "Company information was not found.",
        "اطلاعات ثبت شده": "Registered information",
        "تاریخ پایان فعالیت": "Activity end date",
    },
    "identity_inquiry_result_widget_left.json": {
        "کپی شد: {p0}": "Copied: {p0}",
    },
    "card_inquiry_result_widget_left.json": {
        "نام صاحب کارت یافت نشد.": "Cardholder name was not found.",
        "نام صاحب کارت": "Cardholder name",
    },
    "default_result_widget_left.json": {
        "هیچ داده‌ای دریافت نشد.": "No data was received.",
        "هیچ داده‌ای یافت نشد.": "No data was found.",
        "لیست خالی است.": "The list is empty.",
        "آیتم {p0}": "Item {p0}",
    },
    "shahkar_result_widget_left.json": {
        "تطابق تأیید شد": "Match confirmed",
        "تطابق تأیید نشد": "Match not confirmed",
        "شماره موبایل با کد ملی مطابقت دارد": "The mobile number matches the national id",
        "شماره موبایل با کد ملی مطابقت ندارد": "The mobile number does not match the national id",
    },
    "bounced_cheque_result_widget_left.json": {
        "تعداد چک‌های برگشتی": "Bounced cheque count",
        "این فرد دارای {p0} چک برگشتی است": "This person has {p0} bounced cheques",
        "این فرد چک برگشتی ندارد": "This person has no bounced cheques",
    },
    "card_to_iban_result_widget_left.json": {
        "اطلاعات شبا یافت نشد.": "IBAN information was not found.",
        "نام صاحب حساب": "Account holder name",
    },
    "account_to_iban_result_widget_left.json": {
        "شماره شبا یافت نشد.": "IBAN was not found.",
    },
    "iban_inquiry_result_widget_left.json": {
        "اطلاعات حساب یافت نشد.": "Account information was not found.",
        "نام صاحب حساب": "Account holder name",
        "قابل انتقال وجه است": "Funds can be transferred",
        "غیرقابل انتقال وجه": "Funds cannot be transferred",
    },
    "check_sayad_inquiry_result_widget_left.json": {
        "اطلاعات چک یافت نشد.": "Cheque information was not found.",
        "اطلاعات چک صیادی": "Sayad cheque information",
        "سری چک": "Cheque series",
        "وضعیت چک‌های برگشتی: {p0}": "Bounced cheque status: {p0}",
    },
    "postal_code_inquiry_result_widget_left.json": {
        "آدرس یافت نشد.": "Address was not found.",
        "پلاک {p0}": "Plaque {p0}",
        "طبقه {p0}": "Floor {p0}",
        "آدرس کامل": "Full address",
        "آدرس کپی شد": "Address copied",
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
