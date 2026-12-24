import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';
import '../l10n/ckb_localizations.dart';

/// فهرست زبان‌های UI و تشخیص اسکریپت / جهت / خانوادهٔ فارسی.
abstract final class AppLocale {
  static const Locale faIR = Locale('fa', 'IR');
  static const Locale faAF = Locale('fa', 'AF');
  static const Locale pashto = Locale('ps');
  static const Locale arabic = Locale('ar');
  static const Locale turkish = Locale('tr');
  static const Locale kurdishSorani = Locale('ckb');
  static const Locale enUS = Locale('en', 'US');

  static const List<Locale> supportedLocales = <Locale>[
    faIR,
    faAF,
    pashto,
    arabic,
    turkish,
    kurdishSorani,
    enUS,
  ];

  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
    AppLocalizations.delegate,
    CkbMaterialLocalizations.delegate,
    CkbCupertinoLocalizations.delegate,
    CkbWidgetsLocalizations.delegate,
    GlobalMaterialLocalizations.delegate,
    GlobalCupertinoLocalizations.delegate,
    GlobalWidgetsLocalizations.delegate,
  ];

  static const Set<String> _rtlLanguages = <String>{
    'fa',
    'ar',
    'ps',
    'ckb',
    'he',
    'ur',
  };

  static const Set<String> _arabicScriptLanguages = <String>{
    'fa',
    'ar',
    'ps',
    'ckb',
    'ur',
  };

  static String languageCodeOf(Locale locale) =>
      locale.languageCode.toLowerCase();

  static String languageFromName(String localeName) {
    final raw = localeName.trim().toLowerCase().replaceAll('_', '-');
    if (raw.isEmpty) return 'en';
    return raw.split('-').first;
  }

  static bool isRtl(Locale locale) =>
      _rtlLanguages.contains(languageCodeOf(locale));

  static bool isRtlName(String localeName) =>
      _rtlLanguages.contains(languageFromName(localeName));

  static bool usesArabicScript(Locale locale) =>
      _arabicScriptLanguages.contains(languageCodeOf(locale));

  static bool usesArabicScriptName(String localeName) =>
      _arabicScriptLanguages.contains(languageFromName(localeName));

  static bool isPersianFamily(Locale locale) => languageCodeOf(locale) == 'fa';

  static bool isPersianFamilyName(String localeName) =>
      languageFromName(localeName) == 'fa';

  static bool isDari(Locale locale) =>
      languageCodeOf(locale) == 'fa' &&
      (locale.countryCode ?? '').toUpperCase() == 'AF';

  static String toTag(Locale locale) {
    final country = locale.countryCode;
    if (country != null && country.isNotEmpty) {
      return '${locale.languageCode}-$country';
    }
    return locale.languageCode;
  }

  static String htmlLang(Locale locale) {
    if (isDari(locale)) return 'fa-AF';
    return languageCodeOf(locale);
  }

  /// مقدار ذخیره‌شده در prefs / localStorage و زبان پیش‌فرض سیستم.
  static String toStorageTag(Locale locale) {
    if (isDari(locale)) return 'fa-AF';
    if (languageCodeOf(locale) == 'fa') return 'fa-IR';
    if (languageCodeOf(locale) == 'en') return 'en-US';
    return languageCodeOf(locale);
  }

  /// کد کوتاه برای API (`fa`, `fa-AF`, `ps`, …).
  static String toApiCode(Locale locale) {
    if (isDari(locale)) return 'fa-AF';
    return languageCodeOf(locale);
  }

  static Locale parse(String? code, {Locale fallback = faIR}) {
    if (code == null) return fallback;
    final raw = code.trim();
    if (raw.isEmpty) return fallback;
    final normalized = raw.replaceAll('_', '-');
    final parts = normalized.split('-');
    final lang = parts.first.toLowerCase();
    final region = parts.length > 1 ? parts[1].toUpperCase() : '';

    switch (lang) {
      case 'fa':
      case 'prs':
        if (lang == 'prs' || region == 'AF') return faAF;
        return faIR;
      case 'ps':
        return pashto;
      case 'ar':
        return arabic;
      case 'tr':
        return turkish;
      case 'ckb':
        return kurdishSorani;
      case 'ku':
      case 'kmr':
        return kurdishSorani;
      case 'en':
        return enUS;
      default:
        return fallback;
    }
  }

  static Locale resolve(
    List<Locale>? deviceLocales,
    Iterable<Locale> supported,
  ) {
    final supportedList = supported.toList();
    if (deviceLocales == null || deviceLocales.isEmpty) {
      return supportedList.isNotEmpty ? supportedList.first : faIR;
    }
    for (final device in deviceLocales) {
      for (final item in supportedList) {
        if (item.languageCode == device.languageCode &&
            (item.countryCode ?? '') == (device.countryCode ?? '')) {
          return item;
        }
      }
      for (final item in supportedList) {
        if (item.languageCode == device.languageCode) return item;
      }
    }
    return supportedList.isNotEmpty ? supportedList.first : faIR;
  }

  static String nativeName(Locale locale) {
    if (isDari(locale)) return 'دری';
    switch (languageCodeOf(locale)) {
      case 'fa':
        return 'فارسی';
      case 'ps':
        return 'پښتو';
      case 'ar':
        return 'العربية';
      case 'tr':
        return 'Türkçe';
      case 'ckb':
        return 'کوردی';
      case 'en':
        return 'English';
      default:
        return toTag(locale);
    }
  }

  static String shortBadge(Locale locale) {
    if (isDari(locale)) return 'در';
    switch (languageCodeOf(locale)) {
      case 'fa':
        return 'فا';
      case 'ps':
        return 'PS';
      case 'ar':
        return 'ع';
      case 'tr':
        return 'TR';
      case 'ckb':
        return 'ک';
      case 'en':
        return 'EN';
      default:
        return languageCodeOf(locale).toUpperCase();
    }
  }

  static String displayName(AppLocalizations t, Locale locale) {
    if (isDari(locale)) return t.languageDariAfghanistan;
    switch (languageCodeOf(locale)) {
      case 'fa':
        return t.languagePersianIran;
      case 'ps':
        return t.languagePashto;
      case 'ar':
        return t.languageArabic;
      case 'tr':
        return t.languageTurkish;
      case 'ckb':
        return t.languageKurdishSorani;
      case 'en':
        return t.languageEnglish;
      default:
        return nativeName(locale);
    }
  }

  /// متن دوزبانهٔ قدیمی: دری/فارسی → فارسی، بقیه → انگلیسی.
  static String faOrEn(AppLocalizations t, String fa, String en) =>
      isPersianFamilyName(t.localeName) ? fa : en;
}
