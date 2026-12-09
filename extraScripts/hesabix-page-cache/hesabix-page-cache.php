<?php
/**
 * Plugin Name: Hesabix Page Cache
 * Description: Purges the anonymous HTML page cache when content changes. Does not cache shop, forums, or شبکه تأمین.
 *
 * @package Hesabix
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Directory used by advanced-cache.php.
 *
 * @return string
 */
function hesabix_page_cache_purge_dir() {
	if ( defined( 'HESABIX_PAGE_CACHE_DIR' ) && HESABIX_PAGE_CACHE_DIR ) {
		return rtrim( HESABIX_PAGE_CACHE_DIR, '/' );
	}
	return WP_CONTENT_DIR . '/cache/hesabix-page';
}

/**
 * Delete all cached HTML files.
 *
 * @return int Number of files removed.
 */
function hesabix_page_cache_purge_all() {
	$dir   = hesabix_page_cache_purge_dir();
	$count = 0;
	if ( ! is_dir( $dir ) ) {
		return 0;
	}
	$files = glob( $dir . '/*.html' );
	if ( ! is_array( $files ) ) {
		return 0;
	}
	foreach ( $files as $file ) {
		if ( is_file( $file ) && @unlink( $file ) ) { // phpcs:ignore WordPress.PHP.NoSilencedErrors.Discouraged
			$count++;
		}
	}
	return $count;
}

add_action( 'save_post', 'hesabix_page_cache_purge_all', 20 );
add_action( 'deleted_post', 'hesabix_page_cache_purge_all', 20 );
add_action( 'trashed_post', 'hesabix_page_cache_purge_all', 20 );
add_action( 'switch_theme', 'hesabix_page_cache_purge_all', 20 );
add_action( 'activated_plugin', 'hesabix_page_cache_purge_all', 20 );
add_action( 'deactivated_plugin', 'hesabix_page_cache_purge_all', 20 );
add_action( 'permalink_structure_changed', 'hesabix_page_cache_purge_all', 20 );
add_action( 'customize_save_after', 'hesabix_page_cache_purge_all', 20 );
add_action( 'wp_update_nav_menu', 'hesabix_page_cache_purge_all', 20 );
