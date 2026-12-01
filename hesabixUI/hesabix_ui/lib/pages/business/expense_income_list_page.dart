import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/fiscal_year_controller.dart';
import 'package:hesabix_ui/models/expense_income_document.dart';
import 'package:hesabix_ui/services/expense_income_list_service.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/utils/number_formatters.dart' show formatWithThousands;
import 'package:hesabix_ui/core/date_utils.dart' show HesabixDateUtils;
import 'package:hesabix_ui/widgets/expense_income/expense_income_form_dialog.dart';
import 'package:hesabix_ui/widgets/expense_income/expense_income_details_dialog.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/responsive_helper.dart';
import '../../widgets/project/project_selector_widget.dart';
import '../../services/project_service.dart';
import '../../widgets/invoice/account_tree_combobox_widget.dart';
import '../../models/account_model.dart';
import '../../services/business_dashboard_service.dart';
import '../../services/account_service.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// صفحه لیست اسناد هزینه و درآمد با ویجت جدول
class ExpenseIncomeListPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  final AuthStore authStore;
  final ApiClient apiClient;

  const ExpenseIncomeListPage({
    super.key,
    required this.businessId,
    required this.calendarController,
    required this.authStore,
    required this.apiClient,
  });

  @override
  State<ExpenseIncomeListPage> createState() => _ExpenseIncomeListPageState();
  
  /// Static map to store page states by business ID for external refresh
  static final Map<int, _ExpenseIncomeListPageState> _pageStates = {};
  
  /// Get the page state for a specific business ID
  static _ExpenseIncomeListPageState? getPageState(int businessId) {
    return _pageStates[businessId];
  }
  
  /// Clear the page state for a specific business ID
  static void clearPageState(int businessId) {
    _pageStates.remove(businessId);
  }
}

class _ExpenseIncomeListPageState extends State<ExpenseIncomeListPage> {
  late ExpenseIncomeListService _service;
  late final BusinessDashboardService _dashboardService =
      BusinessDashboardService(widget.apiClient);

  String? _selectedDocumentType;
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedProjectId;
  String? _selectedProjectName;

  int? _selectedFiscalYearId;
  List<Map<String, dynamic>> _fiscalYears = [];
  bool _fiscalYearsResolved = false;

  Account? _filterAccount;
  bool _showDesktopFilters = false;

  List<FilterOption> _projectFilterOptions = [];

  // کلید کنترل جدول برای دسترسی به selection و refresh
  final GlobalKey _tableKey = GlobalKey();
  int _selectedCount = 0; // تعداد سطرهای انتخاب‌شده
  bool _isInitialized = false;

  Timer? _expenseIncomeFilterPrefsDebounce;

  Map<String, dynamic> _serializeExpenseIncomeFilters() {
    return <String, dynamic>{
      if (_selectedDocumentType != null && _selectedDocumentType!.isNotEmpty)
        'document_type': _selectedDocumentType,
      if (_fromDate != null) 'from_date': _fromDate!.toIso8601String(),
      if (_toDate != null) 'to_date': _toDate!.toIso8601String(),
      if (_selectedFiscalYearId != null) 'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedProjectId != null) 'project_id': _selectedProjectId,
      if (_filterAccount?.id != null) 'account_id': _filterAccount!.id,
    };
  }

  void _schedulePersistExpenseIncomeFilters() {
    _expenseIncomeFilterPrefsDebounce?.cancel();
    _expenseIncomeFilterPrefsDebounce = Timer(const Duration(milliseconds: 400), () {
      _expenseIncomeFilterPrefsDebounce = null;
      if (!mounted) return;
      ListFilterPreferencesService.save(
        ListFilterPageIds.expenseIncome,
        widget.businessId,
        _serializeExpenseIncomeFilters(),
      );
    });
  }

  /// در صورت وجود [account_id] در ذخیره، شناسه را برمی‌گرداند تا بعد از [setState] هیدرات شود.
  int? _applyExpenseIncomeSavedFiltersMap(Map<String, dynamic> s) {
    final dt = s['document_type']?.toString();
    if (dt == 'income' || dt == 'expense') {
      _selectedDocumentType = dt;
    }
    final from = s['from_date']?.toString();
    if (from != null && from.isNotEmpty) {
      _fromDate = DateTime.tryParse(from);
    }
    final to = s['to_date']?.toString();
    if (to != null && to.isNotEmpty) {
      _toDate = DateTime.tryParse(to);
    }
    final pid = s['project_id'];
    if (pid is int) {
      _selectedProjectId = pid;
    } else if (pid != null) {
      _selectedProjectId = int.tryParse('$pid');
    }
    final fy = s['fiscal_year_id'];
    int? fyId;
    if (fy is int) {
      fyId = fy;
    } else if (fy != null) {
      fyId = int.tryParse('$fy');
    }
    if (fyId != null && _fiscalYears.any((e) => e['id'] == fyId)) {
      _selectedFiscalYearId = fyId;
    }
    final aid = s['account_id'];
    int? accountId;
    if (aid is int) {
      accountId = aid;
    } else if (aid != null) {
      accountId = int.tryParse('$aid');
    }
    if (accountId != null) {
      _filterAccount = null;
    }
    return accountId;
  }

  Future<void> _hydrateExpenseIncomeFilterAccount(int accountId) async {
    try {
      final svc = AccountService(client: widget.apiClient);
      final raw = await svc.getAccount(businessId: widget.businessId, accountId: accountId);
      if (!mounted) return;
      setState(() => _filterAccount = Account.fromJson(Map<String, dynamic>.from(raw)));
    } catch (_) {
      if (mounted) setState(() => _filterAccount = null);
    }
  }

  void _touchExpenseIncomeFilters(VoidCallback fn) {
    setState(fn);
    _schedulePersistExpenseIncomeFilters();
  }

  Future<void> _onProjectFilterChangedWithPersist(int? v) async {
    setState(() {
      _selectedProjectId = v;
      _selectedProjectName = null;
    });
    await _hydrateSelectedProjectName();
    _schedulePersistExpenseIncomeFilters();
  }

  void _onExpenseIncomeDataTableAllFiltersCleared() {
    _expenseIncomeFilterPrefsDebounce?.cancel();
    unawaited(_clearExternalFilters());
  }

