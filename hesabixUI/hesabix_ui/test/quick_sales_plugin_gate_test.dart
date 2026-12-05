import 'package:hesabix_ui/core/api_client.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/business_panel_ui_store.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/marketplace_service.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_detail_sheet.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_marketplace_utils.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_pricing_selector.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_purchase_confirm_dialog.dart';
import 'package:hesabix_ui/widgets/marketplace/quick_sales_plugin_gate.dart';

class _Marketplace extends MarketplaceService {
  final licenses = <int, Map<String, dynamic>>{};
  int reads = 0;

  @override
  Future<List<Map<String, dynamic>>> listBusinessPlugins({
    required int businessId,
  }) async {
    reads++;
    return [?licenses[businessId]];
  }
}

void main() {
  // Match the locale binding performed by the real application bootstrap.
  setUp(() => ApiClient.setCurrentLocale(const Locale('fa')));
  for (final (plan, days) in [
    ('trial', 14),
    ('monthly', 30),
    ('yearly', 365),
  ]) {
    testWidgets('refreshes the $plan license on resume and after renewal', (
      tester,
    ) async {
      final market = _Marketplace();
      Map<String, dynamic> license(bool active) => {
        'plugin_code': quickSalesPluginCode,
        'is_active': active,
        'is_expired': !active,
        'is_trial': plan == 'trial',
        'ends_at': DateTime.now()
            .toUtc()
            .add(Duration(days: active ? days - 1 : -1))
            .toIso8601String()
            .substring(0, 10),
      };
      market.licenses[7] = license(true);
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: QuickSalesPluginGate(
            businessId: 7,
            marketplace: market,
            child: const Text('sale-content'),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(market.reads, 1);
      expect(find.text('sale-content'), findsOneWidget);

      await tester.pump(Duration(days: days + 1));
      await tester.pumpAndSettle();
      expect(market.reads, 1);
      expect(find.text('sale-content'), findsOneWidget);

      market.licenses[7] = license(false);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      expect(market.reads, 1);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(market.reads, 2);
      expect(find.byIcon(Icons.lock_outline), findsOneWidget);

      market.licenses[7] = license(true);
      BusinessPanelUiStore.instance.requestBusinessPluginsReload();
      await tester.pumpAndSettle();
      expect(market.reads, 3);
      expect(find.text('sale-content'), findsOneWidget);
    });
  }

  for (final (label, payable) in [
    ('ماهانه', '2,000,000 ریال'),
    ('سالانه', '9,900,000 ریال'),
  ]) {
    testWidgets('Quick Sales shows the full IRR charge for $label', (
      tester,
    ) async {
      const currency = {'code': 'IRR', 'symbol': 'IRR'};
      const plans = <Map<String, dynamic>>[
        {'period': 'monthly', 'price': 2000000, 'currency': currency},
        {'period': 'yearly', 'price': 9900000, 'currency': currency},
      ];
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('fa'),
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Builder(
                builder: (context) {
                  final t = AppLocalizations.of(context);
                  return PluginPricingSelector(
                    plans: plans,
                    walletCurrency: 'IRR',
                    pluginStatus: null,
                    canBuy: true,
                    onSelectPlan: (plan) => PluginPurchaseConfirmDialog.show(
                      context,
                      pluginName: 'فروش سریع',
                      periodLabel: pluginPeriodLabel(
                        t,
                        plan['period'] as String,
                      ),
                      price: (plan['price'] as num).toDouble(),
                      currencySymbol: currencySymbolFromPlan(plan, 'IRR', t),
                      walletBalance: 12000000,
                      walletCurrency: 'ریال',
                    ),
                  );
                },
              ),
            ),
          ),
        ),
      );
      expect(find.text(payable), findsOneWidget);
      expect(find.text('معادل ~825,000 ریال در ماه'), findsOneWidget);
      final option = find.ancestor(
        of: find.text(label),
        matching: find.byWidgetPredicate((widget) => widget is FilledButton),
      );
      await tester.ensureVisible(option);
      await tester.tap(option);
      await tester.pumpAndSettle();
      final dialog = find.byType(PluginPurchaseConfirmDialog);
      expect(
        find.descendant(of: dialog, matching: find.text(payable)),
        findsOneWidget,
      );
      expect(
        find.descendant(of: dialog, matching: find.textContaining('825,000')),
        findsNothing,
      );
    });
  }

  for (final (state, isActive, canBuy) in [
    ('expired', false, true),
    ('active', true, true),
    ('without purchase permission', false, false),
  ]) {
    testWidgets('Quick Sales market handles its previous plan when $state', (
      tester,
    ) async {
      int? selectedPlanId;
      ApiClient.setCurrentLocale(const Locale('en'));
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
