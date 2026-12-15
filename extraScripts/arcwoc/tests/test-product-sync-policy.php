<?php
/** Run with: php extraScripts/arcwoc/tests/test-product-sync-policy.php */
define('WPINC', true);

function check($actual, $expected, $name)
{
	if ($actual !== $expected) {
		throw new RuntimeException($name . ': ' . json_encode(array($actual, $expected)));
	}
}

function sanitize_key($v)
{
	return strtolower(preg_replace('/[^a-z0-9_\-]/i', '', (string) $v));
}

require_once __DIR__ . '/../includes/class-hesabix-v2-product-sync-policy.php';

check(Hesabix_V2_Product_Sync_Policy::meta_is_true('1'), true, 'meta 1');
check(Hesabix_V2_Product_Sync_Policy::meta_is_true('yes'), true, 'meta yes');
check(Hesabix_V2_Product_Sync_Policy::meta_is_true(''), false, 'meta empty');
check(Hesabix_V2_Product_Sync_Policy::meta_is_true('0'), false, 'meta 0');

$norm = Hesabix_V2_Product_Sync_Policy::normalize_sync_settings(array());
check($norm['excluded_invoice_line_policy'], 'omit_reduce_totals', 'default policy');

$norm2 = Hesabix_V2_Product_Sync_Policy::normalize_sync_settings(array(
	'excluded_invoice_line_policy' => 'skip_order',
));
check($norm2['excluded_invoice_line_policy'], 'skip_order', 'skip_order policy');

$norm3 = Hesabix_V2_Product_Sync_Policy::normalize_sync_settings(array(
	'excluded_invoice_line_policy' => 'bogus',
));
check($norm3['excluded_invoice_line_policy'], 'omit_reduce_totals', 'invalid policy falls back');

check(Hesabix_V2_Product_Sync_Policy::allows_catalog_sync(null), true, 'null product allowed');
check(Hesabix_V2_Product_Sync_Policy::allows_invoice_line((object) array()), true, 'stdClass allowed');

echo "ok\n";
