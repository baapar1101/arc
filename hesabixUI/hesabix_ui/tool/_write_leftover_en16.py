import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "trial_balance_tree_view_left.json": {
        "مانده ابتدا (بدهکار)": "Opening (debit)",
        "مانده ابتدا (بستانکار)": "Opening (credit)",
        "گردش بدهکار": "Debit turnover",
        "گردش بستانکار": "Credit turnover",
        "مانده پایان (بدهکار)": "Closing (debit)",
        "مانده پایان (بستانکار)": "Closing (credit)",
        "تراز آزمایشی متوازن است": "The trial balance is balanced",
        "تراز آزمایشی نامتوازن": "The trial balance is unbalanced",
        "برای مشاهده دفتر کل روی حساب بزنید": "Tap an account to open the general ledger",
    },
    "quick_sales_stock_shortage_dialog_left.json": {
        "کسری موجودی": "Stock shortage",
        "فروش: {p0}": "Sale: {p0}",
        "موجودی سیستمی کالاهای زیر برای ثبت فاکتور کافی نیست:": "System stock for the products below is not enough to post the invoice:",
        "{p0} — موجودی: {p1}، موردنیاز: {p2}، کسری: {p3}": "{p0} — stock: {p1}, needed: {p2}, shortage: {p3}",
        "گردش‌کار کسری موجودی در تنظیمات فروش سریع فعال نیست.": "The stock-shortage workflow is not enabled in quick-sales settings.",
        "ثبت موجودی منفی برای کالای یونیک/سریالی مجاز نیست؛ سریال و گردش واقعی انبار را بررسی کنید.": "Negative stock is not allowed for unique/serial products; check serials and warehouse movement.",
        "برای ثبت یک‌باره موجودی منفی، مجوز مربوط به موجودی منفی لازم است.": "Posting negative stock requires the negative-stock permission.",
        "اصلاح موجودی به مجوز ایجاد و قطعی‌کردن سند کالای درآمدشده نیاز دارد.": "Stock correction needs permission to create and finalize a goods-received document.",
        "اصلاح موجودی این فروش قبلاً ثبت شده است؛ برای جلوگیری از ثبت سند تکراری، اصلاح دوباره در دسترس نیست.": "Stock correction for this sale is already posted; another correction is blocked to avoid a duplicate document.",
        "پارک فروش": "Park sale",
        "ثبت با موجودی منفی": "Post with negative stock",
    },
    "person_form_dialog_left.json": {
        "تعداد سهام باید عدد صحیح بزرگتر از صفر باشد": "Share count must be an integer greater than zero",
    },
    "web_barcode_scan_screen_web_left.json": {
        "پیش‌نمایش دوربین آماده نشد. کد را دستی وارد کنید.": "Camera preview could not start. Enter the code manually.",
        "دوربین {p0}": "Camera {p0}",
        "اسکن خودکار در این مرورگر در دسترس نیست (BarcodeDetector). می‌توانید کد را دستی وارد کنید یا اسکنر USB متصل به کیبورد استفاده کنید.": "Auto-scan is not available in this browser (BarcodeDetector). Enter the code manually or use a USB keyboard scanner.",
        "دسترسی به دوربین ممکن نشد. HTTPS یا localhost لازم است؛ یا اجازهٔ دوربین را بدهید. جزئیات: {p0}": "Camera access failed. HTTPS or localhost is required, or grant camera permission. Details: {p0}",
        "اسکن بارکد یا QR": "Scan barcode or QR",
        "خاموش کردن فلش": "Turn flash off",
        "روشن کردن فلش (در صورت پشتیبانی دستگاه)": "Turn flash on (if the device supports it)",
        "فلش در این ترکیب مرورگر/دوربین در دسترس نیست": "Flash is not available with this browser/camera",
        "تعویض دوربین": "Switch camera",
        "بارکد یا QR را جلوی دوربین قرار دهید": "Hold the barcode or QR in front of the camera",
        "ورود دستی کد": "Enter code manually",
        "بارکد، QR یا کد کالا": "Barcode, QR, or product code",
    },
    "ai_chat_sidebar_left.json": {
        "پین‌شده": "Pinned",
        "ماه گذشته": "Last month",
        "قدیمی‌تر": "Older",
        "هنوز گفت‌وگویی ندارید": "You have no conversations yet",
        "پین کردن": "Pin",
    },
    "warehouse_performance_report_page_left.json": {
        "تعداد حواله‌ها": "Transfer count",
        "کل ورود": "Total in",
        "کل خروج": "Total out",
    },
    "invoice_share_payment_settings_page_left.json": {
        "برای این کسب‌وکار درگاه پرداخت فعالی وجود ندارد.": "This business has no active payment gateway.",
        "انتخاب درگاه الزامی است.": "Selecting a gateway is required.",
        "این مقادیر هنگام ایجاد لینک اشتراک جدید برای فاکتور فروش قطعی به‌صورت پیش‌فرض اعمال می‌شوند. ": "These values are applied as the default when a new share link is created for a finalized sales invoice. ",
        "پس از بازگشت مشتری از درگاه، در صورت تنظیم آدرس اپ عمومی در سامانه، به همین صفحهٔ عمومی هدایت می‌شود.": "After the customer returns from the gateway, they are sent to this public page if a public app URL is configured.",
        "پیش‌فرض: پرداخت آنلاین فعال": "Default: online payment enabled",
        "برای هر لینک جدید می‌توانید در جزئیات سند تغییر دهید.": "You can change this for each new link in document details.",
        "درگاه پیش‌فرض": "Default gateway",
    },
    "inventory_turnover_report_page_left.json": {
        "موجودی متوسط": "Average stock",
        "کل خروج": "Total out",
        "نرخ گردش": "Turnover rate",
    },
    "critical_stock_report_page_left.json": {
        "حداقل موجودی": "Minimum stock",
    },
    "balance_sheet_report_page_left.json": {
        "تاریخ مبنا (تا تاریخ)": "As-of date",
        "سطح نمایش": "Display level",
        "مقایسه با": "Compare with",
        "نمایش حساب‌های صفر": "Show zero-balance accounts",
    },
    "product_bundle_picker_dialog_left.json": {
        "یک باندل را انتخاب کنید.": "Select a bundle.",
        "تعداد باندل باید بیشتر از صفر باشد.": "Bundle quantity must be greater than zero.",
        "وارد کردن باندل کالا": "Insert product bundle",
        "جست‌وجوی باندل": "Search bundles",
        "باندل فعالی یافت نشد.": "No active bundle was found.",
        "{p0} قلم کالا": "{p0} products",
        "تعداد باندل": "Bundle quantity",
        "تعداد هر کالا در این ضریب ضرب می‌شود.": "Each product quantity is multiplied by this factor.",
        "افزودن ردیف‌ها": "Add rows",
    },
    "hscript_versions_sheet_left.json": {
        "بازگردانی نسخه": "Restore version",
        "نسخه {p0} روی گزارش فعلی اعمال شود؟\n": "Apply version {p0} to the current report?\n",
        "تاریخچه حفظ می‌شود و در صورت انتشار، گزارش به پیش‌نویس برمی‌گردد.": "History is kept, and if published the report returns to draft.",
        "هنوز نسخه‌ای ثبت نشده است.": "No versions are recorded yet.",
        "نسخه {p0}": "Version {p0}",
    },
    "ai_chat_suggestions_left.json": {
        "خلاصه وضعیت امروز": "Today status summary",
        "با توجه به داده‌های لحظه‌ای و toolها، خلاصه وضعیت مالی امروز کسب‌وکارم را بده.": "Using live data and tools, summarize the business financial status for today.",
        "هشدار موجودی": "Stock alert",
        "کالاهای کم‌موجود را با get_inventory_status لیست کن و پیشنهاد سفارش مجدد بده.": "List low-stock products with get_inventory_status and suggest reorder.",
        "راهنمای ثبت فاکتور": "Invoice entry guide",
        "گام‌به‌گام نحوه ثبت فاکتور فروش در حسابیکس را توضیح بده.": "Explain step by step how to record a sales invoice in Hesabix.",
        "پیگیری بدهکاران": "Follow up debtors",
        "مهم‌ترین بدهکاران را با get_debtors_report و aging بده و پیشنهاد پیگیری بده.": "Show the main debtors with get_debtors_report and aging, then suggest follow-up.",
        "گزارش سود و زیان": "Profit and loss report",
        "گزارش سود و زیان دوره جاری را با get_report(pnl_period) بخوان و به زبان ساده تفسیر کن.": "Read the current-period P and L with get_report(pnl_period) and explain it simply.",
        "کمک در حسابداری": "Accounting help",
        "در ثبت سند حسابداری، انتخاب حساب‌ها و تفاوت سند با فاکتور در حسابیکس راهنمایی‌ام کن.": "Help me post a journal, pick accounts, and understand how a document differs from an invoice in Hesabix.",
    },
    "storage_config_card_left.json": {
        "نوع ذخیره‌سازی نامشخص": "Unknown storage type",
        "پیکربندی ذخیره‌سازی محلی": "Local storage configuration",
        "پیکربندی FTP": "FTP configuration",
        "دایرکتوری": "Directory",
        "TLS فعال": "TLS enabled",
        "TLS غیرفعال": "TLS disabled",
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
