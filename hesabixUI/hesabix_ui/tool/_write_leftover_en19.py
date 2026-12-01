import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "petty_cash_combobox_widget_left.json": {
        "خطا در دریافت لیست تنخواه‌گردان‌ها: {p0}": "Error loading petty-cash funds: {p0}",
        "افزودن تنخواه گردان جدید": "Add petty cash",
        "تنخواه‌گردانی با این مشخصات یافت نشد": "No petty-cash fund matched these details",
        "تنخواه‌گردانی ثبت نشده است": "No petty-cash funds are recorded",
    },
    "invoice_number_field_left.json": {
        "شماره فاکتور را وارد کنید": "Enter the invoice number",
        "شماره فاکتور به صورت خودکار تولید خواهد شد": "The invoice number will be generated automatically",
        "شماره فاکتور بر اساس الگوی تعریف شده تولید می‌شود": "The invoice number is generated from the defined pattern",
        "شماره فاکتور را به صورت دستی وارد کنید (فقط حروف انگلیسی، اعداد، خط تیره و زیرخط مجاز است)": "Enter the invoice number manually (English letters, digits, hyphen, and underscore only)",
    },
    "cash_register_combobox_widget_left.json": {
        "خطا در دریافت لیست صندوق‌ها: {p0}": "Error loading cash registers: {p0}",
        "افزودن صندوق جدید": "Add cash register",
        "صندوقی با این مشخصات یافت نشد": "No cash register matched these details",
        "صندوقی ثبت نشده است": "No cash registers are recorded",
    },
    "bank_account_combobox_widget_left.json": {
        "خطا در دریافت لیست بانک‌ها: {p0}": "Error loading banks: {p0}",
        "افزودن حساب بانکی جدید": "Add bank account",
        "بانکی با این مشخصات یافت نشد": "No bank matched these details",
        "بانکی ثبت نشده است": "No banks are recorded",
    },
    "currency_picker_widget_left.json": {
        "خطا در بارگذاری ارزها": "Error loading currencies",
        "هیچ ارزی یافت نشد": "No currencies found",
    },
    "balance_sheet_report_shared_left.json": {
        "صورت وضعیت مالی (ترازنامه)": "Statement of financial position",
        "بدهی‌ها": "Liabilities",
        "حقوق صاحبان سهام": "Equity",
        "سود دوره جاری": "Current-period profit",
    },
    "ticket_meta_sidebar_left.json": {
        "بدون پلن پشتیبانی فعال": "No active support plan",
        "تیکت‌های قبلی": "Previous tickets",
        "پلن پشتیبانی": "Support plan",
        "دوره: {p0} ماهه": "Period: {p0} months",
    },
    "ticket_composer_left.json": {
        "پاسخ عمومی": "Public reply",
        "فقط اپراتورها می‌بینند — مشتری این پیام را دریافت نمی‌کند.": "Only operators can see this; the customer does not receive it.",
        "همه قالب‌ها": "All templates",
        "پیشنهاد هوش مصنوعی": "AI suggestion",
        "یادداشت داخلی…": "Internal note...",
    },
    "catalog_html_editor_left.json": {
        "درج لینک": "Insert link",
        "پیش‌نمایشی برای نمایش وجود ندارد.": "There is nothing to preview.",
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
