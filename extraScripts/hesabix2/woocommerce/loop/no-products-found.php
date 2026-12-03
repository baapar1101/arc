<?php
/**
 * بدون محصول — Hesabix2
 *
 * @see https://woocommerce.com/document/template-structure/
 * @package Hesabix2
 * @version 7.8.0
 */

defined( 'ABSPATH' ) || exit;

$shop_url = function_exists( 'hesabix2_wc_shop_url' ) ? hesabix2_wc_shop_url() : home_url( '/shop/' );
?>

<div class="woocommerce-no-products-found hesabix-wc-empty-state">
	<div class="hesabix-wc-empty-state__inner">
		<p class="hesabix-wc-empty-state__message">
			<?php esc_html_e( 'محصولی با این مشخصات پیدا نشد.', 'hesabix2' ); ?>
		</p>
		<a href="<?php echo esc_url( $shop_url ); ?>" class="button hesabix-wc-empty-state__cta">
			<?php esc_html_e( 'بازگشت به فروشگاه', 'hesabix2' ); ?>
		</a>
	</div>
</div>
