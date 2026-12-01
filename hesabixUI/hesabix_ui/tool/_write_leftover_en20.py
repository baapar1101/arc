import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "ai_skill_purchase_confirm_dialog_left.json": {
        "تأیید خرید مهارت": "Confirm skill purchase",
        "موجودی کافی نیست. کمبود: {p0} {p1}": "Insufficient balance. Shortfall: {p0} {p1}",
        "مبلغ از کیف پول کسر می‌شود.": "The amount will be deducted from the wallet.",
        "خرید و نصب": "Buy and install",
    },
    "product_form_dialog_left.json": {
        "product و cloneSourceProductId هم‌زمان معتبر نیستند": "product and cloneSourceProductId cannot both be set",
        "شبکهٔ تأمین": "Supply network",
        "کالا/خدمت با موفقیت ویرایش شد": "Product/service updated",
        "کالا/خدمت با موفقیت ایجاد شد": "Product/service created",
    },
    "warehouse_combobox_widget_left.json": {
        "بدون انبار": "No warehouse",
        "بارگذاری انبار ناموفق بود؛ تلاش مجدد": "Warehouse load failed; retry",
    },
    "customer_picker_widget_left.json": {
        "خویشتنفروش": "Self-seller",
        "مشتری‌ای با این مشخصات یافت نشد": "No customer matched these details",
        "مشتری انتخاب شده: {p0}": "Selected customer: {p0}",
    },
    "hscript_outline_panel_left.json": {
        "نمودار · {p0}": "Chart · {p0}",
        "جدول · {p0}": "Table · {p0}",
        "عنوان · {p0}": "Title · {p0}",
        "کارت · {p0}": "Card · {p0}",
        "بخش · {p0}": "Section · {p0}",
        "شکست ردیف": "Row break",
        "صفحه جدید": "New page",
        "پس از اجرا، ساختار گزارش اینجا دیده می‌شود.": "After a run, the report structure appears here.",
    },
    "crm_follow_up_field_left.json": {
        "یادآور پیگیری": "Follow-up reminder",
        "تعیین نشده": "Not set",
        "امروز ۱۰:۰۰": "Today 10:00",
        "فردا ۱۰:۰۰": "Tomorrow 10:00",
        "+۳ روز": "+3 days",
    },
    "ticket_event_timeline_left.json": {
        "تغییر اولویت": "Priority change",
        "تخصیص اپراتور": "Operator assignment",
        "بسته شد": "Closed",
        "بازگشایی شد": "Reopened",
        "تاریخچه رویدادها ({p0})": "Event history ({p0})",
    },
    "commission_amount_field_left.json": {
        "لطفا مبلغ معتبر وارد کنید": "Please enter a valid amount",
    },
    "hscript_recipes_sheet_left.json": {
        "دستورپخت‌های آماده": "Ready-made recipes",
        "یک الگو را انتخاب کنید تا در ادیتور قرار بگیرد.": "Select a template to insert it into the editor.",
        "جستجو…": "Search...",
    },
    "crm_global_search_dialog_left.json": {
        "جست‌وجوی CRM": "CRM search",
        "نام، موبایل، کد یا عنوان": "Name, mobile, code, or title",
        "فرصت‌ها": "Deals",
    },
    "workflow_node_context_menu_left.json": {
        "ویرایش یادداشت": "Edit note",
        "افزودن یادداشت": "Add note",
    },
    "hscript_spec_renderer_left.json": {
        "برای پیش‌نمایش، اسکریپت را اجرا کنید.": "Run the script to preview.",
        "خطای ناشناخته": "Unknown error",
        "خط {p0}{p1}": "Line {p0}{p1}",
        "داده‌ای برای نمایش وجود ندارد.": "There is no data to display.",
        "ستون‌های جدول مشخص نشده است.": "Table columns are not specified.",
        "ردیفی یافت نشد.": "No rows found.",
        "نمایش ۲۰۰ ردیف از {p0}": "Showing 200 of {p0} rows",
    },
}

for name, mapping in MAPS.items():
    src = json.loads((OUT / name).read_text(encoding="utf-8"))
    en_path = OUT / name.replace("_left.json", "_en.json")
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa == "بالانس":
            continue
        en = mapping.get(fa)
        if not en:
            missing.append(fa)
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
