"""Insertable bindings for the block studio, based on the PDF template contexts.

Paths and types are independent of /schema sample values. A table can read one
collection per block, including a collection inside an object, but not inside
another collection. The legacy schema keys remain a separate HTML-editor API.
"""

_GROUPS = {
    "document": ("مشخصات سند", "Document"),
    "business": ("کسب‌وکار", "Business"),
    "buyer": ("خریدار", "Buyer"),
    "seller": ("فروشنده", "Seller"),
    "lines": ("اقلام کالا و خدمت", "Goods and services"),
    "product_details": ("جزئیات ثبت‌شدهٔ کالا", "Recorded product details"),
    "accounts": ("ردیف‌های حساب", "Account entries"),
    "people": ("ردیف‌های اشخاص", "Counterparty entries"),
    "items": ("ردیف‌های فهرست", "List entries"),
    "totals": ("جمع‌بندی", "Totals"),
    "discount": ("تخفیف", "Discount"),
    "tax": ("مالیات", "Tax"),
    "adjustments": ("اضافات و کسورات", "Adjustments"),
    "payments": ("پرداخت‌ها و مانده", "Payments and balance"),
    "installments": ("اقساط", "Installments"),
    "currency": ("ارز", "Currency"),
    "images": ("تصاویر چاپ", "Print images"),
    "footer": ("پاورقی و چاپ", "Footer and print"),
    "sender": ("فرستنده", "Sender"),
    "receiver": ("گیرنده", "Recipient"),
    "delivery": ("ارسال و انبار", "Delivery and warehouse"),
}


def _fields(group, definitions, *, prefix="", collection=None):
    """Build wire entries from explicit path, kind, titles and descriptions."""
    group_fa, group_en = _GROUPS[group]
    result = []
    for line in definitions.strip().splitlines():
        key, kind, fa, en, description_fa, description_en = line.strip().split("|")
        path = f"{prefix}.{key}" if prefix else key
        result.append({
            "id": f"{collection}[].{path}" if collection else path,
            "path": path,
            "type": kind,
            "group": group,
            "group_fa": group_fa,
            "group_en": group_en,
            "title_fa": fa,
            "title_en": en,
            "description_fa": description_fa,
            "description_en": description_en,
            **({"collection": collection} if collection else {}),
        })
    return result


# Shared vocabulary only applies where the corresponding PDF context exposes it.
_COMMON_DOCUMENT = """
code|text|شماره سند|Document number|شماره ثبت‌شده برای شناسایی سند|Number recorded for identifying the document
document_type|text|کد نوع سند|Document type code|کد قراردادی نوع عملیات سند|System code for the document operation
document_type_name|text|نوع سند|Document type|عنوان خوانای نوع عملیات ثبت‌شده|Display name of the recorded operation
document_date|date|تاریخ سند|Document date|تاریخ ثبت‌شده برای خود سند|Date recorded for the document
registered_at|date|زمان ثبت|Registered at|زمان ثبت سند در حسابیکس|When the document was registered in Hesabix
created_at|date|زمان ایجاد|Created at|زمان ایجاد رکورد سند|When the document record was created
updated_at|date|آخرین ویرایش|Last updated|زمان آخرین به‌روزرسانی رکورد سند|When the record was last updated
description|text|شرح سند|Description|شرح ثبت‌شده برای سند، در صورت ثبت|Description recorded for the document, if present
project_name|text|نام پروژه|Project name|نام پروژهٔ مرتبط با سند، در صورت تخصیص|Name of the project assigned to the document, if any
created_by_name|text|ثبت‌کننده|Created by|نام کاربری که سند را ثبت کرده است|Display name of the person who recorded the document
is_proforma|boolean|پیش‌نویس سند|Provisional document|نشان می‌دهد سند با پرچم پیش‌نویس ثبت شده است|Whether the document carries the provisional flag
fiscal_year_title|text|سال مالی|Fiscal year|عنوان سال مالی مربوط به سند|Display title of the document's fiscal year
document_date_formatted|date|تاریخ نمایشی سند|Formatted document date|تاریخ سند مطابق تقویم و قالب خروجی|Document date in the export calendar and format
registered_at_formatted|date|زمان نمایشی ثبت|Formatted registration time|زمان ثبت مطابق تقویم و قالب خروجی|Registration time in the export calendar and format
created_at_formatted|date|زمان نمایشی ایجاد|Formatted creation time|زمان ایجاد مطابق تقویم و قالب خروجی|Creation time in the export calendar and format
updated_at_formatted|date|زمان نمایشی ویرایش|Formatted update time|آخرین زمان ویرایش مطابق تقویم خروجی|Last update time in the export calendar and format
"""
_CURRENCY = """
currency_code|text|کد ارز سند|Document currency code|کد ارز ثبت‌شده برای مبلغ‌های سند|Code of the currency used for document amounts
currency_title|text|عنوان ارز سند|Document currency title|عنوان نمایشی ارز ثبت‌شده برای سند|Display title of the recorded currency
currency_name|text|نام ارز سند|Document currency name|نام ارز سند در اطلاعات ثبت‌شده|Name of the recorded document currency
currency_symbol|text|نماد ارز سند|Document currency symbol|نماد ارز همراه مبلغ‌های سند، در صورت تعریف|Currency symbol used with document amounts, if defined
"""
_REPORT_TIME = _fields("footer", """
generated_at|date|زمان تهیه خروجی|Generated at|زمان ساخت خروجی در مسیر چاپ|When the print output was generated
is_fa|boolean|متن فارسی خروجی|Persian output|نشان می‌دهد مسیر چاپ متن فارسی تولید می‌کند|Whether the print endpoint is producing Persian output
""")
_REPORT = _fields("document", """
title_text|text|عنوان گزارش|Report title|عنوانی که مسیر چاپ برای این گزارش ساخته است|Title supplied by the print endpoint for this report
""") + _fields("business", """
business_name|text|نام کسب‌وکار|Business name|نام کسب‌وکار صاحب سند یا گزارش|Name of the business that owns the document or report
""") + _REPORT_TIME
_IMAGES = """
business_logo_data_uri|image|لوگوی کسب‌وکار|Business logo|تصویر لوگوی مجاز کسب‌وکار برای چاپ|Business logo image available to the print endpoint
business_stamp_data_uri|image|مهر کسب‌وکار|Business stamp|تصویر مهر در صورت ثبت و اجازهٔ نمایش چاپ|Stamp image when configured and visible in print
owner_signature_data_uri|image|امضای مالک|Owner signature|تصویر امضای مالک در صورت ثبت و اجازهٔ نمایش چاپ|Owner signature image when configured and visible in print
"""
_STAMP = _fields("images", """
stamp_scale_percent|number|درصد مقیاس مهر|Stamp scale percent|درصد مقیاس چاپ مهر در تنظیمات سند|Scale percentage configured for the printed stamp
signature_scale_percent|number|درصد مقیاس امضا|Signature scale percent|درصد مقیاس چاپ امضا در تنظیمات سند|Scale percentage configured for the printed signature
stamp_max_width_px|number|حداکثر عرض مهر|Maximum stamp width|حداکثر عرض چاپ مهر به پیکسل|Maximum width of the printed stamp in pixels
signature_max_width_px|number|حداکثر عرض امضا|Maximum signature width|حداکثر عرض چاپ امضا به پیکسل|Maximum width of the printed signature in pixels
""")


def _select(group, definitions, keys, **location):
    available = {line.strip().split("|", 1)[0]: line for line in definitions.strip().splitlines()}
    return _fields(group, "\n".join(available[key] for key in keys.split()), **location)


