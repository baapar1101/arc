import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "invoice_adjustments_form_left.json": {
        "اضافات و کسورات فقط برای فاکتور فروش یا خرید مجاز است": "Additions and deductions are only allowed on sales or purchase invoices",
        "ردیف {p0} اضافات/کسورات: مبلغ الزامی است": "Additions/deductions row {p0}: amount is required",
        "ردیف {p0}: مبلغ باید بزرگ‌تر از صفر باشد": "Row {p0}: amount must be greater than zero",
        "ردیف {p0}: انتخاب حساب الزامی است": "Row {p0}: an account is required",
        "ردیف {p0}: حساب انتخابی با نوع {p1} همخوانی ندارد": "Row {p0}: the selected account does not match type {p1}",
        "ردیف {p0}: نرخ مالیات باید بین ۰ تا ۱۰۰ باشد": "Row {p0}: tax rate must be between 0 and 100",
        "برای هر ردیف نوع (اضافه/کسر)، مبلغ خالص، در صورت نیاز نرخ مالیات و حساب طرف را مشخص کنید. ": "For each row set the type (add/deduct), net amount, tax rate if needed, and the counterpart account. ",
        "مبلغ نهایی فاکتور پس از کالاها با این مقادیر به‌روز می‌شود.": "The invoice total is updated with these amounts after the items.",
        "ردیف جدید": "New row",
        "ردیفی ثبت نشده است.": "No rows yet.",
        "انتخاب حساب هزینه": "Select expense account",
        "انتخاب حساب درآمد": "Select income account",
        "نرخ مالیات ٪ (اختیاری)": "Tax rate % (optional)",
        "جمع مالیات: {p0}": "Tax total: {p0}",
    },
    "invoice_installments_editor_left.json": {
        "برنامه اقساط خالی است. حداقل یک قسط تعریف کنید یا از «تولید خودکار اقساط» استفاده کنید.": "The installment plan is empty. Add at least one installment or use auto-generate.",
        "تعداد اقساط باید بیشتر از صفر باشد.": "Installment count must be greater than zero.",
        "جمع اصل اقساط ({p0}) با مبلغ قابل دریافت ({p1}) برابر نیست.": "Installment principal total ({p0}) does not match the receivable amount ({p1}).",
        "مبلغ قسط نمی‌تواند کمتر از مبلغ پرداخت‌شده ({p0}) باشد.": "Installment amount cannot be less than the paid amount ({p0}).",
        "به‌دلیل وجود پرداخت روی اقساط، تولید خودکار غیرفعال است. فقط ردیف‌های بدون پرداخت را دستی ویرایش کنید.": "Auto-generate is disabled because some installments have payments. Edit unpaid rows only.",
        "اختلاف اصل اقساط (ردیف‌های بدون پرداخت) تراز شد": "Unpaid installment principal difference was balanced",
        "برخی اقساط پرداخت شده‌اند. مبالغ آن ردیف‌ها قفل است؛ فقط می‌توانید ردیف‌های بدون پرداخت را ویرایش یا تاریخ سررسید را تغییر دهید.": "Some installments are paid. Those amounts are locked; you can only edit unpaid rows or due dates.",
    },
    "tax_code_search_sheet_left.json": {
        "باز کردن سایت stuffid.tax.gov.ir": "Open stuffid.tax.gov.ir",
        "ورود دستی کد ۱۳ رقمی": "Enter the 13-digit code manually",
        "امکان باز کردن لینک وجود ندارد. می‌توانید لینک را کپی کنید.": "The link could not be opened. You can copy it.",
        "خطا در باز کردن لینک. می‌توانید لینک را کپی کنید.": "Error opening the link. You can copy it.",
        "ورود دستی کد مالیاتی": "Enter tax code manually",
        "کد مالیاتی باید دقیقاً ۱۳ رقم باشد.": "The tax code must be exactly 13 digits.",
        "کد ۱۳ رقمی": "13-digit code",
        "مثلاً 1234567890123": "e.g. 1234567890123",
        "کد باید دقیقاً ۱۳ رقم و فقط عدد باشد": "The code must be exactly 13 digits and numeric",
        "خطا در دریافت نتایج: {p0}": "Error loading results: {p0}",
        "جستجوی کد مالیاتی کالا": "Search product tax code",
        "کد یا شرح کالا را وارد کنید...": "Enter a code or product description...",
        "برای نتایج دقیق‌تر حداقل دو کاراکتر وارد کنید. جستجو بر اساس کد و شرح انجام می‌شود.": "Enter at least two characters for better results. Search uses code and description.",
        "موردی یافت نشد.": "No items found.",
        "اگر کد را در لیست پیدا نمی‌کنید، می‌توانید از سایت stuffid.tax.gov.ir کد مالیاتی را پیدا کنید و همین‌جا کد ۱۳ رقمی را دستی وارد کنید.": "If the code is not in the list, find it on stuffid.tax.gov.ir and enter the 13-digit code here.",
        "در حال دریافت اطلاعات...": "Loading...",
    },
    "crm_lead_quick_create_dialog_left.json": {
        "حداقل نام را وارد کنید؛ بقیه را بعداً تکمیل کنید.": "Enter at least a name; you can complete the rest later.",
        "مرحله و پیگیری": "Stage and follow-up",
        "فانل": "Funnel",
        "بستن گزینه‌های بیشتر": "Hide more options",
        "گزینه‌های بیشتر (ویرایش کامل بعد از ایجاد)": "More options (full edit after create)",
        "برای توضیحات، برچسب و کد دستی، پس از ایجاد از صفحه رکورد «ویرایش» را بزنید.": "For description, tags, and a manual code, open Edit on the record after creating it.",
    },
    "ai_chat_composer_left.json": {
        "/گزارش": "/report",
        "گزارش جامع مالی": "Full financial report",
        "یک گزارش جامع از وضعیت مالی کسب‌وکار شامل فروش، هزینه‌ها و سود تهیه کن.": "Prepare a full financial report including sales, expenses, and profit.",
        "/فاکتور": "/invoice",
        "جستجوی فاکتورها": "Search invoices",
        "فاکتورهای اخیر کسب‌وکار را نشان بده.": "Show recent business invoices.",
        "/موجودی": "/stock",
        "وضعیت موجودی انبار": "Warehouse stock status",
        "وضعیت موجودی انبار و کالاهای کم‌موجود را بررسی کن.": "Check warehouse stock and low-stock products.",
        "/مشتریان": "/customers",
        "لیست مشتریان و بدهکاران": "Customers and debtors",
        "لیست مشتریان با بیشترین بدهی را نشان بده.": "Show customers with the highest debt.",
        "/داشبورد": "/dashboard",
        "خلاصه داشبورد": "Dashboard summary",
        "خلاصه‌ای از وضعیت کلی کسب‌وکار امروز بده.": "Summarize the overall business status for today.",
        "/مقایسه": "/compare",
        "فروش و درآمد این ماه را با ماه گذشته مقایسه کن.": "Compare this month's sales and income with last month.",
        "/هشدار": "/alert",
        "هشدارهای مالی": "Financial alerts",
        "هشدارها و نکات مهم مالی کسب‌وکار را بررسی کن.": "Review important financial alerts and notes.",
        "دستورات سریع": "Quick commands",
    },
    "journal_ledger_report_page_left.json": {
        "فاکتور تولید": "Production invoice",
        "درآمد/هزینه": "Income/expense",
        "پاسخگویی چک": "Cheque endorsement",
        "وصول چک": "Cheque collection",
        "پرداخت چک": "Cheque payment",
        "برگشت خوردن چک": "Bounced cheque",
        "واریز به حساب": "Deposit to account",
        "شناسه ارز ریال (IRR) برای خروجی دفتر الکترونیکی دریافت نشد.": "The IRR currency id for the electronic ledger export was not received.",
        "کد حساب کل": "General-ledger account code",
        "عنوان حساب کل": "General-ledger account title",
        "کد حساب معین": "Subsidiary account code",
        "عنوان حساب معین": "Subsidiary account title",
        "مبلغ بدهکار": "Debit amount",
        "مبلغ بستانکار": "Credit amount",
        "خروجی مطابق قالب سامانه دفاتر الکترونیکی سازمان امور مالیاتی": "Export in the tax-authority electronic-ledger template",
        "دفتر الکترونیکی": "Electronic ledger",
        "تراز برقرار نیست: تفاوت = {p0}": "Not in balance: difference = {p0}",
        "وضعیت تراز": "Balance status",
        "برقرار نیست": "Not in balance",
    },
    "cash_petty_turnover_report_page_left.json": {
        "جمع واریز": "Total deposit",
        "جمع برداشت": "Total withdrawal",
        "صندوق‌ها": "Cash registers",
        "تنخواه‌ها": "Petty cash",
    },
    "persons_page_left.json": {
        "شما دسترسی لازم برای مشاهده لیست اشخاص را ندارید": "You do not have permission to view the people list",
        "مانده معادل پایه ({p0})\nفعال در ارزها: {p1}\nبرای جزئیات هر ارز، جزئیات شخص را باز کنید.": "Base-equivalent balance ({p0})\nActive in currencies: {p1}\nOpen person details for each currency.",
        "مانده به {p0}": "Balance in {p0}",
        "چندارزی: {p0}": "Multi-currency: {p0}",
        "آیا از حذف شخص \"{p0}\" مطمئن هستید؟": "Delete person \"{p0}\"?",
        "خطا در حذف شخص: {p0}": "Error deleting person: {p0}",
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
