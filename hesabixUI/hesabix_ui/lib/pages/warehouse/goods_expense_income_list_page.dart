import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/api_client.dart';
import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../core/date_utils.dart' show HesabixDateUtils;
import '../../services/goods_expense_income_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/number_formatters.dart' show formatWithThousands;
import '../../utils/snackbar_helper.dart';
import '../../widgets/data_table/data_table.dart';
import '../../core/hesabix_back.dart';
import 'goods_expense_income_form_dialog.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

const String _kSection = 'goods_expense_income';

String docKindLabel(BuildContext context, String? kind) {
  switch (kind) {
    case 'goods_expense':
      return appL10n().geiFmGoodsIssued;
    case 'goods_income':
      return appL10n().geiFmGoodsReceived;
    default:
      return kind ?? '-';
  }
}

String geiStatusLabel(BuildContext context, String? status) {
  switch (status) {
    case 'draft_ops':
      return appL10n().geiListOperationsDraft;
    case 'pending_accounting':
      return appL10n().geiListPendingAccounting;
    case 'draft_accounting':
      return appL10n().geiListAccountingDraft;
    case 'posted':
      return appL10n().finalized;
    case 'cancelled':
      return appL10n().geiListVoided;
    default:
      return status ?? '-';
  }
}

Color? geiStatusColor(BuildContext context, String? status) {
  switch (status) {
    case 'posted':
      return SemanticColorResolver.positive(context);
    case 'cancelled':
      return SemanticColorResolver.negative(context);
    case 'pending_accounting':
      return SemanticColorResolver.warning(context);
    case 'draft_accounting':
      return Colors.blueGrey;
    default:
      return null;
  }
}

class GoodsExpenseIncomeListPage extends StatefulWidget {
  final int businessId;
  const GoodsExpenseIncomeListPage({super.key, required this.businessId});

  @override
  State<GoodsExpenseIncomeListPage> createState() => _GoodsExpenseIncomeListPageState();
}

class _GoodsExpenseIncomeListPageState extends State<GoodsExpenseIncomeListPage> {
  final _svc = GoodsExpenseIncomeService();
  final _searchCtrl = TextEditingController();
  CalendarController? get _calendarController => ApiClient.getCalendarController();

  List<Map<String, dynamic>> _rows = <Map<String, dynamic>>[];
  Map<String, dynamic> _settings = <String, dynamic>{};
  int _page = 1;
  int _pageSize = 20;
  int _total = 0;
  bool _loading = false;
  bool _settingsLoaded = false;
  String? _docKindFilter;
  String? _statusFilter;

  AuthStore? get _auth => ApiClient.getAuthStore();
  bool get _canView => _auth?.hasBusinessPermission(_kSection, 'view') ?? false;
  bool get _canAdd => _auth?.hasBusinessPermission(_kSection, 'add') ?? false;
  bool get _canEdit => _auth?.hasBusinessPermission(_kSection, 'edit') ?? false;
  bool get _canDelete => _auth?.hasBusinessPermission(_kSection, 'delete') ?? false;
  bool get _canSubmit => _auth?.hasBusinessPermission(_kSection, 'submit') ?? false;
  bool get _canAllocate => _auth?.hasBusinessPermission(_kSection, 'allocate') ?? false;
  bool get _canPost => _auth?.hasBusinessPermission(_kSection, 'post') ?? false;
  bool get _canCancel => _auth?.hasBusinessPermission(_kSection, 'cancel') ?? false;

  bool get _isTwoStep => (_settings['workflow_mode'] as String?) == 'two_step';

  static const List<String> _editableStatuses = [
    'draft_ops',
    'pending_accounting',
    'draft_accounting',
  ];

