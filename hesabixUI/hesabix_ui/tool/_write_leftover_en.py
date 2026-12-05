import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "hscript_schedules_sheet_left.json": {
        "هر چند ساعت": "Every N hours",
        "زمان‌بندی ایجاد شد": "Schedule created",
        "زمان‌بندی به‌روز شد": "Schedule updated",
        "حذف زمان‌بندی": "Delete schedule",
        "اجرای فوری انجام شد": "Ran immediately",
        "هنوز زمان‌بندی‌ای نیست.\nمثلاً هر روز ساعت ۸ صبح PDF بفرستید.": "No schedules yet.\nFor example, send a PDF every day at 8:00.",
        "آخرین اجرا: {p0} · {p1}": "Last run: {p0} · {p1}",
        "cron: {p0} · خروجی {p1} · {p2}": "cron: {p0} · output {p1} · {p2}",
        "{p0} ساعت {p1} · خروجی {p2} · {p3}": "{p0} at {p1} · output {p2} · {p3}",
        "زمان‌بندی {p0}": "Schedule {p0}",
        "زمان‌بندی جدید": "New schedule",
        "ویرایش زمان‌بندی": "Edit schedule",
        "کرون": "Cron",
        "ساعت (HH:MM)": "Time (HH:MM)",
        "فقط اعلان": "Notification only",
        "اعلان داخل برنامه": "In-app notification",
        "ایمیل (در صورت تنظیم SMTP)": "Email (if SMTP is configured)",
    },
    "pnl_period_report_page_left.json": {
        "موردی یافت نشد": "No items found",
        "کد حساب": "Account code",
        "نام حساب": "Account name",
        "هزینه خالص": "Net expense",
        "درآمد خالص": "Net income",
        "فروش و درآمد عملیاتی": "Sales and operating income",
        "جمع فروش": "Total sales",
        "درآمدهای عملیاتی (۶۰۱)": "Operating income (601)",
        "جمع درآمد عملیاتی": "Total operating income",
        "بهای تمام‌شده کالای فروش‌رفته": "Cost of goods sold",
        "جمع بهای تمام‌شده": "Total cost of goods sold",
        "هزینه‌های عملیاتی": "Operating expenses",
        "جمع هزینه عملیاتی": "Total operating expenses",
        "درآمدهای غیرعملیاتی": "Non-operating income",
        "جمع درآمد غیرعملیاتی": "Total non-operating income",
        "هزینه‌های غیرعملیاتی": "Non-operating expenses",
        "جمع هزینه غیرعملیاتی": "Total non-operating expenses",
        "مالیات بر درآمد": "Income tax",
        "معادل پایه": "Base equivalent",
        "خطا در دریافت گزارش": "Error loading report",
    },
    "pnl_cumulative_report_page_left.json": {
        "موردی یافت نشد": "No items found",
        "کد حساب": "Account code",
        "نام حساب": "Account name",
        "هزینه خالص": "Net expense",
        "درآمد خالص": "Net income",
        "از ابتدای سال مالی تا تاریخ انتخابی": "From the start of the fiscal year through the selected date",
        "فروش و درآمد عملیاتی (تجمعی)": "Sales and operating income (cumulative)",
        "جمع فروش": "Total sales",
        "درآمدهای عملیاتی (۶۰۱) — تجمعی": "Operating income (601) — cumulative",
        "جمع درآمد عملیاتی": "Total operating income",
        "بهای تمام‌شده (تجمعی)": "Cost of goods sold (cumulative)",
        "جمع بهای تمام‌شده": "Total cost of goods sold",
        "هزینه‌های عملیاتی (تجمعی)": "Operating expenses (cumulative)",
        "جمع هزینه عملیاتی": "Total operating expenses",
        "درآمدهای غیرعملیاتی (تجمعی)": "Non-operating income (cumulative)",
        "جمع درآمد غیرعملیاتی": "Total non-operating income",
        "هزینه‌های غیرعملیاتی (تجمعی)": "Non-operating expenses (cumulative)",
        "جمع هزینه غیرعملیاتی": "Total non-operating expenses",
        "مالیات بر درآمد (تجمعی)": "Income tax (cumulative)",
        "خطا در دریافت گزارش": "Error loading report",
    },
    "receipts_payments_page_left.json": {
        "ویرایش سند دریافت/پرداخت": "Edit receipt/payment document",
        "ثبت سند دریافت/پرداخت جدید": "Create receipt/payment document",
        "مبلغ ردیف آخر اشخاص پس از تعدیل منفی می‌شود. اختلاف را در چند ردیف تقسیم کنید.": "The last person-row amount would be negative after adjustment. Split the difference across multiple rows.",
        "این دریافت را به فاکتور فروش مرتبط کن": "Link this receipt to a sales invoice",
    },
    "bulk_price_update_dialog_left.json": {
        "مقدار نامعتبر": "Invalid value",
        "مقدار نمیتواند منفی باشد": "Value cannot be negative",
        "مقدار تغییر باید بزرگتر از صفر باشد": "Change amount must be greater than zero",
        "مبلغ/درصد": "Amount/percent",
        "مثلاً 10؛ درصد اعمال می‌شود": "e.g. 10; percent is applied",
        "مثلاً 1,000,000؛ مبلغ اعمال می‌شود": "e.g. 1,000,000; amount is applied",
        "مقدار تغییر ضروری است": "Change amount is required",
        "لطفاً موارد زیر را اصلاح کنید:\n- {p0}": "Please fix the following:\n- {p0}",
        "نوع تغییر": "Change type",
        "جهت تغییر": "Change direction",
        "کالاهای انتخاب‌شده": "Selected products",
    },
    "monthly_sales_report_page_left.json": {
        "جمع خالص": "Net total",
        "تعداد فاکتور": "Invoice count",
        "همه سال‌های مالی": "All fiscal years",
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
