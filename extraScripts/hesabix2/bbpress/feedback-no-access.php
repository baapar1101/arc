<?php
/**
 * عدم دسترسی به انجمن
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

?>

<div id="forum-private" class="bbp-forum-content hesabix2-bbp-private">
	<div class="bbp-template-notice info">
		<ul>
			<li><?php esc_html_e( 'شما اجازهٔ مشاهدهٔ این انجمن را ندارید.', 'hesabix2' ); ?></li>
		</ul>
	</div>
	<?php if ( ! is_user_logged_in() ) : ?>
		<?php bbp_get_template_part( 'form', 'user-login' ); ?>
	<?php endif; ?>
</div>
