import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/permission_guard.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/business_currency_rate_service.dart';
import 'package:hesabix_ui/services/business_fx_global_rate_service.dart';
import 'package:hesabix_ui/services/currency_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';
import 'package:hesabix_ui/widgets/data_table/data_table.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';

/// مدیریت تاریخچه نرخ تسعیر ارزهای فعال نسبت به ارز اصلی؛ چند نرخ در یک روز با زمان مؤثر متفاوت مجاز است.
class CurrencyRevaluationPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController calendarController;

  const CurrencyRevaluationPage({
    super.key,
    required this.businessId,
    required this.authStore,
    required this.calendarController,
  });

  @override
  State<CurrencyRevaluationPage> createState() => _CurrencyRevaluationPageState();
}

class _CurrencyRevaluationPageState extends State<CurrencyRevaluationPage> {
  late final BusinessCurrencyRateService _service;
  late final CurrencyService _currencyService;
  late final BusinessFxGlobalRateService _globalFxService;
  static final _dtFmt = DateFormat('yyyy-MM-dd HH:mm');
  int _listVersion = 0;

  bool get _canAdd => widget.authStore.hasBusinessPermission('currency_revaluation', 'add');
  bool get _canEdit => widget.authStore.hasBusinessPermission('currency_revaluation', 'edit');
  bool get _canDelete => widget.authStore.hasBusinessPermission('currency_revaluation', 'delete');

  List<Map<String, dynamic>> _secondaryCurrencies = [];
  int? _filterCurrencyId;

  @override
  void initState() {
    super.initState();
    _service = BusinessCurrencyRateService(ApiClient());
    _currencyService = CurrencyService(ApiClient());
    _globalFxService = BusinessFxGlobalRateService(ApiClient());
    _loadCurrencies();
  }

