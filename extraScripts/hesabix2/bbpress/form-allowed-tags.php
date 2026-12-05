<?php
/**
 * برچسب‌های HTML مجاز
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

if ( ! ( bbp_use_wp_editor() || current_user_can( 'unfiltered_html' ) ) ) :
	?>

	<p class="form-allowed-tags">
		<label><?php
			printf(
				/* translators: %s: HTML abbreviation */
				esc_html__( 'می‌توانید از این برچسب‌ها و ویژگی‌های %s استفاده کنید:', 'hesabix2' ),
				'<abbr title="HyperText Markup Language">HTML</abbr>'
			);
		?></label><br />
		<code><?php bbp_allowed_tags(); ?></code>
	</p>

	<?php
endif;
