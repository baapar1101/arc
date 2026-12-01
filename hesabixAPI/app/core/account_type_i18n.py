"""Account-type labels for exports — gettext, not fa/en maps."""
from __future__ import annotations

from typing import Any

from app.core.i18n import Translator

# code -> (msgid, english default)
ACCOUNT_TYPE_KEYS: dict[str, tuple[str, str]] = {
    "accounting_document": ("UI_ACCOUNTING", "Accounting"),
    "bank": ("UI_BANK", "Bank"),
    "cash_register": ("UI_CASH_REGISTER", "Cash Register"),
    "cashdesk": ("UI_CASH_REGISTER", "Cash Register"),
    "cash": ("UI_CASH", "Cash"),
    "petty_cash": ("UI_PETTY_CASH", "Petty Cash"),
    "check": ("UI_CHECK", "Check"),
    "person": ("UI_PERSON", "Person"),
    "product": ("UI_PRODUCT", "Product"),
    "0": ("UI_ACCT_OTHER", "Other"),
    "1": ("UI_CASH_REGISTER", "Cash Register"),
    "2": ("UI_PETTY_CASH", "Petty Cash"),
    "3": ("UI_BANK", "Bank"),
    "4": ("UI_ACCT_RECEIVABLE", "Accounts Receivable"),
    "5": ("UI_NOTES_RECEIVABLE", "Notes Receivable"),
    "6": ("UI_NOTES_IN_COLLECTION", "Notes in Collection"),
    "7": ("UI_INVENTORY", "Inventory"),
    "8": ("UI_INPUT_VAT", "Input VAT"),
    "9": ("UI_ACCT_PAYABLE", "Accounts Payable"),
    "10": ("UI_NOTES_PAYABLE", "Notes Payable"),
    "11": ("UI_OUTPUT_VAT", "Output VAT"),
    "12": ("UI_INCOME_TAX_PAYABLE", "Income Tax Payable"),
    "13": ("UI_INITIAL_CAPITAL", "Initial Capital"),
    "14": ("UI_CAPITAL_CHANGE", "Capital Increase/Decrease"),
    "15": ("UI_LEGAL_RESERVE", "Legal Reserve"),
    "16": ("UI_DRAWINGS", "Drawings"),
    "17": ("UI_PROFIT_LOSS_SHARE", "Profit/Loss Share"),
    "18": ("UI_RETAINED_EARNINGS", "Retained Earnings"),
    "19": ("UI_COGS", "Cost of Goods Sold"),
    "20": ("UI_PURCHASE_RETURNS", "Purchase Returns"),
    "21": ("UI_PURCHASE_DISCOUNTS", "Purchase Discounts"),
    "22": ("UI_GOODS_SALES", "Goods Sales"),
    "23": ("UI_SALES_RETURNS", "Sales Returns"),
    "24": ("UI_SALES_DISCOUNTS", "Sales Discounts"),
    "25": ("UI_SERVICE_REVENUE", "Service Revenue"),
    "26": ("UI_SERVICE_PURCHASE_RETURNS", "Service Purchase Returns"),
    "27": ("UI_INVENTORY_SURPLUS_INCOME", "Inventory Surplus Income"),
    "28": ("UI_FREIGHT_INCOME", "Freight Income"),
    "29": ("UI_SERVICE_SALES_RETURNS", "Service Sales Returns"),
    "30": ("UI_SERVICE_PURCHASES", "Service Purchases"),
    "31": ("UI_FREIGHT_EXPENSE", "Freight Expense"),
    "32": ("UI_INVENTORY_SHORTAGE", "Inventory Shortage/Waste"),
    "33": ("UI_BANK_FEES", "Bank Fees"),
    "34": ("UI_INVENTORY_VARIANCE", "Inventory Variance Control"),
    "35": ("UI_INCOME_SUMMARY", "Income Summary"),
    "36": ("UI_FX_GAIN", "FX Gain"),
    "37": ("UI_FX_LOSS", "FX Loss"),
    "38": ("UI_INSTALLMENT_SALES_PROFIT", "Installment Sales Profit"),
    "39": ("UI_UNEARNED_INSTALLMENT_PROFIT", "Unearned Installment Profit"),
    "40": ("UI_INCOME_TAX_PROVISION", "Provision for Income Tax"),
    "41": ("UI_WIP_INVENTORY", "Work in Process Inventory"),
    "42": ("UI_SALARIES_PAYABLE", "Salaries Payable"),
    "43": ("UI_MOH_PAYABLE", "Manufacturing Overhead Payable"),
}