  @override
  void initState() {
    super.initState();
    // Register this page instance for external refresh access
    ExpenseIncomeListPage._pageStates[widget.businessId] = this;
    _service = ExpenseIncomeListService(widget.apiClient);
    _loadProjects();
    _loadFiscalYears();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) setState(() => _isInitialized = true);
    });
  }

  Future<void> _loadFiscalYears() async {
    Map<String, dynamic>? savedFilters;
    try {
      savedFilters = await ListFilterPreferencesService.load(
        ListFilterPageIds.expenseIncome,
        widget.businessId,
      );
    } catch (_) {}

    try {
      final items = await _dashboardService.listFiscalYears(widget.businessId);
      final defaultFyId = await FiscalYearController.resolveDefaultId(widget.businessId, items);
      if (!mounted) return;
      int? accountIdToHydrate;
      setState(() {
        _fiscalYears = items;
        if (_selectedFiscalYearId == null) {
          _selectedFiscalYearId = defaultFyId;
        }
        if (savedFilters != null && savedFilters.isNotEmpty) {
          accountIdToHydrate = _applyExpenseIncomeSavedFiltersMap(savedFilters);
        }
        _fiscalYearsResolved = true;
      });
      final accHydrate = accountIdToHydrate;
      if (accHydrate != null) {
        unawaited(_hydrateExpenseIncomeFilterAccount(accHydrate));
      }
      if (mounted && _selectedProjectId != null) {
        unawaited(_hydrateSelectedProjectName());
      }
    } catch (_) {
      if (mounted) {
        setState(() => _fiscalYearsResolved = true);
      }
    }
  }

  Future<void> _loadProjects() async {
    if (!mounted) return;
    try {
      final response = await widget.apiClient.post(
        '/businesses/${widget.businessId}/projects/search',
        data: {
          'take': 1000,
          'skip': 0,
          'is_active': true,
        },
      );
      if (response.data['success'] == true) {
        final List<dynamic> projects = response.data['data']['items'] ?? [];
        if (mounted) {
          setState(() {
            _projectFilterOptions = projects.map((p) => FilterOption(
                  value: p['id'].toString(),
                  label: p['name'] ?? AppLocalizations.of(context).rpProjectP0('${p['id']}'),
                  description: p['code'],
                )).toList();
          });
        }
      }
    } catch (e) {
      debugPrint(AppLocalizations.of(context).expIncCouldNotLoadProjectsP0('${e}'));
    }
  }
  
  @override
  void dispose() {
    _expenseIncomeFilterPrefsDebounce?.cancel();
    // Clean up the page state when disposed
    ExpenseIncomeListPage._pageStates.remove(widget.businessId);
    super.dispose();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // اگر صفحه قبلاً initialize شده بود، داده‌ها را refresh کن (مثل برگشت از دیالوگ ثبت/ویرایش)
    if (_isInitialized) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _refreshData();
      });
    }
  }

  /// تازه‌سازی داده‌های جدول
  void _refreshData() {
    final state = _tableKey.currentState;
    if (state != null) {
      try {
        // استفاده از متد عمومی refresh در ویجت جدول
        // نوت: دسترسی دینامیک چون State کلاس خصوصی است
        // ignore: avoid_dynamic_calls
        (state as dynamic).refresh();
        return;
      } catch (_) {}
    }
    if (mounted) setState(() {});
  }
  
  /// Public method to refresh the data table
  void refresh() {
    _refreshData();
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final isMobile = ResponsiveHelper.isMobile(context);
    final contentPadding = ResponsiveHelper.getPadding(context);
    
    return Scaffold(
      backgroundColor: Theme.of(context).colorScheme.surface,
      body: SafeArea(
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _buildHeader(t, isMobile),
              _buildFilters(t, isMobile),
              Padding(
                padding: EdgeInsets.fromLTRB(
                  contentPadding,
                  8,
                  contentPadding,
                  // avoid FAB overlapping footer/pagination on mobile
                  isMobile ? 88 : 8,
                ),
                child: _fiscalYearsResolved
                    ? DataTableWidget<ExpenseIncomeDocument>(
                        key: _tableKey,
                        config: _buildTableConfig(t, context, isMobile: isMobile),
                        fromJson: (json) => ExpenseIncomeDocument.fromJson(json),
                        calendarController: widget.calendarController,
                      )
                    : const Center(
                        child: Padding(
                          padding: EdgeInsets.symmetric(vertical: 48),
                          child: CircularProgressIndicator(),
                        ),
                      ),
              ),
            ],
          ),
        ),
      ),
      floatingActionButton: (isMobile && widget.authStore.canWriteSection('expenses_income'))
          ? FloatingActionButton.extended(
              onPressed: _onAddNew,
              icon: const Icon(Icons.add),
              label: Text(t.add),
            )
          : null,
    );
  }

  /// ساخت هدر صفحه
  Widget _buildHeader(AppLocalizations t, bool isMobile) {
    return Container(
      padding: EdgeInsets.fromLTRB(
        ResponsiveHelper.getPadding(context),
        ResponsiveHelper.getPadding(context),
        ResponsiveHelper.getPadding(context),
        8,
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  AppLocalizations.of(context).expenseAndIncome,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 4),
                Text(
                  AppLocalizations.of(context).expIncExpenseAndIncomeDocuments,
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          if (!isMobile && widget.authStore.canWriteSection('expenses_income'))
            FilledButton.icon(
              onPressed: _onAddNew,
              icon: const Icon(Icons.add),
              label: Text(t.add),
            ),
        ],
      ),
    );
  }

  /// ساخت بخش فیلترها
  Widget _buildFilters(AppLocalizations t, bool isMobile) {
    final padding = ResponsiveHelper.getPadding(context);
    if (isMobile) {
      return Container(
        padding: EdgeInsets.symmetric(horizontal: padding, vertical: 8),
        child: Row(
          children: [
            Expanded(
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: _buildExternalFilterChips(t),
                ),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filledTonal(
              onPressed: () => _openMobileFiltersSheet(t),
              icon: const Icon(Icons.tune),
              tooltip: AppLocalizations.of(context).filters,
            ),
            if (_hasExternalFiltersActive()) ...[
              const SizedBox(width: 8),
              IconButton(
                onPressed: () => unawaited(_clearExternalFilters()),
                icon: const Icon(Icons.clear_all),
                tooltip: t.clear,
              ),
            ],
          ],
        ),
      );
    }

    return Container(
      padding: EdgeInsets.symmetric(horizontal: padding, vertical: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: _buildExternalFilterChips(t),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton.tonalIcon(
                onPressed: () =>
                    setState(() => _showDesktopFilters = !_showDesktopFilters),
                icon:
                    Icon(_showDesktopFilters ? Icons.expand_less : Icons.tune),
                label:
                    Text(_showDesktopFilters ? AppLocalizations.of(context).rpCloseFilters : AppLocalizations.of(context).filters),
              ),
              if (_hasExternalFiltersActive()) ...[
                const SizedBox(width: 8),
                IconButton(
                  onPressed: () => unawaited(_clearExternalFilters()),
                  icon: const Icon(Icons.clear_all),
                  tooltip: t.clear,
                ),
              ],
            ],
          ),
          if (_showDesktopFilters) ...[
            const SizedBox(height: 10),
            _buildFiltersForm(
              t: t,
              isMobileLayout: false,
              documentType: _selectedDocumentType,
              fiscalYearId: _selectedFiscalYearId,
              projectId: _selectedProjectId,
              filterAccount: _filterAccount,
              fromDate: _fromDate,
              toDate: _toDate,
              onDocumentTypeChanged: (v) {
                _touchExpenseIncomeFilters(() => _selectedDocumentType = v);
              },
              onFiscalYearChanged: (v) {
                _touchExpenseIncomeFilters(() => _selectedFiscalYearId = v);
              },
              onProjectChanged: (v) async {
                await _onProjectFilterChangedWithPersist(v);
              },
              onAccountChanged: (v) {
                _touchExpenseIncomeFilters(() => _filterAccount = v);
              },
              onFromDateChanged: (v) {
                _touchExpenseIncomeFilters(() => _fromDate = v);
              },
              onToDateChanged: (v) {
                _touchExpenseIncomeFilters(() => _toDate = v);
              },
              onClearDateRange: () {
                _touchExpenseIncomeFilters(() {
                  _fromDate = null;
                  _toDate = null;
                });
              },
            ),
          ],
        ],
      ),
    );
  }

  List<Widget> _buildExternalFilterChips(AppLocalizations t) {
    final chips = <Widget>[];
    if (_selectedDocumentType != null) {
      chips.add(Chip(
        label: Text(_expenseIncomeDocTypeChipLabel(t, _selectedDocumentType)),
        avatar: Icon(
          _selectedDocumentType == 'income'
              ? Icons.trending_up
              : Icons.trending_down,
          size: 16,
        ),
      ));
    } else {
      chips.add(Chip(
        label: Text(t.all),
        avatar: const Icon(Icons.all_inclusive, size: 16),
      ));
    }

    if (_selectedFiscalYearId != null && _fiscalYears.isNotEmpty) {
      final fy = _fiscalYears
          .where((e) => (e['id'] as int?) == _selectedFiscalYearId)
          .toList();
      final title = fy.isNotEmpty ? (fy.first['title'] ?? '').toString() : '';
      chips.add(Chip(
        label: Text(title.isNotEmpty
            ? title
            : '${t.fiscalYear}: $_selectedFiscalYearId'),
        avatar: const Icon(Icons.event_note, size: 16),
      ));
    }

    if (_selectedProjectId != null) {
      final label = _projectFilterOptions
          .where((o) => o.value == _selectedProjectId.toString())
          .map((o) => o.label)
          .cast<String?>()
          .firstWhere((e) => e != null && e!.isNotEmpty, orElse: () => null);
      chips.add(Chip(
        label: Text(label ?? AppLocalizations.of(context).rpProjectP02('${_selectedProjectId}')),
        avatar: const Icon(Icons.folder_open, size: 16),
      ));
    }

    if (_filterAccount != null) {
      chips.add(Chip(
        label: Text(
          '${_filterAccount!.code} ${_filterAccount!.name}',
          overflow: TextOverflow.ellipsis,
          maxLines: 1,
        ),
        avatar: const Icon(Icons.account_tree, size: 16),
      ));
    }

    if (_fromDate != null || _toDate != null) {
      final from = _fromDate != null
          ? HesabixDateUtils.formatForDisplay(
              _fromDate!, widget.calendarController.isJalali)
          : '—';
      final to = _toDate != null
          ? HesabixDateUtils.formatForDisplay(
              _toDate!, widget.calendarController.isJalali)
          : '—';
      chips.add(Chip(
        label: Text('${t.documentDate}: $from → $to'),
        avatar: const Icon(Icons.date_range, size: 16),
      ));
    }

    if (chips.isEmpty) {
      chips.add(Chip(label: Text(t.all)));
    }
    return chips;
  }

  String _expenseIncomeDocTypeChipLabel(AppLocalizations t, String? type) {
    switch (type) {
      case 'income':
        return AppLocalizations.of(context).expIncIncome;
      case 'expense':
        return AppLocalizations.of(context).repairShopCosts;
      default:
        return t.all;
    }
  }

  bool _hasExternalFiltersActive() {
    return _selectedDocumentType != null ||
        _fromDate != null ||
        _toDate != null ||
        _selectedFiscalYearId != null ||
        _selectedProjectId != null ||
        _filterAccount != null;
  }

  Future<void> _clearExternalFilters() async {
    _expenseIncomeFilterPrefsDebounce?.cancel();
    await ListFilterPreferencesService.clear(
      ListFilterPageIds.expenseIncome,
      widget.businessId,
    );
    if (!mounted) return;
    setState(() {
      _selectedDocumentType = null;
      _fromDate = null;
      _toDate = null;
      _selectedProjectId = null;
      _selectedProjectName = null;
      _filterAccount = null;
    });
    _refreshData();
  }

  Future<void> _openMobileFiltersSheet(AppLocalizations t) async {
    String? documentType = _selectedDocumentType;
    int? fiscalYearId = _selectedFiscalYearId;
    int? projectId = _selectedProjectId;
    Account? filterAccount = _filterAccount;
    DateTime? fromDate = _fromDate;
    DateTime? toDate = _toDate;

    final applied = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Theme.of(context).colorScheme.surface,
      showDragHandle: true,
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return Padding(
              padding: EdgeInsets.only(
                left: 16,
                right: 16,
                top: 8,
                bottom: MediaQuery.of(context).viewInsets.bottom + 12,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    children: [
                      Text(AppLocalizations.of(context).filters,
                          style: Theme.of(context).textTheme.titleMedium),
                      const Spacer(),
                      TextButton(
                        onPressed: () {
                          setModalState(() {
                            documentType = null;
                            projectId = null;
                            filterAccount = null;
                            fromDate = null;
                            toDate = null;
                          });
                        },
                        child: Text(t.clear),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Flexible(
                    child: SingleChildScrollView(
                      child: _buildFiltersForm(
                        t: t,
                        isMobileLayout: true,
                        documentType: documentType,
                        fiscalYearId: fiscalYearId,
                        projectId: projectId,
                        filterAccount: filterAccount,
                        fromDate: fromDate,
                        toDate: toDate,
                        onDocumentTypeChanged: (v) =>
                            setModalState(() => documentType = v),
                        onFiscalYearChanged: (v) =>
                            setModalState(() => fiscalYearId = v),
                        onProjectChanged: (v) =>
                            setModalState(() => projectId = v),
                        onAccountChanged: (v) =>
                            setModalState(() => filterAccount = v),
                        onFromDateChanged: (v) =>
                            setModalState(() => fromDate = v),
                        onToDateChanged: (v) => setModalState(() => toDate = v),
                        onClearDateRange: () => setModalState(() {
                          fromDate = null;
                          toDate = null;
                        }),
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton.icon(
                      onPressed: () => Navigator.pop(context, true),
                      icon: const Icon(Icons.check),
                      label: Text(t.confirm),
                    ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );

    if (applied == true && mounted) {
      if (fromDate != null &&
          toDate != null &&
          fromDate!.isAfter(toDate!)) {
        final swap = fromDate;
        fromDate = toDate;
        toDate = swap;
      }
      setState(() {
        _selectedDocumentType = documentType;
        _selectedFiscalYearId = fiscalYearId;
        _selectedProjectId = projectId;
        _filterAccount = filterAccount;
        _fromDate = fromDate;
        _toDate = toDate;
      });
      await _hydrateSelectedProjectName();
      _schedulePersistExpenseIncomeFilters();
    }
  }

  Widget _buildFiltersForm({
    required AppLocalizations t,
    required bool isMobileLayout,
    required String? documentType,
    required int? fiscalYearId,
    required int? projectId,
    required Account? filterAccount,
    required DateTime? fromDate,
    required DateTime? toDate,
    required ValueChanged<String?> onDocumentTypeChanged,
    required ValueChanged<int?> onFiscalYearChanged,
    required ValueChanged<int?> onProjectChanged,
    required ValueChanged<Account?> onAccountChanged,
    required ValueChanged<DateTime?> onFromDateChanged,
    required ValueChanged<DateTime?> onToDateChanged,
    required VoidCallback onClearDateRange,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: SegmentedButton<String?>(
            style: SegmentedButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
            ),
            segments: [
              ButtonSegment<String?>(
                value: null,
                label: Text(AppLocalizations.of(context).expiryReportAllStatuses),
                icon: Icon(Icons.all_inclusive),
              ),
              ButtonSegment<String?>(
                value: 'expense',
                label: Text(AppLocalizations.of(context).repairShopCosts),
                icon: Icon(Icons.trending_down),
              ),
              ButtonSegment<String?>(
                value: 'income',
                label: Text(AppLocalizations.of(context).expIncIncome),
                icon: Icon(Icons.trending_up),
              ),
            ],
            selected: documentType != null ? {documentType} : <String?>{},
            onSelectionChanged: (set) =>
                onDocumentTypeChanged(set.isEmpty ? null : set.first),
          ),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            if (_fiscalYears.isNotEmpty)
              SizedBox(
                width: isMobileLayout ? double.infinity : 280,
                child: DropdownButtonFormField<int>(
                  value: fiscalYearId,
                  decoration: InputDecoration(
                    labelText: t.fiscalYear,
                    border: const OutlineInputBorder(),
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(
                        horizontal: 12, vertical: 16),
                  ),
                  items: _fiscalYears.map<DropdownMenuItem<int>>((fy) {
                    final id = fy['id'] as int?;
                    final title = (fy['title'] ?? '').toString();
                    return DropdownMenuItem<int>(
                      value: id,
                      child: Text(
                        title.isNotEmpty ? title : 'FY ${id ?? ''}',
                        overflow: TextOverflow.ellipsis,
                        maxLines: 1,
                      ),
                    );
                  }).toList(),
                  onChanged: onFiscalYearChanged,
                ),
              ),
            SizedBox(
              width: isMobileLayout ? double.infinity : 280,
              child: ProjectSelectorWidget(
                businessId: widget.businessId,
                apiClient: widget.apiClient,
                selectedProjectId: projectId,
                onChanged: onProjectChanged,
                authStore: widget.authStore,
                calendarController: widget.calendarController,
                allowNull: true,
                labelText: AppLocalizations.of(context).documentProject,
              ),
            ),
            SizedBox(
              width: isMobileLayout ? double.infinity : 280,
              child: AccountTreeComboboxWidget(
                businessId: widget.businessId,
                selectedAccount: filterAccount,
                onChanged: onAccountChanged,
                label: AppLocalizations.of(context).ledgerAccount,
                hintText: AppLocalizations.of(context).expIncSelectAnAccountFromTheTree,
                documentTypeFilter: documentType,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        if (isMobileLayout)
          Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: DateInputField(
                      value: fromDate,
                      calendarController: widget.calendarController,
                      onChanged: onFromDateChanged,
                      labelText: t.dateFrom,
                      hintText: t.selectDate,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: DateInputField(
                      value: toDate,
                      calendarController: widget.calendarController,
                      onChanged: onToDateChanged,
                      labelText: t.dateTo,
                      hintText: t.selectDate,
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton(
                    onPressed: onClearDateRange,
                    icon: const Icon(Icons.clear),
                    tooltip: t.clearDateFilter,
                  ),
                ],
              ),
            ],
          )
        else
          Row(
            children: [
              Expanded(
                flex: 3,
                child: Row(
                  children: [
                    Expanded(
                      child: DateInputField(
                        value: fromDate,
                        calendarController: widget.calendarController,
                        onChanged: onFromDateChanged,
                        labelText: t.dateFrom,
                        hintText: t.selectDate,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: DateInputField(
                        value: toDate,
                        calendarController: widget.calendarController,
                        onChanged: onToDateChanged,
                        labelText: t.dateTo,
                        hintText: t.selectDate,
                      ),
                    ),
                    const SizedBox(width: 8),
                    IconButton(
                      onPressed: onClearDateRange,
                      icon: const Icon(Icons.clear),
                      tooltip: t.clearDateFilter,
                    ),
                  ],
                ),
              ),
            ],
          ),
      ],
    );
  }

  Future<void> _hydrateSelectedProjectName() async {
    final projectId = _selectedProjectId;
    if (projectId == null) {
      if (mounted) setState(() => _selectedProjectName = null);
      return;
    }
    try {
      final svc = ProjectService(widget.apiClient);
      final data = await svc.getProject(projectId);
      if (!mounted) return;
      final name = (data['name'] ?? data['project_name'] ?? '').toString().trim();
      setState(() => _selectedProjectName = name.isEmpty ? null : name);
    } catch (_) {
      if (mounted) setState(() => _selectedProjectName = null);
    }
  }

  Map<String, dynamic> _expenseIncomeFilterParams({required bool includeBusinessId}) {
    final m = <String, dynamic>{
      'document_type': _selectedDocumentType,
      if (_fromDate != null) 'from_date': HesabixDateUtils.formatForApiDate(_fromDate!),
      if (_toDate != null) 'to_date': HesabixDateUtils.formatForApiDate(_toDate!),
      if (_selectedFiscalYearId != null) 'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedProjectId != null) 'project_id': _selectedProjectId,
      if (_filterAccount?.id != null) 'account_id': _filterAccount!.id,
    };
    if (includeBusinessId) {
      m['business_id'] = widget.businessId;
    }
    return m;
  }

  /// ساخت تنظیمات جدول
  DataTableConfig<ExpenseIncomeDocument> _buildTableConfig(
    AppLocalizations t,
    BuildContext context, {
    required bool isMobile,
  }) {
    final theme = Theme.of(context);

    if (isMobile) {
      return DataTableConfig<ExpenseIncomeDocument>(
        endpoint: '/businesses/${widget.businessId}/expense-income',
        // avoid duplicate titles (page already has its own header)
        title: null,
        excelEndpoint: '/businesses/${widget.businessId}/expense-income/export/excel',
        pdfEndpoint: '/businesses/${widget.businessId}/expense-income/export/pdf',
        businessId: widget.businessId,
        persistTableFiltersPageId: ListFilterPageIds.expenseIncomeTable,
        reportModuleKey: 'expense_income',
        reportSubtype: 'list',
        enableColumnSettings: false,
        showColumnSettingsButton: false,
        defaultSortBy: 'document_date',
        defaultSortDesc: true,
        dataRowHeight: 168,
        padding: const EdgeInsets.all(8),
        columns: [
          CustomColumn(
            'summary',
            AppLocalizations.of(context).document,
            sortable: false,
            searchable: false,
            width: ColumnWidth.extraLarge,
            builder: (dynamic item, int index) => _buildMobileSummaryCard(item as ExpenseIncomeDocument),
          ),
        ],
        searchFields: const ['code', 'description', 'created_by_name'],
        filterFields: const ['document_type'],
        dateRangeField: 'document_date',
        showSearch: true,
        showFilters: false,
        showPagination: true,
        showColumnSearch: false,
        showRefreshButton: true,
        showClearFiltersButton: false,
        enableRowSelection: false,
        enableMultiRowSelection: false,
        showExportButtons: true,
        showExcelExport: true,
        showPdfExport: true,
        defaultPageSize: 20,
        pageSizeOptions: const [10, 20, 50, 100],
        additionalParams: _expenseIncomeFilterParams(includeBusinessId: false),
        getExportParams: () => _expenseIncomeFilterParams(includeBusinessId: true),
        onRowTap: (item) => _onView(item as ExpenseIncomeDocument),
        emptyStateMessage: AppLocalizations.of(context).expIncNoExpenseOrIncomeDocumentsFound,
        loadingMessage: AppLocalizations.of(context).expIncLoadingDocuments,
        errorMessage: AppLocalizations.of(context).expIncCouldNotLoadDocuments,
        expandBodyHeightToFitRows: true,
      );
    }

    return DataTableConfig<ExpenseIncomeDocument>(
      endpoint: '/businesses/${widget.businessId}/expense-income',
      title: AppLocalizations.of(context).expenseAndIncome,
      excelEndpoint: '/businesses/${widget.businessId}/expense-income/export/excel',
      pdfEndpoint: '/businesses/${widget.businessId}/expense-income/export/pdf',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.expenseIncomeTable,
      reportModuleKey: 'expense_income',
      reportSubtype: 'list',
      // دکمه حذف گروهی در هدر جدول
      customHeaderActions: [
        if (widget.authStore.canDeleteSection('expenses_income'))
          Tooltip(
            message: AppLocalizations.of(context).deleteSelected,
            child: FilledButton.icon(
              onPressed: _selectedCount > 0 ? _onBulkDelete : null,
              style: FilledButton.styleFrom(
                backgroundColor: theme.colorScheme.errorContainer,
                foregroundColor: theme.colorScheme.onErrorContainer,
              ),
              icon: const Icon(Icons.delete_forever),
              label: Text(AppLocalizations.of(context).rpDeleteP0('${_selectedCount}')),
            ),
          ),
      ],
      getExportParams: () => _expenseIncomeFilterParams(includeBusinessId: true),
      columns: [
        // کد سند
        TextColumn(
          'code',
          AppLocalizations.of(context).productCommercialInsightsDocumentCode,
          width: ColumnWidth.medium,
          formatter: (item) => item.code,
        ),
        
        // نوع سند
        TextColumn(
          'document_type',
          AppLocalizations.of(context).categoryType,
          width: ColumnWidth.small,
          formatter: (item) => item.documentTypeName,
        ),
        
        // تاریخ سند
        DateColumn(
          'document_date',
          AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
          width: ColumnWidth.medium,
          formatter: (item) => HesabixDateUtils.formatForDisplay(item.documentDate, widget.calendarController.isJalali),
        ),
        
        // مبلغ کل
        TextColumn(
          'total_amount',
          AppLocalizations.of(context).totalAmount,
          width: ColumnWidth.large,
          formatter: (item) => '${formatWithThousands(item.totalAmount)} ${item.currencyCode ?? AppLocalizations.of(context).invTxRial}',
        ),
        
        // نام حساب‌ها
        TextColumn(
          'item_accounts',
          AppLocalizations.of(context).accounts,
          width: ColumnWidth.medium,
          formatter: (item) => item.itemAccountNames ?? AppLocalizations.of(context).taxVatUnknown,
        ),
        
        // اطلاعات طرف‌حساب
        TextColumn(
          'counterparty_info',
          AppLocalizations.of(context).docDlgCounterparty,
          width: ColumnWidth.medium,
          formatter: (item) => item.counterpartyInfoFor(AppLocalizations.of(context)) ?? AppLocalizations.of(context).taxVatUnknown,
        ),
        
        // توضیحات
        TextColumn(
          'description',
          AppLocalizations.of(context).reportTemplateFieldDescription,
          width: ColumnWidth.large,
          formatter: (item) => item.description ?? '',
        ),
        
        // تعداد خطوط
        NumberColumn(
          'lines_count',
          AppLocalizations.of(context).whDocLines,
          width: ColumnWidth.small,
          formatter: (item) => (item.itemLinesCount + item.counterpartyLinesCount).toString(),
        ),
        
        // ایجادکننده
        TextColumn(
          'created_by_name',
          AppLocalizations.of(context).docDlgCreatedBy,
          width: ColumnWidth.medium,
          formatter: (item) => item.createdByName ?? AppLocalizations.of(context).taxVatUnknown,
        ),
        
        // تاریخ ثبت
        DateColumn(
          'registered_at',
          AppLocalizations.of(context).registrationDate,
          width: ColumnWidth.medium,
          formatter: (item) => HesabixDateUtils.formatForDisplay(item.registeredAt, widget.calendarController.isJalali),
        ),
        
        // پروژه
        TextColumn(
          'project_name',
          AppLocalizations.of(context).documentProject,
          width: ColumnWidth.medium,
          formatter: (item) => item.projectName ?? '-',
          searchable: true,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: _projectFilterOptions,
        ),
        
        // عملیات
        ActionColumn(
          'actions',
          AppLocalizations.of(context).reportTemplateRowActions,
          width: ColumnWidth.medium,
          actions: [
            DataTableAction(
              icon: Icons.visibility,
              label: AppLocalizations.of(context).view,
              onTap: (item) => _onView(item),
            ),
            if (widget.authStore.canWriteSection('expenses_income'))
              DataTableAction(
                icon: Icons.edit,
                label: AppLocalizations.of(context).reportTemplateEdit,
                onTap: (item) => _onEdit(item),
              ),
            if (widget.authStore.canDeleteSection('expenses_income'))
              DataTableAction(
                icon: Icons.delete,
                label: AppLocalizations.of(context).reportTemplateDelete,
                onTap: (item) => _onDelete(item),
                isDestructive: true,
              ),
          ],
        ),
      ],
      searchFields: ['code', 'description', 'created_by_name'],
      filterFields: ['document_type'],
      dateRangeField: 'document_date',
      showSearch: true,
      showFilters: true,
      showPagination: true,
      showColumnSearch: true,
      showRefreshButton: true,
      showClearFiltersButton: true,
      enableRowSelection: true,
      enableMultiRowSelection: true,
      showExportButtons: true,
      showExcelExport: true,
      showPdfExport: true,
      defaultPageSize: 20,
      pageSizeOptions: [10, 20, 50, 100],
      onRowSelectionChanged: (rows) {
        if (mounted) {
          setState(() {
            _selectedCount = rows.length;
          });
        }
      },
      additionalParams: _expenseIncomeFilterParams(includeBusinessId: false),
      onRowTap: (item) => _onView(item),
      onRowDoubleTap: (item) => _onEdit(item),
      emptyStateMessage: AppLocalizations.of(context).expIncNoExpenseOrIncomeDocumentsFound,
      loadingMessage: AppLocalizations.of(context).expIncLoadingDocuments,
      errorMessage: AppLocalizations.of(context).expIncCouldNotLoadDocuments,
      expandBodyHeightToFitRows: true,
      onAllFiltersCleared: _onExpenseIncomeDataTableAllFiltersCleared,
    );
  }

  Widget _buildMobileSummaryCard(ExpenseIncomeDocument doc) {
    final theme = Theme.of(context);
    final isIncome = doc.isIncome;
    final typeColor = isIncome ? SemanticColorResolver.positive(context) : SemanticColorResolver.warning(context);
    final amountText = '${formatWithThousands(doc.totalAmount)} ${doc.currencyCode ?? AppLocalizations.of(context).invTxRial}';
    final dateText = HesabixDateUtils.formatForDisplay(doc.documentDate, widget.calendarController.isJalali);
    final counterparty = (doc.counterpartyInfoFor(AppLocalizations.of(context)) ?? '').trim();
    final accounts = (doc.itemAccountNames ?? '').trim();
    final description = (doc.description ?? '').trim();
    final linesCount = doc.itemLinesCount + doc.counterpartyLinesCount;

    final canEdit = widget.authStore.canWriteSection('expenses_income');
    final canDelete = widget.authStore.canDeleteSection('expenses_income');

    return Card(
      elevation: 0,
      margin: const EdgeInsets.symmetric(vertical: 6),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: theme.dividerColor.withValues(alpha: 0.6)),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => _onView(doc),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Row(
                      children: [
                        Text(
                          doc.code,
                          style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(width: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                          decoration: BoxDecoration(
                            color: typeColor.withValues(alpha: 0.12),
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(color: typeColor.withValues(alpha: 0.35)),
                          ),
                          child: Text(
                            doc.documentTypeName,
                            style: theme.textTheme.bodySmall?.copyWith(
                              color: typeColor,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  PopupMenuButton<String>(
                    tooltip: AppLocalizations.of(context).reportTemplateRowActions,
                    onSelected: (value) {
                      switch (value) {
                        case 'view':
                          _onView(doc);
                          break;
                        case 'edit':
                          _onEdit(doc);
                          break;
                        case 'delete':
                          _onDelete(doc);
                          break;
                      }
                    },
                    itemBuilder: (_) => [
                      PopupMenuItem(value: 'view', child: _PopupRow(icon: Icons.visibility, label: AppLocalizations.of(context).view)),
                      if (canEdit) PopupMenuItem(value: 'edit', child: _PopupRow(icon: Icons.edit, label: AppLocalizations.of(context).reportTemplateEdit)),
                      if (canDelete)
                        PopupMenuItem(
                          value: 'delete',
                          child: _PopupRow(
                            icon: Icons.delete,
                            label: AppLocalizations.of(context).reportTemplateDelete,
                            isDestructive: true,
                          ),
                        ),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      dateText,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                  Text(
                    amountText,
                    style: theme.textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w800,
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                    textDirection: TextDirection.ltr,
                  ),
                ],
              ),
              if (counterparty.isNotEmpty) ...[
                const SizedBox(height: 8),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.person_outline, size: 16, color: theme.colorScheme.onSurfaceVariant),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        counterparty,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodyMedium,
                      ),
                    ),
                  ],
                ),
              ],
              if (accounts.isNotEmpty) ...[
                const SizedBox(height: 6),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.account_balance_wallet_outlined, size: 16, color: theme.colorScheme.onSurfaceVariant),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        accounts,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodyMedium,
                      ),
                    ),
                  ],
                ),
              ],
              if (description.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  description,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
              const SizedBox(height: 8),
              Row(
                children: [
                  Icon(Icons.format_list_numbered, size: 16, color: theme.colorScheme.onSurfaceVariant),
                  const SizedBox(width: 6),
                  Text(
                    AppLocalizations.of(context).expIncLineCountP0('${linesCount}'),
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
              if ((doc.projectName ?? '').trim().isNotEmpty) ...[
                const SizedBox(height: 8),
                Row(
                  children: [
                    Icon(Icons.work_outline, size: 16, color: theme.colorScheme.onSurfaceVariant),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        doc.projectName!.trim(),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  /// افزودن سند جدید
  void _onAddNew() async {
    if (!widget.authStore.canWriteSection('expenses_income')) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).expIncYouDoNotHavePermissionTo);
      return;
    }

    // اگر نوع سند مشخص نیست، از کاربر بپرس
    bool? isIncome;
    if (_selectedDocumentType == 'income') {
      isIncome = true;
    } else if (_selectedDocumentType == 'expense') {
      isIncome = false;
    } else {
      isIncome = await _askAddType();
      if (!mounted) return;
      if (isIncome == null) return; // cancelled
    }

    final result = await showDialog<bool>(
      context: context,
      builder: (_) => ExpenseIncomeFormDialog(
        businessId: widget.businessId,
        calendarController: widget.calendarController,
        isIncome: isIncome!,
        businessInfo: widget.authStore.currentBusiness,
        apiClient: widget.apiClient,
      ),
    );
    if (!mounted) return;
    
    // اگر سند با موفقیت ثبت شد، جدول را تازه‌سازی کن
    if (result == true) {
      _refreshData();
    }
  }

  Future<bool?> _askAddType() async {
    if (!mounted) return null;
    final theme = Theme.of(context);
    final isMobile = ResponsiveHelper.isMobile(context);

    if (isMobile) {
      return showModalBottomSheet<bool>(
        context: context,
        backgroundColor: Colors.transparent,
        builder: (ctx) {
          return Container(
            decoration: BoxDecoration(
              color: theme.colorScheme.surface,
              borderRadius: const BorderRadius.vertical(top: Radius.circular(16)),
            ),
            child: SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Align(
                      alignment: Alignment.center,
                      child: Container(
                        width: 40,
                        height: 4,
                        margin: const EdgeInsets.only(bottom: 12),
                        decoration: BoxDecoration(
                          color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.35),
                          borderRadius: BorderRadius.circular(2),
                        ),
                      ),
                    ),
                    Text(
                      AppLocalizations.of(context).expIncAddDocument,
                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 12),
                    FilledButton.icon(
                      onPressed: () => Navigator.pop(ctx, false),
                      icon: const Icon(Icons.trending_down),
                      label: Text(AppLocalizations.of(context).documentTypeExpense),
                    ),
                    const SizedBox(height: 10),
                    FilledButton.icon(
                      onPressed: () => Navigator.pop(ctx, true),
                      icon: const Icon(Icons.trending_up),
                      label: Text(AppLocalizations.of(context).documentTypeIncome),
                    ),
                    const SizedBox(height: 10),
                    OutlinedButton(
                      onPressed: () => Navigator.pop(ctx, null),
                      child: Text(AppLocalizations.of(context).cancel),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      );
    }

    return showDialog<bool>(
      context: context,
      builder: (ctx) {
        return AlertDialog(
          title: Text(AppLocalizations.of(context).expIncAddDocument),
          content: Text(AppLocalizations.of(context).expIncChooseDocumentType),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: Text(AppLocalizations.of(context).cancel),
            ),
            FilledButton.icon(
              onPressed: () => Navigator.pop(ctx, false),
              icon: const Icon(Icons.trending_down),
              label: Text(AppLocalizations.of(context).documentTypeExpense),
            ),
            FilledButton.icon(
              onPressed: () => Navigator.pop(ctx, true),
              icon: const Icon(Icons.trending_up),
              label: Text(AppLocalizations.of(context).documentTypeIncome),
            ),
          ],
        );
      },
    );
  }

  /// مشاهده جزئیات سند
  void _onView(ExpenseIncomeDocument document) async {
    if (!context.mounted) return;
    final ctx = context;
    try {
      // دریافت جزئیات کامل سند
      final fullDoc = await _service.getById(document.id);
      if (fullDoc == null) {
        if (!ctx.mounted) return;
        SnackBarHelper.show(ctx, message: AppLocalizations.of(context).rpDocumentNotFound);
        return;
      }

      // نمایش دیالوگ مشاهده جزئیات
      if (!ctx.mounted) return;
      await showDialog(
        context: ctx,
        builder: (_) => ExpenseIncomeDetailsDialog(
          document: fullDoc,
          calendarController: widget.calendarController,
          businessId: widget.businessId,
          apiClient: widget.apiClient,
        ),
      );
    } catch (e) {
      if (!ctx.mounted) return;
      SnackBarHelper.show(
        ctx,
        message:
            AppLocalizations.of(context).rpErrorLoadingDetailsP0('${ErrorExtractor.forContext(e, ctx)}'),
      );
    }
  }

  /// ویرایش سند
  void _onEdit(ExpenseIncomeDocument document) async {
    if (!context.mounted) return;
    if (!widget.authStore.canWriteSection('expenses_income')) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).expIncYouDoNotHavePermissionTo2);
      return;
    }
    final ctx = context;
    try {
      // دریافت جزئیات کامل سند
      final fullDoc = await _service.getById(document.id);
      if (fullDoc == null) {
        if (!ctx.mounted) return;
        SnackBarHelper.show(ctx, message: AppLocalizations.of(context).rpDocumentNotFound);
        return;
      }
      if (!ctx.mounted) return;
      final result = await showDialog<bool>(
        context: ctx,
        builder: (_) => ExpenseIncomeFormDialog(
          businessId: widget.businessId,
          calendarController: widget.calendarController,
          isIncome: fullDoc.isIncome,
          businessInfo: widget.authStore.currentBusiness,
          apiClient: widget.apiClient,
          initialDocument: fullDoc,
        ),
      );

      if (result == true) {
        _refreshData();
      }
    } catch (e) {
      if (!ctx.mounted) return;
      SnackBarHelper.show(
        ctx,
        message:
            AppLocalizations.of(context).rpErrorPreparingEditP0('${ErrorExtractor.forContext(e, ctx)}'),
      );
    }
  }

  /// حذف سند
  void _onDelete(ExpenseIncomeDocument document) {
    if (!widget.authStore.canDeleteSection('expenses_income')) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).expIncYouDoNotHavePermissionTo3);
      return;
    }
    showDialog<void>(
      context: context,
      useRootNavigator: true,
      builder: (dialogContext) => AlertDialog(
        title: Text(AppLocalizations.of(context).deleteConfirmTitle),
        content: Text(AppLocalizations.of(context).rpDeletingDocumentP0CannotBeUndone('${document.code}')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () async {
              Navigator.pop(dialogContext);
              await _performDelete(document);
            },
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );
  }

  /// انجام عملیات حذف
  Future<void> _performDelete(ExpenseIncomeDocument document) async {
    final navigator = Navigator.of(context, rootNavigator: true);
    try {
      showDialog<void>(
        context: context,
        useRootNavigator: true,
        barrierDismissible: false,
        builder: (_) => const Center(child: CircularProgressIndicator()),
      );

      final success = await _service.delete(document.id);
      if (success) {
        if (navigator.canPop()) {
          navigator.pop();
        }
        if (!mounted) return;
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).rpDocumentP0DeletedSuccessfully('${document.code}'));
        setState(() {
          _selectedCount = 0; // پاک‌سازی شمارنده انتخاب پس از حذف
        });
        _refreshData();
      } else {
        if (navigator.canPop()) {
          navigator.pop();
        }
        if (!mounted) return;
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).rpErrorDeletingDocument);
      }
    } catch (e) {
      if (navigator.canPop()) {
        navigator.pop();
      }
      if (!mounted) return;

      String message = AppLocalizations.of(context).rpErrorDeletingDocument;
      int? statusCode;
      if (e is DioException) {
        statusCode = e.response?.statusCode;
        final data = e.response?.data;
        try {
          final detail = (data is Map<String, dynamic>) ? data['detail'] : null;
          if (detail is Map<String, dynamic>) {
            final err = detail['error'];
            if (err is Map<String, dynamic>) {
              final m = err['message'];
              if (m is String && m.trim().isNotEmpty) {
                message = m;
              }
            }
          }
        } catch (_) {
          // ignore parse errors
        }

        if (statusCode == 404) {
          message = AppLocalizations.of(context).expIncDocumentNotFoundOrAlreadyDeleted;
          _refreshData();
        } else if (statusCode == 403) {
          message = AppLocalizations.of(context).expIncYouDoNotHavePermissionTo4;
        } else if (statusCode == 409) {
          // پیام از سرور استخراج شده است (مثلاً سند قفل/دارای وابستگی)
          if (message == AppLocalizations.of(context).rpErrorDeletingDocument) {
            message = AppLocalizations.of(context).expIncThisDocumentCannotBeDeleted;
          }
        }
      } else {
        message = ErrorExtractor.forContext(e, context);
      }

      SnackBarHelper.showError(context, message: message);
    }
  }

  /// حذف گروهی اسناد انتخاب‌شده
  Future<void> _onBulkDelete() async {
    if (!widget.authStore.canDeleteSection('expenses_income')) {
      if (mounted) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).expIncYouDoNotHavePermissionTo3);
      }
      return;
    }
    // استخراج آیتم‌های انتخاب‌شده از جدول
    final state = _tableKey.currentState;
    if (state == null) return;

    List<dynamic> selectedItems = const [];
    try {
      // ignore: avoid_dynamic_calls
      selectedItems = (state as dynamic).getSelectedItems();
    } catch (_) {}

    if (selectedItems.isEmpty) return;

    // نگاشت به مدل و شناسه‌ها
    final docs = selectedItems.cast<ExpenseIncomeDocument>();
    final ids = docs.map((d) => d.id).toList();
    final codes = docs.map((d) => d.code).toList();

    // تایید کاربر
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: true,
      builder: (ctx) {
        return AlertDialog(
          title: Text(AppLocalizations.of(context).documentConfirmBulkDeleteTitle),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(AppLocalizations.of(context).rpSelectedDocumentsP0('${ids.length}')),
              const SizedBox(height: 8),
              Text(AppLocalizations.of(context).rpThisActionCannotBeUndoneContinue),
              if (codes.isNotEmpty) ...[
                const SizedBox(height: 8),
                Text(AppLocalizations.of(context).rpSampleCodesP0P1('${codes.take(5).join(', ')}', '${codes.length > 5 ? ' ...' : ''}')),
              ],
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).reportTemplateDelete)),
          ],
        );
      },
    );

    if (confirmed != true) return;

    // نمایش لودینگ (همان navigator ریشه که دیالوگ روی آن باز می‌شود — هماهنگ با invoices_list_page)
    if (!context.mounted) return;
    final rootNavigator = Navigator.of(context, rootNavigator: true);
    showDialog<void>(
      context: context,
      useRootNavigator: true,
      barrierDismissible: false,
      builder: (_) => const Center(child: CircularProgressIndicator()),
    );

    try {
      await _service.deleteMultiple(ids);
      if (!mounted) return;
      if (rootNavigator.canPop()) {
        rootNavigator.pop();
      }
      SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).rpP0DocumentsDeletedSuccessfully('${ids.length}'));
      setState(() {
        _selectedCount = 0; // پاک‌سازی شمارنده انتخاب پس از حذف گروهی
      });
      _refreshData();
    } catch (e) {
      if (rootNavigator.canPop()) {
        rootNavigator.pop();
      }
      if (!mounted) return;
      final message = e is DioException && (e.message?.trim().isNotEmpty ?? false)
          ? e.message!
          : ErrorExtractor.forContext(e, context);
      SnackBarHelper.showError(context, message: message);
    }
  }
}

class _PopupRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final bool isDestructive;
  const _PopupRow({
    required this.icon,
    required this.label,
    this.isDestructive = false,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = isDestructive ? theme.colorScheme.error : theme.iconTheme.color;
    return Row(
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(width: 8),
        Text(
          label,
          style: isDestructive ? TextStyle(color: theme.colorScheme.error) : null,
        ),
      ],
    );
  }
}