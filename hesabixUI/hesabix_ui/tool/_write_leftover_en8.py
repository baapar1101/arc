import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "expense_income_details_dialog_left.json": {
        "خطوط طرف‌حساب‌ها ({p0})": "Person lines ({p0})",
        "هیچ خط طرف‌حسابی یافت نشد": "No person lines found",
        "کارمزد: {p0} ریال": "Fee: {p0} Rial",
    },
    "catalog_spec_fields_page_left.json": {
        "بله/خیر": "Yes/No",
        "قالب‌های مشخصات شبکهٔ تأمین": "Supply-network specification templates",
        "افزودن قالب فیلد": "Add field template",
        "قالب فیلد جدید": "New field template",
        "نوع داده": "Data type",
        "گزینه {p0}": "Option {p0}",
        "گزینه": "Option",
        "اجباری هنگام انتشار در شبکهٔ تأمین": "Required when publishing to the supply network",
        "حداقل یک گزینه برای نوع انتخابی لازم است": "At least one option is required for the selected type",
        "قالب «{p0}» حذف شود؟": "Delete template «{p0}»?",
    },
    "fiscal_year_settings_page_left.json": {
        "سال مالی منتهی به": "Fiscal year ending",
        "سال مالی منتهی به {p0}": "Fiscal year ending {p0}",
        "سال مالی دیگر": "Other fiscal year",
        "بازهٔ انتخاب‌شده با سال مالی «{p0}» همپوشانی دارد.": "The selected range overlaps fiscal year «{p0}».",
        "لطفاً تاریخ شروع و پایان را انتخاب کنید": "Please select start and end dates",
        "تاریخ شروع باید قبل از تاریخ پایان باشد": "Start date must be before end date",
        "سال مالی جدید با موفقیت ایجاد شد": "Fiscal year created",
        "سال مالی جاری با موفقیت به‌روزرسانی شد": "Current fiscal year updated",
        "خطا در به‌روزرسانی سال مالی جاری: {p0}": "Error updating the current fiscal year: {p0}",
        "سال مالی جاری برای این کسب‌وکار وجود ندارد. لطفاً اطلاعات سال مالی جدید را وارد کنید تا به عنوان سال مالی جاری ایجاد شود.": "This business has no current fiscal year. Enter the new fiscal year details to create it as the current year.",
        "شما می‌توانید عنوان و تاریخ‌های سال مالی جاری را ویرایش کنید. توجه داشته باشید که تغییر این اطلاعات ممکن است بر روی گزارش‌ها تأثیر بگذارد.": "You can edit the current fiscal year title and dates. Changing this may affect reports.",
        "تاریخ شروع *": "Start date *",
        "تاریخ پایان *": "End date *",
        "عنوان سال مالی *": "Fiscal year title *",
        "لطفاً عنوان سال مالی را وارد کنید": "Please enter the fiscal year title",
        "ایجاد سال مالی": "Create fiscal year",
    },
    "warehouse_docs_page_left.json": {
        "هیچ کالایی برای این فاکتور ثبت نشده است": "This invoice has no products",
        "همه اقلام این فاکتور قبلاً حواله شده‌اند": "All items on this invoice have already been issued",
        "خطا در دریافت فاکتور: {p0}": "Error loading invoice: {p0}",
        "خروج: {p0}": "Out: {p0}",
        "ورود: {p0}": "In: {p0}",
        "آیا از حذف حواله {p0} مطمئن هستید؟": "Delete warehouse note {p0}?",
        "هیچ حواله پیش‌نویسی برای حذف انتخاب نشده است": "No draft warehouse notes were selected to delete",
        "آیا از حذف {p0} حواله پیش‌نویس مطمئن هستید؟": "Delete {p0} draft warehouse notes?",
        "{p0} حواله حذف شد": "{p0} warehouse notes deleted",
        " | {p0} مورد به دلیل وضعیت نامعتبر حذف نشد": " | {p0} items were not deleted because of invalid status",
        " | {p0} خطا": " | {p0} errors",
        "این عملیات فقط برای حواله‌های پیش‌نویس قابل انجام است": "This action is only available for draft warehouse notes",
        "فقط حواله‌های پیش‌نویس قابل حذف هستند": "Only draft warehouse notes can be deleted",
        "مسیر انبار": "Warehouse path",
        "منشأ": "Origin",
        "فاکتور / طرف": "Invoice / party",
    },
    "production_order_form_dialog_left.json": {
        "تاریخ برنامه‌ریزی شروع": "Planned start date",
        "موعد تحویل": "Delivery due date",
        "کالای تولیدی را انتخاب کنید": "Select the finished product",
        "فرمول تأییدشده را انتخاب کنید": "Select an approved formula",
        "انبار مصرف و انبار محصول الزامی است": "Materials warehouse and finished-goods warehouse are required",
        "مقدار تولید باید بزرگ‌تر از صفر باشد": "Production quantity must be greater than zero",
        "موعد نمی‌تواند قبل از تاریخ شروع باشد": "Due date cannot be before the start date",
        "ویرایش سفارش تولید": "Edit production order",
        "سفارش تولید جدید": "New production order",
        "کالای تولیدی": "Finished product",
        "فرمول تأییدشده": "Approved formula",
        "فرمول الزامی است": "Formula is required",
        "فرمول تولید": "Production formula",
        "مقدار برنامه‌ریزی‌شده": "Planned quantity",
        "انبار مصرف مواد": "Materials warehouse",
        "انبار دریافت محصول": "Finished-goods warehouse",
        "اولویت (۱ بالاترین)": "Priority (1 is highest)",
        "با ایجاد سفارش، مواد و خروجی‌ها از BOM تأییدشده به‌صورت چندسطحی snapshot می‌شوند.": "Creating the order snapshots materials and outputs from the approved multi-level BOM.",
    },
    "product_attributes_page_left.json": {
        "بله/خیر": "Yes/No",
        "مقادیر نوع": "Type values",
        "نوع داده": "Data type",
        "گزینه‌ها:": "Options:",
        "گزینه {p0}": "Option {p0}",
        "افزودن گزینه": "Add option",
        "لطفاً عنوان را وارد کنید": "Please enter a title",
        "برای نوع انتخابی باید حداقل یک گزینه وارد کنید": "Enter at least one option for the selected type",
        "ویژگی با موفقیت اضافه شد": "Attribute added",
        "ویژگی با موفقیت ویرایش شد": "Attribute updated",
        "خطا در ذخیره ویژگی": "Error saving attribute",
        "خطا در ذخیره ویژگی: {p0}": "Error saving attribute: {p0}",
        "ویژگی با موفقیت حذف شد": "Attribute deleted",
        "خطا در حذف ویژگی": "Error deleting attribute",
        "خطا در حذف ویژگی: {p0}": "Error deleting attribute: {p0}",
    },
    "ticket_detail_view_left.json": {
        "بستن تیکت": "Close ticket",
        "بازگشایی": "Reopen",
        "تیکت بسته شد": "Ticket closed",
        "خطا در بستن تیکت": "Error closing ticket",
        "تیکت بازگشایی شد": "Ticket reopened",
        "خطا در بازگشایی تیکت": "Error reopening ticket",
        "خطا در تغییر اولویت": "Error changing priority",
        "خطا در تخصیص تیکت": "Error assigning ticket",
        "بازگشت به صندوق": "Back to inbox",
        "بازگشایی تیکت": "Reopen ticket",
        "تیکت‌های قبلی کاربر": "Previous tickets from this user",
        "تیکت بسته شد. لطفاً رضایت خود را ثبت کنید.": "Ticket closed. Please submit your satisfaction rating.",
        "ثبت رضایت": "Submit rating",
        "این تیکت بسته شده است. برای ادامه گفتگو آن را بازگشایی کنید.": "This ticket is closed. Reopen it to continue the conversation.",
        "قالب‌های پاسخ": "Reply templates",
        "هیچ قالبی یافت نشد": "No templates found",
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
