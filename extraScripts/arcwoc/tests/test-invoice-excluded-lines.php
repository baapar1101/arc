<?php
/** Run with: php extraScripts/arcwoc/tests/test-invoice-excluded-lines.php */
define('WPINC', true);

require_once __DIR__ . '/../includes/class-hesabix-v2-decimal.php';
require_once __DIR__ . '/../includes/class-hesabix-v2-currency-service.php';
require_once __DIR__ . '/../includes/class-hesabix-v2-product-sync-policy.php';
require_once __DIR__ . '/../includes/class-hesabix-v2-mapper.php';

function check($actual, $expected, $name)
{
	if ($actual !== $expected) {
		throw new RuntimeException($name . ': ' . json_encode(array($actual, $expected)));
	}
}

function absint($v)
{
	return abs((int) $v);
}

function __($v, $domain = '')
{
	return $v;
}

function apply_filters($hook, $value, ...$args)
{
	return $value;
}

function get_transient($key)
{
	return false;
}

function set_transient(...$args)
{
}

function get_option($key, $default = false)
{
	if ($key === 'hesabix_v2_sync_settings') {
		return $GLOBALS['sync_settings'] ?? array();
	}
	return array(
		'hesabix_v2_enabled' => true,
		'hesabix_v2_business_id' => 1,
		'hesabix_v2_currency_id' => 1,
		'hesabix_v2_invoice_payment_destination' => 'cash_register',
		'hesabix_v2_default_cash_register_id' => '1',
	)[$key] ?? $default;
}

function current_time($format)
{
	return (new DateTimeImmutable('2026-12-15 12:00:00'))->format($format);
}

function sanitize_key($v)
{
	return strtolower(preg_replace('/[^a-z0-9_\-]/i', '', (string) $v));
}

function get_term_meta($term_id, $key, $single = true)
{
	return '';
}

function get_ancestors($tid, $tax)
{
	return array();
}

function wc_get_product($id)
{
	return null;
}

class Hesabix_V2_Api
{
	public function get_business_currencies()
	{
		return array(
			'success' => true,
			'data' => array(
				array('id' => 1, 'code' => 'USD', 'decimal_places' => 2, 'round_monetary_amounts' => true),
			),
		);
	}
}

class Hesabix_V2_DB_Service
{
	public function get_hesabix_id(...$args)
	{
		return 11;
	}
}

class Hesabix_V2_Invoice_Warehouse_Service
{
	public static function resolve_warehouse_id_for_order($order)
	{
		return null;
	}
}

class Hesabix_V2_Invoice_Helper
{
	public static function normalize_sync_settings($options)
	{
		return is_array($options) ? $options : array();
	}

	public static function resolve_invoice_tag_ids()
	{
		return array();
	}
}

class Hesabix_V2_Log_Service
{
	public static function warning(...$args)
	{
	}
}

class WC_Product
{
	public $id = 1;
	public $exclude_invoice = false;
	public $exclude_catalog = false;
	public $name = 'P';

	public function is_type($t)
	{
		return $t !== 'variation';
	}

	public function get_meta($key, $single = true)
	{
		if ($key === Hesabix_V2_Product_Sync_Policy::META_EXCLUDE_INVOICE) {
			return $this->exclude_invoice ? '1' : '';
		}
		if ($key === Hesabix_V2_Product_Sync_Policy::META_EXCLUDE_CATALOG) {
			return $this->exclude_catalog ? '1' : '';
		}
		return '';
	}

	public function get_id()
	{
		return (int) $this->id;
	}

	public function get_name()
	{
		return $this->name;
	}

	public function get_category_ids()
	{
		return array();
	}

	public function get_parent_id()
	{
		return 0;
	}

	public function is_virtual()
	{
		return false;
	}
}

class MoneyItem
{
	private $item;
	private $product;

	public function __construct($item, $product)
	{
		$this->item = $item;
		$this->product = $product;
	}

	public function get_product()
	{
		return $this->product;
	}

	public function get_product_id()
	{
		return (int) $this->product->id;
	}

	public function get_variation_id()
	{
		return 0;
	}

	public function get_quantity()
	{
		return $this->item[0];
	}

	public function get_total()
	{
		return $this->item[1];
	}

	public function get_total_tax()
	{
		return $this->item[2];
	}

	public function get_id()
	{
		return (int) $this->product->id;
	}
}

class MoneyOrder
{
	public function get_items($type = 'line_item')
	{
		if ($type === 'fee') {
			return array();
		}
		$out = array();
		foreach ($GLOBALS['money_items'] as $row) {
			$out[] = new MoneyItem($row[0], $row[1]);
		}
		return $out;
	}

	public function get_total()
	{
		return $GLOBALS['order_total'];
	}

	public function get_total_tax()
	{
		return $GLOBALS['order_tax'];
	}

	public function get_discount_total()
	{
		return '0';
	}

	public function get_shipping_total()
	{
		return '0';
	}

	public function get_currency()
	{
		return 'USD';
	}

	public function get_id()
	{
		return 100;
	}

	public function get_order_number()
	{
		return '100';
	}

	public function get_date_created()
	{
		return null;
	}

	public function get_date_paid()
	{
		return null;
	}

	public function is_paid()
	{
		return true;
	}
}

$included = new WC_Product();
$included->id = 2;
$included->name = 'Keep';

$excluded = new WC_Product();
$excluded->id = 3;
$excluded->name = 'Skip';
$excluded->exclude_invoice = true;

$GLOBALS['order_total'] = '33';
$GLOBALS['order_tax'] = '3';
$GLOBALS['money_items'] = array(
	array(array(1, '10', '1'), $excluded),
	array(array(1, '20', '2'), $included),
);
$GLOBALS['sync_settings'] = array('excluded_invoice_line_policy' => 'omit_reduce_totals');

$payload = Hesabix_V2_Mapper::wc_order_to_invoice(new MoneyOrder(), 1, 1, 1);
check(empty($payload['_hesabix_skip_invoice']), true, 'omit mixed does not skip order');
check(count($payload['lines']), 1, 'omit mixed keeps one line');
check($payload['payments'][0]['amount'], '22', 'omit mixed reduces payment');
check($payload['extra_info']['totals']['net'], '22', 'omit mixed reduces header net');
check(count($payload['extra_info']['excluded_wc_lines']), 1, 'omit mixed records excluded line');

$GLOBALS['sync_settings'] = array('excluded_invoice_line_policy' => 'skip_order');
$payload = Hesabix_V2_Mapper::wc_order_to_invoice(new MoneyOrder(), 1, 1, 1);
check(!empty($payload['_hesabix_skip_invoice']), true, 'skip_order mixed skips');
check($payload['_hesabix_skip_code'], 'mixed_excluded_skip_order', 'skip_order mixed code');

$all_ex_a = new WC_Product();
$all_ex_a->id = 4;
$all_ex_a->exclude_invoice = true;
$all_ex_b = new WC_Product();
$all_ex_b->id = 5;
$all_ex_b->exclude_invoice = true;
$GLOBALS['money_items'] = array(
	array(array(1, '10', '1'), $all_ex_a),
	array(array(1, '20', '2'), $all_ex_b),
);
$GLOBALS['sync_settings'] = array('excluded_invoice_line_policy' => 'omit_reduce_totals');
$payload = Hesabix_V2_Mapper::wc_order_to_invoice(new MoneyOrder(), 1, 1, 1);
check(!empty($payload['_hesabix_skip_invoice']), true, 'all excluded skips even on omit');
check($payload['_hesabix_skip_code'], 'all_lines_excluded', 'all excluded code');

echo "ok\n";
