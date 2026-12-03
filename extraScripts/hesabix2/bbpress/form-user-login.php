<?php
/**
 * فراخوان ورود — هدایت به صفحات احراز هویت Hesabix2
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

$login_url    = function_exists( 'hesabix2_bbpress_login_url' ) ? hesabix2_bbpress_login_url() : wp_login_url();
$register_url = function_exists( 'hesabix2_bbpress_register_url' ) ? hesabix2_bbpress_register_url() : wp_registration_url();

?>

<div class="hesabix2-bbp-auth-prompt hesabix2-bbp-auth-prompt--inline">
	<p class="hesabix2-bbp-auth-prompt__text"><?php esc_html_e( 'برای شرکت در گفتگو وارد شوید.', 'hesabix2' ); ?></p>
	<div class="hesabix2-bbp-auth-prompt__actions">
		<?php if ( $login_url ) : ?>
		<a class="hesabix2-bbp-auth-prompt__btn" href="<?php echo esc_url( $login_url ); ?>"><?php esc_html_e( 'ورود', 'hesabix2' ); ?></a>
		<?php endif; ?>
		<?php if ( $register_url ) : ?>
		<a class="hesabix2-bbp-auth-prompt__btn hesabix2-bbp-auth-prompt__btn--secondary" href="<?php echo esc_url( $register_url ); ?>"><?php esc_html_e( 'ثبت‌نام', 'hesabix2' ); ?></a>
		<?php endif; ?>
	</div>
</div>
