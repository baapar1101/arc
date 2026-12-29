<?php
/**
 * داده‌ها و توابع کمکی صفحه نخست
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

/**
 * آدرس پنل آرک
 */
function hesabix2_fp_arc_url() {
    return 'https://arc.hesabix.ir';
}

/**
 * آدرس پنل شادمان
 */
function hesabix2_fp_shad_url() {
    return 'https://app.hesabix.ir';
}

/**
 * آمار صفحه نخست (قابل فیلتر برای به‌روزرسانی از CMS یا API بعداً)
 */
function hesabix2_fp_stats() {
    $stats = array(
        array(
            'value' => 79,
            'suffix' => __('هزار', 'hesabix2'),
            'label' => __('کاربر', 'hesabix2'),
            'color' => 'brand',
        ),
        array(
            'value' => 63,
            'suffix' => __('هزار', 'hesabix2'),
            'label' => __('کسب‌وکار', 'hesabix2'),
            'color' => 'accent',
        ),
    );
    return apply_filters('hesabix2_front_page_stats', $stats);
}

/**
 * تصویر پیش‌نمای داشبورد Hero
 */
function hesabix2_fp_hero_preview_url() {
    $dir  = get_template_directory() . '/assets/img';
    $uri  = get_template_directory_uri() . '/assets/img';
    $try  = array('splash.png', 'splash.webp', 'hero-dashboard.webp', 'hero-dashboard.png');
    foreach ($try as $file) {
        if (is_readable($dir . '/' . $file)) {
            return $uri . '/' . $file;
        }
    }
    return '';
}

/**
 * سال پایان پشتیبانی شادمان (برای نمایش در محتوا)
 */
function hesabix2_fp_shadman_support_until_label() {
    return apply_filters('hesabix2_shadman_support_until_label', wp_date('Y'));
}

/**
 * متن اطلاع‌رسانی انتقال شادمان → آرک
 */
function hesabix2_fp_migration_notice() {
    $until = hesabix2_fp_shadman_support_until_label();
    return apply_filters(
        'hesabix2_migration_notice',
        sprintf(
            /* translators: %s: year (e.g. 1405) */
            __('شادمان نسخهٔ قدیمی حسابیکس است. تا پایان سال %1$s فقط پشتیبانی و به‌روزرسانی امنیتی دارد؛ به‌زودی انتقال منطقی داده‌ها به آرک فراهم می‌شود. برای شروع تازه یا آیندهٔ بلندمدت، آرک را انتخاب کنید.', 'hesabix2'),
            $until
        )
    );
}

/**
 * تضمین دسترسی رایگان به داده
 */
function hesabix2_fp_data_guarantee() {
    return apply_filters(
        'hesabix2_data_guarantee',
        __('تضمین می‌کنیم همیشه به‌صورت رایگان به اطلاعات و داده‌های خود دسترسی داشته باشید — چه در آرک و چه در شادمان.', 'hesabix2')
    );
}

/**
 * مقایسه نسخه‌های آرک و شادمان (خلاصه — برای صفحه نخست)
 */
function hesabix2_fp_version_rows() {
    if (function_exists('hesabix2_versions_summary_rows')) {
        return hesabix2_versions_summary_rows();
    }
    return array();
}

/**
 * پرسش‌های متداول
 */
