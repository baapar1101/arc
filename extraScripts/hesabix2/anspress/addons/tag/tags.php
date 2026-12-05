<?php
/**
 * Tags page layout
 *
 * @link http://anspress.net
 * @since 1.0
 *
 * @package AnsPress
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

global $question_tags, $ap_max_num_pages;
?>

<div class="hesabix2-ap-tags-page max-w-7xl mx-auto">
	<section class="ap-hero-qa rounded-2xl mb-6 overflow-hidden px-4 sm:px-6 py-6">
		<a href="<?php echo esc_url( function_exists( 'hesabix2_anspress_base_url' ) ? hesabix2_anspress_base_url() : ap_get_link_to( '/' ) ); ?>" class="inline-flex items-center gap-2 text-slate-600 hover:text-brand-600 mb-3 text-sm font-medium">
			<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"></path></svg>
			<?php esc_html_e( 'بازگشت به انجمن', 'hesabix2' ); ?>
		</a>
		<h1 class="text-2xl sm:text-3xl font-extrabold text-slate-800 mb-1"><?php esc_html_e( 'تگ‌ها', 'anspress-question-answer' ); ?></h1>
		<p class="text-slate-600 mb-0"><?php esc_html_e( 'تمام تگ‌های موجود در سیستم پرسش و پاسخ', 'anspress-question-answer' ); ?></p>
	</section>

			<?php if ( empty( $question_tags ) || is_wp_error( $question_tags ) ) : ?>
				<div class="bg-white rounded-2xl shadow-sm p-12 text-center">
					<div class="max-w-md mx-auto">
						<svg class="w-16 h-16 text-gray-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z"></path>
						</svg>
						<h3 class="text-xl font-semibold text-slate-800 mb-2"><?php esc_html_e( 'تگی یافت نشد', 'anspress-question-answer' ); ?></h3>
						<p class="text-slate-600"><?php esc_html_e( 'هنوز تگی در سیستم ثبت نشده است.', 'anspress-question-answer' ); ?></p>
					</div>
				</div>
			<?php else : ?>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
					<?php foreach ( $question_tags as $question_tag ) : ?>
						<?php
						$tag_link = get_term_link( $question_tag, 'question_tag' );
						if ( is_wp_error( $tag_link ) ) {
							$tag_link = '#';
						}
						?>
						<div class="bg-white rounded-2xl shadow-sm overflow-hidden hover:shadow-md transition-all duration-300">
							<div class="p-6">
								<div class="flex items-start justify-between mb-4">
									<h3 class="text-lg font-semibold text-slate-800">
										<a href="<?php echo esc_url( $tag_link ); ?>" 
										   class="hover:text-brand-600 transition-colors duration-200">
											<?php echo esc_html( $question_tag->name ); ?>
										</a>
									</h3>
									<span class="inline-flex items-center px-3 py-1 bg-brand-500/15 text-brand-700 text-sm font-medium rounded-full">
										<?php echo esc_html( number_format_i18n( $question_tag->count ) ); ?>
									</span>
								</div>
								
								<?php if ( ! empty( $question_tag->description ) ) : ?>
									<p class="text-slate-600 mb-4 text-sm leading-relaxed">
										<?php echo esc_html( wp_trim_words( $question_tag->description, 20 ) ); ?>
									</p>
								<?php endif; ?>
								
								<div class="flex items-center justify-between">
									<a href="<?php echo esc_url( $tag_link ); ?>" 
									   class="inline-flex items-center px-4 py-2 bg-brand-500/15 text-blue-700 rounded-lg hover:bg-brand-500/10 transition-all duration-200 font-medium text-sm">
										<svg class="w-4 h-4 ml-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path>
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"></path>
										</svg>
										<?php esc_html_e( 'مشاهده سوالات', 'anspress-question-answer' ); ?>
									</a>
								</div>
							</div>
						</div>
					<?php endforeach; ?>
				</div>

				<!-- صفحه‌بندی -->
				<?php if ( isset( $ap_max_num_pages ) && $ap_max_num_pages > 1 ) : ?>
					<div class="mt-8">
						<?php
						$current_page = max( 1, get_query_var( 'paged' ) );
						$base_url     = ap_get_link_to( 'tags' );
						?>
						<nav class="flex justify-center" aria-label="<?php esc_attr_e( 'صفحه‌بندی تگ‌ها', 'anspress-question-answer' ); ?>">
							<div class="flex items-center space-x-2 space-x-reverse">
								<!-- دکمه صفحه قبل -->
								<?php if ( $current_page > 1 ) : ?>
									<?php
									$prev_url = add_query_arg(
										array(
											'paged'     => $current_page - 1,
											'ap_s'      => get_query_var( 'ap_s' ),
											'tags_order' => ap_get_current_list_filters( 'tags_order' ),
										),
										$base_url
									);
									?>
									<a href="<?php echo esc_url( $prev_url ); ?>" 
									   class="flex items-center space-x-2 space-x-reverse px-4 py-2 text-sm font-medium text-gray-500 bg-white border border-slate-200 rounded-lg hover:bg-light-50 hover:text-slate-700 transition-all duration-200">
										<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"></path>
										</svg>
										<span><?php esc_html_e( 'قبلی', 'anspress-question-answer' ); ?></span>
									</a>
								<?php endif; ?>

								<!-- شماره صفحات -->
								<div class="flex items-center space-x-1 space-x-reverse">
									<?php
									$start = max( 1, $current_page - 2 );
									$end   = min( $ap_max_num_pages, $current_page + 2 );

									for ( $i = $start; $i <= $end; $i++ ) :
										$page_url = add_query_arg(
											array(
												'paged'      => $i,
												'ap_s'       => get_query_var( 'ap_s' ),
												'tags_order' => ap_get_current_list_filters( 'tags_order' ),
											),
											$base_url
										);
										?>
										<?php if ( $i === $current_page ) : ?>
											<span class="px-4 py-2 text-sm font-medium text-inherit bg-brand-500 border border-blue-600 rounded-lg">
												<?php echo esc_html( $i ); ?>
											</span>
										<?php else : ?>
											<a href="<?php echo esc_url( $page_url ); ?>" 
											   class="px-4 py-2 text-sm font-medium text-gray-500 bg-white border border-slate-200 rounded-lg hover:bg-light-50 hover:text-slate-700 transition-all duration-200">
												<?php echo esc_html( $i ); ?>
											</a>
										<?php endif; ?>
									<?php endfor; ?>
								</div>

								<!-- دکمه صفحه بعد -->
								<?php if ( $current_page < $ap_max_num_pages ) : ?>
									<?php
									$next_url = add_query_arg(
										array(
											'paged'      => $current_page + 1,
											'ap_s'       => get_query_var( 'ap_s' ),
											'tags_order' => ap_get_current_list_filters( 'tags_order' ),
										),
										$base_url
									);
									?>
									<a href="<?php echo esc_url( $next_url ); ?>" 
									   class="flex items-center space-x-2 space-x-reverse px-4 py-2 text-sm font-medium text-gray-500 bg-white border border-slate-200 rounded-lg hover:bg-light-50 hover:text-slate-700 transition-all duration-200">
										<span><?php esc_html_e( 'بعدی', 'anspress-question-answer' ); ?></span>
										<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"></path>
										</svg>
									</a>
								<?php endif; ?>
							</div>
						</nav>
					</div>
				<?php endif; ?>
			<?php endif; ?>
</div>
