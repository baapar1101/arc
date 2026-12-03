<?php
/**
 * آرشیو سوالات یک تگ — طرح hesabix2
 *
 * @package Hesabix2
 * @subpackage AnsPress
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

dynamic_sidebar( 'ap-top' );
?>
<div id="ap-lists" class="w-full hesabix2-ap-tag-archive">
	<?php ap_get_template_part( 'question-list' ); ?>
</div>
