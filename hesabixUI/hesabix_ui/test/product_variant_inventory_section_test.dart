import 'package:hesabix_ui/core/api_client.dart';
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/models/product_form_data.dart';
import 'package:hesabix_ui/services/errors/api_error.dart';
import 'package:hesabix_ui/services/product_variant_service.dart';
import 'package:hesabix_ui/widgets/product/product_variant_edit_dialog.dart';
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
          onChanged: (_) =>
              fail('Variant changes must not modify product form data'),
          service: service,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Finder _field(String key) => find.byKey(ValueKey(key));

AppLocalizations _labels(WidgetTester tester) => AppLocalizations.of(
  tester.element(find.byType(ProductVariantInventorySection)),
);

Future<void> _openEdit(WidgetTester tester) async {
  await tester.tap(find.byTooltip(_labels(tester).edit));
  await tester.pumpAndSettle();
}

Future<void> _save(WidgetTester tester) async {
  await tester.tap(find.text(_labels(tester).save));
  await tester.pumpAndSettle();
}

void main() {
  // Match the locale binding performed by the real application bootstrap.
  setUp(() => ApiClient.setCurrentLocale(const Locale('fa')));
  testWidgets('deactivation and reactivation display reloaded status', (
    tester,
  ) async {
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

  testWidgets('a rejected reactivation keeps the last confirmed status', (
    tester,
  ) async {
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

  testWidgets(
    'prefills and saves four fields with exact decimals and row version',
    (tester) async {
      final service = _Variants();
      await _mountSection(tester, service);
      await _openEdit(tester);
      for (final entry in {
        'code': 'BLUE',
        'barcode': '0780001',
        'purchase_price': '10.25',
        'sales_price': '0.00',
      }.entries) {
        expect(
          tester.widget<TextFormField>(_field(entry.key)).initialValue,
          entry.value,
        );
      }
      await tester.enterText(_field('code'), '  BLUE-EDIT  ');
      await tester.enterText(_field('barcode'), '0780003');
      await tester.enterText(_field('purchase_price'), '۰');
      await tester.enterText(_field('sales_price'), '۹۰۰۷۱۹۹۲۵۴۷۴۰۹٫۹۱');
      await _save(tester);
      expect(find.byType(ProductVariantEditDialog), findsNothing);
      expect(service.updates.single, {
        'code': 'BLUE-EDIT',
        'barcode': '0780003',
        'purchase_price': '0',
        'sales_price': '90071992547409.91',
        'row_version': 7,
      });
      expect(service.lists, 2);
      expect(find.textContaining('BLUE-EDIT'), findsOneWidget);
      await _openEdit(tester);
      expect(
        tester.widget<TextFormField>(_field('purchase_price')).initialValue,
        '0',
      );
      expect(
        tester.widget<TextFormField>(_field('sales_price')).initialValue,
        '90071992547409.91',
      );
      await tester.enterText(_field('purchase_price'), '');
      await _save(tester);
      expect(service.updates.last['purchase_price'], isNull);
      expect(service.updates.last['row_version'], 8);
    },
  );

  testWidgets(
    'does not round an amount that exceeds the stored decimal scale',
    (tester) async {
      final service = _Variants();
      await _mountSection(tester, service);
      await _openEdit(tester);
      await tester.enterText(_field('sales_price'), '12.345');
      await _save(tester);
      expect(service.updates, isEmpty);
      expect(find.text(_labels(tester).errorInvalidInput), findsOneWidget);
      expect(find.byType(ProductVariantEditDialog), findsOneWidget);
    },
  );

  for (final error in [
    const ApiErrorDetails(
      code: 'GENERAL_BARCODE_CONFLICTS_WITH_VARIANT',
      message: 'این بارکد متعلق به ترکیب دیگری است',
    ),
    const ApiErrorDetails(
      code: 'VARIANT_VERSION_CONFLICT',
      message: 'ترکیب توسط کاربر دیگری تغییر کرده است',
    ),
    const ApiErrorDetails(
      code: 'VALIDATION_ERROR',
      message: 'کد باید حداکثر ۶۴ نویسه باشد',
    ),
  ]) {
    testWidgets('shows the server error and keeps the form for ${error.code}', (
      tester,
    ) async {
      final service = _Variants()..rejection = error;
      await _mountSection(tester, service);
      await _openEdit(tester);
      await tester.enterText(_field('code'), 'UNSAVED');
      await _save(tester);
      expect(find.byType(ProductVariantEditDialog), findsOneWidget);
      expect(find.text(error.message!), findsOneWidget);
      expect(find.text('UNSAVED'), findsOneWidget);
      expect(service.row['code'], 'BLUE');
      expect(service.updates.single['row_version'], 7);
    });
  }
}
