import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "fx_revaluation_report_page_left.json": {
        "سود تسعیر": "FX gain",
        "زیان تسعیر": "FX loss",
        "خالص تسعیر": "Net FX",
        "جمع سود تسعیر: {p0}": "Total FX gain: {p0}",
        "جمع زیان تسعیر: {p0}": "Total FX loss: {p0}",
        "خالص تسعیر: {p0}": "Net FX: {p0}",
        "پیش‌نمایش تسعیر": "FX preview",
        "اطلاعات پیش‌نمایش برای دوره انتخاب‌شده آماده است.": "Preview data for the selected period is ready.",
        "پیش‌نمایش محاسبات تسعیر": "FX calculation preview",
    },
    "product_instance_form_dialog_left.json": {
        "لطفاً شماره سریال را وارد کنید": "Please enter the serial number",
        "لطفاً {p0} را وارد کنید": "Please enter {p0}",
        "لطفاً {p0} را انتخاب کنید": "Please select {p0}",
        "ثبت اطلاعات کالای یونیک": "Register unique product data",
        "شماره سریال *": "Serial number *",
        "مثال: SN-123456": "Example: SN-123456",
        "مثال: BC-789012": "Example: BC-789012",
    },
    "bom_editor_dialog_left.json": {
        "حداقل مقدار: {p0}": "Minimum quantity: {p0}",
        "حداکثر مقدار: {p0}": "Maximum quantity: {p0}",
        "خطا در دریافت اطلاعات محصول: {p0}": "Error loading product data: {p0}",
    },
    "check_combobox_widget_left.json": {
        "برای افزودن چک جدید، AuthStore و CalendarController مورد نیاز است": "AuthStore and CalendarController are required to add a new cheque",
        "خطا در دریافت لیست چک‌ها: {p0}": "Error loading cheques: {p0}",
        "افزودن چک جدید": "Add cheque",
        "چکی با این مشخصات یافت نشد": "No cheque matched these details",
        "چکی ثبت نشده است": "No cheques are recorded",
        "صیاد: {p0}": "Sayad: {p0}",
        "سپرده شده": "Deposited",
        "وصول شده": "Collected",
    },
    "warehouse_documents_summary_report_page_left.json": {
        "مقدار کل": "Total quantity",
    },
    "sales_by_product_report_page_left.json": {
        "تعداد فروش": "Sales quantity",
        "مبلغ کل فروش": "Total sales amount",
        "میانگین قیمت": "Average price",
        "آخرین تاریخ فروش": "Last sale date",
        "جمع تعداد فروش": "Total sales quantity",
        "جمع مبلغ کل فروش": "Total sales amount sum",
        "نمایش کالاهای با فروش صفر": "Show products with zero sales",
    },
    "business_info_settings_page_left.json": {
        "کد دوحرفی معتبر کشور را وارد کنید": "Enter a valid two-letter country code",
        "لطفاً ارز پیش‌فرض را انتخاب کنید": "Please select the default currency",
        "تنظیمات اعتبار مشتریان": "Customer credit settings",
        "تنظیمات محاسبه سود فاکتور": "Invoice profit calculation settings",
        "به‌روزرسانی قیمت کالا از فاکتور": "Update product price from invoice",
        "واحدهای مشخصات فیزیکی کالا": "Product physical specification units",
        "واحد ابعاد کالا": "Product dimension unit",
        "واحد وزن کالا": "Product weight unit",
        "لطفاً درصد را وارد کنید": "Please enter the percentage",
        "درصد باید بین 0 تا 100 باشد": "Percentage must be between 0 and 100",
    },
    "product_suppliers_section_left.json": {
        "منابع تأمین این کالا با اطلاعات تماس و پیام‌رسان‌ها": "Supply sources for this product with contact and messenger details",
        "افزودن تأمین‌کننده": "Add supplier",
        "هنوز تأمین‌کننده‌ای ثبت نشده. با دکمهٔ بالا می‌توانید منبع تأمین اضافه کنید.": "No suppliers yet. Use the button above to add a source.",
        "انتخاب از اشخاص (اختیاری)": "Select from people (optional)",
        "جست‌وجوی تأمین‌کنندهٔ ثبت‌شده": "Search a registered supplier",
        "نام / شرکت *": "Name / company *",
        "در صورت انتخاب شخص، به‌صورت خودکار پر می‌شود": "Filled automatically when a person is selected",
        "شرایط سفارش، آدرس انبار، یادداشت و …": "Order terms, warehouse address, notes, and more",
    },
    "production_settings_dialog_left.json": {
        "لطفاً کد حساب را وارد کنید": "Please enter the account code",
        "کد حساب باید حداقل 3 کاراکتر باشد": "Account code must be at least 3 characters",
        "تنظیمات حساب‌های تولید": "Production account settings",
        "کد حساب موجودی کالا (مصرف مواد)": "Inventory account code (material consumption)",
        "کد حساب برای مصرف مواد اولیه در تولید": "Account code for raw material consumption in production",
        "کد حساب کالای در جریان ساخت/محصول تولیدی": "WIP / finished goods account code",
        "کد حساب برای محصول در حال تولید": "Account code for work in progress",
        "کد حساب هزینه عملیات/سربار تولید": "Production operations/overhead account code",
        "برای ثبت هزینه عملیات تولید: بدهکار WIP / بستانکار این حساب": "To record production operations cost: debit WIP / credit this account",
    },
    "person_combobox_widget_left.json": {
        "افزودن شخص جدید": "Add person",
        "انتخاب پیشرفته": "Advanced selection",
        "شخصی یافت نشد": "No person found",
        "خطا در جست‌وجو: {p0}": "Search error: {p0}",
        "شخصی با این مشخصات یافت نشد": "No person matched these details",
        "هیچ شخصی ثبت نشده است": "No people are recorded",
        "فیلتر: {p0}": "Filter: {p0}",
        "تلفن: {p0}": "Phone: {p0}",
        "ایمیل: {p0}": "Email: {p0}",
    },
    "invoice_tags_field_left.json": {
        "نام برچسب": "Tag name",
        "ویرایش برچسب": "Edit tag",
        "حذف برچسب": "Delete tag",
        "برچسب «{p0}» حذف شود؟": "Delete tag «{p0}»?",
        "ویرایش نام": "Edit name",
        "نگه دارید برای ویرایش یا حذف": "Hold to edit or delete",
    },
    "account_tree_combobox_widget_left.json": {
        "انتخاب حساب (درختی)": "Select account (tree)",
        "نام یا کد حساب...": "Account name or code...",
        "حساب‌های انتهایی و حساب جاری اشخاص/شرکا قابل انتخاب هستند": "Leaf accounts and person/partner current accounts can be selected",
        "فقط حساب‌های انتهایی قابل انتخاب هستند": "Only leaf accounts can be selected",
    },
    "category_picker_field_left.json": {
        "{p0} با موفقیت انجام شد": "{p0} completed successfully",
        "خطا در به‌روزرسانی لیست: {p0}": "Error updating the list: {p0}",
        "افزودن زیردسته": "Add subcategory",
    },
    "ai_skill_publish_dialog_left.json": {
        "مهارت برای بررسی ارسال شد": "Skill submitted for review",
        "انتشار در مارکت‌پلیس": "Publish to marketplace",
        "عنوان نمایشی": "Display title",
        "توضیح کوتاه": "Short description",
        "برچسب‌ها (با کاما)": "Tags (comma-separated)",
        "تغییرات نسخه": "Release notes",
        "قیمت نامعتبر": "Invalid price",
        "سهم شما: {p0} {p1} ({p2}٪)": "Your share: {p0} {p1} ({p2}%)",
    },
    "stock_report_page_left.json": {
        "فیلتر انبار (اختیاری)": "Warehouse filter (optional)",
        "فیلتر محصول (اختیاری)": "Product filter (optional)",
    },
    "workflow_visual_editor_page_left.json": {
        "خطا در به‌روزرسانی وضعیت افزونهٔ باسلام: {p0}": "Error updating Basalam plugin status: {p0}",
        "خطا در پردازش trigger: {p0}": "Error processing trigger: {p0}",
        "خطا در پردازش action: {p0}": "Error processing action: {p0}",
        "خطا در decode کردن workflow_data: {p0}": "Error decoding workflow_data: {p0}",
        "خطا در بارگذاری داده‌های workflow: {p0}": "Error loading workflow data: {p0}",
        "این پیش‌نمایش AI است؛ پس از تأیید در چت، اتوماسیون واقعی در لیست ظاهر می‌شود.": "This is an AI preview; after you confirm in chat, the real automation appears in the list.",
        "خطا در افزودن نود: {p0}": "Error adding node: {p0}",
        "خطا در اجرای آزمایشی workflow: {p0}": "Error running workflow test: {p0}",
        "خطا در ذخیره‌سازی workflow: {p0}": "Error saving workflow: {p0}",
        "{p0} نود کپی شد": "{p0} nodes copied",
        "{p0} نود برش خورد": "{p0} nodes cut",
        "نودها چسبانده شدند": "Nodes pasted",
        "خطا در ذخیره template: {p0}": "Error saving template: {p0}",
        "خطا در بارگذاری template: {p0}": "Error loading template: {p0}",
    },
}

for name, mapping in MAPS.items():
    src = json.loads((OUT / name).read_text(encoding="utf-8"))
    en_path = OUT / name.replace("_left.json", "_en.json")
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa == "[،,]":
            continue
        en = mapping.get(fa)
        if not en:
            missing.append(fa)
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
