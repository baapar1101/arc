<?php
/**
 * آیون — برگهٔ معرفی، رزرو نسخهٔ اولیه و فهرست ۱۲۸ نفر.
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

/** @var string */
const HESABIX2_ION_POST_TYPE = 'hesabix_ion_signup';

/**
 * سقف نسخهٔ اولیه.
 *
 * @return int
 */
function hesabix2_ion_seat_cap() {
    return (int) apply_filters('hesabix2_ion_seat_cap', 128);
}

/**
 * @return string
 */
function hesabix2_ion_access_label() {
    return 'چهارشنبه ۳ دی ۱۴۰۵';
}

/**
 * @return string
 */
function hesabix2_ion_public_label() {
    return 'اواسط اسفند ۱۴۰۵';
}

/**
 * @param int|string $value
 * @return string
 */
function hesabix2_ion_fa_digits($value) {
    return strtr((string) $value, array(
        '0' => '۰',
        '1' => '۱',
        '2' => '۲',
        '3' => '۳',
        '4' => '۴',
        '5' => '۵',
        '6' => '۶',
        '7' => '۷',
        '8' => '۸',
        '9' => '۹',
    ));
}

/**
 * @param string $value
 * @return string
 */
function hesabix2_ion_digits($value) {
    if (function_exists('hesabix2_normalize_digits')) {
        return hesabix2_normalize_digits($value);
    }
    $value = (string) $value;
    $from  = array('۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹', '٠', '١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩');
    $to    = array('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '1', '2', '3', '4', '5', '6', '7', '8', '9');
    return preg_replace('/\D+/', '', str_replace($from, $to, $value));
}

/**
 * @param string $raw
 * @return string
 */
function hesabix2_ion_normalize_phone($raw) {
    $digits = hesabix2_ion_digits($raw);
    if (str_starts_with($digits, '0098')) {
        $digits = '0' . substr($digits, 4);
    } elseif (str_starts_with($digits, '98') && strlen($digits) === 12) {
        $digits = '0' . substr($digits, 2);
    } elseif (strlen($digits) === 10 && str_starts_with($digits, '9')) {
        $digits = '0' . $digits;
    }
    if (!preg_match('/^09\d{9}$/', $digits)) {
        return '';
    }
    return $digits;
}

/**
 * شکل‌هایی که ممکن است همان موبایل قبلاً با آن‌ها ذخیره شده باشد.
 *
 * @param string $phone شمارهٔ نرمال‌شده.
 * @return string[]
 */
function hesabix2_ion_phone_variants($phone) {
    $phone = hesabix2_ion_normalize_phone($phone);
    if ($phone === '') {
        return array();
    }
    $national = substr($phone, 1);
    return array_values(array_unique(array(
        $phone,
        $national,
        '98' . $national,
        '0098' . $national,
    )));
}

/**
 * اگر همین موبایل یا ایمیل در فهرست فعال باشد.
 *
 * @param string $phone موبایل.
 * @param string $email ایمیل.
 * @return bool
 */
function hesabix2_ion_contact_taken($phone, $email) {
    global $wpdb;

    $phones = hesabix2_ion_phone_variants($phone);
    $email  = strtolower(sanitize_email($email));
    $parts  = array();
    $args   = array(HESABIX2_ION_POST_TYPE);

    if ($phones) {
        $parts[] = "(m.meta_key = '_ion_phone' AND m.meta_value IN (" . implode(',', array_fill(0, count($phones), '%s')) . '))';
        $args    = array_merge($args, $phones);
    }
    if (is_email($email)) {
        $parts[] = "(m.meta_key = '_ion_email' AND LOWER(m.meta_value) = %s)";
        $args[]  = $email;
    }
    if (!$parts) {
        return false;
    }

    $sql = "SELECT p.ID
        FROM {$wpdb->posts} p
        INNER JOIN {$wpdb->postmeta} m ON m.post_id = p.ID
        WHERE p.post_type = %s
          AND p.post_status IN ('private', 'publish')
          AND (" . implode(' OR ', $parts) . ')
        LIMIT 1';

    $found = $wpdb->get_var($wpdb->prepare($sql, ...$args));
    return !empty($found);
}

/**
 * @return string
 */
function hesabix2_ion_meta_description() {
    return 'آیون نسل بعدی حسابیکس است. روی آرک ساخته شده و کار را با گفت‌وگو، گردش‌کار و ایجنت جلو می‌برد. نسخهٔ اولیه برای ۱۲۸ نفر، از ۳ دی ۱۴۰۵، یک سال رایگان.';
}

/**
 * @return string
 */
function hesabix2_ion_logo_url() {
    return get_template_directory_uri() . '/assets/brand/ion.png';
}

/**
 * @return string
 */
function hesabix2_ion_document_title() {
    return 'آیون (Ion)؛ نسل جدید مدیریت کسب‌وکار با هوش مصنوعی';
}

/**
 * @return string
 */
function hesabix2_ion_page_url() {
    static $url = null;
    if (null !== $url) {
        return $url;
    }
    $pages = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => 'page-ion.php',
            'number'     => 1,
        )
    );
    if (!empty($pages)) {
        $url = get_permalink($pages[0]->ID);
        return $url;
    }
    $url = home_url('/ion/');
    return $url;
}

/**
 * @return int
 */
function hesabix2_ion_signup_count() {
    $counts = wp_count_posts(HESABIX2_ION_POST_TYPE);
    if (!is_object($counts)) {
        return 0;
    }
    return (int) $counts->private + (int) $counts->publish;
}

/**
 * @return array{ts:int,sig:string}
 */
