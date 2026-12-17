import 'package:flutter/widgets.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:shared_preferences/shared_preferences.dart';

const Locale defaultAppLocale = Locale('fa');
const String _localePreferenceKey = 'app_locale';

Locale localeFromCode(String? code) {
  if (code == null || code.isEmpty) {
    return defaultAppLocale;
  }
  for (final locale in AppLocalizations.supportedLocales) {
    if (locale.languageCode == code) {
      return locale;
    }
  }
  return defaultAppLocale;
}

class LocaleController extends ChangeNotifier {
  LocaleController({Locale? initial}) : _locale = initial ?? defaultAppLocale;

  Locale _locale;

  Locale get locale => _locale;

  Future<void> load() async {
    final preferences = await SharedPreferences.getInstance();
    _locale = localeFromCode(preferences.getString(_localePreferenceKey));
    notifyListeners();
  }

  Future<void> setLocale(Locale locale) async {
    if (!AppLocalizations.supportedLocales.contains(locale)) {
      return;
    }
    if (_locale == locale) {
      return;
    }
    _locale = locale;
    notifyListeners();
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(_localePreferenceKey, locale.languageCode);
  }
}
