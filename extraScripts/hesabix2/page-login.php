<?php
/**
 * قالب صفحه ورود — طرح Hesabix2
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

// اگر کاربر وارد شده، به صفحه اصلی یا redirect_to هدایت شود
if (is_user_logged_in()) {
    $redirect = isset($_GET['redirect_to']) ? esc_url_raw(wp_unslash($_GET['redirect_to'])) : home_url('/');
    wp_safe_redirect($redirect);
    exit;
}

$error = '';
$login_redirect = isset($_GET['redirect_to']) ? esc_url_raw(wp_unslash($_GET['redirect_to'])) : home_url('/');

if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['hesabix2_login_nonce'])) {
    if (!wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['hesabix2_login_nonce'])), 'hesabix2_login')) {
        $error = __('خطا در اعتبارسنجی. لطفاً دوباره تلاش کنید.', 'hesabix2');
    } else {
        $user_login = isset($_POST['log']) ? sanitize_text_field(wp_unslash($_POST['log'])) : '';
        $password   = isset($_POST['pwd']) ? $_POST['pwd'] : '';
        $remember   = !empty($_POST['rememberme']);

        if (empty($user_login) || empty($password)) {
            $error = __('نام کاربری و کلمه عبور را وارد کنید.', 'hesabix2');
        } else {
            $creds = array(
                'user_login'    => $user_login,
                'user_password' => $password,
                'remember'      => $remember,
            );
            $user = wp_signon($creds, is_ssl());
            if (is_wp_error($user)) {
                $error = $user->get_error_message();
            } else {
                if (isset($_POST['redirect_to']) && $_POST['redirect_to']) {
                    $login_redirect = esc_url_raw(wp_unslash($_POST['redirect_to']));
                }
                wp_safe_redirect($login_redirect);
                exit;
            }
        }
    }
}

get_header();
?>

<main class="auth-wrap">
    <div class="auth-bg">
        <div class="auth-bg__gradient"></div>
        <div class="auth-bg__pattern" aria-hidden="true"></div>
    </div>

    <div class="auth-outer">
        <div class="auth-card">
            <div class="auth-card__accent"></div>
            <div class="auth-card__inner">
                <a href="<?php echo esc_url(home_url('/')); ?>" class="auth-brand">
                    <?php
                    $custom_logo_id = get_theme_mod('custom_logo');
                    $logo = null;
                    if ($custom_logo_id) {
                        $logo = wp_get_attachment_image_src($custom_logo_id, 'medium');
                    }
                    if ($logo) : ?>
                        <img src="<?php echo esc_url($logo[0]); ?>" alt="<?php echo esc_attr(get_bloginfo('name')); ?>" class="auth-brand__img" width="52" height="52">
                    <?php else : ?>
                        <span class="auth-brand__letter"><?php echo esc_html(mb_substr(get_bloginfo('name'), 0, 1)); ?></span>
                    <?php endif; ?>
                    <span class="auth-brand__name"><?php echo esc_html(get_bloginfo('name')); ?></span>
                </a>

                <h1 class="auth-title">ورود به حساب</h1>
                <p class="auth-desc">برای ادامه، نام کاربری و کلمه عبور خود را وارد کنید.</p>

                <?php if ($error) : ?>
                    <div class="auth-message auth-message--error" role="alert">
                        <span class="auth-message__icon" aria-hidden="true">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                        </span>
                        <?php echo esc_html($error); ?>
                    </div>
                <?php endif; ?>

                <form method="post" action="<?php echo esc_url(get_permalink()); ?>" class="auth-form" novalidate>
                    <?php wp_nonce_field('hesabix2_login', 'hesabix2_login_nonce'); ?>
                    <input type="hidden" name="redirect_to" value="<?php echo esc_attr($login_redirect); ?>">

                    <div class="auth-field">
                        <label for="log" class="auth-label">نام کاربری یا ایمیل</label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
                            </span>
                            <input type="text" name="log" id="log" class="auth-input" value="<?php echo esc_attr(isset($_POST['log']) ? wp_unslash($_POST['log']) : ''); ?>" autocomplete="username" required placeholder="نام کاربری یا ایمیل">
                        </div>
                    </div>

                    <div class="auth-field">
                        <label for="pwd" class="auth-label">کلمه عبور</label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>
                            </span>
                            <input type="password" name="pwd" id="pwd" class="auth-input" autocomplete="current-password" required placeholder="کلمه عبور">
                        </div>
                    </div>

                    <div class="auth-field auth-field--row">
                        <label class="auth-checkbox">
                            <input type="checkbox" name="rememberme" value="forever" <?php checked(!empty($_POST['rememberme'])); ?>>
                            <span class="auth-checkbox__box"></span>
                            <span class="auth-checkbox__label">مرا به خاطر بسپار</span>
                        </label>
                    </div>

                    <button type="submit" class="auth-submit">ورود</button>
                </form>

                <div class="auth-links">
                    <a href="<?php echo esc_url(wp_lostpassword_url(get_permalink())); ?>" class="auth-link">فراموشی کلمه عبور</a>
                    <?php if (get_option('users_can_register')) : ?>
                        <span class="auth-links__sep">·</span>
                        <a href="<?php echo esc_url(wp_registration_url()); ?>" class="auth-link">ثبت‌نام</a>
                    <?php endif; ?>
                </div>
            </div>
        </div>
    </div>
</main>

<?php get_footer(); ?>