function hesabix2_ion_form_guard() {
    $ts = time();
    return array(
        'ts'  => $ts,
        'sig' => hash_hmac('sha256', (string) $ts, wp_salt('auth')),
    );
}

/**
 * @param string $code
 * @return string
 */
function hesabix2_ion_status_message($code) {
    $map = array(
        'invalid'   => 'نام، موبایل ۱۱ رقمی و ایمیل معتبر لازم است. پذیرش شرایط را هم علامت بزنید و دوباره ارسال کنید.',
        'duplicate' => 'این شماره یا ایمیل قبلاً در فهرست نسخهٔ اولیه ثبت شده است.',
        'full'      => 'ظرفیت ۱۲۸ نفر نسخهٔ اولیه تکمیل شده است. عرضهٔ عمومی آیون ' . hesabix2_ion_public_label() . ' است.',
        'rate'      => 'تعداد تلاش‌ها از این اتصال زیاد شده است. کمی بعد دوباره ثبت‌نام کنید.',
        'captcha'   => 'کد امنیتی درست نیست یا منقضی شده. تصویر را تازه کنید و دوباره بفرستید.',
        'error'     => 'ثبت‌نام انجام نشد. یک بار دیگر تلاش کنید.',
    );
    return isset($map[$code]) ? $map[$code] : '';
}

/**
 * @param string $token
 * @return array<string,mixed>|null
 */
function hesabix2_ion_receipt($token) {
    $token = (string) $token;
    if (!preg_match('/^[A-Za-z0-9]{16,40}$/', $token)) {
        return null;
    }
    $data = get_transient('hx_ion_ok_' . $token);
    if (!is_array($data) || empty($data['name'])) {
        return null;
    }
    return $data;
}

/**
 * قفل کوتاه برای اینکه دو ثبت همزمان از سقف ۱۲۸ نفر رد نشوند.
 *
 * @return bool
 */
function hesabix2_ion_acquire_lock() {
    $deadline = time() + 8;
    while (time() <= $deadline) {
        if (add_option('hx_ion_write_lock', (string) time(), '', false)) {
            return true;
        }
        $stamp = (int) get_option('hx_ion_write_lock');
        if ($stamp > 0 && (time() - $stamp) > 20) {
            delete_option('hx_ion_write_lock');
            continue;
        }
        usleep(150000);
    }
    return false;
}

/**
 * @return void
 */
function hesabix2_ion_release_lock() {
    delete_option('hx_ion_write_lock');
}

/**
 * @param string $code
 * @param string $token
 * @return void
 */
function hesabix2_ion_redirect($code, $token = '') {
    $args = array('ion' => $code);
    if ($token !== '') {
        $args['t'] = $token;
    }
    $url = add_query_arg($args, hesabix2_ion_page_url());
    wp_safe_redirect($url . '#ion-signup');
    exit;
}

/**
 * @return void
 */
function hesabix2_ion_register_post_type() {
    register_post_type(
        HESABIX2_ION_POST_TYPE,
        array(
            'labels'              => array(
                'name'          => 'ثبت‌نام آیون',
                'singular_name' => 'ثبت‌نام آیون',
                'menu_name'     => 'ثبت‌نام آیون',
                'all_items'     => 'فهرست ۱۲۸ نفر',
                'search_items'  => 'جستجوی ثبت‌نام',
                'not_found'     => 'هنوز کسی ثبت‌نام نکرده است.',
            ),
            'public'              => false,
            'publicly_queryable'  => false,
            'exclude_from_search' => true,
            'show_ui'             => true,
            'show_in_menu'        => true,
            'show_in_rest'        => false,
            'menu_position'       => 26,
            'menu_icon'           => 'dashicons-superhero',
            'capability_type'     => 'post',
            'map_meta_cap'        => true,
            'hierarchical'        => false,
            'supports'            => array('title'),
            'delete_with_user'    => false,
            'rewrite'             => false,
            'query_var'           => false,
        )
    );
}
add_action('init', 'hesabix2_ion_register_post_type');

/**
 * @param array<string,string> $columns
 * @return array<string,string>
 */
function hesabix2_ion_admin_columns($columns) {
    $next = array();
    if (isset($columns['cb'])) {
        $next['cb'] = $columns['cb'];
    }
    $next['title']        = 'نام';
    $next['ion_position'] = 'نوبت';
    $next['ion_phone']    = 'موبایل';
    $next['ion_email']    = 'ایمیل';
    $next['ion_business'] = 'کسب‌وکار';
    $next['ion_sms']      = 'پیامک';
    $next['ion_mail']     = 'ایمیل تأیید';
    if (isset($columns['date'])) {
        $next['date'] = $columns['date'];
    }
    return $next;
}
add_filter('manage_' . HESABIX2_ION_POST_TYPE . '_posts_columns', 'hesabix2_ion_admin_columns');

/**
 * @param string $column
 * @param int    $post_id
 * @return void
 */
function hesabix2_ion_admin_column($column, $post_id) {
    if ('ion_position' === $column) {
        $position = (int) get_post_meta($post_id, '_ion_position', true);
        echo $position > 0 ? esc_html(hesabix2_ion_fa_digits($position)) : '—';
        return;
    }
    if ('ion_sms' === $column || 'ion_mail' === $column) {
        $key = 'ion_sms' === $column ? '_ion_sms' : '_ion_user_mail';
        $flag = (string) get_post_meta($post_id, $key, true);
        echo '1' === $flag ? 'رسید' : ('0' === $flag ? 'نرسید' : '—');
        return;
    }
    $map = array(
        'ion_phone'    => '_ion_phone',
        'ion_email'    => '_ion_email',
        'ion_business' => '_ion_business',
    );
    if (!isset($map[$column])) {
        return;
    }
    $value = (string) get_post_meta($post_id, $map[$column], true);
    if ($value === '') {
        echo '—';
        return;
    }
    if ('ion_phone' === $column || 'ion_email' === $column) {
        echo '<span dir="ltr">' . esc_html($value) . '</span>';
        return;
    }
    echo esc_html($value);
}
add_action('manage_' . HESABIX2_ION_POST_TYPE . '_posts_custom_column', 'hesabix2_ion_admin_column', 10, 2);

