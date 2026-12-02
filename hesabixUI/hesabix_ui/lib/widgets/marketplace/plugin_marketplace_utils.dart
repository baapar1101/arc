import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../../core/date_utils.dart';
import '../../utils/number_formatters.dart' show formatWithThousands;

/// مسیر تنظیمات پس از خرید موفق بر اساس کد افزونه.
const Map<String, String> pluginSetupRouteByCode = {
  'moadian_tax_integration': 'business_tax_workspace',
  'basalam_connector': 'business_basalam',
  'repair_shop_management': 'business_repair_shop',
  'product_warranty': 'business_warranty',
  'distribution': 'business_distribution',
  'woocommerce_hesabix': 'business_woocommerce',
  'digipay_credit': 'business_digipay',
  'customer_club': 'business_customer_club',
  'payroll': 'business_payroll',
  'advanced_production': 'business_advanced_production',
  'fixed_assets': 'business_fixed_assets',
  'contracting': 'business_contracting',
  'payroll_calendar_tax': 'business_payroll_calendar_tax',
  'conditional_pricing': 'business_conditional_pricing',
  'inventory_trace_cost': 'business_inventory_trace_cost',
  'hscript_custom_reports': 'business_hscript_reports',
  'advanced_accounting': 'business_reports',
  'ai_mcp_server': 'business_ai_mcp_connections',
};

const String kAdvancedAccountingPluginCode = 'advanced_accounting';
const String kAiMcpServerPluginCode = 'ai_mcp_server';

/// آیتم‌های منوی شل که فقط با لایسنس بسته حسابداری پیشرفته دیده می‌شوند.
const Set<String> kAdvancedAccountingMenuKeys = {
  'year-end-closing',
  'currency-revaluation',
  'loan-facilities',
  'report-templates',
};

/// مسیرهای تنظیمات کسب‌وکار که فقط با لایسنس این افزونه دیده می‌شوند.
const Set<String> kAdvancedAccountingSettingsKeys = {
  'backup',
  'ftp_backup',
  'restore',
  'report_templates',
};

/// کلید کارت گزارش در hub که با همین افزونه گیت می‌شود.
const Set<String> kAdvancedAccountingReportKeys = {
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
};

/// دسته‌های شناخته‌شده در seed/API.
const Set<String> kPluginMarketplaceCategories = {
  'integration',
  'operations',
  'product_management',
  'sales',
  'crm_marketing',
  'reporting',
  'accounting',
};

String pluginCategoryLabel(AppLocalizations t, String? category) {
  switch (category) {
    case 'integration':
      return t.pluginMarketplaceCategoryIntegration;
    case 'operations':
      return t.pluginMarketplaceCategoryOperations;
    case 'product_management':
      return t.pluginMarketplaceCategoryProductManagement;
    case 'sales':
      return t.pluginMarketplaceCategorySales;
    case 'crm_marketing':
      return t.pluginMarketplaceCategoryCrmMarketing;
    case 'accounting':
      return t.pluginMarketplaceCategoryAccounting;
    case 'hr_payroll':
      return t.localeName.startsWith('fa') ? 'منابع انسانی و حقوق' : 'HR & Payroll';
    case 'reporting':
      return t.localeName.startsWith('fa') ? 'گزارش‌گیری' : 'Reporting';
    default:
      return category ?? t.pluginMarketplaceCategoryAll;
  }
}

String pluginPeriodLabel(AppLocalizations t, String? period) {
  switch (period) {
    case 'monthly':
      return t.pluginMarketplacePlanMonthly;
    case 'yearly':
      return t.pluginMarketplacePlanYearly;
    case 'lifetime':
      return t.pluginMarketplacePlanLifetime;
    default:
      return period ?? '-';
  }
}

IconData pluginCategoryIcon(String? category) {
  switch (category) {
    case 'integration':
      return Icons.hub_outlined;
    case 'operations':
      return Icons.build_circle_outlined;
    case 'product_management':
      return Icons.inventory_2_outlined;
    case 'sales':
      return Icons.local_shipping_outlined;
    case 'crm_marketing':
      return Icons.loyalty_outlined;
    case 'accounting':
      return Icons.calculate_outlined;
    default:
      return Icons.extension_outlined;
  }
}

bool pluginIconIsSvg(String? url) {
  if (url == null || url.isEmpty) return false;
  final lower = url.toLowerCase();
  return lower.endsWith('.svg') || lower.contains('.svg?');
}

String? resolvePluginIconUrl(String? iconUrl) {
  if (iconUrl == null || iconUrl.isEmpty) return null;
  if (pluginIconIsSvg(iconUrl)) return null;
  if (iconUrl.startsWith('http://') || iconUrl.startsWith('https://')) {
    return iconUrl;
  }
  // مسیر نسبی assets — در وب معمولاً از ریشه سرو می‌شود
  if (iconUrl.startsWith('/')) return iconUrl;
  return '/$iconUrl';
}

String formatPluginPrice(double price, String symbol) {
  return '${formatWithThousands(price, decimalPlaces: 0)} $symbol';
}

String currencySymbolFromPlan(
  Map<String, dynamic>? plan,
  String walletFallback,
  AppLocalizations t,
) {
  if (plan == null) return walletFallback;
  final currency = plan['currency'] as Map<String, dynamic>?;
  if (currency != null) {
    final code = currency['code']?.toString();
    if (code == 'IRR') return t.documentDefaultCurrency;
    final symbol = currency['symbol']?.toString();
    if (symbol != null && symbol.isNotEmpty) return symbol;
    if (code != null && code.isNotEmpty) return code;
  }
  return walletFallback;
}

