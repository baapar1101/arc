<?php
/**
 * آرشیو نویسنده
 *
 * @package Hesabix2
 */

get_header();

$author = get_queried_object();
$title  = $author instanceof WP_User
    ? sprintf(/* translators: %s author name */ __('مطالب %s', 'hesabix2'), $author->display_name)
    : __('نویسنده', 'hesabix2');
$desc   = $author instanceof WP_User && $author->description ? $author->description : '';
$paged  = max(1, (int) get_query_var('paged'));
$layout_class = hesabix2_blog_layout_class();

global $wp_query;
?>

<div class="<?php echo esc_attr($layout_class); ?>">
<main id="main-content" class="blog-archive layout-main min-h-screen bg-slate-50">
    <?php hesabix2_render_blog_archive_hero($title, $desc); ?>

    <?php
    get_template_part('template-parts/blog/archive-body', null, array(
        'blog_query'    => $wp_query,
        'search'        => '',
        'show_featured' => false,
    ));
    ?>
</main>

<?php if (hesabix2_show_layout_sidebar()) : ?>
    <aside class="layout-sidebar" role="complementary">
        <?php dynamic_sidebar('sidebar-1'); ?>
    </aside>
<?php endif; ?>
</div>

<?php
get_footer();
