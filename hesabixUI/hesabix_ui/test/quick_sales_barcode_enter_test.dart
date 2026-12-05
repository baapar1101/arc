import 'package:hesabix_ui/core/api_client.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/models/invoice_line_item.dart';
import 'package:hesabix_ui/models/quick_sales_parked_sale.dart';
import 'package:hesabix_ui/pages/business/quick_sales_page.dart';
import 'package:hesabix_ui/utils/quick_sales_variants.dart';
import 'package:hesabix_ui/widgets/quick_sales/quick_sales_variant_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';

const _business = 7;
const _shirt = {
  'id': 16,
  'code': '30016',
  'name': 'پیراهن آزمایشی',
  'variant_mode': 'inventory',
  'base_sales_price': 300,
};
const _nearby = {'id': 53, 'code': '530016', 'name': 'نتیجهٔ جزئی اول'};
const _other = {'id': 63, 'code': '630016', 'name': 'نتیجهٔ جزئی دوم'};
const _ordinary = {
  'id': 52,
  'code': '520097',
  'name': 'کالای عادی آزمایشی',
  'variant_mode': 'none',
  'base_sales_price': 300,
};
const _blue = {..._shirt, 'variant_id': 131, 'variant_title': 'آبی'};

class _SalesAuth extends AuthStore {
  @override
  bool canAccessInvoiceType(
    String invoiceTypeValue, {
    String action = 'view',
  }) => true;
}

class _ResponseHeaders extends Fake implements HttpHeaders {
  @override
  void forEach(void Function(String, List<String>) action) => action(
    HttpHeaders.contentTypeHeader,
    ['application/json; charset=utf-8'],
  );
}

class _RequestHeaders extends Fake implements HttpHeaders {
  @override
  void set(String name, Object value, {bool preserveHeaderCase = false}) {}
}

class _Response extends Fake implements HttpClientResponse {
  _Response(this.data);
  final Object data;

  @override
  final HttpHeaders headers = _ResponseHeaders();
  @override
  int get statusCode => 200;
  @override
  bool get isRedirect => false;
  @override
  List<RedirectInfo> get redirects => const [];
  @override
  String get reasonPhrase => 'OK';
  @override
  Stream<R> cast<R>() => Stream<List<int>>.value(
    utf8.encode(jsonEncode({'data': data})),
  ).cast<R>();
}

class _Request extends Fake implements HttpClientRequest {
  _Request(this.respond);
  final FutureOr<Object> Function(Map<String, dynamic>) respond;
  final _bytes = <int>[];
  @override
  final HttpHeaders headers = _RequestHeaders();
  @override
  set followRedirects(bool value) {}
  @override
  set maxRedirects(int value) {}
  @override
  set persistentConnection(bool value) {}
  @override
  Future<void> addStream(Stream<List<int>> stream) async {
    await for (final bytes in stream) {
      _bytes.addAll(bytes);
    }
  }

  @override
  Future<HttpClientResponse> close() async => _Response(
    await respond(
      _bytes.isEmpty
          ? const {}
          : jsonDecode(utf8.decode(_bytes)) as Map<String, dynamic>,
    ),
  );
}

class _Catalog extends Fake implements HttpClient {
  final submitTokens = <String>[];
  Completer<Object>? pendingSuggestions;
  Completer<Object>? pendingExact;
  int delayedSuggestionRequests = 0;

  @override
  set idleTimeout(Duration value) {}
  @override
  set connectionTimeout(Duration? value) {}
  @override
  Future<HttpClientRequest> openUrl(String method, Uri url) async =>
      _Request((body) => _reply(url, body));

