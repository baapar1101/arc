<?php
/**
 * آرشیو فروشگاه — Hesabix2
 *
 * @see     https://woocommerce.com/document/template-structure/
 * @package Hesabix2
 * @version 8.6.0
 */

defined( 'ABSPATH' ) || exit;

if ( function_exists( 'hesabix2_wc_is_main_shop_page' ) && hesabix2_wc_is_main_shop_page() ) {
	hesabix2_wc_render_shop_hero();
	hesabix2_wc_render_shop_category_cards();
}

/**
 * Hook: woocommerce_before_main_content.
 */
do_action( 'woocommerce_before_main_content' );

if ( ! function_exists( 'hesabix2_wc_shop_has_archive_intro' ) || hesabix2_wc_shop_has_archive_intro() ) {
	/**
	 * Hook: woocommerce_shop_loop_header.
	 *
	 * @hooked woocommerce_product_taxonomy_archive_header - 10
	 */
	do_action( 'woocommerce_shop_loop_header' );
}

if ( function_exists( 'hesabix2_wc_is_main_shop_page' ) && hesabix2_wc_is_main_shop_page() ) {
	hesabix2_wc_render_shop_platform_products();
}

if (
	function_exists( 'hesabix2_wc_is_main_shop_page' )
	&& hesabix2_wc_is_main_shop_page()
	&& function_exists( 'hesabix2_wc_is_sparse_catalog' )
	&& hesabix2_wc_is_sparse_catalog()
) {
	hesabix2_wc_render_sparse_catalog_notice();
}

if ( woocommerce_product_loop() ) {

	/**
	 * Hook: woocommerce_before_shop_loop.
	 *
	 * @hooked woocommerce_output_all_notices - 10
	 * @hooked hesabix2_wc_shop_toolbar_open - 12
	 * @hooked hesabix2_wc_shop_toolbar_search - 14
	 * @hooked woocommerce_result_count - 20
	 * @hooked woocommerce_catalog_ordering - 30
	 * @hooked hesabix2_wc_shop_toolbar_close - 35
	 */
	do_action( 'woocommerce_before_shop_loop' );

	woocommerce_product_loop_start();

	if ( wc_get_loop_prop( 'total' ) ) {
		while ( have_posts() ) {
			the_post();

			/**
			 * Hook: woocommerce_shop_loop.
			 */
			do_action( 'woocommerce_shop_loop' );

			wc_get_template_part( 'content', 'product' );
		}
	}

	woocommerce_product_loop_end();

	/**
	 * Hook: woocommerce_after_shop_loop.
	 *
	 * @hooked woocommerce_pagination - 10
	 */
	do_action( 'woocommerce_after_shop_loop' );
} else {
	/**
	 * Hook: woocommerce_no_products_found.
	 *
	 * @hooked wc_no_products_found - 10
	 */
	do_action( 'woocommerce_no_products_found' );
}

if ( function_exists( 'hesabix2_wc_is_main_shop_page' ) && hesabix2_wc_is_main_shop_page() ) {
	hesabix2_wc_render_shop_trust_blocks();
}

/**
 * Hook: woocommerce_after_main_content.
 */
do_action( 'woocommerce_after_main_content' );
