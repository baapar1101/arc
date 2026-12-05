<?php
/**
 * پیام «سفارش دریافت شد» — Hesabix2
 *
 * @see https://woocommerce.com/document/template-structure/
 * @package Hesabix2
 * @version 8.8.0
 *
 * @var WC_Order|false $order
 */

defined( 'ABSPATH' ) || exit;
?>

<div class="hesabix-wc-order-received-banner woocommerce-notice woocommerce-notice--success woocommerce-thankyou-order-received" role="status">
	<?php
	$message = apply_filters(
		'woocommerce_thankyou_order_received_text',
		esc_html__( 'سپاس؛ سفارش شما ثبت شد.', 'hesabix2' ),
		$order
	);

	// phpcs:ignore WordPress.Security.EscapeOutput.OutputNotEscaped
	echo $message;
	?>
</div>