String walletCurrencySymbol(Map<String, dynamic>? walletOverview) {
  final symbol = walletOverview?['base_currency_symbol']?.toString();
  if (symbol != null && symbol.isNotEmpty) return symbol;
  return walletOverview?['base_currency_code']?.toString() ?? 'IRR';
}

Map<String, dynamic>? businessPluginForId(
  List<Map<String, dynamic>> businessPlugins,
  int pluginId,
) {
  for (final bp in businessPlugins) {
    if ((bp['plugin_id'] as num?)?.toInt() == pluginId) {
      return bp.isNotEmpty ? bp : null;
    }
  }
  return null;
}

bool marketplaceJsonBool(dynamic value) {
  if (value == true) return true;
  if (value is num) return value != 0;
  if (value is String) {
    final v = value.trim().toLowerCase();
    return v == 'true' || v == '1';
  }
  return false;
}

const String kPluginSourceSystemDefault = 'system_default';

/// لایسنس کسب‌وکار برای افزونه فعال است (خرید فعال یا آزمایشی منقضی‌نشده).
bool marketplacePluginLicenseActive(Map<dynamic, dynamic>? row) {
  if (row == null || row.isEmpty) return false;
  if (marketplaceJsonBool(row['is_active'])) return true;
  return marketplaceJsonBool(row['is_trial']) && !marketplaceJsonBool(row['is_expired']);
}

bool pluginLicenseIsSystemDefault(Map<dynamic, dynamic>? row) {
  if (row == null || row.isEmpty) return false;
  return row['source']?.toString() == kPluginSourceSystemDefault;
}

/// افزونه در بازار قابل خرید/trial است (سراسری‌ها فروخته نمی‌شوند).
bool pluginIsPurchasable(Map<dynamic, dynamic>? plugin) {
  if (plugin == null || plugin.isEmpty) return false;
  if (plugin.containsKey('purchasable') &&
      !marketplaceJsonBool(plugin['purchasable'])) {
    return false;
  }
  if (marketplaceJsonBool(plugin['enabled_for_all_businesses'])) return false;
  return true;
}

bool pluginIsGloballyEnabled(
  Map<dynamic, dynamic>? plugin, [
  Map<dynamic, dynamic>? status,
]) {
  return marketplaceJsonBool(plugin?['enabled_for_all_businesses']) ||
      marketplaceJsonBool(status?['globally_enabled']);
}

Set<String> activeMarketplacePluginCodes(Iterable<dynamic> plugins) {
  final codes = <String>{};
  for (final raw in plugins) {
    if (raw is! Map) continue;
    if (!marketplacePluginLicenseActive(raw)) continue;
    final code = raw['plugin_code']?.toString();
    if (code != null && code.isNotEmpty) codes.add(code);
  }
  return codes;
}

bool hasUsedTrial(Map<String, dynamic>? pluginStatus) {
  if (pluginStatus == null || pluginStatus.isEmpty) return false;
  return pluginStatus['is_trial'] == true ||
      (pluginStatus['is_trial'] == false && pluginStatus['trial_started_at'] != null);
}

double? cheapestPlanPrice(List<Map<String, dynamic>> plans) {
  if (plans.isEmpty) return null;
  double? min;
  for (final pl in plans) {
    final p = (pl['price'] ?? 0).toDouble();
    if (min == null || p < min) min = p;
  }
  return min;
}

Map<String, dynamic>? planByPeriod(List<Map<String, dynamic>> plans, String period) {
  for (final pl in plans) {
    if (pl['period'] == period) return pl;
  }
  return null;
}

/// درصد صرفه‌جویی سالانه نسبت به ۱۲× ماهانه.
int? yearlySavingsPercent(List<Map<String, dynamic>> plans) {
  final monthly = planByPeriod(plans, 'monthly');
  final yearly = planByPeriod(plans, 'yearly');
  if (monthly == null || yearly == null) return null;
  final m = (monthly['price'] ?? 0).toDouble();
  final y = (yearly['price'] ?? 0).toDouble();
  if (m <= 0) return null;
  final fullYear = m * 12;
  if (fullYear <= y) return null;
  return ((1 - y / fullYear) * 100).round();
}

String? equivalentMonthlyPrice(
  Map<String, dynamic> plan,
  String symbol,
) {
  final period = plan['period']?.toString();
  final price = (plan['price'] ?? 0).toDouble();
  if (period == 'yearly' && price > 0) {
    return formatPluginPrice(price / 12, symbol);
  }
  if (period == 'lifetime' && price > 0) {
    return formatPluginPrice(price / 120, symbol);
  }
  return null;
}

String formatPluginEndsAt(dynamic endsAt, {bool isJalali = true}) {
  if (endsAt == null) return '-';
  DateTime? dt;
  if (endsAt is DateTime) {
    dt = endsAt;
  } else {
    dt = DateTime.tryParse(endsAt.toString());
  }
  if (dt == null) return endsAt.toString();
  return HesabixDateUtils.formatDateTime(dt.toLocal(), isJalali);
}

List<String> pluginDescriptionHighlights(String description, {int maxLines = 3}) {
  final lines = description.split('\n').map((e) => e.trim()).where((e) => e.isNotEmpty);
  final bullets = <String>[];
  for (final line in lines) {
    var t = line;
    if (t.startsWith('✅') || t.startsWith('🔧') || t.startsWith('📱')) {
      t = t.substring(1).trim();
    }
    if (t.startsWith('-') || t.startsWith('•')) {
      t = t.substring(1).trim();
    }
    if (t.isNotEmpty) bullets.add(t);
    if (bullets.length >= maxLines) break;
  }
  if (bullets.isNotEmpty) return bullets;
  final plain = description.trim();
  if (plain.length <= 120) return [plain];
  return ['${plain.substring(0, 120)}…'];
}
