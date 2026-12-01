import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../models/settings_category.dart';
import '../models/settings_item.dart';

/// Helper class for getting localized strings from keys
class LocalizationHelper {
  /// Get localized title for a settings item
  static String getTitle(AppLocalizations t, String key) {
    switch (key) {
      case 'storageManagement':
        return t.storageManagement;
      case 'systemConfiguration':
        return t.systemConfiguration;
      case 'userManagement':
        return t.userManagement;
      case 'settingsSystemReports':
        return t.settingsSystemReports;
      case 'emailSettings':
        return t.emailSettings;
      case 'settingsShareLinks':
        return t.settingsShareLinks;
      case 'settingsRedisCache':
        return t.settingsRedisCache;
      case 'settingsFirewall':
        return t.settingsFirewall;
      case 'settingsStoragePlans':
        return t.settingsStoragePlans;
      case 'settingsDocumentMonetization':
        return t.settingsDocumentMonetization;
      case 'settingsMarketplacePlugins':
        return t.settingsMarketplacePlugins;
      case 'settingsWalletSettings':
        return t.settingsWalletSettings;
      case 'settingsCurrenciesAdmin':
        return t.settingsCurrenciesAdmin;
      case 'settingsFxProvidersAdmin':
        return t.settingsFxProvidersAdmin;
      case 'settingsWalletPayoutsAdmin':
        return t.settingsWalletPayoutsAdmin;
      case 'settingsSupportOperators':
        return t.settingsSupportOperators;
      case 'settingsSupportPlans':
        return t.settingsSupportPlans;
      case 'settingsSupportBillingStats':
        return t.settingsSupportBillingStats;
      case 'settingsPaymentGateways':
        return t.settingsPaymentGateways;
      case 'settingsPayPageDomain':
        return t.settingsPayPageDomain;
      case 'settingsPayPageAbuseReports':
        return t.settingsPayPageAbuseReports;
      case 'settingsBusinessesManagement':
        return t.settingsBusinessesManagement;
      case 'settingsAnnouncements':
        return t.settingsAnnouncements;
      case 'settingsNotifications':
        return t.settingsNotifications;
      case 'settingsNotificationTemplates':
        return t.settingsNotificationTemplates;
      case 'settingsNotificationEventDefaults':
        return t.settingsNotificationEventDefaults;
      case 'settingsNotificationModeration':
        return t.settingsNotificationModeration;
      case 'settingsNotificationSmsPricing':
        return t.settingsNotificationSmsPricing;
      case 'settingsAISettings':
        return t.settingsAISettings;
      case 'settingsAIModels':
        return t.settingsAIModels;
      case 'settingsAIVoiceModels':
        return t.settingsAIVoiceModels;
      case 'settingsAIProviderCredentials':
        return t.settingsAIProviderCredentials;
      case 'settingsAIPlans':
        return t.settingsAIPlans;
      case 'settingsAIPrompts':
        return t.settingsAIPrompts;
      case 'settingsAISkills':
        return t.settingsAISkills;
      case 'settingsAIMarketplace':
        return t.settingsAIMarketplace;
      case 'settingsAIEval':
        return t.settingsAIEval;
      case 'settingsZohalServices':
        return t.settingsZohalServices;
      case 'settingsZohalSettings':
        return t.settingsZohalSettings;
      case 'settingsZohalStatistics':
        return t.settingsZohalStatistics;
      case 'settingsTaxProductCodes':
        return t.settingsTaxProductCodes;
      case 'settingsTaxProviders':
        return t.settingsTaxProviders;
      case 'settingsMotamedAsa':
        return t.settingsMotamedAsa;
      case 'settingsSystemMonitoring':
        return t.settingsSystemMonitoring;
      case 'settingsServiceLogs':
        return t.settingsServiceLogs;
      case 'settingsBusinessActivityLogs':
        return t.settingsBusinessActivityLogs;
      case 'settingsDatabaseBackup':
        return t.settingsDatabaseBackup;
      case 'settingsLegacyDatabaseImport':
        return t.settingsLegacyDatabaseImport;
      case 'settingsSystemScripts':
        return t.settingsSystemScripts;
      case 'systemAdminOpsHomeTitle':
        return t.systemAdminOpsHomeTitle;
      case 'systemAdminAuditTitle':
        return t.systemAdminAuditTitle;
      case 'systemAdminSchedulesTitle':
        return t.systemAdminSchedulesTitle;
      case 'systemAdminWalletsTitle':
        return t.systemAdminWalletsTitle;
      case 'systemAdminHscriptTitle':
        return t.systemAdminHscriptTitle;
      case 'systemAdminLicensesTitle':
        return t.systemAdminLicensesTitle;
      case 'systemAdminOutboxTitle':
        return t.systemAdminOutboxTitle;
      case 'systemAdminAiHubTitle':
        return t.systemAdminAiHubTitle;
      case 'systemAdminNotificationChannelsTitle':
        return t.systemAdminNotificationChannelsTitle;
      default:
        return key;
    }
  }

