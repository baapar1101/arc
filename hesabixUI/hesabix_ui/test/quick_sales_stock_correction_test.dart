import 'package:hesabix_ui/core/api_client.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/utils/quick_sales_stock_correction.dart';
import 'package:hesabix_ui/widgets/quick_sales/quick_sales_stock_count_dialog.dart';
import 'package:hesabix_ui/widgets/quick_sales/quick_sales_stock_shortage_dialog.dart';

const _rows = <Map<String, dynamic>>[
  {
    'product_id': 2,
    'product_name': 'پیراهن',
    'warehouse_id': 5,
    'warehouse_name': 'انبار',
    'variant_id': 10,
    'variant_title': 'آبی',
    'shortage_quantity': 1,
  },
  {
    'product_id': 2,
    'product_name': 'پیراهن',
    'warehouse_id': 5,
    'warehouse_name': 'انبار',
    'variant_id': 11,
    'variant_title': 'قرمز',
    'shortage_quantity': 1,
  },
];

void main() {
  // Match the locale binding performed by the real application bootstrap.
  setUp(() => ApiClient.setCurrentLocale(const Locale('fa')));
  test('both queue shortage codes expose rows without merging variants', () {
    for (final code in ['INSUFFICIENT_STOCK', 'VARIANT_INSUFFICIENT_STOCK']) {
      expect(quickSalesStockShortages(code, {'shortages': _rows}), _rows);
    }
    expect(
      quickSalesStockShortages('VARIANT_REQUIRED', {'shortages': _rows}),
      isEmpty,
    );
    expect(quickSalesStockShortages(null, null), isEmpty);
  });

  testWidgets('review displays two variants separately', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: QuickSalesStockShortageDialog(
          shortages: _rows,
          workflowEnabled: true,
          canOverride: false,
          canCorrect: true,
          onCancel: () {},
          onPark: () {},
          onOverride: () {},
          onCorrect: () {},
        ),
      ),
    );
    expect(find.text('پیراهن — آبی'), findsOneWidget);
    expect(find.text('پیراهن — قرمز'), findsOneWidget);
    expect(find.text('اصلاح موجودی'), findsOneWidget);
  });

  testWidgets(
    'physical count requires explicit confirmation and returns both identities',
    (tester) async {
      List<Map<String, dynamic>>? result;
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => Scaffold(
              body: TextButton(
                onPressed: () async {
                  result = await showDialog<List<Map<String, dynamic>>>(
                    context: context,
                    builder: (_) =>
                        const QuickSalesStockCountDialog(shortages: _rows),
                  );
                },
                child: const Text('بازکردن'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('بازکردن'));
      await tester.pumpAndSettle();
      final save = find.widgetWithText(FilledButton, 'تأیید و ثبت اصلاح');
      expect(tester.widget<FilledButton>(save).onPressed, isNull);
      await tester.tap(find.byType(Checkbox));
      await tester.pumpAndSettle();
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(result, isNull);
      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), '۱');
      await tester.enterText(fields.at(1), '۵');
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(result, [
        {
          'product_id': 2,
          'warehouse_id': 5,
          'variant_id': 10,
          'quantity': 1,
          'physical_count': '1',
        },
        {
          'product_id': 2,
          'warehouse_id': 5,
          'variant_id': 11,
          'quantity': 1,
          'physical_count': '5',
        },
      ]);
    },
  );
}
