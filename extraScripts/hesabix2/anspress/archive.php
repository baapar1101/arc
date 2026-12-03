<?php
/**
 * نمایش آرشیو سوالات AnsPress — طرح hesabix2
 *
 * @package Hesabix2
 * @subpackage AnsPress
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}
?>

<?php dynamic_sidebar( 'ap-top' ); ?>

<div id="ap-lists" class="w-full">
	<?php ap_get_template_part( 'question-list' ); ?>
</div>
