<?php
/**
 * اپلیکیشن اندروید حسابیکس — URLها، ایجاد برگه، متادیتا
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

/**
 * آدرس صفحهٔ انتشار اندروید.
 *
 * @return string
 */
function hesabix2_android_page_url() {
    static $cached = null;
    if ($cached !== null) {
        return $cached;
    }
    $pages = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => 'page-android.php',
            'number'     => 1,
        )
    );
    $cached = !empty($pages)
        ? get_permalink($pages[0]->ID)
        : home_url('/android/');
    return apply_filters('hesabix2_android_page_url', $cached);
}

/**
 * لینک مستقیم دانلود فایل APK.
 * قابل تنظیم از ظاهر → تنظیمات قالب، یا فیلتر hesabix2_android_apk_url.
 *
 * @return string
 */
function hesabix2_android_apk_url() {
    $default = 'https://cdn.hesabix.ir/android/hesabix-latest.apk';
    $option  = get_option('hesabix2_android_apk_url', $default);
    $url     = is_string($option) && $option !== '' ? $option : $default;
    return esc_url_raw(apply_filters('hesabix2_android_apk_url', $url));
}

/**
 * نسخهٔ نمایشی اپ (متن روی صفحه).
 *
 * @return string
 */
function hesabix2_android_app_version() {
    $ver = get_option('hesabix2_android_app_version', '1.0.0');
    if (!is_string($ver) || $ver === '') {
        $ver = '1.0.0';
    }
    return apply_filters('hesabix2_android_app_version', $ver);
}

/**
 * حداقل نسخهٔ اندروید.
 *
 * @return string
 */
function hesabix2_android_min_os() {
    $os = get_option('hesabix2_android_min_os', 'Android 8.0+');
    if (!is_string($os) || $os === '') {
        $os = 'Android 8.0+';
    }
    return apply_filters('hesabix2_android_min_os', $os);
}

/**
 * اندازهٔ تقریبی پکیج.
 *
 * @return string
 */
function hesabix2_android_apk_size() {
    $size = get_option('hesabix2_android_apk_size', '≈ ۳۵ مگابایت');
    if (!is_string($size) || $size === '') {
        $size = '≈ ۳۵ مگابایت';
    }
    return apply_filters('hesabix2_android_apk_size', $size);
}

/**
 * ویژگی‌های اپ برای صفحهٔ انتشار.
 *
 * @return array<int, array{title: string, desc: string, icon: string}>
 */
