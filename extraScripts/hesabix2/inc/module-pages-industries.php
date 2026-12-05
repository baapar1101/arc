<?php
/**
 * صفحات موقعیت کسب‌وکار — از مغازه تا مجتمع صنعتی
 *
 * @package Hesabix2
 */

defined('ABSPATH') || exit;

/**
 * @return array<string, array<string, mixed>>
 */
function hesabix2_module_pages_industries_registry() {
    return array(
        'for-shop' => array(
            'slug'        => 'for-shop',
            'title'       => __('برای مغازه و صنف', 'hesabix2'),
            'badge'       => __('مقیاس', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('فاکتور، موجودی و مانده مشتری از روز اول — بدون اشتراک اجباری و بدون نرم‌افزار سنگین.', 'hesabix2'),
            'intro'       => __('حسابیکس از یک صندوق شروع می‌شود. همان هسته‌ای که کارخانه BOM می‌چرخاند، برای مغازه فاکتور و موجودی است. وقتی رشد کردید ماژول روشن می‌کنید؛ مهاجرت به نرم‌افزار دیگر لازم نیست.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار حسابداری مغازه | حسابیکس رایگان', 'hesabix2'),
            'seo_description' => __('حسابداری، فاکتور و موجودی برای مغازه و صنف. شروع رایگان در آرک؛ رشد تا چند شعبه بدون تعویض سیستم.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('شروع در یک روز', 'hesabix2'), 'text' => __('کالا، مشتری، اولین فاکتور.', 'hesabix2')),
                array('title' => __('پیام‌رسان', 'hesabix2'), 'text' => __('مانده و فاکتور در بله و تلگرام.', 'hesabix2')),
                array('title' => __('مسیر رشد', 'hesabix2'), 'text' => __('بعداً CRM، باشگاه، مودیان.', 'hesabix2')),
            ),
            'features'    => array(
                __('فاکتور سریع و چاپ', 'hesabix2'),
                __('موجودی ساده یا چند انبار', 'hesabix2'),
                __('مانده مشتری', 'hesabix2'),
                __('مودیان وقتی مشمول شدید', 'hesabix2'),
            ),
            'use_cases'   => array(__('صنف خرده‌فروشی', 'hesabix2'), __('خدمات محلی', 'hesabix2')),
            'related'     => array('invoicing', 'inventory', 'accounting', 'for-retail'),
            'rich'        => array(
                'stats' => array(
                    array('value' => '0', 'label' => __('کارت بانکی برای شروع', 'hesabix2')),
                    array('value' => '1', 'label' => __('روز تا اولین فاکتور', 'hesabix2')),
                    array('value' => 'MCP', 'label' => __('بعداً دستیار روی همان داده', 'hesabix2')),
                    array('value' => '∞', 'label' => __('رشد بدون تعویض نرم‌افزار', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('مغازه را با ERP نترسانید؛ ERP را ساده روشن کنید', 'hesabix2'),
                    'paragraphs' => array(
                        __('لازم نیست از روز اول تولید و حقوق را ببینید. هسته فروش و مالی کافی است. وقتی شعبه دوم آمد، همان پنل چند انبار و نقش می‌گیرد.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('ثبت‌نام رایگان', 'hesabix2'), 'text' => __('پنل آرک را بسازید.', 'hesabix2')),
                array('title' => __('کالا و مشتری', 'hesabix2'), 'text' => __('لیست کوتاه کافی است.', 'hesabix2')),
                array('title' => __('فروش روزانه', 'hesabix2'), 'text' => __('فاکتور و مانده.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('جایگزین نرم‌افزار فروشگاهی است؟', 'hesabix2'), 'a' => __('برای فاکتور، موجودی و حساب مشتری بله. اگر فقط صندوق آفلاین می‌خواهید هم می‌توانید با اپ ویندوز/اندروید کار کنید.', 'hesabix2')),
            ),
        ),
        'for-retail' => array(
            'slug'        => 'for-retail',
            'title'       => __('برای خرده‌فروشی و فروشگاه زنجیره‌ای', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('چند شعبه، موجودی لحظه‌ای، باشگاه مشتریان و صندوق — روی یک منبع حقیقت.', 'hesabix2'),
            'intro'       => __('خرده‌فروشی وقتی می‌شکند که شعبه یک عدد بگوید و دفتر عدد دیگر. آرک فروش، انبار، وفاداری و مالی را یکی می‌کند. ایجنت فروش روز و کالای کم‌موجود را از همان داده می‌خواند.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار خرده‌فروشی | حسابیکس آرک', 'hesabix2'),
            'seo_description' => __('مدیریت فروشگاه، چند شعبه، موجودی و باشگاه مشتریان در حسابیکس. ابری، متن‌باز و متصل به مودیان.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('موجودی شعب', 'hesabix2'), 'text' => __('انتقال و کاردکس جدا، گزارش واحد.', 'hesabix2')),
                array('title' => __('وفاداری واقعی', 'hesabix2'), 'text' => __('امتیاز از فاکتور، نه کارت جدا.', 'hesabix2')),
                array('title' => __('مودیان', 'hesabix2'), 'text' => __('صورتحساب از همان فروش روز.', 'hesabix2')),
            ),
            'features'    => array(
                __('فاکتور و فروش سریع', 'hesabix2'),
                __('چند انبار و شعبه', 'hesabix2'),
                __('باشگاه مشتریان', 'hesabix2'),
                __('قیمت‌گذاری و بارکد', 'hesabix2'),
                __('گارانتی کالاهای فروشگاهی', 'hesabix2'),
            ),
            'use_cases'   => array(__('پوشاک', 'hesabix2'), __('لوازم خانگی', 'hesabix2'), __('زنجیره فروشگاهی', 'hesabix2')),
            'related'     => array('inventory', 'loyalty', 'invoicing', 'warranty', 'tax-moudian'),
            'rich'        => array(
                'stats' => array(
                    array('value' => 'N', 'label' => __('شعبه روی یک پنل', 'hesabix2')),
                    array('value' => '1', 'label' => __('امتیاز از خرید واقعی', 'hesabix2')),
                    array('value' => 'مودیان', 'label' => __('از فاکتور شعبه', 'hesabix2')),
                    array('value' => 'AI', 'label' => __('گزارش فروش روز', 'hesabix2')),
                ),
                'flow_title' => __('روز فروشگاه در آرک', 'hesabix2'),
                'flow'       => array(
                    array('title' => __('صندوق', 'hesabix2'), 'text' => __('فاکتور', 'hesabix2')),
                    array('title' => __('انبار', 'hesabix2'), 'text' => __('خروج خودکار', 'hesabix2')),
                    array('title' => __('باشگاه', 'hesabix2'), 'text' => __('امتیاز', 'hesabix2')),
                    array('title' => __('مالی', 'hesabix2'), 'text' => __('سند و مودیان', 'hesabix2')),
                    array('title' => __('مدیر', 'hesabix2'), 'text' => __('داشبورد شعب', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('زنجیره یعنی یک عدد برای همه شعب', 'hesabix2'),
                    'paragraphs' => array(
                        __('نقش صندوق‌دار و مدیر انبار جداست؛ کالا یکی است. وقتی شعبه موجودی منفی می‌فروشد، سیستم باید همان لحظه بگوید — نه در جلسه ماهانه.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('شعبه و انبار', 'hesabix2'), 'text' => __('هر نقطه فروش یک انبار.', 'hesabix2')),
                array('title' => __('سیاست قیمت و وفاداری', 'hesabix2'), 'text' => __('لیست قیمت و باشگاه.', 'hesabix2')),
                array('title' => __('فروش روزانه', 'hesabix2'), 'text' => __('صندوق، گزارش، مودیان.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('آفلاین شعبه؟', 'hesabix2'), 'a' => __('هسته ابری است؛ اپ ویندوز و اندروید برای کار روی دستگاه فروشگاه در دسترس است. جزئیات سناریوی آفلاین در دانشنامه.', 'hesabix2')),
            ),
        ),
        'for-online' => array(
            'slug'        => 'for-online',
            'title'       => __('برای فروش آنلاین و مارکت‌پلیس', 'hesabix2'),
            'badge'       => __('کانال', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('ووکامرس، دیجی‌کالا، باسلام، چت سایت و مودیان — سفارش از هر کانال روی یک انبار و یک مالی.', 'hesabix2'),
            'intro'       => __('فروش آنلاین وقتی می‌ترکد که سفارش سایت با موجودی انبار قاطی نشود. آرک ووکامرس، مارکت‌پلیس و چت را به همان کالایی وصل می‌کند که فاکتور حضوری می‌فروشد. ایجنت سفارش معوق و موجودی کانال را گزارش می‌کند.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('حسابداری فروشگاه اینترنتی | ووکامرس و حسابیکس', 'hesabix2'),
            'seo_description' => __('اتصال ووکامرس، دیجی‌کالا و باسلام به حسابداری و انبار حسابیکس. سفارش چندکاناله، مودیان و چت روی یک پنل.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('سفارش خودکار', 'hesabix2'), 'text' => __('از فروشگاه به آرک بدون کپی دستی.', 'hesabix2')),
                array('title' => __('موجودی واحد', 'hesabix2'), 'text' => __('سایت و مارکت‌پلیس از یک کاردکس.', 'hesabix2')),
                array('title' => __('گفتگو روی پرونده', 'hesabix2'), 'text' => __('چت سایت همان CRM است.', 'hesabix2')),
            ),
            'features'    => array(
                __('افزونه ووکامرس (ArcWOC)', 'hesabix2'),
                __('اتصال دیجی‌کالا و باسلام', 'hesabix2'),
                __('چت وب وردپرس', 'hesabix2'),
                __('مودیان روی فاکتور آنلاین', 'hesabix2'),
                __('باشگاه روی خرید واقعی', 'hesabix2'),
            ),
            'use_cases'   => array(__('فروشگاه وردپرس', 'hesabix2'), __('فروشنده مارکت‌پلیس', 'hesabix2'), __('برند چندکاناله', 'hesabix2')),
            'related'     => array('integrations', 'online-business', 'live-chat', 'inventory', 'tax-moudian'),
            'rich'        => array(
                'stats' => array(
                    array('value' => '۳+', 'label' => __('کانال روی یک انبار', 'hesabix2')),
                    array('value' => 'WOC', 'label' => __('افزونه ووکامرس', 'hesabix2')),
                    array('value' => 'چت', 'label' => __('سرنخ روی CRM', 'hesabix2')),
                    array('value' => 'MCP', 'label' => __('گزارش سفارش کانال', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('چند ویترین، یک حقیقت', 'hesabix2'),
                    'paragraphs' => array(
                        __('سفارش دیجی‌کالا نباید موجودی سایت را نادیده بگیرد. آرک کانال‌ها را به کالا و مشتری واحد می‌آورد تا packing و مالی یکی باشند.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('اتصال فروشگاه', 'hesabix2'), 'text' => __('ArcWOC یا مارکت‌پلیس.', 'hesabix2')),
                array('title' => __('نقشه کالا', 'hesabix2'), 'text' => __('SKU سایت = کالای آرک.', 'hesabix2')),
                array('title' => __('سفارش به انبار', 'hesabix2'), 'text' => __('خروج و فاکتور خودکار.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('فقط وردپرس؟', 'hesabix2'), 'a' => __('ووکامرس آماده است؛ کانال دیگر با API و اتصال مارکت‌پلیس. فروش اختصاصی را می‌توانید با وب‌هوک وصل کنید.', 'hesabix2')),
            ),
        ),
        'for-pakhsh' => array(
            'slug'        => 'for-pakhsh',
            'title'       => __('برای پخش، عمده و شبکه توزیع', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('ویزیت، مسیر، سهمیه، تحویل و وصول — بدون جدا شدن میدان از انبار و مالی.', 'hesabix2'),
            'intro'       => __('پخش جغرافیای مشتری، سرعت سفارش و ریسک اعتبار را هم‌زمان دارد. آرک سفارش ویزیتور را به موجودی، اعتبار و خزانه وصل می‌کند. از پخش سرد غذایی تا شبکه دارویی، سیاست را روی همان مشتری می‌گذارید.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار پخش مویرگی | حسابیکس آرک', 'hesabix2'),
            'seo_description' => __('مدیریت ویزیت، توزیع، مطالبات و موجودی شبکه پخش در حسابیکس. یکپارچه با انبار، CRM و دستیار MCP.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('اعتبار در میدان', 'hesabix2'), 'text' => __('سفارش بیش از سقف مشتری ثبت نمی‌شود.', 'hesabix2')),
                array('title' => __('مسیر و عملکرد', 'hesabix2'), 'text' => __('ویزیتور و موزع روی داده زنده.', 'hesabix2')),
                array('title' => __('وصول', 'hesabix2'), 'text' => __('مانده همان پرونده CRM است.', 'hesabix2')),
            ),
            'features'    => array(
                __('پخش مویرگی و اسناد توزیع', 'hesabix2'),
                __('عملیات میدانی و جغرافیا', 'hesabix2'),
                __('چند انبار و مراکز توزیع', 'hesabix2'),
                __('سیاست تخفیف و سهمیه', 'hesabix2'),
                __('خزانه و چک همراه وصول', 'hesabix2'),
            ),
            'use_cases'   => array(__('پخش غذایی', 'hesabix2'), __('پخش دارو', 'hesabix2'), __('عمده صنعتی', 'hesabix2')),
            'related'     => array('distribution', 'inventory', 'treasury', 'crm', 'for-food'),
            'rich'        => array(
                'stats' => array(
                    array('value' => 'میدان', 'label' => __('سفارش = سند انبار', 'hesabix2')),
                    array('value' => 'اعتبار', 'label' => __('سقف روی مشتری', 'hesabix2')),
                    array('value' => '۰', 'label' => __('اپ جدا از دفتر', 'hesabix2')),
                    array('value' => 'AI', 'label' => __('گزارش منطقه', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('شبکه توزیع همان کسب‌وکار است، نه یک ماژول فرعی', 'hesabix2'),
                    'paragraphs' => array(
                        __('تأخیر تحویل، برگشت و چک تاریخ‌دار اگر در سیستم جدا باشد، سود محصول دروغ می‌شود. آرک پخش را روی فاکتور، کاردکس و خزانه می‌نشاند.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('مشتری و منطقه', 'hesabix2'), 'text' => __('CRM و مسیر.', 'hesabix2')),
                array('title' => __('سفارش و تخصیص', 'hesabix2'), 'text' => __('موجودی و سهمیه.', 'hesabix2')),
                array('title' => __('تحویل و وصول', 'hesabix2'), 'text' => __('موزع و خزانه.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('برای عمده بدون ویزیتور؟', 'hesabix2'), 'a' => __('بله؛ فاکتور عمده، چند انبار و مطالبات بدون ماژول میدانی هم کار می‌کند. ویزیت را وقتی نیاز دارید روشن کنید.', 'hesabix2')),
            ),
        ),
        'for-factory' => array(
            'slug'        => 'for-factory',
            'title'       => __('برای کارخانه و تولید', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('BOM، سفارش ساخت، مواد، بهای تمام‌شده و فروش — یک هسته از خط تولید تا فاکتور.', 'hesabix2'),
            'intro'       => __('تولید بدون وصل به انبار و مالی فقط برنامه روی کاغذ است. آرک فرمول ساخت و سفارش تولید را به کاردکس و دفتر می‌برد. ایجنت موجودی مواد و وضعیت سفارش را از داده خط می‌خواند — همان API که فاکتور را صادر می‌کند.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار مدیریت کارخانه | تولید در حسابیکس', 'hesabix2'),
            'seo_description' => __('BOM، سفارش تولید، انبار مواد و بهای تمام‌شده در حسابیکس آرک. مناسب کارگاه تا کارخانه.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('مواد واقعی', 'hesabix2'), 'text' => __('مصرف از کاردکس است، نه حدس تولید.', 'hesabix2')),
                array('title' => __('بهای تمام‌شده', 'hesabix2'), 'text' => __('تولید به حسابداری می‌نشیند.', 'hesabix2')),
                array('title' => __('قول فروش', 'hesabix2'), 'text' => __('موجودی محصول از همان سفارشی که ساخته شده.', 'hesabix2')),
            ),
            'features'    => array(
                __('BOM و ساختار محصول', 'hesabix2'),
                __('سفارش ساخت', 'hesabix2'),
                __('چند انبار مواد و محصول', 'hesabix2'),
                __('دارایی ثابت خط تولید', 'hesabix2'),
                __('حقوق و بهای پرسنل تولید', 'hesabix2'),
            ),
            'use_cases'   => array(__('قطعه‌سازی', 'hesabix2'), __('غذایی', 'hesabix2'), __('صنایع فلزی', 'hesabix2')),
            'related'     => array('production', 'inventory', 'fixed-assets', 'payroll', 'accounting'),
            'rich'        => array(
                'stats' => array(
                    array('value' => 'BOM', 'label' => __('فرمول روی کالای فروش', 'hesabix2')),
                    array('value' => 'GL', 'label' => __('تولید در دفتر', 'hesabix2')),
                    array('value' => '0', 'label' => __('نرم‌افزار تولید جدا', 'hesabix2')),
                    array('value' => 'MCP', 'label' => __('وضعیت سفارش ساخت', 'hesabix2')),
                ),
                'flow_title' => __('خط تا مشتری', 'hesabix2'),
                'flow'       => array(
                    array('title' => __('مواد', 'hesabix2'), 'text' => __('خرید و انبار', 'hesabix2')),
                    array('title' => __('BOM', 'hesabix2'), 'text' => __('فرمول', 'hesabix2')),
                    array('title' => __('ساخت', 'hesabix2'), 'text' => __('سفارش تولید', 'hesabix2')),
                    array('title' => __('محصول', 'hesabix2'), 'text' => __('ورود انبار', 'hesabix2')),
                    array('title' => __('فروش', 'hesabix2'), 'text' => __('فاکتور', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('کارخانه کوچک و مجتمع بزرگ، یک مدل داده', 'hesabix2'),
                    'paragraphs' => array(
                        __('کارگاه با یک BOM شروع می‌کند. کارخانه چند انبار، دارایی خط و حقوق را روشن می‌کند. هسته عوض نمی‌شود؛ نقش و افزونه اضافه می‌شود.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('کالا و BOM', 'hesabix2'), 'text' => __('مواد و محصول.', 'hesabix2')),
                array('title' => __('سفارش ساخت', 'hesabix2'), 'text' => __('برنامه و مصرف.', 'hesabix2')),
                array('title' => __('بهای تمام‌شده', 'hesabix2'), 'text' => __('سند و گزارش.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('جایگزین MES است؟', 'hesabix2'), 'a' => __('تمرکز آرک روی سفارش ساخت، مواد، انبار و مالی است. لایه کنترل ماشین را با API و ایجنت می‌توانید وصل کنید.', 'hesabix2')),
            ),
        ),
        'for-food' => array(
            'slug'        => 'for-food',
            'title'       => __('برای صنایع غذایی', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('فسادپذیری، پخش سرد و گرم، تاریخ مصرف و بهای تمام‌شده — روی یک جریان از کارخانه تا فروشگاه.', 'hesabix2'),
            'intro'       => __('غذایی هم تولید است هم پخش. آرک BOM و سفارش ساخت را به شبکه توزیع و مطالبات وصل می‌کند تا کالای فسادپذیر روی موجودی دروغین فروخته نشود. ایجنت می‌تواند موجودی نزدیک انقضا و عملکرد مسیر را بپرسد.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار حسابداری صنایع غذایی | حسابیکس', 'hesabix2'),
            'seo_description' => __('تولید، انبار و پخش صنایع غذایی در حسابیکس آرک. BOM، توزیع مویرگی و مالی یکپارچه.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('از خط تا موزع', 'hesabix2'), 'text' => __('محصول ساخته‌شده همان کالای پخش است.', 'hesabix2')),
                array('title' => __('سرعت میدان', 'hesabix2'), 'text' => __('سفارش ویزیت روی موجودی واقعی.', 'hesabix2')),
                array('title' => __('سود محصول', 'hesabix2'), 'text' => __('بهای تمام‌شده کنار سیاست فروش.', 'hesabix2')),
            ),
            'features'    => array(
                __('تولید و BOM', 'hesabix2'),
                __('پخش مویرگی', 'hesabix2'),
                __('چند انبار سرد و خشک', 'hesabix2'),
                __('مطالبات و چک', 'hesabix2'),
                __('مودیان', 'hesabix2'),
            ),
            'use_cases'   => array(__('لبنی', 'hesabix2'), __('کنسرو و پروتئین', 'hesabix2'), __('پخش غذایی', 'hesabix2')),
            'related'     => array('production', 'distribution', 'inventory', 'for-pakhsh', 'for-factory'),
            'rich'        => array(
                'stats' => array(
                    array('value' => '1', 'label' => __('کالا از خط تا ویزیت', 'hesabix2')),
                    array('value' => 'پخش', 'label' => __('سفارش روی موجودی', 'hesabix2')),
                    array('value' => '0', 'label' => __('جزیره تولید و توزیع', 'hesabix2')),
                    array('value' => 'AI', 'label' => __('گزارش مسیر و موجودی', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('غذایی یعنی زمان در موجودی', 'hesabix2'),
                    'paragraphs' => array(
                        __('تأخیر بین تولید و توزیع یعنی ضایعات. آرک سفارش ساخت و سفارش پخش را روی یک کاردکس می‌گذارد تا تصمیم تأمین با داده باشد.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('تولید', 'hesabix2'), 'text' => __('BOM و ورود محصول.', 'hesabix2')),
                array('title' => __('تخصیص به پخش', 'hesabix2'), 'text' => __('انبار و سهمیه.', 'hesabix2')),
                array('title' => __('ویزیت و وصول', 'hesabix2'), 'text' => __('میدان و خزانه.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('بچ و تاریخ مصرف؟', 'hesabix2'), 'a' => __('ردیابی موجودی و ویژگی کالا در انبار پشتیبانی می‌شود؛ سیاست انقضای عملیاتی را روی همان کالا تنظیم می‌کنید.', 'hesabix2')),
            ),
        ),
        'for-pharma' => array(
            'slug'        => 'for-pharma',
            'title'       => __('برای دارو و تجهیزات پزشکی', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('کنترل موجودی حساس، پخش، سریال و انطباق مالیاتی — با ردپای حسابرسی روی هر سند.', 'hesabix2'),
            'intro'       => __('دارو یعنی کنترل، سریال و توزیع دقیق. آرک انبار، پخش، گارانتی تجهیزات و مودیان را روی یک دفتر می‌گذارد. دسترسی نقش‌دار است؛ ایجنت فقط در محدوده همان نقش گزارش می‌دهد.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار پخش و حسابداری دارو | حسابیکس', 'hesabix2'),
            'seo_description' => __('انبار، پخش و مالی صنعت دارو در حسابیکس آرک. کنترل موجودی، سریال، مودیان و دسترسی نقش‌دار.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('موجودی قابل اتکا', 'hesabix2'), 'text' => __('کاردکس و چند انبار برای کالای حساس.', 'hesabix2')),
                array('title' => __('توزیع کنترل‌شده', 'hesabix2'), 'text' => __('سهمیه و اعتبار مشتری پخش.', 'hesabix2')),
                array('title' => __('انطباق', 'hesabix2'), 'text' => __('مودیان و ردپای سند.', 'hesabix2')),
            ),
            'features'    => array(
                __('انبار و کاردکس', 'hesabix2'),
                __('پخش و عملیات میدانی', 'hesabix2'),
                __('گارانتی تجهیزات', 'hesabix2'),
                __('مودیان و حسابرسی', 'hesabix2'),
                __('نقش و دسترسی ریز', 'hesabix2'),
            ),
            'use_cases'   => array(__('پخش دارو', 'hesabix2'), __('تجهیزات پزشکی', 'hesabix2'), __('تولید دارو', 'hesabix2')),
            'related'     => array('distribution', 'inventory', 'warranty', 'tax-moudian', 'production'),
            'rich'        => array(
                'stats' => array(
                    array('value' => 'RBAC', 'label' => __('نقش روی هر سند', 'hesabix2')),
                    array('value' => 'سریال', 'label' => __('گارانتی و ردیابی', 'hesabix2')),
                    array('value' => 'مودیان', 'label' => __('صورتحساب الکترونیک', 'hesabix2')),
                    array('value' => 'MCP', 'label' => __('گزارش در محدوده نقش', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('حساسیت دارو یعنی یک منبع حقیقت', 'hesabix2'),
                    'paragraphs' => array(
                        __('موجودی اشتباه در دارو گران تمام می‌شود. آرک فروش، پخش و انبار را جدا نگه نمی‌دارد؛ مجوز را ریز می‌کند.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('کالا و کنترل', 'hesabix2'), 'text' => __('انبار و سریال.', 'hesabix2')),
                array('title' => __('توزیع', 'hesabix2'), 'text' => __('سهمیه و مسیر.', 'hesabix2')),
                array('title' => __('انطباق', 'hesabix2'), 'text' => __('مودیان و حسابرسی.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('جایگزین سامانه‌های رگولاتوری است؟', 'hesabix2'), 'a' => __('آرک عملیات مالی، انبار و پخش را یکپارچه می‌کند و به مودیان وصل است. الزام خاص هر سامانه رگولاتوری را جدا بررسی کنید.', 'hesabix2')),
            ),
        ),
        'for-energy' => array(
            'slug'        => 'for-energy',
            'title'       => __('برای نفت، گاز، پالایش و پتروشیمی', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('پروژه، دارایی سنگین، چند ارز، بهای تمام‌شده و دسترسی نقش‌دار — روی پلتفرمی که از مغازه تا مجتمع مقیاس می‌گیرد.', 'hesabix2'),
            'intro'       => __('مجتمع صنعتی داده زیاد، دارایی زیاد و کنترل زیاد می‌خواهد. آرک دفتر کل، دارایی ثابت، پروژه، تولید، خزانه چندارزی و ایجنت مجوزدار را در یک هسته متن‌باز نگه می‌دارد. استقرار ابری یا روی زیرساخت خودتان.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('ERP صنایع انرژی | حسابیکس آرک', 'hesabix2'),
            'seo_description' => __('مدیریت مالی، دارایی ثابت، پروژه و تولید برای صنایع انرژی در حسابیکس. متن‌باز، نقش‌دار و عامل‌محور.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('دارایی و استهلاک', 'hesabix2'), 'text' => __('پلاک خط و تراز یکی هستند.', 'hesabix2')),
                array('title' => __('پروژه', 'hesabix2'), 'text' => __('هزینه کار روی کد قابل دفاع.', 'hesabix2')),
                array('title' => __('عامل با مجوز', 'hesabix2'), 'text' => __('MCP فقط در نقش شما گزارش می‌دهد.', 'hesabix2')),
            ),
            'features'    => array(
                __('دفتر کل، تراز و صورت‌های مالی', 'hesabix2'),
                __('دارایی ثابت و استهلاک', 'hesabix2'),
                __('پروژه و بهای تمام‌شده', 'hesabix2'),
                __('چند ارز و تسهیلات', 'hesabix2'),
                __('تولید و انبار صنعتی', 'hesabix2'),
                __('حقوق و سازمان', 'hesabix2'),
            ),
            'use_cases'   => array(__('پتروشیمی', 'hesabix2'), __('پالایش', 'hesabix2'), __('پیمان انرژی', 'hesabix2')),
            'related'     => array('fixed-assets', 'projects', 'production', 'payroll', 'treasury', 'agents'),
            'rich'        => array(
                'stats' => array(
                    array('value' => 'On-prem', 'label' => __('یا ابر؛ انتخاب شما', 'hesabix2')),
                    array('value' => 'FX', 'label' => __('چند ارز و تسهیلات', 'hesabix2')),
                    array('value' => 'GPL', 'label' => __('کد قابل حسابرسی', 'hesabix2')),
                    array('value' => 'RBAC', 'label' => __('ایجنت داخل نقش', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('مقیاس صنعتی بدون قفل فروشنده', 'hesabix2'),
                    'paragraphs' => array(
                        __('README آرک برای بار بالا CPU، RAM و دیسک را جدا توصیه می‌کند؛ یعنی استقرار بزرگ در معماری دیده شده. شما کد را می‌خوانید، فورک می‌کنید، روی سرور خودتان می‌گذارید.', 'hesabix2'),
                        __('تفاوت حسابیکس با ERPهای بسته‌ی سازمانی این است که ایجنت و MCP روی همان API داخلی کار می‌کنند — نه لایه گزارش جدا.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('دفتر و نقش', 'hesabix2'), 'text' => __('ساختار حساب و دسترسی.', 'hesabix2')),
                array('title' => __('دارایی و پروژه', 'hesabix2'), 'text' => __('پلاک و کد هزینه.', 'hesabix2')),
                array('title' => __('عملیات و ایجنت', 'hesabix2'), 'text' => __('تولید، خزانه، MCP.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('روی سرور داخلی نصب می‌شود؟', 'hesabix2'), 'a' => __('بله. نصب با اسکریپت رسمی روی اوبونتو/دبیان و گزینه داکر بک‌اند در مخزن آرک مستند است.', 'hesabix2')),
            ),
        ),
        'for-services' => array(
            'slug'        => 'for-services',
            'title'       => __('برای خدمات، تعمیرگاه و تیم فنی', 'hesabix2'),
            'badge'       => __('صنعت', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('پذیرش کار، قطعه، اجرت، گارانتی و فاکتور — پرونده مشتری از چت تا تحویل یکی است.', 'hesabix2'),
            'intro'       => __('خدمات بدون پرونده واحد، قول و قطعه را گم می‌کند. آرک تعمیرگاه، گارانتی، CRM و انبار قطعه را یکی می‌کند. مشتری در بله پیگیری می‌کند؛ شما همان کارت تعمیر را می‌بینید.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('نرم‌افزار تعمیرگاه و خدمات | حسابیکس', 'hesabix2'),
            'seo_description' => __('پذیرش تعمیر، قطعه، گارانتی و فاکتور خدمات در حسابیکس. مناسب تعمیرگاه، خدمات پس از فروش و تیم فنی.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('کارت کار', 'hesabix2'), 'text' => __('وضعیت تعمیر شفاف است.', 'hesabix2')),
                array('title' => __('قطعه واقعی', 'hesabix2'), 'text' => __('مصرف از انبار.', 'hesabix2')),
                array('title' => __('گفتگو', 'hesabix2'), 'text' => __('چت و پیام‌رسان روی همان مشتری.', 'hesabix2')),
            ),
            'features'    => array(
                __('تعمیرگاه', 'hesabix2'),
                __('گارانتی', 'hesabix2'),
                __('CRM و چت', 'hesabix2'),
                __('انبار قطعه', 'hesabix2'),
                __('فاکتور خدمات', 'hesabix2'),
            ),
            'use_cases'   => array(__('تعمیرگاه', 'hesabix2'), __('خدمات پس از فروش', 'hesabix2'), __('تیم فنی پروژه', 'hesabix2')),
            'related'     => array('repair-shop', 'warranty', 'crm', 'live-chat', 'inventory'),
            'rich'        => array(
                'stats' => array(
                    array('value' => '1', 'label' => __('پرونده از پذیرش تا فاکتور', 'hesabix2')),
                    array('value' => 'قطعه', 'label' => __('از کاردکس', 'hesabix2')),
                    array('value' => 'چت', 'label' => __('پیگیری مشتری', 'hesabix2')),
                    array('value' => 'AI', 'label' => __('وضعیت کارت کار', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('خدمات یعنی زمان و قطعه، نه فقط فاکتور', 'hesabix2'),
                    'paragraphs' => array(
                        __('اگر پذیرش در کاغذ باشد و قطعه در اکسل، حاشیه خدمات می‌پرد. آرک کارت کار را به انبار و مالی می‌چسباند.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('پذیرش', 'hesabix2'), 'text' => __('مشتری و ایراد.', 'hesabix2')),
                array('title' => __('تعمیر', 'hesabix2'), 'text' => __('قطعه و مراحل.', 'hesabix2')),
                array('title' => __('تحویل', 'hesabix2'), 'text' => __('فاکتور و گارانتی.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('برای مشاور بدون قطعه؟', 'hesabix2'), 'a' => __('فاکتور خدمات، CRM و پروژه کافی است؛ تعمیرگاه را روشن نکنید.', 'hesabix2')),
            ),
        ),
        'for-holding' => array(
            'slug'        => 'for-holding',
            'title'       => __('برای هلدینگ، چند شرکت و سازمان بزرگ', 'hesabix2'),
            'badge'       => __('مقیاس', 'hesabix2'),
            'kind'        => 'industry',
            'lead'        => __('چند کسب‌وکار، نقش ریز، چند ارز، دارایی، حقوق و ایجنت مجوزدار — بدون قفل فروشنده.', 'hesabix2'),
            'intro'       => __('سازمان بزرگ در حسابیکس یعنی چند کسب‌وکار، عضویت، نقش و گزارش تجمیعی روی هسته واحد. متن‌باز است؛ می‌توانید روی زیرساخت خود نصب کنید، API را به BI وصل کنید، ایجنت را در محدوده نقش راه بدهید.', 'hesabix2'),
            'page_design' => 'rich',
            'seo_title'   => __('ERP سازمانی متن‌باز | حسابیکس آرک', 'hesabix2'),
            'seo_description' => __('چندشرکتی، نقش، چند ارز، دارایی و ایجنت MCP در حسابیکس. مناسب هلدینگ و سازمان بزرگ؛ ابری یا نصب داخلی.', 'hesabix2'),
            'benefits'    => array(
                array('title' => __('چند کسب‌وکار', 'hesabix2'), 'text' => __('شرکت‌های گروه جدا، هسته یکی.', 'hesabix2')),
                array('title' => __('حاکمیت دسترسی', 'hesabix2'), 'text' => __('نقش، ایجنت و API با همان RBAC.', 'hesabix2')),
                array('title' => __('مالکیت کد', 'hesabix2'), 'text' => __('GPL؛ حسابرسی و سفارشی‌سازی.', 'hesabix2')),
            ),
            'features'    => array(
                __('چند کسب‌وکار و عضویت', 'hesabix2'),
                __('دفتر کل، تراز، جریان وجوه', 'hesabix2'),
                __('دارایی ثابت و حقوق', 'hesabix2'),
                __('چند ارز و تسهیلات', 'hesabix2'),
                __('پروژه و تولید', 'hesabix2'),
                __('MCP و ایجنت سازمانی', 'hesabix2'),
            ),
            'use_cases'   => array(__('هلدینگ', 'hesabix2'), __('گروه صنعتی', 'hesabix2'), __('سازمان چندشعبه', 'hesabix2')),
            'related'     => array('accounting', 'payroll', 'fixed-assets', 'projects', 'agents', 'for-energy'),
            'rich'        => array(
                'stats' => array(
                    array('value' => 'N', 'label' => __('کسب‌وکار در یک استقرار', 'hesabix2')),
                    array('value' => 'GPL-۳', 'label' => __('کد قابل حسابرسی', 'hesabix2')),
                    array('value' => 'API', 'label' => __('اتصال BI و سیستم داخلی', 'hesabix2')),
                    array('value' => 'MCP', 'label' => __('دستیار داخل نقش', 'hesabix2')),
                ),
            ),
            'sections'    => array(
                array(
                    'title'      => __('سازمان بزرگ یعنی کنترل، نه پیچیدگی تزئینی', 'hesabix2'),
                    'paragraphs' => array(
                        __('پشتیبانی سازمانی حسابیکس برای قرارداد همراهی است؛ هسته همچنان رایگان و متن‌باز می‌ماند. ایجنت جایگزین کمیته مالی نیست؛ سرعت گزارش را در همان مجوز بالا می‌برد.', 'hesabix2'),
                    ),
                ),
            ),
            'how_it_works' => array(
                array('title' => __('استقرار', 'hesabix2'), 'text' => __('ابر یا سرور داخلی.', 'hesabix2')),
                array('title' => __('کسب‌وکار و نقش', 'hesabix2'), 'text' => __('شرکت‌های گروه و دسترسی.', 'hesabix2')),
                array('title' => __('یکپارچه و ایجنت', 'hesabix2'), 'text' => __('API، MCP، گزارش.', 'hesabix2')),
            ),
            'faq' => array(
                array('q' => __('تلفیق صورت‌های مالی گروه؟', 'hesabix2'), 'a' => __('هر کسب‌وکار دفتر جدا دارد؛ تجمیع مدیریتی از گزارش و API. سناریوی تلفیق قانونی را با تیم مالی‌تان طراحی می‌کنید.', 'hesabix2')),
            ),
        ),
    );
}
