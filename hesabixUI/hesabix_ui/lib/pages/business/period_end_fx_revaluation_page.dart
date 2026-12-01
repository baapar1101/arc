import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/number_formatters.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/business_subpage_back_leading.dart';
import 'package:hesabix_ui/widgets/multi_currency_gate.dart';

/// تسعیر پایان دوره — پیش‌نمایش و ایجاد سند تعدیلی (نقدی / اشخاص / چک).
class PeriodEndFxRevaluationPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const PeriodEndFxRevaluationPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<PeriodEndFxRevaluationPage> createState() =>
      _PeriodEndFxRevaluationPageState();
}

class _PeriodEndFxRevaluationPageState extends State<PeriodEndFxRevaluationPage> {
  final _api = ApiClient();
  bool _loading = false;
  bool _creating = false;
  Map<String, dynamic>? _preview;

  bool get _canAdd =>
      widget.authStore.hasBusinessPermission('currency_revaluation', 'add');

  Map<String, String> _kindLabels(BuildContext context) {
    final t = AppLocalizations.of(context);
    return {
      'bank': t.accountTypeBank,
      'cash_register': t.cashBox,
      'petty_cash': t.fixedAssetsCounterpartyPetty,
      'person': t.people,
      'check': t.checks,
    };
  }

  static const _kindOrder = <String>[
    'bank',
    'cash_register',
    'petty_cash',
    'person',
    'check',
  ];