/**
 * @return void
 */
function hesabix2_ion_admin_notice() {
    $screen = function_exists('get_current_screen') ? get_current_screen() : null;
    if (!$screen || $screen->id !== 'edit-' . HESABIX2_ION_POST_TYPE) {
        return;
    }
    $count = hesabix2_ion_signup_count();
    $cap   = hesabix2_ion_seat_cap();
    echo '<div class="notice notice-info"><p>'
        . esc_html(sprintf('نسخهٔ اولیه آیون: %s نفر از %s جا رزرو شده است. دسترسی %s فعال می‌شود.', hesabix2_ion_fa_digits($count), hesabix2_ion_fa_digits($cap), hesabix2_ion_access_label()))
        . '</p></div>';
}
add_action('admin_notices', 'hesabix2_ion_admin_notice');

/**
 * @return void
 */
function hesabix2_ion_meta_box() {
    add_meta_box(
        'hesabix2_ion_details',
        'جزئیات ثبت‌نام',
        'hesabix2_ion_meta_box_render',
        HESABIX2_ION_POST_TYPE,
        'normal',
        'high'
    );
}
add_action('add_meta_boxes', 'hesabix2_ion_meta_box');

/**
 * @param WP_Post $post
 * @return void
 */
function hesabix2_ion_meta_box_render($post) {
    $rows = array(
        'موبایل'     => (string) get_post_meta($post->ID, '_ion_phone', true),
        'ایمیل'      => (string) get_post_meta($post->ID, '_ion_email', true),
        'کسب‌وکار'   => (string) get_post_meta($post->ID, '_ion_business', true),
        'شمارهٔ نوبت' => (string) get_post_meta($post->ID, '_ion_position', true),
        'IP'         => (string) get_post_meta($post->ID, '_ion_ip', true),
    );
    echo '<table class="widefat striped"><tbody>';
    foreach ($rows as $label => $value) {
        echo '<tr><th style="width:8rem">' . esc_html($label) . '</th><td dir="ltr">' . esc_html($value !== '' ? $value : '—') . '</td></tr>';
    }
    echo '</tbody></table>';
}

/**
 * @return void
 */
function hesabix2_ion_notify_menu() {
    add_submenu_page(
        'edit.php?post_type=' . HESABIX2_ION_POST_TYPE,
        'پیام به فهرست آیون',
        'پیام به فهرست',
        'manage_options',
        'hesabix2-ion-notify',
        'hesabix2_ion_notify_page'
    );
}
add_action('admin_menu', 'hesabix2_ion_notify_menu');

/**
 * @param array<string,string> $actions
 * @return array<string,string>
 */
function hesabix2_ion_bulk_actions($actions) {
    if (current_user_can('manage_options')) {
        $actions['ion_message'] = 'پیام به انتخاب‌شده‌ها';
    }
    return $actions;
}
add_filter('bulk_actions-edit-' . HESABIX2_ION_POST_TYPE, 'hesabix2_ion_bulk_actions');

/**
 * @param string $redirect
 * @param string $action
 * @param int[]  $ids
 * @return string
 */
function hesabix2_ion_handle_bulk($redirect, $action, $ids) {
    if ('ion_message' !== $action || !current_user_can('manage_options')) {
        return $redirect;
    }
    $ids = array_values(array_filter(array_map('intval', (array) $ids)));
    $token = sanitize_key(wp_generate_password(12, false, false));
    set_transient('hx_ion_pick_' . get_current_user_id() . '_' . $token, $ids, 30 * MINUTE_IN_SECONDS);
    return add_query_arg(
        array(
            'page' => 'hesabix2-ion-notify',
            'pick' => $token,
        ),
        admin_url('admin.php')
    );
}
add_filter('handle_bulk_actions-edit-' . HESABIX2_ION_POST_TYPE, 'hesabix2_ion_handle_bulk', 10, 3);

/**
 * @param int[]|null $only
 * @return int[]
 */
function hesabix2_ion_signup_ids($only = null) {
    $query = array(
        'post_type'      => HESABIX2_ION_POST_TYPE,
        'post_status'    => array('private', 'publish'),
        'posts_per_page' => hesabix2_ion_seat_cap(),
        'fields'         => 'ids',
        'orderby'        => 'meta_value_num',
        'meta_key'       => '_ion_position',
        'order'          => 'ASC',
        'no_found_rows'  => true,
    );
    if (is_array($only)) {
        $query['post__in'] = !empty($only) ? $only : array(0);
    }
    $ids = get_posts($query);
    return array_values(array_map('intval', is_array($ids) ? $ids : array()));
}

/**
 * @return int[]
 */
function hesabix2_ion_notify_targets() {
    $pick = isset($_REQUEST['pick']) ? sanitize_key(wp_unslash((string) $_REQUEST['pick'])) : '';
    if ($pick === '') {
        return hesabix2_ion_signup_ids();
    }
    $stored = get_transient('hx_ion_pick_' . get_current_user_id() . '_' . $pick);
    if (!is_array($stored)) {
        return array();
    }
    return hesabix2_ion_signup_ids(array_map('intval', $stored));
}

