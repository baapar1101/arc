<?php
/**
 * انتخاب کالا برای همگام‌سازی ووکامرس ↔ حسابیکس.
 *
 * پرچم محصول و دسته مشخص می‌کند کالا به کاتالوگ حسابیکس برود، در فاکتور ثبت شود،
 * یا موجودی‌اش با فروشگاه جابه‌جا شود. پیش‌فرض همهٔ کالاهای منتشرشده مشمول‌اند.
 *
 * @package    Hesabix_V2
 * @subpackage Hesabix_V2/includes
 */

if (!defined('WPINC')) {
	die;
}

class Hesabix_V2_Product_Sync_Policy
{
	const META_EXCLUDE_CATALOG = '_hesabix_v2_exclude_catalog';
	const META_EXCLUDE_INVOICE = '_hesabix_v2_exclude_invoice';

	const INVOICE_POLICY_OMIT = 'omit_reduce_totals';
	const INVOICE_POLICY_SKIP_ORDER = 'skip_order';

	/**
	 * هوک‌های UI و فیلترهای پیش‌فرض.
	 */
	public static function register_hooks()
	{
		add_filter('hesabix_v2_should_sync_product', array(__CLASS__, 'filter_should_sync_product'), 5, 2);
		add_filter('hesabix_v2_stock_pull_apply_to_product', array(__CLASS__, 'filter_stock_pull_apply'), 5, 2);

		add_filter('woocommerce_product_data_tabs', array(__CLASS__, 'product_data_tab'));
		add_action('woocommerce_product_data_panels', array(__CLASS__, 'product_data_panel'));
		add_action('woocommerce_process_product_meta', array(__CLASS__, 'save_product_meta'), 20, 1);
		add_action('woocommerce_product_after_variable_attributes', array(__CLASS__, 'variation_fields'), 20, 3);
		add_action('woocommerce_save_product_variation', array(__CLASS__, 'save_variation_meta'), 20, 2);

		add_action('product_cat_add_form_fields', array(__CLASS__, 'category_add_fields'));
		add_action('product_cat_edit_form_fields', array(__CLASS__, 'category_edit_fields'), 10, 1);
		add_action('created_product_cat', array(__CLASS__, 'save_category_meta'));
		add_action('edited_product_cat', array(__CLASS__, 'save_category_meta'));
	}

	/**
	 * @param array $sync
	 * @return array
	 */
	public static function normalize_sync_settings($sync)
	{
		if (!is_array($sync)) {
			$sync = array();
		}
		$policy = isset($sync['excluded_invoice_line_policy'])
			? sanitize_key((string) $sync['excluded_invoice_line_policy'])
			: self::INVOICE_POLICY_OMIT;
		if (!in_array($policy, array(self::INVOICE_POLICY_OMIT, self::INVOICE_POLICY_SKIP_ORDER), true)) {
			$policy = self::INVOICE_POLICY_OMIT;
		}
		$sync['excluded_invoice_line_policy'] = $policy;
		return $sync;
	}

	/**
	 * @return string
	 */
	public static function invoice_line_policy()
	{
		$sync = array();
		if (class_exists('Hesabix_V2_Invoice_Helper')) {
			$sync = Hesabix_V2_Invoice_Helper::normalize_sync_settings(get_option('hesabix_v2_sync_settings', array()));
		}
		$sync = self::normalize_sync_settings($sync);
		return (string) $sync['excluded_invoice_line_policy'];
	}

	/**
	 * @param mixed $value
	 * @return bool
	 */
	public static function meta_is_true($value)
	{
		if ($value === true || $value === 1 || $value === '1') {
			return true;
		}
		if (is_string($value) && strtolower($value) === 'yes') {
			return true;
		}
		return false;
	}

	/**
	 * @param WC_Product $product
	 * @param string     $meta_key
	 * @return bool
	 */
	private static function product_meta_true($product, $meta_key)
	{
		if (!$product || !is_a($product, 'WC_Product')) {
			return false;
		}
		if (method_exists($product, 'get_meta')) {
			return self::meta_is_true($product->get_meta($meta_key, true));
		}
		return self::meta_is_true(get_post_meta((int) $product->get_id(), $meta_key, true));
	}

	/**
	 * @param int    $term_id
	 * @param string $meta_key
	 * @return bool
	 */
	private static function term_meta_true($term_id, $meta_key)
	{
		$term_id = (int) $term_id;
		if ($term_id < 1) {
			return false;
		}
		return self::meta_is_true(get_term_meta($term_id, $meta_key, true));
	}

