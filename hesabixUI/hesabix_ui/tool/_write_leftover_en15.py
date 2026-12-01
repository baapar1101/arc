import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "stock_count_report_page_left.json": {
        "گزارش انبار گردانی": "Stock count report",
        "تاریخ انبار گردانی": "Stock count date",
        "تعداد کل": "Total count",
    },
    "bank_accounts_turnover_report_page_left.json": {
        "همه حساب‌ها": "All accounts",
    },
    "ai_skills_marketplace_page_left.json": {
        "قیمت: {p0}": "Price: {p0}",
        "مهارت نصب شد": "Skill installed",
        "مهارتی در کاتالوگ Anthropic نیست": "No skill is in the Anthropic catalog",
        "بعداً دوباره بررسی کنید یا از مارکت‌پلیس جامعه استفاده کنید.": "Check again later or use the community marketplace.",
        "مارکت‌پلیس مهارت‌های AI": "AI skills marketplace",
        "جامعه": "Community",
        "جستجوی مهارت…": "Search skills...",
        "مهارتی یافت نشد": "No skill found",
        "عبارت جستجو را تغییر دهید یا بعداً دوباره امتحان کنید.": "Change the search term or try again later.",
        "مهارت رسمی یافت نشد": "No official skill found",
        "مهارت‌های رسمی حسابیکس به‌زودی اینجا نمایش داده می‌شوند.": "Official Hesabix skills will appear here soon.",
    },
    "operator_ticket_list_item_left.json": {
        "مشترک اولویت‌دار": "Priority subscriber",
        "نقض SLA": "SLA breach",
        "نزدیک SLA": "Near SLA",
        "در SLA": "Within SLA",
    },
    "support_ticket_clipboard_left.json": {
        "{p0} (یادداشت داخلی)": "{p0} (internal note)",
        "اپراتور (یادداشت داخلی)": "Operator (internal note)",
        "[پیوست: {p0}]": "[Attachment: {p0}]",
        "تیکت #{p0} — {p1}": "Ticket #{p0} — {p1}",
        "کاربر: {p0}": "User: {p0}",
        "دسته‌بندی: {p0}": "Category: {p0}",
        "اپراتور: {p0}": "Operator: {p0}",
        "ایجاد: {p0}": "Created: {p0}",
        "[درخواست اولیه]": "[Initial request]",
        "[مکالمه]": "[Conversation]",
    },
    "top_suppliers_report_page_left.json": {
        "جمع خرید": "Total purchases",
        "نام تامین‌کننده": "Supplier name",
        "آخرین تاریخ خرید": "Last purchase date",
        "تعداد برتر": "Top count",
        "مثلاً 10": "e.g. 10",
    },
    "top_customers_report_page_left.json": {
        "کد مشتری": "Customer code",
        "تعداد برتر": "Top count",
    },
    "person_balances_by_currency_report_page_left.json": {
        "مانده بومی": "Native balance",
        "فقط اشخاص دارای مانده": "Only people with a balance",
        "مانده بومی هر ارز + معادل ارز پایه": "Native balance per currency plus base-currency equivalent",
        "تعداد اشخاص": "People count",
        "جمع بدهکار (پایه)": "Total debit (base)",
        "جمع بستانکار (پایه)": "Total credit (base)",
        "جمع کل (پایه)": "Grand total (base)",
    },
    "pending_documents_report_page_left.json": {
        "گزارش حواله‌های در انتظار تایید": "Pending transfer report",
        "روز انتظار": "Days waiting",
    },
    "inventory_valuation_report_page_left.json": {
        "قیمت تمام شده (پایه)": "Cost price (base)",
        "ارزش (پایه)": "Value (base)",
        "ارزش‌گذاری موجودی همیشه به معادل ارز پایه کسب‌وکار انجام می‌شود.": "Inventory valuation is always in the business base currency.",
        "مبالغ: ارز پایه کسب‌وکار": "Amounts: business base currency",
    },
    "ai_skills_publisher_revenue_page_left.json": {
        "درآمد مهارت‌های AI": "AI skills revenue",
        "سهم ناشر: {p0}٪": "Publisher share: {p0}%",
        "درآمد شما": "Your revenue",
        "فروش کل": "Total sales",
        "موجودی کیف پول": "Wallet balance",
        "مدیریت کیف پول و برداشت": "Manage wallet and payouts",
        "پرفروش‌ترین مهارت‌ها": "Best-selling skills",
        "هنوز مهارت منتشرشده‌ای ندارید": "You have no published skills yet",
        "مهارت خود را از بخش مهارت‌های AI منتشر کنید.": "Publish your skill from the AI skills section.",
        "{p0} نصب": "{p0} installs",
        "فروش‌های اخیر": "Recent sales",
        "فروشی ثبت نشده است": "No sales recorded",
        "پس از اولین فروش، جزئیات اینجا نمایش داده می‌شود.": "Details appear here after the first sale.",
        "از {p0}": "From {p0}",
    },
    "workflow_timeline_dialog_left.json": {
        "شروع: {p0}": "Start: {p0}",
        "پایان: {p0}": "End: {p0}",
        "فیلتر:": "Filter:",
        "همه سطوح": "All levels",
        "همه نودها": "All nodes",
    },
    "workflow_execution_history_panel_left.json": {
        "هیچ اجرایی یافت نشد": "No runs found",
        "مشاهده Timeline": "View timeline",
        "لاگ‌های اجرا": "Run logs",
    },
    "warehouse_document_details_dialog_left.json": {
        "منشأ: {p0}": "Source: {p0}",
        "دسته: {p0}": "Category: {p0}",
        "انتقال موجودی از «{p0}» به «{p1}».": "Transfer stock from «{p0}» to «{p1}».",
        "خروج کالا": "Goods out",
        "از انبار «{p0}»": "From warehouse «{p0}»",
        "ورود کالا": "Goods in",
        "به انبار «{p0}»": "To warehouse «{p0}»",
        "خلاصهٔ مسیر و طرف": "Route and party summary",
        "فاکتور مرتبط": "Related invoice",
        "کالا / دسته": "Product / category",
        "یونیک / سریال": "Unique / serial",
    },
    "report_template_media_settings_left.json": {
        "کاغذ صفحه‌ای": "Paged paper",
        "اندازه سفارشی": "Custom size",
        "عرض (mm)": "Width (mm)",
        "ارتفاع (mm)": "Height (mm)",
        "حاشیه چاپ (میلی‌متر)": "Print margin (mm)",
        "ارتفاع رول با محتوای فاکتور افزایش می‌یابد؛ PDFهای بسیار بلند در چند برش تولید می‌شوند.": "Roll height grows with invoice content; very long PDFs are split into several slices.",
    },
    "ping_pong_dialog_left.json": {
        "قهرمان": "Champion",
        "خطا در بارگذاری بهترین امتیاز: {p0}": "Error loading high score: {p0}",
        "امتیاز شما با موفقیت ذخیره شد!": "Your score was saved!",
        "خطا در ذخیره امتیاز: {p0}": "Error saving score: {p0}",
        "نفرات برتر": "Leaderboard",
        "بهترین": "Best",
        "حرکت": "Move",
        "هنوز رکوردی ثبت نشده": "No records yet",
    },
    "seller_picker_widget_left.json": {
        "جست‌وجو و انتخاب فروشنده یا بازاریاب": "Search and select a seller or marketer",
        "خطا در دریافت لیست فروشندگان: {p0}": "Error loading sellers: {p0}",
        "انتخاب فروشنده/بازاریاب": "Select seller/marketer",
        "جست‌وجو در فروشندگان و بازاریاب‌ها...": "Search sellers and marketers...",
        "فروشنده یا بازاریابی یافت نشد": "No seller or marketer found",
        "کارمزد فروش: {p0}%": "Sales commission: {p0}%",
    },
    "inter_warehouse_transfers_report_page_left.json": {
        "انبار مبدا": "Source warehouse",
    },
    "crm_calendar_dashboard_widget_left.json": {
        "رویدادی نیست.": "No events.",
        "یادداشت تقویم": "Calendar note",
        "{p0} — ماه کامل": "{p0} — full month",
        "دسترسی به CRM برای مشاهدهٔ این ویجت لازم است.": "CRM access is required to view this widget.",
        "نمای فشرده · تقویم شمسی": "Compact view · Jalali calendar",
        "نمای فشرده · تقویم میلادی": "Compact view · Gregorian calendar",
        "تقویم شمسی": "Jalali calendar",
        "تقویم میلادی": "Gregorian calendar",
        "مشاهدهٔ ماه کامل": "View full month",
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
            missing.append(fa[:80])
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
