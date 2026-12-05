<?php
/**
 * صفحه ۴۰۴ AnsPress — طرح hesabix2
 *
 * @package Hesabix2
 * @subpackage AnsPress
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}
?>
<div class="ap-not-found hesabix2-ap-404 text-center py-16 px-6">
	<div class="max-w-md mx-auto">
		<div class="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-slate-100 text-slate-400 mb-6">
			<svg class="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
		</div>
		<h1 class="text-2xl font-bold text-slate-800 mb-2"><?php esc_html_e( 'خطای ۴۰۴', 'anspress-question-answer' ); ?></h1>
		<p class="text-slate-600 mb-6"><?php esc_html_e( 'صفحه مورد نظر یافت نشد.', 'anspress-question-answer' ); ?></p>
		<a href="<?php echo esc_url( ap_get_link_to( '/' ) ); ?>" class="inline-flex items-center gap-2 bg-brand-500 hover:bg-brand-600 text-white px-6 py-3.5 rounded-xl font-semibold shadow-md hover:shadow-lg transition-all">
			<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"></path></svg>
			<?php esc_html_e( 'بازگشت به لیست سوالات', 'anspress-question-answer' ); ?>
		</a>
	</div>
</div>
