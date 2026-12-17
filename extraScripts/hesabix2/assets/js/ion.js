(function () {
    var form = document.getElementById('ion-signup-form');
    if (!form) {
        return;
    }
    var button = form.querySelector('[type="submit"]');
    var label = button ? button.textContent : '';

    function restore() {
        if (!button) {
            return;
        }
        var id = form.querySelector('[data-captcha-id]');
        button.disabled = !(id && id.value);
        button.textContent = label;
    }

    form.addEventListener('submit', function () {
        if (!button || button.disabled) {
            return;
        }
        button.disabled = true;
        button.textContent = 'در حال ثبت…';
    });

    window.addEventListener('pageshow', function (event) {
        if (!event.persisted) {
            return;
        }
        var refresh = form.querySelector('[data-captcha-refresh]');
        if (refresh) {
            refresh.click();
            return;
        }
        restore();
    });
})();
