<?php
/**
 * Template Name: پشتیبانی سازمانی
 * قالب صفحه: پشتیبانی تخصصی حسابیکس
 *
 * @package Hesabix2
 */

get_header();

$wrap = 'max-w-6xl mx-auto px-4 sm:px-6 lg:px-8';
?>

<style>
.enterprise-hero-pattern { background-image: radial-gradient(circle at 20% 50%, rgba(14, 165, 233, 0.08) 0%, transparent 50%), radial-gradient(circle at 80% 20%, rgba(249, 115, 22, 0.06) 0%, transparent 45%); }
.enterprise-card-hover { transition: transform 0.25s ease, box-shadow 0.25s ease; }
.enterprise-card-hover:hover { transform: translateY(-4px); box-shadow: 0 20px 25px -5px rgba(0,0,0,0.08), 0 8px 10px -6px rgba(0,0,0,0.04); }
.enterprise-cta-glow { box-shadow: 0 0 0 1px rgba(14, 165, 233, 0.2), 0 4px 14px rgba(249, 115, 22, 0.15); }
</style>

<!-- Hero با پس‌زمینه و تأکید بصری -->
<section class="relative py-16 sm:py-24 lg:py-28 overflow-hidden enterprise-hero-pattern">
    <div class="<?php echo $wrap; ?> relative z-10">
        <div class="text-center max-w-3xl mx-auto">
            <span class="inline-flex items-center gap-2 bg-brand-500/10 text-brand-600 text-sm font-medium px-4 py-2 rounded-full mb-6 border border-brand-400/30">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z"/></svg>
                پشتیبانی حرفه‌ای برای سازمان‌ها
            </span>
            <h1 class="text-4xl sm:text-5xl lg:text-6xl font-bold text-slate-800 leading-tight mb-5">پشتیبانی تخصصی حسابیکس</h1>
            <p class="text-xl sm:text-2xl text-slate-600 leading-relaxed mb-4">نرم‌افزار حسابداری ابری، متن‌باز و رایگان با پشتیبانی حرفه‌ای برای کسب‌وکارها</p>
            <p class="text-slate-500 mb-10 max-w-xl mx-auto">برای شرکت‌ها و سازمان‌هایی که به راهنمایی تخصصی، توسعه سفارشی و پشتیبانی شبانه‌روزی نیاز دارند.</p>
            <div class="flex flex-col sm:flex-row gap-4 justify-center">
                <a href="<?php echo esc_url(home_url('/contact/')); ?>" class="inline-flex items-center justify-center gap-2 bg-accent-500 hover:bg-accent-400 text-white font-bold px-8 py-4 rounded-2xl transition shadow-lg hover:shadow-xl enterprise-cta-glow">
                    درخواست مشاوره رایگان
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 8l4 4m0 0l-4 4m4-4H3"/></svg>
                </a>
                <a href="#services" class="inline-flex items-center justify-center gap-2 border-2 border-slate-300 text-slate-700 hover:border-brand-500 hover:text-brand-600 font-medium px-8 py-4 rounded-2xl transition">
                    مشاهده خدمات
                </a>
            </div>
            <!-- آمار کوچک برای اعتماد -->
            <div class="mt-14 pt-10 border-t border-slate-200/80 flex flex-wrap justify-center gap-8 sm:gap-12 text-center">
                <div><span class="text-2xl sm:text-3xl font-bold text-brand-500 block">۲۴/۷</span><span class="text-slate-500 text-sm">پشتیبانی</span></div>
                <div><span class="text-2xl sm:text-3xl font-bold text-accent-500 block">۲۴</span><span class="text-slate-500 text-sm">ساعت پاسخگویی</span></div>
                <div><span class="text-2xl sm:text-3xl font-bold text-success-500 block">۱۰۰٪</span><span class="text-slate-500 text-sm">تضمین کیفیت</span></div>
            </div>
        </div>
    </div>
</section>

