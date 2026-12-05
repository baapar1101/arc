<?php
/**
 * ایجاد / ویرایش موضوع
 *
 * @package Hesabix2
 * @subpackage bbPress
 */

defined( 'ABSPATH' ) || exit;

if ( ! bbp_is_single_forum() ) :
	?>
<div id="bbpress-forums" class="bbpress-wrapper">
	<?php
endif;

if ( bbp_is_topic_edit() ) :
	bbp_topic_tag_list();
	bbp_single_topic_description( array( 'topic_id' => bbp_get_topic_id() ) );
	bbp_get_template_part( 'alert', 'topic-lock' );
endif;

if ( bbp_current_user_can_access_create_topic_form() ) :
	?>

	<div id="new-topic-<?php bbp_topic_id(); ?>" class="bbp-topic-form">

		<form id="new-post" name="new-post" method="post" enctype="multipart/form-data">

			<?php do_action( 'bbp_theme_before_topic_form' ); ?>

			<fieldset class="bbp-form">
				<legend>
					<?php
					if ( bbp_is_topic_edit() ) :
						printf(
							/* translators: %s: topic title */
							esc_html__( 'ویرایش «%s»', 'hesabix2' ),
							esc_html( bbp_get_topic_title() )
						);
					elseif ( bbp_is_single_forum() && bbp_get_forum_title() ) :
						printf(
							/* translators: %s: forum title */
							esc_html__( 'موضوع جدید در «%s»', 'hesabix2' ),
							esc_html( bbp_get_forum_title() )
						);
					else :
						esc_html_e( 'موضوع جدید', 'hesabix2' );
					endif;
					?>
				</legend>

				<?php do_action( 'bbp_theme_before_topic_form_notices' ); ?>

				<?php if ( ! bbp_is_topic_edit() && bbp_is_forum_closed() ) : ?>
				<div class="bbp-template-notice">
					<ul>
						<li><?php esc_html_e( 'این انجمن برای موضوعات جدید بسته است، اما همچنان می‌توانید موضوع ایجاد کنید.', 'hesabix2' ); ?></li>
					</ul>
				</div>
				<?php endif; ?>

				<?php if ( current_user_can( 'unfiltered_html' ) ) : ?>
				<div class="bbp-template-notice info">
					<ul>
						<li><?php esc_html_e( 'حساب شما اجازهٔ ارسال محتوای HTML بدون فیلتر را دارد.', 'hesabix2' ); ?></li>
					</ul>
				</div>
				<?php endif; ?>

				<?php do_action( 'bbp_template_notices' ); ?>

				<div class="hesabix2-bbp-form-fields">

					<?php bbp_get_template_part( 'form', 'anonymous' ); ?>
					<?php do_action( 'bbp_theme_before_topic_form_title' ); ?>

					<p>
						<label for="bbp_topic_title"><?php
							printf(
								/* translators: %d: max title length */
								esc_html__( 'عنوان موضوع (حداکثر %d کاراکتر):', 'hesabix2' ),
								(int) bbp_get_title_max_length()
							);
						?></label>
						<input type="text" id="bbp_topic_title" value="<?php bbp_form_topic_title(); ?>" name="bbp_topic_title" maxlength="<?php bbp_title_max_length(); ?>" />
					</p>

					<?php do_action( 'bbp_theme_after_topic_form_title' ); ?>
					<?php do_action( 'bbp_theme_before_topic_form_content' ); ?>
					<?php bbp_the_content( array( 'context' => 'topic' ) ); ?>
					<?php do_action( 'bbp_theme_after_topic_form_content' ); ?>
					<?php bbp_get_template_part( 'form', 'allowed-tags' ); ?>

					<?php if ( bbp_allow_topic_tags() && current_user_can( 'assign_topic_tags', bbp_get_topic_id() ) ) : ?>
						<?php do_action( 'bbp_theme_before_topic_form_tags' ); ?>
						<p>
							<label for="bbp_topic_tags"><?php esc_html_e( 'برچسب‌های موضوع:', 'hesabix2' ); ?></label>
							<input type="text" value="<?php bbp_form_topic_tags(); ?>" name="bbp_topic_tags" id="bbp_topic_tags" <?php disabled( bbp_is_topic_spam() ); ?> />
						</p>
						<?php do_action( 'bbp_theme_after_topic_form_tags' ); ?>
					<?php endif; ?>

					<?php if ( ! bbp_is_single_forum() ) : ?>
						<?php do_action( 'bbp_theme_before_topic_form_forum' ); ?>
						<p>
							<label for="bbp_forum_id"><?php esc_html_e( 'انجمن:', 'hesabix2' ); ?></label>
							<?php
							bbp_dropdown(
								array(
									'show_none' => esc_html__( '— بدون انجمن —', 'hesabix2' ),
									'selected'  => bbp_get_form_topic_forum(),
								)
							);
							?>
						</p>
						<?php do_action( 'bbp_theme_after_topic_form_forum' ); ?>
					<?php endif; ?>

					<?php if ( current_user_can( 'moderate', bbp_get_topic_id() ) ) : ?>
						<?php do_action( 'bbp_theme_before_topic_form_type' ); ?>
						<p>
							<label for="bbp_stick_topic"><?php esc_html_e( 'نوع موضوع:', 'hesabix2' ); ?></label>
							<?php bbp_form_topic_type_dropdown(); ?>
						</p>
						<?php do_action( 'bbp_theme_after_topic_form_type' ); ?>

						<?php do_action( 'bbp_theme_before_topic_form_status' ); ?>
						<p>
							<label for="bbp_topic_status"><?php esc_html_e( 'وضعیت موضوع:', 'hesabix2' ); ?></label>
							<?php bbp_form_topic_status_dropdown(); ?>
						</p>
						<?php do_action( 'bbp_theme_after_topic_form_status' ); ?>
					<?php endif; ?>

					<?php if ( bbp_is_subscriptions_active() && ! bbp_is_anonymous() && ( ! bbp_is_topic_edit() || ( bbp_is_topic_edit() && ! bbp_is_topic_anonymous() ) ) ) : ?>
						<?php do_action( 'bbp_theme_before_topic_form_subscriptions' ); ?>
						<p class="hesabix2-bbp-form-checkbox">
							<input name="bbp_topic_subscription" id="bbp_topic_subscription" type="checkbox" value="bbp_subscribe" <?php bbp_form_topic_subscribed(); ?> />
							<label for="bbp_topic_subscription"><?php
								if ( bbp_is_topic_edit() && ( bbp_get_topic_author_id() !== bbp_get_current_user_id() ) ) {
									esc_html_e( 'اطلاع‌رسانی نویسنده از پاسخ‌های بعدی با ایمیل', 'hesabix2' );
								} else {
									esc_html_e( 'اطلاع‌رسانی من از پاسخ‌های بعدی با ایمیل', 'hesabix2' );
								}
							?></label>
						</p>
						<?php do_action( 'bbp_theme_after_topic_form_subscriptions' ); ?>
					<?php endif; ?>

					<?php if ( bbp_allow_revisions() && bbp_is_topic_edit() ) : ?>
						<?php do_action( 'bbp_theme_before_topic_form_revisions' ); ?>
						<fieldset class="bbp-form bbp-form--nested">
							<legend>
								<input name="bbp_log_topic_edit" id="bbp_log_topic_edit" type="checkbox" value="1" <?php bbp_form_topic_log_edit(); ?> />
								<label for="bbp_log_topic_edit"><?php esc_html_e( 'ثبت این ویرایش در تاریخچه', 'hesabix2' ); ?></label>
							</legend>
							<div>
								<label for="bbp_topic_edit_reason"><?php esc_html_e( 'دلیل ویرایش (اختیاری):', 'hesabix2' ); ?></label>
								<input type="text" value="<?php bbp_form_topic_edit_reason(); ?>" name="bbp_topic_edit_reason" id="bbp_topic_edit_reason" />
							</div>
						</fieldset>
						<?php do_action( 'bbp_theme_after_topic_form_revisions' ); ?>
					<?php endif; ?>

					<?php do_action( 'bbp_theme_before_topic_form_submit_wrapper' ); ?>
					<div class="bbp-submit-wrapper">
						<?php do_action( 'bbp_theme_before_topic_form_submit_button' ); ?>
						<button type="submit" id="bbp_topic_submit" name="bbp_topic_submit" class="button submit"><?php esc_html_e( 'ارسال', 'hesabix2' ); ?></button>
						<?php do_action( 'bbp_theme_after_topic_form_submit_button' ); ?>
					</div>
					<?php do_action( 'bbp_theme_after_topic_form_submit_wrapper' ); ?>

				</div>

				<?php bbp_topic_form_fields(); ?>

			</fieldset>

			<?php do_action( 'bbp_theme_after_topic_form' ); ?>

		</form>
	</div>

	<?php
