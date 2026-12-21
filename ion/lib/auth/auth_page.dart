import 'dart:math' as math;
import 'dart:typed_data';

import 'package:ion/auth/arc_auth_api.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/settings/settings_page.dart';
import 'package:ion/theme/app_fonts.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/theme/theme_controller.dart';
import 'package:ion/widgets/ion_segmented.dart';
import 'package:material_ui/material_ui.dart';

enum AuthMode { password, otp, register, forgot, resetOtp, newPassword }

class AuthPage extends StatefulWidget {
  const AuthPage({
    required this.locales,
    required this.themes,
    required this.chat,
    required this.session,
    required this.api,
    super.key,
  });

  final LocaleController locales;
  final ThemeController themes;
  final ChatPreferences chat;
  final AuthSession session;
  final ArcAuthApi api;

  @override
  State<AuthPage> createState() => _AuthPageState();
}

class _AuthPageState extends State<AuthPage> {
  final _identifier = TextEditingController();
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  final _firstName = TextEditingController();
  final _lastName = TextEditingController();
  final _captcha = TextEditingController();
  final _otp = TextEditingController();
  final _newPassword = TextEditingController();

  AuthMode _mode = AuthMode.password;
  bool _busy = false;
  bool _obscure = true;
  bool _registrationEnabled = true;
  bool _smsEnabled = false;
  bool _emailEnabled = false;
  String? _error;
  String? _notice;
  String? _captchaId;
  Uint8List? _captchaImage;
  String? _otpSessionId;
  String? _resetToken;
  String _pendingIdentifier = '';

  @override
  void initState() {
    super.initState();
    _identifier.addListener(_onIdentifierChanged);
    _otp.addListener(_onOtpChanged);
    WidgetsBinding.instance.addPostFrameCallback((_) => _bootstrap());
  }

  void _onOtpChanged() {
    if (mounted) setState(() {});
  }

  void _onIdentifierChanged() {
    if (_mode == AuthMode.otp && _otpSessionId == null && mounted) {
      setState(() {});
    }
  }

  @override
  void dispose() {
    _identifier.removeListener(_onIdentifierChanged);
    _otp.removeListener(_onOtpChanged);
    _identifier.dispose();
    _password.dispose();
    _confirm.dispose();
    _firstName.dispose();
    _lastName.dispose();
    _captcha.dispose();
    _otp.dispose();
    _newPassword.dispose();
    super.dispose();
  }

  String get _languageCode => Localizations.localeOf(context).languageCode;

  Future<void> _bootstrap() async {
    await Future.wait([
      _reloadCaptcha(),
      _loadRegistration(),
      _loadChannels(),
    ]);
  }

  Future<void> _loadRegistration() async {
    try {
      final enabled = await widget.api.registrationEnabled(
        languageCode: _languageCode,
      );
      if (!mounted) return;
      setState(() {
        _registrationEnabled = enabled;
        if (!enabled && _mode == AuthMode.register) {
          _mode = AuthMode.password;
        }
      });
    } catch (_) {
      if (mounted) setState(() => _registrationEnabled = true);
    }
  }

  Future<void> _loadChannels() async {
    try {
      final channels = await widget.api.otpChannels(languageCode: _languageCode);
      if (!mounted) return;
      setState(() {
        _smsEnabled = channels.sms;
        _emailEnabled = channels.email;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _smsEnabled = false;
        _emailEnabled = false;
      });
    }
  }

  Future<void> _reloadCaptcha() async {
    try {
      final challenge = await widget.api.captcha(languageCode: _languageCode);
      if (!mounted) return;
      setState(() {
        _captchaId = challenge.id;
        _captchaImage = challenge.image;
        _captcha.clear();
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _captchaId = null;
        _captchaImage = null;
      });
    }
  }

  void _setMode(AuthMode mode) {
    setState(() {
      _mode = mode;
      _error = null;
      _notice = null;
      _password.clear();
      _confirm.clear();
      _otp.clear();
      _newPassword.clear();
    });
    if (mode == AuthMode.password ||
        mode == AuthMode.register ||
        mode == AuthMode.forgot ||
        mode == AuthMode.newPassword) {
      _reloadCaptcha();
    }
  }

