import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/pages/business/settings/business_settings_categorization_service.dart';
import 'package:hesabix_ui/pages/business/settings/business_settings_context.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_marketplace_utils.dart';

class _SettingsAuthStore extends AuthStore {
  _SettingsAuthStore({required this.canJoinSettings});

  final bool canJoinSettings;

  @override
  bool hasBusinessPermission(String section, String action) =>
      section == 'settings' && action == 'join' && canJoinSettings;
}

void main() {
  test('advanced accounting plugin is wired into marketplace catalog helpers', () {
    expect(kAdvancedAccountingPluginCode, 'advanced_accounting');
    expect(
      pluginSetupRouteByCode[kAdvancedAccountingPluginCode],
      'business_reports',
    );
    expect(
      kPluginMarketplaceCategories.contains('accounting'),
      isTrue,
    );
    expect(
      kAdvancedAccountingMenuKeys,
      containsAll(<String>{
        'year-end-closing',
        'currency-revaluation',
        'loan-facilities',
      }),
    );
    expect(kAdvancedAccountingMenuKeys, isNot(contains('report-templates')));
    expect(
      kAdvancedAccountingSettingsKeys,
      containsAll(<String>{'backup', 'ftp_backup', 'restore'}),
    );
    expect(kAdvancedAccountingSettingsKeys, isNot(contains('report_templates')));
    expect(
      kAdvancedAccountingReportKeys,
      containsAll(<String>{
        'trial_balance',
        'balance_sheet',
        'financial_package',
        'general_ledger',
        'journal_ledger',
        'accounts_review',
        'cash_flow',
        'fx_revaluation',
        'pnl_period',
        'pnl_cumulative',
        'ar_aging',
        'ap_aging',
        'person_balances_by_currency',
      }),
    );
  });

  test('template studio settings entry only requires settings access', () {
    final settingsUser = _SettingsAuthStore(canJoinSettings: true);
    final restrictedUser = _SettingsAuthStore(canJoinSettings: false);
    addTearDown(settingsUser.dispose);
    addTearDown(restrictedUser.dispose);

    Iterable<String> itemIds(AuthStore authStore, {required bool licensed}) =>
        BusinessSettingsCategorizationService.buildCategories(
          BusinessSettingsContext(
            businessId: 1,
            authStore: authStore,
            plugins: licensed
                ? [
                    {
                      'plugin_code': kAdvancedAccountingPluginCode,
                      'is_active': true,
                    },
                  ]
                : [],
            pluginsLoaded: true,
          ),
        ).expand((category) => category.items).map((item) => item.id);

    final withoutLicense = itemIds(settingsUser, licensed: false);
    expect(withoutLicense, contains('report_templates'));
    expect(withoutLicense, isNot(contains('backup')));
    expect(
      itemIds(settingsUser, licensed: true),
      containsAll(['report_templates', 'backup']),
    );
    expect(
      itemIds(restrictedUser, licensed: true),
      isNot(contains('report_templates')),
    );
  });

  test('advanced accounting license follows marketplace active/trial rules', () {
    expect(
      marketplacePluginLicenseActive({
        'plugin_code': kAdvancedAccountingPluginCode,
        'is_active': true,
      }),
      isTrue,
    );
    expect(
      marketplacePluginLicenseActive({
        'plugin_code': kAdvancedAccountingPluginCode,
        'is_active': false,
        'is_trial': true,
        'is_expired': false,
      }),
      isTrue,
    );
    expect(
      marketplacePluginLicenseActive({
        'plugin_code': kAdvancedAccountingPluginCode,
        'is_active': false,
      }),
      isFalse,
    );
    expect(
      activeMarketplacePluginCodes([
        {'plugin_code': kAdvancedAccountingPluginCode, 'is_active': true},
        {'plugin_code': 'payroll', 'is_active': false},
      ]),
      contains(kAdvancedAccountingPluginCode),
    );
    expect(
      activeMarketplacePluginCodes([
        {
          'plugin_code': kAdvancedAccountingPluginCode,
          'is_active': true,
          'source': kPluginSourceSystemDefault,
          'globally_enabled': true,
        },
      ]),
      contains(kAdvancedAccountingPluginCode),
    );
  });
}
