<?php
/**
 * کاتالوگ‌های HTML حسابیکس — برگه، دارایی، سئو
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

/**
 * @return string
 */
function hesabix2_catalog_page_url() {
    return hesabix2_catalog_url_for_template('page-catalog.php', '/catalog/');
}

/**
 * @return string
 */
function hesabix2_catalog_enterprise_url() {
    return hesabix2_catalog_url_for_template('page-catalog-enterprise.php', '/catalog/arc-ion/');
}

/**
 * @return string
 */
function hesabix2_catalog_shop_url() {
    return hesabix2_catalog_url_for_template('page-catalog-shop.php', '/catalog/shop/');
}

/**
 * @param string $template
 * @param string $fallback
 * @return string
 */
function hesabix2_catalog_url_for_template($template, $fallback) {
    static $cache = array();
    if (isset($cache[$template])) {
        return $cache[$template];
    }
    $pages = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => $template,
            'number'     => 1,
        )
    );
    $cache[$template] = !empty($pages) ? get_permalink($pages[0]->ID) : home_url($fallback);
    return $cache[$template];
}

/**
 * @param string $file
 * @return string
 */
function hesabix2_catalog_trade_url($file) {
    return get_template_directory_uri() . '/assets/img/trades/' . ltrim((string) $file, '/');
}

/**
 * @param string $file
 * @return string
 */
function hesabix2_catalog_brand_url($file) {
    return get_template_directory_uri() . '/assets/brand/' . ltrim((string) $file, '/');
}

/**
 * @param string $file
 * @return string
 */
function hesabix2_catalog_pdf_url($file) {
    return get_template_directory_uri() . '/assets/catalog/' . ltrim((string) $file, '/');
}

/**
 * @return bool
 */
function hesabix2_is_catalog_viewer() {
    return is_page_template('page-catalog-enterprise.php') || is_page_template('page-catalog-shop.php');
}

/**
 * @return array{title: string, description: string, pdf: string, pdf_name: string, other_url: string, other_label: string, part: string}
 */
function hesabix2_catalog_viewer_def() {
    if (is_page_template('page-catalog-shop.php')) {
        return array(
            'title'       => __('کاتالوگ حسابیکس برای مغازه، صنف و فروشگاه کوچک', 'hesabix2'),
            'description' => __('کاتالوگ حسابیکس برای مغازه، صنف و فروشگاه اینترنتی کوچک؛ فاکتور، نسیه، قفسه، فروش سریع و نصب آرک و آیون روی صندوق.', 'hesabix2'),
            'pdf'         => hesabix2_catalog_pdf_url('hesabix-small-shops.pdf'),
            'pdf_name'    => 'hesabix-small-shops.pdf',
            'other_url'   => hesabix2_catalog_enterprise_url(),
            'other_label' => __('کاتالوگ سازمانی', 'hesabix2'),
            'part'        => 'shop',
        );
    }

    return array(
        'title'       => __('کاتالوگ سازمانی حسابیکس آرک و آیون', 'hesabix2'),
        'description' => __('کاتالوگ حسابیکس آرک و آیون برای شرکت‌های متوسط و بزرگ؛ مالی، فروش، انبار، افزونه‌ها و استقرار.', 'hesabix2'),
        'pdf'         => hesabix2_catalog_pdf_url('hesabix-arc-ion.pdf'),
        'pdf_name'    => 'hesabix-arc-ion.pdf',
        'other_url'   => hesabix2_catalog_shop_url(),
        'other_label' => __('کاتالوگ مغازه و صنف', 'hesabix2'),
        'part'        => 'enterprise',
    );
}

/**
 * @return array{title: string, description: string}
 */
function hesabix2_catalog_hub_seo_meta() {
    return array(
        'title'       => __('کاتالوگ حسابیکس', 'hesabix2'),
        'description' => __('دو کاتالوگ حسابیکس: یکی برای شرکت‌های متوسط و بزرگ، یکی برای مغازه، صنف و فروشگاه کوچک.', 'hesabix2'),
    );
}

/**
 * نمایش صفحهٔ HTML کاتالوگ.
 *
 * @return void
 */
function hesabix2_catalog_render_viewer() {
    $def = hesabix2_catalog_viewer_def();
    $hub = hesabix2_catalog_page_url();
    ?>
<!DOCTYPE html>
<html <?php language_attributes(); ?> dir="rtl">
<head>
    <meta charset="<?php bloginfo('charset'); ?>">
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
    <?php wp_head(); ?>
</head>
<body <?php body_class('hesabix2-catalog-view'); ?>>
<?php wp_body_open(); ?>
<header class="hx-catalog-bar">
    <div class="hx-catalog-bar__inner">
        <a class="hx-catalog-bar__brand" href="<?php echo esc_url(home_url('/')); ?>">
            <img src="<?php echo esc_url(hesabix2_catalog_brand_url('hesabix-mark.png')); ?>" alt="" width="28" height="28">
            <span><?php esc_html_e('حسابیکس', 'hesabix2'); ?></span>
        </a>
        <nav class="hx-catalog-bar__nav" aria-label="<?php esc_attr_e('کاتالوگ', 'hesabix2'); ?>">
            <a href="<?php echo esc_url($hub); ?>"><?php esc_html_e('همهٔ کاتالوگ‌ها', 'hesabix2'); ?></a>
            <a href="<?php echo esc_url($def['other_url']); ?>"><?php echo esc_html($def['other_label']); ?></a>
        </nav>
        <div class="hx-catalog-bar__actions">
            <button type="button" class="hx-catalog-bar__btn hx-catalog-bar__btn--ghost" data-catalog-print><?php esc_html_e('چاپ', 'hesabix2'); ?></button>
            <a class="hx-catalog-bar__btn" href="<?php echo esc_url($def['pdf']); ?>" download="<?php echo esc_attr($def['pdf_name']); ?>"><?php esc_html_e('دانلود PDF', 'hesabix2'); ?></a>
        </div>
    </div>
</header>
<main class="hx-catalog-stage" id="main-content">
    <div class="hx-catalog" id="hx-catalog">
        <?php get_template_part('template-parts/catalog/' . $def['part']); ?>
    </div>
</main>
<?php wp_footer(); ?>
</body>
</html>
    <?php
}

