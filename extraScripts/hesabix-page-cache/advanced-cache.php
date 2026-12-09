<?php
/**
 * Full-page cache for anonymous GET HTML on hesabix.ir.
 *
 * Skips shop, cart, forums, شبکه تأمین, auth, REST, and anyone with
 * WooCommerce or login cookies so those flows stay dynamic.
 *
 * Loaded by WordPress when WP_CACHE is true. Keep this file free of WP APIs.
 *
 * @package Hesabix
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

if ( defined( 'WP_INSTALLING' ) && WP_INSTALLING ) {
	return;
}

if ( defined( 'HESABIX_PAGE_CACHE_SKIP' ) && HESABIX_PAGE_CACHE_SKIP ) {
	return;
}

hesabix_page_cache_bootstrap();

/**
 * Entry point.
 */
function hesabix_page_cache_bootstrap() {
	if ( ! hesabix_page_cache_request_is_cacheable() ) {
		return;
	}

	$file = hesabix_page_cache_file_path();
	if ( $file && is_readable( $file ) ) {
		$created = (int) filemtime( $file );
		if ( $created > 0 && ( time() - $created ) < hesabix_page_cache_ttl() ) {
			hesabix_page_cache_serve( $file, $created );
			exit;
		}
	}

	ob_start( 'hesabix_page_cache_shutdown' );
}

/**
 * @return int
 */
function hesabix_page_cache_ttl() {
	return 600;
}

/**
 * @return string
 */
function hesabix_page_cache_dir() {
	$dir = WP_CONTENT_DIR . '/cache/hesabix-page';
	if ( defined( 'HESABIX_PAGE_CACHE_DIR' ) && HESABIX_PAGE_CACHE_DIR ) {
		$dir = HESABIX_PAGE_CACHE_DIR;
	}
	return $dir;
}

/**
 * @return bool
 */
function hesabix_page_cache_request_is_cacheable() {
	if ( ! empty( $_POST ) ) { // phpcs:ignore WordPress.Security.NonceVerification.Missing
		return false;
	}

	$method = isset( $_SERVER['REQUEST_METHOD'] ) ? strtoupper( (string) $_SERVER['REQUEST_METHOD'] ) : 'GET';
	if ( 'GET' !== $method && 'HEAD' !== $method ) {
		return false;
	}

	$host = isset( $_SERVER['HTTP_HOST'] ) ? strtolower( (string) $_SERVER['HTTP_HOST'] ) : '';
	$host = preg_replace( '/:\d+$/', '', $host );
	if ( 'hesabix.ir' !== $host ) {
		return false;
	}

	$uri  = isset( $_SERVER['REQUEST_URI'] ) ? (string) $_SERVER['REQUEST_URI'] : '/';
	$path = (string) parse_url( $uri, PHP_URL_PATH );
	if ( '' === $path ) {
		$path = '/';
	}
	$path = rawurldecode( $path );

	if ( isset( $_GET['hesabix_nocache'] ) || isset( $_GET['preview'] ) || isset( $_GET['s'] ) || isset( $_GET['add-to-cart'] ) || isset( $_GET['wc-ajax'] ) ) { // phpcs:ignore WordPress.Security.NonceVerification.Recommended
		return false;
	}

	$query = (string) parse_url( $uri, PHP_URL_QUERY );
	if ( '' !== $query ) {
		parse_str( $query, $qs );
		foreach ( array_keys( (array) $qs ) as $key ) {
			if ( preg_match( '/^(utm_|fbclid|gclid|yclid|mc_|gbraid|wbraid)/i', (string) $key ) ) {
				continue;
			}
			return false;
		}
	}

	$skip_prefixes = array(
		'/wp-admin',
		'/wp-login.php',
		'/wp-cron.php',
		'/wp-json',
		'/xmlrpc.php',
		'/wp-signup.php',
		'/wp-register.php',
		'/cart',
		'/checkout',
		'/my-account',
		'/shop',
		'/product',
		'/product-category',
		'/product-tag',
		'/forums',
		'/forum',
		'/topic',
		'/reply',
		'/tamin',
		'/portal',
		'/contact',
		'/tamas',
		'/wc-api',
		'/feed',
		'/comments/feed',
	);

	$path_slash = trailingslashit_path( $path );
	foreach ( $skip_prefixes as $prefix ) {
		if ( 0 === strpos( $path_slash, trailingslashit_path( $prefix ) ) || $path === $prefix ) {
			return false;
		}
	}

	if ( false !== strpos( $path, 'انجمن' ) ) {
		return false;
	}

	$cookie = isset( $_SERVER['HTTP_COOKIE'] ) ? (string) $_SERVER['HTTP_COOKIE'] : '';
	if ( '' !== $cookie && preg_match( '/(?:wordpress_logged_in_|wp-postpass_|comment_author_|woocommerce_|wp_woocommerce_session_|PHPSESSID=|wordpress_sec_)/', $cookie ) ) {
		return false;
	}

	if ( ! empty( $_SERVER['HTTP_AUTHORIZATION'] ) ) {
		return false;
	}

	$disable = hesabix_page_cache_dir() . '/disabled';
	if ( is_file( $disable ) ) {
		return false;
	}

	return true;
}

