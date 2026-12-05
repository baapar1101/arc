"""Document-type labels for exports — gettext, not Persian-only maps."""
from __future__ import annotations

from app.core.i18n import Translator

# code -> (msgid, english default)
DOCUMENT_TYPE_KEYS: dict[str, tuple[str, str]] = {
    "invoice_sales": ("DOC_TYPE_INVOICE_SALES", "Sales invoice"),
    "invoice_sales_return": ("DOC_TYPE_INVOICE_SALES_RETURN", "Sales return"),
    "invoice_purchase": ("DOC_TYPE_INVOICE_PURCHASE", "Purchase invoice"),
    "invoice_purchase_return": ("DOC_TYPE_INVOICE_PURCHASE_RETURN", "Purchase return"),
    "invoice_production": ("DOC_TYPE_INVOICE_PRODUCTION", "Production invoice"),
    "invoice_direct_consumption": ("DOC_TYPE_DIRECT_CONSUMPTION", "Direct consumption"),
    "invoice_waste": ("DOC_TYPE_WASTE", "Waste"),
    "receipt": ("DOC_TYPE_RECEIPT", "Receipt"),
    "payment": ("DOC_TYPE_PAYMENT", "Payment"),
    "transfer": ("DOC_TYPE_TRANSFER", "Transfer"),
    "expense": ("DOC_TYPE_EXPENSE", "Expense"),
    "income": ("DOC_TYPE_INCOME", "Income"),
    "expense_income": ("DOC_TYPE_EXPENSE_INCOME", "Income/Expense"),
    "opening_balance": ("DOC_TYPE_OPENING_BALANCE", "Opening balance"),
    "manual": ("DOC_TYPE_MANUAL", "Manual document"),
    "manual_document": ("DOC_TYPE_MANUAL", "Manual document"),
    "received_loan_facility": ("DOC_TYPE_LOAN_FACILITY", "Received loan facility"),
    "fixed_asset_acquisition": ("DOC_TYPE_FA_ACQUISITION", "Fixed asset acquisition"),
    "fixed_asset_depreciation": ("DOC_TYPE_FA_DEPRECIATION", "Fixed asset depreciation"),
    "fixed_asset_disposal": ("DOC_TYPE_FA_DISPOSAL", "Fixed asset disposal"),
    "fixed_asset_subsequent": ("DOC_TYPE_FA_SUBSEQUENT", "Subsequent fixed-asset cost"),
    "check_endorse": ("DOC_TYPE_CHECK_ENDORSE", "Check endorsement"),
    "check_clear": ("DOC_TYPE_CHECK_CLEAR", "Check collection"),
    "check_pay": ("DOC_TYPE_CHECK_PAY", "Check payment"),
    "check_return": ("DOC_TYPE_CHECK_RETURN", "Check return"),
    "check_bounce": ("DOC_TYPE_CHECK_BOUNCE", "Bounced check"),
    "check_deposit": ("DOC_TYPE_CHECK_DEPOSIT", "Check deposit"),
    "check_delete": ("DOC_TYPE_CHECK_DELETE", "Check deletion"),
}

DOCUMENT_TYPE_FA: dict[str, str] = {
    "DOC_TYPE_INVOICE_SALES": "فاکتور فروش",
    "DOC_TYPE_INVOICE_SALES_RETURN": "برگشت از فروش",
    "DOC_TYPE_INVOICE_PURCHASE": "فاکتور خرید",
    "DOC_TYPE_INVOICE_PURCHASE_RETURN": "برگشت از خرید",
    "DOC_TYPE_INVOICE_PRODUCTION": "فاکتور تولید",
    "DOC_TYPE_DIRECT_CONSUMPTION": "مصرف مستقیم",
    "DOC_TYPE_WASTE": "ضایعات",
    "DOC_TYPE_RECEIPT": "دریافت",
    "DOC_TYPE_PAYMENT": "پرداخت",
    "DOC_TYPE_TRANSFER": "انتقال",
    "DOC_TYPE_EXPENSE": "هزینه",
    "DOC_TYPE_INCOME": "درآمد",
    "DOC_TYPE_EXPENSE_INCOME": "درآمد/هزینه",
    "DOC_TYPE_OPENING_BALANCE": "تراز افتتاحیه",
    "DOC_TYPE_MANUAL": "سند دستی",
    "DOC_TYPE_LOAN_FACILITY": "تسهیلات دریافتی",
    "DOC_TYPE_FA_ACQUISITION": "تحصیل دارایی ثابت",
    "DOC_TYPE_FA_DEPRECIATION": "استهلاک دارایی ثابت",
    "DOC_TYPE_FA_DISPOSAL": "خروج دارایی ثابت",
    "DOC_TYPE_FA_SUBSEQUENT": "مخارج بعدی دارایی ثابت",
    "DOC_TYPE_CHECK_ENDORSE": "پاسخگویی چک",
    "DOC_TYPE_CHECK_CLEAR": "وصول چک",
    "DOC_TYPE_CHECK_PAY": "پرداخت چک",
    "DOC_TYPE_CHECK_RETURN": "برگشت چک",
    "DOC_TYPE_CHECK_BOUNCE": "برگشت خوردن چک",
    "DOC_TYPE_CHECK_DEPOSIT": "واریز به حساب",
    "DOC_TYPE_CHECK_DELETE": "حذف چک",
}


def document_type_label(tr: Translator, doc_type: str | None) -> str:
    if not doc_type:
        return ""
    item = DOCUMENT_TYPE_KEYS.get(doc_type)
    if item is None:
        return doc_type
    msgid, default = item
    return tr.t(msgid, default=default)
