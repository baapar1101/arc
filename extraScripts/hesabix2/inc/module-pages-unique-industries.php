<?php
/**
 * محتوای داستان برای صفحات صنعت و مقیاس
 *
 * @package Hesabix2
 */

defined('ABSPATH') || exit;

/**
 * @return array<string, array<string, mixed>>
 */
function hesabix2_module_pages_unique_industries() {
    if (!function_exists('hesabix2_unique_story')) {
        return array();
    }

    return array(
        'for-shop' => hesabix2_unique_story(array(
            'skin'             => 'shop',
            'hero_visual'      => 'pos',
            'hero_panel_title' => __('اولین فاکتور امروز', 'hesabix2'),
            'lead'             => __('مغازه و صنف: فاکتور، موجودی و مانده مشتری از روز اول — بدون اشتراک اجباری.', 'hesabix2'),
            'intro'            => __('نرم‌افزار سنگین صنف را می‌ترساند؛ دفتر جدا هم رشد را می‌کشد. حسابیکس از صندوق شروع می‌شود: کالا، مشتری، فاکتور. همان هسته بعداً شعبه، مودیان و باشگاه می‌گیرد. شروع رایگان در آرک است؛ وقتی بزرگ شدید مهاجرت به «نرم‌افزار بزرگ» لازم نیست.', 'hesabix2'),
            'cta_title'        => __('امروز فروش را ثبت کنید', 'hesabix2'),
            'cta_text'         => __('ثبت‌نام رایگان آرک؛ کالا و اولین فاکتور در یک نشست.', 'hesabix2'),
            'cta_primary'      => __('شروع رایگان برای صنف', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('بدون کارت اجباری', 'hesabix2'), 'text' => __('هسته رایگان؛ افزونه وقتی لازم شد.', 'hesabix2')),
                array('title' => __('پیام‌رسان', 'hesabix2'), 'text' => __('مانده و فاکتور در بله و تلگرام.', 'hesabix2')),
                array('title' => __('مسیر رشد', 'hesabix2'), 'text' => __('شعبه و مودیان روی همین پنل.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('مغازه را با ERP نترسانید', 'hesabix2'),
                    'paragraphs' => array(
                        __('لازم نیست روز اول تولید و حقوق را ببینید. هسته فروش و مالی کافی است. وقتی شعبه دوم آمد، همان پنل چند انبار و نقش می‌گیرد. این همان حرف حسابیکس است در برابر نرم‌افزارهایی که فقط برای سازمان بزرگ طراحی شده‌اند.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('فاکتور سریع و چاپ', 'hesabix2'),
                        __('موجودی ساده یا چند قفسه', 'hesabix2'),
                        __('مانده مشتری روی نسیه', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('وقتی مشمول شدید، مودیان روشن می‌شود', 'hesabix2'),
                    'paragraphs' => array(
                        __('صورتحساب الکترونیکی از همان فاکتور روز است. لازم نیست نرم‌افزار مالیاتی جدا بخرید و شب‌ها همگام کنید.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('stats', 'audiences', 'capabilities', 'journey', 'messenger'),
                'audiences_title' => __('صنف‌هایی که از صندوق شروع می‌کنند', 'hesabix2'),
                'audiences' => array(
                    array('title' => __('خرده‌فروشی محلی', 'hesabix2'), 'text' => __('کالا، نسیه، چاپ فاکتور.', 'hesabix2')),
                    array('title' => __('خدمات کوچک', 'hesabix2'), 'text' => __('اجرت و مشتری تکراری.', 'hesabix2')),
                    array('title' => __('تک‌شعبه در حال رشد', 'hesabix2'), 'text' => __('فردا انبار دوم بدون تعویض سیستم.', 'hesabix2')),
                    array('title' => __('فروش با پیام‌رسان', 'hesabix2'), 'text' => __('فاکتور از بله و تلگرام.', 'hesabix2')),
                ),
                'capabilities_title' => __('آنچه مغازه از روز اول لازم دارد', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('فاکتور بی‌حاشیه', 'hesabix2'), 'text' => __('صدور، چاپ، نسیه و مانده.', 'hesabix2')),
                    array('title' => __('موجودی قابل فهم', 'hesabix2'), 'text' => __('کاردکس ساده؛ بعداً چند انبار.', 'hesabix2')),
                    array('title' => __('پول', 'hesabix2'), 'text' => __('صندوق و کارت؛ چک وقتی لازم شد.', 'hesabix2')),
                    array('title' => __('رشد', 'hesabix2'), 'text' => __('باشگاه، مودیان، شعبه روی همین هسته.', 'hesabix2')),
                ),
                'journey_title' => __('از ثبت‌نام تا فروش روزانه', 'hesabix2'),
            ),
        )),
        'for-retail' => hesabix2_unique_story(array(
            'skin'             => 'retail',
            'hero_visual'      => 'warehouse',
            'hero_panel_title' => __('صندوق و دفتر مرکزی', 'hesabix2'),
            'lead'             => __('خرده‌فروشی زنجیره‌ای: شعبه، موجودی لحظه‌ای، باشگاه و سیاست قیمت از دفتر مرکزی.', 'hesabix2'),
            'intro'            => __('خرده‌فروشی امروز فقط فروش در شعبه نیست؛ نگاه یکپارچه به تأمین، صندوق، وفاداری و کانال آنلاین است. وقتی شعبه یک عدد بگوید و دفتر عدد دیگر، کنترل از دست می‌رود. آرک فروش، انبار، باشگاه و مالی را یکی می‌کند. سیاست قیمت و تخفیف از مرکز می‌آید؛ امتیاز مشتری بین شعب می‌ماند. ایجنت فروش روز و کالای کم‌موجود را از همان داده می‌خواند.', 'hesabix2'),
            'cta_title'        => __('شعب را روی یک حقیقت ببینید', 'hesabix2'),
            'cta_text'         => __('انبار شعبه، باشگاه و فاکتور را در آرک یکی کنید.', 'hesabix2'),
            'cta_primary'      => __('شروع خرده‌فروشی آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('موجودی شعبه', 'hesabix2'), 'text' => __('پرفروش و کم‌فروش در لحظه.', 'hesabix2')),
                array('title' => __('باشگاه واحد', 'hesabix2'), 'text' => __('امتیاز در یک شعبه، مصرف در شعبه دیگر.', 'hesabix2')),
                array('title' => __('Omni-channel', 'hesabix2'), 'text' => __('آنلاین و حضوری یک سیاست.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('از صندوق تا عملیات فروش', 'hesabix2'),
                    'paragraphs' => array(
                        __('صندوق فاکتور، برگشت، بن و کارت هدیه را روی همان موتور فروش می‌زند. تسویه صندوقدار به خزانه می‌رسد. دفتر مرکزی قیمت و پروموشن را برای همه یا یک منطقه اعمال می‌کند.', 'hesabix2'),
                        __('یکپارچگی انبار، فروشگاه و مالی یعنی ثبت متمرکز و هماهنگی بخش‌ها. قرارداد تأمین و سفارش بر اساس سابقه فروش است، نه حس خریدار.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('پایش شعبه و صندوق‌دار', 'hesabix2'),
                        __('سیاست فروش متنوع', 'hesabix2'),
                        __('موجودی دقیق شعبه و مرکز', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('وفاداری و کانال یکسان', 'hesabix2'),
                    'paragraphs' => array(
                        __('رده‌بندی مشتری و سیاست وفاداری وقتی معنا دارد که داده بین شعب یکی باشد. فروش آنلاین همان کالا و همان امتیاز را می‌بیند. تجربه مشتری نباید بین کانال‌ها بشکند.', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('سوال‌هایی که زنجیره می‌پرسد', 'hesabix2'),
                    'paragraphs' => array(
                        __('قطع ارتباط نباید صندوق را بخواباند: معماری آرک برای ادامه کار و همگام‌سازی بعدی طراحی می‌شود. قیمت و تخفیف از مرکز می‌آید و به صندوق می‌رسد. باشگاه بین شعب یکپارچه است.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('audiences', 'capabilities', 'groups', 'channels', 'journey'),
                'audiences_title' => __('نقش‌ها در خرده‌فروشی', 'hesabix2'),
                'audiences' => array(
                    array('title' => __('مدیر شبکه', 'hesabix2'), 'text' => __('سود شعبه، موجودی، کمپین.', 'hesabix2')),
                    array('title' => __('صندوق', 'hesabix2'), 'text' => __('فروش سریع، بن، کارتخوان.', 'hesabix2')),
                    array('title' => __('تأمین', 'hesabix2'), 'text' => __('سفارش از سابقه فروش.', 'hesabix2')),
                    array('title' => __('باشگاه', 'hesabix2'), 'text' => __('رده و امتیاز واحد.', 'hesabix2')),
                ),
                'capabilities_title' => __('آنچه راهکار فروشگاهی باید داشته باشد', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('یکپارچگی انبار، فروش، مالی', 'hesabix2'), 'text' => __('مدیریت متمرکز عملیات و ثبت مالی هماهنگ.', 'hesabix2')),
                    array('title' => __('رده‌بندی و وفاداری', 'hesabix2'), 'text' => __('سیاست اختصاصی هر گروه مشتری.', 'hesabix2')),
                    array('title' => __('فروش آنلاین و حضوری', 'hesabix2'), 'text' => __('یک سیاست قیمت، تسویه و امتیاز.', 'hesabix2')),
                    array('title' => __('موجودی شعبه و مرکز', 'hesabix2'), 'text' => __('پایش پرفروش و کم‌فروش.', 'hesabix2')),
                    array('title' => __('سیاست فروش پارامتری', 'hesabix2'), 'text' => __('قیمت، تخفیف، تسویه بر اساس مشتری و منطقه.', 'hesabix2')),
                    array('title' => __('پایش صندوق و شعبه', 'hesabix2'), 'text' => __('جریان مالی فروشگاه برای تصمیم روزانه.', 'hesabix2')),
                ),
                'groups_title' => __('لایه‌های خرده‌فروشی', 'hesabix2'),
                'groups' => array(
                    array('title' => __('صندوق', 'hesabix2'), 'items' => array(__('فاکتور', 'hesabix2'), __('برگشت', 'hesabix2'), __('بن و هدیه', 'hesabix2'))),
                    array('title' => __('مرکز', 'hesabix2'), 'items' => array(__('قیمت', 'hesabix2'), __('پروموشن', 'hesabix2'), __('گزارش شعبه', 'hesabix2'))),
                    array('title' => __('وفاداری', 'hesabix2'), 'items' => array(__('امتیاز', 'hesabix2'), __('رده', 'hesabix2'), __('کانال واحد', 'hesabix2'))),
                    array('title' => __('تأمین', 'hesabix2'), 'items' => array(__('سفارش', 'hesabix2'), __('قرارداد', 'hesabix2'), __('موجودی', 'hesabix2'))),
                ),
                'journey_title' => __('از یک شعبه تا شبکه', 'hesabix2'),
            ),
        )),
        'for-online' => hesabix2_unique_story(array(
            'skin'             => 'online',
            'hero_visual'      => 'pos',
            'hero_panel_title' => __('سایت روی کاردکس', 'hesabix2'),
            'lead'             => __('فروش آنلاین وقتی به انبار و مودیان وصل باشد، موجودی سایت دروغ نمی‌گوید.', 'hesabix2'),
            'intro'            => __('کسب‌وکار اینترنتی به فروشگاه‌ساز ختم نمی‌شود؛ به فاکتور، رزرو موجودی، باشگاه و صورتحساب نیاز دارد. آرک سفارش را به عملیات تبدیل می‌کند. کانال عوض می‌شود، دفتر عوض نمی‌شود.', 'hesabix2'),
            'cta_title'        => __('سفارش را به آرک بیاورید', 'hesabix2'),
            'cta_text'         => __('وب‌سرویس کالا و سفارش را به فاکتور و انبار وصل کنید.', 'hesabix2'),
            'cta_primary'      => __('اتصال فروش آنلاین', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('رزرو', 'hesabix2'), 'text' => __('دو نفر یک کالا را همزمان نخرند.', 'hesabix2')),
                array('title' => __('باشگاه', 'hesabix2'), 'text' => __('امتیاز حضوری در سایت.', 'hesabix2')),
                array('title' => __('مودیان', 'hesabix2'), 'text' => __('صورتحساب از سفارش قطعی.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('فروشگاه‌ساز کافی نیست', 'hesabix2'),
                    'paragraphs' => array(
                        __('سایت ویترین است. حقیقت موجودی، قیمت سازمانی و مالیات در ERP است. اگر دو سیستم بسازید، شب همگام‌سازی می‌جنگید.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('channels', 'capabilities', 'problems', 'journey'),
                'capabilities_title' => __('آنلاین روی هسته حسابیکس', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('کاتالوگ از آرک', 'hesabix2'), 'text' => __('قیمت و موجودی منبع واحد.', 'hesabix2')),
                    array('title' => __('سفارش به فاکتور', 'hesabix2'), 'text' => __('بدون تایپ دوباره.', 'hesabix2')),
                    array('title' => __('ارسال و برگشت', 'hesabix2'), 'text' => __('اثر انبار مشخص.', 'hesabix2')),
                    array('title' => __('کانال واحد با شعبه', 'hesabix2'), 'text' => __('Omni-channel واقعی.', 'hesabix2')),
                ),
                'problems_title' => __('سایت جدا از انبار', 'hesabix2'),
                'problems' => array(
                    array('title' => __('موجودی دروغ', 'hesabix2'), 'text' => __('فروش کالای تمام‌شده.', 'hesabix2'), 'fix' => __('رزرو روی کاردکس.', 'hesabix2')),
                    array('title' => __('دو قیمت', 'hesabix2'), 'text' => __('سایت و شعبه نمی‌خوانند.', 'hesabix2'), 'fix' => __('سیاست قیمت مرکزی.', 'hesabix2')),
                    array('title' => __('مودیان جدا', 'hesabix2'), 'text' => __('سفارش سایت به سامانه نمی‌رود.', 'hesabix2'), 'fix' => __('صورتحساب از فاکتور آرک.', 'hesabix2')),
                ),
            ),
        )),
        'for-pakhsh' => hesabix2_unique_story(array(
            'skin'             => 'pakhsh',
            'hero_visual'      => 'routes',
            'hero_panel_title' => __('شبکه توزیع', 'hesabix2'),
            'lead'             => __('پخش مویرگی: ویزیت، سفارش، مسیر، موجودی ماشین و وصول روی یک جریان.', 'hesabix2'),
            'intro'            => __('پخش با گستردگی مشتری و فشار زمان می‌شکند اگر مسیر و موجودی جدا باشند. حسابیکس سفارش تا تحویل و تسویه را به انبار و خزانه وصل می‌کند. سهمیه، پورسانت و ظروف امانی روی همان فاکتور است. تحلیل کالا و منطقه از داده واقعی است، نه از گزارش ویزیتور.', 'hesabix2'),
            'cta_title'        => __('ویزیت را به فاکتور وصل کنید', 'hesabix2'),
            'cta_text'         => __('مسیر، موجودی و مطالبات پخش را در آرک ببینید.', 'hesabix2'),
            'cta_primary'      => __('شروع پخش در آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('زمان تحویل', 'hesabix2'), 'text' => __('سفارش تا توزیع کوتاه‌تر.', 'hesabix2')),
                array('title' => __('وصول', 'hesabix2'), 'text' => __('مطالبات کنار همان فروش.', 'hesabix2')),
                array('title' => __('پورسانت', 'hesabix2'), 'text' => __('روی فاکتور واقعی.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('مکانیزه کردن سفارش، توزیع، تسویه', 'hesabix2'),
                    'paragraphs' => array(
                        __('اتوماسیون این سه حلقه منابع سازمان را در پخش بهینه می‌کند. پیگیری وضعیت سفارش هزینه دوباره‌کاری را کم می‌کند. موجودی مانع حرکت خالی ماشین می‌شود.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('بهینه‌سازی مسیر', 'hesabix2'),
                        __('سهمیه‌بندی کالا', 'hesabix2'),
                        __('ظروف امانی تعدادی و ریالی', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('سودآوری منطقه و کالا', 'hesabix2'),
                    'paragraphs' => array(
                        __('کالای پرفروش را بیشتر به منطقه‌ای ببرید که می‌فروشد. کم‌فروش را قبل از فساد یا خواب سرمایه ببینید. این نما از فاکتور پخش ساخته می‌شود.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('problems', 'capabilities', 'groups', 'flow', 'audiences'),
                'problems_title' => __('پخش جزیره‌ای', 'hesabix2'),
                'problems' => array(
                    array('title' => __('ویزیت روی کاغذ', 'hesabix2'), 'text' => __('مسیر و تکرار مشتری.', 'hesabix2'), 'fix' => __('سفارش در جریان مسیر.', 'hesabix2')),
                    array('title' => __('ماشین بی‌کالا', 'hesabix2'), 'text' => __('موجودی انبار با بار نمی‌خواند.', 'hesabix2'), 'fix' => __('رزرو و کاردکس پخش.', 'hesabix2')),
                    array('title' => __('وصول گم', 'hesabix2'), 'text' => __('مالی از توزیع خبر ندارد.', 'hesabix2'), 'fix' => __('فاکتور پخش همان مطالبات است.', 'hesabix2')),
                ),
                'capabilities_title' => __('شبکه پخش روی حسابیکس', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('سفارش تا تحویل', 'hesabix2'), 'text' => __('وضعیت شفاف و زمان کوتاه‌تر.', 'hesabix2')),
                    array('title' => __('نمای سود', 'hesabix2'), 'text' => __('کالا و منطقه.', 'hesabix2')),
                    array('title' => __('پورسانت', 'hesabix2'), 'text' => __('هدف و محاسبه روی فروش واقعی.', 'hesabix2')),
                    array('title' => __('وصول', 'hesabix2'), 'text' => __('سررسید هماهنگ با خزانه.', 'hesabix2')),
                    array('title' => __('سهمیه', 'hesabix2'), 'text' => __('جلوگیری از ناهماهنگی بازار.', 'hesabix2')),
                    array('title' => __('امانی', 'hesabix2'), 'text' => __('ظروف با انبار یکپارچه.', 'hesabix2')),
                ),
                'groups_title' => __('اجزای پخش مویرگی', 'hesabix2'),
                'groups' => array(
                    array('title' => __('میدان', 'hesabix2'), 'items' => array(__('ویزیت', 'hesabix2'), __('سفارش', 'hesabix2'), __('موبایل سرویس', 'hesabix2'))),
                    array('title' => __('توزیع', 'hesabix2'), 'items' => array(__('مسیر', 'hesabix2'), __('بار', 'hesabix2'), __('تحویل', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('تسویه', 'hesabix2'), __('مطالبات', 'hesabix2'), __('پورسانت', 'hesabix2'))),
                    array('title' => __('کنترل', 'hesabix2'), 'items' => array(__('سهمیه', 'hesabix2'), __('امانی', 'hesabix2'), __('سود کالا', 'hesabix2'))),
                ),
                'audiences_title' => __('نقش‌های شبکه پخش', 'hesabix2'),
                'audiences' => array(
                    array('title' => __('مدیر پخش', 'hesabix2'), 'text' => __('پوشش بازار و هزینه توزیع.', 'hesabix2')),
                    array('title' => __('ویزیتور', 'hesabix2'), 'text' => __('سفارش و مسیر روز.', 'hesabix2')),
                    array('title' => __('انبار پخش', 'hesabix2'), 'text' => __('بار و موجودی ماشین.', 'hesabix2')),
                    array('title' => __('مالی', 'hesabix2'), 'text' => __('وصول و پورسانت.', 'hesabix2')),
                ),
            ),
        )),
        'for-factory' => hesabix2_unique_story(array(
            'skin'             => 'factory',
            'hero_visual'      => 'plant',
            'hero_panel_title' => __('خط، مواد، بها', 'hesabix2'),
            'lead'             => __('کارخانه: BOM، دستور تولید، موجودی مواد و بهای تمام‌شده روی همان دفتر فروش و مالی.', 'hesabix2'),
            'intro'            => __('کارخانه وقتی می‌شکند که برنامه، انبار و بها سه روایت داشته باشند. آرک درخت محصول، مصرف مواد و اعلام تولید را به کاردکس و سند می‌چسباند. انحراف از استاندارد دیده می‌شود. از کارگاه کوچک تا چند خط، هسته یکی است؛ ایستگاه و نیمه‌ساخته را وقتی لازم دارید روشن می‌کنید.', 'hesabix2'),
            'cta_title'        => __('خط را به دفتر وصل کنید', 'hesabix2'),
            'cta_text'         => __('BOM و اولین دستور تولید را در آرک بسازید.', 'hesabix2'),
            'cta_primary'      => __('شروع کارخانه در آرک', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('مواد', 'hesabix2'), 'text' => __('مصرف واقعی، نه حواله آخر ماه.', 'hesabix2')),
                array('title' => __('محصول', 'hesabix2'), 'text' => __('اعلام تولید موجودی قابل فروش می‌سازد.', 'hesabix2')),
                array('title' => __('بها', 'hesabix2'), 'text' => __('انحراف قبل از بستن فصل.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('برنامه، اجرا، کنترل انحراف', 'hesabix2'),
                    'paragraphs' => array(
                        __('دستور از سفارش یا برنامه می‌آید. گلوگاه مواد باید به خرید برسد. ضایعات ثبت می‌شود تا کیفیت و بها هر دو دروغ نگویند.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('BOM چندسطحی', 'hesabix2'),
                        __('نیمه‌ساخته بین ایستگاه', 'hesabix2'),
                        __('بهای سفارش یا دوره', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('کارخانه را به فروش و تدارکات ببندید', 'hesabix2'),
                    'paragraphs' => array(
                        __('قابل فروش باید از تولید اعلام‌شده بیاید. کمبود مواد نباید فقط در ذهن سرپرست خط باشد. حسابیکس این حلقه را روی یک حقیقت می‌بندد.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('audiences', 'problems', 'flow', 'capabilities', 'compare'),
                'audiences_title' => __('صندلی‌های کارخانه', 'hesabix2'),
                'audiences' => array(
                    array('title' => __('برنامه‌ریزی', 'hesabix2'), 'text' => __('دستور و مواد موردنیاز.', 'hesabix2')),
                    array('title' => __('سرپرست خط', 'hesabix2'), 'text' => __('مصرف و اعلام تولید.', 'hesabix2')),
                    array('title' => __('انبار مواد', 'hesabix2'), 'text' => __('حواله و رسید.', 'hesabix2')),
                    array('title' => __('حسابداری صنعتی', 'hesabix2'), 'text' => __('بها و انحراف.', 'hesabix2')),
                ),
                'capabilities_title' => __('تولید کارخانه‌ای روی آرک', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('مهندسی محصول', 'hesabix2'), 'text' => __('BOM و نسخه ساخت.', 'hesabix2')),
                    array('title' => __('اجرای دستور', 'hesabix2'), 'text' => __('مواد و محصول هم‌زمان.', 'hesabix2')),
                    array('title' => __('کیفیت و ضایعات', 'hesabix2'), 'text' => __('انحراف از استاندارد.', 'hesabix2')),
                    array('title' => __('بهای تمام‌شده', 'hesabix2'), 'text' => __('مواد، دستمزد، سربار.', 'hesabix2')),
                    array('title' => __('رزرو مواد', 'hesabix2'), 'text' => __('عدم فروش مواد متعهد.', 'hesabix2')),
                    array('title' => __('ایجنت گلوگاه', 'hesabix2'), 'text' => __('مواد بحرانی از MCP.', 'hesabix2')),
                ),
                'groups_title' => __('جریان کارخانه', 'hesabix2'),
                'groups' => array(
                    array('title' => __('ورودی', 'hesabix2'), 'items' => array(__('مواد', 'hesabix2'), __('سفارش', 'hesabix2'), __('برنامه', 'hesabix2'))),
                    array('title' => __('خط', 'hesabix2'), 'items' => array(__('دستور', 'hesabix2'), __('ایستگاه', 'hesabix2'), __('نیمه‌ساخته', 'hesabix2'))),
                    array('title' => __('خروجی', 'hesabix2'), 'items' => array(__('محصول', 'hesabix2'), __('ضایعات', 'hesabix2'), __('انبار', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('بها', 'hesabix2'), __('سند', 'hesabix2'), __('انحراف', 'hesabix2'))),
                ),
            ),
        )),
        'for-food' => hesabix2_unique_story(array(
            'skin'             => 'food',
            'hero_visual'      => 'warehouse',
            'hero_panel_title' => __('لات و تاریخ', 'hesabix2'),
            'lead'             => __('صنایع غذایی: موجودی فسادپذیر، لات، پخش و تولید روی یک کاردکس حساس به زمان.', 'hesabix2'),
            'intro'            => __('غذا و نوشیدنی با تاریخ انقضا، زنجیره سرد و پخش گسترده می‌شکند اگر موجودی فقط تعدادی باشد. آرک لات و تاریخ را روی انبار، تولید و فاکتور می‌نشاند. پخش مویرگی همان موجودی را به فروشگاه می‌رساند. برای فسادپذیر، تأخیر داده یعنی ضایعات.', 'hesabix2'),
            'cta_title'        => __('لات را به فروش وصل کنید', 'hesabix2'),
            'cta_text'         => __('کالا با تاریخ و اولین حواله FIFO را در آرک ببینید.', 'hesabix2'),
            'cta_primary'      => __('شروع صنایع غذایی', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('FIFO', 'hesabix2'), 'text' => __('نزدیک به انقضا زودتر خارج می‌شود.', 'hesabix2')),
                array('title' => __('پخش', 'hesabix2'), 'text' => __('فروشگاه زیاد، کالای حساس.', 'hesabix2')),
                array('title' => __('ضایعات', 'hesabix2'), 'text' => __('ثبت و اثر بها.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('زمان بخشی از موجودی است', 'hesabix2'),
                    'paragraphs' => array(
                        __('بدون لات، برگشت و ردیابی معنی ندارد. تولید تاریخ می‌سازد؛ پخش تاریخ را حمل می‌کند؛ فروشگاه تاریخ را می‌فروشد. یک کاردکس.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('capabilities', 'groups', 'problems', 'flow'),
                'capabilities_title' => __('غذا روی حسابیکس', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('لات و انقضا', 'hesabix2'), 'text' => __('حرکت موجودی با تاریخ.', 'hesabix2')),
                    array('title' => __('تولید و فرمولاسیون', 'hesabix2'), 'text' => __('BOM غذایی و ضایعات.', 'hesabix2')),
                    array('title' => __('پخش سرد', 'hesabix2'), 'text' => __('سفارش تا تحویل سریع.', 'hesabix2')),
                    array('title' => __('ردیابی برگشت', 'hesabix2'), 'text' => __('از فروشگاه تا لات تولید.', 'hesabix2')),
                ),
                'groups_title' => __('حلقه غذایی', 'hesabix2'),
                'groups' => array(
                    array('title' => __('مواد', 'hesabix2'), 'items' => array(__('لات ورود', 'hesabix2'), __('کنترل', 'hesabix2'), __('مصرف', 'hesabix2'))),
                    array('title' => __('تولید', 'hesabix2'), 'items' => array(__('فرمول', 'hesabix2'), __('لات محصول', 'hesabix2'), __('ضایعات', 'hesabix2'))),
                    array('title' => __('توزیع', 'hesabix2'), 'items' => array(__('مسیر', 'hesabix2'), __('تاریخ', 'hesabix2'), __('برگشت', 'hesabix2'))),
                    array('title' => __('فروش', 'hesabix2'), 'items' => array(__('فاکتور', 'hesabix2'), __('امانی', 'hesabix2'), __('وصول', 'hesabix2'))),
                ),
                'problems_title' => __('فساد داده، فساد کالا', 'hesabix2'),
                'problems' => array(
                    array('title' => __('بدون تاریخ', 'hesabix2'), 'text' => __('اولین ورود آخرین خروج می‌شود.', 'hesabix2'), 'fix' => __('لات روی کاردکس.', 'hesabix2')),
                    array('title' => __('پخش کند', 'hesabix2'), 'text' => __('سفارش دیر به فروشگاه می‌رسد.', 'hesabix2'), 'fix' => __('جریان پخش روی همان موجودی.', 'hesabix2')),
                    array('title' => __('برگشت بی‌ریشه', 'hesabix2'), 'text' => __('نمی‌دانید کدام لات برگشت.', 'hesabix2'), 'fix' => __('ردیابی از فاکتور تا تولید.', 'hesabix2')),
                ),
            ),
        )),
        'for-pharma' => hesabix2_unique_story(array(
            'skin'             => 'pharma',
            'hero_visual'      => 'warehouse',
            'hero_panel_title' => __('ردیابی تا دسته', 'hesabix2'),
            'lead'             => __('دارو و تجهیزات سلامت: لات، سریال، کنترل موجودی و شفافیت از سفارش تا خروج انبار.', 'hesabix2'),
            'intro'            => __('در زنجیره دارو شفافیت از ثبت سفارش تا خروج کالا حیاتی است. آرک لات و سریال را روی خرید، انبار، فروش و در صورت نیاز تولید می‌نشاند. گزارش مدیریتی باید از همان داده عملیاتی بیاید تا تصمیم کیفیت و مالی یکی باشد. این صفحه ادعا نمی‌کند جایگزین تمام سیستم‌های رگولاتوری است؛ هسته عملیاتی و مالی را یکپارچه می‌کند.', 'hesabix2'),
            'cta_title'        => __('دسته را در کاردکس ببینید', 'hesabix2'),
            'cta_text'         => __('کالای لات‌دار را در آرک بسازید؛ خروج با ردیابی باشد.', 'hesabix2'),
            'cta_primary'      => __('شروع برای زنجیره دارو', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('لات', 'hesabix2'), 'text' => __('ورود تا خروج قابل ردگیری.', 'hesabix2')),
                array('title' => __('انقضا', 'hesabix2'), 'text' => __('هشدار قبل از ضایعات.', 'hesabix2')),
                array('title' => __('شفافیت', 'hesabix2'), 'text' => __('فروش و انبار یک روایت.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('از سفارش تا خروج کالا', 'hesabix2'),
                    'paragraphs' => array(
                        __('خرید، قرنطینه در صورت نیاز، فروش و برگشت باید دسته را حمل کنند. بدون این، ممیزی و فراخوانی محصول ممکن نیست.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('problems', 'capabilities', 'groups', 'journey'),
                'capabilities_title' => __('کنترل زنجیره روی آرک', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('لات و سریال', 'hesabix2'), 'text' => __('هویت کالا در هر حرکت.', 'hesabix2')),
                    array('title' => __('موجودی کنترل‌شده', 'hesabix2'), 'text' => __('جلوگیری از خروج بدون سند.', 'hesabix2')),
                    array('title' => __('فروش و توزیع', 'hesabix2'), 'text' => __('فاکتور با دسته.', 'hesabix2')),
                    array('title' => __('گزارش مدیریتی', 'hesabix2'), 'text' => __('از داده عملیاتی، نه فایل جدا.', 'hesabix2')),
                ),
                'groups_title' => __('حلقه سلامت', 'hesabix2'),
                'groups' => array(
                    array('title' => __('ورود', 'hesabix2'), 'items' => array(__('خرید', 'hesabix2'), __('لات', 'hesabix2'), __('کنترل', 'hesabix2'))),
                    array('title' => __('نگهداشت', 'hesabix2'), 'items' => array(__('انبار', 'hesabix2'), __('انقضا', 'hesabix2'), __('قرنطینه', 'hesabix2'))),
                    array('title' => __('خروج', 'hesabix2'), 'items' => array(__('فروش', 'hesabix2'), __('توزیع', 'hesabix2'), __('برگشت', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('بها', 'hesabix2'), __('مودیان', 'hesabix2'), __('مطالبات', 'hesabix2'))),
                ),
                'problems_title' => __('وقتی دسته گم می‌شود', 'hesabix2'),
                'problems' => array(
                    array('title' => __('فروش بدون لات', 'hesabix2'), 'text' => __('فراخوانی ناممکن است.', 'hesabix2'), 'fix' => __('اجبار لات در خروج.', 'hesabix2')),
                    array('title' => __('انقضای خاموش', 'hesabix2'), 'text' => __('ضایعات در شمارش کشف می‌شود.', 'hesabix2'), 'fix' => __('هشدار تاریخ روی کاردکس.', 'hesabix2')),
                    array('title' => __('دو سیستم کیفیت و مالی', 'hesabix2'), 'text' => __('روایت‌ها نمی‌خوانند.', 'hesabix2'), 'fix' => __('یک منبع حقیقت عملیاتی.', 'hesabix2')),
                ),
            ),
        )),
        'for-energy' => hesabix2_unique_story(array(
            'skin'             => 'energy',
            'hero_visual'      => 'plant',
            'hero_panel_title' => __('از خوراک تا محصول', 'hesabix2'),
            'lead'             => __('انرژی، پالایش و پتروشیمی: تولید، موجودی مقیاس‌بزرگ، نگهداشت تجهیزات و فروش پیچیده روی یک بستر.', 'hesabix2'),
            'intro'            => __('صنعت نفت و گاز با پراکندگی واحدها، خوراک، نگهداشت و مدل‌های فروش داخلی و صادراتی پیچیده است. حسابیکس ادعا نمی‌کند جایگزین تمام سیستم‌های فرآیندی سایت است؛ هسته مالی، انبار، تولید، دارایی، حقوق و ایجنت را یکپارچه می‌کند تا تصمیم از داده به‌روز بیاید. بالانس تولید و مصرف، موجودی چندانباره، بهای تمام‌شده محصولات مشترک و فروش قراردادی روی همین دفتر دیده می‌شود.', 'hesabix2'),
            'cta_title'        => __('عملیات را به دفتر صنعتی وصل کنید', 'hesabix2'),
            'cta_text'         => __('دارایی، تولید، انبار و مالی را در آرک روی یک شرکت انرژی آزمایش کنید.', 'hesabix2'),
            'cta_primary'      => __('گفتگو برای صنعت انرژی', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('خوراک و موجودی', 'hesabix2'), 'text' => __('چندانباره و ردیابی سفارش تا مصرف.', 'hesabix2')),
                array('title' => __('خط و انحراف', 'hesabix2'), 'text' => __('تولید در برابر برنامه.', 'hesabix2')),
                array('title' => __('تجهیز', 'hesabix2'), 'text' => __('دارایی ثابت و تعمیرگاه روی یک پلاک.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('یکپارچگی از تأمین تا فروش', 'hesabix2'),
                    'paragraphs' => array(
                        __('پایداری خوراک، ارزیابی تأمین‌کننده، قطعات یدکی و قراردادهای پیچیده خرید وقتی در جزیره بمانند، خط می‌ایستد. آرک موجودی مقیاس‌بزرگ و ردیابی کالا از سفارش تا مصرف را روی هسته انبار می‌گذارد.', 'hesabix2'),
                        __('تولید نیاز به ثبت داده برای گلوگاه و انحراف دارد. بهای تمام‌شده با محصول مشترک و فرعی بدون دفتر یکپارچه حدس است. فروش داخلی، بورسی یا صادراتی باید به مطالبات و ارز وصل باشد.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('مخازن و موجودی حجمی در مدل داده انبار', 'hesabix2'),
                        __('نگهداشت پیشگیرانه روی کارت دارایی', 'hesabix2'),
                        __('حقوق شیفت و سایت در ماژول جبران خدمات', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('آنچه به دست می‌آورید', 'hesabix2'),
                    'paragraphs' => array(
                        __('بهره‌وری عملیات، کاهش هزینه نگهداشت، کنترل موجودی و ضایعات، شفافیت کالا، پیش‌بینی تولید و تأمین، و محاسبات حقوق با رویه‌های خاص شیفت. ایجنت MCP می‌تواند گلوگاه موجودی یا سررسید قرارداد را با مجوز نقش بخواند.', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('مرز صادقانه محصول', 'hesabix2'),
                    'paragraphs' => array(
                        __('کنترل فرآیند، آزمایشگاه تخصصی و استانداردهای نت پیشرفته ممکن است سیستم سایت جدا بخواهند. حسابیکس آن‌ها را با API و سند به مالی و انبار وصل می‌کند تا دو حقیقت ساخته نشود.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('audiences', 'problems', 'capabilities', 'groups', 'journey'),
                'audiences_title' => __('صندلی‌های مجتمع', 'hesabix2'),
                'audiences' => array(
                    array('title' => __('عملیات', 'hesabix2'), 'text' => __('خوراک، خط، انحراف.', 'hesabix2')),
                    array('title' => __('نگهداشت', 'hesabix2'), 'text' => __('تجهیز و قطعات یدکی.', 'hesabix2')),
                    array('title' => __('بازرگانی', 'hesabix2'), 'text' => __('فروش داخلی و صادراتی.', 'hesabix2')),
                    array('title' => __('مالی', 'hesabix2'), 'text' => __('بها، بودجه، خزانه.', 'hesabix2')),
                ),
                'problems_title' => __('پیچیدگی صنعت انرژی', 'hesabix2'),
                'problems' => array(
                    array('title' => __('پراکندگی واحدها', 'hesabix2'), 'text' => __('هر سایت فایل خودش را دارد.', 'hesabix2'), 'fix' => __('یک هسته؛ نقش و انبار جدا.', 'hesabix2')),
                    array('title' => __('فروش چندمدلی', 'hesabix2'), 'text' => __('داخلی، بورسی، صادراتی با ارز.', 'hesabix2'), 'fix' => __('فاکتور و خزانه چندارزی.', 'hesabix2')),
                    array('title' => __('بها مبهم', 'hesabix2'), 'text' => __('محصول مشترک بدون تسهیم.', 'hesabix2'), 'fix' => __('بهای تمام‌شده روی تولید و دفتر.', 'hesabix2')),
                ),
                'capabilities_title' => __('پوسته صنعتی روی هسته آرک', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('تأمین و خوراک', 'hesabix2'), 'text' => __('موجودی گسترده، ردیابی سفارش تا مصرف، قرارداد خرید.', 'hesabix2')),
                    array('title' => __('تولید و بالانس', 'hesabix2'), 'text' => __('ثبت داده خط، انحراف از برنامه، ظرفیت.', 'hesabix2')),
                    array('title' => __('تجهیزات', 'hesabix2'), 'text' => __('دارایی ثابت و تعمیرگاه روی پلاک واحد.', 'hesabix2')),
                    array('title' => __('فروش پیچیده', 'hesabix2'), 'text' => __('قرارداد، ارز، مطالبات.', 'hesabix2')),
                    array('title' => __('بها و بودجه', 'hesabix2'), 'text' => __('محصول اصلی و فرعی روی دفتر.', 'hesabix2')),
                    array('title' => __('سرمایه انسانی شیفت', 'hesabix2'), 'text' => __('حقوق با رویه سایت و ماموریت.', 'hesabix2')),
                ),
                'groups_title' => __('زنجیره مجتمع', 'hesabix2'),
                'groups' => array(
                    array('title' => __('تأمین', 'hesabix2'), 'items' => array(__('خوراک', 'hesabix2'), __('یدکی', 'hesabix2'), __('قرارداد', 'hesabix2'))),
                    array('title' => __('عملیات', 'hesabix2'), 'items' => array(__('خط', 'hesabix2'), __('مخزن', 'hesabix2'), __('انحراف', 'hesabix2'))),
                    array('title' => __('نگهداشت', 'hesabix2'), 'items' => array(__('دارایی', 'hesabix2'), __('دستور کار', 'hesabix2'), __('قطعه', 'hesabix2'))),
                    array('title' => __('بازرگانی و مالی', 'hesabix2'), 'items' => array(__('فروش', 'hesabix2'), __('بها', 'hesabix2'), __('خزانه', 'hesabix2'))),
                ),
                'journey_title' => __('از شناخت تا بهره‌برداری', 'hesabix2'),
            ),
        )),
        'for-services' => hesabix2_unique_story(array(
            'skin'             => 'services',
            'hero_visual'      => 'gantt',
            'hero_panel_title' => __('قرارداد خدماتی', 'hesabix2'),
            'lead'             => __('شرکت خدماتی: پروژه، صورت‌وضعیت، نفر و وصول — سود هر قرارداد وسط راه دیده شود.', 'hesabix2'),
            'intro'            => __('خدمات وقتی شیت جدا باشد، سود بعد از اتمام فهمیده می‌شود. آرک فاز، هزینه و فاکتور صورت‌وضعیت را به دفتر و خزانه وصل می‌کند. آژانس کوچک و شرکت پیمانکار هر دو مرکز سود می‌خواهند؛ پیچیدگی فیلد را خودتان روشن می‌کنید.', 'hesabix2'),
            'cta_title'        => __('قرارداد را مرکز سود کنید', 'hesabix2'),
            'cta_text'         => __('پروژه و اولین صورت‌وضعیت را در آرک باز کنید.', 'hesabix2'),
            'cta_primary'      => __('شروع برای خدمات', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('بودجه', 'hesabix2'), 'text' => __('انحراف قبل از پایان.', 'hesabix2')),
                array('title' => __('نفر', 'hesabix2'), 'text' => __('تخصیص روی پروژه.', 'hesabix2')),
                array('title' => __('وصول', 'hesabix2'), 'text' => __('صورت‌وضعیت به مطالبات.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('ساعت، پروژه، پیمان', 'hesabix2'),
                    'paragraphs' => array(
                        __('مدل درآمد فرق می‌کند؛ نیاز به مرکز هزینه و سند یکی است. خدمات پس از فروش می‌تواند به گارانتی و تعمیرگاه وصل شود.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('audiences', 'capabilities', 'groups', 'compare'),
                'audiences_title' => __('مدل‌های خدماتی', 'hesabix2'),
                'audiences' => array(
                    array('title' => __('مشاوره', 'hesabix2'), 'text' => __('ساعت و پروژه.', 'hesabix2')),
                    array('title' => __('پیمان', 'hesabix2'), 'text' => __('صورت‌وضعیت فنی و مالی.', 'hesabix2')),
                    array('title' => __('خدمات فنی', 'hesabix2'), 'text' => __('تعمیرگاه و گارانتی.', 'hesabix2')),
                    array('title' => __('نگهداشت قرارداد', 'hesabix2'), 'text' => __('دوره‌ای و SLA.', 'hesabix2')),
                ),
                'capabilities_title' => __('خدمات روی ERP', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('مرکز سود قرارداد', 'hesabix2'), 'text' => __('درآمد و هزینه روی پروژه.', 'hesabix2')),
                    array('title' => __('صورت‌وضعیت', 'hesabix2'), 'text' => __('فاکتور فاز به خزانه.', 'hesabix2')),
                    array('title' => __('منابع', 'hesabix2'), 'text' => __('نفر و خرید تخصیص‌یافته.', 'hesabix2')),
                    array('title' => __('CRM خدمات', 'hesabix2'), 'text' => __('پرونده مشتری و تمدید.', 'hesabix2')),
                ),
                'groups_title' => __('چرخه خدمت', 'hesabix2'),
                'groups' => array(
                    array('title' => __('فروش', 'hesabix2'), 'items' => array(__('پیشنهاد', 'hesabix2'), __('قرارداد', 'hesabix2'), __('فاز', 'hesabix2'))),
                    array('title' => __('اجرا', 'hesabix2'), 'items' => array(__('وظیفه', 'hesabix2'), __('نفر', 'hesabix2'), __('هزینه', 'hesabix2'))),
                    array('title' => __('صورتحساب', 'hesabix2'), 'items' => array(__('صورت‌وضعیت', 'hesabix2'), __('دریافت', 'hesabix2'), __('مانده', 'hesabix2'))),
                    array('title' => __('نگهداشت', 'hesabix2'), 'items' => array(__('تمدید', 'hesabix2'), __('SLA', 'hesabix2'), __('تیکت', 'hesabix2'))),
                ),
            ),
        )),
        'for-holding' => hesabix2_unique_story(array(
            'skin'             => 'holding',
            'hero_visual'      => 'org',
            'hero_panel_title' => __('چند شرکت، یک هسته', 'hesabix2'),
            'lead'             => __('هلدینگ: مرز شرکت، نقش، تجمیع گزارش و ایجنت بدون نشت داده بین شرکت‌ها.', 'hesabix2'),
            'intro'            => __('هلدینگ چند دفتر نمی‌خواهد؛ چند شرکت روی یک پلتفرم با مرز مشخص می‌خواهد. آرک نقش و شرکت را در هر سند حمل می‌کند. خزانه چندبانکی، حقوق جدا، تولید در یک شرکت و فروش در شرکت دیگر. تجمیع مدیریتی نباید جزئیات شرکت را قاطی کند. ایجنت MCP فقط زمینه شرکتی مجاز را می‌بیند.', 'hesabix2'),
            'cta_title'        => __('مرز شرکت را در پنل ببینید', 'hesabix2'),
            'cta_text'         => __('دو شرکت آزمایشی در آرک بسازید؛ نقش و گزارش را جدا نگه دارید.', 'hesabix2'),
            'cta_primary'      => __('شروع برای هلدینگ', 'hesabix2'),
            'story_aside'      => array(
                array('title' => __('مرز داده', 'hesabix2'), 'text' => __('نشت بین شرکت‌ها ممنوع.', 'hesabix2')),
                array('title' => __('نقش', 'hesabix2'), 'text' => __('مدیر هلدینگ در برابر کاربر شرکت.', 'hesabix2')),
                array('title' => __('تجمیع', 'hesabix2'), 'text' => __('گزارش بالا بدون قاطی کردن سند.', 'hesabix2')),
            ),
            'sections' => array(
                array(
                    'title'      => __('مقیاس بدون تعویض نرم‌افزار', 'hesabix2'),
                    'paragraphs' => array(
                        __('همان هسته‌ای که مغازه فاکتور می‌زند، هلدینگ چند شرکت را می‌چرخاند. این وعده حسابیکس است: رشد با روشن کردن ساختار، نه مهاجرت.', 'hesabix2'),
                    ),
                    'points' => array(
                        __('چند شرکت و سال مالی', 'hesabix2'),
                        __('خزانه و بانک به تفکیک', 'hesabix2'),
                        __('ایجنت با زمینه شرکت', 'hesabix2'),
                    ),
                ),
                array(
                    'title'      => __('حاکمیت داده', 'hesabix2'),
                    'paragraphs' => array(
                        __('ممیزی می‌پرسد چه کسی سند کدام شرکت را دید. لاگ نقش و ایجنت بخشی از پاسخ است. تجمیع مدیریتی لایه جداست، نه کپی دفتر.', 'hesabix2'),
                    ),
                ),
            ),
            'rich' => array(
                'compose' => array('capabilities', 'groups', 'problems', 'compare', 'journey'),
                'capabilities_title' => __('هلدینگ روی آرک', 'hesabix2'),
                'capabilities' => array(
                    array('title' => __('مرز شرکت', 'hesabix2'), 'text' => __('هر سند زمینه شرکت دارد.', 'hesabix2')),
                    array('title' => __('نقش چندلایه', 'hesabix2'), 'text' => __('کاربر شرکت در برابر ناظر هلدینگ.', 'hesabix2')),
                    array('title' => __('خزانه چندبانکی', 'hesabix2'), 'text' => __('نقدینگی جدا و قابل تجمیع.', 'hesabix2')),
                    array('title' => __('گزارش تجمیعی', 'hesabix2'), 'text' => __('بدون قاطی کردن اسناد عملیاتی.', 'hesabix2')),
                    array('title' => __('حقوق و دارایی جدا', 'hesabix2'), 'text' => __('سیاست هر شرکت روی هسته واحد.', 'hesabix2')),
                    array('title' => __('MCP امن', 'hesabix2'), 'text' => __('عامل زمینه شرکت را اشتباه نمی‌گیرد.', 'hesabix2')),
                ),
                'groups_title' => __('لایه‌های هلدینگ', 'hesabix2'),
                'groups' => array(
                    array('title' => __('ساختار', 'hesabix2'), 'items' => array(__('شرکت', 'hesabix2'), __('نقش', 'hesabix2'), __('سال مالی', 'hesabix2'))),
                    array('title' => __('عملیات', 'hesabix2'), 'items' => array(__('فروش', 'hesabix2'), __('تولید', 'hesabix2'), __('پخش', 'hesabix2'))),
                    array('title' => __('مالی', 'hesabix2'), 'items' => array(__('دفتر', 'hesabix2'), __('خزانه', 'hesabix2'), __('تجمیع', 'hesabix2'))),
                    array('title' => __('حاکمیت', 'hesabix2'), 'items' => array(__('لاگ', 'hesabix2'), __('ایجنت', 'hesabix2'), __('ممیزی', 'hesabix2'))),
                ),
                'problems_title' => __('هلدینگ با چند نرم‌افزار', 'hesabix2'),
                'problems' => array(
                    array('title' => __('تجمیع دستی', 'hesabix2'), 'text' => __('اکسل آخر ماه.', 'hesabix2'), 'fix' => __('گزارش روی مرز شرکت.', 'hesabix2')),
                    array('title' => __('نشت دسترسی', 'hesabix2'), 'text' => __('کاربر یک شرکت دفتر دیگری را می‌بیند.', 'hesabix2'), 'fix' => __('نقش روی هر سند.', 'hesabix2')),
                    array('title' => __('ایجنت بی‌زمینه', 'hesabix2'), 'text' => __('مانده هلدینگ قاطی می‌شود.', 'hesabix2'), 'fix' => __('MCP با شرکت فعال.', 'hesabix2')),
                ),
            ),
        )),
    );
}
