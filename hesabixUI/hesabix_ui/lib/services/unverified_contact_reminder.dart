import 'package:flutter/foundation.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../core/api_client.dart';

/// وضعیت یادآوری تأیید ایمیل/موبایل برای کاربر جاری.
class UnverifiedContactReminder {
  final bool enabledByAdmin;
  final bool emailVerified;
  final bool mobileVerified;

  const UnverifiedContactReminder({
    this.enabledByAdmin = true,
    this.emailVerified = true,
    this.mobileVerified = true,
  });

  bool get shouldShow =>
      enabledByAdmin && (!emailVerified || !mobileVerified);

  String messageFor(AppLocalizations t) {
    if (!emailVerified && !mobileVerified) {
      return t.unverifiedContactBannerBoth;
    }
    if (!emailVerified) {
      return t.unverifiedContactBannerEmail;
    }
    return t.unverifiedContactBannerMobile;
  }

  static UnverifiedContactReminder? _memoryCache;
  static DateTime? _memoryCacheAt;
  static const Duration _memoryTtl = Duration(seconds: 45);
  static Future<UnverifiedContactReminder>? _inFlight;
  static final ValueNotifier<int> revision = ValueNotifier<int>(0);

  static bool get _memoryFresh {
    final at = _memoryCacheAt;
    final cached = _memoryCache;
    if (at == null || cached == null) return false;
    return DateTime.now().difference(at) < _memoryTtl;
  }

  static void invalidate() {
    _memoryCache = null;
    _memoryCacheAt = null;
    revision.value++;
  }

  static void applyFromUser(
    Map<String, dynamic> user, {
    bool? enabledByAdmin,
  }) {
    _memoryCache = UnverifiedContactReminder(
      enabledByAdmin: enabledByAdmin ?? _memoryCache?.enabledByAdmin ?? true,
      emailVerified: user['email_verified'] == true,
      mobileVerified: user['mobile_verified'] == true,
    );
    _memoryCacheAt = DateTime.now();
    revision.value++;
  }

  static Future<UnverifiedContactReminder> fetch(
    ApiClient api, {
    bool forceRefresh = false,
  }) async {
    if (!forceRefresh && _memoryFresh) {
      return _memoryCache!;
    }
    if (!forceRefresh && _inFlight != null) {
      return _inFlight!;
    }
    final future = _fetchFromNetwork(api);
    _inFlight = future;
    try {
      return await future;
    } finally {
      if (identical(_inFlight, future)) {
        _inFlight = null;
      }
    }
  }

  static Future<UnverifiedContactReminder> _fetchFromNetwork(ApiClient api) async {
    try {
      final res = await api.get<Map<String, dynamic>>('/api/v1/auth/me');
      final body = res.data;
      Map<String, dynamic>? data;
      if (body is Map<String, dynamic>) {
        final inner = body['data'];
        if (inner is Map<String, dynamic>) {
          data = inner;
        }
      }
      final reminder = UnverifiedContactReminder.fromMePayload(data);
      _memoryCache = reminder;
      _memoryCacheAt = DateTime.now();
      return reminder;
    } catch (_) {
      if (_memoryCache != null) return _memoryCache!;
      return const UnverifiedContactReminder();
    }
  }

  factory UnverifiedContactReminder.fromMePayload(Map<String, dynamic>? data) {
    if (data == null) {
      return const UnverifiedContactReminder();
    }
    final user = data['user'];
    final settings = data['settings'];
    final emailVerified = user is Map && user['email_verified'] == true;
    final mobileVerified = user is Map && user['mobile_verified'] == true;
    var enabledByAdmin = true;
    if (settings is Map && settings.containsKey('show_unverified_contact_reminder')) {
      final raw = settings['show_unverified_contact_reminder'];
      if (raw is bool) {
        enabledByAdmin = raw;
      }
    }
    return UnverifiedContactReminder(
      enabledByAdmin: enabledByAdmin,
      emailVerified: emailVerified,
      mobileVerified: mobileVerified,
    );
  }
}
