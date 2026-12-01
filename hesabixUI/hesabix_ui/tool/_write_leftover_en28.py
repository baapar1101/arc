import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "business_api_service": {
        "خطا در دریافت لیست کسب و کارها": "Error loading the business list",
        "خطا در ایجاد کسب و کار": "Error creating the business",
        "خطا در پیش‌نمایش انتقال از نسخه قدیم": "Error previewing the legacy migration",
        "خطا در انتقال از نسخه قدیم": "Error migrating from the legacy version",
        "خطا در ایمپورت کسب و کار از فایل پشتیبان": "Error importing the business from a backup file",
        "خطا در دریافت فهرست ارزها": "Error loading the currency list",
        "خطا در دریافت جزئیات کسب و کار": "Error loading business details",
        "خطا در دریافت جزئیات خام کسب و کار": "Error loading raw business details",
        "خطا در ویرایش کسب و کار": "Error updating the business",
        "خطا در دریافت اطلاعات حذف": "Error loading deletion information",
        "خطا در حذف کسب و کار": "Error deleting the business",
        "خطا در بازیابی کسب و کار": "Error restoring the business",
        "خطا در دریافت آمار کسب و کارها": "Error loading business statistics",
        "خطا در آپلود لوگو": "Error uploading the logo",
        "خطا در آپلود مهر/امضا": "Error uploading the stamp or signature",
        "خطا در دریافت تنظیمات چاپ": "Error loading print settings",
        "خطا در ذخیره تنظیمات چاپ": "Error saving print settings",
        "خطا در دریافت تنظیمات لینک فاکتور": "Error loading invoice-link settings",
        "خطا در ذخیره تنظیمات لینک فاکتور": "Error saving invoice-link settings",
        "خطا در دریافت اطلاعات کیف‌پول": "Error loading wallet information",
        "خطا در افزودن موجودی هدیه": "Error adding gift balance",
    },
    "biometric_auth_service_io": {
        "احراز هویت بیومتریک": "Biometric authentication",
        "لغو": "Cancel",
        "اثر انگشت خود را روی سنسور قرار دهید": "Place your finger on the sensor",
        "شناسایی نشد. دوباره تلاش کنید.": "Not recognized. Try again.",
        "موفق": "Success",
        "اثر انگشت": "Fingerprint",
        "رمز دستگاه": "Device PIN",
        "رمز یا اثر انگشت دستگاه را در تنظیمات فعال کنید": "Enable the device PIN or fingerprint in Settings",
        "تنظیمات": "Settings",
        "احراز هویت بیومتریک در تنظیمات دستگاه فعال نیست.": "Biometric authentication is not enabled in device settings.",
    },
    "credit_api_service": {
        "خطا در دریافت تنظیمات اعتبار": "Error loading credit settings",
        "خطا در ذخیره تنظیمات اعتبار": "Error saving credit settings",
        "خطا در دریافت پلن‌های اقساط": "Error loading installment plans",
        "خطا در ایجاد پلن اقساط": "Error creating the installment plan",
        "خطا در ویرایش پلن اقساط": "Error updating the installment plan",
        "خطا در حذف پلن اقساط": "Error deleting the installment plan",
        "خطا در دریافت اعتبار شخص": "Error loading the person''s credit",
        "خطا در ذخیره اعتبار شخص": "Error saving the person''s credit",
    },
    "android_notification_keepalive_service_io": {
        "Softphone آنلاین": "Softphone online",
        "آماده دریافت تماس": "Ready to receive calls",
        "داخلی {p0} · آماده دریافت تماس": "Ext. {p0} · ready to receive calls",
        "دریافت اعلان‌های حسابیکس": "Receiving Hesabix notifications",
        "سرویس پس‌زمینه برای دریافت اعلان‌ها وقتی برنامه بسته است": "Background service for notifications when the app is closed",
    },
    "saved_filters_service": {
        "تیکت‌های من": "My tickets",
        "تیکت‌های بدون اپراتور": "Unassigned tickets",
        "اولویت بالا": "High priority",
        "تیکت‌های باز": "Open tickets",
    },
    "project_service": {
        "خطا در دریافت لیست پروژه‌های فعال": "Error loading active projects",
        "خطا در دریافت لیست پروژه‌ها": "Error loading the project list",
        "خطا در ایجاد پروژه": "Error creating the project",
        "خطا در دریافت اطلاعات پروژه": "Error loading project details",
        "خطا در به‌روزرسانی پروژه": "Error updating the project",
        "خطا در حذف پروژه": "Error deleting the project",
        "خطا در دریافت اسناد پروژه": "Error loading project documents",
    },
    "currency_service": {
        "خطا در حذف ارز": "Error deleting the currency",
        "خطا در اضافه کردن ارز": "Error adding the currency",
        "خطا در بررسی استفاده ارز": "Error checking currency usage",
    },
    "receipt_payment_list_service": {
        "خطا در دریافت لیست اسناد: {p0}": "Error loading the document list: {p0}",
        "خطا در دریافت جزئیات سند: {p0}": "Error loading document details: {p0}",
        "خطا در حذف سند: {p0}": "Error deleting the document: {p0}",
        "خطا در حذف اسناد: {p0}": "Error deleting the documents: {p0}",
        "خطا در دریافت آمار: {p0}": "Error loading statistics: {p0}",
    },
    "workflow_validator": {
        "Workflow باید حداقل یک trigger داشته باشد": "The workflow must have at least one trigger",
        'Node "{p0}" بدون ورودی است': "Node \"{p0}\" has no input",
        "Dependency دایره‌ای یافت شد. workflow نمی‌تواند شامل حلقه باشد": "A circular dependency was found. The workflow cannot contain a loop",
        'Node "{p0}" به workflow متصل نیست': "Node \"{p0}\" is not connected to the workflow",
        'Trigger "{p0}" باید حداقل یک خروجی داشته باشد': "Trigger \"{p0}\" must have at least one output",
        'Node با ID "{p0}" باید یک نام داشته باشد': "The node with ID \"{p0}\" must have a name",
        "اتصال تکراری بین node ها وجود دارد": "A duplicate connection exists between nodes",
    },
}

for stem, mapping in MAPS.items():
    src = json.loads((OUT / f"{stem}_fa.json").read_text(encoding="utf-8"))
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        if fa in mapping:
            out[fa] = mapping[fa]
        else:
            missing.append(fa[:100])
    (OUT / f"{stem}_en.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(stem, "mapped", len(out), "missing", len(missing))
    for m in missing:
        print("  MISSING", m)