  @override
  void initState() {
    super.initState();
    _loadSettings();
    _refresh();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadSettings() async {
    try {
      final s = await _svc.getSettings(businessId: widget.businessId);
      if (!mounted) return;
      setState(() {
        _settings = s;
        _settingsLoaded = true;
      });
    } catch (_) {
      if (mounted) setState(() => _settingsLoaded = true);
    }
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final res = await _svc.list(
        businessId: widget.businessId,
        page: _page,
        pageSize: _pageSize,
        docKind: _docKindFilter,
        status: _statusFilter,
        search: _searchCtrl.text.trim().isEmpty ? null : _searchCtrl.text.trim(),
      );
      final items = List<Map<String, dynamic>>.from(
        (res['items'] as List?)?.map((e) => Map<String, dynamic>.from(e as Map)) ?? const [],
      );
      if (!mounted) return;
      setState(() {
        _rows = items;
        _total = (res['total'] as num?)?.toInt() ?? items.length;
      });
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: appL10n().geiListErrorLoadingListP0('${ErrorExtractor.forContext(e, context)}'),
      );
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openForm({Map<String, dynamic>? doc, String? initialDocKind}) async {
    final result = await showGlassDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => GoodsExpenseIncomeFormDialog(
        businessId: widget.businessId,
        documentId: doc?['id'] as int?,
        initialDocKind: initialDocKind,
        calendarController: _calendarController,
        settings: _settings,
      ),
    );
    if (result == true) {
      _refresh();
    }
  }