<!-- حسابیکس - نرم‌افزار متن‌باز (دو ستون + تگ‌ها) -->
<section class="py-16 sm:py-20 bg-white border-y border-slate-100">
    <div class="<?php echo $wrap; ?>">
        <div class="grid lg:grid-cols-5 gap-12 lg:gap-16 items-center">
            <div class="lg:col-span-3">
                <span class="inline-block w-10 h-1 rounded-full bg-brand-500 mb-4"></span>
                <h2 class="text-2xl sm:text-3xl font-bold text-slate-800 mb-4">حسابیکس — نرم‌افزار متن‌باز</h2>
                <p class="text-slate-600 leading-relaxed mb-4">حسابیکس یک نرم‌افزار حسابداری ابری، متن‌باز و کاملاً رایگان است که می‌توانید از آن برای مدیریت مالی کسب‌وکار خود استفاده کنید.</p>
                <p class="text-slate-500 leading-relaxed">با جامعه‌ای فعال از توسعه‌دهندگان، امنیت بالا و کدهای باز، بدون هیچ هزینه‌ای در اختیار شماست؛ و در عین حال با پشتیبانی سازمانی ما می‌توانید آن را کاملاً سفارشی و انعطاف‌پذیر کنید.</p>
            </div>
            <div class="lg:col-span-2">
                <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
                    <div class="rounded-2xl bg-light-50 border border-light-200 p-4 text-center hover:border-brand-400/50 hover:bg-brand-500/5 transition">
                        <span class="text-slate-600 text-sm font-medium">جامعه فعال</span>
                    </div>
                    <div class="rounded-2xl bg-light-50 border border-light-200 p-4 text-center hover:border-brand-400/50 hover:bg-brand-500/5 transition">
                        <span class="text-slate-600 text-sm font-medium">توسعه‌دهندگان</span>
                    </div>
                    <div class="rounded-2xl bg-light-50 border border-light-200 p-4 text-center hover:border-brand-400/50 hover:bg-brand-500/5 transition">
                        <span class="text-slate-600 text-sm font-medium">امنیت بالا</span>
                    </div>
                    <div class="rounded-2xl bg-light-50 border border-light-200 p-4 text-center hover:border-brand-400/50 hover:bg-brand-500/5 transition">
                        <span class="text-slate-600 text-sm font-medium">کدهای باز</span>
                    </div>
                    <div class="rounded-2xl bg-brand-500/10 border border-brand-400/40 p-4 text-center">
                        <span class="text-brand-600 text-sm font-medium">کاملاً رایگان</span>
                    </div>
                    <div class="rounded-2xl bg-brand-500/10 border border-brand-400/40 p-4 text-center">
                        <span class="text-brand-600 text-sm font-medium">بدون هزینه</span>
                    </div>
                    <div class="rounded-2xl bg-accent-500/10 border border-accent-400/40 p-4 text-center col-span-2 sm:col-span-1">
                        <span class="text-accent-600 text-sm font-medium">قابل سفارشی</span>
                    </div>
                    <div class="rounded-2xl bg-accent-500/10 border border-accent-400/40 p-4 text-center">
                        <span class="text-accent-600 text-sm font-medium">انعطاف‌پذیر</span>
                    </div>
                </div>
            </div>
        </div>
    </div>
</section>

