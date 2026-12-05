<?php
/**
 * کارت فشردهٔ پیشنهاد محصول در سبد خالی — Hesabix2
 *
 * @package Hesabix2
 */

defined( 'ABSPATH' ) || exit;

global $product;

if ( ! is_a( $product, WC_Product::class ) || ! $product->is_visible() ) {
	return;
}

$permalink = $product->get_permalink();
$image_id  = $product->get_image_id();
?>
<li <?php wc_product_class( 'hesabix-wc-cart-suggest-card', $product ); ?>>
	<a href="<?php echo esc_url( $permalink ); ?>" class="hesabix-wc-cart-suggest-card__media">
		<?php
		if ( $image_id ) {
			echo wp_get_attachment_image(
				$image_id,
				'woocommerce_thumbnail',
				false,
				array(
					'class'   => 'hesabix-wc-cart-suggest-card__img',
					'alt'     => $product->get_name(),
					'loading' => 'lazy',
					'decoding'=> 'async',
				)
			);
		} else {
			echo wc_placeholder_img(
				'woocommerce_thumbnail',
				array(
					'class' => 'hesabix-wc-cart-suggest-card__img',
					'alt'   => $product->get_name(),
				)
			);
		}
		?>
	</a>
	<div class="hesabix-wc-cart-suggest-card__body">
		<a href="<?php echo esc_url( $permalink ); ?>" class="hesabix-wc-cart-suggest-card__title">
			<?php echo esc_html( $product->get_name() ); ?>
		</a>
		<div class="hesabix-wc-cart-suggest-card__price">
			<?php echo wp_kses_post( $product->get_price_html() ); ?>
		</div>
		<?php
		woocommerce_template_loop_add_to_cart(
			array(
				'class' => 'hesabix-wc-cart-suggest-card__cta button add_to_cart_button',
				'label' => __( 'افزودن', 'hesabix2' ),
			)
		);
		?>
	</div>
</li>