/**
 * @param int $post_id
 * @return array<string,string>
 */
function hesabix2_ion_message_tokens($post_id) {
    $position = (int) get_post_meta($post_id, '_ion_position', true);
    $business = (string) get_post_meta($post_id, '_ion_business', true);
    return array(
        '{name}'     => get_the_title($post_id),
        '{phone}'    => (string) get_post_meta($post_id, '_ion_phone', true),
        '{email}'    => (string) get_post_meta($post_id, '_ion_email', true),
        '{business}' => $business !== '' ? $business : '—',
        '{position}' => $position > 0 ? hesabix2_ion_fa_digits($position) : '—',
        '{access}'   => hesabix2_ion_access_label(),
    );
}

/**
 * @return void
 */
function hesabix2_ion_notify_page() {
    if (!current_user_can('manage_options')) {
        wp_die(esc_html('اجازهٔ این کار را ندارید.'));
    }
    $targets = hesabix2_ion_notify_targets();
    $picked  = isset($_GET['pick']) && sanitize_key(wp_unslash((string) $_GET['pick'])) !== '';
    $count   = count($targets);
    $note    = isset($_GET['ion_note']) ? sanitize_key(wp_unslash((string) $_GET['ion_note'])) : '';
    echo '<div class="wrap">';
    echo '<h1>پیام به فهرست آیون</h1>';
    if ('sent' === $note) {
        $sms_ok   = isset($_GET['sms_ok']) ? (int) $_GET['sms_ok'] : 0;
        $sms_fail = isset($_GET['sms_fail']) ? (int) $_GET['sms_fail'] : 0;
        $mail_ok  = isset($_GET['mail_ok']) ? (int) $_GET['mail_ok'] : 0;
        $mail_fail = isset($_GET['mail_fail']) ? (int) $_GET['mail_fail'] : 0;
        echo '<div class="notice notice-success"><p>'
            . esc_html('پیامک: ' . hesabix2_ion_fa_digits($sms_ok) . ' رسید، ' . hesabix2_ion_fa_digits($sms_fail) . ' نرسید. ایمیل: ' . hesabix2_ion_fa_digits($mail_ok) . ' رسید، ' . hesabix2_ion_fa_digits($mail_fail) . ' نرسید.')
            . '</p></div>';
    } elseif ('empty' === $note) {
        echo '<div class="notice notice-warning"><p>متن پیام یا تأیید ارسال کامل نیست.</p></div>';
    } elseif ('busy' === $note) {
        echo '<div class="notice notice-warning"><p>یک ارسال دیگر هنوز تمام نشده. کمی بعد دوباره تلاش کنید.</p></div>';
    } elseif ('none' === $note) {
        echo '<div class="notice notice-warning"><p>گیرنده‌ای در فهرست نیست.</p></div>';
    }
    echo '<p>گیرنده‌ها: <strong>' . esc_html(hesabix2_ion_fa_digits($count)) . '</strong> نفر'
        . ($picked ? ' (همان‌ها که در فهرست انتخاب کردید).' : ' (همهٔ فهرست).')
        . ' جای‌نگهدارها: <code>{name}</code> <code>{phone}</code> <code>{email}</code> <code>{business}</code> <code>{position}</code> <code>{access}</code></p>';
    echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
    echo '<input type="hidden" name="action" value="hesabix2_ion_notify">';
    if ($picked) {
        echo '<input type="hidden" name="pick" value="' . esc_attr(sanitize_key(wp_unslash((string) $_GET['pick']))) . '">';
    }
    wp_nonce_field('hesabix2_ion_notify');
    echo '<table class="form-table"><tbody>';
    echo '<tr><th scope="row"><label for="ion_sms">متن پیامک</label></th><td><textarea name="ion_sms" id="ion_sms" rows="4" class="large-text" maxlength="500"></textarea><p class="description">اگر این را خالی بگذارید پیامک نمی‌رود.</p></td></tr>';
    echo '<tr><th scope="row"><label for="ion_subject">موضوع ایمیل</label></th><td><input name="ion_subject" id="ion_subject" type="text" class="regular-text" maxlength="140"></td></tr>';
    echo '<tr><th scope="row"><label for="ion_body">متن ایمیل</label></th><td><textarea name="ion_body" id="ion_body" rows="8" class="large-text" maxlength="4000"></textarea><p class="description">اگر موضوع یا متن خالی باشد ایمیل نمی‌رود.</p></td></tr>';
    echo '<tr><th scope="row">تأیید</th><td><label><input type="checkbox" name="ion_confirm" value="1"> متن را برای همین گیرنده‌ها بفرست.</label></td></tr>';
    echo '</tbody></table>';
    submit_button($count > 0 ? 'ارسال' : 'گیرنده‌ای نیست', 'primary', 'submit', true, $count > 0 ? array() : array('disabled' => 'disabled'));
    echo '</form></div>';
}

/**
 * @return void
 */
