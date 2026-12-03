<?php
/**
 * محتوای داستان برای ماژول‌های هسته (مالی، فروش، انبار، ارتباط)
 *
 * @package Hesabix2
 */

defined('ABSPATH') || exit;

/**
 * @return array<string, array<string, mixed>>
 */
function hesabix2_module_pages_unique_core() {
    if (!function_exists('hesabix2_unique_story')) {
        return array();
    }

    return array(
        'accounting' => hesabix2_unique_story(array(
            'skin'             => 'accounting',
            'hero_visual'      => 'ledger',
            'hero_panel_title' => __('دفتر کل زنده', 'hesabix2'),
            'lead'             => __('تراز، دفتر، مراکز و بستن دوره — روی همان داده‌ای که فاکتور و خزانه می‌سازند.', 'hesabix2'),
            'intro'            => __('حسابداری وقتی از فروش و خزانه جدا باشد، صورت‌های مالی دیر و پر از اصلاحیه می‌شوند. دفتر کل آرک سند را از فاکتور، دریافت، حقوق، تولید و دارایی می‌گیرد. تفصیلی، مرکز هزینه و گزارش قانونی روی یک منبع حقیقت است. مدیر خلاصه را از پیام‌رسان می‌بیند؛ حسابدار در پنل بستن دوره را کنترل می‌کند.', 'hesabix2'),
            'cta_title'        => __('دفتر را به عملیات وصل کنید', 'hesabix2'),
            'cta_text'         => __('چارت حساب را در آرک بسازید؛ اولین سند از فاکتور بیاید، نه از اکسل.', 'hesabix2'),
            'cta_primary'      => __('شروع حسابداری آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('سند از عملیات', 'hesabix2'), 'text' => __('فروش، خزانه و حقوق دفتر را پر می‌کنند.', 'hesabix2')),
                array('title' => __('گزارش قانونی', 'hesabix2'), 'text' => __('تراز و دفاتر برای دوره و تفصیلی.', 'hesabix2')),
                array('title' => __('بستن کنترل‌شده', 'hesabix2'), 'text' => __('دوره قفل می‌شود؛ اصلاح با سند.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('دفتر کل به‌عنوان ستون فقرات ERP', 'hesabix2'),
                    'paragraphs' => array(
                        __('چارت حساب، تفصیلی اشخاص و مراکز، مبنای هر گزارش مدیریتی است. اگر سند دستی تنها راه باشد، عملیات از مالی جدا می‌ماند. آرک الگوی سند را به ماژول‌ها می‌دهد تا حسابدار استثنا را ببندد، نه کل روز را.', 'hesabix2'),
                        __('گزارش‌های تراز آزمایشی، دفتر روزنامه و معین برای کنترل دوره‌اند. صورت‌های مالی وقتی معنا دارند که خزانه و انبار همان دوره را بسته باشند. ایجنت می‌تواند مانده حساب را با مجوز بخواند؛ بستن دوره کار انسان است.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('چارت و تفصیلی چندسطحی', 'hesabix2'),
                        __('مراکز هزینه و پروژه‌ای', 'hesabix2'),
                        __('اسناد خودکار از ماژول‌های عملیاتی', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('از مغازه تا هلدینگ روی یک دفتر', 'hesabix2'),
                    'paragraphs' => array(
                        __('مغازه چند حساب کافی دارد. هلدینگ چند شرکت، ارز و تجمیع می‌خواهد. هسته عوض نمی‌شود؛ نقش و ساختار حساب پیچیده‌تر می‌شود. این همان حرف حسابیکس است: ERP را ساده روشن کنید، نه اینکه حسابداری را کوچک نگه دارید.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('stats', 'capabilities', 'groups', 'chart', 'compare'),
                'capabilities_title' => __('آنچه دفتر کل آرک باید بسازد', 'hesabix2'),
                'capabilities_lead'  => __('کنترل، گزارش و اتصال عملیاتی — نه فقط ثبت سند دستی.', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('چارت و تفصیلی', 'hesabix2'), 'text' => __('ساختار حساب، اشخاص و مراکز برای گزارش قانونی و مدیریتی.', 'hesabix2')),
                    array('title' => __('اسناد الگوی‌دار', 'hesabix2'), 'text' => __('فروش، خزانه، حقوق و تولید سند می‌سازند؛ استثنا دستی می‌ماند.', 'hesabix2')),
                    array('title' => __('تراز و دفاتر', 'hesabix2'), 'text' => __('آزمایشی، معین، روزنامه و مرور حساب در دوره.', 'hesabix2')),
                    array('title' => __('بستن دوره', 'hesabix2'), 'text' => __('قفل کنترل‌شده؛ اصلاح با سند دوره بعد یا اصلاحی.', 'hesabix2')),
                    array('title' => __('چند ارز و شرکت', 'hesabix2'), 'text' => __('برای هلدینگ و بازرگانی؛ گزارش در ارز پایه.', 'hesabix2')),
                    array('title' => __('خواندن با ایجنت', 'hesabix2'), 'text' => __('مانده حساب با نقش؛ بدون کپی دفتر در بات.', 'hesabix2')),
                ),
                'groups_title' => __('لایه‌های مالی', 'hesabix2'),
                'groups' => array(
                    array('title' => __('ساختار', 'hesabix2'), 'items' => array(__('چارت حساب', 'hesabix2'), __('تفصیلی', 'hesabix2'), __('مراکز', 'hesabix2'))),
                    array('title' => __('ثبت', 'hesabix2'), 'items' => array(__('سند خودکار', 'hesabix2'), __('سند دستی', 'hesabix2'), __('الگو', 'hesabix2'))),
                    array('title' => __('کنترل', 'hesabix2'), 'items' => array(__('تراز آزمایشی', 'hesabix2'), __('مغایرت', 'hesabix2'), __('بستن', 'hesabix2'))),
                    array('title' => __('گزارش', 'hesabix2'), 'items' => array(__('سود و زیان', 'hesabix2'), __('ترازنامه', 'hesabix2'), __('مرور حساب', 'hesabix2'))),
                ),
            ),
        )),
        'tax-moudian' => hesabix2_unique_story(array(
            'skin'             => 'tax',
            'hero_visual'      => 'tax',
            'hero_panel_title' => __('از فاکتور تا کارپوشه', 'hesabix2'),
            'lead'             => __('صورتحساب الکترونیکی از همان فروش آرک؛ مودیان جدا از فاکتور روز نیست.', 'hesabix2'),
            'intro'            => __('مشمولیت سامانه مودیان وقتی دردناک است که فاکتور داخلی یک عدد باشد و فایل مالیاتی عدد دیگر. آرک صورتحساب را از فروش می‌سازد: الگو، شناسه کالا/خدمت، وضعیت ارسال و خطا. هدف انطباق است، نه نرم‌افزار مالیاتی جدا که هر شب با فروش همگام شود.', 'hesabix2'),
            'cta_title'        => __('مودیان را به فروش روز بچسبانید', 'hesabix2'),
            'cta_text'         => __('الگوی صورتحساب را در آرک تنظیم کنید؛ ارسال از همان فاکتور انجام شود.', 'hesabix2'),
            'cta_primary'      => __('اتصال مودیان', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('یک منبع', 'hesabix2'), 'text' => __('فاکتور فروش همان صورتحساب است.', 'hesabix2')),
                array('title' => __('وضعیت ارسال', 'hesabix2'), 'text' => __('موفق، خطا، اصلاح و ابطال مشخص است.', 'hesabix2')),
                array('title' => __('رشد تدریجی', 'hesabix2'), 'text' => __('وقتی مشمول شدید روشن می‌کنید.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('انطباق بدون ورود دوباره', 'hesabix2'),
                    'paragraphs' => array(
                        __('شناسه کالا و خدمت، الگوی صورتحساب و خریدار از داده مشتری می‌آید. اصلاح و ابطال باید همان سند فروش را دنبال کند تا ممیز دو روایت نبیند.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('ارسال و پیگیری وضعیت', 'hesabix2'),
                        __('اصلاح و ابطال کنترل‌شده', 'hesabix2'),
                        __('گزارش خطا قبل از جریمه', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('برای صنف و برای شرکت مشمول', 'hesabix2'),
                    'paragraphs' => array(
                        __('مغازه ممکن است دیرتر مشمول شود؛ شرکت پخش از روز اول. هسته فروش یکی است. مودیان افزونه‌ای است که روی همان فاکتور سوار می‌شود.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('problems', 'capabilities', 'groups', 'flow'),
                'problems_title' => __('مودیان جدا از فروش', 'hesabix2'),
                'problems' => array(
                    array('title' => __('دو فاکتور', 'hesabix2'), 'text' => __('داخلی و سامانه با هم نمی‌خوانند.', 'hesabix2'), 'fix' => __('یک صدور؛ دو نما.', 'hesabix2')),
                    array('title' => __('خطای دیر', 'hesabix2'), 'text' => __('رد شدن شبانه بدون کارتابل.', 'hesabix2'), 'fix' => __('وضعیت ارسال روی همان فاکتور.', 'hesabix2')),
                    array('title' => __('ابطال بی‌اثر', 'hesabix2'), 'text' => __('فروش برگشت خورده ولی سامانه نه.', 'hesabix2'), 'fix' => __('اصلاح و ابطال در جریان فروش.', 'hesabix2')),
                ),
                'capabilities_title' => __('صورتحساب الکترونیکی روی آرک', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('ساخت از فاکتور', 'hesabix2'), 'text' => __('بدون ورود دوباره اقلام و مبلغ.', 'hesabix2')),
                    array('title' => __('الگو و شناسه', 'hesabix2'), 'text' => __('کالا/خدمت و نوع صورتحساب مطابق الزام.', 'hesabix2')),
                    array('title' => __('کارتابل وضعیت', 'hesabix2'), 'text' => __('موفق، خطا، در انتظار.', 'hesabix2')),
                    array('title' => __('اصلاح و ابطال', 'hesabix2'), 'text' => __('هم‌تراز با برگشت و اصلاح فروش.', 'hesabix2')),
                    array('title' => __('نقش و مجوز', 'hesabix2'), 'text' => __('ارسال فقط با نقش مالی/فروش مجاز.', 'hesabix2')),
                    array('title' => __('گزارش مشمولیت', 'hesabix2'), 'text' => __('چه فاکتورهایی هنوز نرفته‌اند.', 'hesabix2')),
                ),
                'groups_title' => __('جریان مودیان', 'hesabix2'),
                'groups' => array(
                    array('title' => __('آماده‌سازی', 'hesabix2'), 'items' => array(__('شناسه', 'hesabix2'), __('الگو', 'hesabix2'), __('خریدار', 'hesabix2'))),
                    array('title' => __('ارسال', 'hesabix2'), 'items' => array(__('صف', 'hesabix2'), __('وضعیت', 'hesabix2'), __('خطا', 'hesabix2'))),
                    array('title' => __('پس از ارسال', 'hesabix2'), 'items' => array(__('اصلاح', 'hesabix2'), __('ابطال', 'hesabix2'), __('گزارش', 'hesabix2'))),
                    array('title' => __('کنترل', 'hesabix2'), 'items' => array(__('مغایرت مبلغ', 'hesabix2'), __('نقش', 'hesabix2'), __('دوره', 'hesabix2'))),
                ),
            ),
        )),
        'invoicing' => hesabix2_unique_story(array(
            'skin'             => 'invoice',
            'hero_visual'      => 'pos',
            'hero_panel_title' => __('فاکتور روز', 'hesabix2'),
            'lead'             => __('صدور، پیش‌فاکتور، برگشت و چاپ — از پیام‌رسان تا صندوق؛ سند مالی خودکار.', 'hesabix2'),
            'intro'            => __('فاکتور قلب عملیات است. اگر صدور در یک ابزار باشد و موجودی در ابزار دیگر، فروش می‌فروشد چیزی را که نیست. آرک فاکتور را به کاردکس، مانده مشتری، خزانه و در صورت نیاز مودیان وصل می‌کند. پیش‌فاکتور، برگشت و انواع تسویه روی همان الگوست. مغازه سریع صادر می‌کند؛ پخش از سفارش ویزیت می‌سازد.', 'hesabix2'),
            'cta_title'        => __('اولین فاکتور را امروز بسازید', 'hesabix2'),
            'cta_text'         => __('کالا و مشتری را در آرک وارد کنید؛ فاکتور سند و موجودی را با هم حرکت می‌دهد.', 'hesabix2'),
            'cta_primary'      => __('صدور فاکتور در آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('سریع', 'hesabix2'), 'text' => __('صدور از پنل، اپ یا پیام‌رسان.', 'hesabix2')),
                array('title' => __('درست', 'hesabix2'), 'text' => __('موجودی و مانده همان لحظه.', 'hesabix2')),
                array('title' => __('قابل اتکا', 'hesabix2'), 'text' => __('سند مالی بدون ورود دوباره.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('انواع فروش روی یک موتور', 'hesabix2'),
                    'paragraphs' => array(
                        __('نقد، نسیه، پیش‌فاکتور، برگشت و فروش خدمات الگوهای جدا نیستند؛ وضعیت و اثر انبار فرق می‌کند. سیاست قیمت و تخفیف از مشتری و شعبه می‌آید.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('اثر آنی روی موجودی و مطالبات', 'hesabix2'),
                        __('چاپ، ارسال و بایگانی', 'hesabix2'),
                        __('اتصال به باشگاه و مودیان', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('صندوق، ویزیت، آنلاین', 'hesabix2'),
                    'paragraphs' => array(
                        __('کانال عوض می‌شود؛ فاکتور یکی است. فروشگاه اینترنتی سفارش می‌فرستد؛ صندوق حضوری همان کالا را کم می‌کند. Omni-channel یعنی سیاست قیمت و امتیاز مشتری بین کانال‌ها نشکند.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('channels', 'capabilities', 'groups', 'flow', 'stats'),
                'capabilities_title' => __('موتور فاکتور حسابیکس', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('صدور چندکاناله', 'hesabix2'), 'text' => __('پنل، اپ، پیام‌رسان و سفارش آنلاین روی یک شماره.', 'hesabix2')),
                    array('title' => __('پیش‌فاکتور تا قطعی', 'hesabix2'), 'text' => __('رزرو و تبدیل بدون دوباره‌کاری اقلام.', 'hesabix2')),
                    array('title' => __('برگشت و اصلاح', 'hesabix2'), 'text' => __('اثر معکوس روی انبار، باشگاه و در صورت نیاز مودیان.', 'hesabix2')),
                    array('title' => __('قیمت و تخفیف', 'hesabix2'), 'text' => __('سیاست مشتری، شعبه و کمپین.', 'hesabix2')),
                    array('title' => __('تسویه ترکیبی', 'hesabix2'), 'text' => __('نقد، کارت، نسیه و چک در همان فاکتور.', 'hesabix2')),
                    array('title' => __('سند خودکار', 'hesabix2'), 'text' => __('دفتر کل از فروش پر می‌شود.', 'hesabix2')),
                ),
                'groups_title' => __('از پیش‌فاکتور تا تسویه', 'hesabix2'),
                'groups' => array(
                    array('title' => __('صدور', 'hesabix2'), 'items' => array(__('کالا', 'hesabix2'), __('خدمت', 'hesabix2'), __('پیش‌فاکتور', 'hesabix2'))),
                    array('title' => __('اثر', 'hesabix2'), 'items' => array(__('انبار', 'hesabix2'), __('مانده', 'hesabix2'), __('باشگاه', 'hesabix2'))),
                    array('title' => __('پول', 'hesabix2'), 'items' => array(__('نقد', 'hesabix2'), __('کارت', 'hesabix2'), __('چک', 'hesabix2'))),
                    array('title' => __('پس از فروش', 'hesabix2'), 'items' => array(__('برگشت', 'hesabix2'), __('مودیان', 'hesabix2'), __('چاپ', 'hesabix2'))),
                ),
            ),
        )),
        'crm' => hesabix2_unique_story(array(
            'skin'             => 'crm',
            'hero_visual'      => 'people',
            'hero_panel_title' => __('پرونده مشتری', 'hesabix2'),
            'lead'             => __('سرنخ تا فروش و خدمات: پرونده‌ای که مانده، فاکتور و گفتگو را جدا نگه نمی‌دارد.', 'hesabix2'),
            'intro'            => __('CRM جزیره‌ای لیست تماس است؛ CRM روی ERP پرونده پول و تعهد است. در آرک شخص، فرصت، فعالیت و تیکت کنار مانده و فاکتور زندگی می‌کنند. فروشنده می‌بیند مشتری خوش‌حساب است یا نه. خدمات همان پرونده را برای گارانتی باز می‌کند. باشگاه امتیاز را از فاکتور می‌گیرد، نه از کارت جدا.', 'hesabix2'),
            'cta_title'        => __('فروش را به مانده وصل کنید', 'hesabix2'),
            'cta_text'         => __('اولین مشتری را در آرک بسازید؛ فاکتور و پیگیری روی همان پرونده بماند.', 'hesabix2'),
            'cta_primary'      => __('شروع CRM آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('۳۶۰ درجه', 'hesabix2'), 'text' => __('فروش، وصول، خدمات در یک پرونده.', 'hesabix2')),
                array('title' => __('فعالیت', 'hesabix2'), 'text' => __('تماس و پیگیری روی کارتابل.', 'hesabix2')),
                array('title' => __('اعتبار', 'hesabix2'), 'text' => __('سقف و خوش‌حسابی از خزانه.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('از اولین تماس تا تکرار خرید', 'hesabix2'),
                    'paragraphs' => array(
                        __('سرنخ، فرصت و تبدیل به مشتری نباید در شیت جدا باشد. فعالیت‌ها روی نقش‌اند. وقتی فروش بسته شد، همان شخص فاکتور می‌گیرد.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('پرونده مالی و ارتباطی یکی', 'hesabix2'),
                        __('کارتابل پیگیری فروش', 'hesabix2'),
                        __('اتصال به باشگاه و خدمات', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('طیف مشتری: صنف تا سازمانی', 'hesabix2'),
                    'paragraphs' => array(
                        __('مغازه چند مشتری محلی دارد؛ پخش هزاران نقطه. هلدینگ حساب سازمانی و چند شرکت. فیلدها و قیف را روشن می‌کنید؛ هسته شخص یکی است.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('spectrum', 'capabilities', 'groups', 'messenger'),
                'capabilities_title' => __('CRM وقتی به پول وصل باشد', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('پرونده واحد', 'hesabix2'), 'text' => __('هویت، مانده، فاکتور، تیکت.', 'hesabix2')),
                    array('title' => __('قیف و فرصت', 'hesabix2'), 'text' => __('پیگیری فروش بدون جدا شدن از اعتبار.', 'hesabix2')),
                    array('title' => __('کارتابل فعالیت', 'hesabix2'), 'text' => __('تماس، جلسه، وظیفه روی نقش.', 'hesabix2')),
                    array('title' => __('سقف اعتبار', 'hesabix2'), 'text' => __('جلوگیری از فروش به مانده خطرناک.', 'hesabix2')),
                    array('title' => __('خدمات پس از فروش', 'hesabix2'), 'text' => __('گارانتی و تعمیر روی همان شخص.', 'hesabix2')),
                    array('title' => __('ایجنت مشتری', 'hesabix2'), 'text' => __('پرسش مانده و آخرین فاکتور از MCP.', 'hesabix2')),
                ),
                'groups_title' => __('لایه‌های ارتباط با مشتری', 'hesabix2'),
                'groups' => array(
                    array('title' => __('ورود', 'hesabix2'), 'items' => array(__('سرنخ', 'hesabix2'), __('فرصت', 'hesabix2'), __('تبدیل', 'hesabix2'))),
                    array('title' => __('فروش', 'hesabix2'), 'items' => array(__('پیش‌فاکتور', 'hesabix2'), __('فاکتور', 'hesabix2'), __('اعتبار', 'hesabix2'))),
                    array('title' => __('نگهداشت', 'hesabix2'), 'items' => array(__('باشگاه', 'hesabix2'), __('تیکت', 'hesabix2'), __('گارانتی', 'hesabix2'))),
                    array('title' => __('تحلیل', 'hesabix2'), 'items' => array(__('تکرار خرید', 'hesabix2'), __('وصول', 'hesabix2'), __('ارزش مشتری', 'hesabix2'))),
                ),
            ),
        )),
        'loyalty' => hesabix2_unique_story(array(
            'skin'             => 'loyalty',
            'hero_visual'      => 'pos',
            'hero_panel_title' => __('امتیاز از فاکتور', 'hesabix2'),
            'lead'             => __('باشگاه مشتریان روی فروش واقعی: امتیاز، رده و بن — یکپارچه بین شعبه و آنلاین.', 'hesabix2'),
            'intro'            => __('وفاداری وقتی کارت جداست، مشتری در یک شعبه امتیاز می‌گیرد و در شعبه دیگر شناخته نمی‌شود. باشگاه آرک از فاکتور امتیاز می‌سازد. رده‌بندی، بن و هدیه سیاست شماست؛ موجودی امتیاز همان منبع حقیقت فروش است. Omni-channel یعنی آنلاین و حضوری یک باشگاه دارند.', 'hesabix2'),
            'cta_title'        => __('امتیاز را از فروش بسازید', 'hesabix2'),
            'cta_text'         => __('سیاست امتیاز را در آرک تعریف کنید؛ اولین فاکتور باشگاه را پر کند.', 'hesabix2'),
            'cta_primary'      => __('فعال‌سازی باشگاه', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('از فاکتور', 'hesabix2'), 'text' => __('امتیاز جعلی از فرم جدا ساخته نمی‌شود.', 'hesabix2')),
                array('title' => __('بین شعبه', 'hesabix2'), 'text' => __('یک مشتری، یک کیف امتیاز.', 'hesabix2')),
                array('title' => __('برگشت', 'hesabix2'), 'text' => __('برگشت فاکتور امتیاز را اصلاح می‌کند.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('سیاست وفاداری قابل ممیزی', 'hesabix2'),
                    'paragraphs' => array(
                        __('رده، ضریب و سقف را مالی باید بتواند توضیح دهد. اگر باشگاه از فروش جدا باشد، هزینه وفاداری در سود دیده نمی‌شود.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('capabilities', 'groups', 'channels', 'problems'),
                'capabilities_title' => __('باشگاه روی ERP', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('امتیاز از فروش', 'hesabix2'), 'text' => __('قواعد شفاف روی فاکتور قطعی.', 'hesabix2')),
                    array('title' => __('رده مشتری', 'hesabix2'), 'text' => __('سیاست متفاوت برای گروه‌ها.', 'hesabix2')),
                    array('title' => __('بن و هدیه', 'hesabix2'), 'text' => __('مصرف در صندوق با اثر مالی مشخص.', 'hesabix2')),
                    array('title' => __('یکپارچه کانال', 'hesabix2'), 'text' => __('حضوری و آنلاین یک کیف.', 'hesabix2')),
                    array('title' => __('برگشت اصلاحی', 'hesabix2'), 'text' => __('امتیاز با برگشت فاکتور کم می‌شود.', 'hesabix2')),
                    array('title' => __('گزارش هزینه وفاداری', 'hesabix2'), 'text' => __('سود محصول بعد از بن دیده می‌شود.', 'hesabix2')),
                ),
                'groups_title' => __('ابزار باشگاه', 'hesabix2'),
                'groups' => array(
                    array('title' => __('کسب', 'hesabix2'), 'items' => array(__('فاکتور', 'hesabix2'), __('کمپین', 'hesabix2'), __('معرف', 'hesabix2'))),
                    array('title' => __('مصرف', 'hesabix2'), 'items' => array(__('تخفیف', 'hesabix2'), __('بن', 'hesabix2'), __('هدیه', 'hesabix2'))),
                    array('title' => __('رده', 'hesabix2'), 'items' => array(__('سطح', 'hesabix2'), __('ضریب', 'hesabix2'), __('مزایا', 'hesabix2'))),
                    array('title' => __('کنترل', 'hesabix2'), 'items' => array(__('برگشت', 'hesabix2'), __('سوءاستفاده', 'hesabix2'), __('گزارش', 'hesabix2'))),
                ),
                'problems_title' => __('باشگاه جدا از صندوق', 'hesabix2'),
                'problems' => array(
                    array('title' => __('امتیاز شعبه', 'hesabix2'), 'text' => __('مشتری بین فروشگاه‌ها گم می‌شود.', 'hesabix2'), 'fix' => __('یک پرونده و یک کیف.', 'hesabix2')),
                    array('title' => __('هزینه پنهان', 'hesabix2'), 'text' => __('بن در سود کالا دیده نمی‌شود.', 'hesabix2'), 'fix' => __('اثر مالی روی همان فاکتور.', 'hesabix2')),
                    array('title' => __('برگشت بی‌اثر', 'hesabix2'), 'text' => __('امتیاز کالای برگشتی می‌ماند.', 'hesabix2'), 'fix' => __('اصلاح خودکار با برگشت.', 'hesabix2')),
                ),
            ),
        )),
        'inventory' => hesabix2_unique_story(array(
            'skin'             => 'inventory',
            'hero_visual'      => 'warehouse',
            'hero_panel_title' => __('کاردکس زنده', 'hesabix2'),
            'lead'             => __('ورود، خروج، انتقال، کاردکس و نقطه سفارش — چند انبار روی یک حقیقت.', 'hesabix2'),
            'intro'            => __('موجودی وقتی دروغ می‌گوید که فروش از انبار جدا باشد. آرک کاردکس را با فاکتور، تولید، پخش و تعمیرگاه حرکت می‌دهد. شمارش، انتقال بین انبار و نقطه سفارش برای مغازه ساده و برای کارخانه چندانباره است. لات و سریال وقتی صنعت بخواهد روشن می‌شود.', 'hesabix2'),
            'cta_title'        => __('موجودی را به فروش بچسبانید', 'hesabix2'),
            'cta_text'         => __('انبار و کالا را در آرک بسازید؛ اولین فاکتور کاردکس را حرکت دهد.', 'hesabix2'),
            'cta_primary'      => __('شروع انبار آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('یک کاردکس', 'hesabix2'), 'text' => __('فروش، تولید و انتقال همان موجودی را کم و زیاد می‌کنند.', 'hesabix2')),
                array('title' => __('چند انبار', 'hesabix2'), 'text' => __('شعبه، مواد و محصول جدا؛ گزارش واحد.', 'hesabix2')),
                array('title' => __('هشدار', 'hesabix2'), 'text' => __('نقطه سفارش و موجودی منفی کنترل‌شده.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('انبار به‌عنوان سیستم کنترل، نه قفسه', 'hesabix2'),
                    'paragraphs' => array(
                        __('حواله، رسید و انتقال سند دارند. بهای موجودی به حسابداری می‌رسد. بدون این اتصال، تراز انبار با دفتر نمی‌خواند.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('کاردکس تعدادی و ریالی', 'hesabix2'),
                        __('نقطه سفارش و رزرو', 'hesabix2'),
                        __('شمارش و مغایرت', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('از قفسه مغازه تا مخزن صنعتی', 'hesabix2'),
                    'paragraphs' => array(
                        __('خرده‌فروشی موجودی شعبه می‌خواهد؛ پخش موجودی ماشین؛ کارخانه مواد و نیمه‌ساخته. مدل انبار یکی است؛ ابعادش را صنعت تعیین می‌کند.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('stats', 'capabilities', 'groups', 'problems', 'flow'),
                'capabilities_title' => __('کنترل موجودی روی آرک', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('کاردکس یکپارچه', 'hesabix2'), 'text' => __('هر حرکت از سند عملیاتی می‌آید.', 'hesabix2')),
                    array('title' => __('چند انبار و مکان', 'hesabix2'), 'text' => __('شعبه، مواد، محصول، امانی.', 'hesabix2')),
                    array('title' => __('رزرو و نقطه سفارش', 'hesabix2'), 'text' => __('جلوگیری از فروش هوای خالی.', 'hesabix2')),
                    array('title' => __('لات و سریال', 'hesabix2'), 'text' => __('برای غذا، دارو و گارانتی وقتی لازم است.', 'hesabix2')),
                    array('title' => __('شمارش', 'hesabix2'), 'text' => __('مغایرت با سند اصلاحی.', 'hesabix2')),
                    array('title' => __('ایجنت موجودی', 'hesabix2'), 'text' => __('پرسش کالای کم از MCP.', 'hesabix2')),
                ),
                'groups_title' => __('حرکات انبار', 'hesabix2'),
                'groups' => array(
                    array('title' => __('ورود', 'hesabix2'), 'items' => array(__('خرید', 'hesabix2'), __('تولید', 'hesabix2'), __('برگشت فروش', 'hesabix2'))),
                    array('title' => __('خروج', 'hesabix2'), 'items' => array(__('فروش', 'hesabix2'), __('مصرف تولید', 'hesabix2'), __('ضایعات', 'hesabix2'))),
                    array('title' => __('داخلی', 'hesabix2'), 'items' => array(__('انتقال', 'hesabix2'), __('رزرو', 'hesabix2'), __('شمارش', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('بهای موجودی', 'hesabix2'), __('سند', 'hesabix2'), __('کاردکس ریالی', 'hesabix2'))),
                ),
                'problems_title' => __('موجودی دروغ', 'hesabix2'),
                'problems' => array(
                    array('title' => __('فروش جدا', 'hesabix2'), 'text' => __('فاکتور بدون کاردکس.', 'hesabix2'), 'fix' => __('صدور فروش حرکت انبار است.', 'hesabix2')),
                    array('title' => __('شعبه در برابر مرکز', 'hesabix2'), 'text' => __('دو عدد برای یک کالا.', 'hesabix2'), 'fix' => __('چند انبار، یک گزارش.', 'hesabix2')),
                    array('title' => __('تولید بی‌اثر', 'hesabix2'), 'text' => __('اعلام تولید موجودی را عوض نمی‌کند.', 'hesabix2'), 'fix' => __('دستور تولید به کاردکس وصل است.', 'hesabix2')),
                ),
            ),
        )),
        'live-chat' => hesabix2_unique_story(array(
            'skin'             => 'chat',
            'hero_visual'      => 'agent',
            'hero_panel_title' => __('گفتگو روی پرونده', 'hesabix2'),
            'lead'             => __('چت داخلی و پیام‌رسان: فاکتور، مانده و تیکت در همان گفتگویی که تیم می‌بیند.', 'hesabix2'),
            'intro'            => __('گفتگو اگر از پرونده مشتری جدا باشد، فروشنده اسکرین‌شات می‌فرستد. چت آرک به شخص، فاکتور و وظیفه وصل است. بله و تلگرام کانال‌اند، نه سیستم جدا. ایجنت می‌تواند در محدوده نقش در همان گفتگو عدد زنده بدهد.', 'hesabix2'),
            'cta_title'        => __('گفتگو را به پرونده بچسبانید', 'hesabix2'),
            'cta_text'         => __('در آرک چت و پیام‌رسان را روی مشتری واقعی روشن کنید.', 'hesabix2'),
            'cta_primary'      => __('فعال‌سازی گفتگو', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('کانال', 'hesabix2'), 'text' => __('پنل، بله، تلگرام.', 'hesabix2')),
                array('title' => __('زمینه', 'hesabix2'), 'text' => __('مشتری و فاکتور کنار متن.', 'hesabix2')),
                array('title' => __('نقش', 'hesabix2'), 'text' => __('هر کس مانده‌ای را می‌بیند که مجاز است.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('پیام‌رسان به‌عنوان سطح عملیات', 'hesabix2'),
                    'paragraphs' => array(
                        __('صدور فاکتور یا استعلام مانده از بله وقتی امن است که به نقش آرک وصل باشد. این نزدیکی به کاربر است، نه دور زدن کنترل داخلی.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('messenger', 'capabilities', 'channels', 'groups'),
                'capabilities_title' => __('گفتگوی عملیاتی', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('چت داخلی', 'hesabix2'), 'text' => __('روی پرونده و وظیفه، نه گروه بی‌ساختار.', 'hesabix2')),
                    array('title' => __('پیام‌رسان', 'hesabix2'), 'text' => __('بله و تلگرام با توکن نقش.', 'hesabix2')),
                    array('title' => __('اقدام در گفتگو', 'hesabix2'), 'text' => __('استعلام و در محدوده نقش پیش‌نویس فاکتور.', 'hesabix2')),
                    array('title' => __('تاریخچه', 'hesabix2'), 'text' => __('ممیزی مکالمه کاری.', 'hesabix2')),
                ),
                'groups_title' => __('لایه‌های ارتباط', 'hesabix2'),
                'groups' => array(
                    array('title' => __('تیم', 'hesabix2'), 'items' => array(__('چت داخلی', 'hesabix2'), __('وظیفه', 'hesabix2'), __('ذکر پرونده', 'hesabix2'))),
                    array('title' => __('مشتری', 'hesabix2'), 'items' => array(__('پیام‌رسان', 'hesabix2'), __('وضعیت سفارش', 'hesabix2'), __('مانده', 'hesabix2'))),
                    array('title' => __('ایجنت', 'hesabix2'), 'items' => array(__('پاسخ عدد', 'hesabix2'), __('مجوز', 'hesabix2'), __('لاگ', 'hesabix2'))),
                    array('title' => __('کنترل', 'hesabix2'), 'items' => array(__('نقش', 'hesabix2'), __('بایگانی', 'hesabix2'), __('عدم نشت', 'hesabix2'))),
                ),
            ),
        )),
        'integrations' => hesabix2_unique_story(array(
            'skin'             => 'connect',
            'hero_visual'      => 'org',
            'hero_panel_title' => __('اتصال به بیرون', 'hesabix2'),
            'lead'             => __('API، وب‌هوک و فروشگاه اینترنتی: سفارش و کالا بدون ورود دوباره به آرک.', 'hesabix2'),
            'intro'            => __('یکپارچگی یعنی منبع حقیقت عوض نشود. فروشگاه، بانک، پیام‌رسان و عامل MCP به آرک وصل می‌شوند؛ آرک به آن‌ها کپی کامل دفتر نمی‌دهد. وب‌سرویس کالا، قیمت و سفارش را همگام می‌کند. توسعه‌دهنده با API و ایجنت با MCP؛ هر دو نقش دارند.', 'hesabix2'),
            'cta_title'        => __('فروشگاه را به انبار وصل کنید', 'hesabix2'),
            'cta_text'         => __('API آرک را بخوانید؛ سفارش آنلاین همان فاکتور و کاردکس شود.', 'hesabix2'),
            'cta_primary'      => __('مستندات اتصال', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('API', 'hesabix2'), 'text' => __('کالا، سفارش، اشخاص.', 'hesabix2')),
                array('title' => __('MCP', 'hesabix2'), 'text' => __('عامل روی ابزار مجاز.', 'hesabix2')),
                array('title' => __('نقش', 'hesabix2'), 'text' => __('توکن محدود، نه ادمین خام.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('همگام‌سازی، نه سیستم دوم', 'hesabix2'),
                    'paragraphs' => array(
                        __('قیمت و موجودی باید از آرک بیاید. سفارش باید به فاکتور تبدیل شود. اگر فروشگاه انبار جدا بسازد، Omni-channel می‌شکند.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('capabilities', 'groups', 'compare'),
                'capabilities_title' => __('اتصال‌های حسابیکس', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('وب‌سرویس فروشگاه', 'hesabix2'), 'text' => __('کالا، قیمت، سفارش.', 'hesabix2')),
                    array('title' => __('API عمومی', 'hesabix2'), 'text' => __('برای توسعه سفارشی با توکن نقش.', 'hesabix2')),
                    array('title' => __('MCP', 'hesabix2'), 'text' => __('ابزار عامل‌محور روی همان مجوز.', 'hesabix2')),
                    array('title' => __('پیام‌رسان', 'hesabix2'), 'text' => __('بله و تلگرام به‌عنوان کانال عملیات.', 'hesabix2')),
                    array('title' => __('بانک و پرداخت', 'hesabix2'), 'text' => __('در مسیر خزانه، نه جزیره درگاه.', 'hesabix2')),
                    array('title' => __('مستندات', 'hesabix2'), 'text' => __('مرجع API در خود سایت.', 'hesabix2')),
                ),
                'groups_title' => __('الگوهای اتصال', 'hesabix2'),
                'groups' => array(
                    array('title' => __('تجارت', 'hesabix2'), 'items' => array(__('فروشگاه', 'hesabix2'), __('بازارگاه', 'hesabix2'), __('سفارش', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('درگاه', 'hesabix2'), __('بانک', 'hesabix2'), __('مودیان', 'hesabix2'))),
                    array('title' => __('ارتباط', 'hesabix2'), 'items' => array(__('بله', 'hesabix2'), __('تلگرام', 'hesabix2'), __('چت', 'hesabix2'))),
                    array('title' => __('عامل', 'hesabix2'), 'items' => array(__('MCP', 'hesabix2'), __('کلود', 'hesabix2'), __('لاگ', 'hesabix2'))),
                ),
            ),
        )),
        'workflow' => hesabix2_unique_story(array(
            'skin'             => 'workflow',
            'hero_visual'      => 'kanban',
            'hero_panel_title' => __('کارتابل و تأیید', 'hesabix2'),
            'lead'             => __('گردش کار: درخواست، تأیید، نقش و اثر روی سند — بدون ایمیل زنجیره‌ای.', 'hesabix2'),
            'intro'            => __('اتوماسیون وقتی روی ERP باشد، تأیید خرید موجودی و بودجه را می‌بیند. ورک‌فلو آرک کارتابل نقش است: درخواست، مسیر تأیید، زمان و نتیجه. برای مغازه ساده است؛ برای هلدینگ چندمرحله. ایجنت می‌تواند وضعیت کارتابل را بگوید، نه اینکه تأیید را دور بزند.', 'hesabix2'),
            'cta_title'        => __('تأیید را از ایمیل به کارتابل بیاورید', 'hesabix2'),
            'cta_text'         => __('یک مسیر تأیید خرید یا تخفیف را در آرک بسازید.', 'hesabix2'),
            'cta_primary'      => __('شروع گردش کار', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('نقش', 'hesabix2'), 'text' => __('تأییدکننده مشخص است.', 'hesabix2')),
                array('title' => __('اثر', 'hesabix2'), 'text' => __('بعد از تأیید، سند ساخته می‌شود.', 'hesabix2')),
                array('title' => __('ممیزی', 'hesabix2'), 'text' => __('چه کسی چه زمانی امضا کرد.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('فرآیند روی داده، نه روی نامه', 'hesabix2'),
                    'paragraphs' => array(
                        __('درخواست خرید بدون موجودی و بدون بودجه یعنی تأیید کور. ورک‌فلو زمینه سند را نشان می‌دهد. رد و ارجاع ثبت می‌شود.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('flow', 'capabilities', 'groups', 'journey'),
                'capabilities_title' => __('کارتابل حسابیکس', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('مسیر تأیید', 'hesabix2'), 'text' => __('چندمرحله بر اساس مبلغ یا نوع سند.', 'hesabix2')),
                    array('title' => __('زمینه داده', 'hesabix2'), 'text' => __('مانده، موجودی، بودجه کنار درخواست.', 'hesabix2')),
                    array('title' => __('اعلان', 'hesabix2'), 'text' => __('کارتابل و در صورت نیاز پیام‌رسان.', 'hesabix2')),
                    array('title' => __('ممیزی', 'hesabix2'), 'text' => __('تاریخچه تأیید و رد.', 'hesabix2')),
                    array('title' => __('هلدینگ', 'hesabix2'), 'text' => __('مسیر جدا به ازای شرکت.', 'hesabix2')),
                    array('title' => __('بدون دور زدن ایجنت', 'hesabix2'), 'text' => __('عامل وضعیت می‌گوید؛ امضا با نقش انسان.', 'hesabix2')),
                ),
                'groups_title' => __('انواع گردش', 'hesabix2'),
                'groups' => array(
                    array('title' => __('خرید', 'hesabix2'), 'items' => array(__('درخواست', 'hesabix2'), __('تأیید', 'hesabix2'), __('سفارش', 'hesabix2'))),
                    array('title' => __('فروش', 'hesabix2'), 'items' => array(__('تخفیف', 'hesabix2'), __('اعتبار', 'hesabix2'), __('برگشت', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('پرداخت', 'hesabix2'), __('سند', 'hesabix2'), __('بستن', 'hesabix2'))),
                    array('title' => __('منابع', 'hesabix2'), 'items' => array(__('مرخصی', 'hesabix2'), __('حکم', 'hesabix2'), __('ماموریت', 'hesabix2'))),
                ),
            ),
        )),
        'online-business' => hesabix2_unique_story(array(
            'skin'             => 'online',
            'hero_visual'      => 'pos',
            'hero_panel_title' => __('سفارش تا انبار', 'hesabix2'),
            'lead'             => __('کسب‌وکار آنلاین: سفارش، موجودی، باشگاه و مودیان روی همان هسته‌ای که فروش حضوری را می‌چرخاند.', 'hesabix2'),
            'intro'            => __('فروش اینترنتی وقتی از انبار جدا باشد، موجودی سایت دروغ است. آرک سفارش را به فاکتور، کاردکس و در صورت نیاز مودیان تبدیل می‌کند. سیاست قیمت و امتیاز با فروش حضوری یکی است. این صفحه فروشگاه‌ساز نیست؛ اتصال عملیات آنلاین به ERP است.', 'hesabix2'),
            'cta_title'        => __('سفارش سایت را به کاردکس وصل کنید', 'hesabix2'),
            'cta_text'         => __('وب‌سرویس و فاکتور آرک را برای کانال آنلاین روشن کنید.', 'hesabix2'),
            'cta_primary'      => __('اتصال فروش آنلاین', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('یک موجودی', 'hesabix2'), 'text' => __('سایت از کاردکس آرک می‌خواند.', 'hesabix2')),
                array('title' => __('یک باشگاه', 'hesabix2'), 'text' => __('امتیاز حضوری در آنلاین مصرف می‌شود.', 'hesabix2')),
                array('title' => __('یک صورتحساب', 'hesabix2'), 'text' => __('مودیان از همان سفارش.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('Omni-channel بدون دو دفتر', 'hesabix2'),
                    'paragraphs' => array(
                        __('مشتری نباید بین سایت و شعبه دو قیمت و دو امتیاز ببیند. تسویه و موجودی یک سیاست دارند. برگشت آنلاین انبار را برمی‌گرداند.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('channels', 'capabilities', 'groups', 'journey'),
                'capabilities_title' => __('آنلاین روی ERP', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('همگام کالا و قیمت', 'hesabix2'), 'text' => __('فروشگاه از آرک می‌خواند.', 'hesabix2')),
                    array('title' => __('سفارش به فاکتور', 'hesabix2'), 'text' => __('بدون ورود دوباره اقلام.', 'hesabix2')),
                    array('title' => __('رزرو موجودی', 'hesabix2'), 'text' => __('جلوگیری از فروش مضاعف.', 'hesabix2')),
                    array('title' => __('باشگاه واحد', 'hesabix2'), 'text' => __('امتیاز بین کانال‌ها.', 'hesabix2')),
                    array('title' => __('مودیان', 'hesabix2'), 'text' => __('صورتحساب از سفارش قطعی.', 'hesabix2')),
                    array('title' => __('ایجنت سفارش', 'hesabix2'), 'text' => __('وضعیت سفارش از MCP.', 'hesabix2')),
                ),
                'groups_title' => __('جریان سفارش آنلاین', 'hesabix2'),
                'groups' => array(
                    array('title' => __('کاتالوگ', 'hesabix2'), 'items' => array(__('کالا', 'hesabix2'), __('قیمت', 'hesabix2'), __('موجودی', 'hesabix2'))),
                    array('title' => __('سبد', 'hesabix2'), 'items' => array(__('رزرو', 'hesabix2'), __('پرداخت', 'hesabix2'), __('ثبت', 'hesabix2'))),
                    array('title' => __('اجرا', 'hesabix2'), 'items' => array(__('فاکتور', 'hesabix2'), __('انبار', 'hesabix2'), __('ارسال', 'hesabix2'))),
                    array('title' => __('پس از فروش', 'hesabix2'), 'items' => array(__('برگشت', 'hesabix2'), __('باشگاه', 'hesabix2'), __('مودیان', 'hesabix2'))),
                ),
            ),
        )),
    );
}
