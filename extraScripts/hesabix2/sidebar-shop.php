<?php
/**
 * نوار کناری ویجت فروشگاه (فراخوان از WooCommerce یا قالب).
 *
 * @package Hesabix2
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

if ( ! is_active_sidebar( 'hesabix2-shop-sidebar' ) ) {
	return;
}

dynamic_sidebar( 'hesabix2-shop-sidebar' );
