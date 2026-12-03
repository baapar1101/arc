<?php
/**
 * قالب صفحه ثبت‌نام (عضویت) — طرح Hesabix2
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

if (is_user_logged_in()) {
    wp_safe_redirect(home_url('/'));
    exit;
}

if (!get_option('users_can_register')) {
    wp_safe_redirect(home_url('/'));
    exit;
}

$error   = '';
$success = '';

if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['hesabix2_register_nonce'])) {
    if (!wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['hesabix2_register_nonce'])), 'hesabix2_register')) {
        $error = __('خطا در اعتبارسنجی. لطفاً دوباره تلاش کنید.', 'hesabix2');
    } else {
        $user_login = isset($_POST['user_login']) ? sanitize_user(wp_unslash($_POST['user_login']), true) : '';
        $email      = isset($_POST['email']) ? sanitize_email(wp_unslash($_POST['email'])) : '';
        $password   = isset($_POST['password']) ? $_POST['password'] : '';
        $password2  = isset($_POST['password2']) ? $_POST['password2'] : '';
        $display    = isset($_POST['display_name']) ? sanitize_text_field(wp_unslash($_POST['display_name'])) : '';

        if (empty($user_login) || empty($email) || empty($password)) {
            $error = __('تمام فیلدهای ضروری را پر کنید.', 'hesabix2');
        } elseif (!is_email($email)) {
            $error = __('ایمیل معتبر نیست.', 'hesabix2');
        } elseif (strlen($password) < 6) {
            $error = __('کلمه عبور باید حداقل ۶ کاراکتر باشد.', 'hesabix2');
        } elseif ($password !== $password2) {
            $error = __('کلمه‌های عبور یکسان نیستند.', 'hesabix2');
        } elseif (username_exists($user_login)) {
            $error = __('این نام کاربری قبلاً ثبت شده است.', 'hesabix2');
        } elseif (email_exists($email)) {
            $error = __('این ایمیل قبلاً ثبت شده است.', 'hesabix2');
        } else {
            $user_id = wp_create_user($user_login, $password, $email);
            if (is_wp_error($user_id)) {
                $error = $user_id->get_error_message();
            } else {
                if ($display) {
                    wp_update_user(array('ID' => $user_id, 'display_name' => $display));
                }
                $success = __('ثبت‌نام با موفقیت انجام شد. اکنون می‌توانید وارد شوید.', 'hesabix2');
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
            <div class="auth-card__accent auth-card__accent--register"></div>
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

                <h1 class="auth-title">ثبت‌نام</h1>
                <p class="auth-desc">حساب کاربری جدید بسازید و از خدمات ما استفاده کنید.</p>

                <?php if ($error) : ?>
                    <div class="auth-message auth-message--error" role="alert">
                        <span class="auth-message__icon" aria-hidden="true">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                        </span>
                        <?php echo esc_html($error); ?>
                    </div>
                <?php endif; ?>

                <?php if ($success) : ?>
                    <div class="auth-message auth-message--success" role="status">
                        <span class="auth-message__icon" aria-hidden="true">
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><path d="M22 4L12 14.01l-3-3"/></svg>
                        </span>
                        <?php echo esc_html($success); ?>
                    </div>
                    <p class="auth-back-link">
                        <a href="<?php echo esc_url(wp_login_url(home_url('/'))); ?>" class="auth-link auth-link--btn">ورود به حساب</a>
                    </p>
                <?php else : ?>

                <form method="post" action="<?php echo esc_url(get_permalink()); ?>" class="auth-form" novalidate>
                    <?php wp_nonce_field('hesabix2_register', 'hesabix2_register_nonce'); ?>

                    <div class="auth-field">
                        <label for="display_name" class="auth-label">نام نمایشی</label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
                            </span>
                            <input type="text" name="display_name" id="display_name" class="auth-input" value="<?php echo esc_attr(isset($_POST['display_name']) ? wp_unslash($_POST['display_name']) : ''); ?>" placeholder="نام و نام خانوادگی">
                        </div>
                    </div>

                    <div class="auth-field">
                        <label for="user_login" class="auth-label">نام کاربری <span class="auth-required">*</span></label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
                            </span>
                            <input type="text" name="user_login" id="user_login" class="auth-input" value="<?php echo esc_attr(isset($_POST['user_login']) ? wp_unslash($_POST['user_login']) : ''); ?>" autocomplete="username" required placeholder="نام کاربری">
                        </div>
                    </div>

                    <div class="auth-field">
                        <label for="email" class="auth-label">ایمیل <span class="auth-required">*</span></label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><path d="M22 6l-10 7L2 6"/></svg>
                            </span>
                            <input type="email" name="email" id="email" class="auth-input" value="<?php echo esc_attr(isset($_POST['email']) ? wp_unslash($_POST['email']) : ''); ?>" autocomplete="email" required placeholder="example@domain.com">
                        </div>
                    </div>

                    <div class="auth-field">
                        <label for="password" class="auth-label">کلمه عبور <span class="auth-required">*</span></label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>
                            </span>
                            <input type="password" name="password" id="password" class="auth-input" autocomplete="new-password" required minlength="6" placeholder="حداقل ۶ کاراکتر">
                        </div>
                    </div>

                    <div class="auth-field">
                        <label for="password2" class="auth-label">تکرار کلمه عبور <span class="auth-required">*</span></label>
                        <div class="auth-input-wrap">
                            <span class="auth-input__icon" aria-hidden="true">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>
                            </span>
                            <input type="password" name="password2" id="password2" class="auth-input" autocomplete="new-password" required minlength="6" placeholder="تکرار کلمه عبور">
                        </div>
                    </div>

                    <button type="submit" class="auth-submit auth-submit--register">ثبت‌نام</button>
                </form>
                <?php endif; ?>

                <div class="auth-links">
                    <a href="<?php echo esc_url(wp_login_url(get_permalink())); ?>" class="auth-link">قبلاً ثبت‌نام کرده‌اید؟ ورود</a>
                </div>
            </div>
        </div>
    </div>
</main>

<?php get_footer(); ?>
