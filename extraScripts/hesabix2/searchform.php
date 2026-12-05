<?php
/**
 * فرم جستجو — طرح hesabix2
 *
 * @package Hesabix2
 */
?>
<form role="search" method="get" class="hesabix2-search-form flex flex-wrap gap-2 justify-center max-w-md mx-auto" action="<?php echo esc_url(home_url('/')); ?>">
	<label for="hesabix2-search-field" class="sr-only"><?php esc_html_e('جستجو', 'hesabix2'); ?></label>
	<input type="search" id="hesabix2-search-field" class="flex-1 min-w-0 px-4 py-3 rounded-xl border border-slate-200 bg-white text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500 transition" placeholder="<?php esc_attr_e('عبارت جستجو...', 'hesabix2'); ?>" value="<?php echo get_search_query(); ?>" name="s" aria-label="<?php esc_attr_e('جستجو', 'hesabix2'); ?>">
	<button type="submit" class="inline-flex items-center justify-center gap-2 bg-brand-500 hover:bg-brand-600 text-white font-medium px-5 py-3 rounded-xl transition whitespace-nowrap">
		<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
			<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
		</svg>
		<?php esc_html_e('جستجو', 'hesabix2'); ?>
	</button>
</form>