function hesabix2_ion_notify_handle() {
    if (!current_user_can('manage_options')) {
        wp_die(esc_html('اجازهٔ این کار را ندارید.'));
    }
    check_admin_referer('hesabix2_ion_notify');

    $back = admin_url('admin.php?page=hesabix2-ion-notify');
    $pick = isset($_POST['pick']) ? sanitize_key(wp_unslash((string) $_POST['pick'])) : '';
    if ($pick !== '') {
        $back = add_query_arg('pick', $pick, $back);
    }

    $confirm = isset($_POST['ion_confirm']) ? sanitize_text_field(wp_unslash((string) $_POST['ion_confirm'])) : '';
    $sms     = isset($_POST['ion_sms']) ? sanitize_textarea_field(wp_unslash((string) $_POST['ion_sms'])) : '';
    $subject = isset($_POST['ion_subject']) ? sanitize_text_field(wp_unslash((string) $_POST['ion_subject'])) : '';
    $body    = isset($_POST['ion_body']) ? sanitize_textarea_field(wp_unslash((string) $_POST['ion_body'])) : '';
    $sms_len = function_exists('mb_strlen') ? mb_strlen($sms) : strlen($sms);
    $body_len = function_exists('mb_strlen') ? mb_strlen($body) : strlen($body);
    $do_sms  = $sms_len >= 5;
    $do_mail = $subject !== '' && $body_len >= 5;
    if ($confirm !== '1' || (!$do_sms && !$do_mail)) {
        wp_safe_redirect(add_query_arg('ion_note', 'empty', $back));
        exit;
    }

    if (!add_option('hx_ion_broadcast_lock', (string) time(), '', false)) {
        $locked_at = (int) get_option('hx_ion_broadcast_lock');
        if ($locked_at > 0 && (time() - $locked_at) < 3 * MINUTE_IN_SECONDS) {
            wp_safe_redirect(add_query_arg('ion_note', 'busy', $back));
            exit;
        }
        update_option('hx_ion_broadcast_lock', (string) time(), false);
    }

    $targets = $pick !== ''
        ? hesabix2_ion_signup_ids(array_map('intval', (array) get_transient('hx_ion_pick_' . get_current_user_id() . '_' . $pick)))
        : hesabix2_ion_signup_ids();
    if (empty($targets)) {
        delete_option('hx_ion_broadcast_lock');
        wp_safe_redirect(add_query_arg('ion_note', 'none', $back));
        exit;
    }

    if (function_exists('set_time_limit')) {
        set_time_limit(300);
    }

    $sms_ok = 0;
    $sms_fail = 0;
    $mail_ok = 0;
    $mail_fail = 0;
    $from = is_email((string) get_option('admin_email')) ? (string) get_option('admin_email') : 'hi@hesabix.ir';
    $headers = array(
        'Content-Type: text/plain; charset=UTF-8',
        'From: ' . wp_specialchars_decode(get_bloginfo('name'), ENT_QUOTES) . ' <' . $from . '>',
    );
    $mail_hook = $do_mail && function_exists('hesabix2_contact_configure_phpmailer');
    if ($mail_hook) {
        add_action('phpmailer_init', 'hesabix2_contact_configure_phpmailer');
    }

    foreach ($targets as $post_id) {
        $text = strtr($do_sms ? $sms : '', hesabix2_ion_message_tokens($post_id));
        $mail_subject = strtr($subject, hesabix2_ion_message_tokens($post_id));
        $mail_body = strtr($body, hesabix2_ion_message_tokens($post_id));
        if ($do_sms) {
            $phone = (string) get_post_meta($post_id, '_ion_phone', true);
            $sent = false;
            if ($phone !== '' && class_exists('Hpauth_Behin_SMS') && Hpauth_Behin_SMS::is_configured()) {
                $result = Hpauth_Behin_SMS::send($phone, $text);
                $sent = ($result === true);
            }
            if ($sent) {
                $sms_ok++;
                update_post_meta($post_id, '_ion_broadcast_sms', (string) time());
            } else {
                $sms_fail++;
            }
        }
        if ($do_mail) {
            $email = (string) get_post_meta($post_id, '_ion_email', true);
            $sent = is_email($email) && (bool) wp_mail($email, $mail_subject, $mail_body, $headers);
            if ($sent) {
                $mail_ok++;
                update_post_meta($post_id, '_ion_broadcast_mail', (string) time());
            } else {
                $mail_fail++;
            }
        }
    }

    if ($mail_hook) {
        remove_action('phpmailer_init', 'hesabix2_contact_configure_phpmailer');
    }
    delete_option('hx_ion_broadcast_lock');
    if ($pick !== '') {
        delete_transient('hx_ion_pick_' . get_current_user_id() . '_' . $pick);
    }

    wp_safe_redirect(add_query_arg(
        array(
            'page'      => 'hesabix2-ion-notify',
            'ion_note'  => 'sent',
            'sms_ok'    => $sms_ok,
            'sms_fail'  => $sms_fail,
            'mail_ok'   => $mail_ok,
            'mail_fail' => $mail_fail,
        ),
        admin_url('admin.php')
    ));
    exit;
}
add_action('admin_post_hesabix2_ion_notify', 'hesabix2_ion_notify_handle');

/**
 * @return void
 */
function hesabix2_maybe_create_ion_page() {
    if (get_option('hesabix2_ion_page_created')) {
        return;
    }
    if (get_transient('hesabix2_ion_page_lock')) {
        return;
    }
    set_transient('hesabix2_ion_page_lock', 1, 30);

    $existing = get_pages(
        array(
            'meta_key'   => '_wp_page_template',
            'meta_value' => 'page-ion.php',
            'number'     => 1,
        )
    );
    if (!empty($existing)) {
        update_option('hesabix2_ion_page_created', 1);
        return;
    }

    $by_path = get_page_by_path('ion');
    if ($by_path instanceof WP_Post) {
        update_post_meta($by_path->ID, '_wp_page_template', 'page-ion.php');
        hesabix2_ion_stamp_seo($by_path->ID);
        update_option('hesabix2_ion_page_created', 1);
        return;
    }

    $page_id = wp_insert_post(
        array(
            'post_title'   => 'آیون',
            'post_name'    => 'ion',
            'post_status'  => 'publish',
            'post_type'    => 'page',
            'post_content' => '',
            'post_excerpt' => hesabix2_ion_meta_description(),
        ),
        true
    );
    if (is_wp_error($page_id) || !$page_id) {
        delete_transient('hesabix2_ion_page_lock');
        return;
    }
    update_post_meta($page_id, '_wp_page_template', 'page-ion.php');
    hesabix2_ion_stamp_seo((int) $page_id);
    update_option('hesabix2_ion_page_created', 1);
}
add_action('init', 'hesabix2_maybe_create_ion_page', 30);