/**
 * @param string $path Path.
 * @return string
 */
function trailingslashit_path( $path ) {
	return '/' === substr( $path, -1 ) ? $path : $path . '/';
}

/**
 * @return string
 */
function hesabix_page_cache_file_path() {
	$host = isset( $_SERVER['HTTP_HOST'] ) ? strtolower( (string) $_SERVER['HTTP_HOST'] ) : 'hesabix.ir';
	$host = preg_replace( '/:\d+$/', '', $host );
	$uri  = isset( $_SERVER['REQUEST_URI'] ) ? (string) $_SERVER['REQUEST_URI'] : '/';
	$path = (string) parse_url( $uri, PHP_URL_PATH );
	if ( '' === $path ) {
		$path = '/';
	}
	if ( '/' !== substr( $path, -1 ) && ! preg_match( '/\.[a-z0-9]{1,8}$/i', $path ) ) {
		$path .= '/';
	}
	$key = md5( $host . $path );
	return rtrim( hesabix_page_cache_dir(), '/' ) . '/' . $key . '.html';
}

/**
 * @param string $file    Cache file.
 * @param int    $created Unix mtime.
 */
function hesabix_page_cache_serve( $file, $created ) {
	if ( ! headers_sent() ) {
		header( 'Content-Type: text/html; charset=UTF-8' );
		header( 'X-Hesabix-Cache: HIT' );
		header( 'X-Hesabix-Cache-Age: ' . max( 0, time() - $created ) );
		header( 'Cache-Control: public, max-age=30' );
		header( 'Vary: Accept-Encoding, Cookie' );
	}
	if ( isset( $_SERVER['REQUEST_METHOD'] ) && 'HEAD' === strtoupper( (string) $_SERVER['REQUEST_METHOD'] ) ) {
		return;
	}
	readfile( $file );
}

/**
 * @param string $html Buffered HTML.
 * @return string
 */
function hesabix_page_cache_shutdown( $html ) {
	if ( ! is_string( $html ) || strlen( $html ) < 512 ) {
		return $html;
	}

	$code = http_response_code();
	if ( 200 !== $code && false !== $code ) {
		return $html;
	}

	if ( ! hesabix_page_cache_request_is_cacheable() ) {
		return $html;
	}

	if ( function_exists( 'headers_list' ) ) {
		foreach ( headers_list() as $header ) {
			if ( stripos( $header, 'Set-Cookie:' ) === 0 ) {
				return $html;
			}
			if ( stripos( $header, 'Location:' ) === 0 ) {
				return $html;
			}
		}
	}

	if ( false === stripos( $html, '<html' ) ) {
		return $html;
	}

	$dir = hesabix_page_cache_dir();
	if ( ! is_dir( $dir ) ) {
		if ( ! @mkdir( $dir, 0775, true ) && ! is_dir( $dir ) ) { // phpcs:ignore WordPress.PHP.NoSilencedErrors.Discouraged
			return $html;
		}
	}

	$file = hesabix_page_cache_file_path();
	if ( ! $file ) {
		return $html;
	}

	$stamp  = '<!-- hesabix-page-cache ' . gmdate( 'c' ) . " -->\n";
	$stored = $html;
	if ( false === strpos( $html, 'hesabix-page-cache' ) ) {
		$stored = $html . "\n" . $stamp;
	}

	$tmp = $file . '.' . uniqid( 'tmp', true );
	if ( false === @file_put_contents( $tmp, $stored, LOCK_EX ) ) { // phpcs:ignore WordPress.PHP.NoSilencedErrors.Discouraged
		return $html;
	}
	@rename( $tmp, $file ); // phpcs:ignore WordPress.PHP.NoSilencedErrors.Discouraged

	if ( ! headers_sent() ) {
		header( 'X-Hesabix-Cache: MISS' );
	}

	return $html;
}
