"""Replace Persian UI literals in document_details_dialog with AppLocalizations."""
from __future__ import annotations

import json
import re
from pathlib import Path

from _extract_persian_ui import ARABIC, looks_ui, parse_value, scan_dart_string, camel

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib"
REL = "widgets/document/document_details_dialog.dart"
PREFIX = "docDlg"

# Persian -> English for the template locale
EN = {
    "اطلاعاتی برای نمایش وجود ندارد.": "Nothing to display.",
    "خطا: {p0}": "Error: {p0}",
    "تلاش مجدد": "Retry",
    "ایجاد لینک جدید": "Create new link",
    "افزودن تراکنش": "Add transaction",
    "حساب": "Account",
    "توضیحات": "Description",
    "حذف": "Delete",
    "فاکتور باید دارای شخص باشد": "The invoice must have a person",
    "خطا در افزودن تراکنش: {p0}": "Error adding transaction: {p0}",
    "انصراف": "Cancel",
    "فایل با موفقیت الصاق شد": "File attached successfully",
    "خطا در آپلود فایل: {p0}": "Error uploading file: {p0}",
    "خطا در آپلود فایل": "Error uploading file",
    "محدودیت ذخیره‌سازی": "Storage limit",
    "حجم فایل از محدودیت ذخیره‌سازی تجاوز می‌کند": "The file exceeds the storage limit",
    "برای آپلود این فایل، لطفاً پلن ذخیره‌سازی خود را ارتقا دهید یا فایل کوچکتری انتخاب کنید.": "To upload this file, upgrade your storage plan or choose a smaller file.",
    "متوجه شدم": "Got it",
    "مدیریت ذخیره‌سازی": "Manage storage",
    "برای این کسب‌وکار درگاه پرداخت فعالی وجود ندارد. از مسیر کیف‌پول یا مدیر سیستم درگاه اضافه کنید.": "This business has no active payment gateway. Add one from wallet or system admin.",
    "انتخاب درگاه پرداخت الزامی است.": "Selecting a payment gateway is required.",
    "تنظیمات پرداخت آنلاین ذخیره شد": "Online payment settings saved",
    "خطا در ذخیره: {p0}": "Error saving: {p0}",
    "لینک کپی شد": "Link copied",
    "لینک نمایش عمومی فاکتور ایجاد شد": "Public invoice view link created",
    "خطا در ایجاد لینک: {p0}": "Error creating link: {p0}",
    "لینک لغو شد": "Link cancelled",
    "خطا در لغو لینک: {p0}": "Error cancelling link: {p0}",
    "لینک کپی و آمادهٔ اشتراک‌گذاری است": "Link copied and ready to share",
    "خطا در تولید PDF: {p0}": "Error generating PDF: {p0}",
    "اطلاعات سند": "Document info",
    "کالاها": "Items",
    "حساب‌ها": "Accounts",
    "تراکنش‌ها": "Transactions",
    "اشتراک‌گذاری": "Share",
    "فایل‌ها": "Files",
    "در حال بروزرسانی...": "Updating...",
    "در حال بارگذاری...": "Loading...",
    "خطا در بارگذاری سند": "Error loading document",
    "خطای نامشخص": "Unknown error",
    "پرداخت آنلاین از لینک پس از قطعی شدن فاکتور فعال می‌شود.": "Online payment from the link is enabled after the invoice is finalized.",
    "پرداخت آنلاین (صفحهٔ عمومی فاکتور)": "Online payment (public invoice page)",
    "امکان پرداخت آنلاین برای مشتری": "Allow online payment for the customer",
    "مشتری از صفحهٔ عمومی به درگاه پرداخت کسب‌وکار هدایت می‌شود.": "The customer is redirected from the public page to the business payment gateway.",
    "درگاه پرداختی برای این کسب‌وکار تعریف نشده است.": "No payment gateway is defined for this business.",
    "درگاه پرداخت": "Payment gateway",
    "در حال ذخیره…": "Saving…",
    "ذخیره تنظیمات پرداخت": "Save payment settings",
    "لینک فعال": "Active link",
    "کپی": "Copy",
    "کپی و اشتراک": "Copy and share",
    "در حال لغو…": "Cancelling…",
    "لغو لینک": "Cancel link",
    "بروزرسانی وضعیت": "Refresh status",
    "لینک قبلی منقضی یا غیرفعال است. می‌توانید لینک جدید بسازید.": "The previous link is expired or inactive. You can create a new link.",
    "با این لینک، بدون ورود به حساب، نسخهٔ ثبت‌شدهٔ این فاکتور قابل مشاهده است. در صورت وجود لینک فعال، ابتدا لغو و لینک تازه ایجاد می‌شود.": "This link shows the posted invoice without signing in. If an active link exists, it is cancelled first and a new one is created.",
    "مدت اعتبار": "Validity period",
    "حداکثر بازدید (اختیاری)": "Max views (optional)",
    "خالی = نامحدود": "Empty = unlimited",
    "ایجاد لینک": "Create link",
    "آدرس کوتاه مشابه کارت حساب اشخاص است: دامنهٔ شما /i/کد — پس از باز کردن، به صفحهٔ عمومی فاکتور هدایت می‌شوید.": "The short URL is like the person account card: your domain /i/code — opening it redirects to the public invoice page.",
    "ایجادکننده": "Created by",
    "اطلاعات {p0}": "{p0} info",
    "کارت حساب": "Account card",
    "سود فاکتور": "Invoice profit",
    "سود {p0}:": "{p0} profit:",
    "هزینه سربار:": "Overhead cost:",
    "سود ناخالص": "Gross profit",
    "سود خالص": "Net profit",
    "خلاصه مالی فاکتور": "Invoice financial summary",
    "جمع کل": "Grand total",
    "تخفیف": "Discount",
    "مالیات": "Tax",
    "خالص ردیف‌ها": "Net of lines",
    "اضافات/کسورات": "Additions/deductions",
    "قابل پرداخت": "Payable",
    "هیچ کالایی در این فاکتور ثبت نشده است": "No items are recorded on this invoice",
    "تراکنش‌های دریافت/پرداخت": "Receipt/payment transactions",
    "هیچ تراکنش پرداختی ثبت نشده است": "No payment transactions are recorded",
    "افزودن اولین تراکنش": "Add first transaction",
    "برای الصاق فایل نیاز به شناسه معتبر سند است.": "A valid document id is required to attach a file.",
    "فایل‌های الصاق شده": "Attached files",
    "در حال آپلود...": "Uploading...",
    "افزودن فایل": "Add file",
    "لیست کالاها": "Item list",
    "هیچ سطری برای این سند ثبت نشده است": "No lines are recorded for this document",
    "سطرهای سند": "Document lines",
    "ردیف": "Row",
    "طرف‌حساب": "Counterparty",
    "بدهکار": "Debit",
    "بستانکار": "Credit",
    "در حال بارگذاری تراکنش‌های پرداخت...": "Loading payment transactions...",
    "تراکنش‌های پرداخت": "Payment transactions",
    "{p0} تراکنش": "{p0} transactions",
    "دریافت": "Receipt",
    "پرداخت": "Payment",
    "ویرایش": "Edit",
    "خلاصه مالی": "Financial summary",
    "فاکتور هنوز تسویه نشده است. مانده باقی‌مانده: {p0} {p1}": "The invoice is not fully settled. Remaining: {p0} {p1}",
    "تراکنش با موفقیت اضافه شد": "Transaction added successfully",
    "قسط {p0} فاکتور {p1}": "Installment {p0} of invoice {p1}",
    "تراکنش با موفقیت به‌روزرسانی شد": "Transaction updated successfully",
    "خطا در به‌روزرسانی تراکنش: {p0}": "Error updating transaction: {p0}",
    "حذف تراکنش": "Delete transaction",
    "آیا از حذف تراکنش {p0} اطمینان دارید؟": "Delete transaction {p0}?",
    "تراکنش با موفقیت حذف شد": "Transaction deleted successfully",
    "خطا در حذف تراکنش: {p0}": "Error deleting transaction: {p0}",
    "خطا در به‌روزرسانی لینک‌های فاکتور: {p0}": "Error updating invoice links: {p0}",
    "بستن": "Close",
    "ویرایش تراکنش": "Edit transaction",
    "نوع تراکنش: {p0}": "Transaction type: {p0}",
    "شخص: {p0}": "Person: {p0}",
    "تاریخ تراکنش *": "Transaction date *",
    "مبلغ *": "Amount *",
    "روش پرداخت *": "Payment method *",
    "بانک": "Bank",
    "صندوق": "Cash register",
    "تنخواهگردان": "Petty cash",
    "چک": "Cheque",
    "شخص": "Person",
    "بانک *": "Bank *",
    "جست‌وجو و انتخاب بانک": "Search and select bank",
    "صندوق *": "Cash register *",
    "جست‌وجو و انتخاب صندوق": "Search and select cash register",
    "تنخواهگردان *": "Petty cash *",
    "جست‌وجو و انتخاب تنخواه‌گردان": "Search and select petty cash",
    "چک *": "Cheque *",
    "جست‌وجو و انتخاب چک": "Search and select cheque",
    "کارمزد": "Fee",
    "ذخیره": "Save",
    "افزودن": "Add",
    "تخصیص به اقساط": "Allocate to installments",
    "قسط {p0}": "Installment {p0}",
    "مانده: {p0}": "Remaining: {p0}",
    "مبلغ تخصیص": "Allocation amount",
    "حساب *": "Account *",
    "انتخاب حساب": "Select account",
    "تفصیل": "Detail",
    "انتخاب روش پرداخت الزامی است": "Selecting a payment method is required",
    "انتخاب بانک الزامی است": "Selecting a bank is required",
    "انتخاب صندوق الزامی است": "Selecting a cash register is required",
    "انتخاب تنخواه‌گردان الزامی است": "Selecting petty cash is required",
    "انتخاب چک الزامی است": "Selecting a cheque is required",
    "انتخاب حساب الزامی است": "Selecting an account is required",
    "انتخاب تفصیل حساب الزامی است": "Selecting an account detail is required",
    "مجموع تخصیص اقساط از مبلغ تراکنش بیشتر است": "Installment allocations exceed the transaction amount",
}