	/**
	 * شناسهٔ دسته و اجداد محصول والد.
	 *
	 * @param WC_Product $product
	 * @return int[]
	 */
	private static function product_category_ids_with_ancestors($product)
	{
		if (!$product || !is_a($product, 'WC_Product')) {
			return array();
		}
		$target = $product;
		if ($product->is_type('variation') && method_exists($product, 'get_parent_id')) {
			$parent = wc_get_product((int) $product->get_parent_id());
			if ($parent) {
				$target = $parent;
			}
		}
		$ids = array();
		if (method_exists($target, 'get_category_ids')) {
			$ids = array_map('intval', (array) $target->get_category_ids());
		}
		$all = array();
		foreach ($ids as $tid) {
			if ($tid < 1) {
				continue;
			}
			$all[] = $tid;
			$anc = get_ancestors($tid, 'product_cat');
			if (is_array($anc)) {
				foreach ($anc as $aid) {
					$all[] = (int) $aid;
				}
			}
		}
		return array_values(array_unique(array_filter($all)));
	}

	/**
	 * @param WC_Product $product
	 * @param string     $kind catalog|invoice
	 * @return bool
	 */
	private static function category_excludes($product, $kind)
	{
		$meta_key = $kind === 'invoice' ? self::META_EXCLUDE_INVOICE : self::META_EXCLUDE_CATALOG;
		foreach (self::product_category_ids_with_ancestors($product) as $tid) {
			if (self::term_meta_true($tid, $meta_key)) {
				return true;
			}
		}
		return false;
	}

	/**
	 * @param WC_Product|mixed $product
	 * @param string           $kind catalog|invoice
	 * @return bool
	 */
	private static function is_excluded($product, $kind)
	{
		if (!$product || !is_a($product, 'WC_Product')) {
			return false;
		}
		$meta_key = $kind === 'invoice' ? self::META_EXCLUDE_INVOICE : self::META_EXCLUDE_CATALOG;
		if (self::product_meta_true($product, $meta_key)) {
			return true;
		}
		if ($product->is_type('variation') && method_exists($product, 'get_parent_id')) {
			$parent = wc_get_product((int) $product->get_parent_id());
			if ($parent && self::product_meta_true($parent, $meta_key)) {
				return true;
			}
		}
		return self::category_excludes($product, $kind);
	}

	/**
	 * @param WC_Product|mixed $product
	 * @return bool
	 */
	public static function allows_catalog_sync($product)
	{
		return !self::is_excluded($product, 'catalog');
	}

	/**
	 * @param WC_Product|mixed $product
	 * @return bool
	 */
	public static function allows_invoice_line($product)
	{
		return !self::is_excluded($product, 'invoice');
	}

	/**
	 * موجودی فقط برای کالاهای مشمول کاتالوگ جابه‌جا می‌شود.
	 *
	 * @param WC_Product|mixed $product
	 * @return bool
	 */
	public static function allows_stock_sync($product)
	{
		return self::allows_catalog_sync($product);
	}

	/**
	 * @param bool             $should_sync
	 * @param WC_Product|mixed $product
	 * @return bool
	 */
	public static function filter_should_sync_product($should_sync, $product)
	{
		if (!$should_sync) {
			return false;
		}
		return self::allows_catalog_sync($product);
	}

	/**
	 * @param bool             $apply
	 * @param WC_Product|mixed $product
	 * @return bool
	 */
	public static function filter_stock_pull_apply($apply, $product)
	{
		if (!$apply) {
			return false;
		}
		return self::allows_stock_sync($product);
	}

	/**
	 * @param int  $product_id
	 * @param bool $exclude_catalog
	 * @param bool $exclude_invoice
	 * @return void
	 */
	public static function set_product_flags($product_id, $exclude_catalog, $exclude_invoice)
	{
		$product_id = absint($product_id);
		if ($product_id < 1) {
			return;
		}
		if ($exclude_catalog) {
			update_post_meta($product_id, self::META_EXCLUDE_CATALOG, '1');
		} else {
			delete_post_meta($product_id, self::META_EXCLUDE_CATALOG);
		}
		if ($exclude_invoice) {
			update_post_meta($product_id, self::META_EXCLUDE_INVOICE, '1');
		} else {
			delete_post_meta($product_id, self::META_EXCLUDE_INVOICE);
		}
	}

	/**
	 * @param WC_Product|mixed $product
	 * @return array{exclude_catalog:bool,exclude_invoice:bool}
	 */
	public static function summarize($product)
	{
		return array(
			'exclude_catalog' => !self::allows_catalog_sync($product),
			'exclude_invoice' => !self::allows_invoice_line($product),
		);
	}

