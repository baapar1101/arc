import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "document_line_editor_left.json": {
        "حساب نباید خالی باشد": "Account cannot be empty",
        "⚠️ سند متوازن نیست": "Document is not balanced",
        "✓ سند متوازن است": "Document is balanced",
    },
    "accounts_page_left.json": {
        "حساب والد": "Parent account",
        "غیرقابل ویرایش": "Not editable",
        "پیشنهاد کد": "Suggest code",
        "خطا در ایجاد حساب: {p0}": "Error creating account: {p0}",
        "افزودن ریز حساب": "Add sub-account",
        "بدون والد": "No parent",
        "خطا در ویرایش حساب: {p0}": "Error editing account: {p0}",
        "آیا مطمئن هستید؟": "Are you sure?",
        "خطا در حذف حساب: {p0}": "Error deleting account: {p0}",
        "جستجو در کد و نام حساب...": "Search account code and name...",
    },
    "product_form_validator_left.json": {
        "{p0} نمی‌تواند منفی باشد": "{p0} cannot be negative",
        "{p0} باید عدد معتبر باشد": "{p0} must be a valid number",
        "ضریب تبدیل باید بزرگتر از صفر باشد": "Conversion factor must be greater than zero",
        "زمان تحویل نمی‌تواند منفی باشد": "Lead time cannot be negative",
        "زمان تحویل نمی‌تواند بیشتر از ۳۶۵ روز باشد": "Lead time cannot be more than 365 days",
        "نام کالا باید حداقل ۲ کاراکتر باشد": "Product name must be at least 2 characters",
        "کد کالا باید حداقل ۲ کاراکتر باشد": "Product code must be at least 2 characters",
        "{p0} باید عدد صحیح باشد": "{p0} must be an integer",
        "ضریب تبدیل باید عدد معتبر باشد": "Conversion factor must be a valid number",
        "{p0} نمی‌تواند بیشتر از ۱۰۰٪ باشد": "{p0} cannot be more than 100%",
        "زمان تحویل باید عدد صحیح باشد": "Lead time must be an integer",
        "قیمت فروش نمی‌تواند منفی باشد": "Sales price cannot be negative",
        "قیمت خرید نمی‌تواند منفی باشد": "Purchase price cannot be negative",
        "نرخ مالیات فروش نمی‌تواند منفی باشد": "Sales tax rate cannot be negative",
        "نرخ مالیات فروش نمی‌تواند بیشتر از ۱۰۰٪ باشد": "Sales tax rate cannot be more than 100%",
        "نرخ مالیات خرید نمی‌تواند منفی باشد": "Purchase tax rate cannot be negative",
        "نرخ مالیات خرید نمی‌تواند بیشتر از ۱۰۰٪ باشد": "Purchase tax rate cannot be more than 100%",
        "نقطه سفارش مجدد نمی‌تواند منفی باشد": "Reorder point cannot be negative",
        "کمینه مقدار سفارش نمی‌تواند منفی باشد": "Minimum order quantity cannot be negative",
    },
    "project_form_dialog_left.json": {
        "لطفاً کد پروژه را وارد کنید": "Please enter the project code",
        "پروژه با موفقیت ایجاد شد": "Project created",
        "پروژه با موفقیت ویرایش شد": "Project updated",
        "ویرایش پروژه": "Edit project",
        "افزودن پروژه جدید": "Add project",
        "کد پروژه": "Project code",
        "کد پروژه الزامی است": "Project code is required",
        "نام پروژه *": "Project name *",
        "مثال: پروژه توسعه نرم‌افزار": "Example: software development project",
        "نام پروژه الزامی است": "Project name is required",
        "توضیحات تکمیلی درباره پروژه": "Additional project description",
        "وضعیت پروژه": "Project status",
        "جست‌وجو و انتخاب مشتری یا تامین‌کننده (اختیاری)": "Search and select a customer or supplier (optional)",
        "پروژه فعال است": "Project is active",
        "پروژه‌های غیرفعال در لیست‌ها نمایش داده نمی‌شوند": "Inactive projects are hidden from lists",
        "ایجاد پروژه": "Create project",
    },
    "warehouse_document_form_dialog_left.json": {
        "ویژگی‌ها: {p0}": "Attributes: {p0}",
        "مورد نیاز": "Required",
        "از قبل": "Already",
        "باقی مانده": "Remaining",
        "تعداد نمی‌تواند منفی باشد": "Quantity cannot be negative",
        "تعداد باید مثبت باشد": "Quantity must be positive",
        "خط {p0}: انبار مبدا الزامی است (در سطح سند یا ردیف)": "Line {p0}: source warehouse is required (document or row)",
        "خط {p0}: انبار مقصد الزامی است (در سطح سند یا ردیف)": "Line {p0}: destination warehouse is required (document or row)",
        "خط {p0}: انبار مبدا و مقصد نمی‌توانند یکسان باشند": "Line {p0}: source and destination warehouses cannot be the same",
        "خط {p0}: لطفاً انبار را انتخاب کنید": "Line {p0}: please select a warehouse",
        "خط {p0}: انبار الزامی است (در سطح سند یا ردیف)": "Line {p0}: warehouse is required (document or row)",
        "محل مبدا: {p0} ، محل مقصد: {p1}": "Source location: {p0}, destination location: {p1}",
        "محل ({p0}): #{p1}": "Location ({p0}): #{p1}",
        "محل انبار: #{p0}": "Warehouse location: #{p0}",
        "انبار مبدا مشخص نشده": "Source warehouse is not set",
        "انبار مقصد مشخص نشده": "Destination warehouse is not set",
    },
    "business_ai_provider_settings_page_left.json": {
        "حداقل یک مدل لازم است": "At least one model is required",
        "ارائه‌دهنده هوش مصنوعی": "AI provider",
        "برای تنظیم ارائه‌دهنده اختصاصی، ابتدا پلن «ارائه‌دهنده اختصاصی» را از بخش اشتراک AI فعال کنید.": "To configure a dedicated provider, first activate the Dedicated provider plan from AI subscription.",
        "رفتن به اشتراک AI": "Go to AI subscription",
        "پلن فعال: {p0}": "Active plan: {p0}",
        "نوع ارائه‌دهنده": "Provider type",
        "نام نمایشی (اختیاری)": "Display name (optional)",
        "آدرس پایه (اختیاری — برای gateway سازگار با OpenAI)": "Base URL (optional — for an OpenAI-compatible gateway)",
        "خالی = api.openai.com": "Empty = api.openai.com",
        "API Key (خالی = حفظ کلید قبلی)": "API Key (empty = keep previous key)",
        "کلید قبلاً ذخیره شده است": "A key is already saved",
        "افزودن مدل": "Add model",
        "شناسه مدل در API": "Model id in the API",
        "معمولاً همان کد مدل است": "Usually the same as the model code",
        "پشتیبانی از Tools": "Tools support",
        "مدل پیش‌فرض": "Default model",
        "برای استفاده از چت، پس از ذخیره باید تست اتصال موفق باشد.": "After saving, a successful connection test is required before chat can be used.",
        "آماده استفاده — آخرین تست موفق{p0}": "Ready — last test succeeded{p0}",
        "آخرین تست ناموفق{p0}": "Last test failed{p0}",
        "ذخیره شده — هنوز تست اتصال انجام نشده": "Saved — connection has not been tested yet",
        "هنوز پیکربندی نشده است": "Not configured yet",
        "OpenAI / سازگار با OpenAI": "OpenAI / OpenAI-compatible",
    },
}

SKIP_FA = {"[0-9۰-۹.]"}

for name, mapping in MAPS.items():
    src = json.loads((OUT / name).read_text(encoding="utf-8"))
    en_path = OUT / name.replace("_left.json", "_en.json")
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa in SKIP_FA:
            continue
        en = mapping.get(fa)
        if not en:
            missing.append(fa)
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