  Future<void> _submitDoc(Map<String, dynamic> doc) async {
    try {
      await _svc.submit(businessId: widget.businessId, documentId: doc['id'] as int);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: appL10n().geiListDocumentSentToAccounting);
      _refresh();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _allocateDoc(Map<String, dynamic> doc) async {
    try {
      await _svc.allocate(businessId: widget.businessId, documentId: doc['id'] as int);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: appL10n().geiListEffectAccountAssigned);
      _refresh();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _postDoc(Map<String, dynamic> doc) async {
    final confirm = await showGlassDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(appL10n().geiListFinalizeDocument),
        content: Text(appL10n().geiListFinalizeDocumentP0ThisCreatesA('${doc['code']}')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(appL10n().aiVoiceAdminCancel)),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(appL10n().payrollFinalizeRun)),
        ],
      ),
    );
    if (confirm != true) return;
    try {
      await _svc.post(businessId: widget.businessId, documentId: doc['id'] as int);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: appL10n().geiListDocumentFinalized);
      _refresh();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _cancelDoc(Map<String, dynamic> doc) async {
    final confirm = await showGlassDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(appL10n().geiListVoidDocument),
        content: Text(appL10n().geiListVoidFinalizedDocumentP0RelatedWarehouse('${doc['code']}')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(appL10n().cancel)),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(appL10n().procRevoke),
          ),
        ],
      ),
    );
    if (confirm != true) return;
    try {
      await _svc.cancel(businessId: widget.businessId, documentId: doc['id'] as int);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: appL10n().geiFmTheDocumentWasVoided);
      _refresh();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _deleteDoc(Map<String, dynamic> doc) async {
    final confirm = await showGlassDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(appL10n().geiListDeleteDocument),
        content: Text(appL10n().xferPgAreYouSureYouWantTo('${doc['code']}')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(appL10n().cancel)),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );
    if (confirm != true) return;
    try {
      await _svc.delete(businessId: widget.businessId, documentId: doc['id'] as int);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: appL10n().geiListDocumentDeleted);
      _refresh();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  bool _isEditable(Map<String, dynamic> doc) => _editableStatuses.contains(doc['status']);

  DataTableConfig<Map<String, dynamic>> _buildTableConfig() {
    final actions = <DataTableAction>[
      DataTableAction(
        icon: Icons.edit,
        label: appL10n().geiListEditView,
        onTap: (item) => _openForm(doc: item as Map<String, dynamic>),
      ),
      if (_isTwoStep && _canSubmit)
        DataTableAction(
          icon: Icons.send,
          label: appL10n().geiFmSendToAccounting,
          onTap: (item) => _submitDoc(item as Map<String, dynamic>),
          enabled: (item) => (item as Map<String, dynamic>)['status'] == 'draft_ops',
        ),
      if (_canAllocate)
        DataTableAction(
          icon: Icons.account_tree,
          label: appL10n().geiFmAssignAccount,
          onTap: (item) => _allocateDoc(item as Map<String, dynamic>),
          enabled: (item) => _editableStatuses.contains((item as Map<String, dynamic>)['status']),
        ),
      if (_canPost)
        DataTableAction(
          icon: Icons.check_circle_outline,
          label: appL10n().payrollFinalizeRun,
          onTap: (item) => _postDoc(item as Map<String, dynamic>),
          enabled: (item) => _editableStatuses.contains((item as Map<String, dynamic>)['status']),
        ),
      if (_canCancel)
        DataTableAction(
          icon: Icons.undo,
          label: appL10n().procRevoke,
          isDestructive: true,
          onTap: (item) => _cancelDoc(item as Map<String, dynamic>),
          enabled: (item) => (item as Map<String, dynamic>)['status'] == 'posted',
        ),
      if (_canDelete)
        DataTableAction(
          icon: Icons.delete,
          label: appL10n().reportTemplateDelete,
          isDestructive: true,
          onTap: (item) => _deleteDoc(item as Map<String, dynamic>),
          enabled: (item) => _isEditable(item as Map<String, dynamic>),
        ),
    ];

    return DataTableConfig<Map<String, dynamic>>(
      endpoint: 'local_goods_expense_income',
      tableId: 'goods_expense_income_table',
      title: appL10n().geiListExpensedIncomeGoods,
      showSearch: false,
      showFilters: false,
      showColumnSearch: false,
      showExportButtons: false,
      showRowNumbers: true,
      enableSorting: false,
      enableGlobalSearch: false,
      enableHorizontalScroll: true,
      columns: [
        ActionColumn('actions', appL10n().reportTemplateRowActions, actions: actions),
        TextColumn(
          'code',
          appL10n().docDetailsDocumentNumber,
          formatter: (item) => (item as Map<String, dynamic>)['code']?.toString() ?? '-',
          width: ColumnWidth.medium,
        ),
        TextColumn(
          'doc_kind',
          appL10n().documentType,
          sortable: false,
          searchable: false,
          formatter: (item) => docKindLabel(context, (item as Map<String, dynamic>)['doc_kind'] as String?),
          width: ColumnWidth.medium,
        ),
        CustomColumn(
          'status',
          appL10n().loanFacilitySummaryStatus,
          sortable: false,
          searchable: false,
          width: ColumnWidth.medium,
          builder: (item, index) {
            final m = item as Map<String, dynamic>;
            final status = m['status'] as String?;
            final color = geiStatusColor(context, status);
            return Chip(
              label: Text(geiStatusLabel(context, status)),
              backgroundColor: color?.withValues(alpha: 0.12),
              labelStyle: TextStyle(color: color, fontWeight: FontWeight.w600),
              visualDensity: VisualDensity.compact,
            );
          },
        ),
        DateColumn(
          'document_date',
          appL10n().yearEndSplitBasisDocumentDate,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return HesabixDateUtils.formatApiDateForDisplay(
              m['document_date'],
              _calendarController?.isJalali ?? true,
              rawValue: m['document_date_raw'],
              fallback: '',
            );
          },
          showTime: false,
          width: ColumnWidth.small,
        ),
        TextColumn(
          'person',
          appL10n().person,
          sortable: false,
          searchable: false,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            final p = m['person'] as Map?;
            return p?['name']?.toString() ?? '-';
          },
          width: ColumnWidth.medium,
        ),
        TextColumn(
          'effect_account',
          appL10n().geiListEffectAccount,
          sortable: false,
          searchable: false,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            final a = m['effect_account'] as Map?;
            if (a == null) return '-';
            return '${a['code'] ?? ''} - ${a['name'] ?? ''}';
          },
          width: ColumnWidth.large,
        ),
        NumberColumn(
          'total_amount',
          appL10n().totalAmount,
          sortable: false,
          formatter: (item) => formatWithThousands((item as Map<String, dynamic>)['total_amount'] ?? 0),
          width: ColumnWidth.medium,
        ),
      ],
      onRowTap: (item) => _openForm(doc: item as Map<String, dynamic>),
      expandBodyHeightToFitRows: true,
      deferVerticalScrollToParent: true,
    );
  }

  Widget _buildFiltersBar() {
    return Card(
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Wrap(
          spacing: 12,
          runSpacing: 12,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            SizedBox(
              width: 220,
              child: TextField(
                controller: _searchCtrl,
                decoration: InputDecoration(
                  labelText: appL10n().geiListSearchDocumentNumberDescription,
                  prefixIcon: Icon(Icons.search),
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                onSubmitted: (_) {
                  _page = 1;
                  _refresh();
                },
              ),
            ),
            SizedBox(
              width: 200,
              child: DropdownButtonFormField<String?>(
                initialValue: _docKindFilter,
                decoration: InputDecoration(
                  labelText: appL10n().documentType,
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                items: [
                  DropdownMenuItem(value: null, child: Text(appL10n().expiryReportAllStatuses)),
                  DropdownMenuItem(value: 'goods_expense', child: Text(appL10n().geiFmGoodsIssued)),
                  DropdownMenuItem(value: 'goods_income', child: Text(appL10n().geiFmGoodsReceived)),
                ],
                onChanged: (v) {
                  setState(() => _docKindFilter = v);
                  _page = 1;
                  _refresh();
                },
              ),
            ),
            SizedBox(
              width: 200,
              child: DropdownButtonFormField<String?>(
                initialValue: _statusFilter,
                decoration: InputDecoration(
                  labelText: appL10n().loanFacilitySummaryStatus,
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                items: [
                  DropdownMenuItem(value: null, child: Text(appL10n().expiryReportAllStatuses)),
                  DropdownMenuItem(value: 'draft_ops', child: Text(appL10n().geiListOperationsDraft)),
                  DropdownMenuItem(value: 'pending_accounting', child: Text(appL10n().geiListPendingAccounting)),
                  DropdownMenuItem(value: 'draft_accounting', child: Text(appL10n().geiListAccountingDraft)),
                  DropdownMenuItem(value: 'posted', child: Text(appL10n().finalized)),
                  DropdownMenuItem(value: 'cancelled', child: Text(appL10n().geiListVoided)),
                ],
                onChanged: (v) {
                  setState(() => _statusFilter = v);
                  _page = 1;
                  _refresh();
                },
              ),
            ),
            IconButton(
              tooltip: appL10n().refresh,
              onPressed: _loading ? null : _refresh,
              icon: const Icon(Icons.refresh),
            ),
            if (_canAdd) ...[
              FilledButton.tonalIcon(
                onPressed: () => _openForm(initialDocKind: 'goods_expense'),
                icon: const Icon(Icons.remove_circle_outline),
                label: Text(appL10n().geiFmGoodsIssued),
              ),
              FilledButton.icon(
                onPressed: () => _openForm(initialDocKind: 'goods_income'),
                icon: const Icon(Icons.add_circle_outline),
                label: Text(appL10n().geiFmGoodsReceived),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (!_settingsLoaded) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    if (!_canView) {
      return Scaffold(
        body: Center(child: Text(appL10n().geiListYouDoNotHavePermissionTo)),
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: Text(appL10n().geiListExpensedIncomeGoods),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
      ),
      body: CustomScrollView(
        slivers: [
          SliverPadding(
            padding: const EdgeInsets.all(12),
            sliver: SliverToBoxAdapter(child: _buildFiltersBar()),
          ),
          SliverPadding(
            padding: const EdgeInsets.fromLTRB(12, 0, 12, 24),
            sliver: SliverToBoxAdapter(
              child: _loading && _rows.isEmpty
                  ? const Padding(
                      padding: EdgeInsets.symmetric(vertical: 48),
                      child: Center(child: CircularProgressIndicator()),
                    )
                  : DataTableWidget<Map<String, dynamic>>(
                      key: ValueKey('gei_table_$_page'),
                      calendarController: _calendarController,
                      config: _buildTableConfig(),
                      fromJson: (json) => json,
                      localRawItems: _rows,
                      localTotalCount: _total,
                      localCurrentPage: _page,
                      localPageSize: _pageSize,
                      onLocalPageChange: (p) {
                        setState(() => _page = p);
                        _refresh();
                      },
                      onLocalPageSizeChange: (s) {
                        setState(() {
                          _pageSize = s.clamp(1, 100);
                          _page = 1;
                        });
                        _refresh();
                      },
                    ),
            ),
          ),
        ],
      ),
    );
  }
}
