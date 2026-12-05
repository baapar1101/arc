import 'dart:ui';

import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';

List<String> _ones(AppLocalizations l10n) => [
      '',
      l10n.atwOne,
      l10n.atwTwo,
      l10n.atwThree,
      l10n.atwFour,
      l10n.atwFive,
      l10n.atwSix,
      l10n.atwSeven,
      l10n.atwEight,
      l10n.atwNine,
    ];

List<String> _teens(AppLocalizations l10n) => [
      l10n.atwTen,
      l10n.atwEleven,
      l10n.atwTwelve,
      l10n.atwThirteen,
      l10n.atwFourteen,
      l10n.atwFifteen,
      l10n.atwSixteen,
      l10n.atwSeventeen,
      l10n.atwEighteen,
      l10n.atwNineteen,
    ];

List<String> _tens(AppLocalizations l10n) => [
      '',
      '',
      l10n.atwTwenty,
      l10n.atwThirty,
      l10n.atwForty,
      l10n.atwFifty,
      l10n.atwSixty,
      l10n.atwSeventy,
      l10n.atwEighty,
      l10n.atwNinety,
    ];

List<String> _hundredsFa(AppLocalizations l10n) => [
      '',
      l10n.atwH1,
      l10n.atwH2,
      l10n.atwH3,
      l10n.atwH4,
      l10n.atwH5,
      l10n.atwH6,
      l10n.atwH7,
      l10n.atwH8,
      l10n.atwH9,
    ];

List<String> _scales(AppLocalizations l10n) => [
      '',
      l10n.atwScale1,
      l10n.atwScale2,
      l10n.atwScale3,
      l10n.atwScale4,
      l10n.atwScale5,
      l10n.atwScale6,
      l10n.atwScale7,
      l10n.atwScale8,
    ];

bool _persianFamily(Locale locale) => locale.languageCode.toLowerCase() == 'fa';

String _persianUnder100(AppLocalizations l10n, int n) {
  assert(n >= 0 && n < 100);
  if (n < 10) return _ones(l10n)[n];
  if (n < 20) return _teens(l10n)[n - 10];
  final t = n ~/ 10;
  final u = n % 10;
  if (u == 0) return _tens(l10n)[t];
  return '${_tens(l10n)[t]} ${l10n.atwAnd} ${_ones(l10n)[u]}';
}

String _persianUnder1000(AppLocalizations l10n, int n) {
  assert(n >= 0 && n < 1000);
  if (n == 0) return '';
  final h = n ~/ 100;
  final rem = n % 100;
  final parts = <String>[];
  if (h > 0) {
    parts.add(_hundredsFa(l10n)[h]);
  }
  if (rem == 0) {
    return parts.join(' ${l10n.atwAnd} ');
  }
  parts.add(_persianUnder100(l10n, rem));
  return parts.join(' ${l10n.atwAnd} ');
}

String _englishUnder100(AppLocalizations l10n, int n) {
  assert(n >= 0 && n < 100);
  if (n < 10) return _ones(l10n)[n];
  if (n < 20) return _teens(l10n)[n - 10];
  final t = n ~/ 10;
  final u = n % 10;
  if (u == 0) return _tens(l10n)[t];
  return '${_tens(l10n)[t]}-${_ones(l10n)[u]}';
}

String _englishUnder1000(AppLocalizations l10n, int n) {
  assert(n >= 0 && n < 1000);
  if (n == 0) return '';
  final h = n ~/ 100;
  final rem = n % 100;
  final parts = <String>[];
  if (h > 0) {
    parts.add('${_ones(l10n)[h]} ${l10n.atwHundred}');
  }
  if (rem == 0) {
    return parts.join(' ');
  }
  parts.add(_englishUnder100(l10n, rem));
  return parts.join(' ');
}