  Future<void> _loadCurrencies() async {
    try {
      final list = await _currencyService.listBusinessCurrencies(businessId: widget.businessId);
      final secondary = <Map<String, dynamic>>[];
      for (final c in list) {
        if (c['is_default'] != true) {
          secondary.add(c);
        }
      }
      if (mounted) {
        setState(() => _secondaryCurrencies = secondary);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).fxRevLoadingCurrenciesP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  void _bumpListVersion() {
    if (mounted) {
      setState(() => _listVersion++);
    }
  }

  Future<void> _openApplyFromGlobal() async {
    if (!_canAdd) return;
    if (_secondaryCurrencies.isEmpty) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).fxRevFirstAddExtraCurrenciesToThe,
        );
      }
      return;
    }
    try {
      final payload = await _globalFxService.latest(businessId: widget.businessId);
      final items = (payload['items'] as List? ?? const [])
          .map((e) => Map<String, dynamic>.from(e as Map))
          .toList();
      if (!mounted) return;
      if (items.isEmpty) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).fxRevNoSnapshotRateWasFoundFor,
        );
        return;
      }
      if (payload['stale'] == true) {
        final age = payload['max_age_hours'];
        final cont = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Text(AppLocalizations.of(context).invTxStaleSnapshot),
            content: Text(
              AppLocalizations.of(context).invTxTheLastCentralFetchWasAbout('${age ?? '—'}'),
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
              FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).authContinue)),
            ],
          ),
        );
        if (cont != true || !mounted) return;
      }
      final selected = <int>{
        for (final it in items)
          if (it['business_currency_id'] != null) (it['business_currency_id'] as num).toInt(),
      };
      final apply = await showDialog<bool>(
        context: context,
        builder: (ctx) {
          return StatefulBuilder(
            builder: (context, setLocal) {
              return AlertDialog(
                title: Text(AppLocalizations.of(context).fxRevQuickSaveFromDailyRate),
                content: SizedBox(
                  width: 480,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        AppLocalizations.of(context).fxRevRatesAreReadFromTheCentral,
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                      const SizedBox(height: 8),
                      ConstrainedBox(
                        constraints: BoxConstraints(
                          maxHeight: MediaQuery.sizeOf(context).height * 0.45,
                        ),
                        child: ListView(
                          shrinkWrap: true,
                          children: [
                            for (final it in items)
                              CheckboxListTile(
                                value: selected.contains(
                                  (it['business_currency_id'] as num?)?.toInt(),
                                ),
                                onChanged: (v) {
                                  final id = (it['business_currency_id'] as num?)?.toInt();
                                  if (id == null) return;
                                  setLocal(() {
                                    if (v == true) {
                                      selected.add(id);
                                    } else {
                                      selected.remove(id);
                                    }
                                  });
                                },
                                title: Text(
                                  AppLocalizations.of(context).fxRevP0RateToBase('${it['currency_code']}')
                                  '${it['rate_to_base'] != null ? formatFxRateForDisplay(it['rate_to_base']) : '—'}',
                                ),
                                subtitle: Text(
                                  AppLocalizations.of(context).fxRevSnapshotP0P1('${it['fetched_at'] ?? '—'}', '${it['name_fa'] ?? ''}'),
                                ),
                              ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                actions: [
                  TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
                  FilledButton(
                    onPressed: selected.isEmpty ? null : () => Navigator.pop(ctx, true),
                    child: Text(AppLocalizations.of(context).fxRevSaveRates),
                  ),
                ],
              );
            },
          );
        },
      );
      if (apply != true || !mounted) return;
      final bodyItems = <Map<String, dynamic>>[
        for (final it in items)
          if (selected.contains((it['business_currency_id'] as num?)?.toInt()))
            {
              'currency_id': it['business_currency_id'],
              'symbol': it['symbol'],
            },
      ];
      final result = await _globalFxService.applyFromGlobal(
        businessId: widget.businessId,
        items: bodyItems,
      );
      if (!mounted) return;
      final n = result['count'] ?? bodyItems.length;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).fxRevP0RevaluationRatesSaved('${n}'));
      _bumpListVersion();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  String _formatEffective(dynamic v) {
    if (v == null) return '—';
    if (v is String) {
      final d = DateTime.tryParse(v);
      if (d == null) return v;
      return _dtFmt.format(d.toLocal());
    }
    return '$v';
  }

  DateTime? _parseEffective(Map<String, dynamic> row) {
    final v = row['effective_at'];
    if (v is String) {
      return DateTime.tryParse(v);
    }
    return null;
  }

  int? _toInt(dynamic v) {
    if (v is int) return v;
    if (v is num) return v.toInt();
    if (v is String) return int.tryParse(v);
    return null;
  }

  Future<void> _openEdit({Map<String, dynamic>? row}) async {
    if (row == null && !_canAdd) return;
    if (row != null && !_canEdit) return;
    if (_secondaryCurrencies.isEmpty) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).fxRevFirstAddExtraCurrenciesToThe,
        );
      }
      return;
    }

    int? curId;
    if (row != null) {
      final x = row['currency_id'] ?? (row['currency'] is Map ? (row['currency'] as Map)['id'] : null);
      if (x is int) {
        curId = x;
      } else {
        curId = int.tryParse('$x');
      }
    } else {
      curId = _toInt(_secondaryCurrencies.first['id']);
    }
    var effective = _parseEffective(row ?? {}) ?? DateTime.now();
    final rateCtrl = TextEditingController(
      text: row != null && row['rate'] != null
          ? formatFxRateForDisplay(row['rate'])
          : '',
    );
    final noteCtrl = TextEditingController(
      text: row != null && row['note'] != null ? '${row['note']}' : '',
    );

    if (!context.mounted) return;
    final t = AppLocalizations.of(context);
    final cal = widget.calendarController;
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (context, setLocal) {
            return AlertDialog(
              title: Text(row == null ? t.add : t.edit),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      AppLocalizations.of(context).fxRev1CurrencyUnitRate1Unit,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    const SizedBox(height: 8),
                    DropdownButtonFormField<int>(
                      value: curId,
                      items: _secondaryCurrencies
                          .map(
                            (c) => DropdownMenuItem<int>(
                              value: _toInt(c['id']),
                              child: Text('${c['code'] ?? c['name']} — ${c['title'] ?? ''}'),
                            ),
                          )
                          .toList(),
                      onChanged: row != null
                          ? null
                          : (v) {
                              setLocal(() {
                                curId = v;
                              });
                            },
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).loanFacilitySummaryCurrency,
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 12),
                    DateInputField(
                      calendarController: cal,
                      value: effective,
                      labelText: AppLocalizations.of(context).fixedAssetsEffectiveDate,
                      hintText: AppLocalizations.of(context).selectDate,
                      firstDate: DateTime(2000),
                      lastDate: DateTime(2100),
                      onChanged: (d) {
                        if (d == null) return;
                        setLocal(() {
                          effective = DateTime(
                            d.year,
                            d.month,
                            d.day,
                            effective.hour,
                            effective.minute,
                            effective.second,
                            effective.millisecond,
                            effective.microsecond,
                          );
                        });
                      },
                    ),
                    const SizedBox(height: 4),
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.schedule),
                      title: Text(AppLocalizations.of(context).fxRevEffectiveTime),
                      subtitle: Text(
                        TimeOfDay.fromDateTime(effective).format(ctx),
                      ),
                      onTap: () async {
                        final tm = await showTimePicker(
                          context: context,
                          initialTime: TimeOfDay.fromDateTime(effective),
                        );
                        if (tm == null) return;
                        setLocal(() {
                          effective = DateTime(
                            effective.year,
                            effective.month,
                            effective.day,
                            tm.hour,
                            tm.minute,
                          );
                        });
                      },
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: rateCtrl,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).aAiEvalAdminPageRate,
                        hintText: AppLocalizations.of(context).fxRevExample5850025,
                        border: OutlineInputBorder(),
                      ),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      inputFormatters: const [
                        NumberInputFormatter(allowDecimal: true),
                      ],
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: noteCtrl,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).firewallNoteOptional,
                        border: OutlineInputBorder(),
                      ),
                      maxLines: 2,
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(context).pop(false),
                  child: Text(t.cancel),
                ),
                FilledButton(
                  onPressed: () => Navigator.of(context).pop(true),
                  child: Text(t.save),
                ),
              ],
            );
          },
        );
      },
    );
    if (result != true) {
      return;
    }
    if (!mounted) {
      return;
    }
    if (curId == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).loanFacilityValidationSelectCurrency);
      return;
    }
    final rateStr = rateCtrl.text.trim();
    if (rateStr.isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).fxRevEnterTheRate);
      return;
    }
    final rateNum = parseFormattedNumber(rateStr);
    if (rateNum == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).fxRevTheRateIsNotValid);
      return;
    }
    final body = <String, dynamic>{
      'currency_id': curId,
      'effective_at': effective.toUtc().toIso8601String(),
      'rate': rateNum.toString(),
      if (noteCtrl.text.trim().isNotEmpty) 'note': noteCtrl.text.trim(),
    };
    try {
      if (row == null) {
        await _service.create(widget.businessId, body);
        if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).fxRevSaved);
      } else {
        final id = _toInt(row['id']);
        if (id == null) return;
        await _service.update(widget.businessId, id, body);
        if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).saved);
      }
      _bumpListVersion();
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _confirmDelete(Map<String, dynamic> row) async {
    if (!_canDelete) return;
    final id = _toInt(row['id']);
    if (id == null) return;
    final t = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(t.delete),
        content: Text(AppLocalizations.of(context).fxRevDeleteThisRate),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: Text(t.cancel)),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(t.delete)),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    try {
      await _service.delete(widget.businessId, id);
      if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).loanFacilityDeleted);
      _bumpListVersion();
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final theme = Theme.of(context);
    if (!widget.authStore.hasBusinessPermission('currency_revaluation', 'view')) {
      return PermissionGuard.buildAccessDeniedPage();
    }
    return Scaffold(
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Material(
            color: theme.colorScheme.surface,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
              child: _secondaryCurrencies.isEmpty
                  ? Text(
                      AppLocalizations.of(context).fxRevExtraCurrencyIsNotEnabledAdd,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.outline,
                      ),
                    )
                  : Row(
                      children: [
                        Expanded(
                          child: DropdownButtonFormField<int?>(
                            value: _filterCurrencyId,
                            decoration: InputDecoration(
                              labelText: AppLocalizations.of(context).fxRevCurrencyFilter,
                              border: OutlineInputBorder(),
                              isDense: true,
                            ),
                            items: [
                              const DropdownMenuItem<int?>(
                                value: null,
                                child: Text(AppLocalizations.of(context).expiryReportAllStatuses),
                              ),
                              ..._secondaryCurrencies.map(
                                (c) => DropdownMenuItem<int?>(
                                  value: _toInt(c['id']),
                                  child: Text('${c['code'] ?? c['name'] ?? c['id']}'),
                                ),
                              ),
                            ],
                            onChanged: (v) {
                              setState(() {
                                _filterCurrencyId = v;
                              });
                            },
                          ),
                        ),
                      ],
                    ),
            ),
          ),
          const Divider(height: 1),
          Expanded(
            child: DataTableWidget<Map<String, dynamic>>(
              key: ValueKey('crr_${_filterCurrencyId ?? 'all'}_$_listVersion'),
              config: DataTableConfig<Map<String, dynamic>>(
                tableId: 'currency_revaluation_rates',
                endpoint: '/api/v1/businesses/${widget.businessId}/currency-rates',
                businessId: widget.businessId,
                persistTableFiltersPageId: ListFilterPageIds.currencyRevaluationRatesTable,
                httpMethod: 'GET',
                pageSizeQueryParam: 'take',
                title: t.currencyRevaluation,
                subtitle: AppLocalizations.of(context).fxRev1CurrencyUnitRate1Unit2,
                showBackButton: true,
                onBack: () {
                  if (context.canPop()) {
                    context.pop();
                  }
                },
                showTableIcon: true,
                showSearch: false,
                enableGlobalSearch: false,
                showExportButtons: false,
                showColumnSettingsButton: false,
                enableColumnSettings: false,
                showRefreshButton: true,
                enableSorting: false,
                showColumnSearch: false,
                defaultPageSize: 20,
                additionalParams: {
                  if (_filterCurrencyId != null) 'currency_id': _filterCurrencyId,
                },
                customHeaderActions: [
                  if (_canAdd)
                    IconButton(
                      onPressed: _openApplyFromGlobal,
                      icon: const Icon(Icons.bolt),
                      tooltip: AppLocalizations.of(context).fxRevQuickSaveFromDailyRate,
                    ),
                  if (_canAdd)
                    IconButton(
                      onPressed: () {
                        _openEdit();
                      },
                      icon: const Icon(Icons.add),
                      tooltip: t.add,
                    ),
                ],
                columns: [
                  TextColumn(
                    'effective_at',
                    AppLocalizations.of(context).fxRevEffectiveAt,
                    sortable: false,
                    searchable: false,
                    width: ColumnWidth.large,
                    formatter: (r) => _formatEffective(r['effective_at']),
                  ),
                  TextColumn(
                    'currency',
                    AppLocalizations.of(context).loanFacilitySummaryCurrency,
                    sortable: false,
                    searchable: false,
                    width: ColumnWidth.small,
                    formatter: (r) {
                      final c = r['currency'];
                      if (c is Map) {
                        return '${c['code'] ?? c['id'] ?? ''}';
                      }
                      return '${r['currency_id'] ?? '—'}';
                    },
                  ),
                  TextColumn(
                    'rate',
                    AppLocalizations.of(context).fxRevRateToBase,
                    sortable: false,
                    searchable: false,
                    width: ColumnWidth.medium,
                    formatter: (r) =>
                        r['rate'] == null ? '—' : formatFxRateForDisplay(r['rate']),
                  ),
                  TextColumn(
                    'note',
                    AppLocalizations.of(context).loanFacilityFieldNotes,
                    sortable: false,
                    searchable: true,
                    width: ColumnWidth.large,
                    formatter: (r) => r['note']?.toString() ?? '',
                  ),
                  ActionColumn(
                    'actions',
                    t.actions,
                    sortable: false,
                    showOnHover: false,
                    actions: [
                      if (_canEdit)
                        DataTableAction(
                          icon: Icons.edit_outlined,
                          label: t.edit,
                          onTap: (it) {
                            if (it is Map<String, dynamic>) {
                              _openEdit(row: it);
                            }
                          },
                        ),
                      if (_canDelete)
                        DataTableAction(
                          icon: Icons.delete_outline,
                          label: t.delete,
                          isDestructive: true,
                          onTap: (it) {
                            if (it is Map<String, dynamic>) {
                              _confirmDelete(it);
                            }
                          },
                        ),
                    ],
                  ),
                ],
              ),
              fromJson: (m) => m,
              calendarController: widget.calendarController,
            ),
          ),
        ],
      ),
    );
  }
}