function hesabix2_fp_faq_items() {
    $items = array(
        array(
            'q' => __('حسابیکس به ChatGPT وصل می‌شود؟', 'hesabix2'),
            'a' => __('بله. سرور MCP حسابیکس را به ChatGPT اضافه می‌کنید تا از دادهٔ واقعی کسب‌وکارتان گزارش بگیرید و کارهای پشتیبانی‌شده را در محدودهٔ دسترسی حساب خود انجام دهید.', 'hesabix2'),
        ),
        array(
            'q' => __('نسخهٔ آرک رایگان است؟', 'hesabix2'),
            'a' => __('بله؛ استفاده از پلتفرم آرک رایگان است. ممکن است خرید بعضی افزونه‌ها یا سرویس‌های جانبی هزینه داشته باشد، اما تضمین می‌کنیم همیشه به‌صورت رایگان به داده‌ها و اطلاعات خود دسترسی داشته باشید.', 'hesabix2'),
        ),
        array(
            'q' => __('تفاوت آرک و شادمان چیست؟', 'hesabix2'),
            'a' => sprintf(
                /* translators: 1: year */
                __('شادمان نسخهٔ قدیمی است و فقط حسابداری دارد؛ تا پایان سال %1$s فقط به‌روزرسانی امنیتی می‌گیرد. آرک نسخهٔ فعلی است با امکانات کامل (فروش، CRM، انبار، چت، ورک‌فلو، هوش مصنوعی) و رایگان برای استفادهٔ اصلی. انتقال داده به آرک به‌زودی انجام می‌شود.', 'hesabix2'),
                hesabix2_fp_shadman_support_until_label()
            ),
        ),
        array(
            'q' => __('آیا داده‌های شادمان از دست می‌رود؟', 'hesabix2'),
            'a' => __('خیر. انتقال به آرک به‌صورت منظم و شفاف برنامه‌ریزی شده است. دسترسی رایگان به اطلاعات خود را تضمین می‌کنیم؛ جزئیات مهاجرت از طریق اطلاع‌رسانی در پنل و کانال‌های رسمی اعلام می‌شود.', 'hesabix2'),
        ),
        array(
            'q' => __('آیا کد منبع در دسترس است؟', 'hesabix2'),
            'a' => __('بله؛ مخازن کد در source.hesabix.ir منتشر می‌شود و می‌توانید ماژول‌ها را بررسی یا سفارشی کنید.', 'hesabix2'),
        ),
        array(
            'q' => __('اتصال به فروشگاه وردپرس و مودیان دارید؟', 'hesabix2'),
            'a' => __('افزونهٔ ووکامرس، چت وب، مودیان، دیجی‌کالا، باسلام و ماژول‌های CRM، باشگاه، گارانتی، پخش، تولید، حقوق و تعمیرگاه در امکانات پلتفرم معرفی شده‌اند.', 'hesabix2'),
        ),
        array(
            'q' => __('هوش مصنوعی چه کمکی می‌کند؟', 'hesabix2'),
            'a' => __('تحلیل و پیشنهاد داخل پنل، به‌علاوهٔ ایجنت MCP برای ChatGPT و Claude روی دادهٔ واقعی — با همان نقش شما، نه جایگزین حسابدار.', 'hesabix2'),
        ),
        array(
            'q' => __('برای کارخانه و سازمان بزرگ هم هست؟', 'hesabix2'),
            'a' => __('بله. BOM، پخش، حقوق، دارایی ثابت، پروژه و چندشرکتی روی همان هسته‌ای است که مغازه فاکتور می‌زند. پیچیدگی را با افزونه روشن می‌کنید.', 'hesabix2'),
        ),
        array(
            'q' => __('از موبایل هم می‌شود استفاده کرد؟', 'hesabix2'),
            'a' => __('بله؛ علاوه بر رابط وب واکنش‌گرا، اپلیکیشن اندروید حسابیکس برای دانلود مستقیم از سایت در دسترس است (خارج از مارکت‌ها).', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_front_page_faq', $items);
}

/**
 * کارت‌های بخش افزونه‌ها در صفحه نخست
 *
 * @return array<int, array<string, mixed>>
 */
function hesabix2_fp_addon_cards() {
    $arc_url = hesabix2_fp_arc_url();
    $mod_url = function_exists('hesabix2_module_page_url') ? 'hesabix2_module_page_url' : null;

    $cards = array(
        array(
            'id'          => 'tax-moudian',
            'title'       => __('اتصال به سامانه مودیان', 'hesabix2'),
            'badge'       => __('فعال', 'hesabix2'),
            'badge_tone'  => 'success',
            'accent'      => 'success',
            'description' => __('ارسال خودکار فاکتورها به سامانه مودیان، دریافت تاییدیه و مدیریت ارتباط با سازمان امور مالیاتی.', 'hesabix2'),
            'hint'        => __('ارسال خودکار فاکتورها', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'tax-moudian') : $arc_url,
            'link_label'  => __('معرفی مودیان', 'hesabix2'),
        ),
        array(
            'id'          => 'woocommerce',
            'title'       => __('اتصال به ووکامرس', 'hesabix2'),
            'badge'       => __('در دسترس', 'hesabix2'),
            'badge_tone'  => 'brand',
            'accent'      => 'brand',
            'description' => __('همگام‌سازی فروشگاه با حسابیکس؛ سفارشات، محصولات و مشتریان به‌صورت خودکار ثبت می‌شوند.', 'hesabix2'),
            'layout'      => 'wc_plugin',
        ),
        array(
            'id'          => 'crm',
            'title'       => __('CRM و مدیریت مشتریان', 'hesabix2'),
            'badge'       => __('ماژول آرک', 'hesabix2'),
            'badge_tone'  => 'amber',
            'accent'      => 'amber',
            'description' => __('پروندهٔ یکپارچه مشتری؛ پیام بله و تلگرام، چت سایت، فاکتور و فروش روی یک مخاطب — بدون اکسل پراکنده.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'crm') : $arc_url,
            'link_label'  => __('معرفی CRM', 'hesabix2'),
        ),
        array(
            'id'          => 'loyalty',
            'title'       => __('باشگاه مشتریان', 'hesabix2'),
            'badge'       => __('ماژول آرک', 'hesabix2'),
            'badge_tone'  => 'rose',
            'accent'      => 'rose',
            'description' => __('امتیاز، سطح‌بندی و پاداش وفاداری بر اساس خرید واقعی؛ یکپارچه با CRM و فاکتور.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'loyalty') : $arc_url,
            'link_label'  => __('معرفی باشگاه مشتریان', 'hesabix2'),
        ),
        array(
            'id'          => 'warranty',
            'title'       => __('گارانتی کالا', 'hesabix2'),
            'badge'       => __('ماژول آرک', 'hesabix2'),
            'badge_tone'  => 'emerald',
            'accent'      => 'emerald',
            'description' => __('ثبت و پیگیری گارانتی محصولات؛ سریال، مدت ضمانت و خدمات پس از فروش در کنار فاکتور و انبار.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'warranty') : $arc_url,
            'link_label'  => __('معرفی گارانتی', 'hesabix2'),
        ),
        array(
            'id'          => 'distribution-visitory',
            'title'       => __('پخش مویرگی و ویزیتوری', 'hesabix2'),
            'badge'       => __('ماژول آرک', 'hesabix2'),
            'badge_tone'  => 'orange',
            'accent'      => 'orange',
            'description' => __('مدیریت پخش مویرگی، موزعین و مطالبات؛ به‌همراه ویزیتوری برای برنامه‌ریزی ویزیت، ثبت سفارش میدانی و گزارش مسیر تیم فروش.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'distribution') : $arc_url,
            'link_label'  => __('معرفی پخش مویرگی', 'hesabix2'),
        ),
        array(
            'id'          => 'digikala',
            'title'       => __('اتصال به دیجیکالا', 'hesabix2'),
            'badge'       => __('مارکت‌پلیس', 'hesabix2'),
            'badge_tone'  => 'red',
            'accent'      => 'red',
            'description' => __('همگام‌سازی سفارش و موجودی دیجی‌کالا با حسابیکس؛ گزارش فروش چندکاناله در یک پنل.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'integrations') : $arc_url,
            'link_label'  => __('راه‌اندازی اتصال', 'hesabix2'),
        ),
        array(
            'id'          => 'basalam',
            'title'       => __('اتصال به باسلام', 'hesabix2'),
            'badge'       => __('مارکت‌پلیس', 'hesabix2'),
            'badge_tone'  => 'teal',
            'accent'      => 'teal',
            'description' => __('یکپارچه‌سازی فروش باسلام با حسابیکس؛ سفارش، کالا و گزارش واحد از کانال‌های آنلاین.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'integrations') : $arc_url,
            'link_label'  => __('راه‌اندازی اتصال', 'hesabix2'),
        ),
        array(
            'id'          => 'repair-shop',
            'title'       => __('مدیریت تعمیرگاه', 'hesabix2'),
            'badge'       => __('ماژول آرک', 'hesabix2'),
            'badge_tone'  => 'slate',
            'accent'      => 'slate',
            'description' => __('پذیرش دستگاه، پیگیری مراحل تعمیر، قطعات مصرفی و صدور فاکتور خدمات — برای تعمیرگاه و فروشگاه خدماتی.', 'hesabix2'),
            'url'         => $mod_url ? call_user_func($mod_url, 'repair-shop') : $arc_url,
            'link_label'  => __('معرفی تعمیرگاه', 'hesabix2'),
        ),
        array(
            'id'          => 'chat-wp',
            'title'       => __('افزونهٔ وردپرس — اتصال چت وب', 'hesabix2'),
            'badge'       => __('وردپرس', 'hesabix2'),
            'badge_tone'  => 'violet',
            'accent'      => 'violet',
            'description' => __('ویجت گفتگو را روی سایت وردپرس خود نصب کنید و مکالمات را مستقیم به چت وب و حسابیکس متصل نگه دارید.', 'hesabix2'),
            'layout'      => 'wide',
            'url'         => 'https://source.hesabix.ir/hesabix/HesabixChatPlugin/releases',
            'link_label'  => __('صفحهٔ انتشار افزونه', 'hesabix2'),
            'link_class'  => 'hesabix2-chat-wp-cta',
        ),
    );

    return apply_filters('hesabix2_front_page_addon_cards', $cards);
}

/**
 * کلاس‌های Tailwind برای کارت افزونه (رنگ accent و badge)
 *
 * @param string $accent
 * @param string $part accent|badge_bg|badge_text
 * @return string
 */
function hesabix2_fp_addon_tone_class($accent, $part = 'accent') {
    $map = array(
        'success' => array(
            'accent'     => 'bg-success-500',
            'badge_bg'   => 'bg-success-500/15',
            'badge_text' => 'text-success-600',
        ),
        'brand'   => array(
            'accent'     => 'bg-brand-500',
            'badge_bg'   => 'bg-brand-500/15',
            'badge_text' => 'text-brand-600',
        ),
        'violet'  => array(
            'accent'     => 'bg-violet-500',
            'badge_bg'   => 'bg-violet-500/15',
            'badge_text' => 'text-violet-700',
        ),
        'amber'   => array(
            'accent'     => 'bg-amber-500',
            'badge_bg'   => 'bg-amber-500/15',
            'badge_text' => 'text-amber-700',
        ),
        'rose'    => array(
            'accent'     => 'bg-rose-500',
            'badge_bg'   => 'bg-rose-500/15',
            'badge_text' => 'text-rose-700',
        ),
        'emerald' => array(
            'accent'     => 'bg-emerald-500',
            'badge_bg'   => 'bg-emerald-500/15',
            'badge_text' => 'text-emerald-700',
        ),
        'orange'  => array(
            'accent'     => 'bg-orange-500',
            'badge_bg'   => 'bg-orange-500/15',
            'badge_text' => 'text-orange-700',
        ),
        'sky'     => array(
            'accent'     => 'bg-sky-500',
            'badge_bg'   => 'bg-sky-500/15',
            'badge_text' => 'text-sky-700',
        ),
        'red'     => array(
            'accent'     => 'bg-red-500',
            'badge_bg'   => 'bg-red-500/15',
            'badge_text' => 'text-red-700',
        ),
        'teal'    => array(
            'accent'     => 'bg-teal-500',
            'badge_bg'   => 'bg-teal-500/15',
            'badge_text' => 'text-teal-700',
        ),
        'slate'   => array(
            'accent'     => 'bg-slate-600',
            'badge_bg'   => 'bg-slate-500/15',
            'badge_text' => 'text-slate-700',
        ),
    );

    $tone = isset($map[ $accent ]) ? $map[ $accent ] : $map['brand'];

    return isset($tone[ $part ]) ? $tone[ $part ] : $tone['accent'];
}

/**
 * لینک مستندات (WeDocs در صورت وجود)
 */
function hesabix2_fp_docs_url() {
    if (function_exists('wedocs_get_general_settings')) {
        $docs_home = wedocs_get_general_settings('docs_home', '');
        if ($docs_home) {
            return get_permalink((int) $docs_home);
        }
    }
    $docs = get_pages(array(
        'meta_key'   => '_wp_page_template',
        'meta_value' => 'wedocs/shortcode.php',
        'number'     => 1,
    ));
    if (!empty($docs)) {
        return get_permalink($docs[0]->ID);
    }
    return home_url('/docs/');
}

/**
 * برچسب یکپارچهٔ CTA اصلی
 */
function hesabix2_fp_cta_primary_label() {
    return apply_filters('hesabix2_fp_cta_primary_label', __('شروع رایگان', 'hesabix2'));
}

/**
 * زیرتیتر Hero — یک خط، مزیت‌محور
 */
function hesabix2_fp_hero_subtitle() {
    return apply_filters(
        'hesabix2_fp_hero_subtitle',
        __('از مغازه تا کارخانه: مالی، فروش، انبار و تولید روی یک هستهٔ متن‌باز — ChatGPT از طریق MCP به دادهٔ واقعی وصل می‌شود.', 'hesabix2')
    );
}

/**
 * نشانی صفحهٔ اتصال ChatGPT / MCP
 */
function hesabix2_fp_chatgpt_url() {
    $pages = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => 'page-chatgpt-hesabix.php',
            'number'     => 1,
        )
    );
    if (!empty($pages)) {
        return get_permalink($pages[0]->ID);
    }
    return home_url('/chatgpt-hesabix/');
}

/**
 * نشانی عمومی سرور MCP آرک
 */
function hesabix2_fp_mcp_endpoint() {
    return apply_filters('hesabix2_fp_mcp_endpoint', 'https://arc.hesabix.ir/api/v1/ai/mcp');
}

/**
 * سه ستون بیانیهٔ آزادی
 *
 * @return array<int, array{kicker: string, title: string, desc: string}>
 */
function hesabix2_fp_freedom_pillars() {
    $items = array(
        array(
            'kicker' => __('رایگان', 'hesabix2'),
            'title'  => __('هسته بدون اشتراک', 'hesabix2'),
            'desc'   => __('پلتفرم آرک برای استفادهٔ اصلی رایگان است. کارت بانکی نمی‌خواهیم؛ افزونه‌ها فقط اگر لازم‌تان باشد.', 'hesabix2'),
        ),
        array(
            'kicker' => __('متن‌باز', 'hesabix2'),
            'title'  => __('کد در دسترس شماست', 'hesabix2'),
            'desc'   => __('مخازن عمومی، مجوز GPL. ماژول را بخوانید، فورک کنید یا نسخهٔ سازمانی خودتان را بسازید.', 'hesabix2'),
        ),
        array(
            'kicker' => __('مالکیت داده', 'hesabix2'),
            'title'  => __('قفل فروشنده نداریم', 'hesabix2'),
            'desc'   => __('تضمین می‌کنیم همیشه رایگان به اطلاعات خودتان دسترسی داشته باشید — در آرک و در شادمان.', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_fp_freedom_pillars', $items);
}

/**
 * واریانت‌های A/B تست عنوان Hero
 *
 * @return array<string, array{title: string, subtitle?: string}>
 */
function hesabix2_fp_hero_ab_variants() {
    $variants = array(
        'a' => array(
            'title'    => __('اتاق فرمان کسب‌وکارِ آینده', 'hesabix2'),
            'subtitle' => __('از مغازه تا کارخانه: مالی، فروش، انبار و تولید روی یک هستهٔ متن‌باز — ChatGPT از طریق MCP به دادهٔ واقعی وصل می‌شود.', 'hesabix2'),
        ),
        'b' => array(
            'title'    => __('نرم‌افزار کسب‌وکار نسل بعد؛ متن‌باز و رایگان', 'hesabix2'),
            'subtitle' => __('از فاکتور مغازه تا BOM کارخانه و ایجنت MCP. حسابیکس روی دادهٔ واقعی شما کار می‌کند.', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_fp_hero_ab_variants', $variants);
}

/**
 * آیا A/B تست Hero فعال است؟
 */
function hesabix2_fp_hero_ab_enabled() {
    return (bool) apply_filters('hesabix2_fp_hero_ab_enabled', true);
}

/**
 * نام کوکی واریانت Hero
 */
function hesabix2_fp_hero_ab_cookie_name() {
    return 'hesabix_fp_h1_var';
}

/**
 * واریانت HTML سمت سرور همیشه a است تا صفحهٔ نخست قابل کش باشد.
 * انتخاب a/b و کوکی فقط در JS انجام می‌شود.
 */
function hesabix2_fp_hero_ab_variant() {
    return 'a';
}

/**
 * عنوان Hero — با پشتیبانی A/B
 */
function hesabix2_fp_hero_title() {
    if (hesabix2_fp_hero_ab_enabled()) {
        $variants = hesabix2_fp_hero_ab_variants();
        if (!empty($variants['a']['title'])) {
            $title = $variants['a']['title'];
            return apply_filters('hesabix2_fp_hero_display_title', $title);
        }
    }

    $title = apply_filters(
        'hesabix2_fp_hero_title',
        __('اتاق فرمان کسب‌وکارِ آینده', 'hesabix2')
    );
    return apply_filters('hesabix2_fp_hero_display_title', $title);
}

/**
 * زیرتیتر Hero — هماهنگ با واریانت A/B
 */
function hesabix2_fp_hero_subtitle_for_visitor() {
    if (hesabix2_fp_hero_ab_enabled()) {
        $variants = hesabix2_fp_hero_ab_variants();
        if (!empty($variants['a']['subtitle'])) {
            return apply_filters('hesabix2_fp_hero_subtitle', $variants['a']['subtitle']);
        }
    }
    return hesabix2_fp_hero_subtitle();
}

/**
 * آیتم‌های نوار اعتماد زیر Hero
 *
 * @return array<int, array{icon: string, label: string}>
 */
function hesabix2_fp_trust_badges() {
    $items = array(
        array('icon' => 'moudian', 'label' => __('اتصال رسمی مودیان', 'hesabix2')),
        array('icon' => 'opensource', 'label' => __('متن‌باز', 'hesabix2')),
        array('icon' => 'data', 'label' => __('دسترسی رایگان به داده', 'hesabix2')),
        array('icon' => 'cloud', 'label' => __('ابری و مقیاس‌پذیر', 'hesabix2')),
    );
    return apply_filters('hesabix2_front_page_trust_badges', $items);
}

/**
 * لوگوی کسب‌وکارها / شرکا برای نوار اعتماد
 *
 * @return array<int, array{name: string, logo: string, url?: string}>
 */
function hesabix2_fp_trust_logos() {
    $img_uri = get_template_directory_uri() . '/assets/img';
    $logos   = array(
        array(
            'name' => __('پارس پک', 'hesabix2'),
            'logo' => $img_uri . '/parspack.png',
            'url'  => 'https://parspack.ir',
        ),
        array(
            'name' => __('ملی پیامک', 'hesabix2'),
            'logo' => $img_uri . '/melipayamak.png',
            'url'  => 'https://mellipayamak.com',
        ),
        array(
            'name' => __('ایران موتور برق', 'hesabix2'),
            'logo' => $img_uri . '/motorbargh.png',
            'url'  => 'https://irmotorbargh.com',
        ),
    );
    return apply_filters('hesabix2_front_page_trust_logos', $logos);
}

/**
 * سه نتیجهٔ کلیدی (Outcome-based)
 *
 * @return array<int, array{title: string, desc: string, icon: string}>
 */
function hesabix2_fp_outcomes() {
    $items = array(
        array(
            'title' => __('مالی منظم و شفاف', 'hesabix2'),
            'desc'  => __('حسابداری، فاکتور و گزارش مالی در یک منبع — بدون پراکندگی بین چند ابزار.', 'hesabix2'),
            'icon'  => 'finance',
        ),
        array(
            'title' => __('فروش و مشتری بیشتر', 'hesabix2'),
            'desc'  => __('CRM، باشگاه وفاداری و چت آنلاین برای تبدیل بازدیدکننده به مشتری وفادار.', 'hesabix2'),
            'icon'  => 'sales',
        ),
        array(
            'title' => __('اتوماسیون با هوش مصنوعی', 'hesabix2'),
            'desc'  => __('ورک‌فلو و اتوماسیون رویدادها — AI تحلیل می‌کند، پیشنهاد می‌دهد و کارهای تکراری را خودکار می‌کند.', 'hesabix2'),
            'icon'  => 'ai',
        ),
    );
    return apply_filters('hesabix2_front_page_outcomes', $items);
}

/**
 * چهار صحنهٔ تور محصول صفحهٔ نخست
 *
 * @return array<int, array<string, mixed>>
 */
function hesabix2_fp_tour_scenes() {
    $mod_url = function_exists('hesabix2_module_page_url') ? 'hesabix2_module_page_url' : null;
    $arc_url = hesabix2_fp_arc_url();
    $mod     = static function ($key) use ($mod_url, $arc_url) {
        return $mod_url ? call_user_func($mod_url, $key) : $arc_url;
    };

    $scenes = array(
        array(
            'id'     => 'finance',
            'label'  => __('مالی', 'hesabix2'),
            'kicker' => __('حسابداری و مودیان', 'hesabix2'),
            'title'  => __('دفتر مالی زنده؛ نه چند فایل اکسل', 'hesabix2'),
            'desc'   => __('اسناد، تراز و داشبورد در یک منبع. فاکتورها به سامانهٔ مودیان می‌روند و گزارش دوره همیشه آماده است.', 'hesabix2'),
            'points' => array(
                __('اسناد و تراز لحظه‌ای', 'hesabix2'),
                __('اتصال رسمی مودیان', 'hesabix2'),
                __('گزارش دوره‌ای بدون خروجی دستی', 'hesabix2'),
            ),
            'url'    => $mod('accounting'),
            'cta'    => __('حسابداری و گزارش', 'hesabix2'),
        ),
        array(
            'id'     => 'sales',
            'label'  => __('فروش', 'hesabix2'),
            'kicker' => __('فاکتور، CRM و وفاداری', 'hesabix2'),
            'title'  => __('از بازدیدکننده تا مشتری وفادار', 'hesabix2'),
            'desc'   => __('چرخهٔ فروش، پروندهٔ مشتری و باشگاه امتیاز روی یک مخاطب می‌نشیند — بدون پراکندگی بین چند ابزار.', 'hesabix2'),
            'points' => array(
                __('فاکتور و پیش‌فاکتور یکپارچه', 'hesabix2'),
                __('CRM و فرصت فروش', 'hesabix2'),
                __('باشگاه مشتریان روی خرید واقعی', 'hesabix2'),
            ),
            'url'    => $mod('crm'),
            'cta'    => __('CRM و فروش', 'hesabix2'),
        ),
        array(
            'id'     => 'ops',
            'label'  => __('عملیات', 'hesabix2'),
            'kicker' => __('انبار، پخش و تولید', 'hesabix2'),
            'title'  => __('از موجودی مغازه تا خط کارخانه', 'hesabix2'),
            'desc'   => __('چند انبار، پخش مویرگی و BOM روی همان کالایی که فاکتور می‌شود. نقش تیم جداست؛ منبع حقیقت یکی است.', 'hesabix2'),
            'points' => array(
                __('چند انبار و گردش کالا', 'hesabix2'),
                __('پخش، ویزیت و وصول', 'hesabix2'),
                __('تولید، BOM و بهای تمام‌شده', 'hesabix2'),
            ),
            'url'    => $mod('inventory'),
            'cta'    => __('انبار و عملیات', 'hesabix2'),
        ),
        array(
            'id'     => 'ai',
            'label'  => __('هوش مصنوعی', 'hesabix2'),
            'kicker' => __('ایجنت، MCP و ورک‌فلو', 'hesabix2'),
            'title'  => __('دستیار روی دادهٔ واقعی؛ نه چت تزئینی', 'hesabix2'),
            'desc'   => __('ChatGPT و Claude از طریق MCP به فروش، مانده و انبار وصل می‌شوند — با همان نقش شما. ورک‌فلو رویداد را به اقدام تبدیل می‌کند.', 'hesabix2'),
            'points' => array(
                __('سرور MCP و افزونه ChatGPT', 'hesabix2'),
                __('اقدام در محدودهٔ نقش', 'hesabix2'),
                __('ورک‌فلو بین ماژول‌ها', 'hesabix2'),
            ),
            'url'    => $mod('agents'),
            'cta'    => __('ایجنت و MCP', 'hesabix2'),
        ),
    );

    return apply_filters('hesabix2_front_page_tour_scenes', $scenes);
}

/**
 * چهار اتصال کلیدی برای نوار صفحهٔ نخست
 *
 * @return array<int, array{id: string, title: string, hint: string}>
 */
function hesabix2_fp_key_integrations() {
    $items = array(
        array(
            'id'    => 'moudian',
            'title' => __('مودیان', 'hesabix2'),
            'hint'  => __('صورتحساب الکترونیک', 'hesabix2'),
        ),
        array(
            'id'    => 'woocommerce',
            'title' => __('ووکامرس', 'hesabix2'),
            'hint'  => __('سفارش و موجودی', 'hesabix2'),
        ),
        array(
            'id'    => 'marketplace',
            'title' => __('دیجی‌کالا و باسلام', 'hesabix2'),
            'hint'  => __('فروش چندکاناله', 'hesabix2'),
        ),
        array(
            'id'    => 'chat',
            'title' => __('چت وب', 'hesabix2'),
            'hint'  => __('گفت‌وگو روی سایت', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_front_page_key_integrations', $items);
}

/**
 * سطوح قیمت‌گذاری شفاف
 *
 * @return array<int, array<string, mixed>>
 */
function hesabix2_fp_pricing_tiers() {
    $arc_url = hesabix2_fp_arc_url();
    $tiers   = array(
        array(
            'name'        => __('پلتفرم آرک', 'hesabix2'),
            'price'       => __('رایگان', 'hesabix2'),
            'price_note'  => __('استفادهٔ اصلی پلتفرم', 'hesabix2'),
            'highlight'   => true,
            'features'    => array(
                __('حسابداری، فروش، انبار و CRM', 'hesabix2'),
                __('ورک‌فلو و هوش مصنوعی', 'hesabix2'),
                __('چند کاربر و نقش‌ها', 'hesabix2'),
                __('دسترسی رایگان به داده‌ها', 'hesabix2'),
            ),
            'cta_label'   => hesabix2_fp_cta_primary_label(),
            'cta_url'     => $arc_url,
            'cta_entry'   => 'arc',
        ),
        array(
            'name'        => __('افزونه‌ها و سرویس‌ها', 'hesabix2'),
            'price'       => __('اختیاری', 'hesabix2'),
            'price_note'  => __('بر اساس ماژول', 'hesabix2'),
            'highlight'   => false,
            'features'    => array(
                __('اتصال مودیان، ووکامرس، دیجی‌کالا', 'hesabix2'),
                __('چت وب، باشگاه مشتریان، گارانتی', 'hesabix2'),
                __('پخش مویرگی، ویزیتوری، تعمیرگاه', 'hesabix2'),
                __('پشتیبانی حرفه‌ای و قرارداد سازمانی', 'hesabix2'),
            ),
            'cta_label'   => __('مشاهدهٔ افزونه‌ها', 'hesabix2'),
            'cta_url'     => function_exists('hesabix2_module_page_url') ? hesabix2_module_page_url('platform') . '#plugins' : home_url('/#plugins'),
            'cta_entry'   => '',
        ),
    );
    return apply_filters('hesabix2_front_page_pricing_tiers', $tiers);
}

/**
 * نظرات مشتریان
 *
 * @return array<int, array<string, string>>
 */
function hesabix2_fp_testimonials() {
    $items = array(
        array(
            'quote'  => __('برای چاپخانه برادرم دنبال نرم‌افزار حسابداری آنلاین بودم؛ به حسابیکس برخورد کردم و از همان اول راضی بودم.', 'hesabix2'),
            'name'   => __('حمیدرضا تینای تهرانی', 'hesabix2'),
            'role'   => __('صاحب چاپخانه', 'hesabix2'),
            'initial'=> 'ح',
            'tone'   => 'violet',
        ),
        array(
            'quote'  => __('شرکت خدمات کامپیوتری دارم؛ با حسابیکس مدیریت مالی خیلی ساده شد. قبلاً نرم‌افزارهای دیگر یا پیچیده بودند یا کم‌امکانات.', 'hesabix2'),
            'name'   => __('محمد رضایی', 'hesabix2'),
            'role'   => __('مدیر شرکت', 'hesabix2'),
            'initial'=> 'م',
            'tone'   => 'brand',
        ),
        array(
            'quote'  => __('فروشگاه پوشاک دارم؛ با معرفی حسابیکس از طرف دوست، از روز اول مدیریت موجودی و حساب‌وکتاب برام راحت شد.', 'hesabix2'),
            'name'   => __('فاطمه محمدی', 'hesabix2'),
            'role'   => __('فروشگاه پوشاک', 'hesabix2'),
            'initial'=> 'ف',
            'tone'   => 'accent',
        ),
    );
    return apply_filters('hesabix2_front_page_testimonials', $items);
}

/**
 * مراحل شروع سریع
 *
 * @return array<int, array{title: string, desc: string}>
 */
function hesabix2_fp_getting_started_steps() {
    $steps = array(
        array(
            'title' => __('ثبت‌نام رایگان', 'hesabix2'),
            'desc'  => __('بدون کارت بانکی؛ با ایمیل یا شماره، در چند دقیقه پنل را بسازید.', 'hesabix2'),
        ),
        array(
            'title' => __('راه‌اندازی سریع', 'hesabix2'),
            'desc'  => __('تعریف کسب‌وکار، مخاطبین، انبار و اولین فاکتور — همان روز شروع به کار کنید.', 'hesabix2'),
        ),
        array(
            'title' => __('بهره‌برداری و پشتیبانی', 'hesabix2'),
            'desc'  => __('از وب، موبایل و تبلت کار کنید؛ پشتیبانی از تماس، تلگرام، بله و انجمن.', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_front_page_getting_started', $steps);
}

/**
 * حل آدرس رسانهٔ متحرک — ترجیح webm/mp4/webp بر gif
 *
 * @param array<int, string> $try
 * @return array{url: string, type: string}
 */
function hesabix2_fp_resolve_motion_media(array $try) {
    $dir = get_template_directory() . '/assets/img';
    $uri = get_template_directory_uri() . '/assets/img';
    foreach ($try as $file) {
        if (!is_string($file) || $file === '') {
            continue;
        }
        $path = $dir . '/' . $file;
        if (!is_readable($path)) {
            continue;
        }
        $url  = $uri . '/' . $file;
        $type = 'image';
        if (preg_match('/\.(webm|mp4)$/i', $file)) {
            $type = 'video';
        } elseif (preg_match('/\.gif$/i', $file)) {
            $type = 'gif';
        }
        return array('url' => $url, 'type' => $type);
    }
    return array('url' => '', 'type' => '');
}

/**
 * صفحات بازاریابی و راهنما به اسکریپت فروشگاه نیاز ندارند.
 *
 * @return bool
 */
function hesabix2_should_dequeue_store_assets() {
    if (is_front_page()) {
        return true;
    }
    if (function_exists('hesabix2_is_module_page') && hesabix2_is_module_page()) {
        return true;
    }
    if (function_exists('hhelp_is_help') && hhelp_is_help()) {
        return true;
    }
    return false;
}

/**
 * غیرفعال‌سازی اسکریپت‌های سنگین در صفحه نخست، ماژول‌ها و راهنما
 */
function hesabix2_front_page_dequeue_heavy_assets() {
    if (!hesabix2_should_dequeue_store_assets()) {
        return;
    }

    $wc_scripts = array(
        'woocommerce',
        'wc-cart-fragments',
        'jquery-blockui',
        'wc-add-to-cart',
        'js-cookie',
        'sourcebuster-js',
        'wc-order-attribution',
    );
    foreach ($wc_scripts as $handle) {
        wp_dequeue_script($handle);
        wp_deregister_script($handle);
    }

    $wc_styles = array(
        'woocommerce-layout',
        'woocommerce-smallscreen',
        'woocommerce-general',
        'wc-blocks-style',
        'wc-blocks-vendors-style',
    );
    foreach ($wc_styles as $handle) {
        wp_dequeue_style($handle);
        wp_deregister_style($handle);
    }

    if (!is_customize_preview()) {
        wp_dequeue_script('jquery-migrate');
    }

    wp_dequeue_script('image_zoooom');
    wp_dequeue_script('image_zoooom-init');
    wp_dequeue_script('prettyPhoto');
    wp_dequeue_script('prettyPhoto-init');
    wp_dequeue_style('image_zoooom');
}
add_action('wp_enqueue_scripts', 'hesabix2_front_page_dequeue_heavy_assets', 999);
add_action('wp_print_scripts', 'hesabix2_front_page_dequeue_heavy_assets', 1);

/**
 * آمار A/B تست Hero
 *
 * @return array<string, array{impressions: int, cta_clicks: int}>
 */
function hesabix2_fp_hero_ab_stats() {
    $stats = get_option('hesabix2_fp_ab_stats', array());
    if (!is_array($stats)) {
        $stats = array();
    }
    foreach (array('a', 'b') as $v) {
        if (!isset($stats[ $v ]) || !is_array($stats[ $v ])) {
            $stats[ $v ] = array('impressions' => 0, 'cta_clicks' => 0);
        }
    }
    return $stats;
}

/**
 * ثبت رویداد A/B
 *
 * @param string $variant a|b
 * @param string $event   impression|cta_click
 */
function hesabix2_fp_hero_ab_record($variant, $event) {
    if (!in_array($variant, array('a', 'b'), true)) {
        return;
    }
    if (!in_array($event, array('impression', 'cta_click'), true)) {
        return;
    }

    $stats = hesabix2_fp_hero_ab_stats();
    $key   = ('cta_click' === $event) ? 'cta_clicks' : 'impressions';
    $stats[ $variant ][ $key ] = (int) $stats[ $variant ][ $key ] + 1;
    update_option('hesabix2_fp_ab_stats', $stats, false);
}

/**
 * AJAX — ثبت impression یا کلیک CTA
 */
function hesabix2_fp_hero_ab_ajax() {
    check_ajax_referer('hesabix2_fp_ab', 'nonce');

    $variant = isset($_POST['variant']) ? sanitize_key(wp_unslash($_POST['variant'])) : '';
    $event   = isset($_POST['event']) ? sanitize_key(wp_unslash($_POST['event'])) : '';

    if (!hesabix2_fp_hero_ab_enabled()) {
        wp_send_json_success(array('skipped' => true));
    }

    hesabix2_fp_hero_ab_record($variant, $event);
    wp_send_json_success(array('recorded' => true));
}
add_action('wp_ajax_hesabix2_fp_ab', 'hesabix2_fp_hero_ab_ajax');
add_action('wp_ajax_nopriv_hesabix2_fp_ab', 'hesabix2_fp_hero_ab_ajax');

/**
 * کارت‌های موقعیت کسب‌وکار در صفحه نخست
 *
 * @return array<int, array{key: string, title: string, lead: string, url: string}>
 */
function hesabix2_fp_industry_cards() {
    $keys = array(
        'for-shop',
        'for-retail',
        'for-online',
        'for-pakhsh',
        'for-factory',
        'for-food',
        'for-pharma',
        'for-energy',
        'for-services',
        'for-holding',
    );
    $cards = array();
    foreach ($keys as $key) {
        $def = function_exists('hesabix2_module_page_def') ? hesabix2_module_page_def($key) : null;
        if (!$def) {
            continue;
        }
        $cards[] = array(
            'key'   => $key,
            'title' => isset($def['title']) ? (string) $def['title'] : $key,
            'lead'  => isset($def['lead']) ? (string) $def['lead'] : '',
            'url'   => function_exists('hesabix2_module_page_url') ? hesabix2_module_page_url($key) : home_url('/'),
        );
    }
    return apply_filters('hesabix2_front_page_industry_cards', $cards);
}

/**
 * افزونه‌های برجسته صفحه نخست
 *
 * @return array<int, array{title: string, hint: string, url: string}>
 */
function hesabix2_fp_plugin_highlights() {
    $mod = function_exists('hesabix2_module_page_url') ? 'hesabix2_module_page_url' : null;
    $url = static function ($key) use ($mod) {
        return $mod ? call_user_func($mod, $key) : home_url('/');
    };
    $items = array(
        array('title' => __('خزانه', 'hesabix2'), 'hint' => __('چک، صندوق، بانک', 'hesabix2'), 'url' => $url('treasury')),
        array('title' => __('حقوق', 'hesabix2'), 'hint' => __('فیش و سند مالی', 'hesabix2'), 'url' => $url('payroll')),
        array('title' => __('تولید', 'hesabix2'), 'hint' => __('BOM و سفارش ساخت', 'hesabix2'), 'url' => $url('production')),
        array('title' => __('پخش', 'hesabix2'), 'hint' => __('ویزیت و وصول', 'hesabix2'), 'url' => $url('distribution')),
        array('title' => __('دارایی ثابت', 'hesabix2'), 'hint' => __('پلاک و استهلاک', 'hesabix2'), 'url' => $url('fixed-assets')),
        array('title' => __('ایجنت MCP', 'hesabix2'), 'hint' => __('ChatGPT و Claude', 'hesabix2'), 'url' => $url('agents')),
    );
    return apply_filters('hesabix2_front_page_plugin_highlights', $items);
}