String _integerToPersianWords(AppLocalizations l10n, BigInt n) {
  if (n == BigInt.zero) return l10n.atwZero;
  if (n < BigInt.zero) {
    return '${l10n.atwNegative} ${_integerToPersianWords(l10n, -n)}';
  }
  final groups = <int>[];
  var x = n;
  while (x > BigInt.zero) {
    groups.add((x % BigInt.from(1000)).toInt());
    x ~/= BigInt.from(1000);
  }
  final parts = <String>[];
  final scales = _scales(l10n);
  for (var i = groups.length - 1; i >= 0; i--) {
    final t = groups[i];
    if (t == 0) continue;
    final w = _persianUnder1000(l10n, t);
    final scale = i < scales.length ? scales[i] : '';
    if (scale.isEmpty) {
      parts.add(w);
    } else {
      parts.add('$w $scale');
    }
  }
  return parts.join(' ${l10n.atwAnd} ');
}

String _integerToEnglishWords(AppLocalizations l10n, BigInt n) {
  if (n == BigInt.zero) return l10n.atwZero;
  if (n < BigInt.zero) {
    return '${l10n.atwNegative} ${_integerToEnglishWords(l10n, -n)}';
  }
  final groups = <int>[];
  var x = n;
  while (x > BigInt.zero) {
    groups.add((x % BigInt.from(1000)).toInt());
    x ~/= BigInt.from(1000);
  }
  final parts = <String>[];
  final scales = _scales(l10n);
  for (var i = groups.length - 1; i >= 0; i--) {
    final t = groups[i];
    if (t == 0) continue;
    final w = _englishUnder1000(l10n, t);
    final scale = i < scales.length ? scales[i] : '';
    if (scale.isEmpty) {
      parts.add(w);
    } else {
      parts.add('$w $scale');
    }
  }
  return parts.join(', ');
}

({BigInt integer, int cents})? _parseAmountParts(String raw) {
  var s = toEnglishDigits(raw).replaceAll(',', '').trim();
  if (s.isEmpty) return null;

  var negative = false;
  if (s.startsWith('-')) {
    negative = true;
    s = s.substring(1).trim();
  }
  if (s.isEmpty) return null;

  final dot = s.indexOf('.');
  var intStr = dot == -1 ? s : s.substring(0, dot);
  var fracStr = dot == -1 ? '' : s.substring(dot + 1);

  intStr = intStr.replaceAll(RegExp(r'^0+(?=\d)'), '');
  if (intStr.isEmpty && (dot == -1 || fracStr.isEmpty)) {
    intStr = '0';
  }
  if (intStr.isEmpty && fracStr.isNotEmpty) {
    intStr = '0';
  }

  fracStr = fracStr.replaceAll(RegExp(r'[^\d]'), '');
  var cents = 0;
  if (fracStr.isNotEmpty) {
    if (fracStr.length == 1) {
      cents = (int.tryParse(fracStr) ?? 0) * 10;
    } else {
      cents = int.tryParse(fracStr.substring(0, 2)) ?? 0;
    }
  }

  final bi = BigInt.tryParse(intStr);
  if (bi == null) return null;

  return (integer: negative ? -bi : bi, cents: cents);
}

/// تبدیل متن فیلد مبلغ به جملهٔ قابل نمایش در tooltip؛ در صورت نامعتبر بودن ورودی `null`.
String? amountFormattedInputToWords(
  String input, {
  required AppLocalizations l10n,
  required Locale locale,
  required String currencyUnit,
}) {
  final parsed = _parseAmountParts(input);
  if (parsed == null) return null;

  final trimmedUnit = currencyUnit.trim();
  final unitSuffix = trimmedUnit.isEmpty ? '' : ' $trimmedUnit';
  final persian = _persianFamily(locale);

  var absInt = parsed.integer.abs();
  final signNegative = parsed.integer < BigInt.zero;

  String core;
  if (persian) {
    core = _integerToPersianWords(l10n, absInt);
    if (parsed.cents > 0) {
      final frac = _persianUnder100(l10n, parsed.cents);
      core = '$core ${l10n.atwAnd} $frac ${l10n.atwHundredths}';
    }
  } else {
    core = _integerToEnglishWords(l10n, absInt);
    if (parsed.cents > 0) {
      final frac = _englishUnder100(l10n, parsed.cents);
      core = '$core ${l10n.atwAnd} $frac ${l10n.atwHundredths}';
    }
  }

  if (signNegative) {
    core = '${l10n.atwNegative} $core';
  }

  if (unitSuffix.isEmpty) return core;
  return '$core$unitSuffix';
}