def append_arb(path: Path, keys: dict[str, object]) -> None:
    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    lines = []
    items = list(keys.items())
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")


def main() -> None:
    path = LIB / REL
    src = path.read_text(encoding="utf-8")
    en_path = LIB / "l10n" / "app_en.arb"
    fa_path = LIB / "l10n" / "app_fa.arb"
    en_existing = json.loads(en_path.read_text(encoding="utf-8"))
    used = {k for k in en_existing if not k.startswith("@")}
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    replacements: list[tuple[int, int, str]] = []
    fa_to_key: dict[str, str] = {}
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            parsed = parse_value(src[i:end])
            if parsed and ARABIC.search(parsed[0]) and looks_ui(src, i) and len(parsed[0].strip()) > 1:
                text, ph = parsed
                if text not in EN:
                    i = end
                    continue
                key = fa_to_key.get(text)
                if key is None:
                    key = camel(PREFIX, EN[text], used)
                    fa_to_key[text] = key
                    new_en[key] = EN[text]
                    new_fa[key] = text
                    if ph:
                        meta = {"placeholders": {name: {"type": "String"} for name, _ in ph}}
                        new_en[f"@{key}"] = meta
                        new_fa[f"@{key}"] = meta
                if ph:
                    call = f"AppLocalizations.of(context).{key}({', '.join(expr for _, expr in ph)})"
                else:
                    call = f"AppLocalizations.of(context).{key}"
                replacements.append((i, end, call))
            i = end
            continue
        i += 1
    for start, end, call in reversed(replacements):
        src = src[:start] + call + src[end:]
    path.write_text(src, encoding="utf-8")
    if new_en:
        append_arb(en_path, new_en)
        append_arb(fa_path, new_fa)
    print("replacements", len(replacements), "keys", len(fa_to_key), "unmapped", 0)


if __name__ == "__main__":
    main()