  Future<void> _submit() async {
    if (_busy) return;
    final l10n = AppLocalizations.of(context);
    final validation = _validate(l10n);
    if (validation != null) {
      setState(() {
        _error = validation;
        _notice = null;
      });
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    var usedCaptcha = false;
    try {
      switch (_mode) {
        case AuthMode.password:
          usedCaptcha = true;
          final account = await widget.api.login(
            languageCode: _languageCode,
            identifier: _identifier.text.trim(),
            password: _password.text,
            captchaId: _captchaId!,
            captchaCode: asciiDigits(_captcha.text.trim()),
            deviceId: widget.session.deviceId,
          );
          await widget.session.signIn(
            apiKey: account.apiKey,
            displayName: account.displayName,
          );
        case AuthMode.otp:
          if (_otpSessionId == null) {
            usedCaptcha = true;
            final identifier = _identifier.text.trim();
            _pendingIdentifier = identifier;
            final sessionId = await widget.api.sendLoginOtp(
              languageCode: _languageCode,
              identifier: identifier,
              channel: _otpChannel(identifier)!,
              captchaId: _captchaId!,
              captchaCode: asciiDigits(_captcha.text.trim()),
            );
            if (mounted) {
              setState(() {
                _otpSessionId = sessionId;
                _otp.clear();
              });
            }
          } else {
            final account = await widget.api.verifyLoginOtp(
              languageCode: _languageCode,
              sessionId: _otpSessionId!,
              otpCode: asciiDigits(_otp.text.trim()),
              deviceId: widget.session.deviceId,
            );
            await widget.session.signIn(
              apiKey: account.apiKey,
              displayName: account.displayName,
            );
          }
        case AuthMode.register:
          usedCaptcha = true;
          final account = await widget.api.register(
            languageCode: _languageCode,
            firstName: _firstName.text.trim(),
            lastName: _lastName.text.trim(),
            identifier: _identifier.text.trim(),
            password: _password.text,
            captchaId: _captchaId!,
            captchaCode: asciiDigits(_captcha.text.trim()),
            deviceId: widget.session.deviceId,
          );
          await widget.session.signIn(
            apiKey: account.apiKey,
            displayName: account.displayName,
          );
        case AuthMode.forgot:
          usedCaptcha = true;
          final identifier = _identifier.text.trim();
          _pendingIdentifier = identifier;
          if (_isEmail(identifier)) {
            await widget.api.requestPasswordReset(
              languageCode: _languageCode,
              identifier: identifier,
              captchaId: _captchaId!,
              captchaCode: asciiDigits(_captcha.text.trim()),
            );
            if (mounted) {
              setState(() => _notice = l10n.resetMailSent);
              await _reloadCaptcha();
            }
          } else {
            await widget.api.sendPasswordResetOtp(
              languageCode: _languageCode,
              identifier: identifier,
              captchaId: _captchaId!,
              captchaCode: asciiDigits(_captcha.text.trim()),
            );
            if (mounted) setState(() => _mode = AuthMode.resetOtp);
          }
        case AuthMode.resetOtp:
          _resetToken = await widget.api.verifyPasswordResetOtp(
            languageCode: _languageCode,
            identifier: _pendingIdentifier,
            otpCode: asciiDigits(_otp.text.trim()),
          );
          if (mounted) {
            setState(() => _mode = AuthMode.newPassword);
            await _reloadCaptcha();
          }
        case AuthMode.newPassword:
          usedCaptcha = true;
          await widget.api.resetPassword(
            languageCode: _languageCode,
            token: _resetToken!,
            newPassword: _newPassword.text,
            captchaId: _captchaId!,
            captchaCode: asciiDigits(_captcha.text.trim()),
          );
          if (mounted) {
            _password.clear();
            _setMode(AuthMode.password);
            setState(() => _notice = l10n.passwordChanged);
          }
      }
    } on AuthApiException catch (error) {
      if (!mounted) return;
      setState(() => _error = _message(l10n, error));
      if (usedCaptcha) await _reloadCaptcha();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String? _validate(AppLocalizations l10n) {
    switch (_mode) {
      case AuthMode.password:
        if (_identifier.text.trim().isEmpty || _password.text.isEmpty) {
          return l10n.errorRequired;
        }
        if (_password.text.length < 8) return l10n.errorPasswordShort;
        return _captchaError(l10n);
      case AuthMode.otp:
        if (_otpSessionId == null) {
          if (_identifier.text.trim().isEmpty) return l10n.errorRequired;
          if (_otpChannel(_identifier.text.trim()) == null) {
            return l10n.otpUnavailable;
          }
          return _captchaError(l10n);
        }
        final code = asciiDigits(_otp.text.trim());
        if (!RegExp(r'^\d{6}$').hasMatch(code)) return l10n.errorCodeLength;
        return null;
      case AuthMode.register:
        if (_identifier.text.trim().isEmpty || _password.text.isEmpty) {
          return l10n.errorRequired;
        }
        if (_password.text.length < 8) return l10n.errorPasswordShort;
        if (_password.text != _confirm.text) return l10n.errorPasswordMismatch;
        return _captchaError(l10n);
      case AuthMode.forgot:
        if (_identifier.text.trim().isEmpty) return l10n.errorRequired;
        return _captchaError(l10n);
      case AuthMode.resetOtp:
        final code = asciiDigits(_otp.text.trim());
        if (!RegExp(r'^\d{6}$').hasMatch(code)) return l10n.errorCodeLength;
        return null;
      case AuthMode.newPassword:
        if (_newPassword.text.length < 8) return l10n.errorPasswordShort;
        if (_newPassword.text != _confirm.text) return l10n.errorPasswordMismatch;
        return _captchaError(l10n);
    }
  }

  String? _captchaError(AppLocalizations l10n) {
    if (_captchaId == null || asciiDigits(_captcha.text.trim()).length < 3) {
      return l10n.errorCaptcha;
    }
    return null;
  }

  String? _otpChannel(String identifier) {
    if (_isEmail(identifier)) {
      return _emailEnabled ? 'email' : null;
    }
    return _smsEnabled ? 'sms' : null;
  }

  bool _isEmail(String value) => value.contains('@');

  String _message(AppLocalizations l10n, AuthApiException error) {
    if (error.code.startsWith('RATE_LIMIT')) return l10n.errorRateLimit;
    return switch (error.code) {
      'NETWORK' => l10n.errorNetwork,
      'INVALID_CAPTCHA' => l10n.errorCaptcha,
      'INVALID_CREDENTIALS' => l10n.errorCredentials,
      'INVALID_IDENTIFIER' || 'INVALID_MOBILE' || 'IDENTIFIER_REQUIRED' =>
        l10n.errorIdentifier,
      'ACCOUNT_DISABLED' => l10n.errorDisabled,
      'REGISTRATION_DISABLED' || 'MAX_USERS_REACHED' => l10n.errorRegistrationClosed,
      'EMAIL_IN_USE' => l10n.errorEmailInUse,
      'MOBILE_IN_USE' => l10n.errorMobileInUse,
      'OTP_VERIFICATION_FAILED' => l10n.errorOtp,
      'INVALID_TOKEN' => l10n.errorToken,
      'SEND_FAILED' ||
      'CHANNEL_NOT_SUPPORTED' ||
      'SMS_SEND_FAILED' ||
      'OTP_SEND_FAILED' =>
        l10n.errorChannel,
      _ => error.message.trim().isNotEmpty && error.message != error.code
          ? error.message.trim()
          : l10n.errorGeneric,
    };
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final tone = _Tone.of(context);
    final enteringCode = _mode == AuthMode.resetOtp ||
        (_mode == AuthMode.otp && _otpSessionId != null);

    return Scaffold(
      backgroundColor: tone.paper,
      resizeToAvoidBottomInset: true,
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            final width = constraints.maxWidth;
            final gutter = width < 380 ? 16.0 : 28.0;
            final formMax = width >= 900
                ? 440.0
                : width >= 600
                ? 480.0
                : width - gutter * 2;
            final stackNames = formMax < 420;
            return Column(
              children: [
                Padding(
                  padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 0),
                  child: Align(
                    alignment: AlignmentDirectional.centerEnd,
                    child: IconButton(
                      key: const Key('open-settings'),
                      tooltip: l10n.settingsTitle,
                      onPressed: () {
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (context) => SettingsPage(
                              locales: widget.locales,
                              themes: widget.themes,
                              chat: widget.chat,
                              session: widget.session,
                              showAccount: false,
                            ),
                          ),
                        );
                      },
                      icon: Icon(Icons.settings_outlined, color: tone.ink),
                    ),
                  ),
                ),
                Expanded(
                  child: SingleChildScrollView(
                    padding: EdgeInsets.fromLTRB(gutter, 12, gutter, 24),
                    child: ConstrainedBox(
                      constraints: BoxConstraints(
                        minHeight: math.max(0, constraints.maxHeight - 88),
                      ),
                      child: Center(
                        child: ConstrainedBox(
                          constraints: BoxConstraints(maxWidth: formMax),
                          child: AutofillGroup(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Align(
                                child: Image(
                                  image: const AssetImage('assets/brand/ion.png'),
                                  width: 72,
                                  height: 72,
                                  fit: BoxFit.contain,
                                ),
                              ),
                              const SizedBox(height: 20),
                              Text(
                                l10n.appTitle,
                                textAlign: TextAlign.center,
                                style: ionText(
                                  size: 14,
                                  weight: FontWeight.w600,
                                  color: tone.muted,
                                ),
                              ),
                              const SizedBox(height: 8),
                              Text(
                                _title(l10n),
                                textAlign: TextAlign.center,
                                style: ionText(
                                  size: 32,
                                  weight: FontWeight.w600,
                                  height: 1.45,
                                  color: tone.ink,
                                ),
                              ),
                              const SizedBox(height: 28),
                              if (_mode == AuthMode.password ||
                                  (_mode == AuthMode.otp && _otpSessionId == null))
                                IonSegmented(
                                  segments: [
                                    IonSegment(
                                      label: l10n.usePassword,
                                      selected: _mode == AuthMode.password,
                                      onPressed: () => _setMode(AuthMode.password),
                                    ),
                                    IonSegment(
                                      label: l10n.useOtp,
                                      selected: _mode == AuthMode.otp,
                                      onPressed: () => _setMode(AuthMode.otp),
                                    ),
                                  ],
                                ),
                              if (_mode == AuthMode.password ||
                                  (_mode == AuthMode.otp && _otpSessionId == null))
                                const SizedBox(height: 18),
                              if (_mode == AuthMode.register) ...[
                                if (stackNames)
                                  _field(
                                    controller: _firstName,
                                    hint: l10n.firstNameLabel,
                                    textInputAction: TextInputAction.next,
                                  )
                                else
                                  Row(
                                    children: [
                                      Expanded(
                                        child: _field(
                                          controller: _firstName,
                                          hint: l10n.firstNameLabel,
                                          textInputAction: TextInputAction.next,
                                        ),
                                      ),
                                      const SizedBox(width: 12),
                                      Expanded(
                                        child: _field(
                                          controller: _lastName,
                                          hint: l10n.lastNameLabel,
                                          textInputAction: TextInputAction.next,
                                        ),
                                      ),
                                    ],
                                  ),
                                if (stackNames) ...[
                                  const SizedBox(height: 12),
                                  _field(
                                    controller: _lastName,
                                    hint: l10n.lastNameLabel,
                                    textInputAction: TextInputAction.next,
                                  ),
                                ],
                                const SizedBox(height: 12),
                              ],
                              if (!enteringCode && _mode != AuthMode.newPassword)
                                _field(
                                  key: const Key('auth-identifier'),
                                  controller: _identifier,
                                  hint: l10n.identifierLabel,
                                  keyboardType: TextInputType.emailAddress,
                                  textInputAction: TextInputAction.next,
                                  autofillHints: const [AutofillHints.username],
                                  ltr: true,
                                ),
                              if (_mode == AuthMode.password ||
                                  _mode == AuthMode.register) ...[
                                const SizedBox(height: 12),
                                _field(
                                  key: const Key('auth-password'),
                                  controller: _password,
                                  hint: l10n.passwordLabel,
                                  obscure: _obscure,
                                  textInputAction: _mode == AuthMode.register
                                      ? TextInputAction.next
                                      : TextInputAction.done,
                                  autofillHints: const [AutofillHints.password],
                                  ltr: true,
                                  onSubmitted: (_) => _submit(),
                                  suffix: IconButton(
                                    onPressed: () =>
                                        setState(() => _obscure = !_obscure),
                                    icon: Icon(
                                      _obscure
                                          ? Icons.visibility_outlined
                                          : Icons.visibility_off_outlined,
                                      size: 20,
                                      color: _Tone.of(context).muted,
                                    ),
                                  ),
                                ),
                              ],
                              if (_mode == AuthMode.newPassword) ...[
                                const SizedBox(height: 12),
                                _field(
                                  controller: _newPassword,
                                  hint: l10n.newPasswordLabel,
                                  obscure: _obscure,
                                  textInputAction: TextInputAction.next,
                                  ltr: true,
                                ),
                              ],
                              if (_mode == AuthMode.register ||
                                  _mode == AuthMode.newPassword) ...[
                                const SizedBox(height: 12),
                                _field(
                                  controller: _confirm,
                                  hint: l10n.confirmPasswordLabel,
                                  obscure: _obscure,
                                  textInputAction: TextInputAction.done,
                                  ltr: true,
                                  onSubmitted: (_) => _submit(),
                                ),
                              ],
                              if (enteringCode) ...[
                                _OtpCode(
                                  controller: _otp,
                                  onSubmitted: _submit,
                                ),
                              ],
                              if (_showsCaptcha) ...[
                                const SizedBox(height: 12),
                                _CaptchaRow(
                                  image: _captchaImage,
                                  refreshLabel: l10n.refreshCaptcha,
                                  onRefresh: _busy ? null : _reloadCaptcha,
                                ),
                                const SizedBox(height: 12),
                                _field(
                                  key: const Key('auth-captcha'),
                                  controller: _captcha,
                                  hint: l10n.captchaLabel,
                                  textInputAction: TextInputAction.done,
                                  ltr: true,
                                  onSubmitted: (_) => _submit(),
                                ),
                              ],
                              if (_error != null) ...[
                                const SizedBox(height: 16),
                                _Note(text: _error!, danger: true),
                              ],
                              if (_notice != null) ...[
                                const SizedBox(height: 16),
                                _Note(text: _notice!, danger: false),
                              ],
                              const SizedBox(height: 16),
                              _PrimaryButton(
                                label: _mode == AuthMode.register
                                    ? l10n.createAccount
                                    : l10n.continueLabel,
                                busy: _busy,
                                onPressed: _submit,
                              ),
                              const SizedBox(height: 8),
                              _footer(l10n),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }

  bool get _showsCaptcha {
    if (_mode == AuthMode.resetOtp) return false;
    if (_mode == AuthMode.otp && _otpSessionId != null) return false;
    return true;
  }

  String _title(AppLocalizations l10n) {
    return switch (_mode) {
      AuthMode.register => l10n.registerTitle,
      AuthMode.forgot || AuthMode.resetOtp => l10n.forgotTitle,
      AuthMode.newPassword => l10n.newPasswordTitle,
      AuthMode.otp when _otpSessionId != null => l10n.otpTitle,
      _ => l10n.welcomeTitle,
    };
  }

  Widget _footer(AppLocalizations l10n) {
    if (_mode == AuthMode.resetOtp ||
        _mode == AuthMode.newPassword ||
        (_mode == AuthMode.otp && _otpSessionId != null)) {
      return _TextLink(
        label: _mode == AuthMode.otp ? l10n.resendCode : l10n.backLabel,
        onPressed: () {
          if (_mode == AuthMode.otp) {
            setState(() => _otpSessionId = null);
            _reloadCaptcha();
            return;
          }
          _setMode(AuthMode.password);
        },
      );
    }
    if (_mode == AuthMode.forgot) {
      return _TextLink(
        label: l10n.backLabel,
        onPressed: () => _setMode(AuthMode.password),
      );
    }
    return Column(
      children: [
        if (_mode == AuthMode.password)
          _TextLink(
            label: l10n.forgotPassword,
            onPressed: () => _setMode(AuthMode.forgot),
          ),
        const SizedBox(height: 4),
        if (_mode == AuthMode.register || _registrationEnabled)
          Wrap(
            alignment: WrapAlignment.center,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(
                _mode == AuthMode.register
                    ? l10n.hasAccountPrompt
                    : l10n.noAccountPrompt,
                style: ionText(size: 14, color: _Tone.of(context).muted),
              ),
              _TextLink(
                label: _mode == AuthMode.register ? l10n.signIn : l10n.createAccount,
                onPressed: () => _setMode(
                  _mode == AuthMode.register ? AuthMode.password : AuthMode.register,
                ),
              ),
            ],
          ),
      ],
    );
  }

  Widget _field({
    Key? key,
    required TextEditingController controller,
    required String hint,
    bool obscure = false,
    bool ltr = false,
    TextInputType? keyboardType,
    TextInputAction? textInputAction,
    Iterable<String>? autofillHints,
    Widget? suffix,
    TextStyle? style,
    TextAlign textAlign = TextAlign.start,
    ValueChanged<String>? onSubmitted,
  }) {
    final tone = _Tone.of(context);
    final field = TextField(
      key: key,
      controller: controller,
      obscureText: obscure,
      keyboardType: keyboardType,
      textInputAction: textInputAction,
      autofillHints: autofillHints,
      onSubmitted: onSubmitted,
      style: (style ?? ionText(size: 16, height: 1.6, color: tone.ink)).copyWith(
        fontFamily: appFontFamily,
      ),
      textAlign: ltr ? TextAlign.left : textAlign,
      textDirection: ltr ? TextDirection.ltr : null,
      cursorColor: tone.ink,
      decoration: InputDecoration(
        hintText: ltr ? null : hint,
        hintStyle: ionText(size: 15, height: 1.6, color: tone.muted),
        filled: true,
        fillColor: tone.paper,
        contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 18),
        suffixIcon: suffix,
        border: _border(tone.line),
        enabledBorder: _border(tone.line),
        focusedBorder: _border(tone.ink, width: 1.4),
      ),
    );
    if (!ltr) return field;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsetsDirectional.only(start: 4, bottom: 8),
          child: Text(
            hint,
            style: ionText(size: 13, height: 1.6, color: tone.muted),
          ),
        ),
        Directionality(
          textDirection: TextDirection.ltr,
          child: field,
        ),
      ],
    );
  }

  OutlineInputBorder _border(Color color, {double width = 1}) {
    return OutlineInputBorder(
      borderRadius: BorderRadius.circular(16),
      borderSide: BorderSide(color: color, width: width),
    );
  }
}

class _CaptchaRow extends StatelessWidget {
  const _CaptchaRow({
    required this.image,
    required this.refreshLabel,
    required this.onRefresh,
  });

  final Uint8List? image;
  final String refreshLabel;
  final VoidCallback? onRefresh;

  @override
  Widget build(BuildContext context) {
    final tone = _Tone.of(context);
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        DecoratedBox(
          decoration: BoxDecoration(
            color: tone.soft,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: tone.line),
          ),
          child: SizedBox(
            width: 156,
            height: 64,
            child: image == null
                ? Center(
                    child: SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: tone.ink,
                      ),
                    ),
                  )
                : ClipRRect(
                    borderRadius: BorderRadius.circular(16),
                    child: Image.memory(image!, fit: BoxFit.cover),
                  ),
          ),
        ),
        const SizedBox(width: 8),
        TextButton(onPressed: onRefresh, child: Text(refreshLabel)),
      ],
    );
  }
}

