import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:dio/dio.dart';
import 'package:flutter/gestures.dart';
import 'package:url_launcher/url_launcher_string.dart';

import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../core/api_client.dart';
import '../core/calendar_controller.dart';
import '../core/auth_store.dart';
import '../core/locale_controller.dart';
import '../core/mobile_launcher_prefs.dart';
import '../core/referral_store.dart';
import '../theme/theme_controller.dart';
import '../theme/tokens/extensions.dart';
import '../utils/number_normalizer.dart';
import '../utils/password_validator.dart';
import '../widgets/auth_footer.dart';
import '../../utils/snackbar_helper.dart';
import '../utils/responsive_helper.dart';
import '../services/otp_login_service.dart';
import '../services/password_reset_otp_service.dart';
import '../services/errors/api_error.dart';
import '../utils/error_extractor.dart';
import '../widgets/auth/otp_input_dialog.dart';

enum _LoginTabKind { login, register, forgot, otp }

class LoginPage extends StatefulWidget {
  final LocaleController localeController;
  final CalendarController calendarController;
  final ThemeController? themeController;
  final AuthStore authStore;
  const LoginPage({super.key, required this.localeController, required this.calendarController, this.themeController, required this.authStore});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> with SingleTickerProviderStateMixin {
  // Login
  final _formKey = GlobalKey<FormState>();
  final _identifierCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _loginCaptchaCtrl = TextEditingController();
  String? _loginCaptchaId;
  Uint8List? _loginCaptchaImage;
  Timer? _loginCaptchaTimer;
  bool _loadingLogin = false;

  // Register
  final _registerKey = GlobalKey<FormState>();
  final _firstNameCtrl = TextEditingController();
  final _lastNameCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _mobileCtrl = TextEditingController();
  final _registerPasswordCtrl = TextEditingController();
  final _registerCaptchaCtrl = TextEditingController();
  String? _registerCaptchaId;
  Uint8List? _registerCaptchaImage;
  bool _loadingRegister = false;
  Timer? _registerCaptchaTimer;
  // Terms acceptance
  bool _acceptedTerms = false;
  final TapGestureRecognizer _privacyTapRecognizer = TapGestureRecognizer();
  final TapGestureRecognizer _termsTapRecognizer = TapGestureRecognizer();

  // Forgot password
  final _forgotKey = GlobalKey<FormState>();
  final _forgotIdentifierCtrl = TextEditingController();
  final _forgotCaptchaCtrl = TextEditingController();
  String? _forgotCaptchaId;
  Uint8List? _forgotCaptchaImage;
  bool _loadingForgot = false;
  Timer? _forgotCaptchaTimer;

  /// دیپ‌لینک: /login?reset_token=...
  bool _resetDeepLinkScheduled = false;

  // OTP Login
  final _otpLoginKey = GlobalKey<FormState>();
  final _otpLoginIdentifierCtrl = TextEditingController();
  final _otpLoginCaptchaCtrl = TextEditingController();
  String? _otpLoginCaptchaId;
  Uint8List? _otpLoginCaptchaImage;
  Timer? _otpLoginCaptchaTimer;
  final FocusNode _otpLoginCaptchaFocus = FocusNode();
  String? _otpLoginSessionId;
  String? _selectedChannel;
  List<String> _availableChannels = [];
  bool _loadingOtpLogin = false;
  static const List<String> _otpAllChannels = ['sms', 'email', 'telegram', 'bale'];
  /// پیکربندی کانال روی سرور (true = سرویس فعال است)
  final Map<String, bool> _otpChannelOnServer = {};
  bool _loadingOtpChannelStatus = true;
  /// از پاسخ `/auth/captcha` — همه کپچاهای صفحه از یک تنظیم سرور تبعیت می‌کنند.
  String _captchaMode = 'numeric';

  late TabController _tabController;
  bool _registrationEnabled = true;

  List<TextInputFormatter> get _captchaInputFormatters => _captchaMode == 'alphanumeric'
      ? <TextInputFormatter>[FilteringTextInputFormatter.allow(RegExp(r'[a-zA-Z0-9]'))]
      : <TextInputFormatter>[const EnglishDigitsFormatter(), FilteringTextInputFormatter.digitsOnly];

  String _normalizeCaptchaCode(String raw) {
    final s = raw.trim();
    if (_captchaMode == 'alphanumeric') {
      return s.toUpperCase();
    }
    return toEnglishDigits(s);
  }

  @override
  void dispose() {
    _identifierCtrl.dispose();
    _passwordCtrl.dispose();
    _firstNameCtrl.dispose();
    _lastNameCtrl.dispose();
    _emailCtrl.dispose();
    _mobileCtrl.dispose();
    _registerPasswordCtrl.dispose();
    _registerCaptchaCtrl.dispose();
    _forgotIdentifierCtrl.dispose();
    _loginCaptchaCtrl.dispose();
    _forgotCaptchaCtrl.dispose();
    _loginCaptchaTimer?.cancel();
    _registerCaptchaTimer?.cancel();
    _forgotCaptchaTimer?.cancel();
    _otpLoginIdentifierCtrl.dispose();
    _otpLoginCaptchaCtrl.dispose();
    _otpLoginCaptchaTimer?.cancel();
    _otpLoginCaptchaFocus.dispose();
    _privacyTapRecognizer.dispose();
    _termsTapRecognizer.dispose();
    _tabController.removeListener(_onAuthTabChanged);
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _refreshCaptcha(String scope, {bool clearOtpChannels = true}) async {
    try {
      final api = ApiClient();
      final res = await api.post<Map<String, dynamic>>('/api/v1/auth/captcha');
      final body = res.data;
      if (body is! Map<String, dynamic>) return;
      final data = body['data'];
      if (data is! Map<String, dynamic>) return;
      final String? id = data['captcha_id']?.toString();
      final String? imgB64 = data['image_base64']?.toString();
      final int? ttl = (data['ttl_seconds'] as num?)?.toInt();
      if (id == null || imgB64 == null) return;
      Uint8List bytes;
      try {
        bytes = base64Decode(imgB64);
      } catch (_) {
        return;
      }
      if (!mounted) return;
      final m = data['captcha_mode']?.toString();
      setState(() {
        if (m == 'alphanumeric' || m == 'numeric') {
          _captchaMode = m!;
        }
        if (scope == 'login') _loginCaptchaId = id;
        if (scope == 'register') _registerCaptchaId = id;
        if (scope == 'forgot') _forgotCaptchaId = id;
        if (scope == 'otpLogin') {
          _otpLoginCaptchaId = id;
          _otpLoginCaptchaCtrl.clear();
          if (clearOtpChannels) {
            _availableChannels = [];
            _selectedChannel = null;
          }
        }
        if (scope == 'login') _loginCaptchaImage = bytes;
        if (scope == 'register') _registerCaptchaImage = bytes;
        if (scope == 'forgot') _forgotCaptchaImage = bytes;
        if (scope == 'otpLogin') _otpLoginCaptchaImage = bytes;
      });
      if (ttl != null && ttl > 0) {
        final delay = Duration(seconds: ttl);
        if (scope == 'login') {
          _loginCaptchaTimer?.cancel();
          _loginCaptchaTimer = Timer(delay, () => _refreshCaptcha('login'));
        } else if (scope == 'register') {
          _registerCaptchaTimer?.cancel();
          _registerCaptchaTimer = Timer(delay, () => _refreshCaptcha('register'));
        } else         if (scope == 'forgot') {
          _forgotCaptchaTimer?.cancel();
          _forgotCaptchaTimer = Timer(delay, () => _refreshCaptcha('forgot'));
        } else if (scope == 'otpLogin') {
          _otpLoginCaptchaTimer?.cancel();
          _otpLoginCaptchaTimer = Timer(delay, () => _refreshCaptcha('otpLogin', clearOtpChannels: true));
        }
      }
    } catch (_) {
      // سکوت: خطای شبکه/شکل پاسخ نباید باعث کرش شود
    }
  }

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this);
    _tabController.addListener(_onAuthTabChanged);
    // پیش‌بارگذاری کپچا برای هر چهار تب
    _refreshCaptcha('login');
    _refreshCaptcha('register');
    _refreshCaptcha('forgot');
    _refreshCaptcha('otpLogin');
    unawaited(_loadOtpChannelStatus());
    // ذخیره کد معرف از URL (اگر وجود داشت)
    unawaited(ReferralStore.captureFromCurrentUrl());
    unawaited(_loadPublicAuthSettings());
  }

  void _onAuthTabChanged() {
    if (_tabController.indexIsChanging) return;
    setState(() {});
  }

  _LoginTabKind _tabKindAt(int index) {
    if (_registrationEnabled) {
      switch (index) {
        case 0:
          return _LoginTabKind.login;
        case 1:
          return _LoginTabKind.register;
        case 2:
          return _LoginTabKind.forgot;
        default:
          return _LoginTabKind.otp;
      }
    }
    switch (index) {
      case 0:
        return _LoginTabKind.login;
      case 1:
        return _LoginTabKind.forgot;
      default:
        return _LoginTabKind.otp;
    }
  }

  int _tabIndexForKind(_LoginTabKind kind) {
    if (_registrationEnabled) {
      switch (kind) {
        case _LoginTabKind.login:
          return 0;
        case _LoginTabKind.register:
          return 1;
        case _LoginTabKind.forgot:
          return 2;
        case _LoginTabKind.otp:
          return 3;
      }
    }
    switch (kind) {
      case _LoginTabKind.login:
        return 0;
      case _LoginTabKind.forgot:
        return 1;
      case _LoginTabKind.otp:
        return 2;
      case _LoginTabKind.register:
        return 0;
    }
  }