  /// Get localized description for a settings item
  static String getDescription(AppLocalizations t, String key) {
    switch (key) {
      case 'storageManagementDescription':
        return t.storageManagementDescription;
      case 'systemConfigurationDescription':
        return t.systemConfigurationDescription;
      case 'userManagementDescription':
        return t.userManagementDescription;
      case 'settingsSystemReportsDescription':
        return t.settingsSystemReportsDescription;
      case 'emailSettingsDescription':
        return t.emailSettingsDescription;
      case 'settingsShareLinksDescription':
        return t.settingsShareLinksDescription;
      case 'settingsRedisCacheDescription':
        return t.settingsRedisCacheDescription;
      case 'settingsFirewallDescription':
        return t.settingsFirewallDescription;
      case 'settingsStoragePlansDescription':
        return t.settingsStoragePlansDescription;
      case 'settingsDocumentMonetizationDescription':
        return t.settingsDocumentMonetizationDescription;
      case 'settingsMarketplacePluginsDescription':
        return t.settingsMarketplacePluginsDescription;
      case 'settingsWalletSettingsDescription':
        return t.settingsWalletSettingsDescription;
      case 'settingsCurrenciesAdminDescription':
        return t.settingsCurrenciesAdminDescription;
      case 'settingsFxProvidersAdminDescription':
        return t.settingsFxProvidersAdminDescription;
      case 'settingsWalletPayoutsAdminDescription':
        return t.settingsWalletPayoutsAdminDescription;
      case 'settingsSupportOperatorsDescription':
        return t.settingsSupportOperatorsDescription;
      case 'settingsSupportPlansDescription':
        return t.settingsSupportPlansDescription;
      case 'settingsSupportBillingStatsDescription':
        return t.settingsSupportBillingStatsDescription;
      case 'settingsPaymentGatewaysDescription':
        return t.settingsPaymentGatewaysDescription;
      case 'settingsPayPageDomainDescription':
        return t.settingsPayPageDomainDescription;
      case 'settingsPayPageAbuseReportsDescription':
        return t.settingsPayPageAbuseReportsDescription;
      case 'settingsBusinessesManagementDescription':
        return t.settingsBusinessesManagementDescription;
      case 'settingsAnnouncementsDescription':
        return t.settingsAnnouncementsDescription;
      case 'settingsNotificationsDescription':
        return t.settingsNotificationsDescription;
      case 'settingsNotificationTemplatesDescription':
        return t.settingsNotificationTemplatesDescription;
      case 'settingsNotificationEventDefaultsDescription':
        return t.settingsNotificationEventDefaultsDescription;
      case 'settingsNotificationModerationDescription':
        return t.settingsNotificationModerationDescription;
      case 'settingsNotificationSmsPricingDescription':
        return t.settingsNotificationSmsPricingDescription;
      case 'settingsAISettingsDescription':
        return t.settingsAISettingsDescription;
      case 'settingsAIModelsDescription':
        return t.settingsAIModelsDescription;
      case 'settingsAIVoiceModelsDescription':
        return t.settingsAIVoiceModelsDescription;
      case 'settingsAIProviderCredentialsDescription':
        return t.settingsAIProviderCredentialsDescription;
      case 'settingsAIPlansDescription':
        return t.settingsAIPlansDescription;
      case 'settingsAIPromptsDescription':
        return t.settingsAIPromptsDescription;
      case 'settingsAISkillsDescription':
        return t.settingsAISkillsDescription;
      case 'settingsAIMarketplaceDescription':
        return t.settingsAIMarketplaceDescription;
      case 'settingsAIEvalDescription':
        return t.settingsAIEvalDescription;
      case 'settingsZohalServicesDescription':
        return t.settingsZohalServicesDescription;
      case 'settingsZohalSettingsDescription':
        return t.settingsZohalSettingsDescription;
      case 'settingsZohalStatisticsDescription':
        return t.settingsZohalStatisticsDescription;
      case 'settingsTaxProductCodesDescription':
        return t.settingsTaxProductCodesDescription;
      case 'settingsTaxProvidersDescription':
        return t.settingsTaxProvidersDescription;
      case 'settingsMotamedAsaDescription':
        return t.settingsMotamedAsaDescription;
      case 'settingsSystemMonitoringDescription':
        return t.settingsSystemMonitoringDescription;
      case 'settingsServiceLogsDescription':
        return t.settingsServiceLogsDescription;
      case 'settingsBusinessActivityLogsDescription':
        return t.settingsBusinessActivityLogsDescription;
      case 'settingsDatabaseBackupDescription':
        return t.settingsDatabaseBackupDescription;
      case 'settingsLegacyDatabaseImportDescription':
        return t.settingsLegacyDatabaseImportDescription;
      case 'settingsSystemScriptsDescription':
        return t.settingsSystemScriptsDescription;
      case 'systemAdminOpsHomeDescription':
        return t.systemAdminOpsHomeDescription;
      case 'systemAdminAuditDescription':
        return t.systemAdminAuditDescription;
      case 'systemAdminSchedulesDescription':
        return t.systemAdminSchedulesDescription;
      case 'systemAdminWalletsDescription':
        return t.systemAdminWalletsDescription;
      case 'systemAdminHscriptDescription':
        return t.systemAdminHscriptDescription;
      case 'systemAdminLicensesDescription':
        return t.systemAdminLicensesDescription;
      case 'systemAdminOutboxDescription':
        return t.systemAdminOutboxDescription;
      case 'systemAdminAiHubDescription':
        return t.systemAdminAiHubDescription;
      case 'systemAdminNotificationChannelsDescription':
        return t.systemAdminNotificationChannelsDescription;
      default:
        return key;
    }
  }

