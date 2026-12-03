<?php
/**
 * سربرگ آرشیو محصول — Hesabix2
 *
 * @see     https://docs.woocommerce.com/document/template-structure/
 * @package Hesabix2
 * @version 8.6.0
 */

defined( 'ABSPATH' ) || exit;

$archive_title = function_exists( 'woocommerce_page_title' ) ? woocommerce_page_title( false ) : '';
?>
<header class="woocommerce-products-header hesabix-wc-products-header">
	<?php if ( apply_filters( 'woocommerce_show_page_title', true ) && '' !== $archive_title ) : ?>
		<h1 class="woocommerce-products-header__title page-title"><?php echo esc_html( $archive_title ); ?></h1>
	<?php endif; ?>

	<?php
	/**
	 * Hook: woocommerce_archive_description.
	 *
	 * @hooked woocommerce_taxonomy_archive_description - 10
	 * @hooked woocommerce_product_archive_description - 10
	 */
	do_action( 'woocommerce_archive_description' );
	?>
</header>