_PARTY = """
name|text|نام|Name|نام نمایشی ثبت‌شدهٔ {fa} در این سند|Display name recorded for the {en} on this document
address|text|آدرس|Address|نشانی ثبت‌شدهٔ {fa} این فاکتور، در صورت ثبت|Registered address of the {en} on this invoice, if provided
mobile|text|موبایل|Mobile|شمارهٔ همراه ثبت‌شدهٔ {fa}|Mobile number recorded for the {en}
phone|text|تلفن|Telephone|شمارهٔ تلفن ثبت‌شدهٔ {fa}|Telephone number recorded for the {en}
postal_code|text|کد پستی|Postal code|کد پستی نشانی ثبت‌شدهٔ {fa}|Postal code of the {en}'s registered address
economic_id|text|شناسه اقتصادی|Economic ID|شناسهٔ اقتصادی ثبت‌شدهٔ {fa}|Economic identifier recorded for the {en}
economic_code|text|کد اقتصادی|Economic code|شمارهٔ اقتصادی قابل چاپ {fa}|Printable economic code of the {en}
national_id|text|شناسه ملی|National ID|شناسهٔ ملی یا کد ملی ثبت‌شدهٔ {fa}|National identifier recorded for the {en}
registration_number|text|شماره ثبت|Registration number|شمارهٔ ثبت شخص حقوقی {fa}، در صورت ثبت|Registration number of the {en}, if provided
national_code|text|کد ملی|National code|کد ملی طرف‌حساب وقتی نقش {fa} را دارد|National code of the counterparty acting as {en}
code|text|کد طرف‌حساب|Counterparty code|کد پروندهٔ طرف‌حساب وقتی نقش {fa} را دارد|Account record code of the counterparty acting as {en}
name_prefix|text|پیشوند نام|Name prefix|پیشوند نام طرف‌حساب وقتی نقش {fa} را دارد|Name prefix of the counterparty acting as {en}
legal_entity_type|text|کد نوع شخصیت|Entity type code|کد حقیقی یا حقوقی بودن طرف‌حساب در نقش {fa}|Entity type code of the counterparty acting as {en}
legal_entity_type_label|text|نوع شخصیت|Entity type|عنوان حقیقی یا حقوقی بودن طرف‌حساب در نقش {fa}|Display label for the entity type of the {en}
id|number|شناسه طرف‌حساب|Counterparty ID|شناسهٔ طرف‌حساب وقتی نقش {fa} را دارد|Record ID of the counterparty acting as {en}
"""


def _invoice_party(group, *, person):
    role_fa, role_en = _GROUPS[group]
    keys = "name address mobile phone postal_code economic_id economic_code national_id registration_number"
    if person:
        keys += " national_code code name_prefix legal_entity_type legal_entity_type_label id"
    fields = _select(group, _PARTY, keys, prefix=group)
    for field in fields:
        field["title_fa"] += f" {role_fa}"
        field["title_en"] = f"{role_en} {field['title_en'].lower()}"
        field["description_fa"] = field["description_fa"].format(fa=role_fa)
        field["description_en"] = field["description_en"].format(en=role_en.lower())
        if field["id"] == "buyer.address":
            field["description_fa"] = "نشانی ثبت‌شدهٔ طرف‌حساب این فاکتور، در صورت ثبت"
    return fields


