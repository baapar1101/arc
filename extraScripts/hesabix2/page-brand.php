<?php
/**
 * Template Name: دستورالعمل برند
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

get_header();

$wrap        = 'hx-brand-wrap';
$company     = function_exists('hesabix2_brand_company_name') ? hesabix2_brand_company_name() : __('شرکت توسعه فناوری سرکش', 'hesabix2');
$colors      = function_exists('hesabix2_brand_colors') ? hesabix2_brand_colors() : array();
$weights     = function_exists('hesabix2_brand_type_weights') ? hesabix2_brand_type_weights() : array();
$downloads   = function_exists('hesabix2_brand_downloads') ? hesabix2_brand_downloads() : array();
$asset       = function_exists('hesabix2_brand_asset_url') ? 'hesabix2_brand_asset_url' : null;
$mark        = $asset ? call_user_func($asset, 'hesabix-mark.svg') : '';
$mark_png    = $asset ? call_user_func($asset, 'hesabix-mark.png') : '';
$mark_white  = $asset ? call_user_func($asset, 'hesabix-mark-white.svg') : '';
$mark_navy   = $asset ? call_user_func($asset, 'hesabix-mark-navy.svg') : '';
$mark_inv    = $asset ? call_user_func($asset, 'hesabix-mark-inverse.svg') : '';
$contact_url = function_exists('hesabix2_contact_page_url') ? hesabix2_contact_page_url() : home_url('/contact/');
$about_url   = function_exists('hesabix2_about_page_url') ? hesabix2_about_page_url() : home_url('/about/');

$toc = array(
    array('id' => 'overview', 'label' => __('نگاه کلی', 'hesabix2')),
    array('id' => 'logo', 'label' => __('نشان', 'hesabix2')),
    array('id' => 'wordmark', 'label' => __('نام‌نگاره', 'hesabix2')),
    array('id' => 'color', 'label' => __('رنگ', 'hesabix2')),
    array('id' => 'type', 'label' => __('حروف‌نگاری', 'hesabix2')),
    array('id' => 'language', 'label' => __('زبان و نام‌ها', 'hesabix2')),
    array('id' => 'partnership', 'label' => __('همکاری برند', 'hesabix2')),
    array('id' => 'donts', 'label' => __('نبایدها', 'hesabix2')),
    array('id' => 'terms', 'label' => __('شرایط استفاده', 'hesabix2')),
    array('id' => 'assets', 'label' => __('دانلود دارایی‌ها', 'hesabix2')),
);
?>

<main id="main-content" class="hx-brand">

<section class="hx-brand-hero" aria-labelledby="hx-brand-hero-title" data-brand-hero>
    <canvas class="hx-brand-hero__canvas" data-brand-canvas aria-hidden="true"></canvas>
    <div class="hx-brand-hero__aurora" aria-hidden="true"></div>
    <div class="hx-brand-hero__veil" aria-hidden="true"></div>
    <div class="<?php echo esc_attr($wrap); ?> hx-brand-hero__inner">
        <?php if (function_exists('hesabix2_seo_render_breadcrumb')) : ?>
            <div class="hx-brand-hero__crumb"><?php hesabix2_seo_render_breadcrumb('hesabix2-breadcrumb hesabix2-breadcrumb--on-dark'); ?></div>
        <?php endif; ?>

        <div class="hx-brand-hero__grid">
            <div class="hx-brand-hero__copy">
                <p class="hx-brand-hero__kicker"><?php echo esc_html($company); ?></p>
                <h1 id="hx-brand-hero-title" class="hx-brand-hero__title">
                    <span class="hx-brand-hero__title-3d"><?php esc_html_e('برند', 'hesabix2'); ?></span>
                </h1>
                <p class="hx-brand-hero__lead">
                    <?php esc_html_e('نام «حسابیکس»، نشان دایره‌ای، نام‌نگاره و سایر علائم تجاری، متعلق به شرکت توسعه فناوری سرکش است. حسابیکس محصول این شرکت است. این صفحه برای شرکا، نمایندگان، مشتریان، توسعه‌دهندگان، مشاوران، ناشران و هر شخص ثالثی نوشته شده تا بداند این علائم را چگونه در دارایی‌های خودش نمایش دهد.', 'hesabix2'); ?>
                </p>
                <div class="hx-brand-hero__actions">
                    <a href="#assets" class="hx-brand-btn" data-brand-magnet><?php esc_html_e('دانلود دارایی‌ها', 'hesabix2'); ?></a>
                    <a href="#terms" class="hx-brand-btn hx-brand-btn--ghost" data-brand-magnet><?php esc_html_e('شرایط استفاده', 'hesabix2'); ?></a>
                </div>
            </div>

            <div class="hx-brand-hero__stage">
                <div class="hx-brand-stage" data-brand-tilt role="img" aria-label="<?php esc_attr_e('نشان سه‌بعدی حسابیکس؛ با نشانگر بکشید تا بچرخد', 'hesabix2'); ?>">
                    <div class="hx-brand-stage__halo"></div>
                    <div class="hx-brand-stage__ring hx-brand-stage__ring--a"></div>
                    <div class="hx-brand-stage__ring hx-brand-stage__ring--b"></div>
                    <div class="hx-brand-stage__ring hx-brand-stage__ring--c"></div>
                    <div class="hx-brand-coin" data-brand-coin>
                        <?php for ($i = 0; $i < 16; $i++) : ?>
                        <div class="hx-brand-coin__slice<?php echo 0 === $i ? ' hx-brand-coin__slice--face' : ''; ?>" style="--i: <?php echo (int) $i; ?>">
                            <?php if (0 === $i) : ?>
                                <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="280" height="280">
                            <?php endif; ?>
                        </div>
                        <?php endfor; ?>
                    </div>
                    <div class="hx-brand-stage__flare"></div>
                    <div class="hx-brand-stage__floor"></div>
                </div>
                <p class="hx-brand-stage__hint"><?php esc_html_e('با نشانگر روی نشان بکشید تا بچرخد', 'hesabix2'); ?></p>
            </div>
        </div>
    </div>
</section>

<div class="hx-brand-shell">
    <div class="<?php echo esc_attr($wrap); ?> hx-brand-layout">
        <nav class="hx-brand-toc" aria-label="<?php esc_attr_e('بخش‌های دستورالعمل برند', 'hesabix2'); ?>">
            <p class="hx-brand-toc__title"><?php esc_html_e('محتوا', 'hesabix2'); ?></p>
            <ol class="hx-brand-toc__list">
                <?php foreach ($toc as $item) : ?>
                <li><a href="#<?php echo esc_attr($item['id']); ?>"><?php echo esc_html($item['label']); ?></a></li>
                <?php endforeach; ?>
            </ol>
        </nav>

        <div class="hx-brand-body">

            <section id="overview" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-overview-title">
                <h2 id="hx-brand-overview-title"><?php esc_html_e('نگاه کلی', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('هویت حسابیکس باید دقیق، آرام و قابل‌تشخیص بماند. نشان را تغییر ندهید، نسبت‌ها را حفظ کنید و از فایل‌های رسمی همین صفحه استفاده کنید. دانلود دارایی‌ها به‌معنای پذیرش شرایط استفاده در پایین همین صفحه است.', 'hesabix2'); ?></p>
                <div class="hx-brand-facts">
                    <article class="hx-brand-fact" data-brand-tilt-card>
                        <h3><?php esc_html_e('شرکت', 'hesabix2'); ?></h3>
                        <p><?php echo esc_html($company); ?></p>
                    </article>
                    <article class="hx-brand-fact" data-brand-tilt-card>
                        <h3><?php esc_html_e('محصول', 'hesabix2'); ?></h3>
                        <p><?php esc_html_e('حسابیکس — پلتفرم مدیریت کسب‌وکار', 'hesabix2'); ?></p>
                    </article>
                    <article class="hx-brand-fact" data-brand-tilt-card>
                        <h3><?php esc_html_e('نسخهٔ فعلی', 'hesabix2'); ?></h3>
                        <p><?php esc_html_e('حسابیکس آرک', 'hesabix2'); ?></p>
                    </article>
                    <article class="hx-brand-fact" data-brand-tilt-card>
                        <h3><?php esc_html_e('کد و برند', 'hesabix2'); ?></h3>
                        <p><?php esc_html_e('نرم‌افزار متن‌باز است؛ نام و نشان تجاری نیست.', 'hesabix2'); ?></p>
                    </article>
                </div>
            </section>

            <section id="logo" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-logo-title">
                <h2 id="hx-brand-logo-title"><?php esc_html_e('نشان', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('نشان حسابیکس یک دایرهٔ کامل به رنگ سرکش‌نیوی است؛ داخل آن حرف «ح» — نخستین حرف حسابیکس — با وزن یکنواخت و انحنای نرم نشسته است. دایره ثبات می‌دهد؛ حرف، ریشهٔ فارسی برند را حفظ می‌کند. نسبت دایره و نماد ثابت است و نباید جدا یا دوباره چیده شود.', 'hesabix2'); ?></p>

                <div class="hx-brand-specimens">
                    <figure class="hx-brand-specimen hx-brand-specimen--navy" data-brand-tilt-card>
                        <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="<?php esc_attr_e('نشان رنگی حسابیکس روی نیوی', 'hesabix2'); ?>" width="160" height="160">
                        <figcaption><?php esc_html_e('اصلی — رنگی', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-specimen hx-brand-specimen--light" data-brand-tilt-card>
                        <img src="<?php echo esc_url($mark_navy); ?>" alt="<?php esc_attr_e('نماد نیوی حسابیکس روی زمینه روشن', 'hesabix2'); ?>" width="160" height="160">
                        <figcaption><?php esc_html_e('تک‌رنگ روی روشن', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-specimen hx-brand-specimen--dark" data-brand-tilt-card>
                        <img src="<?php echo esc_url($mark_white); ?>" alt="<?php esc_attr_e('نماد سفید حسابیکس روی زمینه تیره', 'hesabix2'); ?>" width="160" height="160">
                        <figcaption><?php esc_html_e('تک‌رنگ روی تیره', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-specimen hx-brand-specimen--paper" data-brand-tilt-card>
                        <img src="<?php echo esc_url($mark_inv); ?>" alt="<?php esc_attr_e('نشان معکوس حسابیکس', 'hesabix2'); ?>" width="160" height="160">
                        <figcaption><?php esc_html_e('معکوس', 'hesabix2'); ?></figcaption>
                    </figure>
                </div>

                <h3><?php esc_html_e('فضای خالی', 'hesabix2'); ?></h3>
                <p><?php esc_html_e('دور نشان حداقل به‌اندازهٔ یک‌چهارم قطر دایره فضای خالی بگذارید. هیچ متن، آیکن یا لبهٔ برش نباید وارد این حریم شود. نشان آزادانه کوچک و بزرگ می‌شود، اما تناسب داخلی‌اش قفل است.', 'hesabix2'); ?></p>
                <div class="hx-brand-clearspace" aria-hidden="true">
                    <div class="hx-brand-clearspace__pad">
                        <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="120" height="120">
                    </div>
                    <p class="hx-brand-clearspace__note"><?php esc_html_e('حداقل حریم = ¼ قطر', 'hesabix2'); ?></p>
                </div>

                <ul class="hx-brand-rules">
                    <li><?php esc_html_e('حداقل اندازه در نمایشگر: ۲۴ پیکسل.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('حداقل اندازه در چاپ: ۸ میلی‌متر قطر.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('فقط از فایل SVG یا PNG رسمی استفاده کنید؛ نشان را از نو نسازید.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('نسخهٔ رنگی پیش‌فرض است. تک‌رنگ فقط وقتی زمینه شلوغ است یا چاپ تک‌رنگ دارید.', 'hesabix2'); ?></li>
                </ul>
            </section>

            <section id="wordmark" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-word-title">
                <h2 id="hx-brand-word-title"><?php esc_html_e('نام‌نگاره', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('نام‌نگاره ساده‌ترین فشردهٔ فلسفهٔ بصری ماست: واژهٔ «حسابیکس» با قلم یکان‌بخ، وزن Bold، بدون فاصلهٔ تزئینی و بدون کشیدگی حروف. می‌تواند در کنار نشان بیاید یا به‌تنهایی — وقتی شناخت برند کافی است.', 'hesabix2'); ?></p>

                <div class="hx-brand-wordmarks">
                    <div class="hx-brand-wordmark hx-brand-wordmark--light" data-brand-tilt-card>
                        <span class="hx-brand-lockup">
                            <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="48" height="48">
                            <span><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
                        </span>
                        <p><?php esc_html_e('قفل نشان + نام — چیدمان پیش‌فرض', 'hesabix2'); ?></p>
                    </div>
                    <div class="hx-brand-wordmark hx-brand-wordmark--dark" data-brand-tilt-card>
                        <span class="hx-brand-wordmark__solo"><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
                        <p><?php esc_html_e('نام‌نگارهٔ تنها', 'hesabix2'); ?></p>
                    </div>
                    <div class="hx-brand-wordmark hx-brand-wordmark--light" data-brand-tilt-card>
                        <span class="hx-brand-wordmark__latin" dir="ltr">Hesabix</span>
                        <p><?php esc_html_e('نام لاتین — فقط H بزرگ', 'hesabix2'); ?></p>
                    </div>
                </div>
                <p class="hx-brand-note"><?php esc_html_e('فاصلهٔ نشان تا نام باید برابر حریم خالی نشان باشد. اندازهٔ نام را طوری بگیرید که ارتفاع حروف تقریباً با قطر نشان هم‌تراز نباشد؛ نام کمی کوتاه‌تر از قطر می‌ماند تا سلسله‌مراتب حفظ شود.', 'hesabix2'); ?></p>
            </section>

            <section id="color" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-color-title">
                <h2 id="hx-brand-color-title"><?php esc_html_e('رنگ', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('نشان روی سرکش‌نیوی زندگی می‌کند. رابط محصول حسابیکس آرک با آسمان و نارنجی تاکید کار می‌کند. این دو لایه را قاطی نکنید: نیوی برای هویت، آسمان برای محصول.', 'hesabix2'); ?></p>
                <div class="hx-brand-swatches">
                    <?php foreach ($colors as $color) : ?>
                    <button type="button" class="hx-brand-swatch hx-brand-swatch--<?php echo esc_attr($color['class']); ?>" data-copy="<?php echo esc_attr($color['hex']); ?>" data-brand-tilt-card aria-label="<?php echo esc_attr(sprintf(__('کپی %s', 'hesabix2'), $color['hex'])); ?>">
                        <span class="hx-brand-swatch__orb" style="--c: <?php echo esc_attr($color['hex']); ?>">
                            <span class="hx-brand-swatch__chip" style="background: <?php echo esc_attr($color['hex']); ?>"></span>
                        </span>
                        <span class="hx-brand-swatch__meta">
                            <strong><?php echo esc_html($color['name']); ?></strong>
                            <em><?php echo esc_html($color['role']); ?></em>
                            <code dir="ltr"><?php echo esc_html($color['hex']); ?></code>
                            <small><?php echo esc_html($color['usage']); ?></small>
                        </span>
                    </button>
                    <?php endforeach; ?>
                </div>
            </section>

            <section id="type" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-type-title">
                <h2 id="hx-brand-type-title"><?php esc_html_e('حروف‌نگاری', 'hesabix2'); ?></h2>
                <p><?php
                    echo esc_html__('قلم برند «یکان‌بخ با ارقام فارسی» است؛ هندسه را با خوانایی فارسی و اعداد حسابداری جمع می‌کند. در وب و محصول از همین خانواده استفاده کنید. لاتین کمکی: همان یکان‌بخ، یا در اسناد فنی Inter / system-ui.', 'hesabix2');
                ?></p>
                <div class="hx-brand-type-hero" aria-hidden="true">
                    <span class="hx-brand-type-hero__depth"><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
                    <span class="hx-brand-type-hero__face"><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
                </div>
                <div class="hx-brand-weights">
                    <?php foreach ($weights as $row) : ?>
                    <div class="hx-brand-weight">
                        <span class="hx-brand-weight__label" dir="ltr"><?php echo esc_html($row['label']); ?> · <?php echo esc_html((string) $row['weight']); ?></span>
                        <span class="hx-brand-weight__sample" style="font-weight: <?php echo (int) $row['weight']; ?>"><?php echo esc_html($row['sample']); ?></span>
                    </div>
                    <?php endforeach; ?>
                </div>
            </section>

            <section id="language" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-lang-title">
                <h2 id="hx-brand-lang-title"><?php esc_html_e('زبان و نام‌ها', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('نام‌ها را دقیق بنویسید. محصول را با شرکت عوضی نگیرید و نسخه را به جای برند جا نزنید.', 'hesabix2'); ?></p>
                <div class="hx-brand-names">
                    <div class="hx-brand-name hx-brand-name--yes">
                        <h3><?php esc_html_e('درست', 'hesabix2'); ?></h3>
                        <ul>
                            <li><?php esc_html_e('حسابیکس — نام محصول', 'hesabix2'); ?></li>
                            <li><?php esc_html_e('حسابیکس آرک — پلتفرم فعلی', 'hesabix2'); ?></li>
                            <li><?php echo esc_html($company); ?><?php esc_html_e(' — مالک برند', 'hesabix2'); ?></li>
                            <li dir="ltr">Hesabix · Hesabix Arc · Sarkesh</li>
                            <li><?php esc_html_e('ساخته‌شده با حسابیکس', 'hesabix2'); ?></li>
                        </ul>
                    </div>
                    <div class="hx-brand-name hx-brand-name--no">
                        <h3><?php esc_html_e('نادرست', 'hesabix2'); ?></h3>
                        <ul>
                            <li><?php esc_html_e('حسابی‌کس، حساب-ایکس، HesabIX', 'hesabix2'); ?></li>
                            <li><?php esc_html_e('شرکت حسابیکس — حسابیکس شرکت نیست', 'hesabix2'); ?></li>
                            <li><?php esc_html_e('آرک به‌تنهایی وقتی منظور برند مادر است', 'hesabix2'); ?></li>
                            <li><?php esc_html_e('Hesabix™ را در عنوان اپ خودتان', 'hesabix2'); ?></li>
                            <li><?php esc_html_e('نام مدل یا ماژول را جای برند گذاشتن', 'hesabix2'); ?></li>
                        </ul>
                    </div>
                </div>
            </section>

            <section id="partnership" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-part-title">
                <h2 id="hx-brand-part-title"><?php esc_html_e('همکاری برند', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('وقتی نشان حسابیکس را کنار لوگوی شریک می‌گذارید، فاصله را متعادل نگه دارید و سلسله‌مراتب را مشخص کنید. نشان‌ها را به هم نچسبانید، هر کدام را با رنگ مصوب و بدون اعوجاج نشان دهید. مواد مشترک باید پیش از انتشار به تأیید هر دو طرف برسد.', 'hesabix2'); ?></p>
                <div class="hx-brand-partner" aria-hidden="true">
                    <span class="hx-brand-lockup">
                        <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="44" height="44">
                        <span><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
                    </span>
                    <span class="hx-brand-partner__x" dir="ltr">×</span>
                    <span class="hx-brand-partner__other"><?php esc_html_e('شریک', 'hesabix2'); ?></span>
                </div>
                <ul class="hx-brand-rules">
                    <li><?php esc_html_e('نشان حسابیکس نباید از برند شما بزرگ‌تر یا برجسته‌تر باشد.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('رابطه را درست توصیف کنید؛ نمایندگی یا تأیید رسمی را القا نکنید مگر قرارداد داشته باشید.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('برای افزونه و یکپارچه‌سازی، عبارت «ساخته‌شده با حسابیکس» مناسب است — نه «حسابیکس رسمی».', 'hesabix2'); ?></li>
                </ul>
            </section>

            <section id="donts" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-dont-title">
                <h2 id="hx-brand-dont-title"><?php esc_html_e('نبایدها', 'hesabix2'); ?></h2>
                <div class="hx-brand-donts">
                    <figure class="hx-brand-dont">
                        <div class="hx-brand-dont__art hx-brand-dont__art--rotate" aria-hidden="true">
                            <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="88" height="88">
                        </div>
                        <figcaption><?php esc_html_e('چرخش، کج‌کردن یا پرسپکتیو', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-dont">
                        <div class="hx-brand-dont__art hx-brand-dont__art--stretch" aria-hidden="true">
                            <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="88" height="88">
                        </div>
                        <figcaption><?php esc_html_e('کشیدن یا فشردن نسبت', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-dont">
                        <div class="hx-brand-dont__art hx-brand-dont__art--recolor" aria-hidden="true">
                            <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="88" height="88">
                        </div>
                        <figcaption><?php esc_html_e('رنگ خودسرانه', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-dont">
                        <div class="hx-brand-dont__art hx-brand-dont__art--shadow" aria-hidden="true">
                            <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="88" height="88">
                        </div>
                        <figcaption><?php esc_html_e('سایه، حاشیه، گرادیان اضافه', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-dont">
                        <div class="hx-brand-dont__art hx-brand-dont__art--lock" aria-hidden="true">
                            <img src="<?php echo esc_url($mark_navy); ?>" alt="" width="56" height="56">
                            <span><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
                        </div>
                        <figcaption><?php esc_html_e('جدا کردن حرف از دایره در قفل رسمی', 'hesabix2'); ?></figcaption>
                    </figure>
                    <figure class="hx-brand-dont">
                        <div class="hx-brand-dont__art hx-brand-dont__art--busy" aria-hidden="true">
                            <img src="<?php echo esc_url($mark_png ? $mark_png : $mark); ?>" alt="" width="72" height="72">
                        </div>
                        <figcaption><?php esc_html_e('گذاشتن روی عکس شلوغ بدون فضای کافی', 'hesabix2'); ?></figcaption>
                    </figure>
                </div>
            </section>

            <section id="terms" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-terms-title">
                <h2 id="hx-brand-terms-title"><?php esc_html_e('شرایط استفاده', 'hesabix2'); ?></h2>
                <p><?php echo esc_html(sprintf(
                    /* translators: %s: company name */
                    __('علائم («Marks») شامل همهٔ نام‌ها، نشان‌ها، آیکن‌ها و عناصر طراحی است که محصول یا خدمات حسابیکس و %s را معرفی می‌کنند. اجازهٔ استفاده غیرانحصاری و غیرقابل‌انتقال است و فقط در محدودهٔ همین دستورالعمل معتبر است.', 'hesabix2'),
                    $company
                )); ?></p>
                <ol class="hx-brand-terms">
                    <li><?php esc_html_e('از علائم فقط وقتی استفاده کنید که واقعاً به حسابیکس یا خدمات مرتبط مربوط باشد.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('مالکیت علائم و هر حسن‌نیت ناشی از استفادهٔ شما متعلق به شرکت توسعه فناوری سرکش باقی می‌ماند.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('اجازه، تأیید، نمایندگی یا تضمین کیفیت محصول شما نیست.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('روی کالا، پوشاک یا اقلام تبلیغاتی بدون مجوز کتبی استفاده نکنید.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('نام حسابیکس را در عنوان اپ، دامنه یا شرکت خود نگذارید طوری که رسمی به‌نظر برسد.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('کد حسابیکس ممکن است تحت مجوز GNU GPL نسخه ۳ باشد؛ این مجوز حق برند را منتقل نمی‌کند.', 'hesabix2'); ?></li>
                    <li><?php esc_html_e('ما می‌توانیم اجازه را در صورت نقض دستورالعمل پس بگیریم. مواد قدیمی را با نسخهٔ جاری هماهنگ کنید.', 'hesabix2'); ?></li>
                </ol>
                <p><?php esc_html_e('برای کاربرد خارج از این چارچوب، از مسیر تماس برند درخواست کنید. تا پاسخ کتبی نرسیده، استفادهٔ ویژه مجاز نیست.', 'hesabix2'); ?></p>
            </section>

            <section id="assets" class="hx-brand-section hx-brand-reveal" aria-labelledby="hx-brand-assets-title">
                <h2 id="hx-brand-assets-title"><?php esc_html_e('دانلود دارایی‌ها', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('فایل‌های زیر نسخهٔ جاری نشان هستند. با دانلود، شرایط استفاده را می‌پذیرید.', 'hesabix2'); ?></p>
                <ul class="hx-brand-downloads">
                    <?php foreach ($downloads as $item) :
                        $href = $asset ? call_user_func($asset, $item['file']) : '';
                        ?>
                    <li>
                        <a href="<?php echo esc_url($href); ?>" download class="hx-brand-dl">
                            <span class="hx-brand-dl__icon" aria-hidden="true">
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" width="20" height="20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.75" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"/></svg>
                            </span>
                            <span class="hx-brand-dl__text">
                                <strong><?php echo esc_html($item['label']); ?></strong>
                                <small><?php echo esc_html($item['meta']); ?></small>
                            </span>
                        </a>
                    </li>
                    <?php endforeach; ?>
                </ul>
            </section>

            <section class="hx-brand-close hx-brand-reveal" aria-labelledby="hx-brand-close-title">
                <h2 id="hx-brand-close-title"><?php esc_html_e('سوال دربارهٔ برند؟', 'hesabix2'); ?></h2>
                <p><?php esc_html_e('برای مجوز ویژه، کوبرندینگ یا گزارش استفادهٔ نادرست با ما حرف بزنید.', 'hesabix2'); ?></p>
                <div class="hx-brand-close__actions">
                    <a href="<?php echo esc_url($contact_url); ?>" class="hx-brand-btn" data-brand-magnet><?php esc_html_e('تماس با برند', 'hesabix2'); ?></a>
                    <a href="<?php echo esc_url($about_url); ?>" class="hx-brand-btn hx-brand-btn--ghost" data-brand-magnet><?php esc_html_e('داستان حسابیکس', 'hesabix2'); ?></a>
                </div>
                <p class="hx-brand-close__legal"><?php echo esc_html(sprintf(
                    /* translators: %s: company name */
                    __('© %1$s %2$s. حسابیکس محصول این شرکت است.', 'hesabix2'),
                    gmdate('Y'),
                    $company
                )); ?></p>
            </section>

        </div>
    </div>
</div>

</main>

<?php
get_footer();