class _PrimaryButton extends StatelessWidget {
  const _PrimaryButton({
    required this.label,
    required this.busy,
    required this.onPressed,
  });

  final String label;
  final bool busy;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final tone = _Tone.of(context);
    return FilledButton(
      key: const Key('auth-submit'),
      onPressed: onPressed,
      child: busy
          ? SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: tone.onButton,
              ),
            )
          : Text(label),
    );
  }
}

class _TextLink extends StatelessWidget {
  const _TextLink({required this.label, required this.onPressed});

  final String label;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return TextButton(
      onPressed: onPressed,
      child: Text(label),
    );
  }
}

class _Note extends StatelessWidget {
  const _Note({required this.text, required this.danger});

  final String text;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final tone = _Tone.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: danger ? tone.dangerBg : tone.soft,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
        child: Text(
          text,
          style: ionText(
            size: 14,
            height: 1.8,
            color: danger ? tone.danger : tone.ink,
          ),
        ),
      ),
    );
  }
}

class _OtpCode extends StatelessWidget {
  const _OtpCode({required this.controller, required this.onSubmitted});

  final TextEditingController controller;
  final VoidCallback onSubmitted;

  @override
  Widget build(BuildContext context) {
    final tone = _Tone.of(context);
    final digits = asciiDigits(controller.text).replaceAll(RegExp(r'\D'), '');
    return Directionality(
      textDirection: TextDirection.ltr,
      child: LayoutBuilder(
        builder: (context, constraints) {
          final gap = constraints.maxWidth < 360 ? 6.0 : 8.0;
          final box = ((constraints.maxWidth - gap * 5) / 6).clamp(42.0, 64.0);
          return Stack(
        alignment: Alignment.center,
        children: [
          Row(
            children: [
              for (var index = 0; index < 6; index++) ...[
                if (index > 0) SizedBox(width: gap),
                Expanded(
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(box < 52 ? 12 : 16),
                      border: Border.all(
                        color: index == digits.length ? tone.ink : tone.line,
                        width: index == digits.length ? 1.4 : 1,
                      ),
                    ),
                    child: SizedBox(
                      height: box,
                      child: Center(
                        child: Text(
                          index < digits.length ? digits[index] : '',
                          style: ionText(
                            size: box < 52 ? 18 : 22,
                            weight: FontWeight.w600,
                            height: 1.2,
                            color: tone.ink,
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ],
          ),
          Positioned.fill(
            child: Opacity(
              opacity: 0,
              child: TextField(
                key: const Key('auth-otp'),
                controller: controller,
                keyboardType: TextInputType.number,
                textInputAction: TextInputAction.done,
                textDirection: TextDirection.ltr,
                textAlign: TextAlign.left,
                autofocus: true,
                maxLength: 6,
                onSubmitted: (_) => onSubmitted(),
                decoration: const InputDecoration(
                  counterText: '',
                  border: InputBorder.none,
                  contentPadding: EdgeInsets.zero,
                ),
              ),
            ),
          ),
        ],
          );
        },
      ),
    );
  }
}

class _Tone {
  _Tone(this.scheme);

  final ColorScheme scheme;

  Color get paper => scheme.surface;
  Color get ink => scheme.onSurface;
  Color get muted => scheme.onSurfaceVariant;
  Color get line => scheme.outline;
  Color get soft => scheme.surfaceContainerHighest;
  Color get danger => scheme.error;
  Color get dangerBg => scheme.errorContainer;
  Color get onButton => scheme.onPrimary;

  static _Tone of(BuildContext context) => _Tone(Theme.of(context).colorScheme);
}