  FutureOr<Object> _reply(Uri url, Map<String, dynamic> body) {
    final last = url.pathSegments.last;
    if (last == 'variant-lookup') {
      final token = url.queryParameters['token'];
      final submitted = url.queryParameters['include_products'] == 'true';
      if (submitted) submitTokens.add(token!);
      return switch (token) {
        '30016' when submitted => [_shirt],
        '520097' when submitted => pendingExact?.future ?? [_ordinary],
        'BLUE' || '978550000005' => [_blue],
        'OVERLAP' => [_blue, _ordinary],
        _ => const [],
      };
    }
    if (last == 'search' && url.path.contains('/products/')) {
      if (body['search'] == '30016' &&
          body['take'] == 20 &&
          pendingSuggestions != null) {
        delayedSuggestionRequests++;
        return pendingSuggestions!.future;
      }
      return {
        'items': switch (body['search']) {
          '30016' => [_nearby, _other, _shirt],
          '520097' => [_ordinary],
          _ => const [],
        },
      };
    }
    return switch (last) {
      'settings' => {
        'show_inventory': false,
        'default_warehouse_id': 9,
        'default_currency_id': 1,
        'auto_create_payment_document': false,
      },
      'anonymous-customer' => {'id': 99, 'name': 'مشتری آزمایشی'},
      'search-by-code' => const <String, dynamic>{},
      '16' => _shirt,
      '52' => _ordinary,
      '53' => {..._nearby, 'variant_mode': 'none'},
      '63' => {..._other, 'variant_mode': 'none'},
      'variants' => const [
        {'id': 131, 'is_active': true, 'display_title': 'آبی'},
        {'id': 132, 'is_active': true, 'display_title': 'قرمز'},
      ],
      'jobs' || 'gateways' || 'currencies' || 'warehouses' => const [],
      _ => const <String, dynamic>{},
    };
  }
}

Finder get _search => find.byWidgetPredicate(
  (widget) =>
      widget is TextField &&
      widget.decoration?.labelText == 'بارکد / کد / نام محصول',
);

Future<void> _openPage(WidgetTester tester) async {
  SharedPreferences.setMockInitialValues({});
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(1440, 1000);
  addTearDown(tester.view.resetDevicePixelRatio);
  addTearDown(tester.view.resetPhysicalSize);
  await tester.pumpWidget(
    MaterialApp(
      locale: const Locale('fa'),
      theme: ThemeData(
        colorScheme: const ColorScheme.light(
          surfaceContainerHighest: Colors.transparent,
        ),
      ),
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      home: QuickSalesPage(
        businessId: _business,
        authStore: _SalesAuth(),
        calendarController: CalendarController.forTest(),
      ),
    ),
  );
  await tester.pumpAndSettle();
  expect(_search, findsOneWidget);
}

Future<void> _enter(WidgetTester tester) =>
    tester.testTextInput.receiveAction(TextInputAction.done);

Future<void> _pumpPicker(WidgetTester tester) async {
  // The search stays busy while its modal choice is open.
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 300));
}

Future<List<InvoiceLineItem>> _cart(WidgetTester tester) async {
  await tester.pump(const Duration(milliseconds: 450));
  final store = (await QuickSalesParkedSalesStorage.load(_business, 0))!;
  return store.sales.singleWhere((sale) => sale.id == store.activeId).cartItems;
}

