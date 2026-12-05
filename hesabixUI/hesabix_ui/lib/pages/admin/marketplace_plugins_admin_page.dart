import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/marketplace_service.dart';
import 'package:hesabix_ui/services/currency_service.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/number_formatters.dart' show formatWithThousands;
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'admin_compact_scaffold.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'package:hesabix_ui/widgets/marketplace/plugin_marketplace_utils.dart';

class MarketplacePluginsAdminPage extends StatefulWidget {
  const MarketplacePluginsAdminPage({super.key, this.apiClient});

  final ApiClient? apiClient;

  @override
  State<MarketplacePluginsAdminPage> createState() => _MarketplacePluginsAdminPageState();
}

class _MarketplacePluginsAdminPageState extends State<MarketplacePluginsAdminPage> {
  late final MarketplaceService _marketplaceService;
  late final CurrencyService _currencyService;
  bool _loading = true;
  bool _syncing = false;
  String? _error;
  List<Map<String, dynamic>> _plugins = const <Map<String, dynamic>>[];
  List<Map<String, dynamic>> _currencies = const <Map<String, dynamic>>[];

  @override
  void initState() {
    super.initState();
    final api = widget.apiClient ?? ApiClient();
    _marketplaceService = MarketplaceService(apiClient: api);
    _currencyService = CurrencyService(api);
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final plugins = await _marketplaceService.listAllPlugins();
      final currencies = await _currencyService.listCurrencies();
      setState(() {
        _plugins = plugins;
        _currencies = currencies;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  Future<void> _syncDefaultPluginsFromSeed() async {
    if (_syncing) return;
    setState(() => _syncing = true);
    try {
      final res = await _marketplaceService.syncDefaultPlugins();
      if (!mounted) return;
      final createdP = res['plugins_created'] ?? 0;
      final updatedP = res['plugins_updated'] ?? 0;
      final createdPlans = res['plans_created'] ?? 0;
      final reactivated = res['plans_reactivated'] ?? 0;
      SnackBarHelper.show(
        context,
        message: appL10n().aMarketplacePluginsAdminPageSyncFinishedNewPluginsP0Updated('${createdP}', '${updatedP}', '${createdPlans}', '${reactivated}'),
        backgroundColor: SemanticColorResolver.positive(context),
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(
        context,
        message: appL10n().aMarketplacePluginsAdminPageSyncFailedP0('${ErrorExtractor.forContext(e, context)}'),
        backgroundColor: SemanticColorResolver.negative(context),
      );
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  List<Widget> _appBarSyncActions() {
    return [
      if (_syncing)
        const Padding(
          padding: EdgeInsets.all(14),
          child: SizedBox(
            width: 22,
            height: 22,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
        )
      else
        IconButton(
          tooltip: appL10n().aMarketplacePluginsAdminPageRefreshTheDefaultPluginList,
          icon: const Icon(Icons.cloud_download_outlined),
          onPressed: _syncDefaultPluginsFromSeed,
        ),
    ];
  }

  Future<void> _showCreatePluginDialog() async {
    await _showPluginFormDialog();
  }

  Future<void> _showEditPluginDialog(Map<String, dynamic> plugin) async {
    await _showPluginFormDialog(initialData: plugin);
  }

  Future<void> _showPluginFormDialog({Map<String, dynamic>? initialData}) async {
    final isEdit = initialData != null;
    final formKey = GlobalKey<FormState>();
    
    final codeController = TextEditingController(text: initialData?['code'] ?? '');
    final nameController = TextEditingController(text: initialData?['name'] ?? '');
    final descriptionController = TextEditingController(text: initialData?['description'] ?? '');
    final categoryController = TextEditingController(text: initialData?['category'] ?? '');
    final iconUrlController = TextEditingController(text: initialData?['icon_url'] ?? '');
    final trialDaysController = TextEditingController(text: initialData?['trial_days']?.toString() ?? '');
    bool isActive = initialData == null || !initialData.containsKey('is_active')
        ? true
        : marketplaceJsonBool(initialData['is_active']);
    bool listedInMarketplace =
        initialData == null || !initialData.containsKey('listed_in_marketplace')
            ? true
            : marketplaceJsonBool(initialData['listed_in_marketplace']);
    bool enabledForAllBusinesses =
        marketplaceJsonBool(initialData?['enabled_for_all_businesses']);
    bool trialAllowed = marketplaceJsonBool(initialData?['trial_allowed']);
    String revenueCode = initialData?['revenue_business_code']?.toString() ?? '';
    String? revenueName = initialData?['revenue_business_name'] as String?;
    String? verifiedRevenueCode = revenueName == null ? null : revenueCode;
    String? revenueError;
    bool checkingRevenue = false;

    await showGlassDialog(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) {
          final theme = Theme.of(context);
          final canSave = !checkingRevenue &&
              (revenueCode.trim().isEmpty ||
                  verifiedRevenueCode == revenueCode.trim());
          Future<void> checkRevenueRecipient() async {
            final code = revenueCode.trim();
            setDialogState(() {
              checkingRevenue = true;
              revenueError = null;
              revenueName = null;
              verifiedRevenueCode = null;
            });
            try {
              final recipient = await _marketplaceService.lookupRevenueRecipient(code);
              if (!context.mounted || revenueCode.trim() != code) return;
              setDialogState(() {
                verifiedRevenueCode = code;
                revenueName = recipient['name'] as String;
              });
            } catch (error) {
              if (!context.mounted || revenueCode.trim() != code) return;
              setDialogState(() => revenueError = ErrorExtractor.forContext(error, context));
            } finally {
              if (context.mounted) setDialogState(() => checkingRevenue = false);
            }
          }
          
          return Dialog(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
            child: Container(
              width: MediaQuery.of(context).size.width * 0.9,
              constraints: const BoxConstraints(maxWidth: 600, maxHeight: 700),
              child: Form(
                key: formKey,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // Header
                    Container(
                      padding: const EdgeInsets.all(20),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.primary,
                        borderRadius: const BorderRadius.only(
                          topLeft: Radius.circular(20),
                          topRight: Radius.circular(20),
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.extension, color: theme.colorScheme.onPrimary),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              isEdit ? appL10n().aMarketplacePluginsAdminPageEditPlugin : appL10n().aMarketplacePluginsAdminPageNewPlugin,
                              style: theme.textTheme.titleLarge?.copyWith(
                                color: theme.colorScheme.onPrimary,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                          IconButton(
                            icon: Icon(Icons.close, color: theme.colorScheme.onPrimary),
                            onPressed: () => Navigator.pop(context),
                          ),
                        ],
                      ),
                    ),
                    // Body
                    Expanded(
                      child: SingleChildScrollView(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            TextFormField(
                              controller: codeController,
                              decoration: InputDecoration(
                                labelText: appL10n().aMarketplacePluginsAdminPagePluginCode,
                                prefixIcon: const Icon(Icons.code_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                              enabled: !isEdit,
                              validator: (v) => v?.isEmpty ?? true ? appL10n().codeRequired : null,
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: nameController,
                              decoration: InputDecoration(
                                labelText: appL10n().aMarketplacePluginsAdminPagePluginName,
                                prefixIcon: const Icon(Icons.label_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                              validator: (v) => v?.isEmpty ?? true ? appL10n().monNameIsRequired : null,
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: descriptionController,
                              decoration: InputDecoration(
                                labelText: appL10n().reportTemplateFieldDescription,
                                prefixIcon: const Icon(Icons.description_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                              maxLines: 3,
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: categoryController,
                              decoration: InputDecoration(
                                labelText: appL10n().category,
                                prefixIcon: const Icon(Icons.category_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: iconUrlController,
                              decoration: InputDecoration(
                                labelText: appL10n().aMarketplacePluginsAdminPageIconUrl,
                                prefixIcon: const Icon(Icons.image_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: trialDaysController,
                              decoration: InputDecoration(
                                labelText: appL10n().aMarketplacePluginsAdminPageTrialDaysForExample7,
                                prefixIcon: const Icon(Icons.free_breakfast_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                                helperText: appL10n().aMarketplacePluginsAdminPageLeaveEmptyToDisableTheTrial,
                              ),
                              keyboardType: const TextInputType.numberWithOptions(decimal: false),
                              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              key: const Key('marketplace-revenue-business-code'),
                              initialValue: revenueCode,
                              keyboardType: TextInputType.number,
                              decoration: InputDecoration(
                                labelText: adminTx(context, 'کد کسب‌وکار', 'Business code'),
                                helperText: adminTx(
                                  context,
                                  'مبلغ خرید موفق به کیف پول این کسب‌وکار واریز می‌شود. تعیین مقصد اختیاری است.',
                                  'Successful purchases are credited to this business wallet. The recipient is optional.',
                                ),
                                helperMaxLines: 3,
                                errorText: revenueError,
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                suffixIcon: IconButton(
                                  tooltip: adminTx(context, 'بررسی کد کسب‌وکار', 'Verify business code'),
                                  onPressed: checkingRevenue || revenueCode.trim().isEmpty
                                      ? null
                                      : checkRevenueRecipient,
                                  icon: const Icon(Icons.search),
                                ),
                              ),
                              onChanged: (value) => setDialogState(() {
                                revenueCode = value;
                                verifiedRevenueCode = null;
                                revenueName = null;
                                revenueError = null;
                              }),
                              onFieldSubmitted: (_) {
                                if (!checkingRevenue && revenueCode.trim().isNotEmpty) {
                                  checkRevenueRecipient();
                                }
                              },
                            ),
                            if (revenueName != null)
                              Padding(
                                padding: const EdgeInsets.only(top: 8),
                                child: Text(adminTx(context, 'مقصد واریز $revenueName', 'Recipient $revenueName')),
                              ),
                            const SizedBox(height: 16),
                            CheckboxListTile(
                              title: Text(appL10n().aMarketplacePluginsAdminPageEnabledInTheSystem),
                              subtitle: Text(appL10n().aMarketplacePluginsAdminPageWhenOffThePluginWorksFor),
                              value: isActive,
                              onChanged: (v) => setDialogState(() => isActive = v ?? true),
                            ),
                            CheckboxListTile(
                              title: Text(appL10n().aMarketplacePluginsAdminPageShowInTheMarketplace),
                              subtitle: Text(appL10n().aMarketplacePluginsAdminPageVisibleInTheCatalogBusinessesCan),
                              value: listedInMarketplace,
                              onChanged: (v) => setDialogState(() => listedInMarketplace = v ?? true),
                            ),
                            CheckboxListTile(
                              title: Text(appL10n().aMarketplacePluginsAdminPageEnabledForEveryBusiness),
                              subtitle: Text(appL10n().aMarketplacePluginsAdminPageStaysOnForCurrentAndFuture),
                              value: enabledForAllBusinesses,
                              onChanged: (v) => setDialogState(() => enabledForAllBusinesses = v ?? false),
                            ),
                            CheckboxListTile(
                              title: Text(appL10n().aMarketplacePluginsAdminPageTrialAllowed),
                              subtitle: Text(appL10n().aMarketplacePluginsAdminPageAllowTheFreeTrial),
                              value: trialAllowed,
                              onChanged: (v) => setDialogState(() => trialAllowed = v ?? false),
                            ),
                          ],
                        ),
                      ),
                    ),
                    // Footer
                    Container(
                      padding: const EdgeInsets.all(20),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.surfaceContainerHighest,
                        borderRadius: const BorderRadius.only(
                          bottomLeft: Radius.circular(20),
                          bottomRight: Radius.circular(20),
                        ),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          TextButton(
                            onPressed: () => Navigator.pop(context),
                            child: Text(appL10n().aiVoiceAdminCancel),
                          ),
                          const SizedBox(width: 12),
                          FilledButton(
                            onPressed: canSave ? () async {
                              if (!(formKey.currentState?.validate() ?? false)) return;
                              
                              try {
                                final trialDaysValue = trialDaysController.text.trim().isEmpty
                                    ? null
                                    : int.tryParse(trialDaysController.text.trim());
                                
                                final data = <String, dynamic>{
                                  'code': codeController.text.trim(),
                                  'name': nameController.text.trim(),
                                  'description': descriptionController.text.trim().isEmpty 
                                      ? null 
                                      : descriptionController.text.trim(),
                                  'category': categoryController.text.trim().isEmpty 
                                      ? null 
                                      : categoryController.text.trim(),
                                  'icon_url': iconUrlController.text.trim().isEmpty 
                                      ? null 
                                      : iconUrlController.text.trim(),
                                  'is_active': isActive,
                                  'listed_in_marketplace': listedInMarketplace,
                                  'enabled_for_all_businesses': enabledForAllBusinesses,
                                  'trial_allowed': trialAllowed && trialDaysValue != null && trialDaysValue > 0,
                                  'trial_days': trialDaysValue,
                                  'revenue_business_code': verifiedRevenueCode,
                                };

                                if (isEdit) {
                                  await _marketplaceService.updatePlugin(initialData!['id'], data);
                                } else {
                                  await _marketplaceService.createPlugin(data);
                                }

                                if (!context.mounted) return;
                                Navigator.pop(context);
                                _load();
                                SnackBarHelper.show(
                                  context,
                                  message: isEdit ? appL10n().aMarketplacePluginsAdminPagePluginSaved : appL10n().aMarketplacePluginsAdminPagePluginCreated,
                                  backgroundColor: SemanticColorResolver.positive(context),
                                );
                              } catch (e) {
                                if (!context.mounted) return;
                                SnackBarHelper.show(
                                  context,
                                  message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'),
                                  backgroundColor: SemanticColorResolver.negative(context),
                                );
                              }
                            } : null,
                            child: Text(isEdit ? appL10n().save : appL10n().create),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _showCreatePlanDialog(int pluginId) async {
    await _showPlanFormDialog(pluginId: pluginId);
  }

  Future<void> _showEditPlanDialog(int pluginId, Map<String, dynamic> plan) async {
    await _showPlanFormDialog(pluginId: pluginId, initialData: plan);
  }

  Future<void> _showPlanFormDialog({
    required int pluginId,
    Map<String, dynamic>? initialData,
  }) async {
    final isEdit = initialData != null;
    final formKey = GlobalKey<FormState>();
    
    final priceController = TextEditingController(text: initialData?['price']?.toString() ?? '0');
    String selectedPeriod = initialData?['period'] ?? 'monthly';
    int? selectedCurrencyId = initialData?['currency_id'];
    bool isActive = initialData?['is_active'] ?? true;

    await showGlassDialog(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) {
          final theme = Theme.of(context);
          
          return Dialog(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
            child: Container(
              width: MediaQuery.of(context).size.width * 0.9,
              constraints: const BoxConstraints(maxWidth: 500, maxHeight: 500),
              child: Form(
                key: formKey,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(20),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.primary,
                        borderRadius: const BorderRadius.only(
                          topLeft: Radius.circular(20),
                          topRight: Radius.circular(20),
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.attach_money, color: theme.colorScheme.onPrimary),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              isEdit ? appL10n().monEditPlan : appL10n().aMarketplacePluginsAdminPageNewPlan,
                              style: theme.textTheme.titleLarge?.copyWith(
                                color: theme.colorScheme.onPrimary,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                          IconButton(
                            icon: Icon(Icons.close, color: theme.colorScheme.onPrimary),
                            onPressed: () => Navigator.pop(context),
                          ),
                        ],
                      ),
                    ),
                    Expanded(
                      child: SingleChildScrollView(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            DropdownButtonFormField<String>(
                              value: selectedPeriod,
                              decoration: InputDecoration(
                                labelText: appL10n().aMarketplacePluginsAdminPagePeriod,
                                prefixIcon: const Icon(Icons.calendar_today_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                              items: [
                                DropdownMenuItem(value: 'monthly', child: Text(appL10n().systemReportGranularityMonth)),
                                DropdownMenuItem(value: 'yearly', child: Text(appL10n().pluginMarketplacePlanYearly)),
                                DropdownMenuItem(value: 'lifetime', child: Text(appL10n().pluginMarketplacePlanLifetime)),
                              ],
                              onChanged: (v) => setDialogState(() => selectedPeriod = v ?? 'monthly'),
                            ),
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: priceController,
                              decoration: InputDecoration(
                                labelText: appL10n().aMarketplacePluginsAdminPagePrice,
                                prefixIcon: const Icon(Icons.attach_money_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'^\d+\.?\d{0,2}'))],
                              validator: (v) {
                                if (v?.isEmpty ?? true) return appL10n().aDocumentMonetizationPagePriceIsRequired;
                                final val = double.tryParse(v!);
                                if (val == null || val < 0) return appL10n().aMarketplacePluginsAdminPageInvalidPrice;
                                return null;
                              },
                            ),
                            const SizedBox(height: 16),
                            DropdownButtonFormField<int>(
                              value: selectedCurrencyId,
                              decoration: InputDecoration(
                                labelText: appL10n().loanFacilityFieldCurrency,
                                prefixIcon: const Icon(Icons.currency_exchange_outlined),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                                filled: true,
                              ),
                              items: _currencies.map((c) => DropdownMenuItem<int>(
                                value: c['id'] as int?,
                                child: Text('${c['title']} (${c['code']})'),
                              )).toList(),
                              onChanged: (v) => setDialogState(() => selectedCurrencyId = v),
                              validator: (v) => v == null ? appL10n().aMarketplacePluginsAdminPageCurrencyIsRequired : null,
                            ),
                            const SizedBox(height: 16),
                            CheckboxListTile(
                              title: Text(appL10n().isActive),
                              value: isActive,
                              onChanged: (v) => setDialogState(() => isActive = v ?? true),
                            ),
                          ],
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.all(20),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.surfaceContainerHighest,
                        borderRadius: const BorderRadius.only(
                          bottomLeft: Radius.circular(20),
                          bottomRight: Radius.circular(20),
                        ),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          TextButton(
                            onPressed: () => Navigator.pop(context),
                            child: Text(appL10n().aiVoiceAdminCancel),
                          ),
                          const SizedBox(width: 12),
                          FilledButton(
                            onPressed: () async {
                              if (!(formKey.currentState?.validate() ?? false)) return;
                              if (selectedCurrencyId == null) {
                                SnackBarHelper.show(context, message: appL10n().aMarketplacePluginsAdminPageSelectACurrency, backgroundColor: SemanticColorResolver.negative(context));
                                return;
                              }
                              
                              try {
                                final data = <String, dynamic>{
                                  'period': selectedPeriod,
                                  'price': double.parse(priceController.text),
                                  'currency_id': selectedCurrencyId,
                                  'is_active': isActive,
                                };

                                if (isEdit) {
                                  await _marketplaceService.updatePluginPlan(initialData!['id'], data);
                                } else {
                                  await _marketplaceService.createPluginPlan(pluginId, data);
                                }

                                if (!context.mounted) return;
                                Navigator.pop(context);
                                _load();
                                SnackBarHelper.show(
                                  context,
                                  message: isEdit ? appL10n().aMarketplacePluginsAdminPagePlanSaved : appL10n().aMarketplacePluginsAdminPagePlanCreated,
                                  backgroundColor: SemanticColorResolver.positive(context),
                                );
                              } catch (e) {
                                if (!context.mounted) return;
                                SnackBarHelper.show(
                                  context,
                                  message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'),
                                  backgroundColor: SemanticColorResolver.negative(context),
                                );
                              }
                            },
                            child: Text(isEdit ? appL10n().save : appL10n().create),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _deletePlugin(int pluginId) async {
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().aMarketplacePluginsAdminPageConfirmDelete),
        content: Text(appL10n().aMarketplacePluginsAdminPageDeleteThisPlugin),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(appL10n().aiVoiceAdminCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      await _marketplaceService.deletePlugin(pluginId);
      _load();
      SnackBarHelper.show(context, message: appL10n().aMarketplacePluginsAdminPagePluginDeleted, backgroundColor: SemanticColorResolver.positive(context));
    } catch (e) {
      SnackBarHelper.show(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), backgroundColor: SemanticColorResolver.negative(context));
    }
  }

  Future<void> _deletePlan(int planId) async {
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().aMarketplacePluginsAdminPageConfirmDelete),
        content: Text(appL10n().aMarketplacePluginsAdminPageDeleteThisPlan),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(appL10n().aiVoiceAdminCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      await _marketplaceService.deletePluginPlan(planId);
      _load();
      SnackBarHelper.show(context, message: appL10n().aMarketplacePluginsAdminPagePlanDeleted, backgroundColor: SemanticColorResolver.positive(context));
    } catch (e) {
      SnackBarHelper.show(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), backgroundColor: SemanticColorResolver.negative(context));
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_loading) {
      return AdminCompactScaffold(
        title: appL10n().aMarketplacePluginsAdminPageMarketplacePlugins,
        subtitle: appL10n().aMarketplacePluginsAdminPagePluginCatalogAndPlans,
        actions: _appBarSyncActions(),
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    if (_error != null) {
      return AdminCompactScaffold(
        title: appL10n().aMarketplacePluginsAdminPageMarketplacePlugins,
        subtitle: appL10n().aMarketplacePluginsAdminPagePluginCatalogAndPlans,
        actions: _appBarSyncActions(),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text('${appL10n().error}: $_error', style: TextStyle(color: SemanticColorResolver.negative(context))),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: _load,
                child: Text(appL10n().loanFacilityRetry),
              ),
            ],
          ),
        ),
      );
    }

    return AdminCompactScaffold(
      title: appL10n().aMarketplacePluginsAdminPageMarketplacePlugins,
      subtitle: appL10n().aMarketplacePluginsAdminPagePluginCatalogAndPlans,
      actions: _appBarSyncActions(),
      body: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _plugins.length,
        itemBuilder: (context, index) {
          final plugin = _plugins[index];
          final plans = (plugin['plans'] as List?)?.cast<Map<String, dynamic>>() ?? [];
          
          return Card(
            margin: const EdgeInsets.only(bottom: 16),
            child: ExpansionTile(
              leading: Icon(Icons.extension, color: theme.colorScheme.primary),
              title: Text(plugin['name'] ?? '-'),
              subtitle: Text(
                [
                  plugin['code'] ?? '-',
                  if (plugin['is_active'] != true) appL10n().aMarketplacePluginsAdminPageDisabled,
                  if (plugin.containsKey('listed_in_marketplace') &&
                      !marketplaceJsonBool(plugin['listed_in_marketplace']))
                    appL10n().aMarketplacePluginsAdminPageHiddenFromMarketplace,
                  if (marketplaceJsonBool(plugin['enabled_for_all_businesses'])) appL10n().aMarketplacePluginsAdminPageGlobal,
                ].join(' • '),
              ),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  IconButton(
                    icon: Icon(Icons.edit),
                    onPressed: () => _showEditPluginDialog(plugin),
                  ),
                  IconButton(
                    icon: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
                    onPressed: () => _deletePlugin(plugin['id']),
                  ),
                ],
              ),
              children: [
                if (plugin['description'] != null)
                  Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(plugin['description']),
                  ),
                ListTile(
                  title: Text(appL10n().storageFilesPlans),
                  trailing: IconButton(
                    icon: const Icon(Icons.add),
                    onPressed: () => _showCreatePlanDialog(plugin['id']),
                  ),
                ),
                ...plans.map((plan) {
                  final period = plan['period'] ?? '-';
                  final periodLabel = period == 'monthly'
                      ? appL10n().systemReportGranularityMonth
                      : period == 'yearly'
                          ? appL10n().pluginMarketplacePlanYearly
                          : appL10n().pluginMarketplacePlanLifetime;
                  final price = (plan['price'] ?? 0).toDouble();
                  // پیدا کردن ارز
                  String currencyInfo = '';
                  if (plan['currency_id'] != null) {
                    final currencyId = (plan['currency_id'] as num?)?.toInt();
                    if (currencyId != null) {
                      final currency = _currencies.firstWhere(
                        (c) => (c['id'] as num?)?.toInt() == currencyId,
                        orElse: () => <String, dynamic>{},
                      );
                      if (currency.isNotEmpty) {
                        currencyInfo = ' - ${currency['symbol'] ?? currency['code'] ?? currency['title'] ?? ''}';
                      }
                    }
                  }
                  return ListTile(
                    title: Text('$periodLabel - ${formatWithThousands(price, decimalPlaces: 0)}$currencyInfo'),
                    subtitle: Text(appL10n().personDlgStatusP0('${plan['is_active'] == true ? 'فعال' : 'غیرفعال'}')),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          icon: Icon(Icons.edit),
                          onPressed: () => _showEditPlanDialog(plugin['id'], plan),
                        ),
                        IconButton(
                          icon: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
                          onPressed: () => _deletePlan(plan['id']),
                        ),
                      ],
                    ),
                  );
                }),
              ],
            ),
          );
        },
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _showCreatePluginDialog,
        icon: const Icon(Icons.add),
        label: Text(appL10n().aMarketplacePluginsAdminPageNewPlugin2),
      ),
    );
  }
}