_INVOICE_ATTRIBUTES = """
code|text|شماره فاکتور|Invoice number|شمارهٔ ثبت‌شدهٔ فاکتور|Recorded number of this invoice
title|text|عنوان فاکتور|Invoice title|عنوانی که چاپ برای فاکتور نشان می‌دهد|Display title used when printing the invoice
issue_date|date|تاریخ صدور|Issue date|تاریخ فاکتور در تقویم انتخاب‌شدهٔ چاپ|Invoice date in the calendar selected for print
invoice_type_name|text|نوع فاکتور|Invoice type|عنوان نوع فاکتور، مانند فروش یا برگشت|Display type such as sale or return
is_proforma|boolean|پیش‌فاکتور|Pro forma invoice|نشان می‌دهد سند پیش‌فاکتور است|Whether this document is a pro forma invoice
is_installment_sale|boolean|فروش اقساطی|Installment sale|نشان می‌دهد فاکتور طرح اقساط دارد|Whether the invoice has an installment plan
tags_display|text|برچسب‌های فاکتور|Invoice tags|متن آمادهٔ نمایش برچسب‌های این فاکتور|Display text of the invoice tags
"""
_INVOICE_LINES = """
product_code|text|کد کالا یا خدمت|Item or service code|کد ثبت‌شده برای کالا یا خدمت در این ردیف فاکتور|Recorded code of the item or service on this invoice line
product_name|text|نام کالا یا خدمت|Item or service name|نام کالا یا خدمت ثبت‌شده در این ردیف فاکتور|Name of the item or service recorded on this invoice line
description|text|شرح ردیف کالا یا خدمت|Item or service description|شرح ثبت‌شده برای کالا یا خدمت در این ردیف، در صورت ثبت|Description recorded on this item or service line, if present
quantity|number|تعداد ردیف|Quantity|تعداد عددی این ردیف فاکتور|Numeric quantity on this invoice line
quantity_display|text|تعداد نمایشی|Formatted quantity|تعداد آمادهٔ نمایش با قالب واحد این ردیف|Display-ready quantity for the unit on this line
unit_display|text|واحد نمایشی|Printed unit|نام واحد کالا یا خدمت در این ردیف|Display unit for this item or service line
unit_price|number|قیمت واحد|Unit price|قیمت یک واحد کالا یا خدمت در ردیف فاکتور|Price of one unit of the item or service on this line
discount|number|مبلغ تخفیف ردیف|Line discount amount|تخفیف محاسبه‌شده برای این ردیف در چاپ|Discount calculated for this line by the print context
discount_type|text|نوع تخفیف ردیف|Line discount type|نوع تخفیف ثبت‌شدهٔ ردیف، درصدی یا مبلغی|Recorded kind of line discount, percentage or amount
discount_value|number|مقدار تخفیف ردیف|Line discount value|مقدار تخفیف طبق نوع تخفیف همان ردیف|Discount value in the units of the recorded discount type
discount_display|text|تخفیف نمایشی ردیف|Formatted line discount|متن آمادهٔ نمایش تخفیف ردیف در چاپ|Display-ready line discount from the print context
amount_before_discount|number|مبلغ ردیف پیش از تخفیف|Line amount before discount|مبلغ ردیف پیش از کسر تخفیف|Amount of this line before the discount
amount_before_tax|number|مبلغ ردیف پیش از مالیات|Line amount before tax|مبلغ ردیف پس از تخفیف و پیش از مالیات|Amount of this line after discount and before tax
tax_amount|number|مالیات ردیف|Line tax amount|مبلغ مالیات تعلق‌گرفته به ردیف|Tax charged on this line
line_total|number|مبلغ سطر|Line amount|مبلغ نهایی قابل نمایش برای این ردیف فاکتور|Final printable amount on this invoice line
attributes_display|text|ویژگی‌های نمایشی ردیف|Printed line attributes|خلاصهٔ آمادهٔ نمایش ویژگی‌های سفارشی ردیف|Display-ready summary of custom attributes on the line
"""
_INVOICE_TOTALS = """
subtotal|number|جمع اولیه|Subtotal|جمع اولیهٔ فاکتور از دادهٔ مسیر چاپ|Initial invoice subtotal from the print context
amount_before_discount_and_tax|number|جمع پیش از تخفیف و مالیات|Total before discount and tax|مبلغ فاکتور پیش از اعمال تخفیف و مالیات|Invoice amount before applying discounts and tax
amount_without_tax|number|جمع بدون مالیات|Total before tax|مبلغ فاکتور پس از تخفیف و پیش از مالیات|Invoice amount after discounts and before tax
payable_total|number|قابل پرداخت پیش از تعدیلات|Payable before adjustments|مبلغ فاکتور پیش از اعمال اضافات و کسورات چاپ|Payable amount before print adjustments
final_payable_total|number|جمع نهایی قابل پرداخت|Final payable total|مبلغ نهایی فاکتور پس از اعمال تعدیلات چاپ|Final invoice amount after print adjustments
"""
_INVOICE_DISCOUNT = """
discount_total|number|جمع تخفیف|Total discount|مجموع مبلغ تخفیف‌های فاکتور|Combined discount amount on the invoice
line_discount_total|number|جمع تخفیف سطری|Total line discounts|مجموع تخفیف‌های ثبت‌شده بر ردیف‌های فاکتور|Combined discount amount from the invoice lines
global_discount_amount|number|مبلغ تخفیف کلی|Invoice-wide discount amount|مبلغ تخفیف اعمال‌شده بر کل فاکتور|Discount amount applied to the invoice as a whole
global_discount_type|text|نوع تخفیف کلی|Invoice-wide discount type|نوع تخفیف کل فاکتور در دادهٔ چاپ|Kind of invoice-wide discount used by print
global_discount_value|number|مقدار تخفیف کلی|Invoice-wide discount value|مقدار ثبت‌شده مطابق نوع تخفیف کلی|Recorded value in the units of the invoice-wide discount type
global_discount_display|text|تخفیف کلی نمایشی|Formatted invoice-wide discount|متن آمادهٔ نمایش تخفیف کلی فاکتور|Display-ready invoice-wide discount
discount_summary_display|text|خلاصهٔ نمایشی تخفیف|Formatted discount summary|متن خلاصهٔ تخفیف در جمع‌بندی چاپ|Display-ready total discount in the print summary
discount_summary_label|text|عنوان خلاصهٔ تخفیف|Discount summary label|عنوانی که چاپ برای خلاصهٔ تخفیف می‌سازد|Label supplied by print for the discount summary
discount_line_label|text|عنوان تخفیف سطری|Line discounts label|عنوان چاپی بخش تخفیف‌های سطری|Print label for the line discounts section
discount_global_label|text|عنوان تخفیف کلی|Invoice-wide discount label|عنوان چاپی تخفیف کل فاکتور|Print label for invoice-wide discount
has_global_discount|boolean|وجود تخفیف کلی|Has invoice-wide discount|نشان می‌دهد برای کل فاکتور تخفیف ثبت شده است|Whether an invoice-wide discount is present
show_discount_breakdown|boolean|تفکیک تخفیف|Show discount breakdown|تنظیم نمایش جداگانهٔ نوع‌های تخفیف در چاپ|Whether print is configured to show separate discount types
"""
_PAYMENTS = """
code|text|شماره سند پرداخت|Payment document number|شمارهٔ سند دریافت یا پرداخت مرتبط با فاکتور|Number of the receipt or payment linked to the invoice
document_type|text|کد نوع پرداخت|Payment type code|کد نوع سند مرتبط، دریافت یا پرداخت|Type code of the linked receipt or payment
document_type_name|text|نوع پرداخت|Payment type|عنوان نوع سند مالی مرتبط با فاکتور|Display type of the financial document linked to the invoice
date|date|تاریخ پرداخت|Payment date|تاریخ نمایشی دریافت یا پرداخت مرتبط|Display date of the linked receipt or payment
total_amount|number|مبلغ پرداخت|Payment amount|مبلغ کل سند دریافت یا پرداخت مرتبط با فاکتور|Total amount of the receipt or payment linked to the invoice
currency_symbol|text|نماد ارز پرداخت|Payment currency symbol|نماد ارز سند دریافت یا پرداخت مرتبط|Currency symbol of the linked receipt or payment
methods|text|روش‌های پرداخت|Payment methods|نام روش‌های ثبت‌شده در این سند پرداخت|Names of the methods recorded for this payment
description|text|شرح پرداخت|Payment description|شرح ثبت‌شده در سند دریافت یا پرداخت|Description recorded on the receipt or payment
fx_display.settles_amount|number|مبلغ تسویه|Settlement amount|مبلغ تسویهٔ فاکتور در پرداخت بین‌ارزی|Invoice amount settled by the cross-currency payment
fx_display.settles_unit|text|واحد ارز تسویه|Settlement currency|واحد ارز مبلغ تسویه در پرداخت بین‌ارزی|Currency unit of the cross-currency settlement amount
fx_display.payment_amount|number|مبلغ در ارز پرداخت|Amount in payment currency|مبلغ واقعی دریافت یا پرداخت در ارز سند مالی|Actual amount received or paid in the payment currency
fx_display.payment_unit|text|واحد ارز پرداخت|Payment currency|واحد ارزی که پرداخت با آن ثبت شده است|Currency unit used to record the payment
fx_display.rate|number|نرخ تبدیل پرداخت|Payment exchange rate|نرخ استفاده‌شده برای تسویهٔ بین‌ارزی|Rate used in the cross-currency settlement
fx_display.base_unit|text|واحد ارز پایهٔ پرداخت|Payment base currency|واحد ارز پایه در اطلاعات پرداخت بین‌ارزی|Base currency unit of the cross-currency payment data
"""

