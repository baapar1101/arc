<?php
/**
 * Template Name: آیون — نسل جدید حسابیکس
 *
 * @package Hesabix2
 */

$filled    = function_exists('hesabix2_ion_signup_count') ? hesabix2_ion_signup_count() : 0;
$seats     = function_exists('hesabix2_ion_seat_cap') ? hesabix2_ion_seat_cap() : 128;
$left      = max(0, $seats - $filled);
$pct       = $seats > 0 ? min(100, (int) round(($filled / $seats) * 100)) : 0;
$full      = $left < 1;
$access    = function_exists('hesabix2_ion_access_label') ? hesabix2_ion_access_label() : 'چهارشنبه ۳ دی ۱۴۰۵';
$public    = function_exists('hesabix2_ion_public_label') ? hesabix2_ion_public_label() : 'اواسط اسفند ۱۴۰۵';
$fa        = function_exists('hesabix2_ion_fa_digits') ? 'hesabix2_ion_fa_digits' : static function ($n) { return (string) $n; };
$filled_fa = $fa($filled);
$left_fa   = $fa($left);
$seats_fa  = $fa($seats);
$status    = isset($_GET['ion']) ? sanitize_key(wp_unslash($_GET['ion'])) : '';
$token     = isset($_GET['t']) ? sanitize_text_field(wp_unslash($_GET['t'])) : '';
$receipt   = ($status === 'ok' && function_exists('hesabix2_ion_receipt')) ? hesabix2_ion_receipt($token) : null;
$error     = (!$receipt && $status !== '' && $status !== 'ok' && function_exists('hesabix2_ion_status_message'))
    ? hesabix2_ion_status_message($status)
    : '';
$arc       = function_exists('hesabix2_fp_arc_url') ? hesabix2_fp_arc_url() : 'https://arc.hesabix.ir';
$logo      = function_exists('hesabix2_ion_logo_url')
    ? hesabix2_ion_logo_url()
    : get_template_directory_uri() . '/assets/brand/ion.png';
$guard     = function_exists('hesabix2_ion_form_guard') ? hesabix2_ion_form_guard() : array('ts' => time(), 'sig' => '');

