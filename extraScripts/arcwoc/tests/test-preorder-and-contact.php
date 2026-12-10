<?php
/** Run with: php extraScripts/arcwoc/tests/test-preorder-and-contact.php */
define('WPINC', true);

function check($actual, $expected, $name)
{
	if ($actual !== $expected) {
		throw new RuntimeException($name . ': ' . json_encode(array($actual, $expected)));
	}
}

function get_option($key, $default = false)
{
	return $default;
}

function wp_parse_args($args, $defaults)
{
	return array_merge($defaults, is_array($args) ? $args : array());
}

function absint($v)
{
	return abs((int) $v);
}

require_once __DIR__ . '/../includes/class-hesabix-v2-validation.php';
require_once __DIR__ . '/../admin/services/class-hesabix-v2-stock-pull-service.php';

check(Hesabix_V2_Validation::is_placeholder_email('wc-12@woocommerce-placeholder.local'), true, 'placeholder email');
check(Hesabix_V2_Validation::is_placeholder_email('real@shop.com'), false, 'real email');
check(Hesabix_V2_Validation::mobile_match_key('09121234567'), '9121234567', 'local mobile');
check(Hesabix_V2_Validation::mobile_match_key('+989121234567'), '9121234567', 'e164 mobile');
check(Hesabix_V2_Validation::mobile_match_key('989121234567'), '9121234567', '98 mobile');

class Fake_WC_Product
{
	public $backorders = 'no';
	public $stock_status = 'instock';
	public $managing = true;

	public function get_backorders()
	{
		return $this->backorders;
	}

	public function get_stock_status()
	{
		return $this->stock_status;
	}

	public function managing_stock()
	{
		return $this->managing;
	}
}

$opts = array('skip_preorder_overwrite' => true);
$preorder = new Fake_WC_Product();
$preorder->backorders = 'yes';
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($preorder, 0, $opts, false), true, 'skip backorder zero');
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($preorder, -1, $opts, false), true, 'skip backorder negative');
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($preorder, 4, $opts, false), false, 'do not skip positive qty');
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($preorder, 0, $opts, true), false, 'force_zero wins');

$onback = new Fake_WC_Product();
$onback->stock_status = 'onbackorder';
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($onback, 0, $opts, false), true, 'skip onbackorder');

$unmanaged = new Fake_WC_Product();
$unmanaged->managing = false;
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($unmanaged, 0, $opts, false), true, 'skip unmanaged zero');

$normal = new Fake_WC_Product();
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($normal, 0, $opts, false), false, 'managed in-stock zero still applies');

$opts_off = array('skip_preorder_overwrite' => false);
check(Hesabix_V2_Stock_Pull_Service::should_skip_preorder_overwrite($preorder, 0, $opts_off, false), false, 'setting off');

echo "ok\n";
