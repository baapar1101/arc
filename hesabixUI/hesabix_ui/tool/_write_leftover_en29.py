import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "opening_balance_service": {
        "خطا در دریافت تراز افتتاحیه: {p0}": "Error loading the opening balance: {p0}",
        "خطا در ذخیره تراز افتتاحیه: {p0}": "Error saving the opening balance: {p0}",
        "خطا در نهایی‌سازی تراز افتتاحیه: {p0}": "Error finalizing the opening balance: {p0}",
        "خطا در لغو نهایی‌سازی تراز افتتاحیه: {p0}": "Error unlocking the opening balance: {p0}",
        "خطا در بررسی امکان مانده افتتاحیه: {p0}": "Error checking opening-balance eligibility: {p0}",
        "خطا در بررسی امکان تعداد اولیه: {p0}": "Error checking initial-quantity eligibility: {p0}",
    },
    "document_service": {
        "خطا در دریافت لیست اسناد": "Error loading the document list",
        "خطا در دریافت جزئیات سند": "Error loading document details",
        "خطا در حذف سند": "Error deleting the document",
        "خطا در حذف گروهی اسناد": "Error deleting the selected documents",
        "خطا در دریافت آمار": "Error loading statistics",
        "پاسخ خالی از سرور برای خروجی اکسل": "Empty server response for the Excel export",
    },
    "document_numbering_api_service": {
        "خطا در دریافت تنظیمات شماره‌گذاری": "Error loading numbering settings",
        "خطا در ذخیره تنظیمات شماره‌گذاری": "Error saving numbering settings",
        "خطا در حذف تنظیمات شماره‌گذاری": "Error deleting numbering settings",
        "خطا در رزرو شماره فاکتور": "Error reserving the invoice number",
        "خطا در لغو رزرو شماره": "Error cancelling the number reservation",
    },
}

for stem, mapping in MAPS.items():
    src = json.loads((OUT / f"{stem}_fa.json").read_text(encoding="utf-8"))
    out = {row["fa"]: mapping[row["fa"]] for row in src}
    (OUT / f"{stem}_en.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(stem, len(out))