void main() {
  // Match the locale binding performed by the real application bootstrap.
  setUp(() => ApiClient.setCurrentLocale(const Locale('fa')));
  for (final suggestionsLoaded in [false, true]) {
    testWidgets(
      'exact parent code wins on Enter (loaded: $suggestionsLoaded)',
      (tester) async {
        await HttpOverrides.runZoned(() async {
          await _openPage(tester);
          await tester.enterText(_search, '30016');
          if (suggestionsLoaded) {
            await tester.pump(const Duration(milliseconds: 250));
            await tester.pumpAndSettle();
            expect(find.text('نتیجهٔ جزئی اول'), findsOneWidget);
          }
          await _enter(tester);
          await _pumpPicker(tester);
          expect(find.byType(QuickSalesVariantPicker), findsOneWidget);
          await tester.tap(find.text('آبی'));
          await tester.pumpAndSettle();
          expect(find.text('پیراهن آزمایشی — آبی'), findsOneWidget);
          final line = (await _cart(tester)).single;
          expect(line.productId, 16);
          expect(quickSaleVariantAllocations(line), [
            {'variant_id': 131, 'quantity': 1},
          ]);
        }, createHttpClient: (_) => _Catalog());
      },
    );
  }

  testWidgets('keyboard navigation selects the explicitly highlighted row', (
    tester,
  ) async {
    final catalog = _Catalog();
    await HttpOverrides.runZoned(() async {
      await _openPage(tester);
      await tester.enterText(_search, '30016');
      await tester.pump(const Duration(milliseconds: 250));
      await tester.pumpAndSettle();
      tester.testTextInput.updateEditingValue(
        const TextEditingValue(
          text: '30016',
          selection: TextSelection.collapsed(offset: 5),
        ),
      );
      await tester.pump();
      await tester.sendKeyEvent(LogicalKeyboardKey.arrowDown);
      await _enter(tester);
      await tester.pumpAndSettle();
      expect(find.byType(QuickSalesVariantPicker), findsNothing);
      expect((await _cart(tester)).single.productId, 53);
      expect(catalog.submitTokens, isEmpty);
    }, createHttpClient: (_) => catalog);
  });

  testWidgets('variant code and barcode both add the exact blue variant', (
    tester,
  ) async {
    await HttpOverrides.runZoned(() async {
      await _openPage(tester);
      for (final input in ['BLUE', '978550000005']) {
        await tester.enterText(_search, input);
        await _enter(tester);
        await tester.pumpAndSettle();
      }
      expect(find.byType(QuickSalesVariantPicker), findsNothing);
      expect(find.text('پیراهن آزمایشی — آبی'), findsOneWidget);
      expect(quickSaleVariantAllocations((await _cart(tester)).single), [
        {'variant_id': 131, 'quantity': 2},
      ]);
    }, createHttpClient: (_) => _Catalog());
  });

  testWidgets(
    'several exact matches need an explicit choice even on fast Enter',
    (tester) async {
      await HttpOverrides.runZoned(() async {
        await _openPage(tester);
        await tester.enterText(_search, 'OVERLAP');
        await _enter(tester);
        await _pumpPicker(tester);
        final picker = find.byType(QuickSalesVariantPicker);
        expect(picker, findsOneWidget);
        expect((await _cart(tester)), isEmpty);
        await tester.tap(
          find.descendant(
            of: picker,
            matching: find.text('کالای عادی آزمایشی'),
          ),
        );
        await tester.pumpAndSettle();
        final line = (await _cart(tester)).single;
        expect(line.productId, 52);
        expect(quickSaleVariantAllocations(line), isEmpty);
      }, createHttpClient: (_) => _Catalog());
    },
  );

  testWidgets('rapid Enter adds 520097 once and drops late old suggestions', (
    tester,
  ) async {
    final catalog = _Catalog()
      ..pendingSuggestions = Completer<Object>()
      ..pendingExact = Completer<Object>();
    await HttpOverrides.runZoned(() async {
      await _openPage(tester);
      await tester.enterText(_search, '30016');
      await tester.pump(const Duration(milliseconds: 250));
      await tester.pump(const Duration(milliseconds: 30));
      expect(catalog.delayedSuggestionRequests, 1);
      await tester.enterText(_search, '520097');
      // Two submissions can arrive before the disabled field is rebuilt.
      final submit = tester.widget<TextField>(_search).onSubmitted!;
      submit('520097');
      submit('520097');
      await tester.pump(const Duration(milliseconds: 30));
      await tester.pump(const Duration(milliseconds: 30));
      expect(catalog.submitTokens, ['520097']);
      catalog.pendingExact!.complete([_ordinary]);
      await tester.pumpAndSettle();
      catalog.pendingSuggestions!.complete({
        'items': [_nearby, _other, _shirt],
      });
      await tester.pumpAndSettle();
      expect(find.text('نتیجهٔ جزئی اول'), findsNothing);
      expect(find.text('پیراهن آزمایشی'), findsNothing);
      final line = (await _cart(tester)).single;
      expect(line.productId, 52);
      expect(line.quantity, 1);
      expect(quickSaleVariantAllocations(line), isEmpty);
    }, createHttpClient: (_) => catalog);
  });
}