  void _switchAuthMode(_LoginTabKind kind) {
    final target = _tabIndexForKind(kind);
    if (_tabController.index == target) return;
    _tabController.animateTo(target);
    setState(() {});
  }

  void _applyRegistrationEnabledFromServer(bool enabled) {
    if (_registrationEnabled == enabled) return;
    final oldLen = _tabController.length;
    final oldIndex = _tabController.index;
    _registrationEnabled = enabled;
    final newLen = enabled ? 4 : 3;
    if (oldLen == newLen) {
      setState(() {});
      return;
    }
    _tabController.removeListener(_onAuthTabChanged);
    _tabController.dispose();
    var newIndex = oldIndex;
    if (oldLen == 4 && newLen == 3) {
      if (oldIndex <= 0) {
        newIndex = 0;
      } else if (oldIndex == 1) {
        newIndex = 0;
      } else {
        newIndex = oldIndex - 1;
      }
    } else if (oldLen == 3 && newLen == 4) {
      if (oldIndex <= 0) {
        newIndex = 0;
      } else {
        newIndex = oldIndex + 1;
      }
    }
    newIndex = newIndex.clamp(0, newLen - 1);
    _tabController = TabController(length: newLen, vsync: this, initialIndex: newIndex);
    _tabController.addListener(_onAuthTabChanged);
    setState(() {});
  }

  Future<void> _loadPublicAuthSettings() async {
    try {
      final api = ApiClient();
      final res = await api.get<Map<String, dynamic>>('/api/v1/auth/public-config');
      final body = res.data;
      var enabled = true;
      if (body is Map<String, dynamic>) {
        final data = body['data'];
        if (data is Map<String, dynamic> && data['enable_registration'] is bool) {
          enabled = data['enable_registration'] as bool;
        }
      }
      if (!mounted) return;
      _applyRegistrationEnabledFromServer(enabled);
    } catch (_) {
      // در خطای شبکه همان پیش‌فرض (ثبت‌نام فعال) حفظ می‌شود
    }
  }

  Future<void> _loadOtpChannelStatus() async {
    setState(() {
      _loadingOtpChannelStatus = true;
    });
    try {
      final data = await OtpLoginService(ApiClient()).getOtpChannelStatus();
      if (!mounted) return;
      setState(() {
        for (final c in _otpAllChannels) {
          _otpChannelOnServer[c] = data[c] == true;
        }
        _ensureOtpChannelSelection();
        _loadingOtpChannelStatus = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        for (final c in _otpAllChannels) {
          _otpChannelOnServer[c] = true;
        }
        _ensureOtpChannelSelection();
        _loadingOtpChannelStatus = false;
      });
    }
  }