<!-- خدمات پشتیبانی تخصصی -->
<section id="services" class="py-16 sm:py-20 bg-light-50 scroll-mt-20">
    <div class="<?php echo $wrap; ?>">
        <div class="text-center max-w-2xl mx-auto mb-14">
            <span class="inline-block w-10 h-1 rounded-full bg-accent-500 mb-4"></span>
            <h2 class="text-2xl sm:text-3xl font-bold text-slate-800 mb-4">پشتیبانی تخصصی برای کسب‌وکارها</h2>
            <p class="text-slate-600 leading-relaxed">اگر شرکت یا کسب‌وکاری دارید و به پشتیبانی حرفه‌ای، قابلیت‌های سفارشی یا خدمات تخصصی برای نرم‌افزار حسابداری حسابیکس نیاز دارید، ما آماده ارائه خدمات زیر هستیم:</p>
        </div>

        <div class="grid md:grid-cols-2 gap-6 lg:gap-8">
            <!-- توسعه قابلیت‌های سفارشی -->
            <div class="enterprise-card-hover rounded-3xl border border-light-200 bg-white p-6 sm:p-8 shadow-sm overflow-hidden flex flex-col">
                <div class="flex items-start gap-4 mb-4">
                    <span class="w-14 h-14 rounded-2xl bg-brand-500/15 flex items-center justify-center text-brand-600 flex-shrink-0">
                        <svg class="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"/></svg>
                    </span>
                    <div>
                        <h3 class="text-xl font-bold text-slate-800 mb-1">توسعه قابلیت‌های سفارشی</h3>
                        <p class="text-slate-500 text-sm">ماژول‌های حسابداری مطابق نیاز کسب‌وکار شما</p>
                    </div>
                </div>
                <p class="text-slate-600 text-sm leading-relaxed mb-5">توسعه ماژول‌های اختصاصی، یکپارچه‌سازی با سیستم‌های موجود و تضمین کیفیت با تست حرفه‌ای.</p>
                <ul class="space-y-2.5 text-slate-600 text-sm">
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-brand-500 flex-shrink-0"></span>تحلیل نیازمندی‌های حسابداری</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-brand-500 flex-shrink-0"></span>طراحی ماژول‌های اختصاصی</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-brand-500 flex-shrink-0"></span>یکپارچه‌سازی با سیستم‌های موجود</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-brand-500 flex-shrink-0"></span>تست و تضمین کیفیت</li>
                </ul>
            </div>

            <!-- پشتیبانی فنی ۲۴/۷ -->
            <div class="enterprise-card-hover rounded-3xl border border-light-200 bg-white p-6 sm:p-8 shadow-sm overflow-hidden flex flex-col">
                <div class="flex items-start gap-4 mb-4">
                    <span class="w-14 h-14 rounded-2xl bg-accent-500/15 flex items-center justify-center text-accent-600 flex-shrink-0">
                        <svg class="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z"/></svg>
                    </span>
                    <div>
                        <h3 class="text-xl font-bold text-slate-800 mb-1">پشتیبانی فنی ۲۴/۷</h3>
                        <p class="text-slate-500 text-sm">پشتیبانی شبانه‌روزی برای حل مشکلات و پاسخ به سوالات</p>
                    </div>
                </div>
                <p class="text-slate-600 text-sm leading-relaxed mb-5">تیم پشتیبانی ما در هر ساعت از شبانه‌روز آماده پاسخگویی، راهنمایی تخصصی و حل مشکلات از راه دور است.</p>
                <ul class="space-y-2.5 text-slate-600 text-sm">
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-accent-500 flex-shrink-0"></span>پاسخ سریع به مشکلات فنی</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-accent-500 flex-shrink-0"></span>راهنمایی تخصصی حسابداری</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-accent-500 flex-shrink-0"></span>حل مشکلات از راه دور</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-accent-500 flex-shrink-0"></span>پشتیبانی تلفنی و آنلاین</li>
                </ul>
            </div>

            <!-- آموزش و راهنمایی -->
            <div class="enterprise-card-hover rounded-3xl border border-light-200 bg-white p-6 sm:p-8 shadow-sm overflow-hidden flex flex-col">
                <div class="flex items-start gap-4 mb-4">
                    <span class="w-14 h-14 rounded-2xl bg-success-500/15 flex items-center justify-center text-success-600 flex-shrink-0">
                        <svg class="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"/></svg>
                    </span>
                    <div>
                        <h3 class="text-xl font-bold text-slate-800 mb-1">آموزش و راهنمایی</h3>
                        <p class="text-slate-500 text-sm">استفاده بهینه از حسابیکس توسط کارکنان</p>
                    </div>
                </div>
                <p class="text-slate-600 text-sm leading-relaxed mb-5">آموزش حضوری و آنلاین، مستندات و ویدیوهای اختصاصی و پشتیبانی آموزشی مداوم برای تیم شما.</p>
                <ul class="space-y-2.5 text-slate-600 text-sm">
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-success-500 flex-shrink-0"></span>آموزش حضوری و آنلاین</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-success-500 flex-shrink-0"></span>مستندات آموزشی اختصاصی</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-success-500 flex-shrink-0"></span>ویدیوهای آموزشی حسابداری</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-success-500 flex-shrink-0"></span>پشتیبانی آموزشی مداوم</li>
                </ul>
            </div>

            <!-- نصب و راه‌اندازی -->
            <div class="enterprise-card-hover rounded-3xl border border-light-200 bg-white p-6 sm:p-8 shadow-sm overflow-hidden flex flex-col">
                <div class="flex items-start gap-4 mb-4">
                    <span class="w-14 h-14 rounded-2xl bg-violet-500/15 flex items-center justify-center text-violet-600 flex-shrink-0">
                        <svg class="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M5 12h14M5 12a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v4a2 2 0 01-2 2M5 12a2 2 0 00-2 2v4a2 2 0 002 2h14a2 2 0 002-2v-4a2 2 0 00-2-2m-2-4h.01M17 16h.01"/></svg>
                    </span>
                    <div>
                        <h3 class="text-xl font-bold text-slate-800 mb-1">نصب و راه‌اندازی</h3>
                        <p class="text-slate-500 text-sm">نصب و پیکربندی در محیط شما</p>
                    </div>
                </div>
                <p class="text-slate-600 text-sm leading-relaxed mb-5">نصب روی سرور اختصاصی، پیکربندی امنیتی و پایگاه داده و تضمین عملکرد بهینه توسط متخصصان ما.</p>
                <ul class="space-y-2.5 text-slate-600 text-sm">
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-violet-500 flex-shrink-0"></span>نصب روی سرور اختصاصی</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-violet-500 flex-shrink-0"></span>پیکربندی امنیتی</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-violet-500 flex-shrink-0"></span>تنظیمات پایگاه داده</li>
                    <li class="flex items-center gap-2"><span class="w-1.5 h-1.5 rounded-full bg-violet-500 flex-shrink-0"></span>تضمین عملکرد بهینه</li>
                </ul>
            </div>
        </div>
    </div>
