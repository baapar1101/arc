<?php
/**
 * حلقهٔ پاسخ‌ها — عناوین فارسی
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

do_action( 'bbp_template_before_replies_loop' ); ?>

<ul id="topic-<?php bbp_topic_id(); ?>-replies" class="forums bbp-replies">

	<li class="bbp-header">
		<div class="bbp-reply-author"><?php esc_html_e( 'نویسنده', 'hesabix2' ); ?></div>
		<div class="bbp-reply-content"><?php
			bbp_show_lead_topic()
				? esc_html_e( 'پاسخ‌ها', 'hesabix2' )
				: esc_html_e( 'نوشته‌ها', 'hesabix2' );
		?></div>
	</li>

	<li class="bbp-body">

		<?php if ( bbp_thread_replies() ) : ?>

			<?php bbp_list_replies(); ?>

		<?php else : ?>

			<?php while ( bbp_replies() ) : bbp_the_reply(); ?>

				<?php bbp_get_template_part( 'loop', 'single-reply' ); ?>

			<?php endwhile; ?>

		<?php endif; ?>

	</li>

	<li class="bbp-footer">
		<div class="bbp-reply-author"><?php esc_html_e( 'نویسنده', 'hesabix2' ); ?></div>
		<div class="bbp-reply-content"><?php
			bbp_show_lead_topic()
				? esc_html_e( 'پاسخ‌ها', 'hesabix2' )
				: esc_html_e( 'نوشته‌ها', 'hesabix2' );
		?></div>
	</li>

</ul>

<?php do_action( 'bbp_template_after_replies_loop' );
