import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

void main() {
  final fa = lookupAppLocalizations(const Locale('fa'));

  test('Jalali month keys keep Shamsi month names and year', () {
    expect(
      HesabixDateUtils.formatCalendarMonthKey('1405-09', true, l10n: fa),
      'آذر 1405',
    );
    expect(
      HesabixDateUtils.formatCalendarMonthKey('1405-10', true, l10n: fa),
      'دی 1405',
    );
  });

  test('Gregorian month keys are not labeled as the same Shamsi month number', () {
    expect(
      HesabixDateUtils.formatCalendarMonthKey('2026-12', true, l10n: fa),
      isNot('اسفند 2026'),
    );
    expect(
      HesabixDateUtils.formatCalendarMonthKey('2026-12', true, l10n: fa),
      'آذر 1405',
    );
  });

  test('Gregorian calendar keeps English month names', () {
    expect(
      HesabixDateUtils.formatCalendarMonthKey('2026-12', false, l10n: fa),
      'December 2026',
    );
  });
}
