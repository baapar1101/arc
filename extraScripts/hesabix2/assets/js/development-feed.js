/**
 * فیلتر timeline وضعیت توسعه
 */
(function () {
    'use strict';

    var root = document.getElementById('dev-timeline');
    if (!root) {
        return;
    }

    var tabs = root.querySelectorAll('[data-dev-filter]');
    var items = root.querySelectorAll('[data-dev-timeline-item]');
    var empty = root.querySelector('[data-dev-timeline-empty]');

    if (!tabs.length || !items.length) {
        return;
    }

    function setActive(filter) {
        tabs.forEach(function (tab) {
            var isActive = tab.getAttribute('data-dev-filter') === filter;
            tab.classList.toggle('dev-timeline-tab--active', isActive);
            tab.setAttribute('aria-selected', isActive ? 'true' : 'false');
        });

        var visible = 0;
        items.forEach(function (item) {
            var slug = item.getAttribute('data-repo-slug') || '';
            var show = filter === 'all' || slug === filter;
            item.hidden = !show;
            if (show) {
                visible++;
            }
        });

        if (empty) {
            empty.hidden = visible > 0;
        }
    }

    tabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
            setActive(tab.getAttribute('data-dev-filter') || 'all');
        });
    });

    setActive('all');
})();
