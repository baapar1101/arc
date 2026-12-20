<?php
/**
 * Template Name: کاتالوگ حسابیکس
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

get_header();

$enterprise = function_exists('hesabix2_catalog_enterprise_url') ? hesabix2_catalog_enterprise_url() : home_url('/catalog/arc-ion/');
$shop       = function_exists('hesabix2_catalog_shop_url') ? hesabix2_catalog_shop_url() : home_url('/catalog/shop/');
$pdf_ent    = function_exists('hesabix2_catalog_pdf_url') ? hesabix2_catalog_pdf_url('hesabix-arc-ion.pdf') : '#';
$pdf_shop   = function_exists('hesabix2_catalog_pdf_url') ? hesabix2_catalog_pdf_url('hesabix-small-shops.pdf') : '#';
$img_hold   = function_exists('hesabix2_catalog_trade_url') ? hesabix2_catalog_trade_url('holding.jpg') : '';
$img_shop   = function_exists('hesabix2_catalog_trade_url') ? hesabix2_catalog_trade_url('shop.jpg') : '';
$contact    = function_exists('hesabix2_contact_page_url') ? hesabix2_contact_page_url() : home_url('/contact/');
?>
<main id="main-content" class="hx-catalog-hub">
    <section class="hx-catalog-hub__hero">
        <div class="hx-catalog-hub__wrap">
            <?php if (function_exists('hesabix2_seo_render_breadcrumb')) : ?>
                <?php hesabix2_seo_render_breadcrumb('hesabix2-breadcrumb hesabix2-breadcrumb--on-dark'); ?>
            <?php endif; ?>
            <p class="hx-catalog-hub__kicker"><?php esc_html_e('دفترچه محصول', 'hesabix2'); ?></p>
            <h1><?php esc_html_e('کاتالوگ حسابیکس', 'hesabix2'); ?></h1>
            <p class="hx-catalog-hub__lead"><?php esc_html_e('دو دفترچه جدا داریم. یکی برای شرکت متوسط و بزرگ. یکی برای مغازه، صنف و فروشگاه اینترنتی کوچک.', 'hesabix2'); ?></p>
        </div>
    </section>

    <section class="hx-catalog-hub__grid-wrap">
        <div class="hx-catalog-hub__wrap hx-catalog-hub__grid">
            <article class="hx-catalog-card">
                <a class="hx-catalog-card__photo" href="<?php echo esc_url($enterprise); ?>">
                    <img src="<?php echo esc_url($img_hold); ?>" alt="">
                </a>
                <div class="hx-catalog-card__body">
                    <p class="hx-catalog-card__meta"><?php esc_html_e('۲۴ صفحه · شرکت متوسط و بزرگ', 'hesabix2'); ?></p>
                    <h2><?php esc_html_e('کاتالوگ سازمانی آرک و آیون', 'hesabix2'); ?></h2>
                    <p><?php esc_html_e('برای مدیرعامل، مدیر مالی، مدیر فروش و مدیر عملیات. هستهٔ آرک، افزونه‌ها، صنایع و استقرار.', 'hesabix2'); ?></p>
                    <div class="hx-catalog-card__actions">
                        <a class="hx-catalog-card__btn" href="<?php echo esc_url($enterprise); ?>"><?php esc_html_e('مشاهدهٔ HTML', 'hesabix2'); ?></a>
                        <a class="hx-catalog-card__btn hx-catalog-card__btn--ghost" href="<?php echo esc_url($pdf_ent); ?>" download="hesabix-arc-ion.pdf"><?php esc_html_e('دانلود PDF', 'hesabix2'); ?></a>
                    </div>
                </div>
            </article>

            <article class="hx-catalog-card">
                <a class="hx-catalog-card__photo" href="<?php echo esc_url($shop); ?>">
                    <img src="<?php echo esc_url($img_shop); ?>" alt="">
                </a>
                <div class="hx-catalog-card__body">
                    <p class="hx-catalog-card__meta"><?php esc_html_e('۱۶ صفحه · مغازه، صنف و فروشگاه کوچک', 'hesabix2'); ?></p>
                    <h2><?php esc_html_e('کاتالوگ فروشگاهی', 'hesabix2'); ?></h2>
                    <p><?php esc_html_e('فاکتور، نسیه، قفسه، فروش سریع و نصب آرک و آیون روی صندوق و دستگاه پوز.', 'hesabix2'); ?></p>
                    <div class="hx-catalog-card__actions">
                        <a class="hx-catalog-card__btn" href="<?php echo esc_url($shop); ?>"><?php esc_html_e('مشاهدهٔ HTML', 'hesabix2'); ?></a>
                        <a class="hx-catalog-card__btn hx-catalog-card__btn--ghost" href="<?php echo esc_url($pdf_shop); ?>" download="hesabix-small-shops.pdf"><?php esc_html_e('دانلود PDF', 'hesabix2'); ?></a>
                    </div>
                </div>
            </article>
        </div>
    </section>

    <section class="hx-catalog-hub__note">
        <div class="hx-catalog-hub__wrap">
            <p><?php esc_html_e('اگر هنوز مطمئن نیستید کدام دفترچه مال شماست، از صفحهٔ مغازه یا هلدینگ شروع کنید. برای سؤال استقرار با ما تماس بگیرید.', 'hesabix2'); ?></p>
            <div class="hx-catalog-hub__links">
                <a href="<?php echo esc_url(function_exists('hesabix2_module_page_url') ? hesabix2_module_page_url('for-shop') : home_url('/for-shop/')); ?>"><?php esc_html_e('برای مغازه و صنف', 'hesabix2'); ?></a>
                <a href="<?php echo esc_url(function_exists('hesabix2_module_page_url') ? hesabix2_module_page_url('for-holding') : home_url('/for-holding/')); ?>"><?php esc_html_e('برای هلدینگ و سازمان بزرگ', 'hesabix2'); ?></a>
                <a href="<?php echo esc_url($contact); ?>"><?php esc_html_e('تماس با ما', 'hesabix2'); ?></a>
            </div>
        </div>
    </section>
</main>
<?php
get_footer();