_ADJUSTMENTS = """
kind|text|کد نوع تعدیل|Adjustment type code|کد مشخص‌کنندهٔ اضافه یا کسر|Code identifying an addition or deduction
kind_label|text|نوع تعدیل|Adjustment type|عنوان چاپی اضافه یا کسر|Printed label for an addition or deduction
amount|number|مبلغ تعدیل|Adjustment amount|مبلغ این اضافه یا کسر پیش از مالیات|Amount of this addition or deduction before tax
tax_rate|number|نرخ مالیات تعدیل|Adjustment tax rate|نرخ مالیات ثبت‌شده برای تعدیل|Tax rate recorded for this adjustment
tax_amount|number|مالیات تعدیل|Adjustment tax|مالیات مبلغ اضافه یا کسر|Tax amount on this addition or deduction
total|number|جمع تعدیل با مالیات|Adjustment total|مبلغ این تعدیل همراه مالیات|Total adjustment amount including tax
signed_amount|number|مبلغ علامت‌دار تعدیل|Signed adjustment amount|مبلغ تعدیل با علامت مثبت اضافه یا منفی کسر|Adjustment amount signed for additions or deductions
signed_tax|number|مالیات علامت‌دار تعدیل|Signed adjustment tax|مبلغ مالیات با علامت متناظر تعدیل|Adjustment tax signed for additions or deductions
signed_total|number|جمع علامت‌دار تعدیل|Signed adjustment total|جمع این تعدیل با مالیات و علامت آن|Adjustment total including tax and its sign
account_name|text|نام حساب تعدیل|Adjustment account|نام حساب منتسب به این تعدیل|Name of the account assigned to the adjustment
account_code|text|کد حساب تعدیل|Adjustment account code|کد حساب منتسب به این تعدیل|Code of the account assigned to the adjustment
description|text|شرح تعدیل|Adjustment description|شرح ثبت‌شده برای این اضافه یا کسر|Description recorded for the addition or deduction
"""
_INSTALLMENT_PLAN = """
method|text|روش اقساط|Installment method|روش ثبت‌شده برای طرح اقساط فاکتور|Method recorded for the invoice installment plan
down_payment|number|پیش‌پرداخت|Down payment|مبلغ پیش‌پرداخت طرح اقساط|Down payment amount of the installment plan
num_installments|number|تعداد اقساط|Installment count|تعداد قسط‌های طرح این فاکتور|Number of installments configured for the invoice
first_due_date|date|اولین سررسید|First due date|تاریخ اولین سررسید ثبت‌شده برای طرح|First due date recorded for the plan
period_days|number|فاصلهٔ اقساط|Days between installments|تعداد روزهای بین سررسیدهای طرح|Number of days between scheduled due dates
principal_total|number|جمع اصل اقساط|Total principal|مجموع اصل طرح اقساط|Combined principal of the installment plan
interest_total|number|جمع بهرهٔ اقساط|Total interest|مجموع بهرهٔ طرح اقساط|Combined interest of the installment plan
remaining_total|number|ماندهٔ اقساط|Remaining installment total|جمع مبلغ باقی‌ماندهٔ طرح اقساط|Total outstanding amount on the installment plan
"""
_INSTALLMENT_ROWS = """
seq|number|شماره قسط|Installment number|شمارهٔ ترتیبی قسط در برنامهٔ پرداخت|Sequence number in the payment schedule
due_date|date|سررسید قسط|Installment due date|تاریخ سررسید ثبت‌شده برای این قسط|Recorded due date for this installment
due_date_display|date|سررسید نمایشی|Formatted installment due date|سررسید این قسط در تقویم چاپ|Due date of this installment in the print calendar
principal|number|اصل قسط|Installment principal|سهم اصل بدهی این قسط|Principal portion of this installment
interest|number|بهرهٔ قسط|Installment interest|سهم بهرهٔ این قسط|Interest portion of this installment
total|number|مبلغ قسط|Installment amount|جمع اصل و بهرهٔ این قسط|Total principal and interest on this installment
status|text|وضعیت قسط|Installment status|وضعیت ثبت‌شدهٔ قسط در برنامهٔ پرداخت|Recorded status of this scheduled installment
paid_amount|number|مبلغ پرداخت‌شدهٔ قسط|Installment paid amount|مبلغی که برای همین قسط پرداخت شده است|Amount already paid toward this installment
remaining|number|ماندهٔ قسط|Installment balance|مبلغ قابل پرداخت باقی‌ماندهٔ این قسط|Remaining amount payable on this installment
"""
_BASE_CURRENCY = """
code|text|کد ارز پایه|Base currency code|کد ارز پایهٔ کسب‌وکار در اطلاعات چاپ|Base currency code from the print context
title|text|عنوان ارز پایه|Base currency name|عنوان ارز پایهٔ کسب‌وکار|Display name of the business base currency
symbol|text|نماد ارز پایه|Base currency symbol|نماد ارز پایه برای نمایش مبالغ تبدیل‌شده|Base currency symbol for converted amounts
decimal_places|number|اعشار ارز پایه|Base currency decimals|تعداد رقم اعشاری که برای ارز پایه تعریف شده است|Number of decimal places configured for the base currency
"""


def _fx(prefix, collection=None):
    fields = []
    for key, fa, en in (("foreign", "ارز سند", "document currency"), ("base", "ارز پایه", "base currency")):
        fields.extend(_fields("currency", f"""
gross|number|ناخالص در {fa}|Gross in {en}|مبلغ ناخالص در {fa} از جمع‌های دوارزی|Gross total in {en} from the currency breakdown
discount|number|تخفیف در {fa}|Discount in {en}|جمع تخفیف در {fa} از جمع‌های دوارزی|Total discount in {en} from the currency breakdown
tax|number|مالیات در {fa}|Tax in {en}|جمع مالیات در {fa} از جمع‌های دوارزی|Total tax in {en} from the currency breakdown
net|number|خالص در {fa}|Net in {en}|مبلغ خالص در {fa} از جمع‌های دوارزی|Net total in {en} from the currency breakdown
adjustments_net|number|تعدیلات در {fa}|Adjustments in {en}|جمع علامت‌دار تعدیلات در {fa}|Signed adjustments total in {en}
adjustments_tax|number|مالیات تعدیلات در {fa}|Adjustment tax in {en}|جمع علامت‌دار مالیات تعدیلات در {fa}|Signed adjustment tax total in {en}
payable|number|قابل پرداخت در {fa}|Payable in {en}|مبلغ نهایی قابل پرداخت در {fa}|Final amount payable in {en}
""", prefix=f"{prefix}.{key}", collection=collection))
    return fields + _fields("currency", """
base.rate|number|نرخ تبدیل به ارز پایه|Base currency conversion rate|نرخ تبدیل مبلغ سند به ارز پایه در جمع‌بندی|Rate used to convert document amounts to base currency
base.rate_source|text|منشأ نرخ تبدیل|Exchange rate source|منشأ نرخ برای تبدیل بین ارز سند و ارز پایه|Source of the rate used to convert into base currency
is_foreign_currency|boolean|ارز خارجی|Foreign currency|نشان می‌دهد ارز سند با ارز پایه تفاوت دارد|Whether the document currency differs from the base currency
show_dual|boolean|نمایش دوارزی|Dual currency display|نشان می‌دهد دادهٔ چاپ می‌تواند جمع‌ها را با دو ارز نشان دهد|Whether the print context can show totals in both currencies
""", prefix=prefix, collection=collection)


_TAX = """
tax_status|text|وضعیت مالیاتی|Tax status|وضعیت مالیاتی ثبت‌شده برای فاکتور|Tax status recorded for the invoice
tax_moadian_taxid|text|شناسه مالیاتی فاکتور|Invoice tax identifier|شناسهٔ مالیاتی ثبت‌شده برای فاکتور در سامانه مؤدیان|Invoice tax identifier recorded for the tax authority
tax_tracking_code|text|کد پیگیری مالیاتی|Tax tracking code|کد پیگیری ثبت‌شدهٔ ارسال مالیاتی|Tracking code recorded for the tax submission
reference_tax_id|text|شناسه مالیاتی مرجع|Reference tax identifier|شناسهٔ مالیاتی سند مرجع در صورت ارتباط|Tax identifier of the reference invoice, when linked
tax_cancelled_in_modian|boolean|ابطال مالیاتی|Tax cancellation|نشان می‌دهد فاکتور در سامانهٔ مالیاتی ابطال شده است|Whether the invoice was cancelled in the tax system
tax_cancelled_at|date|زمان ابطال مالیاتی|Tax cancellation time|زمان ثبت ابطال مالیاتی فاکتور، در صورت ابطال|Time of invoice cancellation in the tax system, if cancelled
"""

