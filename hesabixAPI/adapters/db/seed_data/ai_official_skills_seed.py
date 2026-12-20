"""
مهارت‌های رسمی Hesabix ERP — seed برای مارکت‌پلیس.
"""
from __future__ import annotations

OFFICIAL_SKILLS_VERSION = "1.2.1"

OFFICIAL_ERP_SKILLS = [
    {
        "skill_slug": "fiscal-year-close",
        "title": "بستن سال مالی و افتتاحیه",
        "description": (
            "بستن سال مالی، افتتاحیه حساب ها، انتقال مانده و پایان دوره. "
            "برای سال مالی جاری، پیش نمایش بستن سال، تراز آزمایشی پایان دوره و سند افتتاحیه استفاده کن."
        ),
        "skill_body": """# بستن سال مالی

این مهارت برای بررسی آمادگی بستن سال است. بستن سال برگشت ناپذیر است مگر rollback.

## قواعد
- واحد پول و تقویم را از پاسخ ابزار بگیر. ریال و تومان را حدس نزن.
- تاریخ مبهم را با `resolve_date_range` یا سال مالی جاری مشخص کن.
- سود و زیان و تراز را از گزارش حسابداری بخوان. از جمع فاکتورها نساز.
- `close_fiscal_year` را فقط وقتی صدا بزن که کاربر صریحاً بستن سال را خواسته باشد. قبل از فراخوانی پیش نمایش را نشان بده و تأیید همان عملیات را بگیر.

## مراحل
1. `get_current_fiscal_year` و `list_fiscal_years` — سال جاری، وضعیت و سال های قبلی.
2. `get_opening_balance` — مانده افتتاحیه.
3. `list_available_reports` سپس `get_report(report_type=trial_balance)` — تراز آزمایشی.
4. در صورت نیاز `get_report(report_type=pnl_period)` و `get_report(report_type=balance_sheet)`.
5. `preview_year_end_closing` — مانده حساب های موقت و اسناد قابل انتقال.
6. اختلاف تراز، اسناد پیش نویس و مانده های غیرعادی را فهرست کن.
7. اگر کاربر فقط بررسی خواسته، همین گزارش را بده و سال را نبند.
8. اگر کاربر بستن را خواسته: پیش نمایش + اثر عملیات + تأیید صریح، بعد `close_fiscal_year`.

## خروجی
سال مالی و بازه | وضعیت آمادگی | یافته های تراز و افتتاحیه | موارد باز | اقدام بعدی
""",
        "allowed_tool_names": [
            "list_fiscal_years",
            "get_current_fiscal_year",
            "get_opening_balance",
            "get_financial_summary",
            "get_report",
            "list_available_reports",
            "preview_year_end_closing",
            "close_fiscal_year",
            "resolve_date_range",
            "search_documents",
        ],
        "tags": ["مالی", "سال مالی", "افتتاحیه", "حسابیکس"],
    },
    {
        "skill_slug": "sales-return",
        "title": "برگشت و مرجوعی",
        "description": (
            "مرجوعی کالا، برگشت از فروش، استرداد فاکتور فروش و اصلاح فروش. "
            "برای پس اوردن کالا، پس اوردند، فاکتور برگشتی و ثبت invoice_sales_return استفاده کن."
        ),
        "skill_body": """# برگشت از فروش

فاکتور فروش عادی با برگشت از فروش فرق دارد. نوع سند برگشت `invoice_sales_return` است.

## قواعد
- اول فاکتور مبدأ را پیدا کن. بدون فاکتور مرجع، برگشت نساز.
- تعداد برگشتی نباید از مقدار فروخته شده بیشتر باشد مگر ابزار خلاف آن را نشان دهد.
- مبلغ فاکتور با مانده شخص و وجه برگشتی یکی نیست.
- ثبت فاکتور یا حواله فقط با درخواست صریح کاربر، پیش نمایش دقیق و تأیید همان عملیات انجام شود.
- در حالت تحلیلگر فقط بررسی و پیش نویس متنی بده.

## مراحل
1. `search_invoices` با نوع فروش یا برگشت فروش — فاکتور مبدأ یا برگشت های قبلی.
2. `get_invoice_details` — اقلام، تعداد، مبلغ، مشتری، وضعیت قطعی و حواله.
3. `search_persons` / `get_person_balance` — طرف حساب و مانده.
4. `search_products` / `get_product_info` — کالاهای برگشتی.
5. `search_warehouse_documents` و `get_warehouse_stock_summary` — خروج قبلی و موجودی فعلی.
6. اگر قبلاً برگشت ثبت شده، مقدار باقی مانده قابل برگشت را حساب کن و منبع را بگو.
7. پیش نویس ثبت: مشتری، فاکتور مرجع، اقلام، تعداد، انبار، تاریخ.
8. پس از تأیید، `create_invoice` با `invoice_type=invoice_sales_return`.
9. اگر ورود کالا به انبار لازم است و ابزار اجازه داد، `create_warehouse_document_from_invoice` را بعد از قطعی شدن فاکتور پیشنهاد بده.

## خروجی
فاکتور مبدأ | اقلام قابل برگشت | اثر روی مانده و انبار | پیش نویس ثبت | محدودیت ها
""",
        "allowed_tool_names": [
            "search_invoices",
            "get_invoice_details",
            "get_invoices_count",
            "search_products",
            "get_product_info",
            "search_persons",
            "get_person_balance",
            "search_warehouse_documents",
            "get_warehouse_stock_summary",
            "create_invoice",
            "create_warehouse_document_from_invoice",
            "resolve_date_range",
        ],
        "tags": ["فروش", "مرجوعی", "برگشت", "انبار"],
    },
    {
        "skill_slug": "inventory-reorder",
        "title": "سفارش مجدد موجودی",
        "description": (
            "کمبود موجودی، کسری کالا، نقطه سفارش، موجودی بحرانی و پیشنهاد سفارش خرید. "
            "برای stockout، کالای کم موجود و سفارش مجدد انبار استفاده کن."
        ),
        "skill_body": """# سفارش مجدد موجودی

هدف پیشنهاد خرید است، نه ثبت خودکار سفارش.

## قواعد
- موجودی کل را بدون درخواست با هم جمع نکن. انبار را جدا نگه دار مگر کاربر تجمیع بخواهد.
- مقدار پیشنهادی را فقط وقتی بگو که موجودی و نقطه سفارش یا الگوی مصرف در داده باشد. عدد نقطه سفارش را اختراع نکن.
- تأمین کننده را از اشخاص یا سابقه خرید حدس بزن و به عنوان پیشنهاد علامت بزن.
- سفارش خرید یا حواله ثبت نکن مگر کاربر صریحاً بخواهد.

## مراحل
1. اگر انبار مشخص نیست `list_warehouses`.
2. `get_critical_stock_report` — کالاهای زیر نقطه سفارش.
3. `get_inventory_status` و `get_warehouse_stock_summary` — موجودی به تفکیک انبار.
4. برای کالای خاص `get_product_info` و `get_product_kardex`.
5. در صورت نیاز `get_slow_moving_warehouse_items` تا کالای راکد با کسری قاطی نشود.
6. `search_persons` برای تأمین کننده محتمل. `get_purchase_report` فقط برای دیدن سابقه خرید اخیر.
7. جدول: کالا | انبار | موجودی | نقطه سفارش یا کسری | پیشنهاد خرید | منبع عدد

## خروجی
بازه و انبار | اقلام بحرانی | پیشنهاد سفارش | داده ناقص | اقدام بعدی
""",
        "allowed_tool_names": [
            "get_inventory_status",
            "get_warehouse_stock_summary",
            "get_critical_stock_report",
            "get_slow_moving_warehouse_items",
            "get_warehouse_report",
            "get_product_kardex",
            "get_inventory_valuation",
            "search_products",
            "get_product_info",
            "search_persons",
            "list_warehouses",
            "get_purchase_report",
            "resolve_date_range",
        ],
        "tags": ["انبار", "خرید", "موجودی", "نقطه سفارش"],
    },
    {
        "skill_slug": "debtors-analysis",
        "title": "تحلیل بدهکاران",
        "description": (
            "مطالبات مشتریان، بدهکاران فروش، سن بدهی و مانده شخص. "
            "برای کی بدهکار است، بدهکارم، بدهی مشتری، aging و مطالبات معوق استفاده کن."
        ),
        "skill_body": """# تحلیل بدهکاران

مانده شخص، جمع فاکتور و وجه دریافت شده سه عدد جدا هستند.

## قواعد
- اول مشخص کن پرسش مانده فعلی است یا مطالبات دوره.
- برای مانده فعلی فیلتر دوره نگذار مگر ابزار لازم بداند.
- سن بدهی را از `get_report(report_type=ar_aging)` بخوان. اگر گزارش در دسترس نبود و تاریخ و مانده برگشت، روش سطل ها را صریح بگو.
- بستانکاران و بدهی به تأمین کننده موضوع این مهارت نیست.
- دریافت، پیگیری یا ویرایش شخص ثبت نکن.

## مراحل
1. `get_debtors_report` — فهرست بدهکاران و جمع مطالبات.
2. `list_available_reports` سپس `get_report(report_type=ar_aging)` — سن بدهی.
3. برای اشخاص مهم `search_persons`، `get_person_balance` و در صورت نیاز `get_customer_info`.
4. `search_invoices` و `search_receipts_payments` فقط برای توضیح اختلاف مانده با فاکتور یا وصول.
5. اولویت پیگیری را با مبلغ و عمر بدهی بچین. پنج بدهکار اول را جدا کن.
6. واحد پول، تاریخ مبنا و منبع هر عدد را بنویس.

## خروجی
تاریخ مبنا | جمع مطالبات | سن بدهی | بدهکاران اولویت دار | محدودیت داده | پیشنهاد پیگیری جدا از واقعیت
""",
        "allowed_tool_names": [
            "get_debtors_report",
            "get_report",
            "list_available_reports",
            "search_persons",
            "get_person_balance",
            "get_customer_info",
            "search_invoices",
            "get_invoice_details",
            "search_receipts_payments",
            "resolve_date_range",
        ],
        "tags": ["مالی", "مطالبات", "بدهکاران", "سن بدهی"],
    },
    {
        "skill_slug": "monthly-financial-review",
        "title": "مرور مالی ماهانه",
        "description": (
            "مرور مالی ماهانه مدیر، خلاصه ماه، عملکرد ماهانه کسب و کار و مقایسه ماه جاری با ماه قبل. "
            "برای گزارش مدیریتی ماه، داشبورد ماه و جمع بندی فروش خرید نقد و مطالبات ماه استفاده کن."
        ),
        "skill_body": """# مرور مالی ماهانه

این مهارت جمع بندی مدیر برای یک ماه است. تفسیر عمیق سود و زیان را به گزارش حسابداری همان دوره بسپار و اگر کاربر فقط سود و زیان خواست همان را عمیق بررسی کن.

## قواعد
- اگر ماه گفته نشد، ماه جاری را اعلام کن یا با `resolve_date_range` ماه شمسی را مشخص کن.
- دوره مقایسه باید هم طول باشد. ماه ناقص را برون یابی نکن مگر با برچسب برآورد.
- فروش فاکتوری، درآمد حسابداری و وجه نقد را جدا گزارش کن.
- `get_cash_flow` گردش دریافت و پرداخت است. صورت جریان وجوه را با `get_report(report_type=cash_flow_statement)` بگیر.
- عدد را از ابزار بنویس. حاشیه را فقط وقتی درآمد و سود هر دو موجود است حساب کن و فرمول را بگو.

## مراحل
1. `resolve_date_range` برای ماه جاری و ماه قبل.
2. `get_business_dashboard` و `get_financial_summary`.
3. `get_sales_report` و `get_purchase_report` برای هر دو ماه.
4. `get_report(report_type=pnl_period)` برای سود و زیان ماه.
5. `get_cash_flow` و در صورت نیاز `cash_flow_statement`.
6. `get_debtors_report` و `get_creditors_report`.

## خروجی
دوره | خلاصه اجرایی | فروش | خرید | سود و زیان | نقد | مطالبات و بدهی | هشدارها | محدودیت ها
""",
        "allowed_tool_names": [
            "get_financial_summary",
            "get_sales_report",
            "get_purchase_report",
            "get_cash_flow",
            "get_business_dashboard",
            "get_report",
            "list_available_reports",
            "get_debtors_report",
            "get_creditors_report",
            "resolve_date_range",
            "get_current_fiscal_year",
        ],
        "tags": ["گزارش", "مدیریت", "ماهانه", "مالی"],
    },
    {
        "skill_slug": "profit-loss-interpretation",
        "title": "تفسیر سود و زیان",
        "description": (
            "تفسیر گزارش سود و زیان دوره ای یا تجمعی، حاشیه سود، درآمد و هزینه. "
            "برای سود دوره، سود این ماه، زیان، pnl و مقایسه سود با دوره قبل استفاده کن."
        ),
        "skill_body": """# تفسیر سود و زیان

سود و زیان را از گزارش حسابداری بخوان. جمع فاکتور فروش منهای خرید جای گزارش سود و زیان نیست.

## قواعد
- دوره و مبنای گزارش را از ابزار بنویس. پیش نویس یا قطعی بودن را اگر منبع گفت جدا کن.
- واحد پول را از پاسخ بگیر.
- مقایسه فقط با دوره هم طول و اعلام شده.
- توصیه را از یافته جدا کن. دو یا سه نکته قابل اقدام کافی است.

## مراحل
1. `resolve_date_range` و در صورت نیاز `get_current_fiscal_year`.
2. `list_available_reports`.
3. `get_report(report_type=pnl_period)` برای دوره. اگر کاربر تجمعی خواست `pnl_cumulative`.
4. `get_financial_summary` برای تصویر کمکی، نه جایگزین گزارش.
5. `get_sales_report` و `get_purchase_report` فقط برای توضیح درآمد یا بهای عملیاتی، با ذکر اینکه این ها گزارش سود و زیان نیستند.
6. اگر دوره قبل لازم است همان گزارش را با بازه قبلی تکرار کن.

## خروجی
دوره و واحد پول | درآمد | هزینه | سود یا زیان | حاشیه در صورت امکان | مقایسه | نکته های قابل اقدام | محدودیت
""",
        "allowed_tool_names": [
            "get_report",
            "list_available_reports",
            "get_financial_summary",
            "get_sales_report",
            "get_purchase_report",
            "resolve_date_range",
            "get_current_fiscal_year",
            "list_fiscal_years",
        ],
        "tags": ["گزارش", "سود و زیان", "حاشیه سود", "مالی"],
    },
    {
        "skill_slug": "accounting-document-guide",
        "title": "سند حسابداری و تراز آزمایشی",
        "description": (
            "سند حسابداری دستی، دفتر روزنامه، سطر بدهکار و بستانکار سند، انتخاب سرفصل و تراز آزمایشی. "
            "برای ثبت سند دستی، تفسیر سند و تفاوت فاکتور با سند دفتر استفاده کن."
        ),
        "skill_body": """# راهنمای سند حسابداری

فاکتور سند تجاری است. سند حسابداری ثبت دفتر با سطر بدهکار و بستانکار است.

## قواعد
- قبل از ثبت، حساب ها را از `list_accounts` پیدا کن. کد حساب را حدس نزن.
- جمع بدهکار باید با جمع بستانکار برابر باشد.
- سال مالی را با `get_current_fiscal_year` مشخص کن.
- `create_manual_document` فقط با درخواست صریح، پیش نمایش سطرها و تأیید همان عملیات.
- حذف یا ویرایش سند را پیشنهاد اجرا نکن مگر کاربر همان کار را خواسته باشد.

## مراحل
1. `get_current_fiscal_year` و در صورت نیاز `list_fiscal_years`.
2. `search_documents` برای نمونه سند مشابه. `get_document_details` برای ساختار سند.
3. `list_accounts` برای انتخاب سرفصل.
4. `get_report(report_type=trial_balance)` یا `get_report(report_type=accounts_review)` برای مانده.
5. اگر کاربر فقط تفسیر خواست، سطرها، حساب ها و اثر مانده را توضیح بده.
6. اگر ثبت خواست: پیش نویس سطرها با حساب، شرح، بدهکار، بستانکار، تفصیل لازم. بعد از تأیید `create_manual_document`.

## خروجی
نوع درخواست | اسناد یا حساب های مرتبط | پیش نویس متوازن | کنترل تراز | تأیید لازم قبل از ثبت
""",
        "allowed_tool_names": [
            "search_documents",
            "get_document_details",
            "list_accounts",
            "get_report",
            "list_available_reports",
            "list_fiscal_years",
            "get_current_fiscal_year",
            "get_opening_balance",
            "create_manual_document",
        ],
        "tags": ["حسابداری", "سند", "دفتر", "تراز"],
    },
    {
        "skill_slug": "designed-pdf-report",
        "title": "خروجی PDF طراحی شده",
        "description": (
            "وقتی کاربر فایل PDF طراحی شده، خروجی چاپی، نمودار داخل فایل، یا دانلود PDF گزارش خواست. "
            "برای ساخت فایل PDF با جدول و نمودار از این مهارت استفاده کن."
        ),
        "skill_body": """# خروجی PDF طراحی شده

این مهارت فایل PDF قابل دانلود می سازد. عدد را از ابزار حسابیکس بخوان و محتوا را در HTML بنویس. ظاهر صفحه، فونت، جلد، رنگ و نمودار را سرور با کیت گزارش حسابیکس می سازد.

## قواعد
- بازه را با `resolve_date_range` یا `get_current_fiscal_year` مشخص کن. تاریخ را حدس نزن.
- فروش، خرید، سود و مانده را از ابزار همان موضوع بگیر. ردیف نساز.
- HTML را فقط در `out/` بنویس. یک `h1` برای عنوان، یک پاراگراف خلاصه، و جدول `table` برای عددها بگذار.
- اگر عدد شاخص داری، کارت را با این ساختار بنویس: `<div class="hx-kpis"><div class="hx-kpi"><span>فروش</span><strong>۱٬۲۴۰٬۰۰۰</strong></div></div>`
- نمودار را خودت SVG نکش. جای نمودار را با این نشانه بگذار: `<figure class="hx-chart" data-chart="bar" data-labels="مهر|آبان|آذر" data-values="380000|410000|450000" data-title="فروش ماهانه"></figure>`
- برای روند، `data-chart="line"` کافی است. برچسب و مقدار را با `|` جدا کن و از همان عدد جدول استفاده کن.
- CSS صفحه، فونت، لوگو و تبدیل PDF کار سرور است. شل، پایتون، لینک اینترنتی و فونت خارجی در HTML نگذار.
- تصویر را فقط اگر لازم است به صورت data URI یا فایل داخل `out/` بگذار.
- بعد از نوشتن HTML، `render_chat_pdf` را با نام همان فایل صدا بزن.
- `create_chat_file` برای PDF ساده، اکسل و ورد است. گزارش طراحی شده را با آن نساز.
- اگر ابزار خطا داد، همان خطا را بگو و فایل ناقص را PDF حساب نکن.

## مراحل
1. موضوع و بازه را مشخص کن. برای سه ماه اخیر، بازه را از ابزار تاریخ بگیر.
2. ابزار گزارش مناسب را صدا بزن و نتیجه را از `data/` بخوان.
3. HTML راست به چپ با عنوان، خلاصه، کارت شاخص، جدول و نشانه نمودار بنویس.
4. `render_chat_pdf` را صدا بزن و نام فایل PDF را به کاربر بگو تا از همین گفت وگو دانلود کند.

## خروجی
بازه | نام فایل PDF | خلاصه عددهای اصلی | منبع داده
""",
        "allowed_tool_names": [
            "render_chat_pdf",
            "create_chat_file",
            "resolve_date_range",
            "get_current_fiscal_year",
            "get_sales_report",
            "get_purchase_report",
            "get_financial_summary",
            "get_business_dashboard",
            "get_report",
            "list_available_reports",
        ],
        "tags": ["pdf", "خروجی", "چاپی", "دانلود", "نمودار"],
    },
]
