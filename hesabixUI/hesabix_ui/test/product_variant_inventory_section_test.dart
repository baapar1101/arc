import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/models/product_form_data.dart';
import 'package:hesabix_ui/services/errors/api_error.dart';
import 'package:hesabix_ui/services/product_variant_service.dart';
import 'package:hesabix_ui/widgets/product/product_variant_inventory_section.dart';

class _Variants extends Fake implements ProductVariantService {
  final row = <String, dynamic>{
    'id': 31,
    'is_active': true,
    'row_version': 7,
    'code': 'BLUE',
    'barcode': '0780001',
    'purchase_price': '10.25',
    'sales_price': '0.00',
    'display_title': 'آبی',
  };
  final updates = <Map<String, dynamic>>[];
  ApiErrorDetails? rejection;
  Completer<void>? reload;
  int lists = 0;
  int deactivations = 0;

  @override
  Future<List<Map<String, dynamic>>> listVariants({
    required int businessId,
    required int productId,
  }) async {
    expect((businessId, productId), (7, 16));
    lists++;
    await reload?.future;
    return [Map.of(row)];
  }

  @override
  Future<Map<String, dynamic>> deactivateVariant({
    required int businessId,
    required int productId,
    required int variantId,
  }) async {
    expect((businessId, productId, variantId), (7, 16, 31));
    deactivations++;
    row['is_active'] = false;
    row['row_version'] = (row['row_version'] as int) + 1;
    return Map.of(row);
  }

  @override
  Future<Map<String, dynamic>> updateVariant({
    required int businessId,
    required int productId,
    required int variantId,
    required Map<String, dynamic> payload,
  }) async {
    expect((businessId, productId, variantId), (7, 16, 31));
    updates.add(Map.of(payload));
    if (rejection case final error?) throw error;
    row.addAll(payload);
    row['row_version'] = (row['row_version'] as int) + 1;
    return Map.of(row);
  }
}

Future<void> _mountSection(WidgetTester tester, _Variants service) async {
  await tester.binding.setSurfaceSize(const Size(1200, 800));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(
    MaterialApp(
      locale: const Locale('fa'),
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      home: Scaffold(
        body: ProductVariantInventorySection(
          businessId: 7,
          productId: 16,
          formData: ProductFormData(
            selectedAttributeIds: {1},
            inventoryDimensionAttributeIds: {1},
          ),
          attributes: const [
            {'id': 1, 'title': 'رنگ', 'data_type': 'select'},
          ],
          onChanged: (_) => fail('Variant changes must not modify product form data'),
          service: service,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('deactivation and reactivation display reloaded status', (tester) async {
    final service = _Variants();
    await _mountSection(tester, service);
    await tester.tap(find.text('غیرفعال‌سازی'));
    await tester.pumpAndSettle();
    expect(service.deactivations, 1);
    expect(service.lists, 2);
    expect(find.textContaining('غیرفعال ·'), findsOneWidget);
    service.reload = Completer<void>();
    await tester.tap(find.text('فعال‌سازی'));
    await tester.pump();
    expect(find.textContaining('غیرفعال ·'), findsOneWidget);
    service.reload!.complete();
    await tester.pumpAndSettle();
    expect(service.updates.single, {'is_active': true, 'row_version': 8});
    expect(service.lists, 3);
    expect(find.textContaining('فعال ·'), findsOneWidget);
    expect(find.text('غیرفعال‌سازی'), findsOneWidget);
  });

  testWidgets('a rejected reactivation keeps the last confirmed status', (tester) async {
    final service = _Variants()
      ..row['is_active'] = false
      ..rejection = ApiErrorDetails(
        code: 'VARIANT_VERSION_CONFLICT',
        message: 'ترکیب توسط کاربر دیگری تغییر کرده است',
      );
    await _mountSection(tester, service);
    await tester.tap(find.text('فعال‌سازی'));
    await tester.pumpAndSettle();
    expect(find.text('ترکیب توسط کاربر دیگری تغییر کرده است'), findsOneWidget);
    expect(find.textContaining('غیرفعال ·'), findsOneWidget);
    expect(find.text('فعال‌سازی'), findsOneWidget);
    expect(service.lists, 2);
  });
}
