import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/business_panel_ui_store.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/marketplace_service.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_detail_sheet.dart';
import 'package:hesabix_ui/widgets/marketplace/quick_sales_plugin_gate.dart';

class _Marketplace extends MarketplaceService {
  final licenses = <int, Map<String, dynamic>>{};

  @override
  Future<List<Map<String, dynamic>>> listBusinessPlugins({
    required int businessId,
  }) async => [?licenses[businessId]];
}

void main() {
  for (final (state, isActive, canBuy) in [
    ('expired', false, true),
    ('active', true, true),
    ('without purchase permission', false, false),
  ]) {
    testWidgets('Quick Sales market handles its previous plan when $state', (
      tester,
    ) async {
      int? selectedPlanId;
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('en'),
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(
            body: PluginDetailSheet(
              plugin: {
                'code': quickSalesPluginCode,
                'name': 'Quick Sales',
                'purchasable': true,
                'plans': <Map<String, dynamic>>[
                  {'id': 42, 'period': 'monthly', 'price': 500},
                ],
              },
              pluginStatus: {
                'plan_id': 42,
                'is_active': isActive,
                'is_expired': !isActive,
                'is_trial': false,
                'trial_started_at': '2026-11-01',
              },
              walletCurrency: 'IRR',
              canBuy: canBuy,
              trialAllowed: true,
              trialDays: 14,
              hasUsedTrial: true,
              onStartTrial: () async {},
              onPurchasePlan: (plan) => selectedPlanId = plan['id'] as int,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        find.byWidgetPredicate((widget) => widget is OutlinedButton),
        findsNothing,
      );
      final purchase = find.byWidgetPredicate(
        (widget) => widget is FilledButton,
      );
      final canSelect = !isActive && canBuy;
      expect(
        tester.widget<FilledButton>(purchase).onPressed != null,
        canSelect,
      );
      if (canSelect) {
        await tester.ensureVisible(purchase);
        await tester.tap(purchase);
        expect(selectedPlanId, 42);
      }
    });
  }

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
