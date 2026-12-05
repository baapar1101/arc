<?php
/**
 * فرم ورود/ثبت‌نام — طرح hesabix2
 *
 * @package Hesabix2
 * @subpackage AnsPress
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

$redirect = get_the_permalink();
if ( function_exists( 'ap_get_link_to' ) && function_exists( 'is_anspress' ) && is_anspress() ) {
	$redirect = ap_get_link_to( '/' );
}
$login_url = function_exists( 'hesabix2_anspress_login_url' ) ? hesabix2_anspress_login_url( $redirect ) : wp_login_url( $redirect );
$register_url = function_exists( 'hesabix2_anspress_register_url' ) ? hesabix2_anspress_register_url() : wp_registration_url();
?>

<?php if ( ! is_user_logged_in() ) : ?>
	<div class="ap-login hesabix2-ap-login mt-6 p-6 ap-filters-bar rounded-2xl">
		<p class="text-slate-600 text-sm mb-4"><?php esc_html_e( 'برای ثبت پاسخ یا پرسیدن سوال وارد شوید.', 'anspress-question-answer' ); ?></p>
		<?php do_action( 'wordpress_social_login' ); ?>
		<div class="ap-login-buttons flex flex-wrap items-center gap-3">
			<?php if ( get_option( 'users_can_register' ) ) : ?>
				<a href="<?php echo esc_url( $register_url ); ?>" class="text-brand-600 hover:text-brand-700 font-medium transition-colors"><?php esc_html_e( 'ثبت‌نام', 'anspress-question-answer' ); ?></a>
				<span class="text-slate-400"><?php esc_html_e( 'یا', 'anspress-question-answer' ); ?></span>
			<?php endif; ?>
			<a href="<?php echo esc_url( $login_url ); ?>" class="inline-flex items-center gap-2 bg-brand-500 hover:bg-brand-600 text-white px-5 py-2.5 rounded-xl font-semibold shadow-md transition-all"><?php esc_html_e( 'ورود', 'anspress-question-answer' ); ?></a>
		</div>
	</div>
<?php endif; ?>
