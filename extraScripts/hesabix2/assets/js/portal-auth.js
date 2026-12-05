/**
 * پورتال مشتریان — احراز هویت مجتمع
 */
(function () {
	'use strict';

	var cfg = window.hesabix2PortalAuth || {};
	var restBase = (cfg.restUrl || '').replace(/\/$/, '');
	var nonce = cfg.nonce || '';

	var app = document.getElementById('hpauth-app');
	if (!app || !restBase) {
		return;
	}

	function safeRedirectTarget(raw) {
		var fallback = cfg.homeUrl || '/';
		try {
			var url = new URL(raw || fallback, window.location.origin);
			if (url.origin !== window.location.origin) {
				return fallback;
			}
			return url.pathname + url.search + url.hash;
		} catch (e) {
			return fallback;
		}
	}

	var redirectTo = safeRedirectTarget(app.getAttribute('data-redirect-to'));
	var initialTab = app.getAttribute('data-initial-tab') || 'login';
	var alertEl = document.getElementById('hpauth-alert');
	var loginSessionId = '';
	var registerSessionId = '';
	var registerVerificationToken = '';
	var forgotSessionId = '';
	var resetToken = '';
	var registerRequireOtp = true;
	var emailLoginEnabled = true;
	var loginOtpChannel = '';
	var loginChannelsReady = false;
	var forgotOtpChannel = '';
	var forgotChannelsReady = false;
	var forgotIdentifier = '';

	var channelLabels = {
		sms: 'پیامک',
		email: 'ایمیل',
		telegram: 'تلگرام',
	};

	function looksLikeEmail(value) {
		return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(value || '').trim());
	}

	function getIdentifierFromForm(form) {
		var input =
			(form && form.querySelector('[data-identifier-input]')) ||
			(form && form.querySelector('[name="identifier"]')) ||
			(form && form.querySelector('[name="mobile"]'));
		return input ? String(input.value || '').trim() : '';
	}

	function renderChannelOptions(container, channels, selected, onSelect) {
		if (!container) {
			return;
		}
		container.innerHTML = '';
		channels.forEach(function (ch) {
			var btn = document.createElement('button');
			btn.type = 'button';
			btn.className = 'hpauth-channel__btn' + (ch === selected ? ' is-active' : '');
			btn.setAttribute('data-channel', ch);
			btn.textContent = channelLabels[ch] || ch;
			btn.addEventListener('click', function () {
				container.querySelectorAll('.hpauth-channel__btn').forEach(function (b) {
					b.classList.toggle('is-active', b === btn);
				});
				onSelect(ch);
			});
			container.appendChild(btn);
		});
	}

	function showAlert(msg, type) {
		if (!alertEl) {
			return;
		}
		alertEl.textContent = msg;
		alertEl.className = 'hpauth-alert hpauth-alert--' + (type || 'error');
		alertEl.hidden = !msg;
	}

	function setButtonLoading(btn, loading) {
		if (!btn) {
			return;
		}
		btn.classList.toggle('is-loading', !!loading);
		btn.disabled = !!loading;
	}

	function setFormLoading(form, loading) {
		if (!form) {
			return;
		}
		form.classList.toggle('is-loading', !!loading);
		form.querySelectorAll('.hpauth-submit[type="submit"]').forEach(function (btn) {
			btn.disabled = !!loading;
		});
	}

	var otpTimerInterval = null;

	function startOtpTimer(timerEl, seconds) {
		if (!timerEl) {
			return;
		}
		if (otpTimerInterval) {
			clearInterval(otpTimerInterval);
		}
		var left = seconds || 60;
		timerEl.hidden = false;
		function tick() {
			if (left <= 0) {
				clearInterval(otpTimerInterval);
				otpTimerInterval = null;
				timerEl.textContent = '';
				timerEl.hidden = true;
				return;
			}
			timerEl.textContent = 'ارسال مجدد تا ' + left + ' ثانیه دیگر';
			left -= 1;
		}
		tick();
		otpTimerInterval = setInterval(tick, 1000);
	}

	function focusFirstField(view) {
		if (!view) {
			return;
		}
		var el = view.querySelector(
			'input:not([type="hidden"]):not([disabled]), textarea:not([disabled])'
		);
		if (el) {
			el.focus();
		}
	}

	function initPasswordToggles() {
		app.querySelectorAll('[data-password-toggle]').forEach(function (btn) {
			btn.addEventListener('click', function () {
				var wrap = btn.closest('.hpauth-input-wrap');
				var input = wrap && wrap.querySelector('input');
				if (!input) {
					return;
				}
				var show = input.type === 'password';
				input.type = show ? 'text' : 'password';
				btn.classList.toggle('is-visible', show);
				btn.setAttribute('aria-pressed', show ? 'true' : 'false');
				btn.setAttribute(
					'aria-label',
					show ? 'مخفی کردن رمز عبور' : 'نمایش رمز عبور'
				);
			});
		});
	}

	function initPasswordStrength() {
		var input = document.getElementById('hpauth-reg-password');
		var meter = app.querySelector('[data-password-strength]');
		if (!input || !meter) {
			return;
		}
		input.addEventListener('input', function () {
			var val = input.value || '';
			if (!val.length) {
				meter.setAttribute('aria-hidden', 'true');
				meter.className = 'hpauth-password-strength';
				return;
			}
			meter.setAttribute('aria-hidden', 'false');
			var score = 0;
			if (val.length >= 8) {
				score += 1;
			}
			if (/[0-9]/.test(val)) {
				score += 1;
			}
			if (/[^A-Za-z0-9]/.test(val)) {
				score += 1;
			}
			meter.className = 'hpauth-password-strength';
			if (score >= 3) {
				meter.classList.add('is-strong');
			} else if (score === 2) {
				meter.classList.add('is-good');
			} else {
				meter.classList.add('is-fair');
			}
		});
	}

	function apiError(res) {
		if (res.json && res.json.message) {
			return res.json.message;
		}
		if (res.json && res.json.code) {
			return String(res.json.code);
		}
		return 'خطا در ارتباط با سرور';
	}

	function api(path, method, body) {
		var opts = {
			method: method || 'POST',
			headers: {
				'Content-Type': 'application/json',
				'X-WP-Nonce': nonce,
			},
			credentials: 'same-origin',
		};
		if (body && method !== 'GET') {
			opts.body = JSON.stringify(body);
		}
		return fetch(restBase + path, opts).then(function (r) {
			return r.json().then(function (j) {
				return { ok: r.ok, status: r.status, json: j };
			});
		});
	}

	function getCaptchaFromWrap(wrap) {
		if (!wrap) {
			return null;
		}
		var id = wrap.querySelector('[data-captcha-id]');
		var code = wrap.querySelector('[data-captcha-code]');
		if (!id || !code) {
			return null;
		}
		return {
			captcha_id: id.value,
			captcha_code: code.value.trim(),
		};
	}

	function loadCaptcha(wrap) {
		var img = wrap.querySelector('[data-captcha-img]');
		var idInput = wrap.querySelector('[data-captcha-id]');
		var codeInput = wrap.querySelector('[data-captcha-code]');
		if (codeInput) {
			codeInput.value = '';
		}
		return api('/captcha', 'POST', {}).then(function (res) {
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
					'data:image/png;base64,' + d.image_base64.replace(/^data:image\/\w+;base64,/, '');
			}
		});
	}

	function initCaptchas() {
		var wraps = app.querySelectorAll('[data-captcha-wrap]');
		wraps.forEach(function (wrap) {
			loadCaptcha(wrap).catch(function (e) {
				showAlert(e.message, 'error');
			});
			var btn = wrap.querySelector('[data-captcha-refresh]');
			if (btn) {
				btn.addEventListener('click', function () {
					loadCaptcha(wrap).catch(function (e) {
						showAlert(e.message, 'error');
					});
				});
			}
		});
	}

	function switchTab(tab) {
		var activeView = null;
		app.querySelectorAll('.hpauth-tabs__btn').forEach(function (btn) {
			var active = btn.getAttribute('data-tab') === tab;
			btn.classList.toggle('is-active', active);
			btn.setAttribute('aria-selected', active ? 'true' : 'false');
		});
		app.querySelectorAll('.hpauth-view').forEach(function (view) {
			var show = view.getAttribute('data-view') === tab;
			view.hidden = !show;
			if (show) {
				activeView = view;
			}
		});
		showAlert('', '');
		focusFirstField(activeView);
		if (history.replaceState) {
			var url = new URL(window.location.href);
			url.searchParams.set('hpauth', tab);
			history.replaceState({}, '', url);
		}
	}

	app.querySelectorAll('.hpauth-tabs__btn').forEach(function (btn) {
		btn.addEventListener('click', function () {
			switchTab(btn.getAttribute('data-tab'));
		});
	});

	app.querySelectorAll('[data-switch-tab]').forEach(function (btn) {
		btn.addEventListener('click', function () {
			switchTab(btn.getAttribute('data-switch-tab'));
		});
	});

	/* ورود: حالت رمز / OTP */
	var loginMode = 'password';
	app.querySelectorAll('[data-login-mode]').forEach(function (btn) {
		btn.addEventListener('click', function () {
			loginMode = btn.getAttribute('data-login-mode');
			app.querySelectorAll('[data-login-mode]').forEach(function (b) {
				b.classList.toggle('is-active', b === btn);
			});
			var pwForm = document.getElementById('hpauth-form-login-password');
			var otpForm = document.getElementById('hpauth-form-login-otp');
			if (pwForm) {
				pwForm.hidden = loginMode !== 'password';
			}
			if (otpForm) {
				otpForm.hidden = loginMode !== 'otp';
			}
		});
	});

	function readOtp(container) {
		var digits = container.querySelectorAll('.hpauth-otp-digit');
		var s = '';
		digits.forEach(function (d) {
			s += (d.value || '').replace(/\D/g, '');
		});
		return s;
	}

	function setupOtpInputs(container) {
		var digits = container.querySelectorAll('.hpauth-otp-digit');
		digits.forEach(function (input, i) {
			input.addEventListener('input', function () {
				var v = input.value.replace(/\D/g, '').slice(-1);
				input.value = v;
				if (v && i < digits.length - 1) {
					digits[i + 1].focus();
				}
			});
			input.addEventListener('keydown', function (e) {
				if (e.key === 'Backspace' && !input.value && i > 0) {
					digits[i - 1].focus();
				}
			});
		});
		container.addEventListener('paste', function (e) {
			var paste = (e.clipboardData || window.clipboardData)
				.getData('text')
				.replace(/\D/g, '')
				.slice(0, digits.length);
			if (!paste) {
				return;
			}
			e.preventDefault();
			paste.split('').forEach(function (ch, idx) {
				if (digits[idx]) {
					digits[idx].value = ch;
				}
			});
			var last = Math.min(paste.length, digits.length) - 1;
			if (last >= 0 && digits[last]) {
				digits[last].focus();
			}
		});
	}

	var otpBlock = app.querySelector('[data-otp-block]');
	if (otpBlock) {
		setupOtpInputs(otpBlock);
	}
	var forgotOtp = app.querySelector('[data-forgot-otp-inputs]');
	if (forgotOtp) {
		setupOtpInputs(forgotOtp);
	}

	function loginRedirectPayload() {
		return {
			redirect_to: redirectTo,
			had_redirect: app.getAttribute('data-had-redirect') === '1' || !!cfg.hadRedirect,
		};
	}

	function onAuthSuccess(resData) {
		var dest = redirectTo;
		if (resData && resData.redirect_url) {
			dest = resData.redirect_url;
		} else if (
			app.getAttribute('data-had-redirect') !== '1' &&
			!cfg.hadRedirect &&
			((resData && resData.can_access_wp_admin) || cfg.canAccessAdmin) &&
			cfg.adminUrl
		) {
			dest = cfg.adminUrl;
		}
		window.location.href = dest;
	}

	/* ورود با رمز */
	var loginPwForm = document.getElementById('hpauth-form-login-password');
	if (loginPwForm) {
		loginPwForm.addEventListener('submit', function (e) {
			e.preventDefault();
			showAlert('', '');
			var cap = getCaptchaFromWrap(
				loginPwForm.querySelector('[data-captcha-wrap]')
			);
			var identifier = getIdentifierFromForm(loginPwForm);
			var password = loginPwForm.querySelector('[name="password"]').value;
			setFormLoading(loginPwForm, true);
			api(
				'/login',
				'POST',
				Object.assign({}, cap, { identifier: identifier, password: password }, loginRedirectPayload())
			)
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error(apiError(res) || 'ورود ناموفق بود');
					}
					onAuthSuccess(res.json.data);
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
					var w = loginPwForm.querySelector('[data-captcha-wrap]');
					if (w) {
						loadCaptcha(w);
					}
				})
				.finally(function () {
					setFormLoading(loginPwForm, false);
				});
		});
	}

	/* OTP ورود */
	var sendLoginOtpBtn = app.querySelector('[data-action="send-login-otp"]');
	var loginOtpTimer = app.querySelector('[data-otp-timer]');
	var loginChannelWrap = app.querySelector('[data-otp-channel-wrap]');
	var loginChannelOpts = app.querySelector('[data-otp-channel-opts]');

	function sendLoginOtpWithChannel(form, cap, identifier, channel) {
		return api(
			'/login/send-otp',
			'POST',
			Object.assign({}, cap, { identifier: identifier, channel: channel || '' })
		).then(function (res) {
			if (!res.ok || !res.json.success) {
				throw new Error((res.json && res.json.message) || 'ارسال کد ناموفق');
			}
			loginSessionId = (res.json.data && res.json.data.session_id) || '';
			loginOtpChannel = channel || (res.json.data && res.json.data.channel) || '';
			if (otpBlock) {
				otpBlock.hidden = false;
			}
			startOtpTimer(loginOtpTimer, 60);
			showAlert((res.json.data && res.json.data.message) || 'کد ارسال شد', 'success');
		});
	}

	if (sendLoginOtpBtn) {
		sendLoginOtpBtn.addEventListener('click', function () {
			var form = document.getElementById('hpauth-form-login-otp');
			var cap = getCaptchaFromWrap(form.querySelector('[data-captcha-wrap]'));
			var identifier = getIdentifierFromForm(form);
			if (!identifier) {
				showAlert('موبایل یا ایمیل را وارد کنید.', 'error');
				return;
			}
			showAlert('', '');
			setButtonLoading(sendLoginOtpBtn, true);

			var channelPromise;
			if (emailLoginEnabled && loginChannelWrap && loginChannelOpts) {
				channelPromise = api(
					'/login/available-channels',
					'POST',
					Object.assign({}, cap, { identifier: identifier })
				).then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error(apiError(res) || 'دریافت کانال‌ها ناموفق');
					}
					var channels = (res.json.data && res.json.data.channels) || [];
					var def =
						(res.json.data && res.json.data.default_channel) ||
						(looksLikeEmail(identifier) ? 'email' : 'sms');
					if (!channels.length) {
						channels = [def];
					}
					if (channels.length === 1) {
						loginChannelWrap.hidden = true;
						return channels[0];
					}
					loginChannelWrap.hidden = false;
					var selected = loginOtpChannel && channels.indexOf(loginOtpChannel) >= 0
						? loginOtpChannel
						: def;
					renderChannelOptions(loginChannelOpts, channels, selected, function (ch) {
						loginOtpChannel = ch;
					});
					loginOtpChannel = selected;
					return selected;
				});
			} else {
				channelPromise = Promise.resolve(looksLikeEmail(identifier) ? 'email' : 'sms');
			}

			channelPromise
				.then(function (channel) {
					if (loginChannelWrap && !loginChannelWrap.hidden && !loginChannelsReady) {
						loginChannelsReady = true;
						loginOtpChannel = channel;
						showAlert('کانال را انتخاب کنید و دوباره «ارسال کد» را بزنید.', 'success');
						return null;
					}
					return sendLoginOtpWithChannel(form, cap, identifier, loginOtpChannel || channel);
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
					loadCaptcha(form.querySelector('[data-captcha-wrap]'));
				})
				.finally(function () {
					setButtonLoading(sendLoginOtpBtn, false);
				});
		});
	}

	var loginOtpForm = document.getElementById('hpauth-form-login-otp');
	if (loginOtpForm) {
		loginOtpForm.addEventListener('submit', function (e) {
			e.preventDefault();
			if (!loginSessionId) {
				showAlert('ابتدا کد را درخواست کنید.', 'error');
				return;
			}
			var otp = readOtp(otpBlock);
			setFormLoading(loginOtpForm, true);
			api(
				'/login/verify-otp',
				'POST',
				Object.assign(
					{
						session_id: loginSessionId,
						otp_code: otp,
					},
					loginRedirectPayload()
				)
			)
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error((res.json && res.json.message) || 'کد نامعتبر است');
					}
					onAuthSuccess(res.json.data);
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
				})
				.finally(function () {
					setFormLoading(loginOtpForm, false);
				});
		});
	}

	var regForm = document.getElementById('hpauth-form-register');
	var regOtpBlock = app.querySelector('[data-reg-otp-block]');
	var regDetails = app.querySelector('[data-reg-details]');
	var regOtpInputs = app.querySelector('[data-reg-otp-inputs]');
	if (regOtpInputs) {
		setupOtpInputs(regOtpInputs);
	}

	api('/config', 'GET').then(function (res) {
		if (res.ok && res.json && res.json.data) {
			emailLoginEnabled = res.json.data.email_login_enabled !== false;
			registerRequireOtp = res.json.data.register_require_otp !== false;
			if (!registerRequireOtp && regDetails) {
				regDetails.hidden = false;
				if (regOtpBlock) {
					regOtpBlock.hidden = true;
				}
			}
		}
	});

	var sendRegOtpBtn = app.querySelector('[data-action="send-register-otp"]');
	if (sendRegOtpBtn && regForm) {
		sendRegOtpBtn.addEventListener('click', function () {
			var cap = getCaptchaFromWrap(
				regForm.querySelector('[data-captcha-prefix="register-otp"]') ||
					regForm.querySelector('[data-captcha-wrap]')
			);
			var mobile = regForm.querySelector('[name="mobile"]').value;
			setButtonLoading(sendRegOtpBtn, true);
			api('/register/send-otp', 'POST', Object.assign({}, cap, { mobile: mobile }))
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error(apiError(res) || 'ارسال ناموفق');
					}
					registerSessionId = (res.json.data && res.json.data.session_id) || '';
					if (regOtpBlock) {
						regOtpBlock.hidden = false;
					}
					showAlert('کد تأیید ارسال شد', 'success');
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
				})
				.finally(function () {
					setButtonLoading(sendRegOtpBtn, false);
				});
		});
	}

	var verifyRegOtpBtn = app.querySelector('[data-action="verify-register-otp"]');
	if (verifyRegOtpBtn && regForm) {
		verifyRegOtpBtn.addEventListener('click', function () {
			if (!registerSessionId) {
				showAlert('ابتدا کد را درخواست کنید.', 'error');
				return;
			}
			var otp = regOtpInputs ? readOtp(regOtpInputs) : '';
			var mobile = regForm.querySelector('[name="mobile"]').value;
			setButtonLoading(verifyRegOtpBtn, true);
			api('/register/verify-otp', 'POST', {
				session_id: registerSessionId,
				otp_code: otp,
				mobile: mobile,
			})
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error(apiError(res) || 'کد نامعتبر');
					}
					registerVerificationToken =
						(res.json.data && res.json.data.verification_token) || '';
					var tok = document.getElementById('hpauth-reg-verification-token');
					if (tok) {
						tok.value = registerVerificationToken;
					}
					if (regDetails) {
						regDetails.hidden = false;
						regDetails.querySelectorAll('[data-captcha-code]').forEach(function (el) {
							el.removeAttribute('required');
						});
					}
					showAlert('موبایل تأیید شد. فرم را تکمیل کنید.', 'success');
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
				})
				.finally(function () {
					setButtonLoading(verifyRegOtpBtn, false);
				});
		});
	}

	/* ثبت‌نام — ارسال فرم */
	if (regForm) {
		regForm.addEventListener('submit', function (e) {
			e.preventDefault();
			if (registerRequireOtp && !registerVerificationToken) {
				showAlert('ابتدا شماره موبایل را با پیامک تأیید کنید.', 'error');
				return;
			}
			var capWrap = regForm.querySelector('[data-captcha-prefix="register"]') ||
				regForm.querySelectorAll('[data-captcha-wrap]')[1] ||
				regForm.querySelector('[data-captcha-wrap]');
			var cap = getCaptchaFromWrap(capWrap);
			setFormLoading(regForm, true);
			api('/register', 'POST', {
				mobile: regForm.querySelector('[name="mobile"]').value,
				password: regForm.querySelector('[name="password"]').value,
				first_name: regForm.querySelector('[name="first_name"]').value,
				last_name: regForm.querySelector('[name="last_name"]').value,
				email: regForm.querySelector('[name="email"]').value,
				verification_token: registerVerificationToken,
				captcha_id: cap && cap.captcha_id,
				captcha_code: cap && cap.captcha_code,
			})
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error(apiError(res) || 'ثبت‌نام ناموفق');
					}
					onAuthSuccess();
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
					loadCaptcha(regForm.querySelector('[data-captcha-wrap]'));
				})
				.finally(function () {
					setFormLoading(regForm, false);
				});
		});
	}

	/* بازیابی رمز */
	var forgotForm = document.getElementById('hpauth-form-forgot');
	var forgotStep2 = forgotForm && forgotForm.querySelector('[data-forgot-step="2"]');
	var forgotChannelWrap = app.querySelector('[data-forgot-channel-wrap]');
	var forgotChannelOpts = app.querySelector('[data-forgot-channel-opts]');

	var sendForgotBtn = app.querySelector('[data-action="send-forgot-otp"]');
	if (sendForgotBtn && forgotForm) {
		sendForgotBtn.addEventListener('click', function () {
			var cap = getCaptchaFromWrap(
				forgotForm.querySelector('[data-captcha-prefix="forgot"]') ||
					forgotForm.querySelector('[data-captcha-wrap]')
			);
			forgotIdentifier = getIdentifierFromForm(forgotForm);
			if (!forgotIdentifier) {
				showAlert('موبایل یا ایمیل را وارد کنید.', 'error');
				return;
			}
			setButtonLoading(sendForgotBtn, true);

			var channel = looksLikeEmail(forgotIdentifier) ? 'email' : 'sms';
			var payload = Object.assign({}, cap, {
				identifier: forgotIdentifier,
				channel: forgotOtpChannel || channel,
			});

			var req = emailLoginEnabled
				? api('/login/available-channels', 'POST', Object.assign({}, cap, { identifier: forgotIdentifier }))
						.then(function (res) {
							if (res.ok && res.json && res.json.success && res.json.data) {
								var channels = res.json.data.channels || [];
								var def = res.json.data.default_channel || channel;
								if (channels.length > 1 && forgotChannelWrap && forgotChannelOpts) {
									forgotChannelWrap.hidden = false;
									forgotOtpChannel = forgotOtpChannel || def;
									renderChannelOptions(
										forgotChannelOpts,
										channels,
										forgotOtpChannel,
										function (ch) {
											forgotOtpChannel = ch;
										}
									);
									payload.channel = forgotOtpChannel;
								} else if (channels.length === 1) {
									payload.channel = channels[0];
								} else {
									payload.channel = def;
								}
							}
							return api('/password-reset/send-otp', 'POST', payload);
						})
				: api('/password-reset/send-otp', 'POST', payload);

			req
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error((res.json && res.json.message) || 'ارسال ناموفق');
					}
					forgotSessionId = (res.json.data && res.json.data.session_id) || '';
					if (forgotStep2) {
						forgotStep2.hidden = false;
					}
					showAlert(res.json.message || 'کد ارسال شد', 'success');
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
				})
				.finally(function () {
					setButtonLoading(sendForgotBtn, false);
				});
		});
	}

	if (forgotForm) {
		forgotForm.addEventListener('submit', function (e) {
			e.preventDefault();
			if (!forgotOtp) {
				return;
			}
			var otp = readOtp(forgotOtp);
			var capWrap =
				forgotForm.querySelector('[data-captcha-prefix="forgot-reset"]') ||
				forgotForm.querySelectorAll('[data-captcha-wrap]')[1];
			var cap = getCaptchaFromWrap(capWrap);
			var newPass = forgotForm.querySelector('[name="new_password"]').value;
			setFormLoading(forgotForm, true);

			api('/password-reset/verify-otp', 'POST', {
				identifier: forgotIdentifier,
				otp_code: otp,
				session_id: forgotSessionId,
			})
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error((res.json && res.json.message) || 'کد نامعتبر');
					}
					resetToken = (res.json.data && res.json.data.reset_token) || '';
					return api('/password-reset/reset', 'POST', {
						reset_token: resetToken,
						new_password: newPass,
						identifier: forgotIdentifier,
						captcha_id: cap && cap.captcha_id,
						captcha_code: cap && cap.captcha_code,
					});
				})
				.then(function (res) {
					if (!res.ok || !res.json.success) {
						throw new Error((res.json && res.json.message) || 'تغییر رمز ناموفق');
					}
					showAlert('رمز تغییر کرد. در حال ورود…', 'success');
					switchTab('login');
					setTimeout(function () {
						var m =
							document.getElementById('hpauth-login-identifier') ||
							document.querySelector('[data-identifier-input]');
						if (m) {
							m.value = forgotIdentifier;
						}
					}, 300);
				})
				.catch(function (err) {
					showAlert(err.message, 'error');
					if (capWrap) {
						loadCaptcha(capWrap);
					}
				})
				.finally(function () {
					setFormLoading(forgotForm, false);
				});
		});
	}

	switchTab(initialTab);
	initCaptchas();
	initPasswordToggles();
	initPasswordStrength();
})();
