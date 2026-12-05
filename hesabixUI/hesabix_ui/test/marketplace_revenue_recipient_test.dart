import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/pages/admin/marketplace_plugins_admin_page.dart';

const _pluginsPath = '/api/v1/admin/marketplace/plugins';
const _lookupPath = '/api/v1/admin/marketplace/revenue-recipient';
const _codeKey = Key('marketplace-revenue-business-code');
const _invalid = 'کسب‌وکار فعالی با این کد پیدا نشد.';

class _MarketplaceApi implements ApiClient {
  Map<String, dynamic>? plugin;
  final writes = <Map<String, dynamic>>[];

  Response<T> _response<T>(String path, Object? data) => Response<T>(
    requestOptions: RequestOptions(path: path),
    data: {'data': data} as T,
  );

  @override
  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
  }) async {
    switch (path) {
      case _pluginsPath:
        return _response(path, [if (plugin != null) plugin]);
      case '/api/v1/currencies':
        return _response(path, []);
      case _lookupPath:
        if (query?['code'] == '42') {
          return _response(path, {'code': 42, 'name': 'فروشگاه مقصد'});
        }
        final request = RequestOptions(path: path);
        throw DioException.badResponse(
          statusCode: 404,
          requestOptions: request,
          response: Response(
            requestOptions: request,
            statusCode: 404,
            data: {'error': {'code': 'INVALID_BUSINESS_CODE', 'message': _invalid}},
          ),
        );
      default:
        throw StateError('Unexpected GET $path');
    }
  }

  Response<T> _save<T>(String path, Object? data) {
    final fields = Map<String, dynamic>.from(data as Map);
    writes.add(fields);
    final code = fields['revenue_business_code'];
    plugin = {
      ...fields,
      'id': 1,
      'plans': <Map<String, dynamic>>[],
      'revenue_business_code': code != null ? 42 : null,
      'revenue_business_name': code != null ? 'فروشگاه مقصد' : null,
    };
    return _response(path, plugin);
  }

  @override
  Future<Response<T>> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
    ProgressCallback? onSendProgress,
  }) async {
    expect(path, _pluginsPath);
    return _save(path, data);
  }

  @override
  Future<Response<T>> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    expect(path, '$_pluginsPath/1');
    return _save(path, data);
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  // Match the locale binding performed by the real application bootstrap.
  setUp(() => ApiClient.setCurrentLocale(const Locale('fa')));
  testWidgets('admin verifies and saves a recipient, then clears it on edit', (
    tester,
  ) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(1100, 1000);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final api = _MarketplaceApi();
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('fa'),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: MarketplacePluginsAdminPage(apiClient: api),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('افزونه جدید'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextFormField, 'کد افزونه *'),
      'shipping',
    );
    await tester.enterText(
      find.widgetWithText(TextFormField, 'نام افزونه *'),
      'ارسال',
    );
    final field = find.byKey(_codeKey);
    final lookup = find.byWidgetPredicate(
      (widget) => widget is IconButton && widget.tooltip == 'بررسی کد کسب‌وکار',
    );
    final create = find.widgetWithText(FilledButton, 'ایجاد');
    await tester.ensureVisible(field);
    await tester.enterText(field, '999');
    await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(create).onPressed, isNull);
    expect(tester.widget<IconButton>(lookup).onPressed, isNotNull);
    await tester.ensureVisible(lookup);
    await tester.tap(lookup);
    await tester.pumpAndSettle();
    expect(find.text(_invalid), findsOneWidget);

    await tester.enterText(field, '42');
    await tester.pumpAndSettle();
    await tester.ensureVisible(lookup);
    await tester.tap(lookup);
    await tester.pumpAndSettle();
    expect(find.text('مقصد واریز فروشگاه مقصد'), findsOneWidget);
    await tester.tap(create);
    await tester.pumpAndSettle();
    expect(api.writes.single['revenue_business_code'], '42');

    await tester.tap(find.byIcon(Icons.edit));
    await tester.pumpAndSettle();
    await tester.ensureVisible(field);
    expect(find.text('مقصد واریز فروشگاه مقصد'), findsOneWidget);
    await tester.enterText(field, '');
    await tester.pumpAndSettle();
    expect(find.text('مقصد واریز فروشگاه مقصد'), findsNothing);
    await tester.tap(find.widgetWithText(FilledButton, 'ذخیره'));
    await tester.pumpAndSettle();
    expect(api.writes, hasLength(2));
    expect(api.writes.last, containsPair('revenue_business_code', null));
  });
}
