<?php
/**
 * لیست دسته‌بندی‌ها — طرح hesabix2
 *
 * @package Hesabix2
 * @subpackage AnsPress
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

global $question_categories;
$base = function_exists( 'hesabix2_anspress_base_url' ) ? hesabix2_anspress_base_url() : ap_get_link_to( '/' );
?>

<section class="ap-hero-qa rounded-2xl mb-6 overflow-hidden px-4 sm:px-6 py-6">
	<a href="<?php echo esc_url( $base ); ?>" class="inline-flex items-center gap-2 text-slate-600 hover:text-brand-600 mb-3 text-sm font-medium">
		<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"></path></svg>
		<?php esc_html_e( 'بازگشت به انجمن', 'hesabix2' ); ?>
	</a>
	<h1 class="text-2xl font-extrabold text-slate-800 mb-1"><?php esc_html_e( 'دسته‌بندی‌ها', 'anspress-question-answer' ); ?></h1>
	<p class="text-slate-600 mb-0"><?php esc_html_e( 'مرور سوالات بر اساس دسته', 'hesabix2' ); ?></p>
</section>

<?php if ( empty( $question_categories ) || is_wp_error( $question_categories ) ) : ?>
	<div class="ap-empty bg-white rounded-2xl border border-slate-100 p-8 text-center text-slate-600">
		<?php esc_html_e( 'دسته‌بندی‌ای ثبت نشده است.', 'hesabix2' ); ?>
	</div>
<?php else : ?>
	<div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
		<?php foreach ( $question_categories as $cat ) : ?>
			<?php
			$link = get_term_link( $cat, 'question_category' );
			if ( is_wp_error( $link ) ) {
				continue;
			}
			?>
			<a href="<?php echo esc_url( $link ); ?>" class="ap-card-qa block bg-white rounded-2xl border border-slate-100 p-5 hover:border-brand-400 transition no-underline">
				<h3 class="text-lg font-semibold text-slate-800 mb-1"><?php echo esc_html( $cat->name ); ?></h3>
				<p class="text-sm text-slate-500 mb-0"><?php printf( esc_html__( '%s سوال', 'hesabix2' ), esc_html( number_format_i18n( $cat->count ) ) ); ?></p>
			</a>
		<?php endforeach; ?>
	</div>
<?php endif; ?>