/**
 * @param int $page_id
 * @return void
 */
function hesabix2_ion_stamp_seo($page_id) {
    if (!get_post_meta($page_id, '_yoast_wpseo_title', true)) {
        update_post_meta($page_id, '_yoast_wpseo_title', hesabix2_ion_document_title());
    }
    if (!get_post_meta($page_id, '_yoast_wpseo_metadesc', true)) {
        update_post_meta($page_id, '_yoast_wpseo_metadesc', hesabix2_ion_meta_description());
    }
}

/**
 * @return void
 */
function hesabix2_ion_enqueue_assets() {
    if (!is_page_template('page-ion.php')) {
        return;
    }
    $dir = get_template_directory();
    $uri = get_template_directory_uri();
    $css = $dir . '/assets/css/ion.css';
    $js  = $dir . '/assets/js/ion.js';
    wp_enqueue_style(
        'hesabix2-ion',
        $uri . '/assets/css/ion.css',
        array('hesabix2-style'),
        file_exists($css) ? (string) filemtime($css) : '1'
    );
    if (file_exists($js)) {
        wp_enqueue_script(
            'hesabix2-ion',
            $uri . '/assets/js/ion.js',
            array(),
            (string) filemtime($js),
            true
        );
    }

    $captcha_js = $dir . '/assets/js/contact-form.js';
    if (file_exists($captcha_js) && defined('HESABIX2_CONTACT_CAPTCHA_NS')) {
        wp_enqueue_script(
            'hesabix2-contact-form',
            $uri . '/assets/js/contact-form.js',
            array(),
            (string) filemtime($captcha_js),
            true
        );
        wp_localize_script(
            'hesabix2-contact-form',
            'hesabix2ContactForm',
            array(
                'restUrl' => esc_url_raw(rest_url(HESABIX2_CONTACT_CAPTCHA_NS)),
                'nonce'   => wp_create_nonce('wp_rest'),
            )
        );
    }
}
add_action('wp_enqueue_scripts', 'hesabix2_ion_enqueue_assets', 20);

/**
 * شمارندهٔ جا و نتیجهٔ فرم نباید از کش صفحه خوانده شود.
 *
 * @return void
 */
function hesabix2_ion_nocache() {
    if (!is_page_template('page-ion.php')) {
        return;
    }
    if (!defined('DONOTCACHEPAGE')) {
        define('DONOTCACHEPAGE', true);
    }
    nocache_headers();
}
add_action('template_redirect', 'hesabix2_ion_nocache');

/**
 * @param array<string,string> $parts
 * @return array<string,string>
 */
function hesabix2_ion_title_parts($parts) {
    if (is_page_template('page-ion.php')) {
        $parts['title'] = hesabix2_ion_document_title();
    }
    return $parts;
}
add_filter('document_title_parts', 'hesabix2_ion_title_parts');

/**
 * @param string $title
 * @return string
 */
function hesabix2_ion_wpseo_title($title) {
    if (!is_page_template('page-ion.php')) {
        return $title;
    }
    return hesabix2_ion_document_title() . ' | ' . get_bloginfo('name');
}
add_filter('wpseo_title', 'hesabix2_ion_wpseo_title');
add_filter('wpseo_opengraph_title', 'hesabix2_ion_wpseo_title');

/**
 * @param string $desc
 * @return string
 */
function hesabix2_ion_wpseo_desc($desc) {
    if (!is_page_template('page-ion.php')) {
        return $desc;
    }
    return hesabix2_ion_meta_description();
}
add_filter('wpseo_metadesc', 'hesabix2_ion_wpseo_desc');
add_filter('wpseo_opengraph_desc', 'hesabix2_ion_wpseo_desc');

/**
 * @param string $image
 * @return string
 */
function hesabix2_ion_og_image($image) {
    if (!is_page_template('page-ion.php')) {
        return $image;
    }
    return hesabix2_ion_logo_url();
}
add_filter('wpseo_opengraph_image', 'hesabix2_ion_og_image');
add_filter('wpseo_twitter_image', 'hesabix2_ion_og_image');

/**
 * @return void
 */