function hesabix2_android_features() {
    $features = array(
        array(
            'icon'  => 'dashboard',
            'title' => __('داشبورد لحظه‌ای', 'hesabix2'),
            'desc'  => __('وضعیت فروش، موجودی و مطالبات را از هرجا ببینید — بدون وابستگی به دسکتاپ.', 'hesabix2'),
        ),
        array(
            'icon'  => 'invoice',
            'title' => __('فاکتور و پیش‌فاکتور', 'hesabix2'),
            'desc'  => __('صدور سریع فاکتور، جستجوی مشتری و پیگیری وضعیت پرداخت روی موبایل.', 'hesabix2'),
        ),
        array(
            'icon'  => 'warehouse',
            'title' => __('انبار در جیب شما', 'hesabix2'),
            'desc'  => __('موجودی چند انبار، هشدار کمبود و گردش کالا هنگام ویزیت یا انبارداری.', 'hesabix2'),
        ),
        array(
            'icon'  => 'crm',
            'title' => __('CRM و پیگیری مشتری', 'hesabix2'),
            'desc'  => __('پروندهٔ مشتری، یادداشت و فعالیت‌ها را در مسیر فروش همراه داشته باشید.', 'hesabix2'),
        ),
        array(
            'icon'  => 'offline',
            'title' => __('کار آفلاین هوشمند', 'hesabix2'),
            'desc'  => __('بخشی از عملیات در حالت آفلاین ذخیره و با اتصال دوباره همگام می‌شود.', 'hesabix2'),
        ),
        array(
            'icon'  => 'secure',
            'title' => __('ورود امن و نقش‌ها', 'hesabix2'),
            'desc'  => __('همان حساب آرک؛ سطح دسترسی نقش‌ها روی اپ هم اعمال می‌شود.', 'hesabix2'),
        ),
        array(
            'icon'  => 'notify',
            'title' => __('اعلان‌های کاربردی', 'hesabix2'),
            'desc'  => __('یادآوری سررسید، هشدار موجودی و رویدادهای مهم کسب‌وکار.', 'hesabix2'),
        ),
        array(
            'icon'  => 'sync',
            'title' => __('همگام با وب و دسکتاپ', 'hesabix2'),
            'desc'  => __('یک منبع حقیقت: داده روی سرور آرک؛ اپ فقط پنجره‌ای سریع‌تر است.', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_android_features', $features);
}

/**
 * مراحل نصب (sideload — خارج از مارکت).
 *
 * @return array<int, array{title: string, desc: string}>
 */
function hesabix2_android_install_steps() {
    $steps = array(
        array(
            'title' => __('دانلود فایل APK', 'hesabix2'),
            'desc'  => __('با دکمهٔ دانلود در همین صفحه، آخرین نسخه را مستقیم از سرور حسابیکس دریافت کنید.', 'hesabix2'),
        ),
        array(
            'title' => __('اجازهٔ نصب از منابع ناشناس', 'hesabix2'),
            'desc'  => __('در تنظیمات اندروید، برای مرورگر یا مدیر فایل خود نصب از «منابع ناشناس» را موقتاً فعال کنید.', 'hesabix2'),
        ),
        array(
            'title' => __('نصب و ورود', 'hesabix2'),
            'desc'  => __('فایل را باز کنید، نصب را تأیید کنید، سپس با همان حساب آرک وارد شوید.', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_android_install_steps', $steps);
}

/**
 * پرسش‌های متداول صفحهٔ اندروید.
 *
 * @return array<int, array{q: string, a: string}>
 */
function hesabix2_android_faq_items() {
    $items = array(
        array(
            'q' => __('چرا در گوگل‌پلی یا کافه‌بازار نیست؟', 'hesabix2'),
            'a' => __('نسخهٔ اندروید فعلاً به‌صورت مستقیم از سایت حسابیکس منتشر می‌شود تا کنترل نسخه، به‌روزرسانی سریع و توزیع بدون محدودیت مارکت‌ها ممکن باشد.', 'hesabix2'),
        ),
        array(
            'q' => __('آیا نصب مستقیم امن است؟', 'hesabix2'),
            'a' => __('فقط از همین صفحه یا لینک رسمی اعلام‌شده در کانال‌های حسابیکس دانلود کنید. فایل از سرور خود ما سرو می‌شود؛ از لینک‌های ناشناس استفاده نکنید.', 'hesabix2'),
        ),
        array(
            'q' => __('با نسخهٔ وب چه تفاوتی دارد؟', 'hesabix2'),
            'a' => __('هستهٔ داده همان آرک است. اپ برای کار سریع در مسیر، اعلان‌ها و تجربهٔ لمسی بهینه‌شده؛ پنل وب برای گزارش‌های سنگین و تنظیمات پیشرفته مناسب‌تر است.', 'hesabix2'),
        ),
        array(
            'q' => __('چگونه به‌روزرسانی می‌شود؟', 'hesabix2'),
            'a' => __('نسخه‌های جدید در همین صفحه منتشر می‌شوند. در اپ نیز در صورت وجود نسخهٔ جدید، اعلان دریافت می‌کنید تا دوباره APK را نصب کنید.', 'hesabix2'),
        ),
        array(
            'q' => __('روی چند دستگاه می‌توانم نصب کنم؟', 'hesabix2'),
            'a' => __('بله؛ با حساب کاربری خود روی دستگاه‌های مجاز تیم‌تان. سطح دسترسی هر کاربر مطابق نقش تعریف‌شده در آرک است.', 'hesabix2'),
        ),
    );
    return apply_filters('hesabix2_android_faq_items', $items);
}

/**
 * ایجاد یک‌بارهٔ برگهٔ اندروید.
 */
function hesabix2_maybe_create_android_page() {
    if (get_option('hesabix2_android_page_created')) {
        return;
    }
    $existing = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => 'page-android.php',
            'number'     => 1,
        )
    );
    if (!empty($existing)) {
        update_option('hesabix2_android_page_created', 1);
        return;
    }
    $by_path = get_page_by_path('android');
    if ($by_path) {
        update_post_meta($by_path->ID, '_wp_page_template', 'page-android.php');
        update_option('hesabix2_android_page_created', 1);
        return;
    }
    $page_id = wp_insert_post(
        array(
            'post_title'   => __('اپلیکیشن اندروید حسابیکس', 'hesabix2'),
            'post_name'    => 'android',
            'post_status'  => 'publish',
            'post_type'    => 'page',
            'post_content' => '',
            'post_excerpt' => __('دانلود مستقیم اپلیکیشن اندروید حسابیکس — مدیریت کسب‌وکار در جیب شما.', 'hesabix2'),
        ),
        true
    );
    if (!is_wp_error($page_id) && $page_id) {
        update_post_meta($page_id, '_wp_page_template', 'page-android.php');
        update_option('hesabix2_android_page_created', 1);
    }
}
add_action('after_setup_theme', 'hesabix2_maybe_create_android_page', 34);
