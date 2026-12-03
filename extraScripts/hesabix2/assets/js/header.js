/**
 * هدر — مگامنو، جستجو، منوی موبایل، focus trap
 *
 * @package Hesabix2
 */
(function () {
    'use strict';

    var menuToggleBtn = null;

    function getFocusable(container) {
        if (!container) return [];
        return Array.prototype.slice.call(
            container.querySelectorAll(
                'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
            )
        ).filter(function (el) {
            return !el.hasAttribute('hidden') && el.offsetParent !== null;
        });
    }

    function resetMegaPanelPosition(panel) {
        if (!panel || !panel.hasAttribute('data-mega-positioned')) {
            return;
        }
        panel.removeAttribute('data-mega-positioned');
        panel.style.top = '';
        panel.style.left = '';
        panel.style.right = '';
    }

    /**
     * مگامنو را داخل viewport قرار می‌دهد (RTL: لبهٔ راست دکمه، گسترش به چپ).
     */
    function positionMegaPanel(root, panel) {
        if (!root || !panel) {
            return;
        }
        var margin = 16;
        var gap = 8;
        var trigger = root.getBoundingClientRect();
        var isRtl = (document.documentElement.getAttribute('dir') || 'rtl') === 'rtl';
        var panelWidth = panel.offsetWidth;
        var top = trigger.bottom + gap;

        panel.setAttribute('data-mega-positioned', '1');
        panel.style.top = top + 'px';

        if (isRtl) {
            var left = trigger.right - panelWidth;
            if (left < margin) {
                left = margin;
            }
            var maxLeft = window.innerWidth - margin - panelWidth;
            if (left > maxLeft) {
                left = Math.max(margin, maxLeft);
            }
            panel.style.left = left + 'px';
            panel.style.right = 'auto';
        } else {
            var leftLtr = trigger.left;
            if (leftLtr + panelWidth > window.innerWidth - margin) {
                leftLtr = window.innerWidth - margin - panelWidth;
            }
            if (leftLtr < margin) {
                leftLtr = margin;
            }
            panel.style.left = leftLtr + 'px';
            panel.style.right = 'auto';
        }
    }

    function closeDropdowns(except) {
        document.querySelectorAll('[data-header-dropdown].is-open').forEach(function (el) {
            if (except && el === except) return;
            el.classList.remove('is-open');
            var btn = el.querySelector('.hesabix-header-dropdown__trigger');
            var panel = el.querySelector('.hesabix-header-mega__panel, .hesabix-header-drop__panel');
            if (btn) btn.setAttribute('aria-expanded', 'false');
            if (panel) {
                if (panel.classList.contains('hesabix-header-mega__panel')) {
                    resetMegaPanelPosition(panel);
                }
                panel.hidden = true;
            }
        });
        document.querySelectorAll('[data-header-more].is-open').forEach(function (el) {
            el.classList.remove('is-open');
            var btn = el.querySelector('.hesabix-header-more__trigger');
            var panel = el.querySelector('.hesabix-header-more__panel');
            if (btn) btn.setAttribute('aria-expanded', 'false');
            if (panel) panel.hidden = true;
        });
        document.querySelectorAll('[data-header-search].is-open').forEach(function (el) {
            el.classList.remove('is-open');
            var btn = el.querySelector('.hesabix-header-search__trigger');
            var panel = el.querySelector('.hesabix-header-search__panel');
            if (btn) btn.setAttribute('aria-expanded', 'false');
            if (panel) panel.hidden = true;
        });
    }

    function initDropdowns() {
        document.querySelectorAll('[data-header-dropdown]').forEach(function (root) {
            var btn = root.querySelector('.hesabix-header-dropdown__trigger');
            var panel = root.querySelector('.hesabix-header-mega__panel, .hesabix-header-drop__panel');
            if (!btn || !panel) return;

            btn.addEventListener('click', function (e) {
                e.preventDefault();
                e.stopPropagation();
                var wasOpen = root.classList.contains('is-open');
                closeDropdowns();
                if (!wasOpen) {
                    root.classList.add('is-open');
                    btn.setAttribute('aria-expanded', 'true');
                    panel.hidden = false;
                    if (panel.classList.contains('hesabix-header-mega__panel')) {
                        requestAnimationFrame(function () {
                            positionMegaPanel(root, panel);
                        });
                    }
                }
            });

            panel.addEventListener('click', function (e) {
                var link = e.target.closest('a[href]');
                if (link && link.href) {
                    closeDropdowns();
                }
            });
        });
    }

    function initSearch() {
        document.querySelectorAll('[data-header-search]').forEach(function (root) {
            var btn = root.querySelector('.hesabix-header-search__trigger');
            var panel = root.querySelector('.hesabix-header-search__panel');
            var input = root.querySelector('input[type="search"]');
            if (!btn || !panel) return;

            btn.addEventListener('click', function (e) {
                e.preventDefault();
                e.stopPropagation();
                var wasOpen = root.classList.contains('is-open');
                closeDropdowns();
                if (!wasOpen) {
                    root.classList.add('is-open');
                    btn.setAttribute('aria-expanded', 'true');
                    panel.hidden = false;
                    if (input) setTimeout(function () { input.focus(); }, 50);
                } else {
                    root.classList.remove('is-open');
                    btn.setAttribute('aria-expanded', 'false');
                    panel.hidden = true;
                }
            });
        });
    }

    function initMobileNavGroups() {
        document.querySelectorAll('[data-mobile-nav-group]').forEach(function (group) {
            var btn = group.querySelector('.hesabix-mobile-nav-group__trigger');
            var panel = group.querySelector('.hesabix-mobile-nav-group__panel');
            if (!btn || !panel) return;

            btn.addEventListener('click', function (e) {
                e.preventDefault();
                var open = group.classList.toggle('is-open');
                btn.setAttribute('aria-expanded', open ? 'true' : 'false');
                panel.hidden = !open;
            });
        });
    }

    function initMobileMenu() {
        menuToggleBtn = document.getElementById('menu-toggle');
        var closeBtn = document.getElementById('menu-close');
        var panel = document.getElementById('mobile-menu');
        var backdrop = document.getElementById('mobile-menu-backdrop');
        var drawer = panel ? panel.querySelector('.hesabix-mobile-drawer') : null;
        if (!menuToggleBtn || !panel) return;

        var iconOpen = menuToggleBtn.querySelector('.menu-icon-open');
        var iconClose = menuToggleBtn.querySelector('.menu-icon-close');
        var lastFocus = null;

        function trapFocus(e) {
            if (!panel.classList.contains('is-open') || e.key !== 'Tab' || !drawer) return;
            var focusable = getFocusable(drawer);
            if (!focusable.length) return;
            var first = focusable[0];
            var last = focusable[focusable.length - 1];
            if (e.shiftKey && document.activeElement === first) {
                e.preventDefault();
                last.focus();
            } else if (!e.shiftKey && document.activeElement === last) {
                e.preventDefault();
                first.focus();
            }
        }

        function openMenu() {
            closeDropdowns();
            lastFocus = document.activeElement;
            panel.classList.add('is-open');
            panel.setAttribute('aria-hidden', 'false');
            menuToggleBtn.setAttribute('aria-expanded', 'true');
            if (iconOpen) iconOpen.classList.add('is-hidden');
            if (iconClose) iconClose.classList.remove('is-hidden');
            document.body.classList.add('hesabix-menu-open');
            document.documentElement.style.overflow = 'hidden';
            document.body.style.overflow = 'hidden';
            document.addEventListener('keydown', trapFocus);
            var focusable = getFocusable(drawer);
            if (focusable.length) {
                setTimeout(function () { focusable[0].focus(); }, 50);
            }
        }

        function closeMenu() {
            panel.classList.remove('is-open');
            panel.setAttribute('aria-hidden', 'true');
            menuToggleBtn.setAttribute('aria-expanded', 'false');
            if (iconOpen) iconOpen.classList.remove('is-hidden');
            if (iconClose) iconClose.classList.add('is-hidden');
            document.body.classList.remove('hesabix-menu-open');
            document.documentElement.style.overflow = '';
            document.body.style.overflow = '';
            document.removeEventListener('keydown', trapFocus);
            if (lastFocus && typeof lastFocus.focus === 'function') {
                lastFocus.focus();
            }
        }

        menuToggleBtn.addEventListener('click', function (e) {
            e.preventDefault();
            e.stopPropagation();
            if (panel.classList.contains('is-open')) {
                closeMenu();
            } else {
                openMenu();
            }
        });

        if (closeBtn) {
            closeBtn.addEventListener('click', function (e) {
                e.preventDefault();
                closeMenu();
            });
        }
        if (backdrop) {
            backdrop.addEventListener('click', closeMenu);
        }

        var nav = panel.querySelector('.hesabix-mobile-drawer__nav');
        if (nav) {
            nav.addEventListener('click', function (e) {
                var a = e.target.closest('a');
                if (a && a.href) closeMenu();
            });
        }

        window.hesabixCloseMobileMenu = closeMenu;
    }

    document.addEventListener('click', function (e) {
        if (!e.target.closest('[data-header-dropdown]') && !e.target.closest('[data-header-search]') && !e.target.closest('[data-header-more]')) {
            closeDropdowns();
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        var mobilePanel = document.getElementById('mobile-menu');
        if (mobilePanel && mobilePanel.classList.contains('is-open') && typeof window.hesabixCloseMobileMenu === 'function') {
            window.hesabixCloseMobileMenu();
            return;
        }
        closeDropdowns();
    });

    function repositionOpenMegaPanels() {
        document.querySelectorAll('[data-header-dropdown].is-open').forEach(function (root) {
            var panel = root.querySelector('.hesabix-header-mega__panel');
            if (panel && !panel.hidden) {
                positionMegaPanel(root, panel);
            }
        });
    }

    function init() {
        initDropdowns();
        initSearch();
        initMobileNavGroups();
        initMobileMenu();
        window.addEventListener('resize', repositionOpenMegaPanels);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