ACCOUNT_TYPE_FA: dict[str, str] = {
    "UI_ACCOUNTING": "حسابداری",
    "UI_BANK": "بانک",
    "UI_CASH_REGISTER": "صندوق",
    "UI_CASH": "نقد",
    "UI_PETTY_CASH": "تنخواه",
    "UI_CHECK": "چک",
    "UI_PERSON": "شخص",
    "UI_PRODUCT": "کالا",
    "UI_ACCT_OTHER": "سایر",
    "UI_ACCT_RECEIVABLE": "حساب‌های دریافتنی",
    "UI_NOTES_RECEIVABLE": "اسناد دریافتنی",
    "UI_NOTES_IN_COLLECTION": "اسناد در جریان وصول",
    "UI_INVENTORY": "موجودی کالا",
    "UI_INPUT_VAT": "مالیات ارزش افزوده خرید",
    "UI_ACCT_PAYABLE": "حساب‌های پرداختنی",
    "UI_NOTES_PAYABLE": "اسناد پرداختنی",
    "UI_OUTPUT_VAT": "مالیات ارزش افزوده فروش",
    "UI_INCOME_TAX_PAYABLE": "مالیات بر درآمد پرداختنی",
    "UI_INITIAL_CAPITAL": "سرمایه اولیه",
    "UI_CAPITAL_CHANGE": "افزایش/کاهش سرمایه",
    "UI_LEGAL_RESERVE": "اندوخته قانونی",
    "UI_DRAWINGS": "برداشت‌ها",
    "UI_PROFIT_LOSS_SHARE": "سهم سود و زیان",
    "UI_RETAINED_EARNINGS": "سود و زیان انباشته",
    "UI_COGS": "بهای تمام‌شده کالای فروش‌رفته",
    "UI_PURCHASE_RETURNS": "برگشت از خرید",
    "UI_PURCHASE_DISCOUNTS": "تخفیفات نقدی خرید",
    "UI_GOODS_SALES": "فروش کالا",
    "UI_SALES_RETURNS": "برگشت از فروش",
    "UI_SALES_DISCOUNTS": "تخفیفات نقدی فروش",
    "UI_SERVICE_REVENUE": "درآمد فروش خدمات",
    "UI_SERVICE_PURCHASE_RETURNS": "برگشت از خرید خدمات",
    "UI_INVENTORY_SURPLUS_INCOME": "درآمد اضافه کالا",
    "UI_FREIGHT_INCOME": "درآمد حمل کالا",
    "UI_SERVICE_SALES_RETURNS": "برگشت از فروش خدمات",
    "UI_SERVICE_PURCHASES": "خرید خدمات",
    "UI_FREIGHT_EXPENSE": "هزینه حمل کالا",
    "UI_INVENTORY_SHORTAGE": "هزینه کسری و ضایعات کالا",
    "UI_BANK_FEES": "کارمزد خدمات بانکی",
    "UI_INVENTORY_VARIANCE": "کنترل کسری/اضافه کالا",
    "UI_INCOME_SUMMARY": "خلاصه سود و زیان",
    "UI_FX_GAIN": "درآمد تسعیر ارز",
    "UI_FX_LOSS": "هزینه تسعیر ارز",
    "UI_INSTALLMENT_SALES_PROFIT": "سود فروش اقساطی",
    "UI_UNEARNED_INSTALLMENT_PROFIT": "سود تحقق‌نیافته فروش اقساطی",
    "UI_INCOME_TAX_PROVISION": "ذخیره مالیات بر درآمد پرداختنی",
    "UI_WIP_INVENTORY": "موجودی کالای در جریان ساخت",
    "UI_SALARIES_PAYABLE": "حقوق پرداختنی",
    "UI_MOH_PAYABLE": "سربار ساخت پرداختنی",
}

TRIAL_BALANCE_HEADERS: list[tuple[str, str]] = [
    ("UI_ACCOUNT_CODE", "Account Code"),
    ("UI_ACCOUNT_NAME", "Account Name"),
    ("UI_ACCOUNT_TYPE", "Account Type"),
    ("UI_OPENING_DEBIT", "Opening Debit"),
    ("UI_OPENING_CREDIT", "Opening Credit"),
    ("UI_PERIOD_DEBIT", "Period Debit"),
    ("UI_PERIOD_CREDIT", "Period Credit"),
    ("UI_CLOSING_DEBIT", "Closing Debit"),
    ("UI_CLOSING_CREDIT", "Closing Credit"),
]

TRIAL_BALANCE_HEADERS_FA: dict[str, str] = {
    "UI_ACCOUNT_CODE": "کد حساب",
    "UI_ACCOUNT_NAME": "نام حساب",
    "UI_ACCOUNT_TYPE": "نوع حساب",
    "UI_OPENING_DEBIT": "مانده ابتدای دوره (بدهکار)",
    "UI_OPENING_CREDIT": "مانده ابتدای دوره (بستانکار)",
    "UI_PERIOD_DEBIT": "جمع بدهکار دوره",
    "UI_PERIOD_CREDIT": "جمع بستانکار دوره",
    "UI_CLOSING_DEBIT": "مانده انتهای دوره (بدهکار)",
    "UI_CLOSING_CREDIT": "مانده انتهای دوره (بستانکار)",
}


def account_type_label(tr: Translator, raw_value: Any) -> str:
    if raw_value is None:
        return ""
    key = str(raw_value).strip()
    if not key:
        return ""
    item = ACCOUNT_TYPE_KEYS.get(key)
    if item is None:
        return key
    msgid, default = item
    return tr.t(msgid, default=default)


def trial_balance_headers(tr: Translator) -> list[str]:
    return [tr.t(msgid, default=default) for msgid, default in TRIAL_BALANCE_HEADERS]