_INVOICE_DETAIL = (
    _REPORT_TIME
    + _fields("business", """
business_name|text|نام کسب‌وکار|Business name|نام صاحب فاکتور در مسیر چاپ|Name of the business that owns this invoice
business_id|number|شناسه کسب‌وکار|Business identifier|شناسهٔ کسب‌وکار صاحب فاکتور|Identifier of the business that owns this invoice
""")
    + _invoice_party("buyer", person=True)
    + _invoice_party("seller", person=True)
    + _invoice_party("business", person=False)
    + _fields("document", _INVOICE_ATTRIBUTES, prefix="invoice")
    + _select("document", _COMMON_DOCUMENT, "document_type document_date registered_at created_at updated_at description project_name created_by_name", prefix="invoice")
    + _fields("document", """
invoice_date_jalali|date|تاریخ شمسی فاکتور|Jalali invoice date|تاریخ فاکتور در تقویم شمسی|Date of the invoice in the Jalali calendar
invoice_date_gregorian|date|تاریخ میلادی فاکتور|Gregorian invoice date|تاریخ فاکتور در تقویم میلادی|Date of the invoice in the Gregorian calendar
""")
    + _fields("lines", _INVOICE_LINES, collection="lines")
    + _select("product_details", _INVOICE_LINES, "product_code product_name description quantity unit_price line_total tax_amount", collection="invoice.product_lines")
    + _fields("product_details", """
product_main_unit|text|واحد اصلی کالا|Main product unit|عنوان واحد اصلی ثبت‌شده برای کالا یا خدمت|Recorded main unit of the product or service
product_secondary_unit|text|واحد فرعی کالا|Secondary product unit|عنوان واحد فرعی ثبت‌شده برای کالا یا خدمت|Recorded secondary unit of the product or service
product_tax_code|text|شناسه مالیاتی کالا|Item tax identifier|شناسهٔ مالیاتی ثبت‌شده برای کالا یا خدمت|Tax identifier recorded for the product or service
product_tax_unit_id|text|شناسه واحد مالیاتی کالا|Item tax unit identifier|شناسهٔ واحد مورد استفاده برای گزارش مالیاتی کالا|Unit identifier used in tax reporting for the product
line_discount|number|تخفیف ثبت‌شدهٔ ردیف|Recorded line discount|مبلغ تخفیف ذخیره‌شده برای این قلم فاکتور|Discount amount recorded for this invoice item
""", collection="invoice.product_lines")
    + _fields("totals", _INVOICE_TOTALS, prefix="invoice")
    + _fields("discount", _INVOICE_DISCOUNT, prefix="invoice")
    + _fields("discount", """
has_line_discount|boolean|وجود تخفیف سطری|Has line discounts|نشان می‌دهد یکی از ردیف‌ها تخفیف دارد|Whether any invoice line carries a discount
show_line_discount_column|boolean|نمایش ستون تخفیف|Show line discount column|تنظیم نمایش ستون تخفیف در جدول چاپ|Whether print is configured to show the line discount column
show_line_amount_before_discount_column|boolean|نمایش ستون پیش از تخفیف|Show amount before discount column|تنظیم نمایش مبلغ پیش از تخفیف در جدول چاپ|Whether print shows the line amount before discounts
show_summary_discount|boolean|نمایش تخفیف در جمع‌بندی|Show discount summary|تنظیم نمایش جمع تخفیف در نسخهٔ چاپی|Whether print displays the combined discount in the summary
""")
    + _fields("tax", _TAX, prefix="invoice")
    + _fields("tax", """
invoice.tax_total|number|جمع مالیات|Total tax|مجموع مبلغ مالیات فاکتور|Combined tax amount on the invoice
has_line_tax|boolean|وجود مالیات سطری|Has line tax|نشان می‌دهد یکی از ردیف‌ها مالیات دارد|Whether any invoice line carries tax
show_line_tax_column|boolean|نمایش ستون مالیات|Show line tax column|تنظیم نمایش ستون مالیات در جدول چاپ|Whether print is configured to show the tax column
show_line_amount_before_tax_column|boolean|نمایش ستون پیش از مالیات|Show amount before tax column|تنظیم نمایش مبلغ بدون مالیات در جدول چاپ|Whether print shows the line amount without tax
show_summary_tax|boolean|نمایش مالیات در جمع‌بندی|Show tax summary|تنظیم نمایش جمع مالیات در چاپ|Whether print displays the combined tax in the summary
show_summary_amount_without_tax|boolean|نمایش مبلغ بدون مالیات|Show total before tax|تنظیم نمایش مبلغ بدون مالیات در جمع‌بندی چاپ|Whether print displays the untaxed amount in the summary
""")
    + _fields("adjustments", """
adjustments_net|number|خالص تعدیلات|Net adjustments|جمع علامت‌دار اضافات و کسورات پیش از مالیات|Signed total of additions and deductions before tax
adjustments_tax|number|خالص مالیات تعدیلات|Net adjustment tax|جمع علامت‌دار مالیات اضافات و کسورات|Signed total of addition and deduction taxes
adjustments_additions_total|number|جمع اضافات|Total additions|جمع مبلغ اضافه‌ها همراه مالیات|Combined additions including tax
adjustments_deductions_total|number|جمع کسورات|Total deductions|جمع مبلغ کسرها همراه مالیات|Combined deductions including tax
""", prefix="invoice")
    + _fields("adjustments", _ADJUSTMENTS, collection="invoice.invoice_adjustments")
    + _fields("payments", _PAYMENTS, collection="payments")
    + _fields("payments", """
current_balance|number|مانده فعلی طرف‌حساب|Current counterparty balance|ماندهٔ فعلی حساب طرف‌حساب در مسیر چاپ|Current balance of the counterparty's account
current_status|text|وضعیت مانده فعلی|Current balance status|وضعیت بدهکار، بستانکار یا تسویه برای ماندهٔ فعلی|Debit, credit or settled status of the current balance
potential_balance|number|مانده پس از فاکتور|Projected balance after invoice|ماندهٔ محاسبه‌شده با احتساب اثر همین فاکتور|Balance projected after applying this invoice
potential_status|text|وضعیت مانده پس از فاکتور|Projected balance status|وضعیت ماندهٔ محاسبه‌شده پس از اثر فاکتور|Status of the balance after applying this invoice
invoice_impact|number|اثر فاکتور بر مانده|Invoice impact on balance|مقدار اثر فاکتور بر ماندهٔ طرف‌حساب|Change this invoice makes to the counterparty balance
currency_symbol|text|نماد ارز مانده|Balance currency symbol|نماد ارزی که مانده در آن نمایش داده شده است|Currency symbol used to display the counterparty balance
""", prefix="customer_balance_info")
    + _fields("installments", _INSTALLMENT_PLAN, prefix="installment_plan.data")
    + _fields("installments", _INSTALLMENT_ROWS, collection="installment_plan.data.schedule")
    + _select("currency", _CURRENCY, "currency_code currency_title currency_name", prefix="invoice")
    + _fields("currency", """
currency.code|text|کد ارز چاپ|Print currency code|کد ارز در اطلاعات ارز چاپ فاکتور|Currency code from the invoice print currency details
currency.title|text|عنوان ارز چاپ|Print currency name|عنوان ارز در اطلاعات ارز چاپ فاکتور|Currency name from the invoice print currency details
currency.symbol|text|نماد ارز چاپ|Print currency symbol|نماد یا کد ارز که برای چاپ آماده شده است|Currency symbol or code prepared for printing
""", prefix="invoice")
    + _fields("currency", _BASE_CURRENCY, prefix="base_currency")
    + _fields("currency", _BASE_CURRENCY, prefix="invoice.base_currency")
    + _fx("invoice.fx_totals")
    + _fields("currency", """
is_multi_currency|boolean|کسب‌وکار چندارزی|Multi-currency business|نشان می‌دهد چاپ به اطلاعات چندارزی کسب‌وکار دسترسی دارد|Whether the business has multi-currency enabled for print
show_currency_symbol|boolean|نمایش نماد ارز|Show currency symbol|تنظیم نمایش نماد ارز کنار مبلغ‌ها در چاپ|Whether print is configured to show currency symbols
""")
    + _fields("images", _IMAGES)
    + _fields("images", """
invoice_verify_qr_data_uri|image|QR تأیید فاکتور|Invoice verification QR|تصویر رمز تأیید فاکتور، در صورت فعال بودن و تولید|Invoice verification image when enabled and generated
show_invoice_verify_qr|boolean|نمایش QR تأیید|Show verification QR|تنظیم نمایش رمز تأیید در چاپ فاکتور|Whether the invoice is configured to print a verification code
show_seller_signature_area|boolean|نمایش محل امضای فروشنده|Show seller signature area|تنظیم نمایش محل امضای فروشنده در چاپ|Whether the seller's signature area is displayed in print
show_buyer_signature_area|boolean|نمایش محل امضای خریدار|Show buyer signature area|تنظیم نمایش محل امضای خریدار در چاپ|Whether the buyer's signature area is displayed in print
""")
    + _STAMP
    + _fields("footer", """
invoice_footer_note|text|یادداشت پاورقی|Invoice footer note|متن پاورقی تنظیم‌شده برای نوع فاکتور|Footer note configured for the invoice type
issuer_name|text|صادرکننده فاکتور|Invoice issuer|نام صادرکننده‌ای که مسیر چاپ برای فاکتور می‌خواند|Name of the issuer supplied by the print context
show_footer_print_time|boolean|نمایش زمان چاپ|Show print time|تنظیم نمایش زمان تولید در پاورقی چاپ|Whether the footer is configured to show the print time
show_footer_preparer|boolean|نمایش تهیه‌کننده|Show preparer|تنظیم نمایش نام تهیه‌کننده در پاورقی چاپ|Whether the footer is configured to show the preparer
""")
)

