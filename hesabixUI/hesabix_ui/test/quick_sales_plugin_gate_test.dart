import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/business_panel_ui_store.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/marketplace_service.dart';
import 'package:hesabix_ui/widgets/marketplace/quick_sales_plugin_gate.dart';

class _Marketplace extends MarketplaceService {
  final licenses = <int, Map<String, dynamic>>{};

  @override
  Future<List<Map<String, dynamic>>> listBusinessPlugins({
    required int businessId,
  }) async => [?licenses[businessId]];
}

void main() {
  for (final entry in [
    '/business/7/tab0/quick-sales',
    '/mobile-launcher/7/quick-sales',
  ]) {
    testWidgets('locks $entry and opens the matching market details', (
      tester,
    ) async {
      final market = _Marketplace();
      var saleBuilt = false;
      final router = GoRouter(
        initialLocation: entry,
        routes: [
          GoRoute(
            path: entry,
            builder: (_, _) => QuickSalesPluginGate(
              businessId: 7,
              marketplace: market,
              child: Builder(
                builder: (_) {
                  saleBuilt = true;
                  return const Text('sale-content');
                },
              ),
            ),
          ),
          GoRoute(
            path: '/business/7/tab0/plugin-marketplace',
            builder: (context, state) => TextButton(
              onPressed: () {
                market.licenses[7] = {
                  'plugin_code': quickSalesPluginCode,
                  'is_active': true,
                  'is_trial': entry.startsWith('/mobile-launcher'),
                };
                BusinessPanelUiStore.instance.requestBusinessPluginsReload();
                context.pop();
              },
              child: Text(state.uri.queryParameters['plugin'] ?? ''),
            ),
          ),
        ],
      );
      addTearDown(router.dispose);
      await tester.pumpWidget(
        MaterialApp.router(
          routerConfig: router,
          locale: const Locale('fa'),
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
        ),
      );
      await tester.pumpAndSettle();
      expect(saleBuilt, isFalse);
      expect(
        find.text(
          'برای استفاده از فروش سریع، افزونه را برای این کسب‌وکار فعال کنید.',
        ),
        findsOneWidget,
      );
      final link = find.text('مشاهده در بازار افزونه‌ها');
      expect(link, findsOneWidget);
      await tester.tap(link);
      await tester.pumpAndSettle();
      await tester.tap(find.text(quickSalesPluginCode));
      await tester.pumpAndSettle();
      expect(find.text('sale-content'), findsOneWidget);

      market.licenses[7] = {
        'plugin_code': quickSalesPluginCode,
        'is_active': false,
        'is_trial': true,
        'is_expired': true,
      };
      BusinessPanelUiStore.instance.requestBusinessPluginsReload();
      await tester.pumpAndSettle();
      expect(find.text('sale-content'), findsNothing);
      expect(link, findsOneWidget);
    });
  }
}
