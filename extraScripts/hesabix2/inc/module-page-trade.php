<?php
/**
 * رندر صفحات رسته شغلی — هر صنعت لایاوت و تصویر خودش را دارد.
 *
 * @package Hesabix2
 */

defined('ABSPATH') || exit;

/**
 * @param string $name shop|retail|...
 * @return string
 */
function hesabix2_trade_image_url($name) {
    $file = sanitize_file_name((string) $name) . '.jpg';
    $path = get_template_directory() . '/assets/img/trades/' . $file;
    if (!is_readable($path)) {
        return '';
    }
    return get_template_directory_uri() . '/assets/img/trades/' . $file;
}

/**
 * @param string               $key
 * @param array<string, mixed> $def
 * @param string               $arc
 */
function hesabix2_render_trade_page($key, array $def, $arc) {
    $skin  = !empty($def['skin']) ? sanitize_html_class((string) $def['skin']) : sanitize_html_class((string) $key);
    $hero_layout = !empty($def['hero_layout']) ? sanitize_html_class((string) $def['hero_layout']) : 'overlay';
    $wrap  = 'hx-module__wrap';
    $title = isset($def['title']) ? (string) $def['title'] : get_the_title();
    $badge = isset($def['badge']) ? (string) $def['badge'] : '';
    $lead  = isset($def['lead']) ? (string) $def['lead'] : '';
    $kicker = isset($def['hero_kicker']) ? (string) $def['hero_kicker'] : '';
    $chips = array();
    if (!empty($def['features']) && is_array($def['features'])) {
        $chips = array_slice(array_values($def['features']), 0, 3);
    }
    $hero_img = !empty($def['hero_image']) ? hesabix2_trade_image_url((string) $def['hero_image']) : '';
    $cta_title = !empty($def['cta_title']) ? (string) $def['cta_title'] : __('شروع رایگان', 'hesabix2');
    $cta_text  = !empty($def['cta_text']) ? (string) $def['cta_text'] : '';
    $cta_primary = !empty($def['cta_primary']) ? (string) $def['cta_primary'] : __('ورود به آرک', 'hesabix2');
    $related = !empty($def['related']) && is_array($def['related']) ? $def['related'] : array();
    $blocks = !empty($def['trade_blocks']) && is_array($def['trade_blocks']) ? $def['trade_blocks'] : array();
    ?>
<main id="main-content" class="hx-module hx-trade hx-trade--<?php echo esc_attr($skin); ?> hx-trade-hero-layout--<?php echo esc_attr($hero_layout); ?>">
    <section class="hx-trade-hero">
        <div class="hx-trade-hero__media">
            <?php if ($hero_img) : ?>
                <img class="hx-trade-hero__photo" src="<?php echo esc_url($hero_img); ?>" alt="" width="1600" height="900" decoding="async">
            <?php endif; ?>
            <div class="hx-trade-hero__veil" aria-hidden="true"></div>
        </div>
        <div class="<?php echo esc_attr($wrap); ?> hx-trade-hero__inner">
            <?php if (function_exists('hesabix2_seo_render_breadcrumb')) :
                $light_heroes = array('editorial', 'sheet', 'stack', 'band', 'ledger');
                $crumb_class = in_array($hero_layout, $light_heroes, true)
                    ? 'hesabix2-breadcrumb'
                    : 'hesabix2-breadcrumb hesabix2-breadcrumb--on-dark';
                ?>
                <div class="hx-module-breadcrumb"><?php hesabix2_seo_render_breadcrumb($crumb_class); ?></div>
            <?php endif; ?>
            <?php if ($badge) : ?>
                <span class="hx-trade-hero__badge"><?php echo esc_html($badge); ?></span>
            <?php endif; ?>
            <?php if ($kicker) : ?>
                <p class="hx-trade-hero__kicker"><?php echo esc_html($kicker); ?></p>
            <?php endif; ?>
            <h1 class="hx-trade-hero__title"><?php echo esc_html($title); ?></h1>
            <?php if ($lead) : ?>
                <p class="hx-trade-hero__lead"><?php echo esc_html($lead); ?></p>
            <?php endif; ?>
            <?php if ($chips) : ?>
                <ul class="hx-trade-hero__chips">
                    <?php foreach ($chips as $chip) : ?>
                        <li><?php echo esc_html($chip); ?></li>
                    <?php endforeach; ?>
                </ul>
            <?php endif; ?>
        </div>
    </section>

    <?php foreach ($blocks as $block) :
        if (empty($block['type']) || !is_array($block)) {
            continue;
        }
        hesabix2_render_trade_block((string) $block['type'], $block, $wrap, $skin);
    endforeach; ?>

    <?php if (!empty($def['faq']) && is_array($def['faq'])) : ?>
    <section class="hx-trade-block hx-trade-faq">
        <div class="<?php echo esc_attr($wrap); ?>">
            <h2><?php esc_html_e('سوال‌هایی که معمولاً همین‌جا پرسیده می‌شود', 'hesabix2'); ?></h2>
            <div class="fp-faq-list hx-module-faq">
                <?php foreach ($def['faq'] as $faq) : ?>
                <div class="fp-faq-item hx-module-faq__item">
                    <button type="button" class="fp-faq-question hx-module-faq__q" aria-expanded="false">
                        <span><?php echo esc_html($faq['q']); ?></span>
                        <span class="fp-faq-icon hx-module-faq__icon" aria-hidden="true">+</span>
                    </button>
                    <div class="fp-faq-answer hx-module-faq__a" hidden>
                        <p><?php echo esc_html($faq['a']); ?></p>
                    </div>
                </div>
                <?php endforeach; ?>
            </div>
        </div>
    </section>
    <?php endif; ?>

    <?php if (!empty($related)) : ?>
    <section class="hx-trade-block hx-trade-related">
        <div class="<?php echo esc_attr($wrap); ?>">
            <h2><?php esc_html_e('صفحه‌های نزدیک به این رسته', 'hesabix2'); ?></h2>
            <div class="hx-module-related">
                <?php foreach ($related as $rel_key) :
                    $rel = function_exists('hesabix2_module_page_def') ? hesabix2_module_page_def($rel_key) : null;
                    if (!$rel) {
                        continue;
                    }
                    ?>
                <a href="<?php echo esc_url(hesabix2_module_page_url($rel_key)); ?>"><?php echo esc_html($rel['title']); ?></a>
                <?php endforeach; ?>
            </div>
        </div>
    </section>
    <?php endif; ?>

    <section class="hx-trade-cta">
        <div class="<?php echo esc_attr($wrap); ?>">
            <h2><?php echo esc_html($cta_title); ?></h2>
            <?php if ($cta_text) : ?>
                <p><?php echo esc_html($cta_text); ?></p>
            <?php endif; ?>
            <div class="hx-module-cta__actions">
                <a href="<?php echo esc_url($arc); ?>" target="_blank" rel="noopener noreferrer" class="hx-module-btn hx-module-btn--primary"<?php echo function_exists('hesabix2_entry_link_attrs') ? hesabix2_entry_link_attrs('arc', $arc) : ''; ?>><?php echo esc_html($cta_primary); ?></a>
                <a href="<?php echo esc_url(function_exists('hesabix2_contact_page_url') ? hesabix2_contact_page_url() : home_url('/contact/')); ?>" class="hx-module-btn hx-module-btn--ghost"><?php esc_html_e('تماس با ما', 'hesabix2'); ?></a>
                <?php if ('for-shop' === $key && function_exists('hesabix2_catalog_shop_url')) : ?>
                <a href="<?php echo esc_url(hesabix2_catalog_shop_url()); ?>" class="hx-module-btn hx-module-btn--ghost"><?php esc_html_e('کاتالوگ مغازه و صنف', 'hesabix2'); ?></a>
                <?php elseif ('for-holding' === $key && function_exists('hesabix2_catalog_enterprise_url')) : ?>
                <a href="<?php echo esc_url(hesabix2_catalog_enterprise_url()); ?>" class="hx-module-btn hx-module-btn--ghost"><?php esc_html_e('کاتالوگ سازمانی', 'hesabix2'); ?></a>
                <?php endif; ?>
            </div>
        </div>
    </section>
</main>
    <?php
}

