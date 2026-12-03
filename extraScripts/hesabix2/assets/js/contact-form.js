(function () {
	'use strict';

	var cfg = window.hesabix2ContactForm || {};
	var form = document.querySelector('[data-contact-form]');
	if (!form || !cfg.restUrl) {
		return;
	}

	var submitBtn = form.querySelector('[data-contact-submit]');
	var wrap = form.querySelector('[data-captcha-wrap]');
	if (!wrap) {
		return;
	}

	function toAsciiDigits(value) {
		return String(value).replace(/[\u06F0-\u06F9\u0660-\u0669]/g, function (ch) {
			var code = ch.charCodeAt(0);
			if (code >= 0x06f0 && code <= 0x06f9) {
				return String(code - 0x06f0);
			}
			if (code >= 0x0660 && code <= 0x0669) {
				return String(code - 0x0660);
			}
			return '';
		});
	}

	function setSubmitEnabled(enabled) {
		if (submitBtn) {
			submitBtn.disabled = !enabled;
		}
	}

	function api(path, method, body) {
		var headers = {
			Accept: 'application/json',
			'Content-Type': 'application/json',
		};
		if (cfg.nonce) {
			headers['X-WP-Nonce'] = cfg.nonce;
		}
		return fetch(cfg.restUrl.replace(/\/$/, '') + path, {
			method: method || 'POST',
			credentials: 'same-origin',
			headers: headers,
			body: body ? JSON.stringify(body) : undefined,
		}).then(function (res) {
			return res.json().then(function (json) {
				return { ok: res.ok, json: json };
			});
		});
	}

	function loadCaptcha() {
		var img = wrap.querySelector('[data-captcha-img]');
		var idInput = wrap.querySelector('[data-captcha-id]');
		var codeInput = wrap.querySelector('[data-captcha-code]');

		setSubmitEnabled(false);
		if (codeInput) {
			codeInput.value = '';
		}
		if (img) {
			img.removeAttribute('src');
		}
		if (idInput) {
			idInput.value = '';
		}

		return api('/contact/captcha', 'POST', {}).then(function (res) {
			if (!res.ok || !res.json.success || !res.json.data) {
				throw new Error(
					(res.json && res.json.message) || 'خطا در بارگذاری کد امنیتی'
				);
			}
			var d = res.json.data;
			if (idInput) {
				idInput.value = d.captcha_id || '';
			}
			if (img && d.image_base64) {
				img.src =
					'data:image/png;base64,' +
					String(d.image_base64).replace(/^data:image\/\w+;base64,/, '');
			}
			setSubmitEnabled(Boolean(idInput && idInput.value));
		});
	}

	var codeInput = wrap.querySelector('[data-captcha-code]');
	if (codeInput) {
		codeInput.addEventListener('input', function () {
			var normalized = toAsciiDigits(codeInput.value);
			if (normalized !== codeInput.value) {
				codeInput.value = normalized;
			}
		});
	}

	form.addEventListener('submit', function () {
		if (codeInput) {
			codeInput.value = toAsciiDigits(codeInput.value).trim();
		}
	});

	loadCaptcha().catch(function () {
		setSubmitEnabled(false);
	});

	var refreshBtn = wrap.querySelector('[data-captcha-refresh]');
	if (refreshBtn) {
		refreshBtn.addEventListener('click', function () {
			loadCaptcha().catch(function () {
				setSubmitEnabled(false);
			});
		});
	}
})();