_TOTALS = """
total_amount|number|مبلغ کل سند|Document total|جمع مبلغ ثبت‌شده در دادهٔ سند|Recorded total amount of the document
total_debit|number|جمع بدهکار|Total debit|جمع ستون بدهکار همهٔ ردیف‌های سند|Sum of debit amounts across the document entries
total_credit|number|جمع بستانکار|Total credit|جمع ستون بستانکار همهٔ ردیف‌های سند|Sum of credit amounts across the document entries
lines_count|number|تعداد ردیف سند|Entry count|تعداد ردیف‌های ثبت‌شدهٔ سند حسابداری|Number of recorded entries on the accounting document
person_lines_count|number|تعداد ردیف اشخاص|Counterparty entry count|تعداد ردیف‌های اشخاص در سند|Number of counterparty entries in the document
account_lines_count|number|تعداد ردیف حساب‌ها|Account entry count|تعداد ردیف‌های حساب در سند|Number of account entries in the document
"""
_ACCOUNT_ROWS = """
account_name|text|نام حساب|Account name|عنوان حساب ثبت‌شده برای ردیف|Name of the account recorded on this entry
account_code|text|کد حساب|Account code|کد حساب ثبت‌شده برای ردیف|Code of the account recorded on this entry
account_type|text|نوع حساب|Account type|کد نوع حسابی که ردیف به آن ثبت شده است|Type code of the account used in this entry
amount|number|مبلغ ردیف|Entry amount|مبلغ ثبت‌شدهٔ همین ردیف سند|Recorded amount of this document entry
debit|number|بدهکار|Debit|مبلغ بدهکار همین ردیف حساب|Debit amount on this account entry
credit|number|بستانکار|Credit|مبلغ بستانکار همین ردیف حساب|Credit amount on this account entry
quantity|number|تعداد ردیف|Entry quantity|تعداد ثبت‌شده برای ردیف سند، در صورت وجود|Quantity recorded on the entry, if supplied
description|text|شرح ردیف|Entry description|شرح ثبت‌شده برای همین ردیف|Description recorded for this entry
person_name|text|نام طرف‌حساب ردیف|Entry counterparty|نام طرف‌حساب ثبت‌شده در همین ردیف|Counterparty recorded on this entry
product_name|text|نام کالای ردیف|Entry product|نام کالا یا خدمت مرتبط با ردیف سند|Item or service associated with this entry
cash_register_name|text|نام صندوق|Cash register|نام صندوق مرتبط با ردیف سند|Cash register associated with this entry
petty_cash_name|text|نام تنخواه|Petty cash|نام تنخواه مرتبط با ردیف سند|Petty cash account associated with this entry
check_number|text|شماره چک|Check number|شمارهٔ چک مرتبط با ردیف سند|Number of the check associated with this entry
side|text|نقش ردیف انتقال|Transfer entry side|نقش ردیف در انتقال، مبدأ، مقصد یا کارمزد|Role of this transfer entry, source, destination or commission
bank_account_name|text|نام حساب بانکی|Bank account|نام حساب بانکی مرتبط با ردیف سند|Bank account associated with this entry
bank_name|text|نام بانک|Bank name|نام بانک ثبت‌شده برای تراکنش|Name of the bank recorded for this transaction
account_tree_ancestors|text|مسیر حساب|Parent accounts|زنجیرهٔ حساب‌های بالادست در سند حسابداری|Parent account names in the accounting document
transaction_type|text|نوع تراکنش|Transaction type|روش ثبت تراکنش در ردیف دریافت یا پرداخت|Transaction method recorded on this receipt or payment entry
transaction_date|date|تاریخ تراکنش|Transaction date|تاریخ ثبت‌شدهٔ تراکنش مرتبط با ردیف|Recorded date of the transaction on this entry
commission|number|کارمزد تراکنش|Transaction commission|مبلغ کارمزد ثبت‌شده برای تراکنش ردیف|Commission recorded for this transaction entry
invoice_code|text|شماره فاکتور مرتبط|Linked invoice number|شمارهٔ فاکتور مرتبط با ردیف دریافت یا پرداخت|Number of the invoice linked to this receipt or payment entry
link_to_invoice|boolean|اتصال به فاکتور|Linked to invoice|نشان می‌دهد ردیف به فاکتور متصل شده است|Whether this entry is linked to an invoice
"""
_TRANSFER = """
commission|number|کارمزد انتقال|Transfer commission|مبلغ کارمزد ثبت‌شده برای انتقال|Commission amount recorded for the transfer
source_type|text|کد نوع مبدأ|Source type code|کد نوع حساب یا محل مبدأ انتقال|Code for the type of transfer source
source_type_name|text|نوع مبدأ|Source type|عنوان خوانای نوع مبدأ انتقال|Display type of the transfer source
source_name|text|نام مبدأ|Source name|نام حساب، صندوق یا تنخواه مبدأ انتقال|Bank, cash or petty cash source of the transfer
destination_type|text|کد نوع مقصد|Destination type code|کد نوع حساب یا محل مقصد انتقال|Code for the type of transfer destination
destination_type_name|text|نوع مقصد|Destination type|عنوان خوانای نوع مقصد انتقال|Display type of the transfer destination
destination_name|text|نام مقصد|Destination name|نام حساب، صندوق یا تنخواه مقصد انتقال|Bank, cash or petty cash destination of the transfer
"""
_RECEIPT_EXTRA = """
person_names|text|نام طرف‌حساب‌ها|Counterparties|نام‌های آمادهٔ نمایش اشخاص این سند دریافت یا پرداخت|Display names of the counterparties on the receipt or payment
"""
_BASE_ROW = "code document_type document_date registered_at description project_name created_by_name"
_HISTORY_ROW = "created_at updated_at document_date_formatted registered_at_formatted created_at_formatted updated_at_formatted"
_RECEIPT_KEYS = f"{_BASE_ROW} document_type_name is_proforma {_HISTORY_ROW}"
_DOC_LIST_KEYS = f"{_RECEIPT_KEYS} fiscal_year_title"
_EXPENSE_KEYS = f"{_BASE_ROW} document_date_formatted registered_at_formatted"
_RECEIPT_LINE_KEYS = (
    "account_name account_code account_type amount debit credit quantity description person_name cash_register_name "
    "petty_cash_name check_number bank_name transaction_type transaction_date commission invoice_code link_to_invoice"
)
_PRINT_SOURCE = """
document_date_display|date|تاریخ نمایشی سند|Displayed document date|تاریخ سند آمادهٔ نمایش در تقویم چاپ|Document date prepared for the print calendar
document_date_jalali|date|تاریخ شمسی سند|Jalali document date|تاریخ سند برای چاپ شمسی|Date of the document in the Jalali calendar
registered_at_display|date|زمان نمایشی ثبت|Displayed registration time|زمان ثبت آمادهٔ نمایش در تقویم چاپ|Registration time prepared for the print calendar
generated_at_display|date|زمان نمایشی تهیه|Displayed generation time|زمان تهیهٔ آمادهٔ نمایش در چاپ سند|Generation time prepared for display on the document
calendar_type|text|تقویم سند|Document calendar|کد تقویمی که برای تاریخ‌های چاپ انتخاب شده است|Calendar code used for printing dates
"""
_FOOTER_TEXT = """
footer_text|text|متن آمادهٔ پاورقی|Prepared footer text|پاورقی گزارش که مسیر چاپ با زمان و تنظیمات کسب‌وکار ساخته است|Report footer prepared with print time and business settings
"""
_DETAIL_IMAGES = _fields("images", _IMAGES) + _STAMP + _fields("images", """
stamp_max_height_px|number|حداکثر ارتفاع مهر|Maximum stamp height|حداکثر ارتفاع مهر در چاپ به پیکسل|Maximum height of the printed stamp in pixels
signature_max_height_px|number|حداکثر ارتفاع امضا|Maximum signature height|حداکثر ارتفاع امضا در چاپ به پیکسل|Maximum height of the printed signature in pixels
""")
_RECEIPT_DETAIL = (
    _REPORT + _DETAIL_IMAGES
    + _select("document", _COMMON_DOCUMENT, "code document_date description")
    + _select("document", _COMMON_DOCUMENT, f"{_BASE_ROW} document_type_name is_proforma created_at updated_at", prefix="document")
    + _select("currency", _CURRENCY, "currency_code", prefix="document")
    + _select("totals", _TOTALS, "total_amount")
    + _select("totals", _TOTALS, "total_amount person_lines_count account_lines_count", prefix="document")
    + _fields("people", _RECEIPT_EXTRA, prefix="document")
    + _select("people", _ACCOUNT_ROWS, _RECEIPT_LINE_KEYS, collection="person_lines")
    + _select("accounts", _ACCOUNT_ROWS, _RECEIPT_LINE_KEYS, collection="account_lines")
)
_TRANSFER_DETAIL = (
    _REPORT + _DETAIL_IMAGES
    + _select("document", _COMMON_DOCUMENT, "code document_date description")
    + _select("document", _COMMON_DOCUMENT, f"{_BASE_ROW} document_type_name is_proforma created_at updated_at", prefix="document")
    + _select("currency", _CURRENCY, "currency_code", prefix="document")
    + _select("totals", _TOTALS, "total_amount")
    + _select("totals", _TOTALS, "total_amount person_lines_count account_lines_count", prefix="document")
    + _fields("document", _TRANSFER)
    + _fields("document", _TRANSFER, prefix="document")
    + _select("accounts", _ACCOUNT_ROWS, "account_name account_code account_type amount debit credit quantity description side", collection="account_lines")
    + _fields("accounts", """
source_type|text|نوع مبدأ ردیف|Entry source type|کد نوع مبدأ ثبت‌شده در ردیف انتقال|Source type code recorded on the transfer entry
destination_type|text|نوع مقصد ردیف|Entry destination type|کد نوع مقصد ثبت‌شده در ردیف انتقال|Destination type code recorded on the transfer entry
is_commission_line|boolean|ردیف کارمزد|Commission entry|نشان می‌دهد ردیف مربوط به کارمزد انتقال است|Whether this entry records transfer commission
""", collection="account_lines")
)
_DOCUMENT_DETAIL = (
    [field for field in _REPORT if field["id"] != "title_text"]
    + _select("document", _COMMON_DOCUMENT, _BASE_ROW + " fiscal_year_title")
    + _select("document", _COMMON_DOCUMENT, "code document_type document_date registered_at description created_at updated_at is_proforma fiscal_year_title created_by_name", prefix="document")
    + _fields("document", _PRINT_SOURCE)
    + _select("totals", _TOTALS, "total_debit total_credit lines_count")
    + _select("totals", _TOTALS, "total_debit total_credit lines_count", prefix="document")
    + _select("currency", _CURRENCY, "currency_code currency_symbol")
    + _select("currency", _CURRENCY, "currency_code currency_symbol", prefix="document")
    + _select("accounts", _ACCOUNT_ROWS, "account_name account_code debit credit quantity description person_name product_name bank_account_name cash_register_name petty_cash_name check_number account_tree_ancestors", collection="lines")
    + _fields("images", """
prepared_by_signature_data_uri|image|امضای تهیه‌کننده|Preparer signature|تصویر امضای تهیه‌کننده در صورت تنظیم برای چاپ سند|Preparer signature image when configured for printing this document
""")
)
_INVOICE_LIST = (
    _REPORT
    + _select("items", _COMMON_DOCUMENT, _DOC_LIST_KEYS.replace(" fiscal_year_title", ""), collection="items")
    + _select("currency", _CURRENCY, "currency_code currency_title currency_name", collection="items")
    + _fields("currency", _BASE_CURRENCY, prefix="base_currency", collection="items")
    + _fx("fx_totals", "items")
    + _select("items", _TOTALS, "total_amount", collection="items")
    + _select("items", _INVOICE_ATTRIBUTES, "tags_display", collection="items")
    + _fields("items", """
counterparty|text|طرف‌حساب فاکتور|Invoice counterparty|نام طرف‌حساب حل‌شده برای ردیف فاکتور در گزارش|Counterparty resolved for this invoice row in the report
""", collection="items")
    + _fields("tax", _TAX, collection="items")
)
_RECEIPT_LIST = (
    _REPORT + _select("items", _COMMON_DOCUMENT, _RECEIPT_KEYS, collection="items")
    + _select("currency", _CURRENCY, "currency_code", collection="items")
    + _select("items", _TOTALS, "total_amount person_lines_count account_lines_count", collection="items")
    + _fields("items", _RECEIPT_EXTRA, collection="items")
)
_DOCUMENT_LIST = (
    _REPORT + _select("items", _COMMON_DOCUMENT, _DOC_LIST_KEYS, collection="items")
    + _select("currency", _CURRENCY, "currency_code currency_symbol", collection="items")
    + _select("items", _TOTALS, "total_debit total_credit lines_count", collection="items")
    + _fields("items", """
business_title|text|نام کسب‌وکار سند|Entry business name|نام کسب‌وکار صاحب سند در ردیف فهرست|Name of the business that owns this document row
""", collection="items")
)
_TRANSFER_LIST = (
    _REPORT + _select("items", _COMMON_DOCUMENT, _RECEIPT_KEYS, collection="items")
    + _select("currency", _CURRENCY, "currency_code", collection="items")
    + _select("items", _TOTALS, "total_amount person_lines_count account_lines_count", collection="items")
    + _fields("items", _TRANSFER, collection="items")
    + _fields("footer", _FOOTER_TEXT)
)
_EXPENSE_LIST = (
    _REPORT + _select("items", _COMMON_DOCUMENT, _EXPENSE_KEYS, collection="items")
    + _select("currency", _CURRENCY, "currency_code currency_symbol", collection="items")
)


