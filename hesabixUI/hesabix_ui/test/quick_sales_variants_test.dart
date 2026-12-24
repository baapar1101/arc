import 'package:dio/dio.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/models/invoice_line_item.dart';
import 'package:hesabix_ui/services/quick_sales_service.dart';
import 'package:hesabix_ui/utils/quick_sales_variants.dart';
import 'package:hesabix_ui/widgets/quick_sales/quick_sales_variant_picker.dart';

const _blue = {
  'id': 31,
  'name': 'تی‌شرت',
  'variant_id': 11,
  'variant_title': 'آبی',
};
const _red = {
  'id': 31,
  'name': 'تی‌شرت',
  'variant_id': 12,
  'variant_title': 'قرمز',
};

class _LookupApi implements ApiClient {
  final tokens = <String>[];

  @override
  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
  }) async {
    expect(path, '/api/v1/businesses/7/quick-sales/variant-lookup');
    final token = query?['token'] as String;
    tokens.add(token);
    final matches = switch (token) {
      'BLUE' || '111000' => [_blue],
      'AMBIGUOUS' => [_blue, _red],
      _ => <Map<String, dynamic>>[],
    };
    return Response<T>(
      requestOptions: RequestOptions(path: path),
      data: <String, dynamic>{'data': matches} as T,
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('typed code and barcode use the same exact variant lookup', () async {
    final api = _LookupApi();
    final service = QuickSalesService(apiClient: api);
    for (final token in ['BLUE', '111000']) {
      final matches = await service.lookupVariantToken(
        businessId: 7,
        token: token,
      );
      expect(matches.single['variant_id'], 11);
      expect(matches.single['_quick_sale_exact'], true);
      expect(quickSaleLookupLabel(matches.single), 'تی‌شرت — آبی');
    }
    expect(
      await service.lookupVariantToken(businessId: 7, token: 'SHIRT'),
      isEmpty,
    );
    expect(api.tokens, ['BLUE', '111000', 'SHIRT']);
  });

  testWidgets('ambiguous matches require a choice and display both labels', (
    tester,
  ) async {
    final service = QuickSalesService(apiClient: _LookupApi());
    final matches = await service.lookupVariantToken(
      businessId: 7,
      token: 'AMBIGUOUS',
    );
    Map<String, dynamic>? selected;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                selected = await showDialog<Map<String, dynamic>>(
                  context: context,
                  builder: (_) => QuickSalesVariantPicker(
                    title: 'انتخاب ترکیب',
                    matches: matches,
                  ),
                );
              },
              child: const Text('عرضه'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('عرضه'));
    await tester.pumpAndSettle();
    expect(selected, isNull);
    expect(find.text('تی‌شرت — آبی'), findsOneWidget);
    await tester.tap(find.text('تی‌شرت — قرمز'));
    await tester.pumpAndSettle();
    expect(selected?['variant_id'], 12);
  });

  testWidgets('parent lookup still asks when only one combination is active', (
    tester,
  ) async {
    Map<String, dynamic>? selected;
    final choice = {'variant_id': 11, 'variant_title': 'آبی'};
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                selected = await showDialog<Map<String, dynamic>>(
                  context: context,
                  builder: (_) => QuickSalesVariantPicker(
                    title: 'انتخاب ترکیب',
                    matches: [choice],
                  ),
                );
              },
              child: const Text('تی‌شرت'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('تی‌شرت'));
    await tester.pumpAndSettle();
    expect(selected, isNull);
    await tester.tap(find.text('آبی'));
    await tester.pumpAndSettle();
    expect(selected, choice);
  });

  test(
    'cart distinguishes variants and allocates the updated line quantity',
    () {
      final blue = InvoiceLineItem(
        productId: 31,
        productName: 'تی‌شرت',
        warehouseId: 9,
        unitPrice: 300,
        extraInfo: {'variant_id': 11, 'quick_sale_variant_title': 'آبی'},
      );
      final red = blue.copyWith(
        extraInfo: {'variant_id': 12, 'quick_sale_variant_title': 'قرمز'},
      );
      expect(quickSaleSameVariantLine(blue, red), isFalse);
      expect(
        quickSaleSameVariantLine(blue, blue.copyWith(unitPrice: 250)),
        isFalse,
      );
      expect(
        quickSaleSameVariantLine(blue, blue.copyWith(warehouseId: 8)),
        isFalse,
      );
      expect(
        quickSaleSameVariantLine(blue, blue.copyWith(quantity: 2)),
        isTrue,
      );
      expect(quickSaleCartLabel(blue), 'تی‌شرت — آبی');
      expect(quickSaleVariantAllocations(blue.copyWith(quantity: 2)), [
        {'variant_id': 11, 'quantity': 2},
      ]);
      expect(quickSaleVariantAllocations(blue.copyWith(quantity: 4)), [
        {'variant_id': 11, 'quantity': 4},
      ]);
      expect(
        quickSaleVariantAllocations(InvoiceLineItem(productId: 30)),
        isEmpty,
      );
      expect(
        quickSaleVariantAllocations(
          InvoiceLineItem(productId: 30, extraInfo: {'instance_id': 70}),
        ),
        isEmpty,
      );
    },
  );
}
