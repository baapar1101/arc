<?php
/**
 * نتایج جستجو — عناوین فارسی
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

do_action( 'bbp_template_before_search_results_loop' ); ?>

<ul id="bbp-search-results" class="forums bbp-search-results">

	<li class="bbp-header">
		<div class="bbp-search-author"><?php esc_html_e( 'نویسنده', 'hesabix2' ); ?></div>
		<div class="bbp-search-content"><?php esc_html_e( 'نتایج جستجو', 'hesabix2' ); ?></div>
	</li>

	<li class="bbp-body">

		<?php while ( bbp_search_results() ) : bbp_the_search_result(); ?>

			<?php bbp_get_template_part( 'loop', 'search-' . get_post_type() ); ?>

		<?php endwhile; ?>

	</li>

	<li class="bbp-footer">
		<div class="bbp-search-author"><?php esc_html_e( 'نویسنده', 'hesabix2' ); ?></div>
		<div class="bbp-search-content"><?php esc_html_e( 'نتایج جستجو', 'hesabix2' ); ?></div>
	</li>

</ul>

<?php do_action( 'bbp_template_after_search_results_loop' );
