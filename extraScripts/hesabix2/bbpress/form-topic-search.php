<?php
/**
 * جستجوی موضوعات در پروفایل کاربر
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

if ( ! bbp_allow_search() ) {
	return;
}

?>

<div class="bbp-search-form hesabix2-bbp-inline-search">
	<form role="search" method="get" id="bbp-topic-search-form" class="hesabix2-bbp-search-form">
		<div class="hesabix2-bbp-search-form__row">
			<label class="screen-reader-text hidden" for="ts"><?php esc_html_e( 'جستجوی موضوعات:', 'hesabix2' ); ?></label>
			<input
				type="search"
				class="hesabix2-bbp-search-form__input"
				value="<?php bbp_search_terms(); ?>"
				name="ts"
				id="ts"
				placeholder="<?php esc_attr_e( 'جستجو در موضوعات…', 'hesabix2' ); ?>"
			/>
			<button class="button hesabix2-bbp-search-form__submit" type="submit" id="bbp_search_submit">
				<?php esc_html_e( 'جستجو', 'hesabix2' ); ?>
			</button>
		</div>
	</form>
</div>
