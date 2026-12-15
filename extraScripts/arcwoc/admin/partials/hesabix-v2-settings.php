<?php
/**
 * Settings view
 *
 * @since      2.0.0
 * @package    Hesabix_V2
 */

if (!defined('WPINC')) {
	die;
}

$sync_settings = Hesabix_V2_Invoice_Helper::normalize_sync_settings(get_option('hesabix_v2_sync_settings', array()));
$wc_status_choices = Hesabix_V2_Invoice_Helper::get_wc_order_status_choices();
$debug_mode = get_option('hesabix_v2_debug_mode', false);
$add_checkout_fields = get_option('hesabix_v2_add_checkout_fields', false);
$delete_data_on_uninstall = (bool) get_option('hesabix_v2_delete_data_on_uninstall', false);
$api_key = get_option('hesabix_v2_api_key');
$api_base_url = get_option('hesabix_v2_api_base_url', HESABIX_V2_API_BASE_URL);
$ob_inv_done = (bool) get_option('hesabix_v2_opening_inventory_completed');
$ob_inv_prefs = get_option('hesabix_v2_opening_inventory_prefs', array());
if (!is_array($ob_inv_prefs)) {
	$ob_inv_prefs = array();
}
$ob_inv_prefs = wp_parse_args(
	$ob_inv_prefs,
	array(
		'include_tax' => false,
		'cost_basis' => 'regular',
		'auto_balance_to_equity' => true,
		'do_post' => false,
		'batch_size' => 12,
		'inventory_account_id' => 0,
		'equity_account_id' => 0,
		'warehouse_override' => 0,
	)
);
$invoice_payment_destination = get_option('hesabix_v2_invoice_payment_destination', 'bank');
if ($invoice_payment_destination !== 'cash_register') {
	$invoice_payment_destination = 'bank';
}

$stock_pull_opts = Hesabix_V2_Stock_Pull_Service::get_options();
$inventory_policy = Hesabix_V2_Inventory_Policy::get_options();
$inventory_status = Hesabix_V2_Inventory_Policy::status_summary();
$stock_pull_last = isset($inventory_status['last_stock_pull']) && is_array($inventory_status['last_stock_pull'])
	? $inventory_status['last_stock_pull']
	: array();
$inv_wh_cfg = Hesabix_V2_Invoice_Warehouse_Service::get_config();
$inv_wh_saved_wids = array();
for ($iwp = 0; $iwp < 12; $iwp++) {
	$rww = isset($inv_wh_cfg['rules'][ $iwp ]['warehouse_id']) ? absint($inv_wh_cfg['rules'][ $iwp ]['warehouse_id']) : 0;
	$inv_wh_saved_wids[] = $rww;
}
$saved_cash_register_id = get_option('hesabix_v2_default_cash_register_id', '');
$saved_currency_id = (int) get_option('hesabix_v2_currency_id', 0);
$saved_shipping_adjustment_account_id = isset($sync_settings['shipping_adjustment_account_id']) ? (int) $sync_settings['shipping_adjustment_account_id'] : 0;
$saved_fee_adjustment_account_id = isset($sync_settings['fee_adjustment_account_id']) ? (int) $sync_settings['fee_adjustment_account_id'] : 0;
$saved_fee_deduction_account_id = isset($sync_settings['fee_deduction_account_id']) ? (int) $sync_settings['fee_deduction_account_id'] : 0;
$fee_line_mode = isset($sync_settings['fee_line_mode']) ? (string) $sync_settings['fee_line_mode'] : 'service';
$fee_negative_mode = isset($sync_settings['fee_negative_mode']) ? (string) $sync_settings['fee_negative_mode'] : 'line_discount';
$fee_exclude_from_profit = !empty($sync_settings['fee_exclude_from_profit']);
$gateway_settlement_mode = isset($sync_settings['gateway_settlement_mode']) ? (string) $sync_settings['gateway_settlement_mode'] : 'off';
$gateway_settlement_percent = isset($sync_settings['gateway_settlement_percent']) ? (float) $sync_settings['gateway_settlement_percent'] : 0;
$gateway_settlement_fixed = isset($sync_settings['gateway_settlement_fixed']) ? (float) $sync_settings['gateway_settlement_fixed'] : 0;
$gateway_settlement_rules = '';
if (isset($sync_settings['gateway_settlement_rules'])) {
	if (is_array($sync_settings['gateway_settlement_rules'])) {
		foreach ($sync_settings['gateway_settlement_rules'] as $rule) {
			if (!is_array($rule) || empty($rule['payment_method'])) {
				continue;
			}
			$gateway_settlement_rules .= sprintf(
				"%s|%s|%s\n",
				$rule['payment_method'],
				isset($rule['percent']) ? $rule['percent'] : 0,
				isset($rule['fixed']) ? $rule['fixed'] : 0
			);
		}
	} else {
		$gateway_settlement_rules = (string) $sync_settings['gateway_settlement_rules'];
	}
}
$gateway_settlement_meta_key = isset($sync_settings['gateway_settlement_meta_key'])
	? (string) $sync_settings['gateway_settlement_meta_key']
	: '_gateway_settlement_fee';
$hesabix_v2_upd_defaults = array(
	'current_version' => defined('HESABIX_V2_VERSION') ? HESABIX_V2_VERSION : '',
	'remote_version' => '',
	'remote_loaded' => false,
	'configured' => false,
	'configured_raw_zip' => false,
	'configured_manifest_only' => false,
	'source_kind' => '',
	'download_available' => false,
	'wp_compatible' => true,
	'php_compatible' => true,
	'env_compatible' => true,
	'requires_wp' => '',
	'requires_php' => '',
	'update_available' => false,
	'newer_than_local' => false,
	'can_install' => false,
);
$hesabix_v2_upd_state = $hesabix_v2_upd_defaults;
if (class_exists('Hesabix_V2_Updater', false)) {
	$hesabix_v2_upd_state = array_merge($hesabix_v2_upd_defaults, Hesabix_V2_Updater::instance()->get_update_dashboard_state(false));
}

global $wpdb, $wp_version;
$hsx_plugin_version = defined('HESABIX_V2_VERSION') ? HESABIX_V2_VERSION : '';
$hsx_mysql_version = isset($wpdb) && method_exists($wpdb, 'db_version') ? $wpdb->db_version() : '';
$hsx_php_ver = phpversion();

$hsx_wp_ver = $wp_version;
if ($hsx_wp_ver === '') {
	$hsx_wp_ver = get_bloginfo('version');
}

$hsx_wc_ver = '—';
if (defined('WC_VERSION')) {
	$hsx_wc_ver = WC_VERSION;
} elseif (function_exists('WC') && is_callable(array('WC', 'instance'))) {
	$maybe = WC();
	if ($maybe && isset($maybe->version)) {
		$hsx_wc_ver = $maybe->version;
	}
}

$hsx_conn_ok = !empty(get_option('hesabix_v2_api_key'));

$hsx_bridge_enabled = class_exists('Hesabix_V2_Bridge_Rest', false) && (bool) get_option(Hesabix_V2_Bridge_Rest::OPT_ENABLED);
$hsx_bridge_token_set = class_exists('Hesabix_V2_Bridge_Rest', false) && (string) get_option(Hesabix_V2_Bridge_Rest::OPT_TOKEN_HASH, '') !== '';
$hsx_bridge_base = class_exists('Hesabix_V2_Bridge_Rest', false) ? rest_url(Hesabix_V2_Bridge_Rest::NS) : '';

$hsx_max_exec = (string) ini_get('max_execution_time');
$saved_invoice_extra_tag_ids = Hesabix_V2_Invoice_Helper::parse_extra_tag_ids(
	isset($sync_settings['invoice_extra_tag_ids']) ? (string) $sync_settings['invoice_extra_tag_ids'] : ''
);

if ($hsx_max_exec === '' || $hsx_max_exec === false) {
	$hsx_max_exec_disp = '—';
} elseif ($hsx_max_exec === '0') {
	$hsx_max_exec_disp = __('۰ (بدون محدودیت اعلامی با این کاربر وب)', 'hesabix-v2');
} else {
	$hsx_max_exec_disp = sprintf(
		/* translators: %s: max_execution_time from php.ini */
		__('%s ثانیه', 'hesabix-v2'),
		$hsx_max_exec
	);
}

$mem_wp = '';
if (defined('WP_MEMORY_LIMIT')) {
	$mem_wp = (string) WP_MEMORY_LIMIT;
}

$mem_ini = ini_get('memory_limit');
$hsx_upload = ini_get('upload_max_filesize') ?: '';
$hsx_post = ini_get('post_max_size') ?: '';
?>

