<?php
/**
 * نتیجهٔ جستجو — انجمن
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

?>

<div class="hesabix2-bbp-post hesabix2-bbp-post--search">

	<div class="bbp-forum-header">
		<div class="bbp-meta">
			<span class="bbp-forum-post-date"><?php
				printf(
					/* translators: %s: last active time */
					esc_html__( 'آخرین فعالیت %s', 'hesabix2' ),
					esc_html( bbp_get_forum_last_active_time() )
				);
			?></span>
			<a href="<?php bbp_forum_permalink(); ?>" class="bbp-forum-permalink">#<?php bbp_forum_id(); ?></a>
		</div>
		<div class="bbp-forum-title">
			<?php do_action( 'bbp_theme_before_forum_title' ); ?>
			<h3 class="hesabix2-bbp-search-hit-title">
				<?php esc_html_e( 'انجمن:', 'hesabix2' ); ?>
				<a href="<?php bbp_forum_permalink(); ?>"><?php bbp_forum_title(); ?></a>
			</h3>
			<?php do_action( 'bbp_theme_after_forum_title' ); ?>
		</div>
	</div>

	<div id="post-<?php bbp_forum_id(); ?>" <?php bbp_forum_class(); ?>>
		<div class="bbp-forum-content">
			<?php do_action( 'bbp_theme_before_forum_content' ); ?>
			<?php bbp_forum_content(); ?>
			<?php do_action( 'bbp_theme_after_forum_content' ); ?>
		</div>
	</div>

</div>
