import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "pnl_report_shared_left.json": {
        "تا تاریخ (تجمعی)": "Through date (cumulative)",
        "شروع: ابتدای سال مالی": "Start: beginning of fiscal year",
        "نمایش حساب‌های بدون گردش": "Show accounts with no activity",
        "مقایسه دوره‌ای": "Period comparison",
        "بدون مقایسه": "No comparison",
        "مقایسه با دوره قبل": "Compare with previous period",
        "مقایسه با سال مالی قبل": "Compare with previous fiscal year",
        "مقایسه با همان بازه سال قبل": "Compare with the same range last year",
        "دوره قبل: {p0} · تغییر: {p1}": "Previous period: {p0} · change: {p1}",
        " (تجمعی)": " (cumulative)",
        "جمع درآمد{p0}": "Total income{p0}",
        "سود قبل از مالیات{p0}": "Profit before tax{p0}",
        "مالیات بر درآمد{p0}": "Income tax{p0}",
        "سود خالص پس از مالیات{p0}": "Net profit after tax{p0}",
        "صورت سود و زیان": "Profit and loss statement",
    },
    "ar_ap_aging_report_shared_left.json": {
        "۰ تا ۳۰ روز": "0 to 30 days",
        "۳۱ تا ۶۰ روز": "31 to 60 days",
        "بیش از ۱۲۰ روز": "Over 120 days",
        "۶۱ تا ۹۰ روز": "61 to 90 days",
        "۹۱ تا ۱۲۰ روز": "91 to 120 days",
        "آخرین تراکنش": "Last transaction",
        "حداقل مانده": "Minimum balance",
    },
    "transfer_details_dialog_left.json": {
        "شناسه سند یافت نشد": "Document id was not found",
        "سند انتقال {p0}": "Transfer document {p0}",
        "مبلغ کل: {p0} {p1}": "Total amount: {p0} {p1}",
        "کد: {p0} • سمت: {p1}": "Code: {p0} • side: {p1}",
    },
    "product_unique_instances_tab_left.json": {
        "حداقل یک ردیف را انتخاب کنید": "Select at least one row",
        "هنوز واحد یونیکی برای این کالا ثبت نشده است.": "No unique units are recorded for this product yet.",
        "چاپ انتخاب‌شده ({p0})": "Print selected ({p0})",
        "چاپ همه": "Print all",
        "کپی سریال": "Copy serial",
        "کپی بارکد": "Copy barcode",
        "چاپ این واحد": "Print this unit",
    },
    "product_combobox_widget_left.json": {
        "افزودن کالا/خدمت جدید": "Add product/service",
        "خرید {p0} · ": "Purchase {p0} · ",
        "{p0}فروش {p1} · بدون موجودی انباردیاری": "{p0}sales {p1} · no warehouse stock",
        "موجودی: —": "Stock: —",
        "موجودی انبار {p0} · حساب {p1}": "Warehouse stock {p0} · account {p1}",
        "{p0}فروش {p1} · {p2}": "{p0}sales {p1} · {p2}",
        "انتخاب پیشرفته (دسته‌ها و افزودن)": "Advanced selection (categories and add)",
    },
    "storage_config_list_widget_left.json": {
        "اتصال ناموفق: {p0}": "Connection failed: {p0}",
        "خطا در دریافت تنظیمات ذخیره‌سازی": "Error loading storage settings",
        "اتصال موفقیت‌آمیز بود": "Connection succeeded",
        "آیا از حذف این پیکربندی اطمینان دارید؟": "Delete this configuration?",
        "خطا در حذف تنظیمات": "Error deleting settings",
        "هیچ پیکربندی ذخیره‌سازی وجود ندارد": "There is no storage configuration",
        "اولین پیکربندی ذخیره‌سازی را ایجاد کنید": "Create the first storage configuration",
        "از دکمه + در پایین صفحه استفاده کنید": "Use the + button at the bottom of the page",
        "{p0} پیکربندی": "{p0} configurations",
    },
    "workflows_page_left.json": {
        "خطا در بارگذاری workflows: {p0}": "Error loading workflows: {p0}",
        "خطا در تغییر وضعیت workflow: {p0}": "Error changing workflow status: {p0}",
        "خطا در حذف workflow: {p0}": "Error deleting workflow: {p0}",
        "خطا در اجرای workflow: {p0}": "Error running workflow: {p0}",
        "خطا در دریافت لاگ‌های اجرا: {p0}": "Error loading run logs: {p0}",
        "{p0} تریگر": "{p0} triggers",
        "{p0} اکشن": "{p0} actions",
        "{p0} شرط": "{p0} conditions",
        "یک فاکتور تازه صادر شد.": "A new invoice was issued.",
    },
    "warehouses_page_left.json": {
        "فهرست انبارها": "Warehouse list",
        "چیدمان محل‌ها": "Location layout",
        "حذف انبار": "Delete warehouse",
        "آیا از حذف «{p0}» مطمئن هستید؟": "Delete «{p0}»?",
    },
    "wallet_top_up_dialog_left.json": {
        "هیچ درگاه پرداختی تنظیم نشده است. لطفاً از بخش تنظیمات، درگاه پرداخت اضافه کنید.": "No payment gateway is configured. Add one in settings.",
        "لطفاً درگاه پرداخت را انتخاب کنید.": "Please select a payment gateway.",
        "مبلغ باید بزرگتر از صفر باشد.": "Amount must be greater than zero.",
        "لینک پرداخت": "Payment link",
        "لینک پرداخت با موفقیت ایجاد شد. لطفاً لینک زیر را کپی کرده و در مرورگر باز کنید:": "Payment link created. Copy the link below and open it in a browser:",
        "خطا در افزایش اعتبار: {p0}": "Error topping up: {p0}",
        "افزودن اعتبار به کیف پول کسب و کار": "Add credit to the business wallet",
        "مبلغ مورد نظر را وارد کنید": "Enter the amount",
        "وارد کردن مبلغ الزامی است": "Amount is required",
        "توضیحات مربوط به این تراکنش": "Notes for this transaction",
        "درگاه پرداخت را انتخاب کنید": "Select a payment gateway",
        "انتخاب درگاه الزامی است": "Selecting a gateway is required",
    },
    "product_bundle_form_dialog_left.json": {
        "این کالا قبلاً به باندل اضافه شده است.": "This product is already in the bundle.",
        "نام باندل را وارد کنید.": "Enter the bundle name.",
        "حداقل یک کالا به باندل اضافه کنید.": "Add at least one product to the bundle.",
        "تعداد همهٔ کالاها باید بیشتر از صفر باشد.": "Every product quantity must be greater than zero.",
        "باندل جدید": "New bundle",
        "ویرایش باندل": "Edit bundle",
        "نام باندل": "Bundle name",
        "فقط باندل فعال را می‌توان به فاکتور افزود.": "Only an active bundle can be added to an invoice.",
        "کالاهای باندل": "Bundle products",
        "کالا را جست‌وجو و انتخاب کنید": "Search and select a product",
        "هنوز کالایی اضافه نشده است.": "No products have been added yet.",
        "تعداد ({p0})": "Quantity ({p0})",
        "حذف از باندل": "Remove from bundle",
    },
    "person_group_form_dialog_left.json": {
        "آقای": "Mr",
        "خانم": "Ms",
        "دکتر": "Dr",
        "مهندس": "Eng",
        "اداره": "Office",
        "بنیاد": "Foundation",
        "انجمن": "Association",
        "کد گروه (اختیاری)": "Group code (optional)",
        "مقادیر پیش‌فرض (برای اشخاص جدید)": "Default values (for new people)",
        "اعتبار: بررسی فعال (پیش‌فرض)": "Credit: check enabled (default)",
    },
    "zohal_inquiries_page_left.json": {
        "استعلام با موفقیت انجام شد": "Inquiry succeeded",
        "استعلام ناموفق بود": "Inquiry failed",
        "خطا در اجرای استعلام: {p0}": "Inquiry error: {p0}",
        "موجودی کیف پول: ": "Wallet balance: ",
        "موجودی کم": "Low balance",
    },
    "product_bundles_page_left.json": {
        "نام باندل": "Bundle name",
        "آخرین تغییر": "Last change",
        "باندل جدید": "New bundle",
        "باندل ساخته شد.": "Bundle created.",
        "باندل ویرایش شد.": "Bundle updated.",
        "حذف باندل": "Delete bundle",
        "باندل «{p0}» حذف شود؟ این کار روی فاکتورهای قبلی اثری ندارد.": "Delete bundle «{p0}»? Previous invoices are not affected.",
        "باندل حذف شد.": "Bundle deleted.",
    },
    "item_movements_report_page_left.json": {
        "جمع مانده ابتدای دوره": "Opening balance total",
        "جمع ورود": "Total in",
        "جمع خروج": "Total out",
        "جمع مانده انتهای دوره": "Closing balance total",
        "نمایش کالاهای با مانده صفر": "Show products with zero balance",
    },
    "financial_reports_package_page_left.json": {
        "متوازن": "Balanced",
        "نامتوازن": "Unbalanced",
        "جمع دارایی‌ها": "Total assets",
        "جمع بدهی‌ها": "Total liabilities",
        "سود خالص دوره": "Period net profit",
        "مقایسه": "Compare",
        "بدون مقایسه": "No comparison",
        "دوره قبل": "Previous period",
        "سال قبل": "Previous year",
    },
    "workflow_canvas_left.json": {
        "شاخه شرط": "Condition branch",
        "این اتصال به شاخه برست یا نادرست نود شرط متصل می‌شود:": "This connection attaches to the true or false branch of the condition node:",
        "نادرست": "False",
        "برست": "True",
        "خروجی حلقه": "Loop output",
        "«هر تکرار»: نودهای داخل حلقه (برای هر آیتم اجرا می‌شوند).\n": "Each iteration: nodes inside the loop (run for every item).\n",
        "«پس از پایان»: نودهایی که بعد از اتمام همهٔ تکرارها اجرا شوند (مثلاً گزارش نهایی).": "After finish: nodes that run after all iterations (for example a final report).",
        "هر تکرار": "Each iteration",
        "پس از پایان": "After finish",
        "خطا در onLongPress: {p0}": "Error in onLongPress: {p0}",
        "خطا در onConnectionDragUpdate: {p0}": "Error in onConnectionDragUpdate: {p0}",
        "خطا در ساخت widget برای node {p0}: {p1}": "Error building widget for node {p0}: {p1}",
        "خطا در ساخت WorkflowCanvas: {p0}": "Error building WorkflowCanvas: {p0}",
        "خطا در _findNodeAtPosition: {p0}": "Error in _findNodeAtPosition: {p0}",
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
