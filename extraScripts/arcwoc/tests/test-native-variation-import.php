<?php
/** Run with: php extraScripts/arcwoc/tests/test-native-variation-import.php */
define('WPINC', true);

function check($actual, $expected, $name)
{
	if ($actual !== $expected) {
		throw new RuntimeException($name . ': ' . json_encode(array($actual, $expected)));
	}
}

function check_true($cond, $name)
{
	if (!$cond) {
		throw new RuntimeException($name);
	}
}

require_once __DIR__ . '/../admin/services/class-hesabix-v2-native-variation-sync.php';

$color_size = array(
	1 => array(
		'title' => 'رنگ',
		'options' => array(10 => 'قرمز', 11 => 'آبی'),
	),
	2 => array(
		'title' => 'سایز',
		'options' => array(20 => 'M', 21 => 'L'),
	),
);

$variants = array(
	array(
		'id' => 101,
		'is_active' => true,
		'code' => 'SHIRT-RED-M',
		'sales_price' => '250000',
		'display_title' => 'قرمز / M',
		'attribute_values' => array(
			array('attribute_id' => 1, 'option_id' => 10),
			array('attribute_id' => 2, 'option_id' => 20),
		),
	),
	array(
		'id' => 102,
		'is_active' => true,
		'barcode' => '123456',
		'attribute_values' => array(
			array('attribute_id' => 1, 'option_id' => 11),
			array('attribute_id' => 2, 'option_id' => 21),
		),
	),
	array(
		'id' => 103,
		'is_active' => false,
		'attribute_values' => array(
			array('attribute_id' => 1, 'option_id' => 10),
			array('attribute_id' => 2, 'option_id' => 21),
		),
	),
);

$balances = array(
	array('variant_id' => 101, 'warehouse_id' => 1, 'sellable_quantity' => '3'),
	array('variant_id' => 101, 'warehouse_id' => 2, 'quantity' => '2'),
	array('variant_id' => 102, 'sellable_quantity' => '7'),
	array('variant_id' => 103, 'sellable_quantity' => '9'),
);

$plan = Hesabix_V2_Native_Variation_Sync::build_wc_import_plan($color_size, $variants, $balances);
check_true(!empty($plan['ok']), 'plan ok');
check(count($plan['attributes']), 2, 'two attributes');
check(count($plan['variations']), 2, 'inactive skipped');
check($plan['attributes'][0]['slug'], 'hxattr1', 'color slug');
check($plan['attributes'][1]['slug'], 'hxattr2', 'size slug');
check($plan['variations'][0]['variant_id'], 101, 'first variant id');
check($plan['variations'][0]['combination_key'], '1:10|2:20', 'combo key');
check($plan['variations'][0]['attributes']['hxattr1'], 'hxopt10', 'red term');
check($plan['variations'][0]['attributes']['hxattr2'], 'hxopt20', 'm term');
check($plan['variations'][0]['sku'], 'SHIRT-RED-M', 'sku from code');
check($plan['variations'][0]['qty'], 5.0, 'qty summed across warehouses');
check($plan['variations'][0]['price'], '250000', 'sales price');
check($plan['variations'][1]['sku'], '123456', 'sku from barcode');
check($plan['variations'][1]['qty'], 7.0, 'second qty');

$too_many_dims = $color_size;
$too_many_dims[3] = array('title' => 'جنس', 'options' => array(30 => 'کتان'));
$bad = Hesabix_V2_Native_Variation_Sync::build_wc_import_plan($too_many_dims, $variants, $balances);
check($bad['ok'], false, 'too many dimensions rejected');
check($bad['reason'], 'too_many_dimensions', 'too many dimensions reason');

$empty = Hesabix_V2_Native_Variation_Sync::build_wc_import_plan($color_size, array(), array());
check($empty['ok'], false, 'no variants rejected');
check($empty['reason'], 'no_variants', 'no variants reason');

$none = Hesabix_V2_Native_Variation_Sync::build_wc_import_plan(array(), $variants, $balances);
check($none['ok'], false, 'no dimensions rejected');
check($none['reason'], 'no_dimensions', 'no dimensions reason');

check(
	Hesabix_V2_Native_Variation_Sync::classify_hesabix_catalog_import(array('variant_mode' => 'none')),
	'simple',
	'plain product is simple'
);
check(
	Hesabix_V2_Native_Variation_Sync::classify_hesabix_catalog_import(array('variant_mode' => 'inventory')),
	'variable',
	'inventory mode is variable'
);
check(
	Hesabix_V2_Native_Variation_Sync::classify_hesabix_catalog_import(array(
		'variant_mode' => 'none',
		'has_variant_dimensions' => true,
	)),
	'block',
	'dimensions without inventory are blocked'
);
check(
	Hesabix_V2_Native_Variation_Sync::classify_hesabix_catalog_import(array(
		'variant_mode' => 'none',
		'has_variant_dimensions' => false,
	)),
	'simple',
	'explicit no dimensions is simple'
);
check(
	Hesabix_V2_Native_Variation_Sync::classify_hesabix_catalog_import(array(
		'variant_mode' => 'none',
		'variant_dimensions' => array(array('attribute_id' => 1)),
	)),
	'block',
	'variant_dimensions array is blocked'
);
check(
	Hesabix_V2_Native_Variation_Sync::payload_has_variant_structure(array('has_variant_dimensions' => '1')),
	true,
	'string 1 is true'
);
check(
	Hesabix_V2_Native_Variation_Sync::leftover_variation_ids(array(10, 11, 12), array(11, 12)),
	array(10),
	'one leftover id'
);
check(
	Hesabix_V2_Native_Variation_Sync::leftover_variation_ids(array(11, 12), array(11, 12, 13)),
	array(),
	'no leftover when all kept'
);
check(
	Hesabix_V2_Native_Variation_Sync::leftover_variation_ids(array(0, '11', 12), array('11')),
	array(12),
	'zero skipped and types coerced'
);

echo "ok\n";