	/**
	 * @param array $tabs
	 * @return array
	 */
	public static function product_data_tab($tabs)
	{
		$tabs['hesabix_v2'] = array(
			'label'    => __('حسابیکس', 'hesabix-v2'),
			'target'   => 'hesabix_v2_product_data',
			'class'    => array('show_if_simple', 'show_if_variable', 'show_if_external', 'show_if_grouped'),
			'priority' => 85,
		);
		return $tabs;
	}

	/**
	 * پنل ویرایش محصول.
	 */
	public static function product_data_panel()
	{
		global $post;
		$product_id = $post ? (int) $post->ID : 0;
		$product = $product_id > 0 ? wc_get_product($product_id) : null;
		$ex_cat = $product ? self::product_meta_true($product, self::META_EXCLUDE_CATALOG) : false;
		$ex_inv = $product ? self::product_meta_true($product, self::META_EXCLUDE_INVOICE) : false;
		echo '<div id="hesabix_v2_product_data" class="panel woocommerce_options_panel hidden">';
		echo '<div class="options_group">';
		woocommerce_wp_checkbox(
			array(
				'id'          => self::META_EXCLUDE_CATALOG,
				'label'       => __('عدم ارسال کالا به حسابیکس', 'hesabix-v2'),
				'description' => __('اگر فعال باشد این محصول در همگام‌سازی کاتالوگ، همگام خودکار، همگام دسته‌ای و ساخت هنگام فاکتور به حسابیکس فرستاده نمی‌شود.', 'hesabix-v2'),
				'desc_tip'    => true,
				'value'       => $ex_cat ? 'yes' : 'no',
			)
		);
		woocommerce_wp_checkbox(
			array(
				'id'          => self::META_EXCLUDE_INVOICE,
				'label'       => __('عدم ثبت فروش در فاکتور حسابیکس', 'hesabix-v2'),
				'description' => __('اگر فعال باشد سطر این کالا از فاکتور سفارش حذف می‌شود و مبلغ فاکتور فقط کالاهای مشمول را پوشش می‌دهد. برای فروش فقط در سایت بدون حساب‌وکتاب در حسابیکس.', 'hesabix-v2'),
				'desc_tip'    => true,
				'value'       => $ex_inv ? 'yes' : 'no',
			)
		);
		echo '<p class="form-field"><span class="description">';
		esc_html_e('دستهٔ محصول هم می‌تواند همین محدودیت را اعمال کند. پرچم روی خود کالا یا هر دستهٔ والد کافی است.', 'hesabix-v2');
		echo '</span></p>';
		echo '</div></div>';
	}

	/**
	 * @param int $product_id
	 */
	public static function save_product_meta($product_id)
	{
		$product_id = absint($product_id);
		if ($product_id < 1) {
			return;
		}
		$ex_cat = isset($_POST[ self::META_EXCLUDE_CATALOG ]);
		$ex_inv = isset($_POST[ self::META_EXCLUDE_INVOICE ]);
		if ($ex_cat && !$ex_inv) {
			// بدون کالا در کاتالوگ، ساخت هنگام فاکتور هم نباید رخ دهد.
			$ex_inv = true;
		}
		self::set_product_flags($product_id, (bool) $ex_cat, (bool) $ex_inv);
	}

	/**
	 * @param int        $loop
	 * @param array      $variation_data
	 * @param WP_Post    $variation
	 */
	public static function variation_fields($loop, $variation_data, $variation)
	{
		$vid = isset($variation->ID) ? (int) $variation->ID : 0;
		$product = $vid > 0 ? wc_get_product($vid) : null;
		$ex_cat = $product ? self::product_meta_true($product, self::META_EXCLUDE_CATALOG) : false;
		$ex_inv = $product ? self::product_meta_true($product, self::META_EXCLUDE_INVOICE) : false;
		echo '<div class="form-row form-row-full">';
		woocommerce_wp_checkbox(
			array(
				'id'            => self::META_EXCLUDE_CATALOG . '_' . $loop,
				'name'          => self::META_EXCLUDE_CATALOG . '[' . $loop . ']',
				'label'         => __('عدم ارسال این واریانت به حسابیکس', 'hesabix-v2'),
				'value'         => $ex_cat ? 'yes' : 'no',
				'wrapper_class' => 'form-row form-row-first',
			)
		);
		woocommerce_wp_checkbox(
			array(
				'id'            => self::META_EXCLUDE_INVOICE . '_' . $loop,
				'name'          => self::META_EXCLUDE_INVOICE . '[' . $loop . ']',
				'label'         => __('عدم ثبت این واریانت در فاکتور حسابیکس', 'hesabix-v2'),
				'value'         => $ex_inv ? 'yes' : 'no',
				'wrapper_class' => 'form-row form-row-last',
			)
		);
		echo '</div>';
	}

