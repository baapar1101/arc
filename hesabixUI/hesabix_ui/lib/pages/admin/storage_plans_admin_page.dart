import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/storage_plan_service.dart';
import 'package:hesabix_ui/services/currency_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class StoragePlansAdminPage extends StatefulWidget {
  const StoragePlansAdminPage({super.key});

  @override
  State<StoragePlansAdminPage> createState() => _StoragePlansAdminPageState();
}

class _StoragePlansAdminPageState extends State<StoragePlansAdminPage> {
  late final StoragePlanService _planService;
  late final CurrencyService _currencyService;
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _plans = const <Map<String, dynamic>>[];
  List<Map<String, dynamic>> _currencies = const <Map<String, dynamic>>[];

  @override
  void initState() {
    super.initState();
    final api = ApiClient();
    _planService = StoragePlanService(api);
    _currencyService = CurrencyService(api);
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final plans = await _planService.listPlans();
      final currencies = await _currencyService.listCurrencies();
      setState(() {
        _plans = plans;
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

  Future<void> _showCreateDialog() async {
    await _showPlanFormDialog();
  }

  Future<void> _showEditDialog(Map<String, dynamic> plan) async {
    await _showPlanFormDialog(initialData: plan);
  }

  Future<void> _showPlanFormDialog({Map<String, dynamic>? initialData}) async {
    final isEdit = initialData != null;
    final formKey = GlobalKey<FormState>();
    
    final nameController = TextEditingController(text: initialData?['name'] ?? '');
    final codeController = TextEditingController(text: initialData?['code'] ?? '');
    final storageLimitController = TextEditingController(text: initialData?['storage_limit_gb']?.toString() ?? '');
    final periodMonthsController = TextEditingController(text: initialData?['period_months']?.toString() ?? '');
    final priceController = TextEditingController(text: initialData?['price']?.toString() ?? '0');
    final pricePerGbController = TextEditingController(text: initialData?['price_per_gb']?.toString() ?? '');
    final descriptionController = TextEditingController(text: initialData?['description'] ?? '');
    final gracePeriodController = TextEditingController(text: initialData?['grace_period_days']?.toString() ?? '30');
    
    String? selectedPeriod = initialData?['period'] ?? 'monthly';
    int? selectedCurrencyId = initialData?['currency_id'];
    bool isFree = initialData?['is_free'] ?? false;
    bool isActive = initialData?['is_active'] ?? true;

    await showGlassDialog(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) {
          final theme = Theme.of(context);
          final screenWidth = MediaQuery.of(context).size.width;
          final isDesktop = screenWidth > 768;
          
          return Dialog(
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(20),
            ),
            child: Container(
              width: screenWidth * (isDesktop ? 0.7 : 0.95),
              constraints: const BoxConstraints(
                maxWidth: 900,
                maxHeight: 800,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // Header
                  Container(
                    padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
                    decoration: BoxDecoration(
                      color: theme.colorScheme.surfaceContainerHighest,
                      borderRadius: const BorderRadius.only(
                        topLeft: Radius.circular(20),
                        topRight: Radius.circular(20),
                      ),
                    ),
                    child: Row(
                      children: [
                        Icon(
                          isEdit ? Icons.edit_outlined : Icons.add_circle_outline,
                          size: 18,
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            isEdit
                                ? appL10n().monEditPlan
                                : appL10n().newInstallmentPlan,
                            style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                          ),
                        ),
                        IconButton(
                          onPressed: () => Navigator.pop(context),
                          icon: const Icon(Icons.close, size: 18),
                        ),
                      ],
                    ),
                  ),
                  // Form Content
                  Flexible(
                    child: SingleChildScrollView(
                      padding: const EdgeInsets.all(24),
                      child: Form(
                        key: formKey,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            // Row 1: نام و کد
                            Row(
                              children: [
                                Expanded(
                                  child: TextFormField(
                                    controller: nameController,
                                    decoration: InputDecoration(
                                      labelText: appL10n().planName,
                                      prefixIcon: const Icon(Icons.label_outline),
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      filled: true,
                                      fillColor: theme.colorScheme.surfaceContainerHighest,
                                    ),
                                    validator: (v) => v?.isEmpty ?? true ? appL10n().monNameIsRequired : null,
                                  ),
                                ),
                                const SizedBox(width: 16),
                                Expanded(
                                  child: TextFormField(
                                    controller: codeController,
                                    decoration: InputDecoration(
                                      labelText: appL10n().aStoragePlansAdminPageUniqueCode,
                                      prefixIcon: const Icon(Icons.code_outlined),
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      filled: true,
                                      fillColor: theme.colorScheme.surfaceContainerHighest,
                                    ),
                                    enabled: !isEdit,
                                    validator: (v) => v?.isEmpty ?? true ? appL10n().codeRequired : null,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 20),
                            // Row 2: حجم و دوره
                            Row(
                              children: [
                                Expanded(
                                  child: TextFormField(
                                    controller: storageLimitController,
                                    decoration: InputDecoration(
                                      labelText: appL10n().aStoragePlansAdminPageStorageLimitGb,
                                      prefixIcon: const Icon(Icons.storage_outlined),
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      filled: true,
                                      fillColor: theme.colorScheme.surfaceContainerHighest,
                                    ),
                                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                    inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'^\d+\.?\d{0,3}'))],
                                    validator: (v) {
                                      if (v?.isEmpty ?? true) return appL10n().aStoragePlansAdminPageStorageLimitIsRequired;
                                      final val = double.tryParse(v!);
                                      if (val == null || val <= 0) return appL10n().aStoragePlansAdminPageValueMustBeGreaterThanZero;
                                      return null;
                                    },
                                  ),
                                ),
                                const SizedBox(width: 16),
                                Expanded(
                                  child: DropdownButtonFormField<String>(
                                    initialValue: selectedPeriod,
                                    decoration: InputDecoration(
                                      labelText: appL10n().systemReportPeriodColumn,
                                      prefixIcon: const Icon(Icons.calendar_today_outlined),
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      filled: true,
                                      fillColor: theme.colorScheme.surfaceContainerHighest,
                                    ),
                                    items: [
                                      DropdownMenuItem(value: 'monthly', child: Text(appL10n().systemReportGranularityMonth)),
                                      DropdownMenuItem(value: 'yearly', child: Text(appL10n().pluginMarketplacePlanYearly)),
                                      DropdownMenuItem(value: 'lifetime', child: Text(appL10n().pluginMarketplacePlanLifetime)),
                                    ],
                                    onChanged: (v) {
                                      setDialogState(() => selectedPeriod = v);
                                      if (v == 'lifetime') {
                                        periodMonthsController.clear();
                                      }
                                    },
                                  ),
                                ),
                              ],
                            ),
                            if (selectedPeriod != 'lifetime') ...[
                              const SizedBox(height: 20),
                              TextFormField(
                                controller: periodMonthsController,
                                decoration: InputDecoration(
                                  labelText: appL10n().aStoragePlansAdminPageMonths,
                                  prefixIcon: const Icon(Icons.numbers_outlined),
                                  border: OutlineInputBorder(
                                    borderRadius: BorderRadius.circular(12),
                                  ),
                                  filled: true,
                                  fillColor: theme.colorScheme.surfaceContainerHighest,
                                ),
                                keyboardType: TextInputType.number,
                                inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                                validator: (v) {
                                  if (selectedPeriod == 'lifetime') return null;
                                  if (v?.isEmpty ?? true) return appL10n().aStoragePlansAdminPageMonthCountIsRequired;
                                  final val = int.tryParse(v!);
                                  if (val == null || val <= 0) return appL10n().aStoragePlansAdminPageValueMustBeGreaterThanZero;
                                  return null;
                                },
                              ),
                            ],
                            const SizedBox(height: 20),
                            DropdownButtonFormField<int>(
                              initialValue: selectedCurrencyId,
                              decoration: InputDecoration(
                                labelText: appL10n().loanFacilitySummaryCurrency,
                                prefixIcon: const Icon(Icons.currency_exchange_outlined),
                                border: OutlineInputBorder(
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                filled: true,
                                fillColor: theme.colorScheme.surfaceContainerHighest,
                              ),
                              items: _currencies.map((c) => DropdownMenuItem<int>(
                                value: c['id'] as int?,
                                child: Text('${c['title']} (${c['code']})'),
                              )).toList(),
                              onChanged: (v) => setDialogState(() => selectedCurrencyId = v),
                              validator: (v) => v == null ? appL10n().aMarketplacePluginsAdminPageCurrencyIsRequired : null,
                            ),
                            const SizedBox(height: 20),
                            // Row 3: قیمت‌ها
                            Row(
                              children: [
                                Expanded(
                                  child: TextFormField(
                                    controller: priceController,
                                    decoration: InputDecoration(
                                      labelText: appL10n().aStoragePlansAdminPageTotalPrice,
                                      prefixIcon: const Icon(Icons.attach_money_outlined),
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      filled: true,
                                      fillColor: theme.colorScheme.surfaceContainerHighest,
                                    ),
                                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                    inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'^\d+\.?\d{0,2}'))],
                                    enabled: !isFree,
                                    validator: (v) {
                                      if (isFree) return null;
                                      if (v?.isEmpty ?? true) return appL10n().aDocumentMonetizationPagePriceIsRequired;
                                      final val = double.tryParse(v!);
                                      if (val == null || val < 0) return appL10n().aMarketplacePluginsAdminPageInvalidPrice;
                                      return null;
                                    },
                                  ),
                                ),
                                const SizedBox(width: 16),
                                Expanded(
                                  child: TextFormField(
                                    controller: pricePerGbController,
                                    decoration: InputDecoration(
                                      labelText: appL10n().aStoragePlansAdminPagePricePerExtraGb,
                                      prefixIcon: const Icon(Icons.price_check_outlined),
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      filled: true,
                                      fillColor: theme.colorScheme.surfaceContainerHighest,
                                    ),
                                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                    inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'^\d+\.?\d{0,2}'))],
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 20),
                            TextFormField(
                              controller: gracePeriodController,
                              decoration: InputDecoration(
                                labelText: appL10n().aStoragePlansAdminPageFileDeletionGraceDays,
                                prefixIcon: const Icon(Icons.timer_outlined),
                                border: OutlineInputBorder(
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                filled: true,
                                fillColor: theme.colorScheme.surfaceContainerHighest,
                              ),
                              keyboardType: TextInputType.number,
                              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                              validator: (v) {
                                if (v?.isEmpty ?? true) return appL10n().aStoragePlansAdminPageGracePeriodIsRequired;
                                final val = int.tryParse(v!);
                                if (val == null || val < 0) return appL10n().aStoragePlansAdminPageInvalidValue;
                                return null;
                              },
                            ),
                            const SizedBox(height: 20),
                            TextFormField(
                              controller: descriptionController,
                              decoration: InputDecoration(
                                labelText: appL10n().payPagePayerNote,
                                prefixIcon: const Icon(Icons.description_outlined),
                                border: OutlineInputBorder(
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                filled: true,
                                fillColor: theme.colorScheme.surfaceContainerHighest,
                              ),
                              maxLines: 3,
                            ),
                            const SizedBox(height: 24),
                            // Checkboxes
                            Row(
                              children: [
                                Expanded(
                                  child: Card(
                                    elevation: 0,
                                    color: theme.colorScheme.surfaceContainerHighest,
                                    shape: RoundedRectangleBorder(
                                      borderRadius: BorderRadius.circular(12),
                                      side: BorderSide(
                                        color: isFree 
                                            ? theme.colorScheme.primary 
                                            : theme.colorScheme.outline.withValues(alpha: 0.2),
                                        width: isFree ? 2 : 1,
                                      ),
                                    ),
                                    child: CheckboxListTile(
                                      title: Text(appL10n().free, style: const TextStyle(fontSize: 13)),
                                      value: isFree,
                                      onChanged: (v) {
                                        setDialogState(() {
                                          isFree = v ?? false;
                                          if (isFree) priceController.text = '0';
                                        });
                                      },
                                      controlAffinity: ListTileControlAffinity.leading,
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 16),
                                Expanded(
                                  child: Card(
                                    elevation: 0,
                                    color: theme.colorScheme.surfaceContainerHighest,
                                    shape: RoundedRectangleBorder(
                                      borderRadius: BorderRadius.circular(12),
                                      side: BorderSide(
                                        color: isActive 
                                            ? theme.colorScheme.primary 
                                            : theme.colorScheme.outline.withValues(alpha: 0.2),
                                        width: isActive ? 2 : 1,
                                      ),
                                    ),
                                    child: CheckboxListTile(
                                      title: Text(appL10n().isActive, style: const TextStyle(fontSize: 13)),
                                      value: isActive,
                                      onChanged: (v) => setDialogState(() => isActive = v ?? true),
                                      controlAffinity: ListTileControlAffinity.leading,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  // Footer Actions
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
                          style: TextButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                          ),
                          child: Text(appL10n().cancel),
                        ),
                        const SizedBox(width: 12),
                        FilledButton.icon(
                          onPressed: () async {
                if (!(formKey.currentState?.validate() ?? false)) return;
                if (selectedCurrencyId == null) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text(appL10n().loanFacilityValidationSelectCurrency)),
                  );
                  return;
                }

                try {
                  final data = <String, dynamic>{
                    'name': nameController.text.trim(),
                    'code': codeController.text.trim(),
                    'storage_limit_gb': double.parse(storageLimitController.text),
                    'period': selectedPeriod,
                    'period_months': selectedPeriod == 'lifetime' ? null : int.parse(periodMonthsController.text),
                    'price': double.parse(priceController.text),
                    'price_per_gb': pricePerGbController.text.isEmpty ? null : double.parse(pricePerGbController.text),
                    'is_free': isFree,
                    'is_active': isActive,
                    'currency_id': selectedCurrencyId,
                    'grace_period_days': int.parse(gracePeriodController.text),
                    'description': descriptionController.text.trim(),
                  };

                  if (isEdit) {
                    await _planService.updatePlan(initialData['id'], data);
                  } else {
                    await _planService.createPlan(data);
                  }

                  if (!context.mounted) return;
                  Navigator.pop(context);
                  _load();
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(isEdit
                          ? appL10n().aStoragePlansAdminPagePlanSaved
                          : appL10n().aStoragePlansAdminPagePlanCreated),
                      backgroundColor: SemanticColorResolver.positive(context),
                    ),
                  );
                } catch (e) {
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(ErrorExtractor.forContext(e, context)),
                      backgroundColor: SemanticColorResolver.negative(context),
                    ),
                  );
                }
                          },
                          icon: Icon(isEdit ? Icons.save_outlined : Icons.add_circle_outline, size: 18),
                          label: Text(isEdit ? appL10n().save : appL10n().create),
                          style: FilledButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _deletePlan(int planId) async {
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().monDeletePlan, style: const TextStyle(fontSize: 16)),
        content: Text(appL10n().aAiPlansAdminPageDeleteThisPlan),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(appL10n().cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      await _planService.deletePlan(planId);
      if (mounted) {
        _load();
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(appL10n().aMarketplacePluginsAdminPagePlanDeleted),
            backgroundColor: SemanticColorResolver.positive(context),
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(ErrorExtractor.forContext(e, context)),
            backgroundColor: SemanticColorResolver.negative(context),
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return AdminCompactScaffold(
      title: appL10n().settingsStoragePlans,
      subtitle: appL10n().aStoragePlansAdminPageFileStoragePackages,
      actions: [
        IconButton(
          tooltip: appL10n().newInstallmentPlan,
          onPressed: _showCreateDialog,
          icon: const Icon(Icons.add, size: 20),
        ),
        IconButton(
          tooltip: appL10n().workflowRefresh,
          onPressed: _load,
          icon: const Icon(Icons.refresh, size: 20),
        ),
      ],
      body: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Text(_error!, style: const TextStyle(fontSize: 12)),
                        const SizedBox(height: 12),
                        FilledButton(
                          onPressed: _load,
                          child: Text(appL10n().loanFacilityRetry),
                        ),
                      ],
                    ),
                  )
                : _plans.isEmpty
                    ? Center(
                        child: Text(
                          appL10n().monNoPlanIsRecorded,
                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                      )
                    : ListView.separated(
                        padding: context.settingsHub.pagePadding,
                        itemCount: _plans.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 8),
                        itemBuilder: (context, index) {
                          final plan = _plans[index];
                          final isActive = (plan['is_active'] ?? false) == true;
                          final isFree = plan['is_free'] == true;
                          final period = plan['period'] ?? 'monthly';
                          final periodText = switch (period) {
                            'yearly' => appL10n().pluginMarketplacePlanYearly,
                            'lifetime' => appL10n().pluginMarketplacePlanLifetime,
                            _ => appL10n().systemReportGranularityMonth,
                          };
                          final months = plan['period_months'];
                          final periodLine = months == null
                              ? periodText
                              : '$periodText ($months ${appL10n().productCommercialInsightsBucketMonth})';
                          final price = isFree
                              ? appL10n().free
                              : '${plan['price']} ${plan['currency_code'] ?? ''}';

                          return Card(
                            elevation: 0,
                            child: ExpansionTile(
                              tilePadding: const EdgeInsets.symmetric(horizontal: 12),
                              leading: Icon(
                                isActive ? Icons.check_circle : Icons.cancel,
                                size: 18,
                                color: isActive ? SemanticColorResolver.positive(context) : theme.colorScheme.outline,
                              ),
                              title: Text(
                                plan['name'] ?? '-',
                                style: context.settingsHub.cardTitleStyle(
                                  theme.textTheme,
                                  color: isActive ? theme.colorScheme.onSurface : theme.colorScheme.outline,
                                ),
                              ),
                              subtitle: Text(
                                '${plan['code'] ?? '-'} · ${plan['storage_limit_gb']} GB · $periodLine · $price',
                                style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                              ),
                              trailing: Wrap(
                                spacing: 0,
                                children: [
                                  IconButton(
                                    tooltip: appL10n().reportTemplateEdit,
                                    onPressed: () => _showEditDialog(plan),
                                    icon: const Icon(Icons.edit_outlined, size: 18),
                                  ),
                                  IconButton(
                                    tooltip: appL10n().reportTemplateDelete,
                                    onPressed: () => _deletePlan(plan['id']),
                                    icon: Icon(Icons.delete_outline, size: 18, color: SemanticColorResolver.negative(context)),
                                  ),
                                ],
                              ),
                              children: [
                                Padding(
                                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      if (plan['price_per_gb'] != null)
                                        Text(
                                          '${appL10n().aStoragePlansAdminPageExtraGb}: ${plan['price_per_gb']} ${plan['currency_code'] ?? ''}',
                                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                                        ),
                                      if (plan['description'] != null)
                                        Text('${plan['description']}', style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant)),
                                      const SizedBox(height: 8),
                                      Wrap(
                                        spacing: 8,
                                        children: [
                                          _buildInfoChip(appL10n().aStoragePlansAdminPageGrace, '${plan['grace_period_days']} ${appL10n().productCommercialInsightsBucketDay}'),
                                          _buildInfoChip(appL10n().loanFacilitySummaryStatus, isActive ? appL10n().isActive : appL10n().authChannelUnavailable),
                                          _buildInfoChip(appL10n().categoryType, isFree ? appL10n().free : appL10n().aStoragePlansAdminPagePaid),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          );
                        },
                      ),
    );
  }

  Widget _buildInfoChip(String label, String value) {
    return Chip(
      label: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 10),
          ),
          Text(
            value,
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
        ],
      ),
    );
  }
}