  /// Get localized title for a category
  static String getCategoryTitle(AppLocalizations t, String key) {
    switch (key) {
      case 'settingsCategoryCoreConfiguration':
        return t.settingsCategoryCoreConfiguration;
      case 'settingsCategoryStorageFiles':
        return t.settingsCategoryStorageFiles;
      case 'settingsCategoryFinancialPayment':
        return t.settingsCategoryFinancialPayment;
      case 'settingsCategoryUsersBusinesses':
        return t.settingsCategoryUsersBusinesses;
      case 'settingsCategoryCommunications':
        return t.settingsCategoryCommunications;
      case 'settingsCategoryAI':
        return t.settingsCategoryAI;
      case 'settingsCategoryExternalServices':
        return t.settingsCategoryExternalServices;
      case 'settingsCategoryMonitoringLogs':
        return t.settingsCategoryMonitoringLogs;
      case 'settingsCategoryMaintenance':
        return t.settingsCategoryMaintenance;
      case 'settingsCategoryOperationsHome':
        return t.settingsCategoryOperationsHome;
      default:
        return key;
    }
  }

  /// Get localized description for a category
  static String getCategoryDescription(AppLocalizations t, String? key) {
    if (key == null) return '';
    switch (key) {
      case 'settingsCategoryCoreConfigurationDescription':
        return t.settingsCategoryCoreConfigurationDescription;
      case 'settingsCategoryStorageFilesDescription':
        return t.settingsCategoryStorageFilesDescription;
      case 'settingsCategoryFinancialPaymentDescription':
        return t.settingsCategoryFinancialPaymentDescription;
      case 'settingsCategoryUsersBusinessesDescription':
        return t.settingsCategoryUsersBusinessesDescription;
      case 'settingsCategoryCommunicationsDescription':
        return t.settingsCategoryCommunicationsDescription;
      case 'settingsCategoryAIDescription':
        return t.settingsCategoryAIDescription;
      case 'settingsCategoryExternalServicesDescription':
        return t.settingsCategoryExternalServicesDescription;
      case 'settingsCategoryMonitoringLogsDescription':
        return t.settingsCategoryMonitoringLogsDescription;
      case 'settingsCategoryMaintenanceDescription':
        return t.settingsCategoryMaintenanceDescription;
      case 'settingsCategoryOperationsHomeDescription':
        return t.settingsCategoryOperationsHomeDescription;
      default:
        return key;
    }
  }

  /// جستجو روی کلیدهای داخلی، متن لوکالایز شده عنوان/توضیح آیتم
  static bool itemMatchesSearch(
    AppLocalizations t,
    SettingsItem item,
    String lowerQuery,
  ) {
    if (lowerQuery.isEmpty) return false;
    final title = getTitle(t, item.title).toLowerCase();
    final desc = getDescription(t, item.description).toLowerCase();
    return item.id.toLowerCase().contains(lowerQuery) ||
        item.title.toLowerCase().contains(lowerQuery) ||
        item.description.toLowerCase().contains(lowerQuery) ||
        title.contains(lowerQuery) ||
        desc.contains(lowerQuery);
  }

  /// اگر عنوان/توضیح دسته با جُستار هم‌خوان باشد، همهٔ آیتم‌های همان دسته در نتیجه می‌آیند
  static bool categoryMatchesSearch(AppLocalizations t, SettingsCategory category, String lowerQuery) {
    if (lowerQuery.isEmpty) return false;
    final title = getCategoryTitle(t, category.title).toLowerCase();
    final descKey = category.description;
    final desc =
        descKey != null ? getCategoryDescription(t, descKey).toLowerCase() : '';
    return title.contains(lowerQuery) || desc.contains(lowerQuery);
  }
}