get_header();
?>
<main id="main-content" class="hx-ion">
    <section class="ion-hero">
        <div class="ion-hero__stars" aria-hidden="true"></div>
        <div class="ion-wrap ion-hero__grid">
            <div class="ion-hero__intro">
                <?php if (function_exists('hesabix2_seo_render_breadcrumb')) : ?>
                    <div class="ion-crumb hesabix2-breadcrumb--on-dark">
                        <?php hesabix2_seo_render_breadcrumb('hesabix2-breadcrumb'); ?>
                    </div>
                <?php endif; ?>
                <p class="ion-kicker"><span class="ion-kicker__dot" aria-hidden="true"></span> نسخهٔ اولیه · <?php echo esc_html($seats_fa); ?> نفر</p>
                <h1>
                    <span class="ion-title-fa">آیون</span>
                    <span class="ion-title-en" lang="en">Ion</span>
                </h1>
            </div>
            <div class="ion-mark-wrap">
                <img class="ion-mark" src="<?php echo esc_url($logo); ?>" alt="نشان آیون" width="900" height="890">
            </div>
            <div class="ion-hero__body">
                <p class="ion-lead">نسل بعدی حسابیکس است. روی آرک ساخته شده، ولی کار کردن با آن شبیه نرم‌افزار حسابداری معمولی نیست. درخواست را می‌گویید؛ آیون کار را درمی‌آورد، گردش‌کار می‌سازد و ایجنت‌ها انجامش می‌دهند.</p>
                <div class="ion-hero__actions">
                    <a class="ion-btn ion-btn--light" href="#ion-signup">ثبت‌نام نسخهٔ اولیه</a>
                    <a class="ion-btn ion-btn--ghost" href="#ion-capabilities">ببینید چه کارهایی می‌کند</a>
                </div>
                <dl class="ion-stats">
                    <div><dt>ظرفیت</dt><dd><?php echo esc_html($seats_fa); ?> نفر</dd></div>
                    <div><dt>هزینهٔ این گروه</dt><dd>یک سال رایگان</dd></div>
                    <div><dt>شروع دسترسی</dt><dd><?php echo esc_html($access); ?></dd></div>
                </dl>
            </div>

            <article class="ion-dialog" aria-label="نمونهٔ یک درخواست از آیون">
                    <header class="ion-dialog__head">
                        <span class="ion-dialog__brand"><img src="<?php echo esc_url($logo); ?>" alt="" width="28" height="28"> آیون</span>
                        <span class="ion-dialog__live">نمونه</span>
                    </header>
                    <p class="ion-dialog__label">درخواست</p>
                    <p class="ion-bubble">فاکتورهای معوق این ماه را پیگیری کن و به مشتری‌ها پیام بده.</p>
                    <div class="ion-reply">
                        <img src="<?php echo esc_url($logo); ?>" alt="" width="36" height="36">
                        <p>گرفتم. گردش‌کار پیگیری را ساختم و سه ایجنت را برای بررسی، پیام و گزارش سر کار گذاشتم.</p>
                    </div>
            </article>
        </div>
    </section>

    <section class="ion-manifesto" aria-label="فرق آیون با کار معمولی">
        <div class="ion-wrap">
            <p class="ion-manifesto__lead">نقطهٔ شروع، سند و حواله و منوی تو در تو نیست.</p>
            <ul class="ion-no">
                <li>
                    <strong>سند را خودتان نمی‌زنید</strong>
                    <em>می‌گویید چه چیزی باید ثبت شود. ساختن سند با آیون است.</em>
                </li>
                <li>
                    <strong>فرم طولانی پر نمی‌کنید</strong>
                    <em>اگر کار در یک جمله جا می‌شود، همان جمله کافی است.</em>
                </li>
                <li>
                    <strong>بین منوها نمی‌گردید</strong>
                    <em>لازم نیست بدانید هر کاری در کدام صفحه است.</em>
                </li>
            </ul>
        </div>
    </section>

    <section class="ion-section" id="ion-capabilities">
        <div class="ion-wrap">
            <header class="ion-section__head">
                <h2>چه کارهایی را می‌شود به آیون سپرد</h2>
                <p>به‌جای اینکه خودتان از این بخش به آن بخش بروید و چند ده کار را پشت سر هم انجام دهید، همان را که لازم دارید بگویید. آیون کار را قسمت می‌کند، گردش‌کار می‌سازد و ایجنت‌های مربوط را راه می‌اندازد.</p>
            </header>
            <div class="ion-cards">
                <article class="ion-card">
                    <span class="ion-card__icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 3a3 3 0 00-3 3v6a3 3 0 006 0V6a3 3 0 00-3-3z"/><path d="M19 11a7 7 0 01-14 0M12 18v3"/></svg>
                    </span>
                    <h3>صوت و تصویر</h3>
                    <p>می‌شود حرف زد، یا تصویر فرستاد. مدیریت کار از همین گفت‌وگو شروع می‌شود.</p>
                </article>
                <article class="ion-card">
                    <span class="ion-card__icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="8.5" y="14" width="7" height="7" rx="1.5"/><path d="M6.5 10v2.5a2 2 0 002 2H12M17.5 10v2.5"/></svg>
                    </span>
                    <h3>گردش‌کار مخصوص همان کار</h3>
                    <p>برای درخواست شما یک روند ساخته می‌شود و همان روند اجرا می‌شود. قالب آمادهٔ از پیش نیست.</p>
                </article>
                <article class="ion-card">
                    <span class="ion-card__icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="8" cy="9" r="2.2"/><circle cx="16" cy="9" r="2.2"/><path d="M4.5 18a3.5 3.5 0 017 0M12.5 18a3.5 3.5 0 017 0"/></svg>
                    </span>
                    <h3>چند ایجنت، هر کدام یک کار</h3>
                    <p>پیگیری، پیام، گزارش و بقیه هر کدام به ایجنت خودش سپرده می‌شود.</p>
                </article>
                <article class="ion-card">
                    <span class="ion-card__icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M7 17l5-5 5 5M7 11l5-5 5 5"/></svg>
                    </span>
                    <h3>کارهای چند تکه‌ای</h3>
                    <p>وقتی کار یک نفره نیست، ایجنت‌ها با هم جلو می‌برند تا به آخر برسد.</p>
                </article>
                <article class="ion-card">
                    <span class="ion-card__icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M5 6h14a1 1 0 011 1v8a1 1 0 01-1 1H9l-4 3v-3H5a1 1 0 01-1-1V7a1 1 0 011-1z"/></svg>
                    </span>
                    <h3>حرف زدن به‌جای ابزار</h3>
                    <p>با سیستم همان‌طور حرف می‌زنید که با همکار حسابدار حرف می‌زنید.</p>
                </article>
                <article class="ion-card">
                    <span class="ion-card__icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/></svg>
                    </span>
                    <h3>از تصمیم تا انجام</h3>
                    <p>چیدن کار، انتخاب مسیر و اجرای آن هر سه سمت آیون است.</p>
                </article>
            </div>
        </div>
    </section>

    <section class="ion-flow" id="ion-flow">
        <div class="ion-wrap">
            <header class="ion-section__head ion-section__head--light">
                <h2>یک درخواست چطور به آخر می‌رسد</h2>
            </header>
            <ol class="ion-steps">
                <li><span>۱</span><h3>می‌گویید</h3><p>با صدا، با تصویر، یا با چند خط نوشته. همان جمله‌ای که به همکارتان می‌گفتید.</p></li>
                <li><span>۲</span><h3>آیون می‌فهمد</h3><p>منظور کار را درمی‌آورد و آن را به چند قدم قابل انجام تقسیم می‌کند.</p></li>
                <li><span>۳</span><h3>گردش‌کار ساخته می‌شود</h3><p>برای همان درخواست، نه برای یک سناریوی کلی.</p></li>
                <li><span>۴</span><h3>ایجنت‌ها کار می‌کنند</h3><p>هر کدام بخش خودش را برمی‌دارد. نتیجه برمی‌گردد پیش شما.</p></li>
            </ol>
        </div>
    </section>

    <section class="ion-arc">
        <div class="ion-wrap ion-arc__grid">
            <div>
                <h2>آیون روی آرک است، جای آرک نیست</h2>
                <p class="ion-quote">Ion یعنی پیشرانه؛ نه خود قوس.</p>
                <p>آرک همان بستر حسابیکس است: حساب، فروش، انبار و بقیهٔ کارها. آیون روی همین بستر ساخته شده. اسمش برای همین کنار آرک معنی دارد. آرک سر جایش می‌ماند و طرز کار کردن با آن عوض می‌شود.</p>
                <a class="ion-textlink" href="<?php echo esc_url($arc); ?>" target="_blank" rel="noopener noreferrer">ورود به آرک</a>
            </div>
            <div class="ion-arc__logo">
                <img src="<?php echo esc_url($logo); ?>" alt="" width="420" height="416">
            </div>
        </div>
    </section>

    <section class="ion-access" id="ion-access">
        <div class="ion-wrap ion-access__grid">
            <div class="ion-access__copy">
                <h2>نسخهٔ اولیه را به <?php echo esc_html($seats_fa); ?> نفر اول می‌دهیم</h2>
                <p>ثبت‌نام از امروز باز است. دسترسی این عده <?php echo esc_html($access); ?> فعال می‌شود و استفاده از آیون برایشان تا یک سال رایگان است. عرضهٔ عمومی <?php echo esc_html($public); ?> است.</p>
            </div>
            <div class="ion-seats" aria-label="ظرفیت نسخه اولیه">
                <img src="<?php echo esc_url($logo); ?>" alt="" width="92" height="91">
                <b><?php echo esc_html($seats_fa); ?></b>
                <span>نفر اول</span>
                <small><?php echo $full ? 'ظرفیت پر شده' : esc_html($left_fa . ' جا مانده'); ?></small>
            </div>
            <ol class="ion-timeline">
                <li class="is-now"><span>امروز</span><strong>ثبت‌نام</strong><p>به ترتیب رسیدن، تا پر شدن ظرفیت.</p></li>
                <li><span><?php echo esc_html($access); ?></span><strong>باز شدن دسترسی</strong><p>آیون برای همین <?php echo esc_html($seats_fa); ?> نفر فعال می‌شود.</p></li>
                <li><span><?php echo esc_html($public); ?></span><strong>عرضهٔ عمومی</strong><p>بعد از دورهٔ اولیه، برای بقیه هم می‌آید.</p></li>
            </ol>
        </div>
    </section>

    <section class="ion-signup" id="ion-signup">
        <div class="ion-wrap ion-signup__grid">
            <div>
                <h2>اگر می‌خواهید جزو این <?php echo esc_html($seats_fa); ?> نفر باشید</h2>
                <p>نام، موبایل و ایمیل کافی است. بعد از ثبت، نوبت‌تان را همین‌جا می‌بینید و پیامک و ایمیل تأیید می‌آید. دسترسی از <?php echo esc_html($access); ?> برای همین فهرست باز می‌شود.</p>
                <div class="ion-meter" role="img" aria-label="<?php echo esc_attr($filled_fa . ' نفر از ' . $seats_fa . ' جا رزرو شده'); ?>">
                    <div class="ion-meter__track"><span class="ion-meter__fill" style="width:<?php echo esc_attr((string) max($pct, $filled > 0 ? 3 : 0)); ?>%"></span></div>
                    <p><?php echo esc_html($filled_fa); ?> نفر از <?php echo esc_html($seats_fa); ?> جا پر شده<?php echo $left > 0 ? ' · ' . esc_html($left_fa) . ' جا مانده' : ''; ?></p>
                </div>
            </div>

            <div class="ion-panel">
                <?php if ($receipt) : ?>
                    <div class="ion-success" role="status">
                        <img class="ion-success__logo" src="<?php echo esc_url($logo); ?>" alt="" width="72" height="72">
                        <h3><?php echo esc_html($receipt['name']); ?>، ثبت شد.</h3>
                        <p>نفر <strong><?php echo esc_html($fa((int) $receipt['position'])); ?></strong> از <?php echo esc_html($seats_fa); ?> نفر اول هستید. دسترسی از <?php echo esc_html($access); ?> باز می‌شود و تا یک سال هزینه‌ای ندارد.</p>
                        <?php if (!empty($receipt['mail']) && !empty($receipt['sms'])) : ?>
                            <p>پیامک و ایمیل تأیید فرستاده شد. اگر ایمیل در صندوق اصلی نبود، اسپم را هم ببینید.</p>
                        <?php elseif (!empty($receipt['sms'])) : ?>
                            <p>پیامک تأیید فرستاده شد. ایمیل ممکن است کمی دیرتر برسد.</p>
                        <?php elseif (!empty($receipt['mail'])) : ?>
                            <p>ایمیل تأیید فرستاده شد. اگر پیامک نرسید، همین صفحه را نگه دارید.</p>
                        <?php else : ?>
                            <p>اسم‌تان در فهرست هست. اگر پیامک یا ایمیل نرسید، همین صفحه را نگه دارید.</p>
                        <?php endif; ?>
                    </div>
                <?php elseif ($full) : ?>
                    <div class="ion-closed" role="status">
                        <h3>ظرفیت نسخهٔ اولیه پر شد</h3>
                        <p><?php echo esc_html($seats_fa); ?> جا تکمیل شده. نسخهٔ عمومی <?php echo esc_html($public); ?> می‌آید.</p>
                    </div>
                <?php else : ?>
                    <?php if ($error !== '') : ?>
                        <p class="ion-alert" role="alert"><?php echo esc_html($error); ?></p>
                    <?php endif; ?>
                    <form id="ion-signup-form" class="ion-form" method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>" data-contact-form>
                        <input type="hidden" name="action" value="hesabix2_ion_signup">
                        <?php wp_nonce_field('hesabix2_ion_signup', 'hesabix2_ion_nonce'); ?>
                        <input type="hidden" name="ion_ts" value="<?php echo esc_attr((string) $guard['ts']); ?>">
                        <input type="hidden" name="ion_sig" value="<?php echo esc_attr((string) $guard['sig']); ?>">
                        <div class="ion-hp" aria-hidden="true">
                            <label for="ion_website">وب‌سایت</label>
                            <input type="text" name="ion_website" id="ion_website" tabindex="-1" autocomplete="off" value="">
                        </div>
                        <div class="ion-form__row">
                            <label class="ion-field">
                                <span>نام و نام خانوادگی</span>
                                <input type="text" name="ion_name" autocomplete="name" required maxlength="80">
                            </label>
                            <label class="ion-field">
                                <span>موبایل</span>
                                <input type="tel" name="ion_phone" autocomplete="tel" inputmode="tel" required dir="ltr" placeholder="0912xxxxxxx">
                            </label>
                        </div>
                        <label class="ion-field">
                            <span>ایمیل</span>
                            <input type="email" name="ion_email" autocomplete="email" required dir="ltr">
                        </label>
                        <label class="ion-field">
                            <span>نام کسب‌وکار <i>اگر دارید</i></span>
                            <input type="text" name="ion_business" autocomplete="organization" maxlength="120">
                        </label>
                        <?php
                        if (function_exists('hesabix2_contact_captcha_fields')) {
                            hesabix2_contact_captcha_fields();
                        }
                        ?>
                        <label class="ion-check">
                            <input type="checkbox" name="ion_accept" value="1" required>
                            <span>می‌خواهم جزو این <?php echo esc_html($seats_fa); ?> نفر باشم. می‌دانم دسترسی از <?php echo esc_html($access); ?> باز می‌شود و یک سال رایگان است.</span>
                        </label>
                        <button type="submit" class="ion-btn ion-btn--solid" data-contact-submit>ثبت‌نام</button>
                        <p class="ion-fine">بعد از ثبت، پیامک و ایمیل تأیید می‌فرستیم. شماره و ایمیل فقط برای همین دسترسی می‌ماند.</p>
                    </form>
                <?php endif; ?>
            </div>
        </div>
    </section>

    <section class="ion-faq" id="ion-faq">
        <div class="ion-wrap">
            <header class="ion-section__head">
                <h2>چند سؤال که احتمالاً دارید</h2>
            </header>
            <div class="ion-faq__list">
                <details open>
                    <summary>دسترسی کی باز می‌شود؟</summary>
                    <p>برای این <?php echo esc_html($seats_fa); ?> نفر، از <?php echo esc_html($access); ?>.</p>
                </details>
                <details>
                    <summary>یک سال رایگان شامل چه کسی می‌شود؟</summary>
                    <p>فقط همان کسانی که نسخهٔ اولیه را می‌گیرند. برای این گروه استفاده از آیون تا یک سال پولی نیست.</p>
                </details>
                <details>
                    <summary>اگر ظرفیت پر شده باشد؟</summary>
                    <p>نسخهٔ عمومی <?php echo esc_html($public); ?> می‌آید.</p>
                </details>
                <details>
                    <summary>آیون جای آرک را می‌گیرد؟</summary>
                    <p>نه. روی آرک ساخته شده. آرک بستر می‌ماند و آیون طرز کار با آن را عوض می‌کند.</p>
                </details>
            </div>
        </div>
    </section>

    <section class="ion-close">
        <div class="ion-wrap ion-close__inner">
            <div class="ion-close__brand">
                <img src="<?php echo esc_url($logo); ?>" alt="" width="64" height="64">
                <div>
                    <p class="ion-kicker">حسابیکس</p>
                    <h2>فراتر از نرم‌افزار حسابداری.</h2>
                </div>
            </div>
            <?php if (!$full || $receipt) : ?>
                <a class="ion-btn ion-btn--light" href="#ion-signup">ثبت‌نام در فهرست <?php echo esc_html($seats_fa); ?> نفر</a>
            <?php endif; ?>
        </div>
    </section>
</main>
<?php
get_footer();
