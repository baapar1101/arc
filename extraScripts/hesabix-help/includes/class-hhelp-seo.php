<?php
/**
 * SEO breadcrumbs and document title.
 *
 * @package Hesabix_Help
 */

defined( 'ABSPATH' ) || exit;

/**
 * Class Hhelp_SEO
 */
class Hhelp_SEO {

	/**
	 * @var self|null
	 */
	private static $instance = null;

	/**
	 * @return self
	 */
	public static function instance() {
		if ( null === self::$instance ) {
			self::$instance = new self();
		}
		return self::$instance;
	}

	/**
	 * Constructor.
	 */
	private function __construct() {
		add_filter( 'hesabix2_seo_breadcrumb_items', array( $this, 'breadcrumbs' ), 5 );
		add_filter( 'document_title_parts', array( $this, 'title_parts' ), 20 );
		add_filter( 'pre_get_document_title', array( $this, 'document_title' ), 20 );
		add_filter( 'wpseo_title', array( $this, 'yoast_title' ), 20 );
		add_filter( 'wpseo_opengraph_title', array( $this, 'yoast_title' ), 20 );
		add_filter( 'post_type_archive_title', array( $this, 'archive_title' ), 10, 2 );
		add_action( 'wp_head', array( $this, 'schema' ), 20 );
		add_filter( 'wp_robots', array( $this, 'robots' ) );
	}

	/**
	 * @param array<string, bool|string> $robots Robots.
	 * @return array<string, bool|string>
	 */
	public function robots( $robots ) {
		if ( get_query_var( 'hhelp_search' ) ) {
			$robots['noindex'] = true;
			$robots['follow']  = true;
		}
		return $robots;
	}

	/**
	 * Full document title override when needed.
	 *
	 * @param string $title Title.
	 * @return string
	 */
	public function document_title( $title ) {
		$custom = $this->custom_title();
		return $custom ? $custom : $title;
	}

	/**
	 * @param string $title Yoast title.
	 * @return string
	 */
	public function yoast_title( $title ) {
		$custom = $this->custom_title();
		return $custom ? $custom : $title;
	}

	/**
	 * @return string
	 */
	private function custom_title() {
		$site = get_bloginfo( 'name' );
		if ( get_query_var( 'hhelp_search' ) ) {
			return __( 'جستجو در راهنما', 'hesabix-help' ) . ' - ' . $site;
		}
		if ( is_post_type_archive( HHELP_CPT ) ) {
			return __( 'راهنمای جامع حسابیکس', 'hesabix-help' ) . ' - ' . $site;
		}
		return '';
	}

	/**
	 * @param string $title Title.
	 * @param string $post_type Post type.
	 * @return string
	 */
	public function archive_title( $title, $post_type ) {
		if ( HHELP_CPT === $post_type ) {
			return __( 'راهنمای جامع حسابیکس', 'hesabix-help' );
		}
		return $title;
	}

	/**
	 * @param array<int, array<string, string>> $items Items.
	 * @return array<int, array<string, string>>
	 */
	public function breadcrumbs( $items ) {
		if ( ! hhelp_is_help() ) {
			return $items;
		}

		$items   = array();
		$items[] = array(
			'label' => __( 'صفحه اصلی', 'hesabix-help' ),
			'name'  => __( 'صفحه اصلی', 'hesabix-help' ),
			'url'   => home_url( '/' ),
		);
		$items[] = array(
			'label' => __( 'راهنمای جامع', 'hesabix-help' ),
			'name'  => __( 'راهنمای جامع', 'hesabix-help' ),
			'url'   => hhelp_hub_url(),
		);

		if ( get_query_var( 'hhelp_search' ) ) {
			$items[] = array(
				'label' => __( 'جستجو', 'hesabix-help' ),
				'name'  => __( 'جستجو', 'hesabix-help' ),
				'url'   => '',
			);
			return $items;
		}

		if ( is_singular( HHELP_CPT ) ) {
			$post = get_queried_object();
			if ( $post instanceof WP_Post ) {
				$ancestors = array_reverse( get_post_ancestors( $post ) );
				foreach ( $ancestors as $aid ) {
					$items[] = array(
						'label' => get_the_title( $aid ),
						'name'  => get_the_title( $aid ),
						'url'   => get_permalink( $aid ),
					);
				}
				$items[] = array(
					'label' => get_the_title( $post ),
					'name'  => get_the_title( $post ),
					'url'   => '',
				);
			}
		}

		return $items;
	}

	/**
	 * @param array<string, string> $parts Title parts.
	 * @return array<string, string>
	 */
	public function title_parts( $parts ) {
		if ( get_query_var( 'hhelp_search' ) ) {
			$parts['title'] = __( 'جستجو در راهنما', 'hesabix-help' );
		} elseif ( is_post_type_archive( HHELP_CPT ) ) {
			$parts['title'] = __( 'راهنمای جامع حسابیکس', 'hesabix-help' );
		}
		return $parts;
	}

	/**
	 * JSON-LD for lessons.
	 */
	public function schema() {
		if ( ! is_singular( HHELP_CPT ) ) {
			return;
		}
		$post = get_queried_object();
		if ( ! $post instanceof WP_Post ) {
			return;
		}

		$data = array(
			'@context'    => 'https://schema.org',
			'@type'       => 'TechArticle',
			'headline'    => get_the_title( $post ),
			'description' => get_the_excerpt( $post ),
			'url'         => get_permalink( $post ),
			'inLanguage'  => 'fa-IR',
			'isAccessibleForFree' => 'free' === hhelp_get_access( $post->ID ),
			'publisher'   => array(
				'@type' => 'Organization',
				'name'  => 'حسابیکس',
				'url'   => home_url( '/' ),
			),
		);

		$video = Hhelp_Meta::get_video( $post->ID );
		if ( 'none' !== $video['type'] && $video['embed_url'] && hhelp_user_can_view( $post->ID ) ) {
			$data['video'] = array(
				'@type' => 'VideoObject',
				'name'  => get_the_title( $post ),
				'embedUrl' => $video['embed_url'],
			);
			if ( $video['duration'] ) {
				$data['video']['description'] = $video['duration'];
			}
		}

		printf(
			'<script type="application/ld+json">%s</script>' . "\n",
			wp_json_encode( $data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES )
		);
	}
}