  Future<void> _loadPreview() async {
    setState(() => _loading = true);
    try {
      final res = await _api.get<Map<String, dynamic>>(
        '/api/v1/businesses/${widget.businessId}/period-end-fx-revaluation/preview',
      );
      final data = res.data?['data'] ?? res.data;
      setState(() {
        _preview = data is Map ? Map<String, dynamic>.from(data) : null;
      });
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.forContext(e, context),
        );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _createDocument() async {
    if (!_canAdd) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).fxPerCreateRevaluationDocument),
        content: Text(
          '${AppLocalizations.of(context).fxPerAManualAdjustingDocumentIsCreated}${AppLocalizations.of(context).fxPerTheNativeCurrencyBalanceDoesNot}',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(AppLocalizations.of(context).create),
          ),
        ],
      ),
    );
    if (ok != true) return;

    setState(() => _creating = true);
    try {
      final res = await _api.post<Map<String, dynamic>>(
        '/api/v1/businesses/${widget.businessId}/period-end-fx-revaluation',
        data: {},
      );
      final data = res.data?['data'] ?? res.data;
      final doc = data is Map ? data['document'] : null;
      final code = doc is Map ? doc['code']?.toString() : null;
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: code != null
              ? AppLocalizations.of(context).fxPerRevaluationDocumentP0WasCreated('${code}')
              : AppLocalizations.of(context).fxPerRevaluationDocumentCreated,
        );
        await _loadPreview();
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.forContext(e, context),
        );
      }
    } finally {
      if (mounted) setState(() => _creating = false);
    }
  }

  @override
  void initState() {
    super.initState();
    if (widget.authStore.isMultiCurrency) {
      _loadPreview();
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).fxPerPeriodEndRevaluation),
        leading: businessSubpageBackLeading(context, widget.businessId),
        actions: [
          IconButton(
            onPressed: _loading ? null : _loadPreview,
            icon: const Icon(Icons.refresh),
            tooltip: AppLocalizations.of(context).workflowRefresh,
          ),
        ],
      ),
      body: MultiCurrencyGate(
        isMultiCurrency: widget.authStore.isMultiCurrency,
        singleCurrencyChild: Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Text(
              AppLocalizations.of(context).fxPerThisSectionIsOnlyActiveFor,
              textAlign: TextAlign.center,
            ),
          ),
        ),
        child: _loading && _preview == null
            ? const Center(child: CircularProgressIndicator())
            : _buildBody(theme),
      ),
      floatingActionButton: widget.authStore.isMultiCurrency && _canAdd
          ? FloatingActionButton.extended(
              onPressed: _creating || _loading ? null : _createDocument,
              icon: _creating
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.post_add),
              label: Text(AppLocalizations.of(context).fxPerCreateRevaluationDocument),
            )
          : null,
    );
  }

  Widget _buildBody(ThemeData theme) {
    final p = _preview;
    if (p == null) {
      return Center(child: Text(AppLocalizations.of(context).barcodeLabelPreviewEmpty));
    }
    final positions = (p['positions'] as List?) ?? const [];
    final base = p['base_currency'] is Map
        ? Map<String, dynamic>.from(p['base_currency'] as Map)
        : <String, dynamic>{};
    final baseCode = base['code']?.toString() ?? AppLocalizations.of(context).invLeftBase;

    final grouped = <String, List<Map<String, dynamic>>>{};
    for (final raw in positions) {
      final row = Map<String, dynamic>.from(raw as Map);
      final kind = row['kind']?.toString() ?? 'other';
      grouped.putIfAbsent(kind, () => []).add(row);
    }

    final orderedKinds = [
      ..._kindOrder.where(grouped.containsKey),
      ...grouped.keys.where((k) => !_kindOrder.contains(k)),
    ];

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          '${AppLocalizations.of(context).fxPerMonetaryFxBalancesBankCashPetty('${baseCode}')}${AppLocalizations.of(context).fxPerTheNativeCurrencyStockDoesNot}',
          style: theme.textTheme.bodyMedium,
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 16,
          runSpacing: 8,
          children: [
            _chip(
              theme,
              AppLocalizations.of(context).fxPerAdjustableItems,
              '${p['adjustable_count'] ?? 0}',
            ),
            _chip(
              theme,
              AppLocalizations.of(context).fxPerUnrealizedGain,
              formatWithThousands(
                num.tryParse('${p['total_unrealized_gain_base']}') ?? 0,
                decimalPlaces: 0,
              ),
            ),
            _chip(
              theme,
              AppLocalizations.of(context).fxPerUnrealizedLoss,
              formatWithThousands(
                num.tryParse('${p['total_unrealized_loss_base']}') ?? 0,
                decimalPlaces: 0,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        if (positions.isEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 32),
            child: Text(
              AppLocalizations.of(context).fxPerNoOpenFxBalanceWasFound,
              style: theme.textTheme.bodyLarge,
              textAlign: TextAlign.center,
            ),
          )
        else
          ...orderedKinds.expand((kind) {
            final rows = grouped[kind] ?? const [];
            final label = _kindLabels(context)[kind] ?? kind;
            return [
              Padding(
                padding: const EdgeInsets.only(top: 8, bottom: 8),
                child: Text(
                  '$label (${rows.length})',
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              ...rows.map((row) => _positionTile(theme, row)),
            ];
          }),
        const SizedBox(height: 72),
      ],
    );
  }

  Widget _positionTile(ThemeData theme, Map<String, dynamic> row) {
    final skipped = row['skipped'] == true;
    final err = row['error']?.toString();
    final adj = num.tryParse('${row['adjustment_base']}') ?? 0;
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        title: Text(row['name']?.toString() ?? ''),
        subtitle: Text(
          [
            '${row['currency_code'] ?? row['currency_id']}',
            AppLocalizations.of(context).fxPerNativeBalanceP0('${formatWithThousands(num.tryParse('${row['native_balance']}') ?? 0, decimalPlaces: 2)}'),
            if (err != null) AppLocalizations.of(context).docDlgErrorP0('${err}'),
            if (row['needs_backfill_warning'] == true)
              AppLocalizations.of(context).fxPerWarningBaseBookValueIsIncomplete,
          ].join('\n'),
        ),
        isThreeLine: true,
        trailing: Text(
          skipped ? AppLocalizations.of(context).fxPerNoAdjustment : formatWithThousands(adj, decimalPlaces: 0),
          style: theme.textTheme.titleSmall?.copyWith(
            color: skipped
                ? theme.colorScheme.outline
                : (adj >= 0
                    ? theme.colorScheme.primary
                    : theme.colorScheme.error),
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
    );
  }

  Widget _chip(ThemeData theme, String label, String value) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: theme.textTheme.labelSmall),
          Text(value, style: theme.textTheme.titleMedium),
        ],
      ),
    );
  }
}
