import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:material_ui/material_ui.dart';

/// Flutter هنوز Material/Cupertino/Widgets را برای `ckb` ندارد.
/// از ترجمهٔ فارسی (RTL، اسکریپت عربی) به‌عنوان fallback ویجت‌های سیستم استفاده می‌کنیم.
const Locale _ckbFallback = Locale('fa');

bool _isCkb(Locale locale) => locale.languageCode.toLowerCase() == 'ckb';

class CkbMaterialLocalizations extends LocalizationsDelegate<MaterialLocalizations> {
  const CkbMaterialLocalizations();

  static const LocalizationsDelegate<MaterialLocalizations> delegate =
      CkbMaterialLocalizations();

  @override
  bool isSupported(Locale locale) => _isCkb(locale);

  @override
  Future<MaterialLocalizations> load(Locale locale) =>
      GlobalMaterialLocalizations.delegate.load(_ckbFallback);

  @override
  bool shouldReload(covariant LocalizationsDelegate<MaterialLocalizations> old) =>
      false;
}

class CkbCupertinoLocalizations
    extends LocalizationsDelegate<CupertinoLocalizations> {
  const CkbCupertinoLocalizations();

  static const LocalizationsDelegate<CupertinoLocalizations> delegate =
      CkbCupertinoLocalizations();

  @override
  bool isSupported(Locale locale) => _isCkb(locale);

  @override
  Future<CupertinoLocalizations> load(Locale locale) =>
      GlobalCupertinoLocalizations.delegate.load(_ckbFallback);

  @override
  bool shouldReload(covariant LocalizationsDelegate<CupertinoLocalizations> old) =>
      false;
}

class CkbWidgetsLocalizations extends LocalizationsDelegate<WidgetsLocalizations> {
  const CkbWidgetsLocalizations();

  static const LocalizationsDelegate<WidgetsLocalizations> delegate =
      CkbWidgetsLocalizations();

  @override
  bool isSupported(Locale locale) => _isCkb(locale);

  @override
  Future<WidgetsLocalizations> load(Locale locale) =>
      GlobalWidgetsLocalizations.delegate.load(_ckbFallback);

  @override
  bool shouldReload(covariant LocalizationsDelegate<WidgetsLocalizations> old) =>
      false;
}