</section>

<!-- مزایای پشتیبانی تخصصی -->
<section class="py-16 sm:py-20 bg-white border-y border-slate-100">
    <div class="<?php echo $wrap; ?>">
        <div class="text-center max-w-2xl mx-auto mb-14">
            <span class="inline-block w-10 h-1 rounded-full bg-violet-500 mb-4"></span>
            <h2 class="text-2xl sm:text-3xl font-bold text-slate-800 mb-4">مزایای پشتیبانی تخصصی حسابیکس</h2>
            <p class="text-slate-600 leading-relaxed">چرا باید از خدمات پشتیبانی تخصصی ما برای نرم‌افزار حسابداری حسابیکس استفاده کنید؟</p>
        </div>
        <div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
            <div class="enterprise-card-hover rounded-2xl border border-light-200 bg-light-50/80 p-6 shadow-sm flex gap-4">
                <span class="w-12 h-12 rounded-xl bg-brand-500/15 flex items-center justify-center text-brand-600 font-bold flex-shrink-0">۱</span>
                <div>
                    <h3 class="text-lg font-bold text-slate-800 mb-2">پاسخ سریع</h3>
                    <p class="text-slate-500 text-sm leading-relaxed">دریافت پاسخ تخصصی در کمترین زمان ممکن و کاهش توقف کار شما.</p>
                </div>
            </div>
            <div class="enterprise-card-hover rounded-2xl border border-light-200 bg-light-50/80 p-6 shadow-sm flex gap-4">
                <span class="w-12 h-12 rounded-xl bg-accent-500/15 flex items-center justify-center text-accent-500 font-bold flex-shrink-0">۲</span>
                <div>
                    <h3 class="text-lg font-bold text-slate-800 mb-2">حل مشکلات</h3>
                    <p class="text-slate-500 text-sm leading-relaxed">حل مشکلات پیچیده حسابداری و فنی در کمترین زمان با تیم متخصص.</p>
                </div>
            </div>
            <div class="enterprise-card-hover rounded-2xl border border-light-200 bg-light-50/80 p-6 shadow-sm flex gap-4">
                <span class="w-12 h-12 rounded-xl bg-success-500/15 flex items-center justify-center text-success-500 font-bold flex-shrink-0">۳</span>
                <div>
                    <h3 class="text-lg font-bold text-slate-800 mb-2">توسعه سفارشی</h3>
                    <p class="text-slate-500 text-sm leading-relaxed">توسعه قابلیت‌های اختصاصی متناسب با فرآیندهای کسب‌وکار شما.</p>
                </div>
            </div>
            <div class="enterprise-card-hover rounded-2xl border border-light-200 bg-light-50/80 p-6 shadow-sm flex gap-4">
                <span class="w-12 h-12 rounded-xl bg-violet-500/15 flex items-center justify-center text-violet-500 font-bold flex-shrink-0">۴</span>
                <div>
                    <h3 class="text-lg font-bold text-slate-800 mb-2">آموزش کارکنان</h3>
                    <p class="text-slate-500 text-sm leading-relaxed">آموزش کامل کارکنان برای استفاده بهینه و بدون خطا از حسابیکس.</p>
                </div>
            </div>
            <div class="enterprise-card-hover rounded-2xl border border-light-200 bg-light-50/80 p-6 shadow-sm flex gap-4">
                <span class="w-12 h-12 rounded-xl bg-brand-500/15 flex items-center justify-center text-brand-600 font-bold flex-shrink-0">۵</span>
                <div>
                    <h3 class="text-lg font-bold text-slate-800 mb-2">پشتیبانی از راه دور</h3>
                    <p class="text-slate-500 text-sm leading-relaxed">حل اکثر مشکلات بدون نیاز به حضور فیزیکی و صرفه‌جویی در زمان و هزینه.</p>
                </div>
            </div>
            <div class="enterprise-card-hover rounded-2xl border border-light-200 bg-light-50/80 p-6 shadow-sm flex gap-4">
                <span class="w-12 h-12 rounded-xl bg-accent-500/15 flex items-center justify-center text-accent-500 font-bold flex-shrink-0">۶</span>
                <div>
                    <h3 class="text-lg font-bold text-slate-800 mb-2">به‌روزرسانی مداوم</h3>
                    <p class="text-slate-500 text-sm leading-relaxed">به‌روزرسانی و نگهداری منظم نرم‌افزار برای امنیت و عملکرد بهتر.</p>
                </div>
            </div>
        </div>
    </div>
