/**
 * دیالوگ ورود آرک / شادمان + حمایت gamified
 *
 * @package Hesabix2
 */
(function () {
    'use strict';

    var cfg = window.hesabixEntryDialog;
    if (!cfg || !cfg.tiers || !cfg.tiers.length) {
        return;
    }

    var STORAGE_KEY = 'hesabix_entry_dialog_dismiss';
    var FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    var dialog = document.getElementById('hesabix-entry-dialog');
    if (!dialog) {
        return;
    }

    var state = {
        entry: 'arc',
        href: '',
        amount: cfg.defaultAmount || 50000,
    };

    var lastTrigger = null;
    var amountEditing = false;

    var els = {
        title: dialog.querySelector('.hx-entry-dialog__title'),
        subtitle: dialog.querySelector('.hx-entry-dialog__subtitle'),
        guarantee: dialog.querySelector('.hx-entry-dialog__guarantee'),
        stats: dialog.querySelector('.hx-entry-dialog__stats'),
        shadHint: dialog.querySelector('.hx-entry-dialog__shad-hint'),
        tierCard: document.getElementById('hx-entry-tier-card'),
        tierEmoji: document.getElementById('hx-entry-tier-emoji'),
        tierTitle: document.getElementById('hx-entry-tier-title'),
        tierImpact: document.getElementById('hx-entry-tier-impact'),
        tierTagline: document.getElementById('hx-entry-tier-tagline'),
        tierSticker: document.getElementById('hx-entry-tier-sticker'),
        slider: document.getElementById('hx-entry-amount-slider'),
        amountInput: document.getElementById('hx-entry-amount-input'),
        btnSupport: document.getElementById('hx-entry-btn-support'),
        btnFree: document.getElementById('hx-entry-btn-free'),
        linkCompare: document.getElementById('hx-entry-link-compare'),
        donateForm: document.getElementById('hx-entry-donate-form'),
        nonce: document.getElementById('hx-entry-donation-nonce'),
        amountHidden: document.getElementById('hx-entry-amount-hidden'),
        returnUrl: document.getElementById('hx-entry-return-url'),
        donorHidden: document.getElementById('hx-entry-donor-hidden'),
        messageHidden: document.getElementById('hx-entry-message-hidden'),
        wallHidden: document.getElementById('hx-entry-wall-hidden'),
        donorName: document.getElementById('hx-entry-donor-name'),
        showWall: document.getElementById('hx-entry-show-wall'),
        dismiss: document.getElementById('hx-entry-dismiss'),
        panel: dialog.querySelector('.hx-entry-dialog__panel'),
    };

    function formatToman(num) {
        var n = Math.round(num) || 0;
        try {
            return new Intl.NumberFormat('fa-IR').format(n);
        } catch (e) {
            return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '٬');
        }
    }

    function normalizeDigits(str) {
        var s = String(str || '');
        var persian = '۰۱۲۳۴۵۶۷۸۹';
        var arabic = '٠١٢٣٤٥٦٧٨٩';
        var i;
        for (i = 0; i < 10; i++) {
            s = s.split(persian.charAt(i)).join(String(i));
            s = s.split(arabic.charAt(i)).join(String(i));
        }
        return s.replace(/[^\d]/g, '');
    }

    function parseInputValue(str) {
        var digits = normalizeDigits(str);
        if (!digits) {
            return null;
        }
        var n = parseInt(digits, 10);
        return isNaN(n) ? null : n;
    }

    function clampAmount(amount) {
        return Math.max(cfg.minAmount, Math.min(cfg.maxAmount, Math.round(amount) || cfg.minAmount));
    }

    function isDismissed() {
        try {
            var raw = localStorage.getItem(STORAGE_KEY);
            if (!raw) {
                return false;
            }
            return parseInt(raw, 10) > Date.now();
        } catch (err) {
            return false;
        }
    }

    function setDismissed() {
        if (!els.dismiss || !els.dismiss.checked) {
            return;
        }
        try {
            var days = cfg.dismissDays || 30;
            localStorage.setItem(STORAGE_KEY, String(Date.now() + days * 86400000));
        } catch (err) { /* ignore */ }
    }

    function getTier(amount) {
        var tiers = cfg.tiers;
        var active = tiers[0];
        var i;
        for (i = 0; i < tiers.length; i++) {
            if (amount >= tiers[i].min) {
                active = tiers[i];
            }
        }
        return active;
    }

    function amountFromSliderPos(pos) {
        var min = cfg.minAmount;
        var max = cfg.maxAmount;
        var ratio = Math.max(0, Math.min(100, pos)) / 100;
        var logMin = Math.log(min);
        var logMax = Math.log(max);
        return Math.round(Math.exp(logMin + (logMax - logMin) * ratio));
    }

    function sliderPosFromAmount(amount) {
        var min = cfg.minAmount;
        var max = cfg.maxAmount;
        var clamped = Math.max(min, Math.min(max, amount));
        var logMin = Math.log(min);
        var logMax = Math.log(max);
        var ratio = (Math.log(clamped) - logMin) / (logMax - logMin);
        return Math.round(ratio * 100);
    }

    function snapAmount(amount) {
        var tiers = cfg.tiers;
        var best = cfg.minAmount;
        var i;
        amount = clampAmount(amount);
        for (i = 0; i < tiers.length; i++) {
            if (amount >= tiers[i].min * 0.88) {
                best = tiers[i].min;
            }
        }
        var snapRatio = best < 50000 ? 0.18 : 0.12;
        if (Math.abs(amount - best) < best * snapRatio) {
            return best;
        }
        return amount;
    }

    function setAmountInputFormatted(amount) {
        if (!els.amountInput || amountEditing) {
            return;
        }
        els.amountInput.value = formatToman(amount);
    }

    function syncAmount(amount, animate, formatInput) {
        amount = clampAmount(amount);
        state.amount = amount;
        if (els.slider) {
            els.slider.value = String(sliderPosFromAmount(amount));
        }
        if (formatInput) {
            setAmountInputFormatted(amount);
        }
        updateTierUI(amount, animate);
    }

    function updateTierUI(amount, animate) {
        var tier = getTier(amount);
        state.amount = amount;

        if (els.tierEmoji) {
            els.tierEmoji.textContent = tier.emoji || '☕';
        }
        if (els.tierSticker) {
            if (tier.sticker) {
                els.tierSticker.textContent = tier.sticker;
                els.tierSticker.hidden = false;
            } else {
                els.tierSticker.textContent = '';
                els.tierSticker.hidden = true;
            }
        }
        if (els.tierTitle) {
            els.tierTitle.textContent = tier.title || '';
        }
        if (els.tierImpact) {
            els.tierImpact.textContent = tier.impact || '';
        }
        if (els.tierTagline) {
            els.tierTagline.textContent = tier.tagline || '';
            els.tierTagline.hidden = !tier.tagline;
        }

        if (els.tierCard) {
            els.tierCard.className = 'hx-entry-tier hx-entry-tier--' + (tier.theme || 'tier-coffee');
            if (animate) {
                els.tierCard.classList.remove('hx-entry-tier--pop');
                void els.tierCard.offsetWidth;
                els.tierCard.classList.add('hx-entry-tier--pop');
            }
        }

        updateButtons();
    }

    function resetSupportButton() {
        if (!els.btnSupport) {
            return;
        }
        var copy = cfg.copy[state.entry] || cfg.copy.arc;
        var formatted = formatToman(state.amount);
        if (!cfg.donationsOn) {
            els.btnSupport.disabled = true;
            els.btnSupport.textContent = cfg.i18n.donationsOff || 'درگاه در دسترس نیست';
        } else {
            els.btnSupport.disabled = false;
            els.btnSupport.textContent = (copy.support || 'حمایت') + ' — ' + formatted + ' ' + (cfg.i18n.toman || 'تومان');
        }
    }

    function updateButtons() {
        var copy = cfg.copy[state.entry] || cfg.copy.arc;
        var formatted = formatToman(state.amount);

        if (els.btnSupport) {
            if (!cfg.donationsOn) {
                els.btnSupport.disabled = true;
                els.btnSupport.textContent = cfg.i18n.donationsOff || 'درگاه در دسترس نیست';
            } else {
                els.btnSupport.disabled = false;
                els.btnSupport.textContent = (copy.support || 'حمایت') + ' — ' + formatted + ' ' + (cfg.i18n.toman || 'تومان');
            }
        }
        if (els.btnFree) {
            els.btnFree.textContent = copy.enter || 'ورود رایگان';
        }
    }

    function setCopy(entry) {
        var copy = cfg.copy[entry] || cfg.copy.arc;
        if (els.title) {
            els.title.textContent = copy.title || '';
        }
        if (els.subtitle) {
            els.subtitle.textContent = copy.subtitle || '';
        }
        if (els.guarantee) {
            els.guarantee.textContent = cfg.guarantee || '';
            els.guarantee.hidden = !cfg.guarantee;
        }
        if (els.stats) {
            els.stats.textContent = cfg.statsLine || '';
            els.stats.hidden = !cfg.statsLine;
        }
        if (els.shadHint) {
            els.shadHint.textContent = copy.hint || '';
            els.shadHint.hidden = entry !== 'shad' || !copy.hint;
        }
        if (els.linkCompare) {
            els.linkCompare.classList.toggle('is-hidden', entry !== 'shad');
        }
        updateButtons();
    }

    function getFocusableElements() {
        var root = els.panel || dialog;
        return Array.prototype.slice.call(root.querySelectorAll(FOCUSABLE)).filter(function (el) {
            return !el.hidden && el.offsetParent !== null && !el.disabled;
        });
    }

    function trapFocus(e) {
        if (e.key !== 'Tab' || !dialog.classList.contains('is-open')) {
            return;
        }
        var focusables = getFocusableElements();
        if (!focusables.length) {
            return;
        }
        var first = focusables[0];
        var last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
        }
    }

    function openDialog(entry, href, trigger) {
        if (isDismissed()) {
            goPanel(href);
            return;
        }

        lastTrigger = trigger || null;
        state.entry = entry === 'shad' ? 'shad' : 'arc';
        state.href = href || (state.entry === 'shad' ? 'https://app.hesabix.ir' : 'https://arc.hesabix.ir');

        setCopy(state.entry);
        resetSupportButton();

        var startAmount = cfg.defaultAmount || 50000;
        syncAmount(startAmount, false, true);

        if (els.nonce && cfg.nonce) {
            els.nonce.value = cfg.nonce;
        }
        if (els.returnUrl) {
            els.returnUrl.value = state.href;
        }

        dialog.classList.add('is-open');
        dialog.setAttribute('aria-hidden', 'false');
        document.documentElement.classList.add('hx-entry-dialog-open');
        document.body.classList.add('hx-entry-dialog-open');

        if (els.btnFree) {
            els.btnFree.focus();
        }
    }

    function closeDialog() {
        dialog.classList.remove('is-open');
        dialog.setAttribute('aria-hidden', 'true');
        document.documentElement.classList.remove('hx-entry-dialog-open');
        document.body.classList.remove('hx-entry-dialog-open');
        resetSupportButton();
        if (lastTrigger && typeof lastTrigger.focus === 'function') {
            lastTrigger.focus();
        }
        lastTrigger = null;
    }

    function goPanel(href) {
        var url = href || state.href;
        if (!url) {
            return;
        }
        window.open(url, '_blank', 'noopener,noreferrer');
    }

    function submitDonation() {
        if (!cfg.donationsOn || !els.donateForm) {
            goPanel(state.href);
            return;
        }

        var amount = snapAmount(state.amount);
        syncAmount(amount, false, true);

        var tier = getTier(amount);
        if (els.amountHidden) {
            els.amountHidden.value = String(amount);
        }
        if (els.returnUrl) {
            els.returnUrl.value = state.href;
        }
        if (els.donorHidden && els.donorName) {
            els.donorHidden.value = els.donorName.value.trim();
        }
        if (els.messageHidden) {
            var slug = tier.slug || tier.theme || 'tier';
            els.messageHidden.value = 'entry-dialog:' + slug + ':' + state.entry;
        }
        if (els.wallHidden && els.showWall) {
            if (els.showWall.checked) {
                els.wallHidden.disabled = false;
                els.wallHidden.checked = true;
            } else {
                els.wallHidden.disabled = true;
                els.wallHidden.checked = false;
            }
        }

        if (els.btnSupport) {
            els.btnSupport.disabled = true;
            els.btnSupport.textContent = cfg.i18n.payProcessing || '…';
        }

        setDismissed();
        closeDialog();
        els.donateForm.submit();
    }

    function bindTriggers() {
        document.addEventListener('click', function (e) {
            var trigger = e.target.closest('[data-hesabix-entry]');
            if (!trigger) {
                return;
            }

            var entry = trigger.getAttribute('data-hesabix-entry');
            var href = trigger.getAttribute('data-hesabix-href') || trigger.getAttribute('href');
            if (!href) {
                return;
            }

            e.preventDefault();
            openDialog(entry, href, trigger);
        });

        document.addEventListener('keydown', function (e) {
            var trigger = e.target.closest('[data-hesabix-entry]');
            if (!trigger || (e.key !== 'Enter' && e.key !== ' ')) {
                return;
            }

            e.preventDefault();
            var entry = trigger.getAttribute('data-hesabix-entry');
            var href = trigger.getAttribute('data-hesabix-href') || trigger.getAttribute('href');
            if (href) {
                openDialog(entry, href, trigger);
            }
        });
    }

    function bindDialog() {
        dialog.querySelectorAll('[data-hx-entry-close]').forEach(function (el) {
            el.addEventListener('click', closeDialog);
        });

        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && dialog.classList.contains('is-open')) {
                closeDialog();
            }
            trapFocus(e);
        });

        window.addEventListener('pageshow', function (e) {
            if (e.persisted) {
                resetSupportButton();
            }
        });

        if (els.slider) {
            els.slider.addEventListener('input', function () {
                var amount = amountFromSliderPos(parseInt(els.slider.value, 10));
                syncAmount(amount, false, true);
            });
            els.slider.addEventListener('change', function () {
                var amount = snapAmount(amountFromSliderPos(parseInt(els.slider.value, 10)));
                syncAmount(amount, true, true);
            });
        }

        if (els.amountInput) {
            els.amountInput.addEventListener('focus', function () {
                amountEditing = true;
            });

            els.amountInput.addEventListener('input', function () {
                var parsed = parseInputValue(els.amountInput.value);
                if (parsed === null) {
                    return;
                }
                amountEditing = true;
                var amount = clampAmount(parsed);
                state.amount = amount;
                if (els.slider) {
                    els.slider.value = String(sliderPosFromAmount(amount));
                }
                updateTierUI(amount, false);
            });

            els.amountInput.addEventListener('blur', function () {
                amountEditing = false;
                var parsed = parseInputValue(els.amountInput.value);
                var amount = snapAmount(parsed === null ? cfg.minAmount : parsed);
                syncAmount(amount, true, true);
            });

            els.amountInput.addEventListener('keydown', function (e) {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    els.amountInput.blur();
                }
            });
        }

        if (els.btnFree) {
            els.btnFree.addEventListener('click', function () {
                setDismissed();
                closeDialog();
                goPanel(state.href);
            });
        }

        if (els.btnSupport) {
            els.btnSupport.addEventListener('click', function () {
                setDismissed();
                submitDonation();
            });
        }
    }

    bindTriggers();
    bindDialog();
})();
