import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/utils/currency_display_utils.dart';

void main() {
  final l10n = lookupAppLocalizations(const Locale('fa'));

  test('personBalanceStatusCode maps بالانس to settled', () {
    expect(personBalanceStatusCode('بالانس'), 'settled');
    expect(personBalanceStatusCode('بدهکار'), 'debtor');
    expect(personBalanceStatusCode('بستانکار'), 'creditor');
  });

  test('personBalanceStatusLabel uses l10n', () {
    expect(personBalanceStatusLabel('بالانس', l10n), l10n.personStatusSettled);
    expect(personBalanceStatusLabel('بدهکار', l10n), l10n.debit);
    expect(personBalanceStatusLabel('بستانکار', l10n), l10n.credit);
  });

  test('formatPersonNetBalanceDisplay uses absolute amount with status', () {
    expect(
      formatPersonNetBalanceDisplay(balance: -10000000, l10n: l10n, status: 'بدهکار', unit: 'ریال'),
      '10,000,000 ریال — ${l10n.debit}',
    );
    expect(
      formatPersonNetBalanceDisplay(balance: 5000000, l10n: l10n, status: 'بستانکار', unit: 'ریال'),
      '5,000,000 ریال — ${l10n.credit}',
    );
  });

  test('formatPersonCurrencyBalanceLine hides minus sign for debtor FX balance', () {
    final line = formatPersonCurrencyBalanceLine(
      balance: -100,
      currencyUnit: r'$',
      status: 'بدهکار',
      l10n: l10n,
      baseEquivalent: -160000000,
      baseUnit: 'ریال',
      isBaseCurrency: false,
      balanceDecimalPlaces: 2,
      baseDecimalPlaces: 0,
    );
    expect(line.contains('-'), isFalse);
    expect(line, contains(l10n.debit));
    expect(line, contains('100'));
    expect(line, contains('160,000,000'));
  });

  test('formatPersonRunningBalanceDisplay labels negative as debtor', () {
    expect(
      formatPersonRunningBalanceDisplay(runningBalance: -2500, l10n: l10n, unit: 'ریال'),
      '2,500 ریال — ${l10n.debit}',
    );
    expect(
      formatPersonRunningBalanceDisplay(runningBalance: 0, l10n: l10n),
      '0 — ${l10n.personStatusSettled}',
    );
  });
}