</section>

<!-- CTA - آماده شروع هستید؟ -->
<section class="py-16 sm:py-20 bg-light-50">
    <div class="<?php echo $wrap; ?>">
        <div class="rounded-3xl bg-gradient-to-br from-brand-500/12 via-white to-accent-500/12 border-2 border-brand-400/30 p-8 sm:p-12 text-center enterprise-cta-glow">
            <h2 class="text-2xl sm:text-3xl font-bold text-slate-800 mb-4">آماده شروع هستید؟</h2>
            <p class="text-slate-600 mb-8 max-w-xl mx-auto leading-relaxed">برای دریافت خدمات تخصصی و <strong>مشاوره رایگان</strong> درباره نرم‌افزار حسابداری حسابیکس، همین حالا با ما تماس بگیرید.</p>
            <div class="flex flex-wrap justify-center gap-6 sm:gap-8 mb-10">
                <div class="flex items-center gap-3 text-slate-700 bg-white/80 rounded-xl px-5 py-3 shadow-sm">
                    <span class="w-10 h-10 rounded-xl bg-brand-500/20 flex items-center justify-center text-brand-600 font-bold">✓</span>
                    <span class="text-sm font-medium">پاسخ سریع — حداکثر ۲۴ ساعت</span>
                </div>
                <div class="flex items-center gap-3 text-slate-700 bg-white/80 rounded-xl px-5 py-3 shadow-sm">
                    <span class="w-10 h-10 rounded-xl bg-accent-500/20 flex items-center justify-center text-accent-600 font-bold">✓</span>
                    <span class="text-sm font-medium">پشتیبانی ۲۴/۷ — همیشه در دسترس</span>
                </div>
                <div class="flex items-center gap-3 text-slate-700 bg-white/80 rounded-xl px-5 py-3 shadow-sm">
                    <span class="w-10 h-10 rounded-xl bg-success-500/20 flex items-center justify-center text-success-600 font-bold">✓</span>
                    <span class="text-sm font-medium">تضمین کیفیت — خدمات تضمین شده</span>
                </div>
            </div>
            <a href="<?php echo esc_url(home_url('/contact/')); ?>" class="inline-flex items-center justify-center gap-2 bg-accent-500 hover:bg-accent-400 text-white font-bold px-10 py-4 rounded-2xl transition shadow-lg hover:shadow-xl">
                ارسال درخواست پشتیبانی
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 8l4 4m0 0l-4 4m4-4H3"/></svg>
            </a>
        </div>
    </div>