  void _ensureOtpChannelSelection() {
    String? firstOk;
    for (final c in _otpAllChannels) {
      if (_otpChannelOnServer[c] == true) {
        firstOk = c;
        break;
      }
    }
    if (firstOk != null &&
        (_selectedChannel == null || _otpChannelOnServer[_selectedChannel!] != true)) {
      _selectedChannel = firstOk;
    } else if (_selectedChannel == null) {
      _selectedChannel = _otpAllChannels.first;
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_resetDeepLinkScheduled) return;
    String? t;
    try {
      t = GoRouterState.of(context).uri.queryParameters['reset_token'] ??
          GoRouterState.of(context).uri.queryParameters['token'];
    } catch (_) {
      t = null;
    }
    if (t == null || t.isEmpty) return;
    _resetDeepLinkScheduled = true;
    final tok = t;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      unawaited(_showResetPasswordDialog(context, tok));
    });
  }

  String _extractErrorMessage(Object e, AppLocalizations t) {
    try {
      if (e is DioException) {
        final data = e.response?.data;
        if (data is Map) {
          final err = data['error'] is Map ? data['error'] as Map : null;
          List<dynamic>? details;
          if (err != null && err['details'] is List) {
            details = err['details'] as List;
          } else if (data['detail'] is List) {
            details = data['detail'] as List;
          }
          if (details != null && details.isNotEmpty) {
            final parts = <String>[];
            for (final item in details) {
              if (item is Map) {
                final fieldRaw = (item['field'] ?? (item['loc'] is List ? (item['loc'] as List).isNotEmpty ? (item['loc'] as List).last?.toString() : null : null))?.toString();
                final String? message = (item['message'] ?? item['msg'])?.toString();
                String label = '';
                switch (fieldRaw) {
                  case 'password':
                    label = t.password;
                    break;
                  case 'email':
                    label = t.email;
                    break;
                  case 'mobile':
                    label = t.mobile;
                    break;
                  case 'first_name':
                    label = t.firstName;
                    break;
                  case 'last_name':
                    label = t.lastName;
                    break;
                  case 'captcha':
                  case 'captcha_code':
                    label = t.captcha;
                    break;
                  case 'identifier':
                    label = t.identifier;
                    break;
                  default:
                    label = fieldRaw ?? '';
                }
                if (message != null && message.isNotEmpty) {
                  parts.add(label.isNotEmpty ? '$label: $message' : message);
                }
              }
            }
            if (parts.isNotEmpty) {
              return parts.join('\n');
            }
          }
          if (err != null && err['message'] is String) {
            return err['message'] as String;
          }
        }
      }
    } catch (_) {}
    return ErrorExtractor.extractErrorMessage(e, t);
  }

  int? _registerFieldToStep(String? field) {
    switch (field) {
      case 'email':
      case 'mobile':
        return 0;
      case 'first_name':
      case 'last_name':
      case 'password':
        return 1;
      case 'captcha':
      case 'captcha_code':
        return 2;
      default:
        return null;
    }
  }

  int? _inferRegisterErrorStep(Object e) {
    try {
      if (e is DioException) {
        final data = e.response?.data;
        if (data is Map) {
          final err = data['error'] is Map ? data['error'] as Map : null;
          final code = (err?['code'] ?? data['error_code'])?.toString();
          switch (code) {
            case 'EMAIL_IN_USE':
            case 'MOBILE_IN_USE':
            case 'INVALID_MOBILE':
            case 'IDENTIFIER_REQUIRED':
              return 0;
            case 'INVALID_CAPTCHA':
              return 2;
          }

          List<dynamic>? details;
          if (err != null && err['details'] is List) {
            details = err['details'] as List;
          } else if (data['detail'] is List) {
            details = data['detail'] as List;
          }
          if (details != null) {
            for (final item in details) {
              if (item is Map) {
                final fieldRaw = (item['field'] ??
                        (item['loc'] is List
                            ? (item['loc'] as List).isNotEmpty
                                ? (item['loc'] as List).last?.toString()
                                : null
                            : null))
                    ?.toString();
                final step = _registerFieldToStep(fieldRaw);
                if (step != null) return step;
              }
            }
          }

          final message = (err?['message'] ?? data['message'])?.toString().toLowerCase() ?? '';
          if (message.contains('email') ||
              message.contains('mobile') ||
              message.contains(appL10n().email) ||
              message.contains(appL10n().mobile) ||
              message.contains(appL10n().woocommerceColumnOrderNumber)) {
            return 0;
          }
          if (message.contains('captcha') || message.contains(appL10n().loginPgCaptcha) || message.contains(appL10n().loginPgSecurity)) {
            return 2;
          }
        }
      }
    } catch (_) {}
    return null;
  }

  void _showSnack(String message) {
    if (!mounted) return;
    SnackBarHelper.show(context, message: message);
  }

  Future<void> _sendOtpLogin({bool changeChannel = false}) async {
    final form = _otpLoginKey.currentState;
    if (form == null || !form.validate()) return;
    
    if (_selectedChannel == null || _selectedChannel!.isEmpty) {
      SnackBarHelper.showError(context, message: appL10n().otpSelectChannelError);
      return;
    }

    if (_otpChannelOnServer[_selectedChannel!] != true) {
      SnackBarHelper.showError(
        context,
        message: appL10n().loginPgThisCodeDeliveryMethodIsNot,
      );
      return;
    }

    if ((_otpLoginCaptchaCtrl.text.trim().isEmpty) || (_otpLoginCaptchaId == null)) {
      SnackBarHelper.showError(context, message: appL10n().captchaRequired);
      return;
    }

    setState(() {
      _loadingOtpLogin = true;
    });

    try {
      final service = OtpLoginService(ApiClient());
      final identifier = toEnglishDigits(_otpLoginIdentifierCtrl.text.trim());
      final result = await service.sendLoginOtp(
        identifier: identifier,
        channel: _selectedChannel!,
        captchaId: _otpLoginCaptchaId!,
        captchaCode: _normalizeCaptchaCode(_otpLoginCaptchaCtrl.text),
        sessionId: changeChannel ? _otpLoginSessionId : null,
      );
      
      if (!mounted) return;
      
      final sessionId = result['session_id']?.toString();
      final availableChannels = (result['available_channels'] as List<dynamic>?)
          ?.map((e) => e.toString())
          .toList() ?? [];
      
      if (sessionId != null && sessionId.isNotEmpty) {
        setState(() {
          _otpLoginSessionId = sessionId;
          _availableChannels = availableChannels;
        });
        
        final t = appL10n();
        final channelNames = {
          'sms': t.otpChannelSms,
          'email': t.otpChannelEmail,
          'telegram': t.otpChannelTelegram,
          'bale': appL10n().yes,
        };
        final channelName = channelNames[_selectedChannel] ?? _selectedChannel ?? '';
        SnackBarHelper.show(context, message: t.otpCodeSentMessage(channelName));
        
        // نمایش Dialog برای وارد کردن OTP
        final verified = await showGlassDialog<bool>(
          context: context,
          builder: (ctx) => OtpInputDialog(
            title: appL10n().otpLoginTitle,
            message: appL10n().loginPgEnterThe6DigitCodeThat,
            onVerify: (otp) async {
              try {
                final verifyResult = await service.verifyLoginOtp(
                  sessionId: sessionId,
                  otpCode: otp,
                  deviceId: widget.authStore.deviceId,
                );
                
                final apiKey = verifyResult['api_key']?.toString();
                final user = verifyResult['user'] as Map<String, dynamic>?;
                
                if (apiKey != null && apiKey.isNotEmpty) {
                  await widget.authStore.saveApiKey(apiKey);
                  
                  // ذخیره اطلاعات کاربر
                  final appPermissions = user?['app_permissions'] as Map<String, dynamic>?;
                  final isSuperAdmin = appPermissions?['superadmin'] == true;
                  final userId = user?['id'] as int?;
                  final referralCode = user?['referral_code']?.toString();
                  
                  String? userName;
                  if (user != null) {
                    final firstName = user['first_name']?.toString()?.trim();
                    final lastName = user['last_name']?.toString()?.trim();
                    if (firstName != null || lastName != null) {
                      userName = [firstName, lastName].where((e) => e != null && e.isNotEmpty).join(' ');
                    }
                  }
                  
                  if (appPermissions != null) {
                    await widget.authStore.saveAppPermissions(
                      appPermissions,
                      isSuperAdmin,
                      userId: userId,
                      userName: userName,
                    );
                  }
                  
                  if (referralCode != null) {
                    unawaited(ReferralStore.saveUserReferralCode(referralCode));
                  }
                  
                  if (!mounted) return true;
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).homeWelcome);

                  final home = await MobileLauncherPrefs.postAuthHomeLocation(widget.authStore.currentUserId);
                  if (!mounted) return true;
                  context.go(home);
                  return true;
                }
                return false;
              } catch (e) {
                // استخراج پیام خطای مناسب از ApiErrorDetails
                String errorMessage = appL10n().loginPgSignInError;
                if (e is DioException && e.error is ApiErrorDetails) {
                  final apiError = e.error as ApiErrorDetails;
                  errorMessage = apiError.message ?? errorMessage;
                } else if (e is ApiErrorDetails) {
                  errorMessage = e.message ?? errorMessage;
                } else {
                  errorMessage =
                      appL10n().loginPgSignInErrorP0('${ErrorExtractor.extractErrorMessage(e, appL10n())}');
                }
                
                SnackBarHelper.showError(context, message: errorMessage);
                return false;
              }
            },
            onResend: () async {
              try {
                // استفاده از همان کپتچای قبلی یا refresh در صورت نیاز
                final t = appL10n();
                if (_otpLoginCaptchaId == null) {
                  await _refreshCaptcha('otpLogin');
                  if (_otpLoginCaptchaId == null) {
                    SnackBarHelper.showError(context, message: t.otpCaptchaError);
                    return;
                  }
                }
                
                final captchaCode = _otpLoginCaptchaCtrl.text.trim();
                if (captchaCode.isEmpty) {
                  SnackBarHelper.showError(context, message: t.otpEnterCaptchaError);
                  return;
                }
                
                final identifier = toEnglishDigits(_otpLoginIdentifierCtrl.text.trim());
                final resendResult = await service.sendLoginOtp(
                  identifier: identifier,
                  channel: _selectedChannel!,
                  captchaId: _otpLoginCaptchaId!,
                  captchaCode: _normalizeCaptchaCode(captchaCode),
                  sessionId: sessionId,
                );
                final newSessionId = resendResult['session_id']?.toString();
                if (newSessionId != null) {
                  setState(() {
                    _otpLoginSessionId = newSessionId;
                  });
                  SnackBarHelper.show(context, message: appL10n().otpCodeResentMessage);
                }
              } catch (e) {
                // استخراج پیام خطای مناسب از ApiErrorDetails
                String errorMessage = appL10n().loginPgErrorResendingTheCode;
                if (e is DioException && e.error is ApiErrorDetails) {
                  final apiError = e.error as ApiErrorDetails;
                  errorMessage = apiError.message ?? errorMessage;
                } else if (e is ApiErrorDetails) {
                  errorMessage = e.message ?? errorMessage;
                } else {
                  errorMessage =
                      appL10n().loginPgErrorResendingTheCodeP0('${ErrorExtractor.extractErrorMessage(e, appL10n())}');
                }
                
                SnackBarHelper.showError(context, message: errorMessage);
              }
            },
          ),
        );
        
        if (verified == true && mounted) {
          // ورود موفق - صفحه بسته می‌شود
          Navigator.of(context).pop();
        }
      } else {
        SnackBarHelper.showError(context, message: appL10n().otpSendError);
      }
    } catch (e) {
      if (!mounted) return;
      
      // استخراج پیام خطای مناسب از ApiErrorDetails
      final t = appL10n();
      String errorMessage = t.otpSendError;
      if (e is DioException && e.error is ApiErrorDetails) {
        final apiError = e.error as ApiErrorDetails;
        errorMessage = apiError.message ?? errorMessage;
      } else if (e is ApiErrorDetails) {
        errorMessage = e.message ?? errorMessage;
      } else {
        errorMessage =
            appL10n().loginPgErrorSendingTheCodeP0('${ErrorExtractor.extractErrorMessage(e, t)}');
      }
      
      SnackBarHelper.showError(context, message: errorMessage);
      // در صورت خطا، کپتچا را refresh می‌کنیم
      if (mounted) {
        setState(() {
          _otpLoginCaptchaCtrl.clear();
        });
        _refreshCaptcha('otpLogin');
      }
    } finally {
      if (mounted) {
        setState(() {
          _loadingOtpLogin = false;
        });
      }
    }
  }

  Future<void> _onSubmit() async {
    final form = _formKey.currentState;
    final t = appL10n();
    if (form == null || !form.validate()) return;
    if ((_loginCaptchaCtrl.text.trim().isEmpty) || (_loginCaptchaId == null)) {
      SnackBarHelper.show(context, message: t.captchaRequired);
      return;
    }

    setState(() {
      _loadingLogin = true;
    });

    try {
      final api = ApiClient();
      final res = await api.post<Map<String, dynamic>>(
        '/api/v1/auth/login',
        data: {
          'identifier': _identifierCtrl.text.trim(),
          'password': _passwordCtrl.text,
          'captcha_id': _loginCaptchaId,
          'captcha_code': _normalizeCaptchaCode(_loginCaptchaCtrl.text),
          'device_id': widget.authStore.deviceId,
          'referrer_code': await ReferralStore.getReferrerCode(),
        },
      );
      Map<String, dynamic>? data;
      final body = res.data;
      if (body is Map<String, dynamic>) {
        final inner = body['data'];
        if (inner is Map<String, dynamic>) data = inner;
      }
      final apiKey = data != null ? data['api_key']?.toString() : null;
      if (apiKey != null && apiKey.isNotEmpty) {
        await widget.authStore.saveApiKey(apiKey);
      }
      
      // ذخیره کد بازاریابی کاربر برای صفحه Marketing
      final user = data?['user'] as Map<String, dynamic>?;
      final String? myRef = user != null ? user['referral_code']?.toString() : null;
      unawaited(ReferralStore.saveUserReferralCode(myRef));
      
      // ذخیره دسترسی‌های اپلیکیشن و اطلاعات کاربر برای نمایش در منو
      final appPermissions = user?['app_permissions'] as Map<String, dynamic>?;
      final isSuperAdmin = appPermissions?['superadmin'] == true;
      final userId = user?['id'] as int?;
      String? userName;
      String? userMobile;
      if (user != null) {
        final fullName = user['full_name']?.toString().trim();
        final firstName = user['first_name']?.toString().trim();
        final lastName = user['last_name']?.toString().trim();
        if (fullName != null && fullName.isNotEmpty) {
          userName = fullName;
        } else {
          final buffer = <String>[];
          if (firstName != null && firstName.isNotEmpty) buffer.add(firstName);
          if (lastName != null && lastName.isNotEmpty) buffer.add(lastName);
          if (buffer.isNotEmpty) {
            userName = buffer.join(' ');
          } else {
            final email = user['email']?.toString().trim();
            if (email != null && email.isNotEmpty) {
              userName = email;
            }
          }
        }
        final mobile = user['mobile']?.toString().trim();
        if (mobile != null && mobile.isNotEmpty) {
          userMobile = mobile;
        }
      }
      if (appPermissions != null) {
        await widget.authStore.saveAppPermissions(
          appPermissions,
          isSuperAdmin,
          userId: userId,
          userName: userName,
          userMobile: userMobile,
        );
      }

      if (!mounted) return;
      _showSnack(t.homeWelcome);
      // بعد از login موفق، به صفحه قبلی یا dashboard برود
      try {
        final currentPath = GoRouterState.of(context).uri.path;
        if (currentPath.startsWith('/user/profile/') || currentPath.startsWith('/acc/') || currentPath.startsWith('/business/')) {
          // اگر در صفحه محافظت شده بود، همان صفحه را refresh کند
          context.go(currentPath);
        } else {
          final home = await MobileLauncherPrefs.postAuthHomeLocation(widget.authStore.currentUserId);
          if (!mounted) return;
          context.go(home);
        }
      } catch (e) {
        // اگر GoRouterState در دسترس نیست، به dashboard برود
        final home = await MobileLauncherPrefs.postAuthHomeLocation(widget.authStore.currentUserId);
        if (!mounted) return;
        context.go(home);
      }
    } catch (e) {
      final msg = _extractErrorMessage(e, appL10n());
      _showSnack(msg);
      setState(() {
        _loginCaptchaCtrl.clear();
      });
      // فقط اسنک‌بار نمایش داده می‌شود؛ وضعیت داخلی خطا ذخیره نمی‌شود
    } finally {
      if (mounted) {
        setState(() {
          _loadingLogin = false;
        });
      }
      _refreshCaptcha('login');
    }
  }

  Future<void> _onRegister() async {
    final t = appL10n();
    // اعتبارسنجی دستی و نمایش فقط Snackbar
    if (_firstNameCtrl.text.trim().isEmpty) {
      _showSnack('${t.firstName} ${t.requiredField}');
      return;
    }
    if (_lastNameCtrl.text.trim().isEmpty) {
      _showSnack('${t.lastName} ${t.requiredField}');
      return;
    }
    if (_emailCtrl.text.trim().isEmpty && _mobileCtrl.text.trim().isEmpty) {
      final msg = '${t.email} / ${t.mobile} ${t.requiredField}';
      _showSnack(msg);
      return;
    }
    if (_registerPasswordCtrl.text.isEmpty) {
      _showSnack('${t.password} ${t.requiredField}');
      return;
    }
    if (_registerCaptchaId == null || _registerCaptchaCtrl.text.trim().isEmpty) {
      _showSnack(t.captchaRequired);
      return;
    }
    if (!_acceptedTerms) {
      _showSnack(t.acceptTermsRequired);
      return;
    }

    setState(() => _loadingRegister = true);
    try {
      final api = ApiClient();
      final res = await api.post<Map<String, dynamic>>(
        '/api/v1/auth/register',
        data: {
          'first_name': _firstNameCtrl.text.trim(),
          'last_name': _lastNameCtrl.text.trim(),
          'email': _emailCtrl.text.trim().isEmpty ? null : _emailCtrl.text.trim(),
          'mobile': _mobileCtrl.text.trim().isEmpty ? null : _mobileCtrl.text.trim(),
          'password': _registerPasswordCtrl.text,
          'captcha_id': _registerCaptchaId,
          'captcha_code': _normalizeCaptchaCode(_registerCaptchaCtrl.text),
          'device_id': widget.authStore.deviceId,
          'referrer_code': await ReferralStore.getReferrerCode(),
        },
      );

      if (!mounted) return;
      Map<String, dynamic>? data;
      final body = res.data;
      if (body is Map<String, dynamic>) {
        final inner = body['data'];
        if (inner is Map<String, dynamic>) data = inner;
      }
      final apiKey = data != null ? data['api_key']?.toString() : null;
      if (apiKey != null && apiKey.isNotEmpty) {
        await widget.authStore.saveApiKey(apiKey);
      }
      
      // ذخیره کد بازاریابی کاربر
      final user = data?['user'] as Map<String, dynamic>?;
      final String? myRef = user != null ? user['referral_code'] as String? : null;
      unawaited(ReferralStore.saveUserReferralCode(myRef));
      
      // ذخیره دسترسی‌های اپلیکیشن و اطلاعات کاربر برای نمایش در منو
      final appPermissions = user?['app_permissions'] as Map<String, dynamic>?;
      final isSuperAdmin = appPermissions?['superadmin'] == true;
      final userId = user?['id'] as int?;
      String? userName;
      String? userMobile;
      if (user != null) {
        final fullName = user['full_name']?.toString().trim();
        final firstName = user['first_name']?.toString().trim();
        final lastName = user['last_name']?.toString().trim();
        if (fullName != null && fullName.isNotEmpty) {
          userName = fullName;
        } else {
          final buffer = <String>[];
          if (firstName != null && firstName.isNotEmpty) buffer.add(firstName);
          if (lastName != null && lastName.isNotEmpty) buffer.add(lastName);
          if (buffer.isNotEmpty) {
            userName = buffer.join(' ');
          } else {
            final email = user['email']?.toString().trim();
            if (email != null && email.isNotEmpty) {
              userName = email;
            }
          }
        }
        final mobile = user['mobile']?.toString().trim();
        if (mobile != null && mobile.isNotEmpty) {
          userMobile = mobile;
        }
      }
      if (appPermissions != null) {
        await widget.authStore.saveAppPermissions(
          appPermissions,
          isSuperAdmin,
          userId: userId,
          userName: userName,
          userMobile: userMobile,
        );
      }
      _showSnack(t.registerSuccess);
      // پاکسازی کد معرف پس از ثبت‌نام موفق
      unawaited(ReferralStore.clearReferrer());
      if (mounted) {
        final home = await MobileLauncherPrefs.postAuthHomeLocation(widget.authStore.currentUserId);
        if (!mounted) return;
        context.go(home);
      }
    } catch (e) {
      if (!mounted) return;
      final msg = _extractErrorMessage(e, appL10n());
      _showSnack(msg.isEmpty ? t.registerFailed : msg);
      setState(() {
        _registerCaptchaCtrl.clear();
      });
    } finally {
      if (mounted) setState(() => _loadingRegister = false);
      _refreshCaptcha('register');
    }
  }

  Future<void> _onForgot() async {
    final t = appL10n();
    // اعتبارسنجی دستی و نمایش فقط Snackbar
    if (_forgotIdentifierCtrl.text.trim().isEmpty) {
      _showSnack('${t.identifier} ${t.requiredField}');
      return;
    }
    if (_forgotCaptchaId == null || _forgotCaptchaCtrl.text.trim().isEmpty) {
      _showSnack(t.captchaRequired);
      return;
    }

    setState(() => _loadingForgot = true);
    try {
      final identifier = _forgotIdentifierCtrl.text.trim();
      // بررسی اینکه آیا شماره موبایل است یا ایمیل
      // استفاده از منطق مشابه بک‌اند برای تشخیص
      final cleaned = toEnglishDigits(identifier.trim().replaceAll(RegExp(r'[\s\-\(\)]'), ''));
      bool isMobile = false;
      
      // بررسی فرمت‌های مختلف موبایل ایرانی
      if (cleaned.contains('@')) {
        // اگر @ دارد، قطعاً ایمیل است
        isMobile = false;
      } else {
        // تبدیل به فرمت استاندارد برای بررسی
        String normalized = cleaned;
        if (normalized.startsWith('+989')) {
          normalized = '0${normalized.substring(4)}'; // +989 -> 0
        } else if (normalized.startsWith('00989')) {
          normalized = '0${normalized.substring(5)}'; // 00989 -> 0
        } else if (normalized.startsWith('989') && normalized.length >= 12) {
          normalized = '0${normalized.substring(3)}'; // 989 -> 0
        } else if (normalized.startsWith('9') && normalized.length == 10) {
          normalized = '0$normalized';
        }
        
        // بررسی فرمت نهایی (باید 0912... باشد)
        if (RegExp(r'^09\d{9}$').hasMatch(normalized)) {
          isMobile = true;
        } else if (RegExp(r'^\+989\d{9}$').hasMatch(cleaned) ||
                   RegExp(r'^00989\d{9}$').hasMatch(cleaned) ||
                   RegExp(r'^989\d{9}$').hasMatch(cleaned)) {
          isMobile = true;
        }
      }
      
      if (isMobile) {
        // استفاده از OTP برای موبایل
        final otpService = PasswordResetOtpService(ApiClient());
        final result = await otpService.sendPasswordResetOtp(
          identifier: identifier,
          captchaId: _forgotCaptchaId!,
          captchaCode: _normalizeCaptchaCode(_forgotCaptchaCtrl.text),
        );
        
        if (!mounted) return;
        
        // نمایش Dialog برای وارد کردن OTP
        final verified = await showGlassDialog<bool>(
          context: context,
          builder: (ctx) => OtpInputDialog(
            title: appL10n().authForgotTitle,
            message: appL10n().loginPgEnterThe6DigitCodeThat,
            onVerify: (otp) async {
              try {
                final verifyResult = await otpService.verifyPasswordResetOtp(
                  identifier: identifier,
                  otpCode: otp,
                );
                final resetToken = verifyResult['reset_token']?.toString();
                if (resetToken != null && resetToken.isNotEmpty) {
                  // نمایش Dialog برای تغییر رمز عبور
                  return await _showResetPasswordDialog(ctx, resetToken);
                }
                return false;
              } catch (e) {
                SnackBarHelper.showError(
                  ctx,
                  message: appL10n().verifyPgVerificationErrorP0('${ErrorExtractor.extractErrorMessage(e, AppLocalizations.of(ctx))}'),
                );
                return false;
              }
            },
          ),
        );
        
        if (verified == true) {
          _showSnack(appL10n().loginPgPasswordChanged);
        }
      } else {
        // استفاده از روش قدیمی (ایمیل)
        final api = ApiClient();
        final response = await api.post<Map<String, dynamic>>(
          '/api/v1/auth/forgot-password',
          data: {
            'identifier': identifier,
            'captcha_id': _forgotCaptchaId,
            'captcha_code': _normalizeCaptchaCode(_forgotCaptchaCtrl.text),
            'referrer_code': await ReferralStore.getReferrerCode(),
          },
        );

        if (!mounted) return;
        
        // بررسی اینکه آیا درخواست موفق بوده است
        final body = response.data;
        if (body is Map<String, dynamic>) {
          final data = body['data'] as Map<String, dynamic>?;
          final ok = data?['ok'] as bool?;
          if (ok == true) {
            _showSnack(t.forgotSent);
          } else {
            _showSnack(appL10n().loginPgErrorSendingThePasswordResetRequest);
          }
        } else {
          _showSnack(t.forgotSent);
        }
      }
    } catch (e) {
      if (!mounted) return;
      final msg = _extractErrorMessage(e, appL10n());
      _showSnack(msg);
      setState(() {
        _forgotCaptchaCtrl.clear();
      });
    } finally {
      if (mounted) setState(() => _loadingForgot = false);
      _refreshCaptcha('forgot');
    }
  }

  Future<bool> _showResetPasswordDialog(BuildContext context, String resetToken) async {
    final newPasswordCtrl = TextEditingController();
    final confirmPasswordCtrl = TextEditingController();
    final captchaCtrl = TextEditingController();
    final formKey = GlobalKey<FormState>();
    bool saving = false;
    String? captchaId;
    Uint8List? captchaImage;
    Timer? captchaTimer;
    var dialogCaptchaMode = _captchaMode;

    // تابع برای دریافت کپچا
    Future<void> loadCaptcha() async {
      try {
        final api = ApiClient();
        final captchaRes = await api.post<Map<String, dynamic>>('/api/v1/auth/captcha');
        final captchaData = captchaRes.data?['data'] as Map<String, dynamic>?;
        final String? id = captchaData?['captcha_id']?.toString();
        final String? imgB64 = captchaData?['image_base64']?.toString();
        final int? ttl = (captchaData?['ttl_seconds'] as num?)?.toInt();
        final m = captchaData?['captcha_mode']?.toString();
        if (m == 'alphanumeric' || m == 'numeric') {
          dialogCaptchaMode = m!;
        }
        
        if (id != null && imgB64 != null) {
          try {
            final bytes = base64Decode(imgB64);
            if (context.mounted) {
              setState(() {
                captchaId = id;
                captchaImage = bytes;
              });
              if (ttl != null && ttl > 0) {
                captchaTimer?.cancel();
                captchaTimer = Timer(Duration(seconds: ttl), () {
                  loadCaptcha();
                });
              }
            }
          } catch (_) {
            // خطا در decode
          }
        }
      } catch (_) {
        // خطا در دریافت کپچا
      }
    }

    // بارگذاری اولیه کپچا
    await loadCaptcha();

    final result = await showGlassDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          title: Text(appL10n().loginPgChangePassword),
          content: Form(
            key: formKey,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextFormField(
                    controller: newPasswordCtrl,
                    decoration: InputDecoration(
                      labelText: appL10n().loginPgNewPassword,
                      prefixIcon: Icon(Icons.lock),
                    ),
                    obscureText: true,
                    validator: (v) {
                      if (v == null || v.isEmpty) {
                        return appL10n().loginPgPasswordIsRequired;
                      }
                      if (v.length < 6) {
                        return appL10n().loginPgPasswordMustBeAtLeast6;
                      }
                      if (passwordExceedsMaxBytes(v)) {
                        return AppLocalizations.of(dialogContext).passwordMaxLength;
                      }
                      return null;
                    },
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: confirmPasswordCtrl,
                    decoration: InputDecoration(
                      labelText: appL10n().loginPgConfirmPassword,
                      prefixIcon: Icon(Icons.lock_outline),
                    ),
                    obscureText: true,
                    validator: (v) {
                      if (v != newPasswordCtrl.text) {
                        return appL10n().loginPgPasswordsDoNotMatch;
                      }
                      return null;
                    },
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: captchaCtrl,
                          decoration: InputDecoration(
                            labelText: appL10n().verifyPgCaptchaCode,
                            prefixIcon: Icon(Icons.security),
                          ),
                          keyboardType: dialogCaptchaMode == 'alphanumeric' ? TextInputType.text : TextInputType.number,
                          inputFormatters: dialogCaptchaMode == 'alphanumeric'
                              ? <TextInputFormatter>[FilteringTextInputFormatter.allow(RegExp(r'[a-zA-Z0-9]'))]
                              : <TextInputFormatter>[const EnglishDigitsFormatter(), FilteringTextInputFormatter.digitsOnly],
                          validator: (v) {
                            if (v == null || v.trim().isEmpty) {
                              return appL10n().loginPgCaptchaCodeIsRequired;
                            }
                            return null;
                          },
                        ),
                      ),
                      const SizedBox(width: 8),
                      if (captchaImage != null)
                        ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: Image.memory(
                            captchaImage!,
                            height: 40,
                            width: 120,
                            fit: BoxFit.contain,
                          ),
                        )
                      else
                        const SizedBox(height: 40, width: 120),
                      const SizedBox(width: 8),
                      IconButton(
                        onPressed: saving ? null : () async {
                          await loadCaptcha();
                          setDialogState(() {});
                        },
                        icon: const Icon(Icons.refresh),
                        tooltip: appL10n().whLocRefresh,
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: saving ? null : () {
                captchaTimer?.cancel();
                Navigator.of(dialogContext).pop(false);
              },
              child: Text(appL10n().cancel),
            ),
            FilledButton(
              onPressed: saving ? null : () async {
                if (!formKey.currentState!.validate()) return;
                
                if (captchaId == null || captchaCtrl.text.trim().isEmpty) {
                  SnackBarHelper.showError(dialogContext, message: appL10n().verifyPgPleaseEnterTheCaptchaCode);
                  return;
                }
                
                setDialogState(() => saving = true);
                try {
                  final api = ApiClient();
                  
                  await api.post<Map<String, dynamic>>(
                    '/api/v1/auth/reset-password',
                    data: {
                      'token': resetToken,
                      'new_password': newPasswordCtrl.text,
                      'captcha_id': captchaId!,
                      'captcha_code': dialogCaptchaMode == 'alphanumeric'
                          ? captchaCtrl.text.trim().toUpperCase()
                          : toEnglishDigits(captchaCtrl.text.trim()),
                    },
                  );
                  
                  if (dialogContext.mounted) {
                    captchaTimer?.cancel();
                    Navigator.of(dialogContext).pop(true);
                  }
                } catch (e) {
                  if (dialogContext.mounted) {
                    final tDialog = AppLocalizations.of(dialogContext);
                    final msg = _extractErrorMessage(e, tDialog);
                    SnackBarHelper.showError(
                      dialogContext,
                      message: msg.isNotEmpty
                          ? msg
                          : appL10n().loginPgErrorChangingPasswordP0('${ErrorExtractor.extractErrorMessage(e, tDialog)}'),
                    );
                    // تازه‌سازی کپچا در صورت خطا
                    await loadCaptcha();
                    setDialogState(() {
                      captchaCtrl.clear();
                    });
                  }
                } finally {
                  if (dialogContext.mounted) {
                    setDialogState(() => saving = false);
                  }
                }
              },
              child: saving
                  ? const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : Text(
                      appL10n().loginPgChangePassword,
                      style: TextStyle(color: Theme.of(dialogContext).colorScheme.onPrimary),
                    ),
            ),
          ],
        ),
      ),
    );

    captchaTimer?.cancel();
    newPasswordCtrl.dispose();
    confirmPasswordCtrl.dispose();
    captchaCtrl.dispose();
    return result ?? false;
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final baseTheme = Theme.of(context);
    final isDark = baseTheme.brightness == Brightness.dark;
    final mobile = ResponsiveHelper.isMobile(context);
    final isFa = Localizations.localeOf(context).languageCode.toLowerCase() == 'fa';
    final currentKind = _tabKindAt(_tabController.index);
    late final String authTitle;
    late final String authSubtitle;
    switch (currentKind) {
      case _LoginTabKind.login:
        authTitle = isFa ? 'خوش آمدید' : 'Welcome Back';
        authSubtitle = isFa ? 'برای ادامه وارد حساب خود شوید' : 'Sign in to continue';
        break;
      case _LoginTabKind.register:
        authTitle = t.register;
        authSubtitle = isFa ? 'حساب کاربری جدید بسازید' : 'Create your account';
        break;
      case _LoginTabKind.forgot:
        authTitle = t.forgotPassword;
        authSubtitle = isFa ? 'دسترسی به حساب خود را بازیابی کنید' : 'Recover access to your account';
        break;
      case _LoginTabKind.otp:
        authTitle = t.otpLogin;
        authSubtitle = t.otpLoginSubtitle;
        break;
    }
    final underline = UnderlineInputBorder(
      borderSide: BorderSide(
        color: baseTheme.colorScheme.onSurface.withValues(alpha: isDark ? 0.30 : 0.22),
        width: 1,
      ),
    );
    final compactTheme = baseTheme.copyWith(
      visualDensity: const VisualDensity(horizontal: -2, vertical: -3),
      inputDecorationTheme: baseTheme.inputDecorationTheme.copyWith(
        isDense: true,
        filled: false,
        fillColor: Colors.transparent,
        border: underline,
        enabledBorder: underline,
        disabledBorder: underline,
        focusedBorder: UnderlineInputBorder(
          borderSide: BorderSide(color: baseTheme.colorScheme.primary, width: 2),
        ),
        errorBorder: UnderlineInputBorder(
          borderSide: BorderSide(color: baseTheme.colorScheme.error, width: 1.2),
        ),
        focusedErrorBorder: UnderlineInputBorder(
          borderSide: BorderSide(color: baseTheme.colorScheme.error, width: 2),
        ),
        contentPadding: const EdgeInsets.symmetric(horizontal: 0, vertical: 9),
        prefixIconConstraints: const BoxConstraints(minWidth: 30, minHeight: 30),
        suffixIconConstraints: const BoxConstraints(minWidth: 30, minHeight: 30),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: baseTheme.filledButtonTheme.style?.copyWith(
          minimumSize: const WidgetStatePropertyAll(Size(0, 36)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 12, vertical: 7),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: baseTheme.outlinedButtonTheme.style?.copyWith(
          minimumSize: const WidgetStatePropertyAll(Size(0, 34)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: baseTheme.textButtonTheme.style?.copyWith(
          minimumSize: const WidgetStatePropertyAll(Size(0, 32)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 8, vertical: 5),
          ),
        ),
      ),
      iconButtonTheme: IconButtonThemeData(
        style: IconButton.styleFrom(
          minimumSize: const Size(32, 32),
          padding: const EdgeInsets.all(5),
          visualDensity: const VisualDensity(horizontal: -2, vertical: -2),
          foregroundColor: baseTheme.colorScheme.onSurfaceVariant,
        ),
      ),
    );
    final String logoAsset = isDark
        ? 'assets/images/logo-light.png'
        : 'assets/images/logo-blue.png';
    return Theme(
      data: compactTheme,
      child: Scaffold(
        resizeToAvoidBottomInset: true,
        body: SafeArea(
          child: CustomScrollView(
            keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
            slivers: [
              SliverPadding(
                padding: const EdgeInsets.all(10),
                sliver: SliverFillRemaining(
                  hasScrollBody: false,
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 390),
                      child: GlassSurface(
                      borderRadius: BorderRadius.circular(22),
                      blur: 26,
                      opacity: isDark ? 0.12 : 0.52,
                      padding: EdgeInsets.symmetric(
                        horizontal: mobile ? 16 : 22,
                        vertical: mobile ? 16 : 20,
                      ),
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(alpha: isDark ? 0.34 : 0.15),
                          blurRadius: 42,
                          spreadRadius: -12,
                          offset: const Offset(0, 18),
                        ),
                        BoxShadow(
                          color: baseTheme.colorScheme.primary.withValues(alpha: 0.12),
                          blurRadius: 34,
                          spreadRadius: -18,
                        ),
                      ],
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Image.asset(logoAsset, height: 26),
                              const SizedBox(width: 8),
                              Text(
                                t.welcomeTitle,
                                style: Theme.of(context).textTheme.labelLarge?.copyWith(
                                  fontWeight: FontWeight.w700,
                                  letterSpacing: 0.2,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 14),
                          Text(
                            authTitle,
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                              fontWeight: FontWeight.w800,
                              letterSpacing: -0.4,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            authSubtitle,
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: Theme.of(context).colorScheme.onSurfaceVariant,
                            ),
                          ),
                          const SizedBox(height: 18),
                            AnimatedBuilder(
                              animation: _tabController,
                              builder: (context, _) {
                                final idx = _tabController.index;
                                Widget body;
                                switch (_tabKindAt(idx)) {
                                  case _LoginTabKind.login:
                                    body = Padding(
                                    padding: const EdgeInsets.symmetric(vertical: 8),
                                    child: Stack(
                                      children: [
                                        AbsorbPointer(
                                          absorbing: _loadingLogin,
                                          child: Form(
                                            key: _formKey,
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.stretch,
                                              children: [
                                                TextFormField(
                                                  controller: _identifierCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.identifier,
                                                    prefixIcon: const Icon(Icons.person_outline_rounded, size: 18),
                                                  ),
                                                  validator: (v) => (v == null || v.trim().isEmpty) ? '${t.identifier} ${t.requiredField}' : null,
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                TextFormField(
                                                  controller: _passwordCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.password,
                                                    prefixIcon: const Icon(Icons.lock_outline_rounded, size: 18),
                                                  ),
                                                  obscureText: true,
                                                  validator: (v) {
                                                    if (v == null || v.isEmpty) return '${t.password} ${t.requiredField}';
                                                    if (passwordExceedsMaxBytes(v)) return t.passwordMaxLength;
                                                    return null;
                                                  },
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                Align(
                                                  alignment: AlignmentDirectional.centerEnd,
                                                  child: TextButton(
                                                    onPressed: _loadingLogin
                                                        ? null
                                                        : () => _switchAuthMode(_LoginTabKind.forgot),
                                                    child: Text(
                                                      t.forgotPassword,
                                                      style: const TextStyle(fontSize: 11.5),
                                                    ),
                                                  ),
                                                ),
                                                const SizedBox(height: 2),
                                                Row(
                                                  children: [
                                                    Expanded(
                                                      child: TextFormField(
                                                        controller: _loginCaptchaCtrl,
                                                        decoration: InputDecoration(
                                                          labelText: t.captcha,
                                                          prefixIcon: const Icon(Icons.security_outlined, size: 18),
                                                        ),
                                                        validator: (v) => (v == null || v.trim().isEmpty) ? '${t.captcha} ${t.requiredField}' : null,
                                                        keyboardType: _captchaMode == 'alphanumeric' ? TextInputType.text : TextInputType.number,
                                                        inputFormatters: _captchaInputFormatters,
                                                        textInputAction: TextInputAction.done,
                                                        onFieldSubmitted: (_) {
                                                          if (_loadingLogin) return;
                                                          unawaited(_onSubmit());
                                                        },
                                                      ),
                                                    ),
                                                    const SizedBox(width: 6),
                                                    if (_loginCaptchaImage != null)
                                                      ClipRRect(
                                                        borderRadius: BorderRadius.circular(4),
                                                        child: Image.memory(
                                                          _loginCaptchaImage!,
                                                          height: 34,
                                                          width: 96,
                                                          fit: BoxFit.contain,
                                                        ),
                                                      )
                                                    else
                                                      const SizedBox(height: 34, width: 96),
                                                    const SizedBox(width: 6),
                                                    IconButton(
                                                      onPressed: _loadingLogin ? null : () => _refreshCaptcha('login'),
                                                      icon: const Icon(Icons.refresh),
                                                      tooltip: t.refresh,
                                                    ),
                                                  ],
                                                ),
                                                const SizedBox(height: 10),
                                                // در تب ورود، فقط Snackbar نمایش داده می‌شود (بدون ویجت خطا)
                                                const SizedBox(height: 6),
                                                FilledButton(
                                                  onPressed: _loadingLogin ? null : _onSubmit,
                                                  child: _loadingLogin
                                                      ? const SizedBox(
                                                          height: 16,
                                                          width: 16,
                                                          child: CircularProgressIndicator(strokeWidth: 2),
                                                        )
                                                      : Row(
                                                          mainAxisAlignment: MainAxisAlignment.center,
                                                          mainAxisSize: MainAxisSize.min,
                                                          children: [
                                                            Text(t.login),
                                                            const SizedBox(width: 7),
                                                            Icon(
                                                              Directionality.of(context) == TextDirection.rtl
                                                                  ? Icons.arrow_back_rounded
                                                                  : Icons.arrow_forward_rounded,
                                                              size: 18,
                                                            ),
                                                          ],
                                                        ),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ),
                                        if (_loadingLogin)
                                          Positioned.fill(
                                            child: Container(
                                              color: Colors.black26,
                                              alignment: Alignment.center,
                                              child: const CircularProgressIndicator(),
                                            ),
                                          ),
                                      ],
                                    ),
                                  );
                                    break;
                                  case _LoginTabKind.register:
                                    body = Padding(
                                    padding: const EdgeInsets.symmetric(vertical: 8),
                                    child: Stack(
                                      children: [
                                        AbsorbPointer(
                                          absorbing: _loadingRegister,
                                          child: Form(
                                            key: _registerKey,
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.stretch,
                                              children: [
                                                TextFormField(
                                                  controller: _firstNameCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.firstName,
                                                    prefixIcon: const Icon(Icons.badge_outlined, size: 18),
                                                  ),
                                                  validator: (v) => (v == null || v.trim().isEmpty) ? '${t.firstName} ${t.requiredField}' : null,
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                TextFormField(
                                                  controller: _lastNameCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.lastName,
                                                    prefixIcon: const Icon(Icons.badge_outlined, size: 18),
                                                  ),
                                                  validator: (v) => (v == null || v.trim().isEmpty) ? '${t.lastName} ${t.requiredField}' : null,
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                TextFormField(
                                                  controller: _emailCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.email,
                                                    prefixIcon: const Icon(Icons.alternate_email_rounded, size: 18),
                                                  ),
                                                  keyboardType: TextInputType.emailAddress,
                                                  validator: (v) => (v == null || v.trim().isEmpty) ? '${t.email} ${t.requiredField}' : null,
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                TextFormField(
                                                  controller: _mobileCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.mobile,
                                                    prefixIcon: const Icon(Icons.phone_outlined, size: 18),
                                                  ),
                                                  keyboardType: TextInputType.phone,
                                                  validator: (v) => (v == null || v.trim().isEmpty) ? '${t.mobile} ${t.requiredField}' : null,
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                TextFormField(
                                                  controller: _registerPasswordCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.password,
                                                    prefixIcon: const Icon(Icons.lock_outline_rounded, size: 18),
                                                  ),
                                                  obscureText: true,
                                                  validator: (v) => validatePassword(
                                                    value: v,
                                                    getRequiredError: () => '${t.password} ${t.requiredField}',
                                                    getMinLengthError: () => t.passwordMinLength,
                                                    getMaxLengthError: () => t.passwordMaxLength,
                                                    minLength: 8,
                                                  ),
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                Row(
                                                  children: [
                                                    Expanded(
                                                      child: TextFormField(
                                                        controller: _registerCaptchaCtrl,
                                                        decoration: InputDecoration(
                                                          labelText: t.captcha,
                                                          prefixIcon: const Icon(Icons.security_outlined, size: 18),
                                                        ),
                                                        validator: (v) => (v == null || v.trim().isEmpty) ? '${t.captcha} ${t.requiredField}' : null,
                                                        keyboardType: _captchaMode == 'alphanumeric' ? TextInputType.text : TextInputType.number,
                                                        inputFormatters: _captchaInputFormatters,
                                                        textInputAction: TextInputAction.done,
                                                        onFieldSubmitted: (_) {
                                                          if (_loadingRegister) return;
                                                          unawaited(_onRegister());
                                                        },
                                                      ),
                                                    ),
                                                    const SizedBox(width: 6),
                                                    if (_registerCaptchaImage != null)
                                                      ClipRRect(
                                                        borderRadius: BorderRadius.circular(4),
                                                        child: Image.memory(
                                                          _registerCaptchaImage!,
                                                          height: 34,
                                                          width: 96,
                                                          fit: BoxFit.contain,
                                                        ),
                                                      )
                                                    else
                                                      const SizedBox(height: 34, width: 96),
                                                    const SizedBox(width: 6),
                                                    IconButton(
                                                      onPressed: _loadingRegister ? null : () => _refreshCaptcha('register'),
                                                      icon: const Icon(Icons.refresh),
                                                      tooltip: t.refresh,
                                                    ),
                                                  ],
                                                ),
                                                const SizedBox(height: 6),
                                                CheckboxListTile(
                                                  value: _acceptedTerms,
                                                  onChanged: (v) => setState(() => _acceptedTerms = v ?? false),
                                                  controlAffinity: ListTileControlAffinity.leading,
                                                  contentPadding: EdgeInsets.zero,
                                                  dense: true,
                                                  visualDensity: const VisualDensity(vertical: -2),
                                                  title: RichText(
                                                    text: TextSpan(
                                                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                                        color: Theme.of(context).textTheme.bodySmall?.color,
                                                        height: 1.25,
                                                      ),
                                                      children: [
                                                        TextSpan(text: t.acceptTermsPrefix),
                                                        TextSpan(
                                                          text: t.privacyPolicy,
                                                          style: TextStyle(color: Theme.of(context).colorScheme.primary),
                                                          recognizer: _privacyTapRecognizer..onTap = () => launchUrlString('https://tamastore.ir/page/privacy/'),
                                                        ),
                                                        TextSpan(text: ' ${t.and} '),
                                                        TextSpan(
                                                          text: t.termsOfService,
                                                          style: TextStyle(color: Theme.of(context).colorScheme.primary),
                                                          recognizer: _termsTapRecognizer..onTap = () => launchUrlString('https://tamastore.ir/page/terms/'),
                                                        ),
                                                        TextSpan(text: t.acceptTermsSuffix),
                                                      ],
                                                    ),
                                                  ),
                                                ),
                                                const SizedBox(height: 6),
                                                FilledButton(
                                                  onPressed: _loadingRegister ? null : _onRegister,
                                                  child: _loadingRegister
                                                      ? const SizedBox(height: 16, width: 16, child: CircularProgressIndicator(strokeWidth: 2))
                                                      : Text(t.register),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ),
                                        if (_loadingRegister)
                                          Positioned.fill(
                                            child: Container(
                                              color: Colors.black26,
                                              alignment: Alignment.center,
                                              child: const CircularProgressIndicator(),
                                            ),
                                          ),
                                      ],
                                    ),
                                  );
                                    break;
                                  case _LoginTabKind.forgot:
                                    body = Padding(
                                    padding: const EdgeInsets.symmetric(vertical: 8),
                                    child: Stack(
                                      children: [
                                        AbsorbPointer(
                                          absorbing: _loadingForgot,
                                          child: Form(
                                            key: _forgotKey,
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.stretch,
                                              children: [
                                                TextFormField(
                                                  controller: _forgotIdentifierCtrl,
                                                  decoration: InputDecoration(
                                                    labelText: t.identifier,
                                                    prefixIcon: const Icon(Icons.person_outline_rounded, size: 18),
                                                  ),
                                                  validator: (v) => (v == null || v.trim().isEmpty) ? '${t.identifier} ${t.requiredField}' : null,
                                                  textInputAction: TextInputAction.next,
                                                  onFieldSubmitted: (_) =>
                                                      FocusScope.of(context).nextFocus(),
                                                ),
                                                const SizedBox(height: 6),
                                                Row(
                                                  children: [
                                                    Expanded(
                                                      child: TextFormField(
                                                        controller: _forgotCaptchaCtrl,
                                                        decoration: InputDecoration(
                                                          labelText: t.captcha,
                                                          prefixIcon: const Icon(Icons.security_outlined, size: 18),
                                                        ),
                                                        validator: (v) => (v == null || v.trim().isEmpty) ? '${t.captcha} ${t.requiredField}' : null,
                                                        keyboardType: _captchaMode == 'alphanumeric' ? TextInputType.text : TextInputType.number,
                                                        inputFormatters: _captchaInputFormatters,
                                                        textInputAction: TextInputAction.done,
                                                        onFieldSubmitted: (_) {
                                                          if (_loadingForgot) return;
                                                          unawaited(_onForgot());
                                                        },
                                                      ),
                                                    ),
                                                    const SizedBox(width: 6),
                                                    if (_forgotCaptchaImage != null)
                                                      ClipRRect(
                                                        borderRadius: BorderRadius.circular(4),
                                                        child: Image.memory(
                                                          _forgotCaptchaImage!,
                                                          height: 34,
                                                          width: 96,
                                                          fit: BoxFit.contain,
                                                        ),
                                                      )
                                                    else
                                                      const SizedBox(height: 34, width: 96),
                                                    const SizedBox(width: 6),
                                                    IconButton(
                                                      onPressed: _loadingForgot ? null : () => _refreshCaptcha('forgot'),
                                                      icon: const Icon(Icons.refresh),
                                                      tooltip: t.refresh,
                                                    ),
                                                  ],
                                                ),
                                                const SizedBox(height: 6),
                                                FilledButton(
                                                  onPressed: _loadingForgot ? null : _onForgot,
                                                  child: _loadingForgot
                                                      ? const SizedBox(height: 16, width: 16, child: CircularProgressIndicator(strokeWidth: 2))
                                                      : Text(t.sendReset),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ),
                                        if (_loadingForgot)
                                          Positioned.fill(
                                            child: Container(
                                              color: Colors.black26,
                                              alignment: Alignment.center,
                                              child: const CircularProgressIndicator(),
                                            ),
                                          ),
                                      ],
                                    ),
                                  );
                                    break;
                                  case _LoginTabKind.otp:
                                  // OTP Login Tab
                                  body = Padding(
                                    padding: const EdgeInsets.symmetric(vertical: 8),
                                    child: Stack(
                                      children: [
                                        AbsorbPointer(
                                          absorbing: _loadingOtpLogin || _loadingOtpChannelStatus,
                                          child: Form(
                                            key: _otpLoginKey,
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.stretch,
                                              children: [
                                                if (_loadingOtpChannelStatus) ...[
                                                  const SizedBox(height: 6),
                                                  const LinearProgressIndicator(),
                                                ],
                                                const SizedBox(height: 10),
                                                TextFormField(
                                                  controller: _otpLoginIdentifierCtrl,
                                                  enabled: _otpLoginSessionId == null,
                                                  decoration: InputDecoration(
                                                    labelText: AppLocalizations.of(context).identifier,
                                                    prefixIcon: const Icon(Icons.person_outline_rounded, size: 18),
                                                    helperText: _otpLoginSessionId != null
                                                        ? AppLocalizations.of(context).otpCodeSent
                                                        : AppLocalizations.of(context).otpLoginIdentifierHint,
                                                  ),
                                                  keyboardType: TextInputType.emailAddress,
                                                  textInputAction: TextInputAction.next,
                                                  validator: (v) {
                                                    if (v == null || v.trim().isEmpty) {
                                                      return AppLocalizations.of(context).otpLoginIdentifierRequired;
                                                    }
                                                    return null;
                                                  },
                                                  onFieldSubmitted: (_) {
                                                    if (_otpLoginSessionId == null) {
                                                      _otpLoginCaptchaFocus.requestFocus();
                                                    } else {
                                                      FocusScope.of(context).nextFocus();
                                                    }
                                                  },
                                                ),
                                                if (_otpLoginSessionId == null) ...[
                                                  const SizedBox(height: 10),
                                                  Text(
                                                    AppLocalizations.of(context).otpChannelSelectionTitle,
                                                    style: const TextStyle(fontWeight: FontWeight.bold),
                                                  ),
                                                  const SizedBox(height: 4),
                                                  Text(
                                                    'روش‌های غیرفعال روی سرور قابل انتخاب نیستند.',
                                                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                                                        ),
                                                  ),
                                                  const SizedBox(height: 6),
                                                  ..._otpAllChannels.map((channel) {
                                                    final t = AppLocalizations.of(context);
                                                    final channelNames = {
                                                      'sms': t.otpChannelSms,
                                                      'email': t.otpChannelEmail,
                                                      'telegram': t.otpChannelTelegram,
                                                      'bale': 'بله',
                                                    };
                                                    final channelIcons = {
                                                      'sms': Icons.sms,
                                                      'email': Icons.email,
                                                      'telegram': Icons.telegram,
                                                      'bale': Icons.chat,
                                                    };
                                                    final configured = _otpChannelOnServer[channel] == true;
                                                    final subStyle = Theme.of(context).textTheme.bodySmall?.copyWith(
                                                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                                                        );
                                                    return RadioListTile<String>(
                                                      title: Text(channelNames[channel] ?? channel),
                                                      subtitle: configured
                                                          ? null
                                                          : Text('روی این سرور پیکربندی نشده است', style: subStyle),
                                                      value: channel,
                                                      groupValue: _selectedChannel,
                                                      onChanged: (!configured || _loadingOtpChannelStatus)
                                                          ? null
                                                          : (value) {
                                                              setState(() {
                                                                _selectedChannel = value;
                                                              });
                                                            },
                                                      secondary: Icon(channelIcons[channel] ?? Icons.send),
                                                      dense: true,
                                                      contentPadding: EdgeInsets.zero,
                                                      visualDensity: const VisualDensity(vertical: -4),
                                                    );
                                                  }),
                                                  const SizedBox(height: 10),
                                                  Row(
                                                    crossAxisAlignment: CrossAxisAlignment.start,
                                                    children: [
                                                      Expanded(
                                                        child: TextFormField(
                                                          controller: _otpLoginCaptchaCtrl,
                                                          focusNode: _otpLoginCaptchaFocus,
                                                          enabled: !_loadingOtpLogin,
                                                          decoration: InputDecoration(
                                                            labelText: AppLocalizations.of(context).captcha,
                                                            prefixIcon: const Icon(Icons.security_outlined, size: 18),
                                                          ),
                                                          keyboardType: _captchaMode == 'alphanumeric' ? TextInputType.text : TextInputType.number,
                                                          textInputAction: TextInputAction.done,
                                                          inputFormatters: _captchaInputFormatters,
                                                          validator: (v) {
                                                            if (v == null || v.trim().isEmpty) {
                                                              return AppLocalizations.of(context).captchaRequired;
                                                            }
                                                            return null;
                                                          },
                                                          onFieldSubmitted: (_) {
                                                            if (_loadingOtpLogin ||
                                                                _loadingOtpChannelStatus ||
                                                                _otpLoginSessionId != null ||
                                                                _selectedChannel == null ||
                                                                _otpChannelOnServer[_selectedChannel!] != true) {
                                                              return;
                                                            }
                                                            unawaited(_sendOtpLogin());
                                                          },
                                                        ),
                                                      ),
                                                      const SizedBox(width: 6),
                                                      if (_otpLoginCaptchaImage != null)
                                                        ClipRRect(
                                                          borderRadius: BorderRadius.circular(4),
                                                          child: Image.memory(
                                                            _otpLoginCaptchaImage!,
                                                            height: 34,
                                                          width: 96,
                                                            fit: BoxFit.contain,
                                                          ),
                                                        )
                                                      else
                                                        const SizedBox(height: 34, width: 96),
                                                      const SizedBox(width: 6),
                                                      IconButton(
                                                        onPressed: _loadingOtpLogin ? null : () => _refreshCaptcha('otpLogin'),
                                                        icon: const Icon(Icons.refresh),
                                                        tooltip: AppLocalizations.of(context).refresh,
                                                      ),
                                                    ],
                                                  ),
                                                  const SizedBox(height: 10),
                                                  FilledButton.icon(
                                                    onPressed: (_loadingOtpLogin ||
                                                            _selectedChannel == null ||
                                                            _otpChannelOnServer[_selectedChannel!] != true)
                                                        ? null
                                                        : _sendOtpLogin,
                                                    icon: _loadingOtpLogin
                                                        ? const SizedBox(
                                                            width: 16,
                                                            height: 16,
                                                            child: CircularProgressIndicator(strokeWidth: 2),
                                                          )
                                                        : const Icon(Icons.send),
                                                    label: Text(AppLocalizations.of(context).otpSendCodeButton),
                                                  ),
                                                ] else ...[
                                                  if (_availableChannels.length > 1) ...[
                                                    const SizedBox(height: 6),
                                                    Text(
                                                      AppLocalizations.of(context).otpChangeChannelTitle,
                                                      style: const TextStyle(fontSize: 12),
                                                    ),
                                                    const SizedBox(height: 6),
                                                    Wrap(
                                                      spacing: 8,
                                                      runSpacing: 8,
                                                      children: _availableChannels.map((channel) {
                                                        final t = AppLocalizations.of(context);
                                                        final channelNames = {
                                                          'sms': t.otpChannelSms,
                                                          'email': t.otpChannelEmail,
                                                          'telegram': t.otpChannelTelegram,
                                                          'bale': 'بله',
                                                        };
                                                        return OutlinedButton(
                                                          onPressed: _loadingOtpLogin ? null : () async {
                                                            setState(() {
                                                              _selectedChannel = channel;
                                                            });
                                                            await _sendOtpLogin(changeChannel: true);
                                                          },
                                                          child: Text(channelNames[channel] ?? channel),
                                                        );
                                                      }).toList(),
                                                    ),
                                                  ],
                                                  const SizedBox(height: 6),
                                                  OutlinedButton.icon(
                                                    onPressed: () {
                                                      setState(() {
                                                        _otpLoginSessionId = null;
                                                        _otpLoginIdentifierCtrl.clear();
                                                        _availableChannels = [];
                                                        _ensureOtpChannelSelection();
                                                      });
                                                    },
                                                    icon: const Icon(Icons.edit),
                                                    label: Text(AppLocalizations.of(context).otpChangeIdentifier),
                                                  ),
                                                ],
                                              ],
                                            ),
                                          ),
                                        ),
                                        if (_loadingOtpLogin)
                                          Positioned.fill(
                                            child: Container(
                                              color: Colors.black26,
                                              alignment: Alignment.center,
                                              child: const CircularProgressIndicator(),
                                            ),
                                          ),
                                      ],
                                    ),
                                  );
                                    break;
                                }
                                return AnimatedSize(
                                  duration: const Duration(milliseconds: 200),
                                  curve: Curves.easeInOut,
                                  alignment: Alignment.topCenter,
                                  child: body,
                                );
                              },
                            ),
                            if (currentKind == _LoginTabKind.login) ...[
                              const SizedBox(height: 10),
                              Row(
                                children: [
                                  Expanded(
                                    child: Divider(
                                      color: Theme.of(context).colorScheme.onSurface.withValues(alpha: 0.14),
                                    ),
                                  ),
                                  Padding(
                                    padding: const EdgeInsets.symmetric(horizontal: 10),
                                    child: Text(
                                      isFa ? 'یا ادامه با' : 'OR CONTINUE WITH',
                                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                                        fontSize: 9.5,
                                        letterSpacing: isFa ? 0 : 0.6,
                                      ),
                                    ),
                                  ),
                                  Expanded(
                                    child: Divider(
                                      color: Theme.of(context).colorScheme.onSurface.withValues(alpha: 0.14),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 8),
                              OutlinedButton.icon(
                                onPressed: () => _switchAuthMode(_LoginTabKind.otp),
                                icon: const Icon(Icons.password_rounded, size: 18),
                                label: Text(t.otpLogin),
                              ),
                              if (_registrationEnabled) ...[
                                const SizedBox(height: 8),
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    Text(
                                      isFa ? 'حساب ندارید؟' : "Don't have an account?",
                                      style: Theme.of(context).textTheme.bodySmall,
                                    ),
                                    TextButton(
                                      onPressed: () => _switchAuthMode(_LoginTabKind.register),
                                      child: Text(t.register),
                                    ),
                                  ],
                                ),
                              ],
                            ] else ...[
                              const SizedBox(height: 8),
                              TextButton.icon(
                                onPressed: () => _switchAuthMode(_LoginTabKind.login),
                                icon: Icon(
                                  Directionality.of(context) == TextDirection.rtl
                                      ? Icons.arrow_forward_rounded
                                      : Icons.arrow_back_rounded,
                                  size: 16,
                                ),
                                label: Text(t.login),
                              ),
                            ],
                            const SizedBox(height: 4),
                            Text(
                              t.brandTagline,
                              textAlign: TextAlign.center,
                              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                fontSize: 9.5,
                                color: Theme.of(context).colorScheme.onSurfaceVariant,
                              ),
                            ),
                            AuthFooter(
                              localeController: widget.localeController,
                              calendarController: widget.calendarController,
                              themeController: widget.themeController,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}


