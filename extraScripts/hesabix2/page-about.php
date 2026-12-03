<?php
/**
 * Template Name: داستان حسابیکس
 *
 * @package Hesabix2
 */

get_header();

$wrap    = 'max-w-6xl mx-auto px-4 sm:px-6 lg:px-8';
$arc     = function_exists('hesabix2_fp_arc_url') ? hesabix2_fp_arc_url() : 'https://arc.hesabix.ir';
$compare = function_exists('hesabix2_versions_compare_url') ? hesabix2_versions_compare_url() : home_url('/arc-shadoman/');
$platform = function_exists('hesabix2_module_page_url') ? hesabix2_module_page_url('platform') : home_url('/platform/');
?>

<main id="main-content" class="hx-module hx-about">
    <section class="hx-module-hero bg-gradient-to-l from-brand-600 to-brand-500 text-white py-14 sm:py-16">
        <div class="<?php echo esc_attr($wrap); ?>">
            <?php if (function_exists('hesabix2_seo_render_breadcrumb')) : ?>
                <div class="mb-4"><?php hesabix2_seo_render_breadcrumb('hesabix2-breadcrumb hesabix2-breadcrumb--on-dark'); ?></div>
            <?php endif; ?>
            <span class="inline-flex items-center gap-2 bg-white/15 text-white text-sm font-medium px-3 py-1.5 rounded-full mb-4 border border-white/25"><?php esc_html_e('درباره ما', 'hesabix2'); ?></span>
            <h1 class="text-2xl sm:text-3xl lg:text-4xl font-bold mb-4 leading-tight"><?php esc_html_e('داستان حسابیکس', 'hesabix2'); ?></h1>
            <p class="text-white/90 text-base sm:text-lg max-w-3xl leading-relaxed mb-0"><?php esc_html_e('نرم‌افزار حسابداری و پلتفرم مدیریت کسب‌وکار، متن‌باز و ایرانی — با جامعه‌ای از کاربران و توسعه‌دهندگان.', 'hesabix2'); ?></p>
        </div>
    </section>

    <section class="py-12 sm:py-14 bg-white border-b border-slate-100">
        <div class="<?php echo esc_attr($wrap); ?>">
            <div class="grid lg:grid-cols-2 gap-10 items-start">
                <div>
                    <h2 class="text-xl sm:text-2xl font-bold text-slate-800 mb-4"><?php esc_html_e('ماموریت ما', 'hesabix2'); ?></h2>
                    <p class="text-slate-600 leading-relaxed mb-4"><?php esc_html_e('حسابیکس با هدف دسترسی‌پذیر کردن ابزارهای حرفه‌ای مالی و عملیاتی برای کسب‌وکارهای ایرانی شکل گرفت. باور داریم هر شرکتی — از فروشگاه کوچک تا توزیع‌کننده — حق دارد بدون هزینهٔ سنگین نرم‌افزار، روی داده‌های خود کنترل داشته باشد.', 'hesabix2'); ?></p>
                    <p class="text-slate-600 leading-relaxed mb-0"><?php esc_html_e('نسخهٔ فعلی پلتفرم «آرک» است: فراتر از حسابداری، شامل فروش، CRM، انبار، چت، ورک‌فلو و هوش مصنوعی. نسخهٔ قدیمی «شادمان» مسیر جداگانه‌ای برای کاربران legacy دارد.', 'hesabix2'); ?></p>
                </div>
                <div class="rounded-2xl border border-light-200 bg-light-50 p-6 sm:p-8">
                    <h3 class="text-lg font-bold text-slate-800 mb-4"><?php esc_html_e('ارزش‌های ما', 'hesabix2'); ?></h3>
                    <ul class="space-y-3 text-slate-600 text-sm">
                        <li class="flex gap-2"><span class="text-brand-500 font-bold">۱.</span><?php esc_html_e('شفافیت و متن‌باز بودن کد', 'hesabix2'); ?></li>
                        <li class="flex gap-2"><span class="text-brand-500 font-bold">۲.</span><?php esc_html_e('دسترسی رایگان به داده‌های کاربر', 'hesabix2'); ?></li>
                        <li class="flex gap-2"><span class="text-brand-500 font-bold">۳.</span><?php esc_html_e('پشتیبانی جامعه و همراهی سازمانی', 'hesabix2'); ?></li>
                        <li class="flex gap-2"><span class="text-brand-500 font-bold">۴.</span><?php esc_html_e('نوآوری در اتوماسیون و AI', 'hesabix2'); ?></li>
                    </ul>
                </div>
            </div>
        </div>
    </section>

    <section class="py-12 sm:py-14 bg-light-50 border-b border-slate-100">
        <div class="<?php echo esc_attr($wrap); ?>">
            <h2 class="text-xl sm:text-2xl font-bold text-slate-800 mb-6"><?php esc_html_e('مسیر محصول', 'hesabix2'); ?></h2>
            <div class="grid md:grid-cols-3 gap-6">
                <div class="rounded-2xl border border-light-200 bg-white p-6">
                    <p class="text-xs font-bold text-slate-400 mb-2"><?php esc_html_e('گذشته', 'hesabix2'); ?></p>
                    <h3 class="font-bold text-slate-800 mb-2"><?php esc_html_e('شادمان', 'hesabix2'); ?></h3>
                    <p class="text-slate-500 text-sm mb-4"><?php esc_html_e('نسخهٔ قدیمی با تمرکز بر حسابداری؛ پشتیبانی امنیتی تا پایان دوره اعلام‌شده.', 'hesabix2'); ?></p>
                    <a href="<?php echo esc_url($compare); ?>" class="text-brand-600 text-sm font-semibold hover:underline"><?php esc_html_e('مقایسه با آرک', 'hesabix2'); ?> ←</a>
                </div>
                <div class="rounded-2xl border-2 border-brand-400/50 bg-white p-6 shadow-sm">
                    <p class="text-xs font-bold text-brand-600 mb-2"><?php esc_html_e('حال', 'hesabix2'); ?></p>
                    <h3 class="font-bold text-slate-800 mb-2"><?php esc_html_e('آرک', 'hesabix2'); ?></h3>
                    <p class="text-slate-500 text-sm mb-4"><?php esc_html_e('پلتفرم کامل مدیریت کسب‌وکار؛ رایگان برای استفادهٔ اصلی.', 'hesabix2'); ?></p>
                    <a href="<?php echo esc_url($platform); ?>" class="text-brand-600 text-sm font-semibold hover:underline"><?php esc_html_e('امکانات پلتفرم', 'hesabix2'); ?> ←</a>
                </div>
                <div class="rounded-2xl border border-light-200 bg-white p-6">
                    <p class="text-xs font-bold text-slate-400 mb-2"><?php esc_html_e('جامعه', 'hesabix2'); ?></p>
                    <h3 class="font-bold text-slate-800 mb-2"><?php esc_html_e('متن‌باز', 'hesabix2'); ?></h3>
                    <p class="text-slate-500 text-sm mb-4"><?php esc_html_e('مخازن کد، انجمن و مشارکت توسعه‌دهندگان.', 'hesabix2'); ?></p>
                    <a href="https://source.hesabix.ir" target="_blank" rel="noopener noreferrer" class="text-brand-600 text-sm font-semibold hover:underline"><?php esc_html_e('مخازن کد', 'hesabix2'); ?> ←</a>
                </div>
            </div>
        </div>
    </section>

    <section class="py-12 sm:py-14 bg-white border-b border-slate-100">
        <div class="<?php echo esc_attr($wrap); ?>">
            <h2 class="text-xl sm:text-2xl font-bold text-slate-800 mb-4"><?php esc_html_e('چرا به حسابیکس اعتماد می‌کنند؟', 'hesabix2'); ?></h2>
            <p class="text-slate-600 leading-relaxed max-w-3xl mb-8"><?php esc_html_e('ده‌ها هزار کسب‌وکار و کاربر از حسابیکس برای مدیریت روزمره استفاده می‌کنند. شفافیت قیمت (رایگان بودن هسته)، پشتیبانی فارسی و یکپارچگی ماژول‌ها از دلایل اصلی انتخاب است.', 'hesabix2'); ?></p>
            <div class="flex flex-wrap gap-3">
                <a href="<?php echo esc_url(function_exists('hesabix2_community_url') ? hesabix2_community_url() : home_url('/forums/')); ?>" class="inline-flex px-4 py-2 rounded-xl border border-slate-200 text-slate-700 text-sm font-medium hover:border-brand-400 no-underline"><?php esc_html_e('انجمن', 'hesabix2'); ?></a>
                <a href="<?php echo esc_url(function_exists('hesabix2_sponsors_page_url') ? hesabix2_sponsors_page_url() : home_url('/sponsors/')); ?>" class="inline-flex px-4 py-2 rounded-xl border border-slate-200 text-slate-700 text-sm font-medium hover:border-brand-400 no-underline"><?php esc_html_e('حامیان', 'hesabix2'); ?></a>
                <a href="<?php echo esc_url(function_exists('hesabix2_enterprise_support_url') ? hesabix2_enterprise_support_url() : home_url('/professional-support/')); ?>" class="inline-flex px-4 py-2 rounded-xl border border-slate-200 text-slate-700 text-sm font-medium hover:border-brand-400 no-underline"><?php esc_html_e('پشتیبانی سازمانی', 'hesabix2'); ?></a>
            </div>
        </div>
    </section>

    <section class="hx-module-cta py-14 sm:py-16 bg-slate-800 text-white">
        <div class="<?php echo esc_attr($wrap); ?> text-center lg:text-right">
            <h2 class="text-xl sm:text-2xl font-bold mb-3"><?php esc_html_e('به جمع کاربران آرک بپیوندید', 'hesabix2'); ?></h2>
            <p class="text-white/80 text-sm sm:text-base max-w-2xl lg:mr-0 mx-auto mb-6"><?php esc_html_e('ثبت‌نام رایگان؛ بدون کارت بانکی.', 'hesabix2'); ?></p>
            <div class="flex flex-col sm:flex-row gap-3 justify-center lg:justify-start">
                <a href="<?php echo esc_url($arc); ?>" target="_blank" rel="noopener noreferrer" class="inline-flex items-center justify-center gap-2 bg-accent-500 hover:bg-accent-400 text-white font-bold px-6 py-3 rounded-xl transition no-underline"<?php echo function_exists('hesabix2_entry_link_attrs') ? hesabix2_entry_link_attrs('arc', $arc) : ''; ?>><?php esc_html_e('شروع رایگان', 'hesabix2'); ?></a>
                <a href="<?php echo esc_url(function_exists('hesabix2_contact_page_url') ? hesabix2_contact_page_url() : home_url('/contact/')); ?>" class="inline-flex items-center justify-center gap-2 border border-white/40 text-white font-medium px-6 py-3 rounded-xl hover:bg-white/10 transition no-underline"><?php esc_html_e('تماس با ما', 'hesabix2'); ?></a>
            </div>
        </div>
    </section>
</main>

<?php
get_footer();