function hesabix2_ion_head_meta() {
    if (!is_page_template('page-ion.php')) {
        return;
    }
    if (!defined('WPSEO_VERSION')) {
        echo '<meta name="description" content="' . esc_attr(hesabix2_ion_meta_description()) . '">' . "\n";
        echo '<meta property="og:title" content="' . esc_attr(hesabix2_ion_document_title()) . '">' . "\n";
        echo '<meta property="og:description" content="' . esc_attr(hesabix2_ion_meta_description()) . '">' . "\n";
        echo '<meta property="og:type" content="website">' . "\n";
        echo '<meta property="og:url" content="' . esc_url(hesabix2_ion_page_url()) . '">' . "\n";
        echo '<meta property="og:locale" content="fa_IR">' . "\n";
        echo '<meta property="og:image" content="' . esc_url(hesabix2_ion_logo_url()) . '">' . "\n";
    }

    $faq = array(
        array(
            'question' => 'دسترسی نسخهٔ اولیه آیون از کی فعال می‌شود؟',
            'answer'   => 'دسترسی ۱۲۸ نفر اول از ' . hesabix2_ion_access_label() . ' فعال می‌شود.',
        ),
        array(
            'question' => 'استفاده از نسخهٔ اولیه چقدر هزینه دارد؟',
            'answer'   => 'برای این ۱۲۸ نفر، استفاده از آیون به مدت یک سال کاملاً رایگان است.',
        ),
        array(
            'question' => 'اگر ظرفیت ۱۲۸ نفر پر شود چه می‌شود؟',
            'answer'   => 'عرضهٔ رسمی و عمومی آیون ' . hesabix2_ion_public_label() . ' انجام می‌شود.',
        ),
        array(
            'question' => 'آیون چه نسبتی با آرک دارد؟',
            'answer'   => 'آیون روی آرک ساخته شده و جای آرک را نمی‌گیرد. آرک بستر است و آیون طرز کار با آن را عوض می‌کند.',
        ),
    );

    $entities = array();
    foreach ($faq as $item) {
        $entities[] = array(
            '@type'          => 'Question',
            'name'           => $item['question'],
            'acceptedAnswer' => array(
                '@type' => 'Answer',
                'text'  => $item['answer'],
            ),
        );
    }

    $graph = array(
        '@context' => 'https://schema.org',
        '@graph'   => array(
            array(
                '@type'               => 'SoftwareApplication',
                'name'                => 'Ion',
                'alternateName'       => 'آیون',
                'applicationCategory' => 'BusinessApplication',
                'operatingSystem'     => 'Web',
                'description'         => hesabix2_ion_meta_description(),
                'image'               => hesabix2_ion_logo_url(),
                'url'                 => hesabix2_ion_page_url(),
                'offers'              => array(
                    '@type'         => 'Offer',
                    'price'         => '0',
                    'priceCurrency' => 'IRR',
                    'description'   => 'نسخهٔ اولیه برای ۱۲۸ نفر اول، یک سال رایگان',
                    'availability'  => 'https://schema.org/LimitedAvailability',
                    'url'           => hesabix2_ion_page_url(),
                ),
                'provider'            => array(
                    '@type' => 'Organization',
                    'name'  => get_bloginfo('name'),
                    'url'   => home_url('/'),
                ),
            ),
            array(
                '@type'      => 'FAQPage',
                'mainEntity' => $entities,
            ),
        ),
    );
    echo '<script type="application/ld+json">' . wp_json_encode($graph, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES) . '</script>' . "\n";
}
add_action('wp_head', 'hesabix2_ion_head_meta', 2);

/**
 * @return void
 */