<div class="wrap hesabix-v2-wrap">
	<h1><?php echo esc_html(get_admin_page_title()); ?></h1>

	<?php
	if (class_exists('Hesabix_V2_Marketplace_License')) {
		Hesabix_V2_Marketplace_License::render_admin_notices('settings');
	}
	?>

	<?php settings_errors('hesabix_v2_messages'); ?>

	<form method="post" action="">
		<?php wp_nonce_field('hesabix_v2_settings'); ?>

		<style>
			.hesabix-v2-settings-tabs { margin: 1em 0 0; padding-top: 4px; }
			.hesabix-v2-tab-panel { margin-top: 0.5em; }
			.hesabix-v2-tab-panel[hidden] { display: none !important; }
			.hesabix-v2-settings-submit-wrap {
				margin-top: 1.5em;
				padding: 14px 0 6px;
				border-top: 1px solid #c3c4c7;
				position: sticky;
				bottom: 0;
				background: #fff;
				box-shadow: 0 -6px 16px rgba(0, 0, 0, 0.06);
				z-index: 100;
			}
			.hesabix-v2-settings-submit-wrap .submit { margin: 0; padding: 0; }
			.hesabix-v2-sysinfo { max-width: 920px; margin-top: 0.75em; }
			.hesabix-v2-sysinfo-intro {
				display: flex; flex-wrap: wrap; gap: 12px;
				align-items: center; justify-content: space-between;
				margin-bottom: 16px;
			}
			.hesabix-v2-sysinfo-badge {
				display: inline-flex; align-items: center; gap: 8px;
				padding: 8px 14px; border-radius: 999px;
				font-weight: 600; font-size: 13px;
			}
			.hesabix-v2-sysinfo-badge.connected { background: #d5f5e3; color: #14532d; border: 1px solid #a7dcb5; }
			.hesabix-v2-sysinfo-badge.offline { background: #fde8ea; color: #7f1d1d; border: 1px solid #f5c6cb; }
			.hesabix-v2-sysinfo-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }
			.hesabix-v2-sysinfo-card {
				background: #fff; border: 1px solid #dcdcde; border-radius: 8px;
				box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
				overflow: hidden;
			}
			.hesabix-v2-sysinfo-card h3 {
				margin: 0; padding: 10px 14px; font-size: 13px; font-weight: 700;
				background: linear-gradient(to bottom, #f6f7f7 0%, #f0f0f1 100%);
				border-bottom: 1px solid #e0e0e0;
			}
			.hesabix-v2-sysinfo-card dl {
				margin: 0; padding: 12px 14px;
			}
			.hesabix-v2-sysinfo-card dt {
				float: left; clear: left; font-weight: 600; font-size: 12px;
				color: #50575e; width: 48%; padding: 6px 0 6px;
			}
			.hesabix-v2-sysinfo-card dd {
				margin: 0 0 0 50%; padding: 6px 0;
				text-align: left; direction: ltr;
				font-size: 12px;
				word-break: break-word;
				color: #1d2327;
			}
			@media (max-width: 600px) {
				.hesabix-v2-sysinfo-card dt,
				.hesabix-v2-sysinfo-card dd {
					width: auto; margin: 0; float: none; text-align: right; direction: rtl;
				}
			}
		</style>
		<h2 class="nav-tab-wrapper hesabix-v2-settings-tabs wp-clearfix">
			<a href="#" class="nav-tab nav-tab-active" role="tab" aria-selected="true" data-tab="connection"><?php esc_html_e('اتصال', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="sync"><?php esc_html_e('همگام‌سازی', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="invoice"><?php esc_html_e('فاکتور', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="inventory"><?php esc_html_e('موجودی', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="opening_inv"><?php esc_html_e('موجودی افتتاحیه', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="extra"><?php esc_html_e('سایر', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="update"><?php esc_html_e('به‌روزرسانی افزونه', 'hesabix-v2'); ?></a>
			<a href="#" class="nav-tab" role="tab" aria-selected="false" data-tab="system"><?php esc_html_e('اطلاعات سیستم', 'hesabix-v2'); ?></a>
		</h2>

		<div class="hesabix-v2-tab-panel" data-tab="connection">
			<h2 class="screen-reader-text"><?php esc_html_e('تنظیمات اتصال', 'hesabix-v2'); ?></h2>

			<div class="notice notice-warning hesabix-v2-connection-notes" role="region" aria-labelledby="hesabix-v2-connection-notes-title">
				<p id="hesabix-v2-connection-notes-title"><strong><?php esc_html_e('نکات مهم', 'hesabix-v2'); ?></strong></p>
				<ul class="hesabix-v2-connection-notes-list">
					<li><?php esc_html_e('برای اتصال به API حسابیکس و فعال‌سازی این افزونه، باید کلید API خود را در ویزارد راه‌اندازی وارد کنید.', 'hesabix-v2'); ?></li>
					<li><?php esc_html_e('برای یافتن کلید API، در حسابیکس به مسیر تنظیمات حساب ← کلیدهای API مراجعه کنید.', 'hesabix-v2'); ?></li>
					<li><?php esc_html_e('برای تعویض کسب‌وکار از دکمه «تغییر کسب‌وکار» استفاده کنید؛ افزونه ابتدا اتصال قبلی را قطع و نگاشت‌ها را پاک می‌کند، سپس ویزارد را باز می‌کند. حذف و نصب مجدد لازم نیست.', 'hesabix-v2'); ?></li>
				</ul>
				<p class="hesabix-v2-connection-notes-ark">
					<?php esc_html_e('این نسخه برای اتصال به حسابیکس (صرفاً نسخهٔ آرک) طراحی شده است و به نسخه‌های دیگر از جمله نسخهٔ شادمان متصل نخواهد شد.', 'hesabix-v2'); ?>
				</p>
			</div>

		<?php if (!empty($_GET['hesabix_disconnected'])) : ?>
			<div class="notice notice-success is-dismissible"><p><?php esc_html_e('اتصال از حسابیکس قطع شد و داده‌های لینک کسب‌وکار قبلی پاک شدند.', 'hesabix-v2'); ?></p></div>
		<?php endif; ?>

		<table class="form-table">
			<tr>
				<th scope="row"><?php _e('آدرس سرور API', 'hesabix-v2'); ?></th>
				<td>
					<input type="url" name="api_base_url" id="api_base_url" value="<?php echo esc_attr($api_base_url); ?>" class="regular-text" dir="ltr">
					<p class="description"><?php _e('آدرس پایه سرور API حسابیکس (مثال: https://hsxn.hesabix.ir/api/v1). مطابق مستندات OpenAPI در آدرس سرور باید مسیر /api/v1 قرار گیرد.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('وضعیت API', 'hesabix-v2'); ?></th>
				<td>
					<?php if ($api_key): ?>
						<span style="color: green;">✓ <?php _e('متصل', 'hesabix-v2'); ?></span>
						<div
							id="hesabix-v2-settings-connection-live"
							class="hesabix-v2-connection-panel hesabix-v2-connection-panel--settings"
							aria-live="polite"
						>
							<p class="hesabix-v2-muted"><?php esc_html_e('در حال دریافت جزئیات کسب‌وکار…', 'hesabix-v2'); ?></p>
						</div>
						<p class="description hesabix-v2-connection-actions" style="margin-top:10px;">
							<button
								type="button"
								class="button hesabix-v2-test-connection"
								data-hesabix-connection-result="#hesabix-v2-settings-connection-test-result"
								data-hesabix-connection-extra="#hesabix-v2-settings-connection-live"
							><?php esc_html_e('تست اتصال', 'hesabix-v2'); ?></button>
							<a href="<?php echo esc_url(admin_url('admin.php?page=hesabix-v2-setup')); ?>" class="button hesabix-v2-change-connection-trigger">
								<?php _e('تغییر کسب‌وکار', 'hesabix-v2'); ?>
							</a>
							<button type="button" class="button button-link-delete hesabix-v2-disconnect-trigger">
								<?php esc_html_e('قطع اتصال', 'hesabix-v2'); ?>
							</button>
						</p>
						<div id="hesabix-v2-settings-connection-test-result" class="hesabix-v2-settings-test-result"></div>
					<?php else: ?>
						<span style="color: red;">✗ <?php _e('متصل نیست', 'hesabix-v2'); ?></span>
						<p class="description">
							<a href="<?php echo esc_url(admin_url('admin.php?page=hesabix-v2-setup')); ?>">
								<?php _e('راه‌اندازی اتصال', 'hesabix-v2'); ?>
							</a>
						</p>
					<?php endif; ?>
				</td>
			</tr>
		</table>

		<h2 style="margin-top:1.5em;"><?php esc_html_e('پل REST برای حسابیکس', 'hesabix-v2'); ?></h2>
		<p class="description"><?php esc_html_e('با این پل، سرور حسابیکس می‌تواند (با توکن) سفارشات، محصولات و مشتریان ووکامرس را بخواند. آدرس پایهٔ API:', 'hesabix-v2'); ?>
			<code dir="ltr" style="user-select:all;"><?php echo esc_html(rtrim((string) $hsx_bridge_base, '/')); ?></code>
		</p>
		<table class="form-table">
			<tr>
				<th scope="row"><?php esc_html_e('فعال‌سازی پل', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="hesabix_v2_bridge_enabled" value="1" <?php checked($hsx_bridge_enabled); ?>>
						<?php esc_html_e('اجازهٔ دسترسی با توکن (پس از ذخیره، توکن را در حسابیکس وارد کنید)', 'hesabix-v2'); ?>
					</label>
					<p class="description">
						<?php
						echo esc_html(
							$hsx_bridge_token_set
								? __('توکن ذخیره شده است. برای چرخش، دکمهٔ زیر را بزنید.', 'hesabix-v2')
								: __('هنوز توکنی ایجاد نشده است.', 'hesabix-v2')
						);
						?>
					</p>
					<p>
						<button type="button" class="button button-secondary" id="hesabix-v2-bridge-generate-token">
							<?php esc_html_e('تولید / چرخش توکن', 'hesabix-v2'); ?>
						</button>
						<span id="hesabix-v2-bridge-token-inline" class="description" dir="ltr" style="display:block;margin-top:8px;"></span>
					</p>
				</td>
			</tr>
		</table>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="sync" hidden>
			<h2 class="screen-reader-text"><?php esc_html_e('تنظیمات همگام‌سازی', 'hesabix-v2'); ?></h2>
		<table class="form-table">
			<tr>
				<th scope="row"><?php _e('همگام‌سازی خودکار محصولات', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="auto_sync_products" value="1" <?php checked($sync_settings['auto_sync_products'] ?? false); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('با ایجاد یا انتشار محصول جدید (وضعیت منتشرشده)، به‌طور خودکار به حسابیکس ارسال شود. پیش‌نویس و کپیِ منتشرنشده همگام نمی‌شوند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('کالای مستثنی در فاکتور سفارش', 'hesabix-v2'); ?></th>
				<td>
					<?php
					$excluded_invoice_line_policy = isset($sync_settings['excluded_invoice_line_policy'])
						? (string) $sync_settings['excluded_invoice_line_policy']
						: 'omit_reduce_totals';
					?>
					<select name="excluded_invoice_line_policy" id="hesabix_v2_excluded_invoice_line_policy" class="regular-text">
						<option value="omit_reduce_totals" <?php selected($excluded_invoice_line_policy, 'omit_reduce_totals'); ?>>
							<?php esc_html_e('حذف سطر مستثنی و کاهش مبلغ فاکتور (پیشنهادی)', 'hesabix-v2'); ?>
						</option>
						<option value="skip_order" <?php selected($excluded_invoice_line_policy, 'skip_order'); ?>>
							<?php esc_html_e('اگر سفارش کالای مستثنی داشته باشد کل فاکتور ساخته نشود', 'hesabix-v2'); ?>
						</option>
					</select>
					<p class="description">
						<?php esc_html_e('در ویرایش محصول ووکامرس زبانهٔ حسابیکس، یا روی دستهٔ محصول، مشخص کنید کالا به کاتالوگ حسابیکس نرود و/یا فروشش در فاکتور نیاید. سیاست بالا فقط برای سفارش مخلوط (چند کالای حسابی و چند کالای مستثنی) است. اگر همهٔ سطرها مستثنی باشند فاکتور ساخته نمی‌شود. مبلغ پرداخت همگام‌شده با فاکتور کاهش‌یافته است، نه با جمع کل سفارش ووکامرس.', 'hesabix-v2'); ?>
					</p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('همگام‌سازی هنگام ویرایش محصول', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_on_product_update" value="1" <?php checked($sync_settings['sync_on_product_update'] ?? false); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('با فعال بودن، تغییرات محصولات منتشرشده طبق «سیاست به‌روزرسانی» زیر به حسابیکس اعمال می‌شود. ذخیرهٔ پیش‌نویس همگام نمی‌شود.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('همگام‌سازی محصول متغیر', 'hesabix-v2'); ?></th>
				<td>
					<?php
					$variation_mode = isset($sync_settings['product_variation_mode'])
						? (string) $sync_settings['product_variation_mode']
						: 'legacy';
					?>
					<select name="product_variation_mode" id="hesabix_v2_product_variation_mode" class="regular-text">
						<option value="legacy" <?php selected($variation_mode, 'legacy'); ?>>
							<?php esc_html_e('Legacy (هر واریانت ووکامرس = یک کالا در حسابیکس)', 'hesabix-v2'); ?>
						</option>
						<option value="native" <?php selected($variation_mode, 'native'); ?>>
							<?php esc_html_e('Native (یک کالا با تفکیک موجودی ویژگی — حداکثر دو بُعد)', 'hesabix-v2'); ?>
						</option>
					</select>
					<p class="description"><?php esc_html_e('پیش‌فرض Legacy است و کالاهای قبلاً همگام‌شده به‌صورت واریانت-کالا تبدیل نمی‌شوند. Native فقط برای محصول متغیر جدید (یا قبلاً Native) با یک یا دو ویژگی واریانت، والد را به یک کالای حسابیکس با ترکیب‌ها می‌فرستد. برای Native باید انبار پیش‌فرض تنظیم شده باشد.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('سیاست به‌روزرسانی محصول از ووکامرس', 'hesabix-v2'); ?></th>
				<td>
					<?php
					$product_sync_preset = isset($sync_settings['product_sync_preset'])
						? (string) $sync_settings['product_sync_preset']
						: Hesabix_V2_Product_Sync_Payload::PRESET_ACCOUNTING;
					?>
					<select name="product_sync_preset" id="hesabix_v2_product_sync_preset" class="regular-text">
						<option value="<?php echo esc_attr(Hesabix_V2_Product_Sync_Payload::PRESET_IMPORT_ONLY); ?>" <?php selected($product_sync_preset, Hesabix_V2_Product_Sync_Payload::PRESET_IMPORT_ONLY); ?>>
							<?php esc_html_e('فقط ایمپورت اولیه (به‌روزرسانی خودکار هیچ فیلدی)', 'hesabix-v2'); ?>
						</option>
						<option value="<?php echo esc_attr(Hesabix_V2_Product_Sync_Payload::PRESET_ACCOUNTING); ?>" <?php selected($product_sync_preset, Hesabix_V2_Product_Sync_Payload::PRESET_ACCOUNTING); ?>>
							<?php esc_html_e('حسابداری‌محور (پیشنهادی — نام از فروشگاه؛ حفظ قیمت خرید و داده‌های مالی)', 'hesabix-v2'); ?>
						</option>
						<option value="<?php echo esc_attr(Hesabix_V2_Product_Sync_Payload::PRESET_LIVE_STORE); ?>" <?php selected($product_sync_preset, Hesabix_V2_Product_Sync_Payload::PRESET_LIVE_STORE); ?>>
							<?php esc_html_e('فروشگاه زنده (نام، قیمت، دسته و … از ووکامرس)', 'hesabix-v2'); ?>
						</option>
						<option value="<?php echo esc_attr(Hesabix_V2_Product_Sync_Payload::PRESET_ADVANCED); ?>" <?php selected($product_sync_preset, Hesabix_V2_Product_Sync_Payload::PRESET_ADVANCED); ?>>
							<?php esc_html_e('پیشرفته (انتخاب فیلد به فیلد)', 'hesabix-v2'); ?>
						</option>
					</select>
					<p class="description"><?php esc_html_e('در ایجاد اولیه (معمولاً هنگام انتشار)، اطلاعات پایه از ووکامرس ساخته می‌شود. در به‌روزرسانی‌های بعدی فقط فیلدهای مجاز این سیاست ارسال می‌شوند. در حالت حسابداری‌محور نام محصول از ووکامرس همگام می‌شود؛ قیمت خرید و داده‌های حسابداری هرگز از ووکامرس بازنویسی نمی‌شوند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tbody id="hesabix-v2-product-sync-field-rows">
			<tr class="hesabix-v2-product-sync-advanced-only">
				<th scope="row"><?php _e('همگام‌سازی نام محصول', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_product_name" value="1" <?php checked(!empty($sync_settings['sync_product_name'])); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
				</td>
			</tr>

			<tr class="hesabix-v2-product-sync-advanced-only">
				<th scope="row"><?php _e('همگام‌سازی توضیحات محصول', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_product_description" value="1" <?php checked(!empty($sync_settings['sync_product_description'])); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php esc_html_e('فقط وقتی در ووکامرس توضیح داشته باشد ارسال می‌شود.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr class="hesabix-v2-product-sync-advanced-only">
				<th scope="row"><?php _e('همگام‌سازی بارکد/SKU', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_product_barcode" value="1" <?php checked(!empty($sync_settings['sync_product_barcode'])); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
				</td>
			</tr>

			<tr class="hesabix-v2-product-sync-field-row">
				<th scope="row"><?php _e('همگام‌سازی دستهٔ محصول با حسابیکس', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_product_categories" value="1" <?php checked(!isset($sync_settings['sync_product_categories']) || !empty($sync_settings['sync_product_categories'])); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('در صورت غیرفعال بودن، محصول بدون دستهٔ حسابیکس ارسال می‌شود.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('تطبیق دسته با نام موجود در حسابیکس', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_category_link_by_name_in_hesabix" value="1" <?php checked(!empty($sync_settings['sync_category_link_by_name_in_hesabix'])); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('اگر دستهٔ ووکامرس هنوز در افزونه نگاشت نشده باشد، قبل از ساخت رکورد جدید، درخت دسته‌های حسابیکس برای همان نام و همان والد جستجو می‌شود و در صورت انطباق، همان شناسه پیوند می‌خورد (برای جلوگیری از تکرار نام).', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr class="hesabix-v2-product-sync-field-row">
				<th scope="row"><?php _e('همگام‌سازی قیمت فروش محصول', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_product_price" value="1" <?php checked($sync_settings['sync_product_price'] ?? false); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php esc_html_e('فقط قیمت فروش از ووکامرس؛ قیمت خرید حسابیکس هرگز از ووکامرس تغییر نمی‌کند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr class="hesabix-v2-product-sync-field-row">
				<th scope="row"><?php _e('ردیابی موجودی در حسابیکس', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_product_stock" value="1" <?php checked($sync_settings['sync_product_stock'] ?? false); ?>>
						<?php _e('فعال کردن پرچم «کنترل موجودی» روی کالا در حسابیکس', 'hesabix-v2'); ?>
					</label>
					<p class="description">
						<?php esc_html_e('این گزینه عدد موجودی را منتقل نمی‌کند؛ فقط مشخص می‌کند کالا در حسابیکس ردیابی شود یا نه. برای عدد موجودی به تب «موجودی» و «موجودی افتتاحیه» مراجعه کنید.', 'hesabix-v2'); ?>
					</p>
				</td>
			</tr>

			<tr class="hesabix-v2-product-sync-field-row">
				<th scope="row"><?php _e('سیاست پرچم کنترل موجودی', 'hesabix-v2'); ?></th>
				<td>
					<select name="track_inventory_policy" id="hesabix_v2_track_inventory_policy" class="regular-text">
						<option value="wc" <?php selected(($sync_settings['track_inventory_policy'] ?? 'wc'), 'wc'); ?>>
							<?php _e('مطابق ووکامرس (تیک «مدیریت موجودی»)', 'hesabix-v2'); ?>
						</option>
						<option value="physical_always" <?php selected(($sync_settings['track_inventory_policy'] ?? 'wc'), 'physical_always'); ?>>
							<?php _e('برای کالاهای فیزیکی همیشه روشن؛ خدمات ردیابی نمی‌شوند', 'hesabix-v2'); ?>
						</option>
						<option value="always_on" <?php selected(($sync_settings['track_inventory_policy'] ?? 'wc'), 'always_on'); ?>>
							<?php _e('همیشه روشن برای همهٔ اقلام ارسالی (کالا و خدمت)', 'hesabix-v2'); ?>
						</option>
						<option value="always_off" <?php selected(($sync_settings['track_inventory_policy'] ?? 'wc'), 'always_off'); ?>>
							<?php _e('همیشه خاموش', 'hesabix-v2'); ?>
						</option>
					</select>
					<p class="description"><?php _e('فقط هنگامی که گزینهٔ بالا فعال است اعمال می‌شود؛ در صورت غیرفعال بودن آن، کنترل موجودی در حسابیکس در همگام‌سازی خاموش می‌ماند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			</tbody>

			<tr>
				<th scope="row"><?php _e('همگام‌سازی خودکار مشتریان', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="auto_sync_customers" value="1" <?php checked($sync_settings['auto_sync_customers'] ?? false); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('ثبت‌نام کاربر با نقش مشتری، ویرایش پروفایل وردپرس، و ذخیرهٔ مشتری از حساب کاربری من ووکامرس (هوک woocommerce_update_customer).', 'hesabix-v2'); ?></p>
					<p class="description">
						<?php
						echo wp_kses_post(
							sprintf(
								/* translators: 1: opening <a>, 2: closing </a> — link wraps «صفحهٔ مشتریان و حسابیکس». */
								__('برای مشاهدهٔ وضعیت هر مشتری و همگام‌سازی تکی یا گروهی با حسابیکس، به %1$sصفحهٔ مشتریان و حسابیکس%2$s بروید.', 'hesabix-v2'),
								'<a href="' . esc_url(admin_url('admin.php?page=hesabix-v2-customers')) . '">',
								'</a>'
							)
						);
						?>
					</p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('همگام‌سازی خودکار سفارشات', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="auto_sync_orders" value="1" <?php checked($sync_settings['auto_sync_orders'] ?? false); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('وقتی غیرفعال باشد، هیچ‌کدام از گزینه‌های زیر اجرا نمی‌شوند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('تعداد آیتم صف در هر اجرای کرون', 'hesabix-v2'); ?></th>
				<td>
					<label for="hesabix_v2_queue_items_per_cron_run">
						<input type="number" name="queue_items_per_cron_run" id="hesabix_v2_queue_items_per_cron_run"
							min="1" max="500" step="1" class="small-text"
							value="<?php echo esc_attr((string) ($sync_settings['queue_items_per_cron_run'] ?? 15)); ?>">
					</label>
					<p class="description">
						<?php _e('در هر بار فراخوانی خودکار پردازشگر صف (کرون هر ۵ دقیقه یا کرون دستی)، حداکثر این تعداد کار در صف همگام‌سازی یکی‌یکی انجام می‌شود؛ شامل سفارش، مشتری و محصولی که از طریق صف آمده باشند.', 'hesabix-v2'); ?>
					</p>
					<p class="description">
						<?php _e('توجه: API حسابیکس در این افزونه هر فاکتور یا شخص را با یک درخواست جدا می‌فرستد؛ این عدد تنها ظرفیت «خالی‌کردن صف» در هر اجرا را زیاد می‌کند نه ادغام چند فاکتور در یک بدنهٔ HTTP.', 'hesabix-v2'); ?>
					</p>
					<p class="description">
						<?php _e('برای مقادیر زیاد از کرون سیستم واقعی برای wp-cron استفاده کنید و در صورت تایم‌اوت PHP، عدد را کم کنید یا فاصلهٔ اجرای کرون را کمتر کنید.', 'hesabix-v2'); ?>
					</p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('ارسال فاکتور: بعد از چک‌اوت', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_order_on_checkout" value="1" <?php checked(!empty($sync_settings['sync_order_on_checkout'])); ?>>
						<?php _e('فعال (پیشنهادی — پس از تکمیل خرید و ذخیره ردیف‌های سفارش)', 'hesabix-v2'); ?>
					</label>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('ارسال فاکتور: پس از پرداخت', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="sync_order_on_payment_complete" value="1" <?php checked(!empty($sync_settings['sync_order_on_payment_complete'])); ?>>
						<?php _e('فعال (هوک woocommerce_payment_complete)', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('در کنار چک‌اوت می‌تواند دوباره همگام‌سازی را برای به‌روز شدن پرداخت اجرا کند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('ارسال فاکتور: با تغییر وضعیت سفارش', 'hesabix-v2'); ?></th>
				<td>
					<fieldset style="max-height:220px;overflow:auto;border:1px solid #ccd0d4;padding:8px;">
						<?php
						$sel = isset($sync_settings['sync_order_on_statuses']) && is_array($sync_settings['sync_order_on_statuses'])
							? $sync_settings['sync_order_on_statuses']
							: array();
						foreach ($wc_status_choices as $slug => $label) :
							?>
							<label style="display:block;margin:4px 0;">
								<input type="checkbox" name="sync_order_on_statuses[]" value="<?php echo esc_attr($slug); ?>"
									<?php checked(in_array($slug, $sel, true)); ?>>
								<?php echo esc_html($label); ?>
								<code style="font-size:11px;">(<?php echo esc_html($slug); ?>)</code>
							</label>
						<?php endforeach; ?>
					</fieldset>
					<p class="description"><?php _e('هر وضعیتی که علامت بزنید، با رسیدن سفارش به همان وضعیت فاکتور در حسابیکس به‌روز می‌شود (در صورت وجود مپینگ، به‌روزرسانی).', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('برگشت از فروش: با وضعیت سفارش', 'hesabix-v2'); ?></th>
				<td>
					<input type="hidden" name="hesabix_v2_sales_return_fields" value="1" />
					<fieldset style="max-height:220px;overflow:auto;border:1px solid #ccd0d4;padding:8px;">
						<?php
						$sr_sel = isset($sync_settings['sales_return_on_statuses']) && is_array($sync_settings['sales_return_on_statuses'])
							? $sync_settings['sales_return_on_statuses']
							: array('cancelled', 'refunded');
						foreach ($wc_status_choices as $slug => $label) :
							if (in_array($slug, array('trash', 'auto-draft', 'checkout-draft', 'draft'), true)) {
								continue;
							}
							?>
							<label style="display:block;margin:4px 0;">
								<input type="checkbox" name="sales_return_on_statuses[]" value="<?php echo esc_attr($slug); ?>"
									<?php checked(in_array($slug, $sr_sel, true)); ?>>
								<?php echo esc_html($label); ?>
								<code style="font-size:11px;">(<?php echo esc_html($slug); ?>)</code>
							</label>
						<?php endforeach; ?>
					</fieldset>
					<p class="description"><?php _e('با رسیدن سفارش همگام‌شده به این وضعیت‌ها، فاکتور فروش قطعی حذف نمی‌شود و برگشت از فروش در حسابیکس ثبت می‌شود. پیش‌فرض: لغو شده و مسترد شده. زباله‌دان رویداد مالی نیست.', 'hesabix-v2'); ?></p>
					<p class="description"><?php _e('وضعیت‌هایی که برای صدور فاکتور فروش انتخاب کرده‌اید اینجا علامت نزنید.', 'hesabix-v2'); ?></p>
					<label style="display:block;margin-top:8px;">
						<input type="checkbox" name="sales_return_on_wc_refund" value="1" <?php checked(!empty($sync_settings['sales_return_on_wc_refund'])); ?>>
						<?php _e('با ثبت بازپرداخت در ووکامرس (حتی اگر وضعیت سفارش عوض نشود) هم برگشت از فروش ساخته شود', 'hesabix-v2'); ?>
					</label>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('ایجاد مشتری از سفارش', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="create_customer_on_order" value="1" <?php checked($sync_settings['create_customer_on_order'] ?? false); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('اگر مشتری در حسابیکس وجود نداشت، ایجاد شود', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('سفارش و بازهٔ سال مالی حسابیکس', 'hesabix-v2'); ?></th>
				<td>
					<select name="order_fiscal_year_date_policy">
						<option value="keep" <?php selected(($sync_settings['order_fiscal_year_date_policy'] ?? 'keep'), 'keep'); ?>>
							<?php _e('بدون تغییر — تاریخ ایجاد سفارش ووکامرس همان تاریخ سند حسابیکس', 'hesabix-v2'); ?>
						</option>
						<option value="clamp" <?php selected(($sync_settings['order_fiscal_year_date_policy'] ?? 'keep'), 'clamp'); ?>>
							<?php _e('اصلاح به بازهٔ سال مالی جاری — اگر سفارش قبل از ابتدای سال باشد، تاریخ سند اولین روز سال؛ اگر بعد از انتهای سال باشد، آخرین روز سال (پرداخت‌های همراه فاکتور در صورت نیاز هم‌سو می‌شوند)', 'hesabix-v2'); ?>
						</option>
						<option value="skip" <?php selected(($sync_settings['order_fiscal_year_date_policy'] ?? 'keep'), 'skip'); ?>>
							<?php _e('عدم همگام‌سازی — اگر تاریخ سفارش خارج از سال مالی جاری باشد، فاکتور ارسال نمی‌شود', 'hesabix-v2'); ?>
						</option>
					</select>
					<p class="description"><?php _e('بازهٔ سال از API سال مالی «جاری» حسابیکس خوانده می‌شود و حداکثر یک ساعت کش می‌شود. اگر دریافت بازه ممکن نباشد، رفتار «بدون تغییر» اعمال می‌شود و یک هشدار در لاگ ثبت می‌گردد.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
		</table>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="invoice" hidden>
			<input type="hidden" name="hesabix_v2_invoice_tab_fields" value="1" />
			<h2 class="screen-reader-text"><?php esc_html_e('تنظیمات فاکتور', 'hesabix-v2'); ?></h2>
		<table class="form-table">
			<tr>
				<th scope="row"><?php _e('نوع سند در حسابیکس', 'hesabix-v2'); ?></th>
				<td>
					<label style="display:block;margin-bottom:6px;">
						<input type="radio" name="invoice_doc_mode" value="final" <?php checked(empty($sync_settings['invoice_is_proforma'])); ?>>
						<?php _e('فاکتور / سند قطعی (غیر پیش‌فاکتور)', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;">
						<input type="radio" name="invoice_doc_mode" value="proforma" <?php checked(!empty($sync_settings['invoice_is_proforma'])); ?>>
						<?php _e('پیش‌فاکتور / پیش‌نویس (is_proforma)', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('برای قطعی‌شدن فروش و ثبت خودکار خروج انبار همسو با گزارش موجودی، گزینهٔ فاکتور قطعی را انتخاب کنید. برای پیش‌فاکتور، حسابیکس حواله انبار از روی همین فاکتور تا قبل از قطعی ایجاد نمی‌کند؛ با همگام‌سازی دوباره و ارسال is_proforma=false، فاکتور در حسابیکس قطعی و حواله طبق تنظیم کسب‌وکار ساخته می‌شود.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr class="hesabix-v2-proforma-finalize-settings">
				<th scope="row"><?php _e('ارتقاء پیش‌فاکتور به قطعی در حسابیکس', 'hesabix-v2'); ?></th>
				<td>
					<label style="display:block;margin-bottom:8px;">
						<input type="checkbox" name="finalize_proforma_on_paid" value="1" <?php checked(!empty($sync_settings['finalize_proforma_on_paid'])); ?>>
						<?php _e('وقتی سفارش در ووکامرس «پرداخت‌شده» شد، در همگام بعدی به‌صورت فاکتور قطعی به‌روزرسانی شود (هوک woocommerce_payment_complete؛ بدون نیاز به تیک «ارسال فاکتور: پس از پرداخت»)', 'hesabix-v2'); ?>
					</label>
					<p class="description" style="margin:8px 0 6px;"><?php _e('یا وقتی وضعیت سفارش به یکی از این موارد رسید تا با همگام‌سازی مجدد، فاکتور قطعی به حسابیکس فرستاده شود (حتی اگر آن وضعیت در لیست بالای «ارسال با تغییر وضعیت» انتخاب نشده باشد):', 'hesabix-v2'); ?></p>
					<fieldset style="max-height:220px;overflow:auto;border:1px solid #ccd0d4;padding:8px;">
						<?php
						$fp_sel = isset($sync_settings['finalize_proforma_order_statuses']) && is_array($sync_settings['finalize_proforma_order_statuses'])
							? $sync_settings['finalize_proforma_order_statuses']
							: array();
						foreach ($wc_status_choices as $slug => $label) :
							?>
							<label style="display:block;margin:4px 0;">
								<input type="checkbox" name="finalize_proforma_order_statuses[]" value="<?php echo esc_attr($slug); ?>"
									<?php checked(in_array($slug, $fp_sel, true)); ?>>
								<?php echo esc_html($label); ?>
								<code style="font-size:11px;">(<?php echo esc_html($slug); ?>)</code>
							</label>
						<?php endforeach; ?>
					</fieldset>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('برچسب «منبع فروش»', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="invoice_tag_website_enabled" value="1" <?php checked(!empty($sync_settings['invoice_tag_website_enabled'])); ?>>
						<?php _e('اختصاص برچسب با نام زیر (در صورت نبود، در حسابیکس ساخته می‌شود)', 'hesabix-v2'); ?>
					</label>
					<p>
						<input type="text" name="invoice_tag_website_name" class="regular-text" value="<?php echo esc_attr($sync_settings['invoice_tag_website_name']); ?>">
					</p>
					<p class="description"><?php _e('پیش‌فرض «فروش سایت» با برچسب‌های اولیه حسابیکس هم‌خوان است؛ می‌توانید مثلاً «وب سایت» بگذارید.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('شناسه برچسب‌های اضافی', 'hesabix-v2'); ?></th>
				<td>
					<select name="invoice_extra_tag_ids[]" id="hesabix_v2_invoice_extra_tag_select" multiple size="8" class="regular-text hesabix-v2-invoice-extra-tags-select" dir="ltr" style="min-width:min(420px,100%);display:block;max-width:100%;"></select>
					<button type="button" id="hesabix_v2_load_invoice_tags" class="button button-secondary" style="margin-top:8px;"><?php _e('بارگذاری فهرست برچسب‌ها از حسابیکس', 'hesabix-v2'); ?></button>
					<span id="hesabix_v2_invoice_tags_status" class="description hesabix-v2-invoice-tags-status" style="margin-right:8px;" aria-live="polite"></span>
					<p class="description"><?php _e('پس از بارگذاری، برچسب‌های حسابیکس در لیست نمایش داده می‌شوند؛ موارد دلخواه را انتخاب کنید (در ویندوز و لینوکس Ctrl، در مک ⌘ برای چند انتخاب). مقادیر ذخیره‌شده با بارگذاری خودکار صفحه اعمال می‌شوند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('ثبت هزینه حمل ووکامرس', 'hesabix-v2'); ?></th>
				<td>
					<label style="display:block;margin-bottom:6px;">
						<input type="radio" name="shipping_line_mode" value="service" <?php checked(($sync_settings['shipping_line_mode'] ?? 'service'), 'service'); ?>>
						<?php _e('به‌عنوان خدمت در خطوط فاکتور (رفتار فعلی)', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;margin-bottom:8px;">
						<input type="radio" name="shipping_line_mode" value="account_adjustment" <?php checked(($sync_settings['shipping_line_mode'] ?? 'service'), 'account_adjustment'); ?>>
						<?php _e('به‌عنوان ردیف حساب درآمد حمل، خارج از محاسبه سود فاکتور', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('در حالت ردیف حساب، مبلغ حمل به جمع و سند حسابداری فاکتور اضافه می‌شود اما در گزارش سود فاکتور به‌عنوان سود کالا/خدمت محاسبه نمی‌گردد.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr class="hesabix-v2-shipping-account-row">
				<th scope="row"><?php _e('حساب درآمد حمل', 'hesabix-v2'); ?></th>
				<td>
					<select name="shipping_adjustment_account_id" id="hesabix_v2_shipping_adjustment_account_id" class="regular-text">
						<option value="0"><?php _e('— انتخاب حساب —', 'hesabix-v2'); ?></option>
						<?php if ($saved_shipping_adjustment_account_id > 0) : ?>
							<option value="<?php echo esc_attr((string) $saved_shipping_adjustment_account_id); ?>" selected><?php echo esc_html(sprintf(__('حساب ذخیره‌شده #%d', 'hesabix-v2'), $saved_shipping_adjustment_account_id)); ?></option>
						<?php endif; ?>
					</select>
					<button type="button" id="hesabix_v2_load_shipping_accounts" class="button button-secondary" style="margin-right:8px;"><?php _e('بارگذاری حساب‌ها از حسابیکس', 'hesabix-v2'); ?></button>
					<span id="hesabix_v2_shipping_account_status" class="description" style="margin-right:8px;" aria-live="polite"></span>
					<p class="description"><?php _e('پیشنهاد پیش‌فرض حساب «60104 — درآمد حمل کالا» است. اگر حساب انتخاب نشود، افزونه هنگام همگام‌سازی تلاش می‌کند همین حساب را از چارت حساب‌ها پیدا کند.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('ثبت Fee / کارمزد سفارش ووکامرس', 'hesabix-v2'); ?></th>
				<td>
					<p class="description" style="margin-top:0;"><?php _e('برای کارمزدهایی که روی سفارش به مشتری اضافه می‌شود (مثل اقساطی). کارمزد تسویه درگاه در بخش بعدی تنظیم می‌شود.', 'hesabix-v2'); ?></p>
					<label style="display:block;margin:8px 0 6px;">
						<input type="radio" name="fee_line_mode" value="service" <?php checked($fee_line_mode, 'service'); ?>>
						<?php _e('خط خدمت «کارمزد و هزینه سفارش» (پیش‌فرض، رفتار قبلی)', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;margin-bottom:8px;">
						<input type="radio" name="fee_line_mode" value="account_adjustment" <?php checked($fee_line_mode, 'account_adjustment'); ?>>
						<?php _e('اضافات فاکتور — حساب درآمد خدمات (60101)', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;margin-bottom:6px;">
						<?php _e('Fee منفی ووکامرس:', 'hesabix-v2'); ?>
					</label>
					<label style="display:inline-block;margin-left:12px;">
						<input type="radio" name="fee_negative_mode" value="line_discount" <?php checked($fee_negative_mode, 'line_discount'); ?>>
						<?php _e('تخفیف خط (رفتار قبلی)', 'hesabix-v2'); ?>
					</label>
					<label style="display:inline-block;margin-right:12px;">
						<input type="radio" name="fee_negative_mode" value="deduction_adjustment" <?php checked($fee_negative_mode, 'deduction_adjustment'); ?>>
						<?php _e('کسورات فاکتور — هزینه کارمزد بانکی (70902)', 'hesabix-v2'); ?>
					</label>
					<p style="margin:10px 0 6px;">
						<label>
							<input type="checkbox" name="fee_exclude_from_profit" value="1" <?php checked($fee_exclude_from_profit); ?>>
							<?php _e('خارج از محاسبه سود فاکتور (توصیه‌شده برای کارمزد درگاه/اقساط)', 'hesabix-v2'); ?>
						</label>
					</p>
				</td>
			</tr>
			<tr class="hesabix-v2-fee-income-account-row">
				<th scope="row"><?php _e('حساب درآمد کارمزد سفارش', 'hesabix-v2'); ?></th>
				<td>
					<select name="fee_adjustment_account_id" id="hesabix_v2_fee_adjustment_account_id" class="regular-text">
						<option value="0"><?php _e('— انتخاب حساب —', 'hesabix-v2'); ?></option>
						<?php if ($saved_fee_adjustment_account_id > 0) : ?>
							<option value="<?php echo esc_attr((string) $saved_fee_adjustment_account_id); ?>" selected><?php echo esc_html(sprintf(__('حساب ذخیره‌شده #%d', 'hesabix-v2'), $saved_fee_adjustment_account_id)); ?></option>
						<?php endif; ?>
					</select>
					<button type="button" id="hesabix_v2_load_fee_accounts" class="button button-secondary" style="margin-right:8px;"><?php _e('بارگذاری حساب‌ها', 'hesabix-v2'); ?></button>
					<span id="hesabix_v2_fee_account_status" class="description" style="margin-right:8px;" aria-live="polite"></span>
					<p class="description"><?php _e('پیش‌فرض: 60101 — درآمد حاصل از فروش خدمات.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr class="hesabix-v2-fee-deduction-account-row">
				<th scope="row"><?php _e('حساب کسورات Fee منفی', 'hesabix-v2'); ?></th>
				<td>
					<select name="fee_deduction_account_id" id="hesabix_v2_fee_deduction_account_id" class="regular-text">
						<option value="0"><?php _e('— انتخاب حساب —', 'hesabix-v2'); ?></option>
						<?php if ($saved_fee_deduction_account_id > 0) : ?>
							<option value="<?php echo esc_attr((string) $saved_fee_deduction_account_id); ?>" selected><?php echo esc_html(sprintf(__('حساب ذخیره‌شده #%d', 'hesabix-v2'), $saved_fee_deduction_account_id)); ?></option>
						<?php endif; ?>
					</select>
					<p class="description"><?php _e('پیش‌فرض: 70902 — کارمزد خدمات بانکی.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('کارمزد تسویه درگاه (سند دریافت)', 'hesabix-v2'); ?></th>
				<td>
					<p class="description" style="margin-top:0;"><?php _e('مبلغی که درگاه از واریز پذیرنده کسر می‌کند؛ در سند دریافت همراه فاکتور با حساب 70902 ثبت می‌شود. مبلغ دریافتی مشتری تغییر نمی‌کند.', 'hesabix-v2'); ?></p>
					<select name="gateway_settlement_mode" id="hesabix_v2_gateway_settlement_mode" class="regular-text">
						<option value="off" <?php selected($gateway_settlement_mode, 'off'); ?>><?php _e('غیرفعال', 'hesabix-v2'); ?></option>
						<option value="percent" <?php selected($gateway_settlement_mode, 'percent'); ?>><?php _e('درصد ثابت از مبلغ سفارش', 'hesabix-v2'); ?></option>
						<option value="fixed" <?php selected($gateway_settlement_mode, 'fixed'); ?>><?php _e('مبلغ ثابت', 'hesabix-v2'); ?></option>
						<option value="rules" <?php selected($gateway_settlement_mode, 'rules'); ?>><?php _e('قواعد بر اساس روش پرداخت', 'hesabix-v2'); ?></option>
						<option value="order_meta" <?php selected($gateway_settlement_mode, 'order_meta'); ?>><?php _e('خواندن از متای سفارش', 'hesabix-v2'); ?></option>
					</select>
					<p class="hesabix-v2-gateway-settle-percent" style="margin-top:10px;">
						<label><?php _e('درصد کارمزد (۰–۱۰۰):', 'hesabix-v2'); ?>
							<input type="number" name="gateway_settlement_percent" class="small-text" min="0" max="100" step="0.01" value="<?php echo esc_attr((string) $gateway_settlement_percent); ?>">
						</label>
					</p>
					<p class="hesabix-v2-gateway-settle-fixed" style="margin-top:10px;">
						<label><?php _e('مبلغ ثابت کارمزد:', 'hesabix-v2'); ?>
							<input type="number" name="gateway_settlement_fixed" class="regular-text" min="0" step="1" value="<?php echo esc_attr((string) $gateway_settlement_fixed); ?>">
						</label>
					</p>
					<p class="hesabix-v2-gateway-settle-rules" style="margin-top:10px;">
						<label for="hesabix_v2_gateway_settlement_rules"><?php _e('قواعد (هر خط: payment_method|درصد|مبلغ_ثابت)', 'hesabix-v2'); ?></label><br>
						<textarea name="gateway_settlement_rules" id="hesabix_v2_gateway_settlement_rules" rows="4" class="large-text code" dir="ltr"><?php echo esc_textarea($gateway_settlement_rules); ?></textarea>
						<span class="description"><?php _e('مثال: digipay|2.5|0 یا zarinpal|1|5000', 'hesabix-v2'); ?></span>
					</p>
					<p class="hesabix-v2-gateway-settle-meta" style="margin-top:10px;">
						<label><?php _e('کلید متای سفارش:', 'hesabix-v2'); ?>
							<input type="text" name="gateway_settlement_meta_key" class="regular-text" value="<?php echo esc_attr($gateway_settlement_meta_key); ?>" dir="ltr">
						</label>
						<span class="description"><?php _e('در صورت خالی بودن، کلیدهای رایج (_gateway_settlement_fee, _transaction_fee, …) امتحان می‌شوند.', 'hesabix-v2'); ?></span>
					</p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('ارز فاکتور (حسابیکس)', 'hesabix-v2'); ?></th>
				<td>
					<select name="hesabix_v2_currency_id" id="hesabix_v2_currency_id" class="regular-text">
						<option value="0" <?php selected($saved_currency_id, 0); ?>><?php _e('ارز پیش‌فرض کسب‌وکار در حسابیکس', 'hesabix-v2'); ?></option>
					</select>
					<p class="description"><?php _e('لیست از حسابیکس بارگذاری می‌شود (همراه انبار و بانک). اگر ارز فروشگاه ووکامرس با ارز انتخاب‌شده یکی نباشد — به‌جز جفت تومان/ریال طبق تنظیمات — همگام‌سازی متوقف می‌شود.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('انبار پیش‌فرض', 'hesabix-v2'); ?></th>
				<td>
					<select name="hesabix_v2_default_warehouse_id" id="hesabix_v2_default_warehouse_id" class="regular-text">
						<option value=""><?php _e('— انتخاب انبار —', 'hesabix-v2'); ?></option>
					</select>
					<button type="button" id="hesabix_v2_load_warehouses_banks" class="button button-secondary" style="margin-right: 8px;"><?php _e('بارگذاری از حسابیکس', 'hesabix-v2'); ?></button>
					<span id="hesabix_v2_wh_bank_status" class="description"></span>
					<p class="description"><?php _e('برای خروج از انبار در فاکتور فروش. هنگام باز شدن این صفه لیست از حسابیکس بارگذاری می‌شود؛ در صورت نیاز دکمه را دوباره بزنید.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('انبار در خطوط فاکتور فروش', 'hesabix-v2'); ?></th>
				<td>
					<label style="display:inline-flex;align-items:center;gap:6px;margin-right:16px;">
						<input type="radio" name="invoice_wh_resolution" value="default" <?php checked($inv_wh_cfg['resolution'], 'default'); ?>>
						<?php _e('همیشه انبار پیش‌فرض (بالا)', 'hesabix-v2'); ?>
					</label>
					<label style="display:inline-flex;align-items:center;gap:6px;">
						<input type="radio" name="invoice_wh_resolution" value="rules" <?php checked($inv_wh_cfg['resolution'], 'rules'); ?>>
						<?php _e('اولویت طبق جدول (روش حمل، سپس منطقه ارسال، سپس پیش‌فرض)', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('برای هر سفارش یک انبار واحد برای تمام اقلام فاکتور انتخاب می‌شود. قوانین به‌ترتیب از بالا به پایین ارزیابی می‌شوند؛ اولین تطبیق برنده است. شناسه منطقه را از فروشگاه ووکامرس ← تنظیمات ← حمل‌ونقل ببینید (۱، ۲، …؛ «مکان‌های تحت پوشش» معمولاً ۰). کمبوی انبار با همان بارگذاری «انبار و بانک» از حسابیکس پر می‌شود.', 'hesabix-v2'); ?></p>
					<table id="hesabix_v2_inv_wh_rules_table" class="widefat striped" style="max-width:720px;margin-top:10px;">
						<thead>
							<tr>
								<th><?php _e('نوع', 'hesabix-v2'); ?></th>
								<th><?php _e('کلید', 'hesabix-v2'); ?></th>
								<th><?php _e('انبار (حسابیکس)', 'hesabix-v2'); ?></th>
							</tr>
						</thead>
						<tbody>
							<?php
							for ($rii = 0; $rii < 12; $rii++) :
								$rr = isset($inv_wh_cfg['rules'][ $rii ]) ? $inv_wh_cfg['rules'][ $rii ] : array();
								$r_type = isset($rr['type']) ? $rr['type'] : '';
								$r_key = isset($rr['key']) ? $rr['key'] : '';
								?>
								<tr>
									<td>
										<select name="inv_wh_r_type[]">
											<option value=""><?php _e('—', 'hesabix-v2'); ?></option>
											<option value="shipping_method" <?php selected($r_type, 'shipping_method'); ?>><?php _e('روش حمل', 'hesabix-v2'); ?></option>
											<option value="shipping_zone" <?php selected($r_type, 'shipping_zone'); ?>><?php _e('منطقه ارسال', 'hesabix-v2'); ?></option>
										</select>
									</td>
									<td>
										<input type="text" name="inv_wh_r_key[]" class="regular-text" dir="ltr" style="max-width:100%;"
											value="<?php echo esc_attr($r_key); ?>"
											placeholder="<?php echo esc_attr__('flat_rate:12 یا 2', 'hesabix-v2'); ?>">
									</td>
									<td>
										<select name="inv_wh_r_wid[]" class="hesabix-v2-inv-wh-select regular-text" style="max-width:220px;">
											<option value=""><?php _e('— انتخاب —', 'hesabix-v2'); ?></option>
										</select>
									</td>
								</tr>
								<?php
							endfor;
							?>
						</tbody>
					</table>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('کشش موجودی به ووکامرس', 'hesabix-v2'); ?></th>
				<td>
					<label style="display:block;margin-bottom:8px;">
						<input type="checkbox" name="stock_pull_enabled" value="1" <?php checked(!empty($stock_pull_opts['enabled'])); ?>>
						<?php _e('زمان‌بندی خودکار از حسابیکس (Cron وردپرس)', 'hesabix-v2'); ?>
					</label>
					<p class="description" style="margin-bottom:12px;">
						<?php _e('موجودی قابل‌فروش ووکامرس از گزارش انبار حسابیکس محاسبه و روی هر محصول متصل به‌روز می‌شود. نیاز به دسترسی گزارش (reports.view) برای کلید API دارد. جمع از چند انبار طبق حالت زیر خواهد بود.', 'hesabix-v2'); ?>
					</p>
					<label style="display:inline-flex;align-items:center;gap:6px;margin-right:16px;margin-bottom:6px;">
						<input type="radio" name="stock_pull_warehouse_scope" value="default" <?php checked($stock_pull_opts['warehouse_scope'], 'default'); ?>>
						<?php _e('فقط انبار پیش‌فرض (بالا)', 'hesabix-v2'); ?>
					</label>
					<label style="display:inline-flex;align-items:center;gap:6px;margin-right:16px;margin-bottom:6px;">
						<input type="radio" name="stock_pull_warehouse_scope" value="selected" <?php checked($stock_pull_opts['warehouse_scope'], 'selected'); ?>>
						<?php _e('انبارهای انتخابی (جمع موجودی)', 'hesabix-v2'); ?>
					</label>
					<label style="display:inline-flex;align-items:center;gap:6px;margin-bottom:6px;">
						<input type="radio" name="stock_pull_warehouse_scope" value="all" <?php checked($stock_pull_opts['warehouse_scope'], 'all'); ?>>
						<?php _e('همه انبارها (جمع)', 'hesabix-v2'); ?>
					</label>
					<p style="margin:10px 0 6px;"><?php _e('انتخاب انبارها برای حالت «انبارهای انتخابی»:', 'hesabix-v2'); ?></p>
					<select name="stock_pull_warehouse_ids[]" id="hesabix_v2_stock_pull_wh_select" multiple size="6" style="min-width:280px;display:block;"></select>
					<p class="description"><?php _e('پس از «بارگذاری از حسابیکس»، این لیست پر می‌شود (Ctrl برای چند انتخاب).', 'hesabix-v2'); ?></p>
					<p style="margin-top:12px;">
						<label>
							<?php _e('فاصله اجرای Cron (دقیقه)', 'hesabix-v2'); ?>
							<input type="number" name="stock_pull_cron_minutes" min="5" max="180" step="1" style="width:5em;margin-right:8px;"
								value="<?php echo esc_attr((string) (int) $stock_pull_opts['cron_minutes']); ?>">
						</label>
					</p>
					<label style="display:block;margin:10px 0;">
						<input type="checkbox" name="stock_pull_force_manage_stock" value="1" <?php checked(!empty($stock_pull_opts['force_manage_stock'])); ?>>
						<?php _e('روشن کردن «مدیریت موجودی» در ووکامرس هنگام به‌روزرسانی', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;margin:10px 0;">
						<input type="checkbox" name="stock_pull_disable_wc_reduce" value="1" <?php checked(!empty($stock_pull_opts['disable_wc_stock_reduction'])); ?>>
						<?php _e('کاهش خودکار موجودی ووکامرس هنگام سفارش را غیرفعال کن تا با خروج انبار حسابیکس تداخل نداشته باشد؛ بعد از هر سفارش تا اجرای «کشش موجودی» ممکن است عدد ویترین عقب بمانَد.', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;margin:10px 0;">
						<input type="checkbox" name="stock_pull_skip_zero_overwrite" value="1" <?php checked(!empty($stock_pull_opts['skip_zero_overwrite'])); ?>>
						<?php _e('اگر حسابیکس موجودی ۰ گزارش کند ولی فروشگاه عدد مثبت دارد، موجودی ووکامرس را صفر نکن (محافظ overwrite صفر).', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;margin:10px 0;">
						<input type="checkbox" name="stock_pull_skip_preorder_overwrite" value="1" <?php checked(!empty($stock_pull_opts['skip_preorder_overwrite'])); ?>>
						<?php _e('کالای پیش‌خرید/بک‌اوردر ووکامرس را با موجودی ۰ یا منفی حسابیکس از پیش‌خرید نینداز (پوش و cron).', 'hesabix-v2'); ?>
					</label>
					<p class="description" style="margin-bottom:8px;">
						<?php esc_html_e('دکمهٔ «اجرا هم‌اکنون» حتی وقتی Cron خاموش است کار می‌کند. برای همگام‌سازی خودکار پس از فاکتور خرید، منبع حقیقت را «حسابیکس» بگذارید و «پذیرش پوش از حسابیکس» را در تب موجودی فعال کنید.', 'hesabix-v2'); ?>
					</p>
					<p>
						<button type="button" class="button" id="hesabix_v2_stock_pull_now_btn"><?php _e('اجرا هم‌اکنون', 'hesabix-v2'); ?></button>
						<span id="hesabix_v2_stock_pull_now_status" class="description" style="margin-right:12px;"></span>
					</p>
					<?php if (!empty($stock_pull_last['at'])) : ?>
						<p class="description">
							<?php
							echo esc_html(
								sprintf(
									/* translators: 1: datetime, 2: message */
									__('آخرین کشش: %1$s — %2$s', 'hesabix-v2'),
									(string) $stock_pull_last['at'],
									(string) ($stock_pull_last['message'] ?? '')
								)
							);
							?>
						</p>
					<?php endif; ?>
				</td>
			</tr>
			<tr>
				<th scope="row"><?php _e('ثبت پرداخت فاکتور در', 'hesabix-v2'); ?></th>
				<td>
					<label style="display:block;margin-bottom:6px;">
						<input type="radio" name="hesabix_v2_invoice_payment_destination" value="bank" <?php checked($invoice_payment_destination, 'bank'); ?>>
						<?php _e('حساب بانکی', 'hesabix-v2'); ?>
					</label>
					<label style="display:block;">
						<input type="radio" name="hesabix_v2_invoice_payment_destination" value="cash_register" <?php checked($invoice_payment_destination, 'cash_register'); ?>>
						<?php _e('صندوق', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('برای سفارش‌های پرداخت‌شده، سند دریافت در حسابیکس به این مقصد ثبت می‌شود (فاکتور غیر پیش‌فاکتور). حساب انتخاب‌شده باید با ارز فاکتور هم‌خوان باشد.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
			<tr class="hesabix-v2-pay-row hesabix-v2-pay-bank">
				<th scope="row"><?php _e('حساب بانکی پیش‌فرض', 'hesabix-v2'); ?></th>
				<td>
					<select name="hesabix_v2_default_bank_id" id="hesabix_v2_default_bank_id" class="regular-text">
						<option value=""><?php _e('— انتخاب حساب بانکی —', 'hesabix-v2'); ?></option>
					</select>
				</td>
			</tr>
			<tr class="hesabix-v2-pay-row hesabix-v2-pay-cash">
				<th scope="row"><?php _e('صندوق پیش‌فرض', 'hesabix-v2'); ?></th>
				<td>
					<select name="hesabix_v2_default_cash_register_id" id="hesabix_v2_default_cash_register_id" class="regular-text">
						<option value=""><?php _e('— انتخاب صندوق —', 'hesabix-v2'); ?></option>
					</select>
				</td>
			</tr>
		</table>
		<script>
		(function($){
			var savedWarehouse = '<?php echo esc_js((string) get_option('hesabix_v2_default_warehouse_id', '')); ?>';
			var savedBank = '<?php echo esc_js((string) get_option('hesabix_v2_default_bank_id', '')); ?>';
			var savedCashRegister = '<?php echo esc_js((string) $saved_cash_register_id); ?>';
			var savedCurrency = '<?php echo esc_js((string) $saved_currency_id); ?>';
			var savedShippingAdjustmentAccountId = <?php echo (int) $saved_shipping_adjustment_account_id; ?>;
			var savedFeeAdjustmentAccountId = <?php echo (int) $saved_fee_adjustment_account_id; ?>;
			var savedFeeDeductionAccountId = <?php echo (int) $saved_fee_deduction_account_id; ?>;
			var savedStockPullWhIds = <?php echo wp_json_encode(array_values(array_map('intval', isset($stock_pull_opts['warehouse_ids']) ? $stock_pull_opts['warehouse_ids'] : array()))); ?>;
			var savedInvoiceWhRuleIds = <?php echo wp_json_encode(array_map('intval', $inv_wh_saved_wids)); ?>;
			var savedInvoiceExtraTagIds = <?php echo wp_json_encode(array_values(array_map('intval', $saved_invoice_extra_tag_ids))); ?>;
			var invoiceTagOrphanSuffix = <?php echo wp_json_encode(__('(ذخیره‌شده)', 'hesabix-v2')); ?>;

			function hesabixV2FillInvoiceWarehouseRuleSelects(warehouses) {
				var warehousesList = warehouses || [];
				var pickLabelEmpty = <?php echo wp_json_encode(__('— انتخاب —', 'hesabix-v2')); ?>;
				$('#hesabix_v2_inv_wh_rules_table .hesabix-v2-inv-wh-select').each(function(index){
					var $sel = $(this);
					var prev = $sel.val();
					var fallback = '';
					if (savedInvoiceWhRuleIds && typeof savedInvoiceWhRuleIds[index] !== 'undefined' && savedInvoiceWhRuleIds[index] > 0) {
						fallback = String(savedInvoiceWhRuleIds[index]);
					}
					$sel.empty().append($('<option></option>').val('').text(pickLabelEmpty));
					warehousesList.forEach(function(w){
						var lbl = (w.code ? String(w.code) + ' — ' : '') + (w.name || String(w.id));
						$sel.append($('<option></option>').val(String(w.id)).text(lbl));
					});
					var desired = prev || fallback;
					if (desired !== '') {
						$sel.val(desired);
					}
				});
			}

			function hesabixV2TogglePaymentRows() {
				var v = $('input[name="hesabix_v2_invoice_payment_destination"]:checked').val();
				$('.hesabix-v2-pay-bank').toggle(v === 'bank');
				$('.hesabix-v2-pay-cash').toggle(v === 'cash_register');
			}
			$('input[name="hesabix_v2_invoice_payment_destination"]').on('change', hesabixV2TogglePaymentRows);
			hesabixV2TogglePaymentRows();

			function hesabixV2ToggleShippingAccountRow() {
				var mode = $('input[name="shipping_line_mode"]:checked').val() || 'service';
				$('.hesabix-v2-shipping-account-row').toggle(mode === 'account_adjustment');
			}
			$('input[name="shipping_line_mode"]').on('change', hesabixV2ToggleShippingAccountRow);
			hesabixV2ToggleShippingAccountRow();

			function hesabixV2FillShippingAccountSelect(accounts) {
				var $sel = $('#hesabix_v2_shipping_adjustment_account_id');
				if (!$sel.length) {
					return;
				}
				var keep = $sel.val();
				var desired = (keep && keep !== '0') ? keep : (savedShippingAdjustmentAccountId > 0 ? String(savedShippingAdjustmentAccountId) : '');
				$sel.empty().append($('<option></option>').val('0').text('<?php echo esc_js(__('— انتخاب حساب —', 'hesabix-v2')); ?>'));
				(accounts || []).forEach(function(a){
					if (!a || !a.id) {
						return;
					}
					var label = a.label || (((a.code || '') ? String(a.code) + ' — ' : '') + (a.name || String(a.id)));
					var $opt = $('<option></option>').val(String(a.id)).text(label);
					if (a.code) {
						$opt.attr('data-code', String(a.code));
					}
					$sel.append($opt);
				});
				if (desired !== '') {
					$sel.val(desired);
				}
				if (($sel.val() === null || $sel.val() === '0') && !desired) {
					var $default = $sel.find('option[data-code="60104"]').first();
					if ($default.length) {
						$sel.val($default.val());
					}
				}
				if (desired !== '' && ($sel.val() === null || $sel.val() === '0')) {
					$sel.append($('<option></option>').val(desired).text(desired + ' — ' + invoiceTagOrphanSuffix).prop('selected', true));
				}
			}

			function hesabixV2LoadShippingAccounts(isAuto) {
				var $btn = $('#hesabix_v2_load_shipping_accounts');
				var $st = $('#hesabix_v2_shipping_account_status');
				if (!$btn.length) {
					return;
				}
				if (!isAuto) {
					$btn.prop('disabled', true);
					$st.text('<?php echo esc_js(__('در حال بارگذاری...', 'hesabix-v2')); ?>').css('color', '');
				}
				$.post(hesabix_v2_ajax.ajax_url, {
					action: 'hesabix_v2_opening_inventory_accounts',
					nonce: hesabix_v2_ajax.nonce
				}).done(function(res){
					var accounts = (res && res.success && res.data && res.data.accounts) ? res.data.accounts : [];
					hesabixV2FillShippingAccountSelect(accounts);
					if (!isAuto) {
						$st.text(accounts.length ? '<?php echo esc_js(__('بارگذاری شد.', 'hesabix-v2')); ?>' : '<?php echo esc_js(__('حسابی برنگشت.', 'hesabix-v2')); ?>').css('color', accounts.length ? 'green' : 'red');
					}
				}).fail(function(){
					if (!isAuto) {
						$st.text('<?php echo esc_js(__('خطا در ارتباط با سرور', 'hesabix-v2')); ?>').css('color', 'red');
					}
				}).always(function(){
					if (!isAuto) {
						$btn.prop('disabled', false);
					}
				});
			}

			$('#hesabix_v2_load_shipping_accounts').on('click', function(){
				hesabixV2LoadShippingAccounts(false);
			});

			function hesabixV2ToggleFeeAccountRows() {
				var feeMode = $('input[name="fee_line_mode"]:checked').val() || 'service';
				var negMode = $('input[name="fee_negative_mode"]:checked').val() || 'line_discount';
				$('.hesabix-v2-fee-income-account-row').toggle(feeMode === 'account_adjustment');
				$('.hesabix-v2-fee-deduction-account-row').toggle(negMode === 'deduction_adjustment');
			}
			$('input[name="fee_line_mode"], input[name="fee_negative_mode"]').on('change', hesabixV2ToggleFeeAccountRows);
			hesabixV2ToggleFeeAccountRows();

			function hesabixV2FillFeeAccountSelect($sel, accounts, savedId, defaultCode) {
				if (!$sel.length) {
					return;
				}
				var keep = $sel.val();
				var desired = (keep && keep !== '0') ? keep : (savedId > 0 ? String(savedId) : '');
				$sel.empty().append($('<option></option>').val('0').text('<?php echo esc_js(__('— انتخاب حساب —', 'hesabix-v2')); ?>'));
				(accounts || []).forEach(function(a){
					if (!a || !a.id) {
						return;
					}
					var label = a.label || (((a.code || '') ? String(a.code) + ' — ' : '') + (a.name || String(a.id)));
					var $opt = $('<option></option>').val(String(a.id)).text(label);
					if (a.code) {
						$opt.attr('data-code', String(a.code));
					}
					$sel.append($opt);
				});
				if (desired !== '') {
					$sel.val(desired);
				}
				if (($sel.val() === null || $sel.val() === '0') && defaultCode) {
					var $def = $sel.find('option[data-code="' + defaultCode + '"]').first();
					if ($def.length) {
						$sel.val($def.val());
					}
				}
			}

			function hesabixV2LoadFeeAccounts(isAuto) {
				var $btn = $('#hesabix_v2_load_fee_accounts');
				var $st = $('#hesabix_v2_fee_account_status');
				if (!$btn.length) {
					return;
				}
				if (!isAuto) {
					$btn.prop('disabled', true);
					$st.text('<?php echo esc_js(__('در حال بارگذاری...', 'hesabix-v2')); ?>').css('color', '');
				}
				$.post(hesabix_v2_ajax.ajax_url, {
					action: 'hesabix_v2_opening_inventory_accounts',
					nonce: hesabix_v2_ajax.nonce
				}).done(function(res){
					var accounts = (res && res.success && res.data && res.data.accounts) ? res.data.accounts : [];
					hesabixV2FillFeeAccountSelect($('#hesabix_v2_fee_adjustment_account_id'), accounts, savedFeeAdjustmentAccountId, '60101');
					hesabixV2FillFeeAccountSelect($('#hesabix_v2_fee_deduction_account_id'), accounts, savedFeeDeductionAccountId, '70902');
					if (!isAuto) {
						$st.text(accounts.length ? '<?php echo esc_js(__('بارگذاری شد.', 'hesabix-v2')); ?>' : '<?php echo esc_js(__('حسابی برنگشت.', 'hesabix-v2')); ?>').css('color', accounts.length ? 'green' : 'red');
					}
				}).fail(function(){
					if (!isAuto) {
						$st.text('<?php echo esc_js(__('خطا در ارتباط با سرور', 'hesabix-v2')); ?>').css('color', 'red');
					}
				}).always(function(){
					if (!isAuto) {
						$btn.prop('disabled', false);
					}
				});
			}
			$('#hesabix_v2_load_fee_accounts').on('click', function(){
				hesabixV2LoadFeeAccounts(false);
			});

			function hesabixV2ToggleGatewaySettlementFields() {
				var mode = $('#hesabix_v2_gateway_settlement_mode').val() || 'off';
				$('.hesabix-v2-gateway-settle-percent').toggle(mode === 'percent');
				$('.hesabix-v2-gateway-settle-fixed').toggle(mode === 'fixed');
				$('.hesabix-v2-gateway-settle-rules').toggle(mode === 'rules');
				$('.hesabix-v2-gateway-settle-meta').toggle(mode === 'order_meta');
			}
			$('#hesabix_v2_gateway_settlement_mode').on('change', hesabixV2ToggleGatewaySettlementFields);
			hesabixV2ToggleGatewaySettlementFields();

			function hesabixV2LoadWarehousesBanksCurrencies(isAuto) {
				var $btn = $('#hesabix_v2_load_warehouses_banks');
				var $status = $('#hesabix_v2_wh_bank_status');
				if (!isAuto) {
					$btn.prop('disabled', true);
				}
				if (!isAuto) {
					$status.text('<?php echo esc_js(__('در حال بارگذاری...', 'hesabix-v2')); ?>').css('color', '');
				}
				$.post(hesabix_v2_ajax.ajax_url, {
					action: 'hesabix_v2_get_warehouses_and_banks',
					nonce: hesabix_v2_ajax.nonce
				}).done(function(res){
					if (!res) {
						$status.text('<?php echo esc_js(__('خطا در بارگذاری', 'hesabix-v2')); ?>').css('color', 'red');
						return;
					}
					if (typeof res.saved_bank_id !== 'undefined') {
						savedBank = String(res.saved_bank_id || '');
					}
					if (typeof res.saved_cash_register_id !== 'undefined') {
						savedCashRegister = String(res.saved_cash_register_id || '');
					}

					var $wh = $('#hesabix_v2_default_warehouse_id');
					$wh.find('option:not(:first)').remove();
					(res.warehouses || []).forEach(function(w){
						$wh.append($('<option></option>').val(String(w.id)).text((w.code ? w.code + ' - ' : '') + w.name));
					});
					if (savedWarehouse !== '') {
						$wh.val(String(savedWarehouse));
					}
					var $spwh = $('#hesabix_v2_stock_pull_wh_select');
					if ($spwh.length) {
						$spwh.empty();
						(res.warehouses || []).forEach(function(w){
							var label = (w.code ? w.code + ' - ' : '') + w.name;
							$spwh.append($('<option></option>').val(String(w.id)).text(label));
						});
						if (savedStockPullWhIds && savedStockPullWhIds.length) {
							savedStockPullWhIds.forEach(function(id){
								$spwh.find('option[value="' + String(id) + '"]').prop('selected', true);
							});
						}
					}
					hesabixV2FillInvoiceWarehouseRuleSelects(res.warehouses || []);

					var $bank = $('#hesabix_v2_default_bank_id');
					$bank.find('option:not(:first)').remove();
					(res.banks || []).forEach(function(b){
						$bank.append($('<option></option>').val(String(b.id)).text((b.code ? b.code + ' - ' : '') + b.name));
					});
					if (savedBank !== '') {
						$bank.val(String(savedBank));
					}
					var $cash = $('#hesabix_v2_default_cash_register_id');
					$cash.find('option:not(:first)').remove();
					(res.cash_registers || []).forEach(function(c){
						$cash.append($('<option></option>').val(String(c.id)).text((c.code ? c.code + ' - ' : '') + c.name));
					});
					if (savedCashRegister !== '') {
						$cash.val(String(savedCashRegister));
					}
					var $cur = $('#hesabix_v2_currency_id');
					var $keep = $cur.find('option[value="0"]');
					$cur.find('option').not($keep).remove();
					(res.currencies || []).forEach(function(c){
						var label = (c.code ? c.code + ' — ' : '') + (c.title || '');
						if (c.is_default) {
							label += ' <?php echo esc_js(__('(پیش‌فرض کسب‌وکار)', 'hesabix-v2')); ?>';
						}
						$cur.append($('<option></option>').val(String(c.id)).text(label));
					});
					if (savedCurrency !== '' && savedCurrency !== '0') {
						$cur.val(String(savedCurrency));
					}

					var warnMsg = (res.warnings && res.warnings.length) ? res.warnings.join(' — ') : '';
					var errMsg = (res.errors && res.errors.length) ? res.errors.join(' — ') : (res.message || '');
					if (!res.success) {
						$status.text(errMsg || '<?php echo esc_js(__('خطا در بارگذاری', 'hesabix-v2')); ?>').css('color', 'red');
					} else if (warnMsg) {
						$status.text(warnMsg).css('color', '#b32d2e');
					} else if (!isAuto) {
						$status.text('<?php echo esc_js(__('بارگذاری شد.', 'hesabix-v2')); ?>').css('color', 'green');
					} else {
						$status.text('').css('color', '');
					}
				}).fail(function(){
					$status.text('<?php echo esc_js(__('خطا در ارتباط با سرور', 'hesabix-v2')); ?>').css('color', 'red');
				}).always(function(){
					if (!isAuto) {
						$btn.prop('disabled', false);
					}
				});
			}

			$('#hesabix_v2_load_warehouses_banks').on('click', function(){
				hesabixV2LoadWarehousesBanksCurrencies(false);
			});

			$(function(){
				hesabixV2LoadWarehousesBanksCurrencies(true);
				hesabixV2LoadShippingAccounts(true);
				hesabixV2LoadFeeAccounts(true);
			});

			$('#hesabix_v2_stock_pull_now_btn').on('click', function(){
				var $btn = $(this);
				var $st = $('#hesabix_v2_stock_pull_now_status');
				$btn.prop('disabled', true);
				$st.text('<?php echo esc_js(__('در حال به‌روزرسانی موجودی...', 'hesabix-v2')); ?>').css('color', '');
				$.post(hesabix_v2_ajax.ajax_url, {
					action: 'hesabix_v2_pull_stock_now',
					nonce: hesabix_v2_ajax.nonce
				}).done(function(res){
					if (res && res.success) {
						$st.text(res.message || '<?php echo esc_js(__('انجام شد.', 'hesabix-v2')); ?>').css('color', 'green');
					} else {
						$st.text((res && res.message) ? res.message : '<?php echo esc_js(__('خطا', 'hesabix-v2')); ?>').css('color', 'red');
					}
				}).fail(function(){
					$st.text('<?php echo esc_js(__('خطا در ارتباط با سرور', 'hesabix-v2')); ?>').css('color', 'red');
				}).always(function(){
					$btn.prop('disabled', false);
				});
			});

			$('#hesabix_v2_stock_conflict_btn').on('click', function(){
				var $btn = $(this);
				var $st = $('#hesabix_v2_stock_conflict_status');
				var $out = $('#hesabix_v2_stock_conflict_out');
				$btn.prop('disabled', true);
				$st.text('<?php echo esc_js(__('در حال مقایسه...', 'hesabix-v2')); ?>').css('color', '');
				$out.hide().text('');
				$.post(hesabix_v2_ajax.ajax_url, {
					action: 'hesabix_v2_stock_conflicts',
					nonce: hesabix_v2_ajax.nonce
				}).done(function(res){
					if (res && res.success) {
						var n = (res.conflict_count != null) ? res.conflict_count : ((res.items && res.items.length) || 0);
						$st.text('<?php echo esc_js(__('اختلاف‌ها:', 'hesabix-v2')); ?> ' + n).css('color', n ? '#b32d2e' : 'green');
						$out.show().text(JSON.stringify(res.items || [], null, 2));
					} else {
						$st.text((res && res.message) ? res.message : '<?php echo esc_js(__('خطا', 'hesabix-v2')); ?>').css('color', 'red');
					}
				}).fail(function(){
					$st.text('<?php echo esc_js(__('خطا در ارتباط با سرور', 'hesabix-v2')); ?>').css('color', 'red');
				}).always(function(){
					$btn.prop('disabled', false);
				});
			});

			function hesabixV2SeedInvoiceExtraTagSelectPlaceholder() {
				var $sel = $('#hesabix_v2_invoice_extra_tag_select');
				if (!$sel.length) {
					return;
				}
				$sel.empty();
				(savedInvoiceExtraTagIds || []).forEach(function(id){
					id = parseInt(id, 10);
					if (!id || id < 1) {
						return;
					}
					var sid = String(id);
					$sel.append($('<option></option>').val(sid).text(sid + ' — ' + invoiceTagOrphanSuffix).prop('selected', true));
				});
			}

			function hesabixV2ApplyInvoiceExtraTagSelection($sel, desiredList) {
				var want = {};
				(desiredList || []).forEach(function(v){ want[String(v)] = true; });
				$sel.find('option').each(function(){
					var v = $(this).val();
					$(this).prop('selected', !!(v !== '' && want[v]));
				});
			}

			function hesabixV2LoadInvoiceTags(isAuto) {
				var $btn = $('#hesabix_v2_load_invoice_tags');
				var $sel = $('#hesabix_v2_invoice_extra_tag_select');
				var $st = $('#hesabix_v2_invoice_tags_status');
				if (!$sel.length) {
					return;
				}
				var cv = $sel.val();
				var prevSel = (cv && $.isArray(cv) && cv.length) ? cv.map(String) : (savedInvoiceExtraTagIds || []).map(String);

				if (!isAuto) {
					$btn.prop('disabled', true);
				}
				if ($st.length && isAuto) {
					$st.text('');
				}
				if (!isAuto) {
					$st.text('<?php echo esc_js(__('در حال بارگذاری...', 'hesabix-v2')); ?>').css('color', '');
				}

				$.post(hesabix_v2_ajax.ajax_url, {
					action: 'hesabix_v2_get_invoice_tags',
					nonce: hesabix_v2_ajax.nonce
				}).done(function(res){
					var tags = (res.success && res.tags && res.tags.length) ? res.tags : [];

					var byRemote = {};
					tags.forEach(function(t){ byRemote[String(t.id)] = t; });

					$sel.empty();
					tags.forEach(function(t){
						var sid = String(t.id);
						var label = sid + ' — ' + (t.name || '');
						$sel.append($('<option></option>').val(sid).text(label));
					});

					prevSel.forEach(function(s){
						var id = parseInt(s, 10);
						if (!id || id < 1 || byRemote[String(id)]) {
							return;
						}
						var sid = String(id);
						$sel.append($('<option></option>').val(sid).text(sid + ' — ' + invoiceTagOrphanSuffix));
					});

					if (!$sel.find('option').length) {
						var msg = '';
						if (res.success && (!tags || !tags.length)) {
							msg = '<?php echo esc_js(__('برچسبی در حسابیکس یافت نشد.', 'hesabix-v2')); ?>';
						} else {
							msg = (res.message && String(res.message)) ? String(res.message) : '<?php echo esc_js(__('دریافت برچسب‌ها ناموفق بود.', 'hesabix-v2')); ?>';
						}
						if ($st.length && !(isAuto && savedInvoiceExtraTagIds && savedInvoiceExtraTagIds.length && !tags.length)) {
							$st.text(msg).css('color', 'red');
						}
					}

					hesabixV2ApplyInvoiceExtraTagSelection($sel, prevSel);

					if ($st.length) {
						if (tags.length) {
							$st.css('color', '').text('<?php echo esc_js(__('فهرست به‌روز شد.', 'hesabix-v2')); ?>');
						} else if (isAuto && savedInvoiceExtraTagIds && savedInvoiceExtraTagIds.length && res.success) {
							$st.css('color', '').text('<?php echo esc_js(__('شناسه‌های ذخیره‌شده نمایش داده شد؛ نام برچسب پس از دریافت موفق فهرست به‌روز می‌شود.', 'hesabix-v2')); ?>');
						}
					}
				}).fail(function(){
					hesabixV2SeedInvoiceExtraTagSelectPlaceholder();
					hesabixV2ApplyInvoiceExtraTagSelection($sel, prevSel);
					if (!isAuto && $st.length) {
						$st.text('<?php echo esc_js(__('خطا در ارتباط با سرور', 'hesabix-v2')); ?>').css('color', 'red');
					}
				}).always(function(){
					if (!$btn.length) {
						return;
					}
					if (!isAuto) {
						$btn.prop('disabled', false);
					}
				});
			}

			hesabixV2SeedInvoiceExtraTagSelectPlaceholder();
			$(function(){
				hesabixV2LoadInvoiceTags(true);
			});
			$('#hesabix_v2_load_invoice_tags').on('click', function(){ hesabixV2LoadInvoiceTags(false); });
		})(jQuery);
		</script>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="inventory" hidden>
			<input type="hidden" name="hesabix_v2_inventory_policy_fields" value="1" />
			<h2><?php esc_html_e('سیاست موجودی (منبع حقیقت)', 'hesabix-v2'); ?></h2>
			<p class="description">
				<?php esc_html_e('عدد موجودی در همگام‌سازی محصول منتقل نمی‌شود. ابتدا مشخص کنید کدام سیستم مرجع است تا از دوبار شمردن جلوگیری شود.', 'hesabix-v2'); ?>
			</p>
			<table class="form-table">
				<tr>
					<th scope="row"><?php esc_html_e('منبع حقیقت موجودی', 'hesabix-v2'); ?></th>
					<td>
						<label style="display:block;margin-bottom:8px;">
							<input type="radio" name="inventory_source_of_truth" value="hesabix" <?php checked($inventory_policy['source_of_truth'], 'hesabix'); ?>>
							<strong><?php esc_html_e('حسابیکس (پیشنهادی برای فروشگاه متصل به حسابداری)', 'hesabix-v2'); ?></strong>
						</label>
						<p class="description" style="margin:0 0 12px 1.5em;">
							<?php esc_html_e('فاکتور خرید/حواله انبار موجودی را در حسابیکس تغییر می‌دهد؛ سپس با کشش موجودی (Cron یا پوش خودکار) به ووکامرس منتقل می‌شود. موجودی دستی در ووکامرس به حسابیکس برنمی‌گردد.', 'hesabix-v2'); ?>
						</p>
						<label style="display:block;margin-bottom:8px;">
							<input type="radio" name="inventory_source_of_truth" value="woocommerce" <?php checked($inventory_policy['source_of_truth'], 'woocommerce'); ?>>
							<strong><?php esc_html_e('ووکامرس', 'hesabix-v2'); ?></strong>
						</label>
						<p class="description" style="margin:0 0 12px 1.5em;">
							<?php esc_html_e('تغییر عدد موجودی در ووکامرس یک حواله تعدیل در حسابیکس می‌سازد تا عددها هم‌تراز شوند. کشش از حسابیکس به‌صورت خودکار اعمال نمی‌شود.', 'hesabix-v2'); ?>
						</p>
						<label style="display:block;margin-bottom:8px;">
							<input type="radio" name="inventory_source_of_truth" value="manual" <?php checked($inventory_policy['source_of_truth'], 'manual'); ?>>
							<strong><?php esc_html_e('دستی / بدون همگام‌سازی عددی خودکار', 'hesabix-v2'); ?></strong>
						</label>
						<p class="description" style="margin:0 0 0 1.5em;">
							<?php esc_html_e('فقط موجودی افتتاحیه و عملیات دستی. برای جلوگیری از سردرگمی تا وقتی workflow مشخص نشده.', 'hesabix-v2'); ?>
						</p>
					</td>
				</tr>
				<tr>
					<th scope="row"><?php esc_html_e('ارسال عدد از ووکامرس به حسابیکس', 'hesabix-v2'); ?></th>
					<td>
						<label>
							<input type="checkbox" name="push_wc_qty_to_hesabix" value="1" <?php checked(!empty($inventory_policy['push_wc_qty_to_hesabix'])); ?>>
							<?php esc_html_e('با تغییر موجودی در ووکامرس، حواله تعدیل در حسابیکس ثبت شود', 'hesabix-v2'); ?>
						</label>
						<p class="description">
							<?php esc_html_e('فقط وقتی منبع حقیقت «ووکامرس» است اثر دارد. نیاز به انبار پیش‌فرض و دسترسی inventory.write روی کلید API دارد. اگر قبلاً موجودی افتتاحیه زده‌اید، این گزینه را فقط با آگاهی از ریسک دوبار شمردن فعال کنید.', 'hesabix-v2'); ?>
						</p>
						<?php if (!empty($ob_inv_done) && !empty($inventory_policy['push_wc_qty_to_hesabix'])) : ?>
							<div class="notice notice-warning inline"><p>
								<?php esc_html_e('هشدار: موجودی افتتاحیه قبلاً تکمیل شده و ارسال عددی از ووکامرس نیز فعال است — مراقب دوبار شمردن باشید.', 'hesabix-v2'); ?>
							</p></div>
						<?php endif; ?>
					</td>
				</tr>
				<tr>
					<th scope="row"><?php esc_html_e('پذیرش پوش موجودی از حسابیکس', 'hesabix-v2'); ?></th>
					<td>
						<label>
							<input type="checkbox" name="accept_remote_stock_push" value="1" <?php checked(!empty($inventory_policy['accept_remote_stock_push'])); ?>>
							<?php esc_html_e('پس از قطعی شدن حواله انبار در حسابیکس، موجودی فروشگاه به‌صورت خودکار به‌روز شود', 'hesabix-v2'); ?>
						</label>
						<p class="description">
							<?php esc_html_e('فقط وقتی منبع حقیقت «حسابیکس» است. نیاز به پیکربندی پل (Store URL + Bridge Token) در پنل حسابیکس دارد.', 'hesabix-v2'); ?>
						</p>
					</td>
				</tr>
			</table>

			<h2><?php esc_html_e('وضعیت و توصیه‌ها', 'hesabix-v2'); ?></h2>
			<?php
			$rec = isset($inventory_status['recommended']) && is_array($inventory_status['recommended']) ? $inventory_status['recommended'] : array();
			$warns = isset($inventory_status['warnings']) && is_array($inventory_status['warnings']) ? $inventory_status['warnings'] : array();
			?>
			<ul style="list-style:disc;padding-right:1.5em;">
				<?php foreach ($rec as $rk => $rok) : ?>
					<li>
						<?php echo !empty($rok) ? '✅' : '⚠️'; ?>
						<code><?php echo esc_html((string) $rk); ?></code>
						—
						<?php echo !empty($rok) ? esc_html__('انجام شده', 'hesabix-v2') : esc_html__('نیاز به اقدام', 'hesabix-v2'); ?>
					</li>
				<?php endforeach; ?>
			</ul>
			<?php if (!empty($warns)) : ?>
				<div class="notice notice-warning inline"><p>
					<?php esc_html_e('هشدارهای پیکربندی:', 'hesabix-v2'); ?>
					<?php echo esc_html(implode(', ', $warns)); ?>
				</p></div>
			<?php endif; ?>

			<p>
				<button type="button" class="button" id="hesabix_v2_stock_conflict_btn"><?php esc_html_e('بررسی اختلاف موجودی (نمونه)', 'hesabix-v2'); ?></button>
				<span id="hesabix_v2_stock_conflict_status" class="description" style="margin-right:12px;"></span>
			</p>
			<pre id="hesabix_v2_stock_conflict_out" style="display:none;max-height:240px;overflow:auto;background:#f6f7f7;padding:10px;direction:ltr;text-align:left;"></pre>

			<h2><?php esc_html_e('سوالات متداول موجودی', 'hesabix-v2'); ?></h2>
			<details open>
				<summary><strong><?php esc_html_e('چرا در ووکامرس ۵ زدم ولی در حسابیکس صفر است؟', 'hesabix-v2'); ?></strong></summary>
				<p><?php esc_html_e('چون همگام‌سازی محصول فقط پرچم ردیابی را می‌فرستد، نه عدد. برای ثبت اولیه از تب «موجودی افتتاحیه» استفاده کنید، یا فاکتور خرید/رسید انبار در حسابیکس بزنید.', 'hesabix-v2'); ?></p>
			</details>
			<details>
				<summary><strong><?php esc_html_e('چرا فاکتور خرید موجودی سایت را عوض نمی‌کند؟', 'hesabix-v2'); ?></strong></summary>
				<p><?php esc_html_e('به‌صورت پیش‌فرض فقط موجودی داخل حسابیکس عوض می‌شود. منبع حقیقت را «حسابیکس» بگذارید، پذیرش پوش را فعال کنید (یا Cron کشش موجودی در تب فاکتور)، سپس «اجرا هم‌اکنون» را بزنید.', 'hesabix-v2'); ?></p>
			</details>
			<details>
				<summary><strong><?php esc_html_e('چطور از دوبار شمردن جلوگیری کنم؟', 'hesabix-v2'); ?></strong></summary>
				<p><?php esc_html_e('یک منبع حقیقت انتخاب کنید. اگر حسابیکس مرجع است: موجودی افتتاحیه را فقط یک‌بار بزنید، بعد از آن عدد را از ووکامرس دوباره نفرستید، کاهش موجودی سفارش ووکامرس را خاموش کنید و فقط از کشش/پوش حسابیکس استفاده کنید.', 'hesabix-v2'); ?></p>
			</details>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="opening_inv" hidden>
			<h2 class="screen-reader-text"><?php esc_html_e('موجودی افتتاحیه ووکامرس در حسابیکس', 'hesabix-v2'); ?></h2>
			<?php if ($ob_inv_done) : ?>
				<div class="notice notice-success inline"><p><?php esc_html_e('ثبت موجودی اولیه از ووکامرس به تراز افتتاحیه یک‌بار با موفقیت انجام شده است. این بخش غیرفعال است.', 'hesabix-v2'); ?></p></div>
			<?php elseif (!get_option('hesabix_v2_enabled')) : ?>
				<div class="notice notice-warning inline"><p><?php esc_html_e('ابتدا افزونه را فعال و متصل کنید.', 'hesabix-v2'); ?></p></div>
			<?php else : ?>
				<?php
				$ob_inv_ui = Hesabix_V2_Opening_Inventory_Service::get_connection_prereq_for_ui();
				$ob_chk = $ob_inv_ui['checklist'];
				$ob_pending = Hesabix_V2_Opening_Inventory_Service::get_pending_job_summary_for_user(get_current_user_id());
				?>
				<style>
					.hesabix-v2-obinv-checklist { margin: 12px 0 16px; max-width: 46rem; }
					.hesabix-v2-obinv-checklist h3 { margin: 0 0 8px; font-size: 14px; }
					.hesabix-v2-obinv-checklist ul { list-style: none; margin: 0; padding: 0; }
					.hesabix-v2-obinv-checklist li { padding: 6px 10px; margin: 4px 0; border-radius: 4px; border: 1px solid #c3c4c7; }
					.hesabix-v2-obinv-checklist li.is-ok { background: #edfaef; border-color: #46b450; }
					.hesabix-v2-obinv-checklist li.is-bad { background: #fcf0f1; border-color: #d63638; }
					.hesabix-v2-obinv-preview table { width: 100%; max-width: 50rem; border-collapse: collapse; margin-top: 8px; }
					.hesabix-v2-obinv-preview th, .hesabix-v2-obinv-preview td { border: 1px solid #ccd0d4; padding: 6px 8px; font-size: 12px; }
					#hesabix_v2_obinv_progress_wrap progress { width: min(420px, 100%); height: 18px; vertical-align: middle; margin-inline-start: 8px; }
				</style>
				<p class="description" style="max-width:50rem;">
					<?php esc_html_e('کالاهای منتشرشده با مدیریت موجودی و تعداد › ۰ به‌صورت دسته‌ای در حسابیکس همگام، سپس در تراز افتتاحیهٔ همان سال مالی که از حسابیکس برای افزونه خوانده و ذخیره شده ادغام می‌شوند. در صورت خالی بودن سال مالی، با «بارگذاری حساب‌ها از حسابیکس» یا باز کردن تب اتصال دوباره همگام می‌شود. قبل از اجرا گزینه‌ها را ذخیره کنید و دسترسی API به opening_balance و chart_of_accounts را بررسی کنید.', 'hesabix-v2'); ?>
				</p>
				<p class="description" style="max-width:50rem;">
					<?php esc_html_e('توجه: سیاست تاریخ سفارش و سال مالی در تب «همگام‌سازی» فقط روی همگام‌سازی فاکتور سفارش اثر دارد؛ موجودی افتتاحیه جداگانه بر اساس سال مالی ذخیره‌شده در افزونه و API تراز افتتاحیه عمل می‌کند.', 'hesabix-v2'); ?>
				</p>
				<?php if ($ob_pending) : ?>
					<div class="notice notice-info inline" id="hesabix_v2_obinv_pending_notice"><p>
						<?php
						if (!empty($ob_pending['needs_finalize'])) {
							esc_html_e('نشست قبلی ذخیره شده و فقط مرحلهٔ نهایی‌سازی مانده است. با همان دکمهٔ «شروع ثبت موجودی اولیه (گروهی)» ادامه دهید (گزینه‌ها باید با آن اجرا هم‌خوان باشند).', 'hesabix-v2');
						} else {
							echo esc_html(
								sprintf(
									/* translators: 1: processed line count, 2: total line items */
									__('نشست نیمه‌تمام: %1$d از %2$d قلم پردازش شده است؛ با «شروع ثبت موجودی اولیه (گروهی)» ادامه دهید.', 'hesabix-v2'),
									(int) $ob_pending['cursor'],
									(int) $ob_pending['total']
								)
							);
						}
						?>
					</p></div>
				<?php endif; ?>
				<div class="hesabix-v2-obinv-checklist" id="hesabix_v2_obinv_checklist_wrap">
					<h3><?php esc_html_e('پیش‌نیازها', 'hesabix-v2'); ?></h3>
					<ul id="hesabix_v2_obinv_checklist" aria-label="<?php esc_attr_e('وضعیت پیش‌نیازهای اتصال و فاکتور', 'hesabix-v2'); ?>">
						<li data-key="enabled" class="<?php echo !empty($ob_chk['enabled']) ? 'is-ok' : 'is-bad'; ?>"><?php esc_html_e('افزونهٔ حسابیکس فعال است', 'hesabix-v2'); ?></li>
						<li data-key="api_key" class="<?php echo !empty($ob_chk['api_key']) ? 'is-ok' : 'is-bad'; ?>"><?php esc_html_e('کلید API ذخیره شده است', 'hesabix-v2'); ?></li>
						<li data-key="business" class="<?php echo !empty($ob_chk['business']) ? 'is-ok' : 'is-bad'; ?>"><?php esc_html_e('کسب‌وکار متصل است', 'hesabix-v2'); ?></li>
						<li data-key="fiscal_year" class="<?php echo !empty($ob_chk['fiscal_year']) ? 'is-ok' : 'is-bad'; ?>"><?php esc_html_e('سال مالی جاری برای افزونه در دسترس است', 'hesabix-v2'); ?></li>
						<li data-key="warehouse" class="<?php echo !empty($ob_chk['warehouse']) ? 'is-ok' : 'is-bad'; ?>"><?php esc_html_e('انبار: پیش‌فرض تب فاکتور یا شناسهٔ انبار در همین فرم', 'hesabix-v2'); ?></li>
						<li data-key="currency" class="<?php echo !empty($ob_chk['currency']) ? 'is-ok' : 'is-bad'; ?>"><?php esc_html_e('ارز سند (از تب فاکتور / حسابیکس) قابل تشخیص است', 'hesabix-v2'); ?></li>
					</ul>
				</div>
				<input type="hidden" name="ob_inv_prefs_present" value="1">
				<input type="hidden" name="ob_inv_inventory_account_id" id="ob_inv_inventory_account_id_hidden" value="<?php echo esc_attr((string) (int) $ob_inv_prefs['inventory_account_id']); ?>">
				<input type="hidden" name="ob_inv_equity_account_id" id="ob_inv_equity_account_id_hidden" value="<?php echo esc_attr((string) (int) $ob_inv_prefs['equity_account_id']); ?>">
				<div id="hesabix-v2-obinv-initial" hidden
					data-inventory-id="<?php echo esc_attr((string) (int) $ob_inv_prefs['inventory_account_id']); ?>"
					data-equity-id="<?php echo esc_attr((string) (int) $ob_inv_prefs['equity_account_id']); ?>"></div>
				<table class="form-table" id="hesabix-v2-opening-inv-form">
					<tr>
						<th scope="row"><?php esc_html_e('جستجوی حساب', 'hesabix-v2'); ?></th>
						<td>
							<label class="screen-reader-text" for="hesabix_v2_obinv_account_search"><?php esc_html_e('فیلتر فهرست حساب‌های موجودی و حقوق صاحبان سهام', 'hesabix-v2'); ?></label>
							<input type="search" id="hesabix_v2_obinv_account_search" class="regular-text" autocomplete="off"
								placeholder="<?php esc_attr_e('کد یا نام حساب…', 'hesabix-v2'); ?>">
							<p class="description"><?php esc_html_e('فقط حساب‌های بدون زیرمجموعه (برگ) در فهرست نمایش داده می‌شوند؛ با این فیلد می‌توانید فهرست را محدود کنید.', 'hesabix-v2'); ?></p>
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('مالیات در بهای واحد', 'hesabix-v2'); ?></th>
						<td>
							<label>
								<input type="checkbox" name="ob_inv_include_tax" id="ob_inv_include_tax" value="1" <?php checked(!empty($ob_inv_prefs['include_tax'])); ?>>
								<?php esc_html_e('بله — مالیات بر ارزش افزوده (در صورت تنظیم در ووکامرس) در بهای واحد ارزش‌گذاری موجودی لحاظ شود؛ در غیر این صورت بهای خالص (بدون مالیات) استفاده می‌شود.', 'hesabix-v2'); ?>
							</label>
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('مبنای بهای تمام‌شده', 'hesabix-v2'); ?></th>
						<td>
							<select name="ob_inv_cost_basis" id="ob_inv_cost_basis">
								<option value="regular" <?php selected($ob_inv_prefs['cost_basis'], 'regular'); ?>><?php esc_html_e('قیمت اصلی (یا قیمت فروش در صورت خالی بودن اصلی)', 'hesabix-v2'); ?></option>
								<option value="sale" <?php selected($ob_inv_prefs['cost_basis'], 'sale'); ?>><?php esc_html_e('قیمت فروش جاری', 'hesabix-v2'); ?></option>
								<option value="zero" <?php selected($ob_inv_prefs['cost_basis'], 'zero'); ?>><?php esc_html_e('صفر — فقط تعداد (بدون بدهکار به حساب موجودی مگر تراز خودکار)', 'hesabix-v2'); ?></option>
							</select>
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('بستن خودکار تراز', 'hesabix-v2'); ?></th>
						<td>
							<label>
								<input type="checkbox" name="ob_inv_auto_balance" id="ob_inv_auto_balance" value="1" <?php checked(!empty($ob_inv_prefs['auto_balance_to_equity'])); ?>>
								<?php esc_html_e('اختلاف بدهکار/بستانکار تراز افتتاحیه به‌صورت خودکار به حساب حقوق صاحبان سهام بسته شود.', 'hesabix-v2'); ?>
							</label>
						</td>
					</tr>
					<tr class="hesabix-v2-obinv-equity-row">
						<th scope="row"><?php esc_html_e('حساب حقوق صاحبان سهام', 'hesabix-v2'); ?></th>
						<td>
							<select id="ob_inv_equity_account_id" class="regular-text hesabix-v2-obinv-accounts">
								<option value="0"><?php esc_html_e('— انتخاب —', 'hesabix-v2'); ?></option>
							</select>
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('حساب موجودی کالا', 'hesabix-v2'); ?></th>
						<td>
							<select id="ob_inv_inventory_account_id" class="regular-text hesabix-v2-obinv-accounts">
								<option value="0"><?php esc_html_e('— انتخاب —', 'hesabix-v2'); ?></option>
							</select>
							<button type="button" class="button" id="hesabix_v2_obinv_load_accounts"><?php esc_html_e('بارگذاری حساب‌ها از حسابیکس', 'hesabix-v2'); ?></button>
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('انبار (اختیاری)', 'hesabix-v2'); ?></th>
						<td>
							<input type="number" name="ob_inv_warehouse_override" id="ob_inv_warehouse_override" class="small-text" min="0" step="1"
								value="<?php echo esc_attr((string) (int) $ob_inv_prefs['warehouse_override']); ?>"
								placeholder="<?php esc_attr_e('۰ = انبار پیش‌فرض تب فاکتور', 'hesabix-v2'); ?>">
							<p class="description"><?php esc_html_e('در صورت ۰، همان انبار پیش‌فرض ذخیره‌شده در تب فاکتور استفاده می‌شود.', 'hesabix-v2'); ?></p>
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('اندازهٔ هر دسته', 'hesabix-v2'); ?></th>
						<td>
							<input type="number" name="ob_inv_batch_size" id="ob_inv_batch_size" class="small-text" min="3" max="40" step="1"
								value="<?php echo esc_attr((string) (int) $ob_inv_prefs['batch_size']); ?>">
						</td>
					</tr>
					<tr>
						<th scope="row"><?php esc_html_e('نهایی‌سازی سند', 'hesabix-v2'); ?></th>
						<td>
							<label>
								<input type="checkbox" name="ob_inv_do_post" id="ob_inv_do_post" value="1" <?php checked(!empty($ob_inv_prefs['do_post'])); ?>>
								<?php esc_html_e('پس از ذخیرهٔ کامل، سند تراز افتتاحیه در حسابیکس نهایی (قفل) شود.', 'hesabix-v2'); ?>
							</label>
						</td>
					</tr>
				</table>
				<p>
					<button type="button" class="button" id="hesabix_v2_obinv_preview"><?php esc_html_e('پیش‌نمایش اقلام و تخمین دسته‌ها', 'hesabix-v2'); ?></button>
				</p>
				<div id="hesabix_v2_obinv_preview_box" class="hesabix-v2-obinv-preview" hidden></div>
				<div id="hesabix_v2_obinv_progress_wrap" style="display:none;margin:10px 0;">
					<span id="hesabix_v2_obinv_progress_label" class="description"></span>
					<progress id="hesabix_v2_obinv_progress" max="100" value="0"></progress>
				</div>
				<p>
					<button type="button" class="button button-primary" id="hesabix_v2_obinv_run" <?php disabled(!get_option('hesabix_v2_enabled')); ?>>
						<?php esc_html_e('شروع ثبت موجودی اولیه (گروهی)', 'hesabix-v2'); ?>
					</button>
					<button type="button" class="button" id="hesabix_v2_obinv_cancel" style="display:none;margin-inline-start:8px;" title="<?php echo esc_attr(__('پردازش بعد از اتمام دستهٔ جاری قطع می‌شود.', 'hesabix-v2')); ?>">
						<?php esc_html_e('توقف امن پس از دسته', 'hesabix-v2'); ?>
					</button>
					<span id="hesabix_v2_obinv_status" class="description" style="margin-right:12px;" role="status" aria-live="polite"></span>
				</p>
				<p class="description" id="hesabix_v2_obinv_cancel_hint" style="display:none;"><?php esc_html_e('توقف امن: دستهٔ در حال اجرا کامل می‌شود، سپس پردازش قطع می‌شود و می‌توانید بعداً ادامه دهید.', 'hesabix-v2'); ?></p>
				<p>
					<button type="button" class="button" id="hesabix_v2_obinv_copy_log"><?php esc_html_e('کپی لاگ', 'hesabix-v2'); ?></button>
				</p>
				<pre id="hesabix_v2_obinv_log" style="max-height:220px;overflow:auto;background:#f6f7f7;padding:10px;font-size:12px;display:none;"></pre>
			<?php endif; ?>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="extra" hidden>
			<h2 class="screen-reader-text"><?php esc_html_e('تنظیمات اضافی', 'hesabix-v2'); ?></h2>
		<table class="form-table">
			<tr>
				<th scope="row"><?php _e('فیلدهای اضافی checkout', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="add_checkout_fields" value="1" <?php checked($add_checkout_fields); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('اضافه کردن فیلد کد ملی و کد اقتصادی به صفحه تسویه حساب', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php _e('حالت Debug', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="debug_mode" value="1" <?php checked($debug_mode); ?>>
						<?php _e('فعال', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php _e('ثبت جزئیات کامل API requests برای عیب‌یابی', 'hesabix-v2'); ?></p>
				</td>
			</tr>

			<tr>
				<th scope="row"><?php esc_html_e('حذف داده‌ها هنگام Uninstall', 'hesabix-v2'); ?></th>
				<td>
					<label>
						<input type="checkbox" name="hesabix_v2_delete_data_on_uninstall" value="1" <?php checked($delete_data_on_uninstall); ?>>
						<?php esc_html_e('با حذف افزونه، جداول نگاشت، صف، لاگ و تمام گزینه‌های hesabix_v2 پاک شوند', 'hesabix-v2'); ?>
					</label>
					<p class="description"><?php esc_html_e('به‌صورت پیش‌فرض خاموش است تا با حذف تصادفی افزونه داده‌ها از بین نروند. برای تعویض کسب‌وکار از «قطع اتصال» یا «تغییر کسب‌وکار» استفاده کنید؛ نیازی به حذف افزونه نیست.', 'hesabix-v2'); ?></p>
				</td>
			</tr>
		</table>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="update" hidden>
			<h2 class="screen-reader-text"><?php esc_html_e('به‌روزرسانی افزونه از مخزن', 'hesabix-v2'); ?></h2>
			<p class="description" style="max-width:54rem;margin-top:0;"><?php esc_html_e('نسخه از فایل hesabix-v2.php در مخزن (مسیر raw) خوانده می‌شود و بستهٔ zip همان شاخه جایگزین می‌شود. برای آدرس دلخواه، ثابت‌های HESABIX_V2_UPDATE_RAW_PHP_URL و HESABIX_V2_UPDATE_ARCHIVE_ZIP_URL را در wp-config تنظیم کنید.', 'hesabix-v2'); ?></p>
			<?php
			$upd = $hesabix_v2_upd_state;
			$upd_remote_disp = __('نامشخص', 'hesabix-v2');
			if (!empty($upd['remote_loaded']) && isset($upd['remote_version']) && (string) $upd['remote_version'] !== '') {
				$upd_remote_disp = (string) $upd['remote_version'];
			}
			$upd_summary_txt = '';
			if (empty($upd['configured'])) {
				$upd_summary_txt = __('منبع به‌روزرسانی تنظیم نشده؛ ثابت‌های فایل اصلی افزونه یا wp-config را بررسی کنید.', 'hesabix-v2');
			} elseif (empty($upd['remote_loaded'])) {
				$upd_summary_txt = __('به منبع وصل نشد یا نسخه‌ای خوانده نشد؛ «بررسی مجدد» را بزنید.', 'hesabix-v2');
			} elseif (!empty($upd['update_available'])) {
				$upd_summary_txt = __('نسخهٔ جدیدتری موجود است؛ می‌توانید با «به‌روزرسانی خودکار» از بستهٔ zip نصب کنید.', 'hesabix-v2');
			} elseif (!empty($upd['newer_than_local']) && empty($upd['env_compatible'])) {
				$upd_summary_txt = __('نسخهٔ جدید روی مخزن است؛ اما نسخهٔ وردپرس یا PHP سایت به حد لازم نمی‌رسد.', 'hesabix-v2');
			} else {
				$upd_summary_txt = __('نسخهٔ نصب‌شده با آخرین نسخهٔ تشخیص‌داده‌شده از منبع برابر است (یا از راه‌دور جدیدتر دارید).', 'hesabix-v2');
			}
			$upd_install_disabled = empty($upd['update_available']) || empty($upd['can_install']);
			$upd_requires_label = __('نامشخص', 'hesabix-v2');
			if (!empty($upd['remote_loaded'])) {
				$upd_rw = isset($upd['requires_wp']) ? (string) $upd['requires_wp'] : '';
				$upd_rp = isset($upd['requires_php']) ? (string) $upd['requires_php'] : '';
				if ('' !== $upd_rw || '' !== $upd_rp) {
					$upd_requires_label = sprintf(
						__('وردپرس ≥ %1$s؛ PHP ≥ %2$s', 'hesabix-v2'),
						'' !== $upd_rw ? $upd_rw : '—',
						'' !== $upd_rp ? $upd_rp : '—'
					);
				}
			}
			$upd_source_label = __('نامشخص', 'hesabix-v2');
			if (empty($upd['configured'])) {
				$upd_source_label = __('تنظیم نشده', 'hesabix-v2');
			} elseif (!empty($upd['configured_raw_zip'])) {
				$upd_source_label = __('فایل خام hesabix-v2.php + بستهٔ zip', 'hesabix-v2');
			} elseif (!empty($upd['configured_manifest_only'])) {
				$upd_source_label = __('مانیفست JSON', 'hesabix-v2');
			} else {
				$upd_source_label = __('ترکیبی', 'hesabix-v2');
			}
			?>
			<table class="form-table hesabix-v2-upd-versions" role="presentation">
				<tr>
					<th scope="row"><?php esc_html_e('نسخهٔ نصب‌شدهٔ فعلی', 'hesabix-v2'); ?></th>
					<td><strong id="hesabix-v2-upd-current"><?php echo esc_html((string) ($upd['current_version'] ?? '')); ?></strong></td>
				</tr>
				<tr>
					<th scope="row"><?php esc_html_e('آخرین نسخهٔ منتشرشده (از منبع)', 'hesabix-v2'); ?></th>
					<td><strong id="hesabix-v2-upd-remote"><?php echo esc_html($upd_remote_disp); ?></strong></td>
				</tr>
				<tr>
					<th scope="row"><?php esc_html_e('نوع منبع', 'hesabix-v2'); ?></th>
					<td id="hesabix-v2-upd-source"><?php echo esc_html($upd_source_label); ?></td>
				</tr>
				<tr>
					<th scope="row"><?php esc_html_e('الزامات اعلام‌شده در منبع', 'hesabix-v2'); ?></th>
					<td id="hesabix-v2-upd-requires"><?php echo esc_html($upd_requires_label); ?></td>
				</tr>
				<tr>
					<th scope="row"><?php esc_html_e('خلاصهٔ وضعیت', 'hesabix-v2'); ?></th>
					<td id="hesabix-v2-upd-summary"><?php echo esc_html($upd_summary_txt); ?></td>
				</tr>
			</table>
			<p class="submit" style="padding-top:8px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
				<button type="button" class="button button-secondary" id="hesabix-v2-upd-refresh"><?php esc_html_e('بررسی مجدد از سرور', 'hesabix-v2'); ?></button>
				<button type="button" class="button button-primary" id="hesabix-v2-upd-install"<?php echo $upd_install_disabled ? ' disabled aria-disabled="true"' : ''; ?>><?php esc_html_e('به‌روزرسانی خودکار (Ajax)', 'hesabix-v2'); ?></button>
				<span class="description" id="hesabix-v2-upd-inline-status" aria-live="polite" style="flex-basis:100%;"></span>
			</p>
			<p class="notice notice-alt" style="max-width:52rem;"><strong><?php esc_html_e('مجوز:', 'hesabix-v2'); ?></strong>
				<?php
				if (!empty($upd['can_install'])) {
					echo esc_html__('شما حق به‌روزرسانی این افزونه از این برگه را دارید.', 'hesabix-v2');
				} else {
					echo esc_html__('برای نصب باید «مدیریت ووکامرس» و «به‌روزرسانی افزونه‌ها» هر دو فعال باشند.', 'hesabix-v2');
				}
				?>
			</p>
			<script type="application/json" id="hesabix-v2-upd-initial-state"><?php echo wp_json_encode($upd); ?></script>
		</div>

		<div class="hesabix-v2-tab-panel" data-tab="system" hidden>
			<h2 class="screen-reader-text"><?php esc_html_e('اطلاعات سیستم', 'hesabix-v2'); ?></h2>
			<div class="hesabix-v2-sysinfo">
				<div class="hesabix-v2-sysinfo-intro">
					<div class="hesabix-v2-sysinfo-headline">
						<p style="margin:0 0 6px;"><strong><?php esc_html_e('نسخه افزونه:', 'hesabix-v2'); ?></strong> <?php echo esc_html($hsx_plugin_version ?: '—'); ?></p>
						<p style="margin:0;display:flex;align-items:center;flex-wrap:wrap;gap:8px;">
							<strong><?php esc_html_e('وضعیت اتصال:', 'hesabix-v2'); ?></strong>
							<span class="hesabix-v2-sysinfo-badge <?php echo $hsx_conn_ok ? 'connected' : 'offline'; ?>">
								<?php echo esc_html($hsx_conn_ok ? __('متصل', 'hesabix-v2') : __('قطع', 'hesabix-v2')); ?>
							</span>
						</p>
					</div>
				</div>
				<p class="description" style="margin: -4px 0 16px;"><?php esc_html_e('مقادیر زیر تنها جهت تشخیص محیط برای پشتیبانی نمایش داده می‌شود.', 'hesabix-v2'); ?></p>
				<div class="hesabix-v2-sysinfo-cards">
					<div class="hesabix-v2-sysinfo-card">
						<h3><?php esc_html_e('اطلاعات سرور', 'hesabix-v2'); ?></h3>
						<dl>
							<dt><?php esc_html_e('نسخه PHP', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_php_ver); ?></dd>
							<dt><?php esc_html_e('نسخه وردپرس', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_wp_ver); ?></dd>
							<dt><?php esc_html_e('نسخه ووکامرس', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_wc_ver); ?></dd>
							<dt><?php esc_html_e('نسخه MySQL', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_mysql_version ?: '—'); ?></dd>
						</dl>
					</div>
					<div class="hesabix-v2-sysinfo-card">
						<h3><?php esc_html_e('تنظیمات PHP (کلاینت وب)', 'hesabix-v2'); ?></h3>
						<dl>
							<dt><?php esc_html_e('حداکثر زمان اجرا', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_max_exec_disp); ?></dd>
							<dt><?php esc_html_e('محدودیت حافظه (ini)', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($mem_ini ?: '—'); ?></dd>
							<?php if ('' !== $mem_wp): ?>
								<dt><?php esc_html_e('WP_MEMORY_LIMIT', 'hesabix-v2'); ?></dt>
								<dd><?php echo esc_html($mem_wp); ?></dd>
							<?php endif; ?>
							<dt><?php esc_html_e('حداکثر آپلود', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_upload ?: '—'); ?></dd>
							<dt><?php esc_html_e('حداکثر POST', 'hesabix-v2'); ?></dt>
							<dd><?php echo esc_html($hsx_post ?: '—'); ?></dd>
						</dl>
					</div>
				</div>
			</div>
		</div>

		<div id="hesabix-v2-settings-save-wrap" class="hesabix-v2-settings-submit-wrap">
			<?php submit_button(__('ذخیره تنظیمات', 'hesabix-v2'), 'primary', 'hesabix_v2_save_settings'); ?>
		</div>
	</form>
</div>