/**
 * @param string               $type
 * @param array<string, mixed> $block
 * @param string               $wrap
 * @param string               $skin
 */
function hesabix2_render_trade_block($type, array $block, $wrap, $skin) {
    switch ($type) {
        case 'scene':
            ?>
            <section class="hx-trade-block hx-trade-scene">
                <div class="<?php echo esc_attr($wrap); ?> hx-trade-scene__grid">
                    <div>
                        <?php if (!empty($block['title'])) : ?>
                            <h2><?php echo esc_html($block['title']); ?></h2>
                        <?php endif; ?>
                        <?php foreach ((array) ($block['paragraphs'] ?? array()) as $p) : ?>
                            <p><?php echo esc_html($p); ?></p>
                        <?php endforeach; ?>
                    </div>
                    <?php if (!empty($block['note'])) : ?>
                    <aside class="hx-trade-note">
                        <?php echo esc_html($block['note']); ?>
                    </aside>
                    <?php endif; ?>
                </div>
            </section>
            <?php
            break;
        case 'split':
            ?>
            <section class="hx-trade-block hx-trade-split">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <?php foreach ((array) ($block['paragraphs'] ?? array()) as $p) : ?>
                        <p><?php echo esc_html($p); ?></p>
                    <?php endforeach; ?>
                    <?php if (!empty($block['points']) && is_array($block['points'])) : ?>
                        <ul class="hx-trade-points">
                            <?php foreach ($block['points'] as $point) : ?>
                                <li><?php echo esc_html($point); ?></li>
                            <?php endforeach; ?>
                        </ul>
                    <?php endif; ?>
                </div>
            </section>
            <?php
            break;
        case 'mosaic':
            ?>
            <section class="hx-trade-block hx-trade-mosaic">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <div class="hx-trade-mosaic__grid">
                        <?php foreach ((array) ($block['items'] ?? array()) as $item) : ?>
                        <article>
                            <h3><?php echo esc_html($item['title'] ?? ''); ?></h3>
                            <p><?php echo esc_html($item['text'] ?? ''); ?></p>
                        </article>
                        <?php endforeach; ?>
                    </div>
                </div>
            </section>
            <?php
            break;
        case 'day':
            ?>
            <section class="hx-trade-block hx-trade-day">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <ol class="hx-trade-day__list">
                        <?php foreach ((array) ($block['steps'] ?? array()) as $step) : ?>
                        <li>
                            <?php if (!empty($step['when'])) : ?>
                                <span class="hx-trade-day__when"><?php echo esc_html($step['when']); ?></span>
                            <?php endif; ?>
                            <strong><?php echo esc_html($step['title'] ?? ''); ?></strong>
                            <p><?php echo esc_html($step['text'] ?? ''); ?></p>
                        </li>
                        <?php endforeach; ?>
                    </ol>
                </div>
            </section>
            <?php
            break;
        case 'quote':
            ?>
            <section class="hx-trade-block hx-trade-quote">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <blockquote>
                        <p><?php echo esc_html($block['text'] ?? ''); ?></p>
                        <?php if (!empty($block['cite'])) : ?>
                            <cite><?php echo esc_html($block['cite']); ?></cite>
                        <?php endif; ?>
                    </blockquote>
                </div>
            </section>
            <?php
            break;
        case 'compare':
            ?>
            <section class="hx-trade-block hx-trade-compare">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <div class="hx-trade-compare__table" role="table">
                        <div class="hx-trade-compare__head" role="row">
                            <span></span>
                            <span><?php echo esc_html($block['left'] ?? ''); ?></span>
                            <span><?php echo esc_html($block['right'] ?? ''); ?></span>
                        </div>
                        <?php foreach ((array) ($block['rows'] ?? array()) as $row) : ?>
                        <div class="hx-trade-compare__row" role="row">
                            <strong><?php echo esc_html($row['label'] ?? ''); ?></strong>
                            <span><?php echo esc_html($row['before'] ?? ''); ?></span>
                            <span><?php echo esc_html($row['after'] ?? ''); ?></span>
                        </div>
                        <?php endforeach; ?>
                    </div>
                </div>
            </section>
            <?php
            break;
        case 'roles':
            ?>
            <section class="hx-trade-block hx-trade-roles">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <div class="hx-trade-roles__grid">
                        <?php foreach ((array) ($block['items'] ?? array()) as $item) : ?>
                        <article>
                            <h3><?php echo esc_html($item['title'] ?? ''); ?></h3>
                            <p><?php echo esc_html($item['text'] ?? ''); ?></p>
                        </article>
                        <?php endforeach; ?>
                    </div>
                </div>
            </section>
            <?php
            break;
        case 'trace':
            ?>
            <section class="hx-trade-block hx-trade-trace">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <?php if (!empty($block['lead'])) : ?>
                        <p class="hx-trade-trace__lead"><?php echo esc_html($block['lead']); ?></p>
                    <?php endif; ?>
                    <ol class="hx-trade-trace__list">
                        <?php foreach ((array) ($block['steps'] ?? array()) as $i => $step) : ?>
                        <li>
                            <span><?php echo esc_html((string) ($i + 1)); ?></span>
                            <div>
                                <strong><?php echo esc_html($step['title'] ?? ''); ?></strong>
                                <p><?php echo esc_html($step['text'] ?? ''); ?></p>
                            </div>
                        </li>
                        <?php endforeach; ?>
                    </ol>
                </div>
            </section>
            <?php
            break;
        case 'boundary':
            ?>
            <section class="hx-trade-block hx-trade-boundary">
                <div class="<?php echo esc_attr($wrap); ?> hx-trade-boundary__grid">
                    <article>
                        <h2><?php echo esc_html($block['does_title'] ?? ''); ?></h2>
                        <ul>
                            <?php foreach ((array) ($block['does'] ?? array()) as $item) : ?>
                                <li><?php echo esc_html($item); ?></li>
                            <?php endforeach; ?>
                        </ul>
                    </article>
                    <article>
                        <h2><?php echo esc_html($block['not_title'] ?? ''); ?></h2>
                        <ul>
                            <?php foreach ((array) ($block['not'] ?? array()) as $item) : ?>
                                <li><?php echo esc_html($item); ?></li>
                            <?php endforeach; ?>
                        </ul>
                    </article>
                </div>
            </section>
            <?php
            break;
        case 'channels':
            ?>
            <section class="hx-trade-block hx-trade-channels">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <div class="hx-trade-channels__list">
                        <?php foreach ((array) ($block['items'] ?? array()) as $item) : ?>
                        <article>
                            <h3><?php echo esc_html($item['title'] ?? ''); ?></h3>
                            <p><?php echo esc_html($item['text'] ?? ''); ?></p>
                        </article>
                        <?php endforeach; ?>
                    </div>
                </div>
            </section>
            <?php
            break;
        case 'article':
            ?>
            <section class="hx-trade-block hx-trade-article">
                <div class="<?php echo esc_attr($wrap); ?> hx-trade-article__inner">
                    <?php if (!empty($block['kicker'])) : ?>
                        <p class="hx-trade-article__kicker"><?php echo esc_html($block['kicker']); ?></p>
                    <?php endif; ?>
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <?php foreach ((array) ($block['paragraphs'] ?? array()) as $p) : ?>
                        <p><?php echo esc_html($p); ?></p>
                    <?php endforeach; ?>
                </div>
            </section>
            <?php
            break;
        case 'stories':
            ?>
            <section class="hx-trade-block hx-trade-stories">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <?php if (!empty($block['lead'])) : ?>
                        <p><?php echo esc_html($block['lead']); ?></p>
                    <?php endif; ?>
                    <div class="hx-trade-stories__list">
                        <?php foreach ((array) ($block['items'] ?? array()) as $i => $item) : ?>
                        <article>
                            <span><?php echo esc_html((string) ($i + 1)); ?></span>
                            <div>
                                <h3><?php echo esc_html($item['title'] ?? ''); ?></h3>
                                <?php
                                $paras = array();
                                if (!empty($item['paragraphs']) && is_array($item['paragraphs'])) {
                                    $paras = $item['paragraphs'];
                                } elseif (!empty($item['text'])) {
                                    $paras = array($item['text']);
                                }
                                foreach ($paras as $p) :
                                    ?>
                                <p><?php echo esc_html($p); ?></p>
                                <?php endforeach; ?>
                            </div>
                        </article>
                        <?php endforeach; ?>
                    </div>
                </div>
            </section>
            <?php
            break;
        case 'start':
            ?>
            <section class="hx-trade-block hx-trade-start">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <?php if (!empty($block['lead'])) : ?>
                        <p><?php echo esc_html($block['lead']); ?></p>
                    <?php endif; ?>
                    <ol class="hx-trade-start__list">
                        <?php foreach ((array) ($block['steps'] ?? array()) as $step) : ?>
                        <li>
                            <strong><?php echo esc_html($step['title'] ?? ''); ?></strong>
                            <p><?php echo esc_html($step['text'] ?? ''); ?></p>
                        </li>
                        <?php endforeach; ?>
                    </ol>
                </div>
            </section>
            <?php
            break;
        case 'details':
            ?>
            <section class="hx-trade-block hx-trade-details">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <dl>
                        <?php foreach ((array) ($block['items'] ?? array()) as $item) : ?>
                            <dt><?php echo esc_html($item['title'] ?? ''); ?></dt>
                            <dd><?php echo esc_html($item['text'] ?? ''); ?></dd>
                        <?php endforeach; ?>
                    </dl>
                </div>
            </section>
            <?php
            break;
        case 'longform':
            ?>
            <section class="hx-trade-block hx-trade-longform">
                <div class="<?php echo esc_attr($wrap); ?> hx-trade-longform__grid">
                    <div class="hx-trade-longform__body">
                        <?php if (!empty($block['kicker'])) : ?>
                            <p class="hx-trade-article__kicker"><?php echo esc_html($block['kicker']); ?></p>
                        <?php endif; ?>
                        <?php if (!empty($block['title'])) : ?>
                            <h2><?php echo esc_html($block['title']); ?></h2>
                        <?php endif; ?>
                        <?php foreach ((array) ($block['paragraphs'] ?? array()) as $p) : ?>
                            <p><?php echo esc_html($p); ?></p>
                        <?php endforeach; ?>
                    </div>
                    <?php if (!empty($block['pull']) || !empty($block['aside'])) : ?>
                    <aside class="hx-trade-longform__pull">
                        <?php if (!empty($block['pull'])) : ?>
                            <p><?php echo esc_html($block['pull']); ?></p>
                        <?php endif; ?>
                        <?php if (!empty($block['aside']) && is_array($block['aside'])) : ?>
                            <ul>
                                <?php foreach ($block['aside'] as $item) : ?>
                                    <li><?php echo esc_html($item); ?></li>
                                <?php endforeach; ?>
                            </ul>
                        <?php endif; ?>
                    </aside>
                    <?php endif; ?>
                </div>
            </section>
            <?php
            break;
        case 'pairs':
            ?>
            <section class="hx-trade-block hx-trade-pairs">
                <div class="<?php echo esc_attr($wrap); ?>">
                    <?php if (!empty($block['title'])) : ?>
                        <h2><?php echo esc_html($block['title']); ?></h2>
                    <?php endif; ?>
                    <?php if (!empty($block['lead'])) : ?>
                        <p class="hx-trade-pairs__lead"><?php echo esc_html($block['lead']); ?></p>
                    <?php endif; ?>
                    <div class="hx-trade-pairs__grid">
                        <?php foreach ((array) ($block['columns'] ?? array()) as $col) : ?>
                        <article>
                            <?php if (!empty($col['label'])) : ?>
                                <span><?php echo esc_html($col['label']); ?></span>
                            <?php endif; ?>
                            <h3><?php echo esc_html($col['title'] ?? ''); ?></h3>
                            <?php foreach ((array) ($col['paragraphs'] ?? array()) as $p) : ?>
                                <p><?php echo esc_html($p); ?></p>
                            <?php endforeach; ?>
                        </article>
                        <?php endforeach; ?>
                    </div>
                </div>
            </section>
            <?php
            break;
        default:
            break;
    }
}
