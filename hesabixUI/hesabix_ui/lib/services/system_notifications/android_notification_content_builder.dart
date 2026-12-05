import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'dart:ui' show Brightness, PlatformDispatcher;

import 'package:shamsi_date/shamsi_date.dart';

import '../../config/brand_config.dart';
import '../../core/android_notification_prefs.dart';
import '../../core/api_client.dart';
import '../../utils/announcement_navigation.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

/// Builds richer Android tray title/body from preferences + payload.
class AndroidNotificationContentBuilder {
  AndroidNotificationContentBuilder._();

  /// Small status-bar icon (white silhouette drawable).
  static const String smallIconDrawable = 'ic_stat_hesabix';

  /// Large tray icon drawable name for the current system brightness.
  static String largeIconDrawableForTheme({Brightness? brightness}) {
    final b = brightness ?? PlatformDispatcher.instance.platformBrightness;
    // Dark theme → light logo; light theme → dark/blue logo.
    return b == Brightness.dark ? 'ic_hesabix_logo_light' : 'ic_hesabix_logo';
  }

  static Future<({String title, String body})> build({
    required Map<String, dynamic> item,
    bool appIsJalali = true,
  }) async {
    final prefs = await AndroidNotificationPrefs.snapshot();
    final fallbackTitle = _svcL10n().notifAndNotification;
    final rawTitle = '${item['title'] ?? fallbackTitle}'.trim();
    final rawBody = '${item['body'] ?? ''}'.trim();
    final eventKey = item['event_key']?.toString();
    final ticketId = AnnouncementNavigation.parseTicketId(item['ticket_id']);
    final now = DateTime.now();

    final titleParts = <String>[];
    if (prefs['showAppBrand'] == true) {
      titleParts.add(BrandConfig.displayName());
    }
    titleParts.add(rawTitle.isEmpty ? _svcL10n().notifAndNotification : rawTitle);

    final bodyLines = <String>[];
    if (rawBody.isNotEmpty) bodyLines.add(rawBody);

    final meta = <String>[];
    if (prefs['showEventLabel'] == true) {
      final label = eventLabel(eventKey, ticketId);
      if (label != null) meta.add(label);
    }

    meta.addAll(statusMetaLineParts(prefs: prefs, now: now, appIsJalali: appIsJalali));

    if (meta.isNotEmpty) {
      bodyLines.add(meta.join(' · '));
    }

    return (
      title: titleParts.join(' · '),
      body: bodyLines.isEmpty ? rawTitle : bodyLines.join('\n'),
    );
  }

  /// Persistent keep-alive notification title/body from the same personalization prefs.
  static Future<({String title, String body})> buildKeepAlive({
    bool appIsJalali = true,
    DateTime? now,
  }) async {
    final prefs = await AndroidNotificationPrefs.snapshot();
    final ts = now ?? DateTime.now();
    final title = prefs['showAppBrand'] == true
        ? _svcL10n().notifAndP0ReceivingNotifications('${BrandConfig.displayName()}')
        : _svcL10n().notifAndReceivingNotifications;

    final parts = <String>[_svcL10n().notifAndBackgroundConnectionIsActive];
    parts.addAll(statusMetaLineParts(prefs: prefs, now: ts, appIsJalali: appIsJalali));
    parts.add(_svcL10n().notifAndStopFromNotificationSettings);

    return (title: title, body: parts.join(' · '));
  }

  static List<String> statusMetaLineParts({
    required Map<String, dynamic> prefs,
    required DateTime now,
    required bool appIsJalali,
  }) {
    final meta = <String>[];
    final dateStyle = '${prefs['dateStyle'] ?? 'both'}';
    if (dateStyle != 'none') {
      final dateBits = formatDates(now, dateStyle: dateStyle, appIsJalali: appIsJalali);
      if (dateBits.isNotEmpty) meta.add(dateBits);
    }
    if (prefs['showTime'] == true) {
      meta.add(formatTime(now));
    }
    return meta;
  }

  static String? eventLabel(String? eventKey, int? ticketId) {
    final key = (eventKey ?? '').trim();
    if (key.isEmpty && ticketId == null) return null;
    String base;
    switch (key) {
      case 'support.ticket_created':
        base = _svcL10n().notifAndNewTicket;
        break;
      case 'support.user_reply':
        base = _svcL10n().notifAndUserReply;
        break;
      case 'support.operator_reply':
        base = _svcL10n().notifAndSupportReply;
        break;
      case 'support.ticket_assigned':
      case 'support.tickets_bulk_assigned':
        base = _svcL10n().notifAndTicketAssigned;
        break;
      case 'support.ticket_status_changed':
      case 'support.tickets_bulk_status_changed':
        base = _svcL10n().notifAndTicketStatusChanged;
        break;
      case 'system.test':
        base = _svcL10n().notifAndSystemTest;
        break;
      default:
        if (key.startsWith('support.')) {
          base = _svcL10n().notifAndSupport;
        } else if (key.isNotEmpty) {
          base = key;
        } else {
          base = _svcL10n().notifAndNotification;
        }
    }
    if (ticketId != null) return '$base #$ticketId';
    return base;
  }

  static String formatDates(DateTime now, {required String dateStyle, required bool appIsJalali}) {
    final g = '${now.year}/${now.month.toString().padLeft(2, '0')}/${now.day.toString().padLeft(2, '0')}';
    final j = Jalali.fromDateTime(now);
    final jalali = '${j.year}/${j.month.toString().padLeft(2, '0')}/${j.day.toString().padLeft(2, '0')}';
    switch (dateStyle) {
      case 'none':
        return '';
      case 'jalali':
        return _svcL10n().notifAndJalaliP0('${jalali}');
      case 'gregorian':
        return _svcL10n().notifAndGregorianP0('${g}');
      case 'app':
        return appIsJalali ? _svcL10n().notifAndJalaliP0('${jalali}') : _svcL10n().notifAndGregorianP0('${g}');
      case 'both':
      default:
        return _svcL10n().notifAndJalaliP0GregorianP1('${jalali}', '${g}');
    }
  }

  static String formatTime(DateTime now) {
    return '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';
  }
}