def _postal_party(group):
    fa, en = _GROUPS[group]
    return _fields(group, f"""
name|text|نام {fa}|{en} name|نام قابل چاپ {fa} روی برچسب|Name of the {en.lower()} printed on the postal label
phone|text|تلفن {fa}|{en} telephone|شمارهٔ تماس {fa} روی برچسب پستی|Telephone number of the {en.lower()} for the postal label
address|text|نشانی {fa}|{en} address|نشانی پستی {fa} در صورت وجود|Postal address of the {en.lower()}, if available
postal_code|text|کد پستی {fa}|{en} postal code|کد پستی نشانی {fa}|Postal code of the {en.lower()}'s address
city|text|شهر {fa}|{en} city|شهر مربوط به نشانی {fa}|City of the {en.lower()}'s address
""", prefix=group)


_POSTAL = (
    _postal_party("business") + _postal_party("sender") + _postal_party("receiver")
    + _select("images", _IMAGES, "business_logo_data_uri")
    + _fields("receiver", """
receiver.warehouse_name|text|انبار گیرنده|Receiving warehouse|نام انبار گیرنده برای حوالهٔ ورود، در صورت وجود|Receiving warehouse used for an inbound shipment, if present
receiver_caption|text|عنوان گیرنده|Recipient caption|عنوان بخش گیرنده در برچسب پستی|Heading of the recipient area on the postal label
""")
    + _fields("sender", """
sender.alias_name|text|نام مستعار فرستنده|Sender alias|نام پروندهٔ فرستنده وقتی فرستنده طرف‌حساب است|Address-book name when the sender is a counterparty
sender_caption|text|عنوان فرستنده|Sender caption|عنوان بخش فرستنده در برچسب پستی|Heading of the sender area on the postal label
""")
    + _select("document", _COMMON_DOCUMENT, "code document_date description fiscal_year_title created_at updated_at", prefix="document")
    + _select("document", _PRINT_SOURCE, "document_date_display")
    + _fields("document", """
label_title|text|عنوان برچسب پستی|Postal label title|عنوان برگهٔ مرسوله در خروجی پستی|Title of the printed consignment label
document.status|text|وضعیت حواله|Warehouse document status|وضعیت ثبت‌شدهٔ حوالهٔ انبار|Recorded status of the warehouse document
document.doc_type|text|نوع حواله|Warehouse document type|کد نوع حواله، مانند ورود یا خروج|Warehouse document type code, such as receipt or issue
""")
    + _fields("delivery", """
direction|text|کد جهت حواله|Warehouse direction code|کد ورود، خروج یا جهت دیگر حواله|Code for an inbound, outbound or other warehouse direction
direction_label|text|جهت حواله|Warehouse direction|عنوان خوانای جهت حواله برای برچسب|Display label of the shipment direction
lines_summary|text|خلاصه کالاهای حواله|Warehouse items summary|خلاصهٔ آمادهٔ چاپ کالا و تعداد در برچسب پستی|Printable summary of item names and quantities for the postal label
document.warehouse_name_from|text|انبار مبدأ|Source warehouse|نام انبار مبدأ حواله، در صورت وجود|Name of the source warehouse, if present
document.warehouse_name_to|text|انبار مقصد|Destination warehouse|نام انبار مقصد حواله، در صورت وجود|Name of the destination warehouse, if present
document.source_type|text|نوع مبدأ حواله|Source document type|کد نوع سند مبدأ حواله|Type code of the document linked as the shipment source
document.source_type_label_fa|text|عنوان مبدأ حواله|Source type label|عنوان فارسی نوع سند مبدأ در مسیر چاپ|Persian display name of the source document type
document.source_document_code|text|شماره سند مبدأ|Source document number|شمارهٔ سند مبدأ مرتبط با حواله|Number of the source document linked to this shipment
document.source_invoice_document_type|text|نوع فاکتور مبدأ|Source invoice type|کد نوع فاکتور مرتبط با حواله|Type code of the invoice linked to the shipment
document.source_invoice_type_label_fa|text|عنوان فاکتور مبدأ|Source invoice type label|عنوان فارسی نوع فاکتور مرتبط با حواله|Persian display name of the linked invoice type
document.source_invoice_party_name|text|طرف‌حساب فاکتور مبدأ|Source invoice counterparty|نام طرف‌حساب فاکتور مرتبط با حواله|Name of the counterparty of the linked invoice
document.delivery_method|text|کد روش ارسال|Delivery method code|کد روش حمل یا ارسال ثبت‌شده|Code of the recorded shipping method
document.delivery_method_display|text|روش ارسال|Delivery method|عنوان نمایشی روش حمل یا ارسال ثبت‌شده|Display name of the recorded shipping method
document.carrier_name|text|نام حمل‌کننده|Carrier name|نام حمل‌کننده یا شرکت ارسال ثبت‌شده برای حواله|Carrier or shipping company recorded for the shipment
document.recipient_name|text|نام تحویل‌گیرنده ثبت‌شده|Recorded delivery recipient|نام تحویل‌گیرنده در خود سند حمل، در صورت ثبت|Recipient recorded on the delivery document, if provided
document.recipient_phone|text|تلفن تحویل‌گیرنده ثبت‌شده|Recorded recipient telephone|شمارهٔ تماس تحویل‌گیرنده در سند حمل|Telephone number recorded on the delivery document
document.tracking_number|text|شماره پیگیری|Tracking number|شمارهٔ پیگیری ارسال ثبت‌شده در حواله|Shipment tracking number recorded on the document
document.total_quantity|number|تعداد کل کالا|Total item quantity|جمع مقدار کالاهای ثبت‌شده در حواله|Combined quantity of shipment items from the document
invoice_document_type|text|نوع فاکتور پیوندی|Linked invoice type|کد نوع فاکتوری که منبع اطلاعات طرف‌حساب است|Type code of the invoice used to resolve the counterparty
""")
    + _fields("footer", """
generated_at|date|زمان تهیه برچسب|Label generation time|زمانی که برچسب پستی تهیه شده است|When the postal label was generated
show_sender|boolean|نمایش فرستنده|Show sender|تنظیم نمایش قسمت فرستنده در برچسب|Whether the sender area is shown on the label
show_receiver|boolean|نمایش گیرنده|Show recipient|تنظیم نمایش قسمت گیرنده در برچسب|Whether the recipient area is shown on the label
show_warehouse|boolean|نمایش انبار|Show warehouse|تنظیم نمایش انبار روی برچسب|Whether warehouse information is shown on the label
show_lines|boolean|نمایش کالاها|Show items|تنظیم نمایش خلاصهٔ کالاها روی برچسب|Whether the item summary is shown on the label
show_delivery|boolean|نمایش روش ارسال|Show delivery method|تنظیم نمایش اطلاعات ارسال روی برچسب|Whether shipping information is shown on the label
show_tracking|boolean|نمایش شماره پیگیری|Show tracking|تنظیم نمایش شمارهٔ پیگیری روی برچسب|Whether the tracking number is shown on the label
show_source|boolean|نمایش سند مبدأ|Show source document|تنظیم نمایش سند مرتبط روی برچسب|Whether the source document number is shown on the label
""")
)

_SCOPES = {
    # export_single_invoice_pdf uses the same context for both sizes.
    ("invoices", "detail"): _INVOICE_DETAIL,
    ("invoices", "receipt"): _INVOICE_DETAIL,
    ("invoices", "list"): _INVOICE_LIST,
    ("receipts_payments", "detail"): _RECEIPT_DETAIL,
    ("receipts_payments", "list"): _RECEIPT_LIST,
    ("documents", "detail"): _DOCUMENT_DETAIL,
    ("documents", "list"): _DOCUMENT_LIST,
    ("transfers", "detail"): _TRANSFER_DETAIL,
    ("transfers", "list"): _TRANSFER_LIST,
    ("expense_income", "list"): _EXPENSE_LIST,
    ("warehouse_documents", "postal_label"): _POSTAL,
}


def studio_field_catalog(module: str, subtype: str | None) -> list[dict[str, str]]:
    return _SCOPES.get((module.strip(), (subtype or "").strip()), [])