elseif ( bbp_is_forum_closed() ) :
	?>
	<div id="forum-closed-<?php bbp_forum_id(); ?>" class="bbp-forum-closed">
		<div class="bbp-template-notice">
			<ul>
				<li><?php
					printf(
						/* translators: %s: forum title */
						esc_html__( 'انجمن «%s» برای موضوع و پاسخ جدید بسته است.', 'hesabix2' ),
						esc_html( bbp_get_forum_title() )
					);
				?></li>
			</ul>
		</div>
	</div>
	<?php
else :
	?>
	<div id="no-topic-<?php bbp_forum_id(); ?>" class="bbp-no-topic">
		<div class="bbp-template-notice">
			<ul>
				<li><?php
					is_user_logged_in()
						? esc_html_e( 'شما اجازهٔ ایجاد موضوع جدید را ندارید.', 'hesabix2' )
						: esc_html_e( 'برای ایجاد موضوع باید وارد شوید.', 'hesabix2' );
				?></li>
			</ul>
		</div>
		<?php if ( ! is_user_logged_in() ) : ?>
			<?php bbp_get_template_part( 'form', 'user-login' ); ?>
		<?php endif; ?>
	</div>
	<?php
endif;

if ( ! bbp_is_single_forum() ) :
	?>
</div>
	<?php
endif;
