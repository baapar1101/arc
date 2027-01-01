import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/locale_support.dart';

void main() {
  test('parse distinguishes Dari from Iranian Persian', () {
    expect(AppLocale.parse('fa'), AppLocale.faIR);
    expect(AppLocale.parse('fa-IR'), AppLocale.faIR);
    expect(AppLocale.parse('fa-AF'), AppLocale.faAF);
    expect(AppLocale.parse('fa_AF'), AppLocale.faAF);
    expect(AppLocale.parse('prs'), AppLocale.faAF);
  });

  test('script and direction groups', () {
    expect(AppLocale.isRtl(AppLocale.faAF), isTrue);
    expect(AppLocale.isRtl(AppLocale.pashto), isTrue);
    expect(AppLocale.isRtl(AppLocale.arabic), isTrue);
    expect(AppLocale.isRtl(AppLocale.kurdishSorani), isTrue);
    expect(AppLocale.isRtl(AppLocale.turkish), isFalse);
    expect(AppLocale.isRtl(AppLocale.enUS), isFalse);
    expect(AppLocale.usesArabicScript(AppLocale.pashto), isTrue);
    expect(AppLocale.usesArabicScript(AppLocale.turkish), isFalse);
    expect(AppLocale.isPersianFamily(AppLocale.faAF), isTrue);
    expect(AppLocale.isDari(AppLocale.faAF), isTrue);
    expect(AppLocale.isDari(AppLocale.faIR), isFalse);
  });

  test('api and storage tags', () {
    expect(AppLocale.toApiCode(AppLocale.faAF), 'fa-AF');
    expect(AppLocale.toApiCode(AppLocale.faIR), 'fa');
    expect(AppLocale.toApiCode(AppLocale.pashto), 'ps');
    expect(AppLocale.toStorageTag(AppLocale.faAF), 'fa-AF');
  });

  test('supported list includes new locales', () {
    expect(
      AppLocale.supportedLocales,
      containsAll(<Locale>[
        AppLocale.faIR,
        AppLocale.faAF,
        AppLocale.pashto,
        AppLocale.arabic,
        AppLocale.turkish,
        AppLocale.kurdishSorani,
        AppLocale.enUS,
      ]),
    );
  });
}
