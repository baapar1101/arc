<?php
/**
 * نتایج جستجوی انجمن — Hesabix2
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

?>

<div id="bbpress-forums" class="bbpress-wrapper">

	<?php bbp_set_query_name( bbp_get_search_rewrite_id() ); ?>

	<?php do_action( 'bbp_template_before_search' ); ?>

	<?php if ( bbp_has_search_results() ) : ?>

		<?php bbp_get_template_part( 'pagination', 'search' ); ?>

		<?php bbp_get_template_part( 'loop', 'search' ); ?>

		<?php bbp_get_template_part( 'pagination', 'search' ); ?>

	<?php else : ?>

		<?php bbp_get_template_part( 'feedback', 'no-search' ); ?>

	<?php endif; ?>

	<?php do_action( 'bbp_template_after_search' ); ?>

</div>