/**
 * ساخت برگه اگر هنوز نباشد.
 *
 * @param string $path
 * @param string $title
 * @param string $template
 * @param int    $parent_id
 * @param string $excerpt
 * @return int
 */
function hesabix2_catalog_ensure_page($path, $title, $template, $parent_id, $excerpt) {
    $existing = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => $template,
            'number'     => 1,
        )
    );
    if (!empty($existing)) {
        return (int) $existing[0]->ID;
    }

    $by_path = get_page_by_path($path);
    if ($by_path instanceof WP_Post) {
        update_post_meta($by_path->ID, '_wp_page_template', $template);
        if ($parent_id && (int) $by_path->post_parent !== (int) $parent_id) {
            wp_update_post(
                array(
                    'ID'          => $by_path->ID,
                    'post_parent' => $parent_id,
                )
            );
        }
        return (int) $by_path->ID;
    }

    $slug = basename($path);
    $page_id = wp_insert_post(
        array(
            'post_title'   => $title,
            'post_name'    => $slug,
            'post_status'  => 'publish',
            'post_type'    => 'page',
            'post_parent'  => (int) $parent_id,
            'post_content' => '',
            'post_excerpt' => $excerpt,
        ),
        true
    );
    if (is_wp_error($page_id) || !$page_id) {
        return 0;
    }
    update_post_meta($page_id, '_wp_page_template', $template);
    return (int) $page_id;
}

/**
 * ایجاد برگه‌های کاتالوگ.
 *
 * @return void
 */
function hesabix2_maybe_create_catalog_pages() {
    if (get_transient('hesabix2_catalog_pages_lock')) {
        return;
    }
    set_transient('hesabix2_catalog_pages_lock', 1, 30);

    $hub_id = hesabix2_catalog_ensure_page(
        'catalog',
        __('کاتالوگ حسابیکس', 'hesabix2'),
        'page-catalog.php',
        0,
        hesabix2_catalog_hub_seo_meta()['description']
    );
    if (!$hub_id) {
        delete_transient('hesabix2_catalog_pages_lock');
        return;
    }

    hesabix2_catalog_ensure_page(
        'catalog/arc-ion',
        __('کاتالوگ سازمانی آرک و آیون', 'hesabix2'),
        'page-catalog-enterprise.php',
        $hub_id,
        __('کاتالوگ حسابیکس برای شرکت‌های متوسط و بزرگ.', 'hesabix2')
    );
    hesabix2_catalog_ensure_page(
        'catalog/shop',
        __('کاتالوگ مغازه، صنف و فروشگاه کوچک', 'hesabix2'),
        'page-catalog-shop.php',
        $hub_id,
        __('کاتالوگ حسابیکس برای مغازه، صنف و فروشگاه اینترنتی کوچک.', 'hesabix2')
    );

    if (!get_option('hesabix2_catalog_pages_created')) {
        flush_rewrite_rules(false);
        update_option('hesabix2_catalog_pages_created', 1);
    }
}
add_action('init', 'hesabix2_maybe_create_catalog_pages', 32);

/**
 * @param string $title
 * @return string
 */
function hesabix2_catalog_yoast_title($title) {
    if (is_page_template('page-catalog.php')) {
        return hesabix2_catalog_hub_seo_meta()['title'] . ' | ' . get_bloginfo('name');
    }
    if (hesabix2_is_catalog_viewer()) {
        return hesabix2_catalog_viewer_def()['title'] . ' | ' . get_bloginfo('name');
    }
    return $title;
}
add_filter('wpseo_title', 'hesabix2_catalog_yoast_title');
add_filter('wpseo_opengraph_title', 'hesabix2_catalog_yoast_title');

/**
 * @param string $desc
 * @return string
 */
function hesabix2_catalog_yoast_desc($desc) {
    if (is_page_template('page-catalog.php')) {
        return hesabix2_catalog_hub_seo_meta()['description'];
    }
    if (hesabix2_is_catalog_viewer()) {
        return hesabix2_catalog_viewer_def()['description'];
    }
    return $desc;
}
add_filter('wpseo_metadesc', 'hesabix2_catalog_yoast_desc');
add_filter('wpseo_opengraph_desc', 'hesabix2_catalog_yoast_desc');

/**
 * @param array<string, string> $parts
 * @return array<string, string>
 */
function hesabix2_catalog_document_title($parts) {
    if (is_page_template('page-catalog.php')) {
        $parts['title'] = hesabix2_catalog_hub_seo_meta()['title'];
    } elseif (hesabix2_is_catalog_viewer()) {
        $parts['title'] = hesabix2_catalog_viewer_def()['title'];
    }
    return $parts;
}
add_filter('document_title_parts', 'hesabix2_catalog_document_title', 20);