function hesabix2_ion_handle_signup() {
    if (!isset($_SERVER['REQUEST_METHOD']) || $_SERVER['REQUEST_METHOD'] !== 'POST') {
        hesabix2_ion_redirect('invalid');
    }

    $nonce = isset($_POST['hesabix2_ion_nonce']) ? sanitize_text_field(wp_unslash($_POST['hesabix2_ion_nonce'])) : '';
    if (!wp_verify_nonce($nonce, 'hesabix2_ion_signup')) {
        hesabix2_ion_redirect('invalid');
    }

    $honeypot = isset($_POST['ion_website']) ? trim((string) wp_unslash($_POST['ion_website'])) : '';
    if ($honeypot !== '') {
        hesabix2_ion_redirect('invalid');
    }

    $ts  = isset($_POST['ion_ts']) ? (int) $_POST['ion_ts'] : 0;
    $sig = isset($_POST['ion_sig']) ? sanitize_text_field(wp_unslash($_POST['ion_sig'])) : '';
    $now = time();
    $expect = hash_hmac('sha256', (string) $ts, wp_salt('auth'));
    if ($ts < 1 || !hash_equals($expect, $sig) || $ts > $now + 120 || ($now - $ts) > 4 * HOUR_IN_SECONDS) {
        hesabix2_ion_redirect('invalid');
    }

    $captcha_id   = isset($_POST['captcha_id']) ? sanitize_text_field(wp_unslash($_POST['captcha_id'])) : '';
    $captcha_code = isset($_POST['captcha_code']) ? sanitize_text_field(wp_unslash($_POST['captcha_code'])) : '';
    if (!function_exists('hesabix2_contact_verify_captcha')) {
        hesabix2_ion_redirect('error');
    }
    $captcha_ok = hesabix2_contact_verify_captcha($captcha_id, $captcha_code);
    if (is_wp_error($captcha_ok)) {
        hesabix2_ion_redirect('captcha');
    }

    $ip  = isset($_SERVER['REMOTE_ADDR']) ? (string) $_SERVER['REMOTE_ADDR'] : '0';
    $key = 'hx_ion_rl_' . md5($ip);
    $hits = (int) get_transient($key);
    if ($hits >= 10) {
        hesabix2_ion_redirect('rate');
    }
    set_transient($key, $hits + 1, HOUR_IN_SECONDS);

    $name     = isset($_POST['ion_name']) ? sanitize_text_field(wp_unslash($_POST['ion_name'])) : '';
    $email    = isset($_POST['ion_email']) ? sanitize_email(wp_unslash($_POST['ion_email'])) : '';
    $phone    = isset($_POST['ion_phone']) ? hesabix2_ion_normalize_phone(wp_unslash($_POST['ion_phone'])) : '';
    $business = isset($_POST['ion_business']) ? sanitize_text_field(wp_unslash($_POST['ion_business'])) : '';
    $accept   = isset($_POST['ion_accept']) ? sanitize_text_field(wp_unslash($_POST['ion_accept'])) : '';
    $name_len = function_exists('mb_strlen') ? mb_strlen($name) : strlen($name);
    $biz_len  = function_exists('mb_strlen') ? mb_strlen($business) : strlen($business);

    if ($name_len < 2 || $name_len > 80 || $phone === '' || !is_email($email) || $accept !== '1' || $biz_len > 120) {
        hesabix2_ion_redirect('invalid');
    }
    $email = strtolower($email);

    if (!hesabix2_ion_acquire_lock()) {
        hesabix2_ion_redirect('error');
    }

    $cap = hesabix2_ion_seat_cap();
    $count = hesabix2_ion_signup_count();
    if ($count >= $cap) {
        hesabix2_ion_release_lock();
        hesabix2_ion_redirect('full');
    }

    if (hesabix2_ion_contact_taken($phone, $email)) {
        hesabix2_ion_release_lock();
        hesabix2_ion_redirect('duplicate');
    }

    $position = $count + 1;
    $post_id = wp_insert_post(
        array(
            'post_type'   => HESABIX2_ION_POST_TYPE,
            'post_status' => 'private',
            'post_title'  => $name,
            'post_author' => 1,
        ),
        true
    );
    if (is_wp_error($post_id) || !$post_id) {
        hesabix2_ion_release_lock();
        hesabix2_ion_redirect('error');
    }

    update_post_meta($post_id, '_ion_phone', $phone);
    update_post_meta($post_id, '_ion_email', $email);
    update_post_meta($post_id, '_ion_business', $business);
    update_post_meta($post_id, '_ion_position', $position);
    update_post_meta($post_id, '_ion_ip', $ip);
    hesabix2_ion_release_lock();

    $page_url = hesabix2_ion_page_url();
    $pos_fa   = hesabix2_ion_fa_digits($position);
    $cap_fa   = hesabix2_ion_fa_digits($cap);
    $from     = is_email((string) get_option('admin_email')) ? (string) get_option('admin_email') : 'hi@hesabix.ir';
    $headers  = array(
        'Content-Type: text/plain; charset=UTF-8',
        'From: ' . wp_specialchars_decode(get_bloginfo('name'), ENT_QUOTES) . ' <' . $from . '>',
    );

    $user_body = "سلام {$name}\n\n"
        . "جای شما برای نسخهٔ اولیه آیون ثبت شد.\n"
        . "شمارهٔ شما: {$pos_fa} از {$cap_fa}\n"
        . 'دسترسی از ' . hesabix2_ion_access_label() . " فعال می‌شود.\n"
        . "استفاده از آیون برای شما تا یک سال رایگان است.\n\n"
        . "حسابیکس\n"
        . $page_url . "\n";

    $mail_hook = function_exists('hesabix2_contact_configure_phpmailer');
    if ($mail_hook) {
        add_action('phpmailer_init', 'hesabix2_contact_configure_phpmailer');
    }
    $user_sent = (bool) wp_mail($email, 'ثبت‌نام آیون انجام شد', $user_body, $headers);
    update_post_meta($post_id, '_ion_user_mail', $user_sent ? '1' : '0');

    $notify = apply_filters('hesabix2_ion_notify_email', 'hi@hesabix.ir');
    if (is_email($notify)) {
        $admin_body = "ثبت‌نام جدید نسخهٔ اولیه آیون\n\n"
            . "نام: {$name}\n"
            . "موبایل: {$phone}\n"
            . "ایمیل: {$email}\n"
            . 'کسب‌وکار: ' . ($business !== '' ? $business : '—') . "\n"
            . "نوبت: {$pos_fa} از {$cap_fa}\n"
            . "IP: {$ip}\n";
        $admin_headers   = $headers;
        $admin_headers[] = 'Reply-To: ' . $email;
        wp_mail($notify, 'ثبت‌نام آیون — ' . $name, $admin_body, $admin_headers);
    }
    if ($mail_hook) {
        remove_action('phpmailer_init', 'hesabix2_contact_configure_phpmailer');
    }

    $sms_sent = false;
    $sms_text = 'حسابیکس: ثبت‌نام آیون انجام شد. نفر '
        . $pos_fa
        . ' از '
        . $cap_fa
        . '. دسترسی از '
        . hesabix2_ion_access_label()
        . '. یک سال رایگان.';
    if (class_exists('Hpauth_Behin_SMS') && Hpauth_Behin_SMS::is_configured()) {
        $sms = Hpauth_Behin_SMS::send($phone, $sms_text);
        $sms_sent = ($sms === true);
        update_post_meta($post_id, '_ion_sms', $sms_sent ? '1' : '0');
        if (is_wp_error($sms)) {
            update_post_meta($post_id, '_ion_sms_error', sanitize_key($sms->get_error_code()));
        }
    } else {
        update_post_meta($post_id, '_ion_sms', '0');
        update_post_meta($post_id, '_ion_sms_error', 'not_configured');
    }

    $token = wp_generate_password(24, false, false);
    set_transient(
        'hx_ion_ok_' . $token,
        array(
            'name'     => $name,
            'position' => $position,
            'mail'     => $user_sent,
            'sms'      => $sms_sent,
        ),
        30 * MINUTE_IN_SECONDS
    );
    hesabix2_ion_redirect('ok', $token);
}
add_action('admin_post_nopriv_hesabix2_ion_signup', 'hesabix2_ion_handle_signup');
add_action('admin_post_hesabix2_ion_signup', 'hesabix2_ion_handle_signup');
