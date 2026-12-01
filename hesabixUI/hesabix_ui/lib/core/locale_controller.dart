import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../utils/web/loader_prefs_sync.dart';
import 'locale_support.dart';

class LocaleController extends ChangeNotifier {
  static const String _prefsKey = 'app_locale_code';

  Locale _locale;
  Locale get locale => _locale;

  LocaleController._(this._locale);

  static const Locale faIR = AppLocale.faIR;
  static const Locale faAF = AppLocale.faAF;
  static const Locale enUS = AppLocale.enUS;
  static const List<Locale> supportedLocales = AppLocale.supportedLocales;

  static Future<LocaleController> load() async {
    final prefs = await SharedPreferences.getInstance();
    final code = prefs.getString(_prefsKey);
    final initial = AppLocale.parse(code);
    syncLoaderLocale(initial);
    return LocaleController._(initial);
  }

  Future<void> setLocale(Locale locale) async {
    final resolved = AppLocale.parse(AppLocale.toStorageTag(locale));
    if (_locale == resolved) return;
    _locale = resolved;
    syncLoaderLocale(resolved);
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefsKey, AppLocale.toStorageTag(resolved));
  }
}