	/**
	 * @param int $variation_id
	 * @param int $loop
	 */
	public static function save_variation_meta($variation_id, $loop)
	{
		$variation_id = absint($variation_id);
		if ($variation_id < 1) {
			return;
		}
		$ex_cat = isset($_POST[ self::META_EXCLUDE_CATALOG ][ $loop ]);
		$ex_inv = isset($_POST[ self::META_EXCLUDE_INVOICE ][ $loop ]);
		if ($ex_cat && !$ex_inv) {
			$ex_inv = true;
		}
		self::set_product_flags($variation_id, (bool) $ex_cat, (bool) $ex_inv);
	}

	/**
	 * فرم افزودن دسته.
	 */
	public static function category_add_fields()
	{
		?>
		<div class="form-field">
			<label>
				<input type="checkbox" name="<?php echo esc_attr(self::META_EXCLUDE_CATALOG); ?>" value="1">
				<?php esc_html_e('عدم ارسال کالاهای این دسته به حسابیکس', 'hesabix-v2'); ?>
			</label>
			<p><?php esc_html_e('همهٔ محصولات این دسته و زیردسته‌ها در همگام‌سازی کاتالوگ نادیده گرفته می‌شوند. پرچم دسته بر پرچم کالا غلبه می‌کند؛ برای مشمول کردن یک کالا، دسته را از استثنا خارج کنید.', 'hesabix-v2'); ?></p>
		</div>
		<div class="form-field">
			<label>
				<input type="checkbox" name="<?php echo esc_attr(self::META_EXCLUDE_INVOICE); ?>" value="1">
				<?php esc_html_e('عدم ثبت فروش کالاهای این دسته در فاکتور حسابیکس', 'hesabix-v2'); ?>
			</label>
		</div>
		<?php
	}

	/**
	 * @param WP_Term $term
	 */
	public static function category_edit_fields($term)
	{
		$tid = isset($term->term_id) ? (int) $term->term_id : 0;
		$ex_cat = self::term_meta_true($tid, self::META_EXCLUDE_CATALOG);
		$ex_inv = self::term_meta_true($tid, self::META_EXCLUDE_INVOICE);
		?>
		<tr class="form-field">
			<th scope="row"><?php esc_html_e('حسابیکس — کاتالوگ', 'hesabix-v2'); ?></th>
			<td>
				<label>
					<input type="checkbox" name="<?php echo esc_attr(self::META_EXCLUDE_CATALOG); ?>" value="1" <?php checked($ex_cat); ?>>
					<?php esc_html_e('عدم ارسال کالاهای این دسته به حسابیکس', 'hesabix-v2'); ?>
				</label>
			</td>
		</tr>
		<tr class="form-field">
			<th scope="row"><?php esc_html_e('حسابیکس — فاکتور', 'hesabix-v2'); ?></th>
			<td>
				<label>
					<input type="checkbox" name="<?php echo esc_attr(self::META_EXCLUDE_INVOICE); ?>" value="1" <?php checked($ex_inv); ?>>
					<?php esc_html_e('عدم ثبت فروش کالاهای این دسته در فاکتور حسابیکس', 'hesabix-v2'); ?>
				</label>
			</td>
		</tr>
		<?php
	}

	/**
	 * @param int $term_id
	 */
	public static function save_category_meta($term_id)
	{
		$term_id = absint($term_id);
		if ($term_id < 1) {
			return;
		}
		$ex_cat = isset($_POST[ self::META_EXCLUDE_CATALOG ]);
		$ex_inv = isset($_POST[ self::META_EXCLUDE_INVOICE ]);
		if ($ex_cat && !$ex_inv) {
			$ex_inv = true;
		}
		if ($ex_cat) {
			update_term_meta($term_id, self::META_EXCLUDE_CATALOG, '1');
		} else {
			delete_term_meta($term_id, self::META_EXCLUDE_CATALOG);
		}
		if ($ex_inv) {
			update_term_meta($term_id, self::META_EXCLUDE_INVOICE, '1');
		} else {
			delete_term_meta($term_id, self::META_EXCLUDE_INVOICE);
		}
	}
}