</section>

<!-- سوالات متداول -->
<section class="py-16 sm:py-20 bg-white border-y border-slate-100">
    <div class="<?php echo $wrap; ?>">
        <span class="inline-block w-10 h-1 rounded-full bg-success-500 mb-4"></span>
        <h2 class="text-2xl sm:text-3xl font-bold text-slate-800 mb-2">سوالات متداول</h2>
        <p class="text-slate-500 mb-10 max-w-xl">پاسخ به پرسش‌های رایج درباره پشتیبانی سازمانی حسابیکس.</p>
        <div class="grid md:grid-cols-2 gap-6">
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">چه زمانی به پشتیبانی سازمانی نیاز داریم؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">اگر چند کاربر همزمان دارید، به ماژول‌های اختصاصی یا یکپارچه‌سازی با نرم‌افزارهای دیگر نیاز دارید، یا می‌خواهید نصب روی سرور خودتان داشته باشید، پشتیبانی سازمانی گزینه مناسبی است.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">هزینه پشتیبانی سازمانی چطور محاسبه می‌شود؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">بسته به نوع خدمات (پشتیبانی فنی، توسعه سفارشی، آموزش، نصب) و حجم درخواست‌ها متفاوت است. با ارسال درخواست، مشاوره رایگان و پیشنهاد قیمت دریافت می‌کنید.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">ساعات پشتیبانی فنی چه زمانی است؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">پشتیبانی فنی به‌صورت ۲۴/۷ (شبانه‌روزی) ارائه می‌شود. در هر ساعت از شبانه‌روز می‌توانید از طریق تلفن، تیکت یا ارتباط آنلاین با تیم پشتیبانی در تماس باشید.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">توسعه ماژول سفارشی چقدر طول می‌کشد؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">مدت زمان بسته به پیچیدگی ماژول و نیازمندی‌های شما دارد. پس از تحلیل نیازمندی‌ها، یک زمان‌بندی و پیشنهاد قیمت شفاف به شما ارائه می‌دهیم.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">آموزش به چه شکلی انجام می‌شود؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">آموزش به‌صورت حضوری یا آنلاین (وبینار) انجام می‌شود. علاوه بر آن، مستندات اختصاصی و در صورت نیاز ویدیوهای آموزشی برای تیم شما تهیه می‌شود.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">می‌توانیم حسابیکس را روی سرور خودمان نصب کنیم؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">بله. تیم ما نصب، پیکربندی امنیتی و راه‌اندازی حسابیکس روی سرور اختصاصی یا زیرساخت ابری شما را انجام می‌دهد و عملکرد بهینه را تضمین می‌کند.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">آیا قرارداد پشتیبانی بلندمدت دارید؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">بله. می‌توانید قرارداد پشتیبانی ماهانه، فصلی یا سالانه منعقد کنید. قراردادهای بلندمدت معمولاً با تخفیف و شرایط بهتری همراه هستند.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">یکپارچه‌سازی با چه سیستم‌هایی امکان‌پذیر است؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">امکان یکپارچه‌سازی با ERP، فروشگاه آنلاین (مثل ووکامرس)، سامانه مودیان، نرم‌افزارهای انبارداری و سایر سیستم‌ها با API و توسعه سفارشی فراهم است.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">چطور درخواست پشتیبانی ثبت کنم؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">از طریق صفحه تماس با ما، فرم درخواست پشتیبانی را پر کنید یا با شماره تماس ما ارتباط بگیرید. در حداقل ۲۴ ساعت با شما تماس گرفته می‌شود.</p>
            </div>
            <div class="rounded-2xl border border-light-200 bg-light-50/50 p-6 enterprise-card-hover">
                <h3 class="text-lg font-bold text-slate-800 mb-2">آیا گارانتی یا ضمانت برای خدمات دارید؟</h3>
                <p class="text-slate-600 text-sm leading-relaxed">بله. کیفیت خدمات و رضایت شما برای ما مهم است. در قرارداد پشتیبانی، مواردی مانند زمان پاسخگویی و حل مشکل مطابق SLA تعریف و تضمین می‌شود.</p>
            </div>
        </div>
    </div>
</section>

<?php get_footer(); ?>
