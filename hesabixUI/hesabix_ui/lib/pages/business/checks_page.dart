import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../core/date_utils.dart';
import '../../utils/number_formatters.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/data_table/data_table_config.dart';
import '../../widgets/permission/permission_widgets.dart';
import '../../widgets/invoice/person_combobox_widget.dart';
import '../../models/person_model.dart';
import '../../services/check_service.dart';
import '../../widgets/invoice/bank_account_combobox_widget.dart';
import 'check_form_page.dart';
import 'check_details_dialog.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../services/list_filter_preferences_service.dart';
import '../../services/marketplace_service.dart';
import '../../widgets/marketplace/plugin_marketplace_utils.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class ChecksPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController calendarController;

  const ChecksPage({super.key, required this.businessId, required this.authStore, required this.calendarController});

  @override
  State<ChecksPage> createState() => _ChecksPageState();

  /// Static map to store page states by business ID for external refresh
  static final Map<int, _ChecksPageState> _pageStates = {};

  /// Get the page state for a specific business ID
  // ignore: library_private_types_in_public_api
  static _ChecksPageState? getPageState(int businessId) {
    return _pageStates[businessId];
  }

  /// Clear the page state for a specific business ID
  static void clearPageState(int businessId) {
    _pageStates.remove(businessId);
  }
}

class _ChecksPageState extends State<ChecksPage> {
  final GlobalKey _tableKey = GlobalKey();
  Person? _selectedPerson;
  final _checkService = CheckService();
  bool _advancedAccountingActive = false;

  @override
  void initState() {
    super.initState();
    // Register this page instance for external refresh access
    ChecksPage._pageStates[widget.businessId] = this;
    _loadAdvancedAccountingLicense();
  }

  Future<void> _loadAdvancedAccountingLicense() async {
    try {
      final list = await MarketplaceService().listBusinessPlugins(
        businessId: widget.businessId,
      );
      if (!mounted) return;
      setState(() {
        _advancedAccountingActive = activeMarketplacePluginCodes(
          list,
        ).contains(kAdvancedAccountingPluginCode);
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _advancedAccountingActive = false;
      });
    }
  }

  @override
  void dispose() {
    // Clean up the page state when disposed
    ChecksPage._pageStates.remove(widget.businessId);
    super.dispose();
  }

  void _refresh() {
    try {
      (_tableKey.currentState as dynamic)?.refresh();
    } catch (_) {}
  }

  /// Public method to refresh the data table
  void refresh() {
    _refresh();
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);

    if (!widget.authStore.canReadSection('checks')) {
      return AccessDeniedPage(message: t.accessDenied);
    }

    return Scaffold(
      body: SingleChildScrollView(
        child: DataTableWidget<Map<String, dynamic>>(
          key: _tableKey,
          config: _buildConfig(t, context),
          fromJson: (json) => json,
          calendarController: widget.calendarController,
        ),
      ),
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildConfig(AppLocalizations t, BuildContext context) {
    String formatCheckDate(Map<String, dynamic> row, String key) {
      return HesabixDateUtils.formatApiDateForDisplay(
        row[key],
        widget.calendarController.isJalali,
        rawValue: row['${key}_raw'],
      );
    }

    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/checks/businesses/${widget.businessId}/checks',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.checksTable,
      title: AppLocalizations.of(context).reportsChecksTitle,
      excelEndpoint: '/api/v1/checks/businesses/${widget.businessId}/checks/export/excel',
      pdfEndpoint: '/api/v1/checks/businesses/${widget.businessId}/checks/export/pdf',
      getExportParams: () => {
        'business_id': widget.businessId,
        if (_selectedPerson != null) 'person_id': _selectedPerson!.id,
      },
      additionalParams: {if (_selectedPerson != null) 'person_id': _selectedPerson!.id},
      showBackButton: true,
      onBack: () {
        if (!mounted) return;
        if (context.canPop()) {
          context.pop();
        }
      },
      showTableIcon: false,
      showRowNumbers: true,
      enableRowSelection: true,
      enableMultiRowSelection: true,
      showColumnSearch: true,
      showActiveFilters: true,
      showClearFiltersButton: true,
      columns: [
        TextColumn(
          'type',
          AppLocalizations.of(context).categoryType,
          width: ColumnWidth.small,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'received', label: AppLocalizations.of(context).chkLeftReceivable),
            FilterOption(value: 'transferred', label: AppLocalizations.of(context).chkLeftPayable),
          ],
          formatter: (row) =>
              (row['type'] == 'received') ? AppLocalizations.of(context).chkLeftReceivable : (row['type'] == 'transferred' ? AppLocalizations.of(context).chkLeftPayable : '-'),
        ),
        TextColumn(
          'person_name',
          AppLocalizations.of(context).chkLeftIssuerParty,
          width: ColumnWidth.large,
          formatter: (row) => (row['drawer_person_name'] ?? row['person_name'] ?? '-'),
        ),
        TextColumn(
          'endorsed_to_person_name',
          AppLocalizations.of(context).chkLeftEndorsedTo,
          width: ColumnWidth.medium,
          formatter: (row) {
            final name = row['endorsed_to_person_name'] ?? row['current_holder_name'];
            if (name != null && name.toString().isNotEmpty) return name.toString();
            final status = (row['status'] ?? '').toString();
            return status == 'ENDORSED' ? '-' : '';
          },
        ),
        DateColumn(
          'issue_date',
          AppLocalizations.of(context).chkLeftIssueDate,
          width: ColumnWidth.medium,
          filterType: ColumnFilterType.dateRange,
          formatter: (row) => formatCheckDate(row, 'issue_date'),
        ),
        DateColumn(
          'due_date',
          AppLocalizations.of(context).installmentsTableDueDate,
          width: ColumnWidth.medium,
          filterType: ColumnFilterType.dateRange,
          formatter: (row) => formatCheckDate(row, 'due_date'),
        ),
        TextColumn(
          'check_number',
          AppLocalizations.of(context).workflowFieldCheckNumber,
          width: ColumnWidth.medium,
          formatter: (row) => (row['check_number'] ?? '-'),
        ),
        TextColumn(
          'sayad_code',
          AppLocalizations.of(context).chkLeftSayadId,
          width: ColumnWidth.medium,
          formatter: (row) => (row['sayad_code'] ?? '-'),
        ),
        TextColumn('bank_name', AppLocalizations.of(context).accountTypeBank, width: ColumnWidth.medium, formatter: (row) => (row['bank_name'] ?? '-')),
        TextColumn('branch_name', AppLocalizations.of(context).chkLeftBranch, width: ColumnWidth.medium, formatter: (row) => (row['branch_name'] ?? '-')),
        NumberColumn(
          'amount',
          AppLocalizations.of(context).loanFacilityAmount,
          width: ColumnWidth.medium,
          formatter: (row) => formatWithThousands(row['amount']),
        ),
        TextColumn('currency', AppLocalizations.of(context).loanFacilitySummaryCurrency, width: ColumnWidth.small, formatter: (row) => (row['currency'] ?? '-')),
        TextColumn(
          'status',
          AppLocalizations.of(context).loanFacilitySummaryStatus,
          width: ColumnWidth.medium,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'RECEIVED_ON_HAND', label: AppLocalizations.of(context).chkLeftOnHandReceivable),
            FilterOption(value: 'TRANSFERRED_ISSUED', label: AppLocalizations.of(context).chkLeftIssuedPayable),
            FilterOption(value: 'DEPOSITED', label: AppLocalizations.of(context).chkLeftDepositedToBank),
            FilterOption(value: 'CLEARED', label: AppLocalizations.of(context).chkLeftClearedCollected),
            FilterOption(value: 'ENDORSED', label: AppLocalizations.of(context).chkLeftEndorsedToAPerson),
            FilterOption(value: 'RETURNED', label: AppLocalizations.of(context).chkLeftReturned),
            FilterOption(value: 'BOUNCED', label: AppLocalizations.of(context).chkLeftBounced),
            FilterOption(value: 'CANCELLED', label: AppLocalizations.of(context).procRevoke),
          ],
          formatter: (row) {
            final s = (row['status'] ?? '').toString();
            switch (s) {
              case 'RECEIVED_ON_HAND':
                return AppLocalizations.of(context).chkLeftOnHandReceivable;
              case 'TRANSFERRED_ISSUED':
                return AppLocalizations.of(context).chkLeftIssuedPayable;
              case 'DEPOSITED':
                return AppLocalizations.of(context).chkLeftDepositedToBank;
              case 'CLEARED':
                return AppLocalizations.of(context).chkLeftClearedCollected;
              case 'ENDORSED':
                return AppLocalizations.of(context).chkLeftEndorsedToAPerson;
              case 'RETURNED':
                return AppLocalizations.of(context).chkLeftReturned;
              case 'BOUNCED':
                return AppLocalizations.of(context).chkLeftBounced;
              case 'CANCELLED':
                return AppLocalizations.of(context).procRevoke;
            }
            return '-';
          },
        ),
        ActionColumn(
          'actions',
          t.actions,
          actions: [
            DataTableAction(
              icon: Icons.edit,
              label: t.edit,
              onTap: (row) {
                final id = row is Map<String, dynamic> ? row['id'] : null;
                if (id is int) {
                  _showCheckFormDialog(context, checkId: id);
                }
              },
            ),
            DataTableAction(
              icon: Icons.arrow_forward,
              label: AppLocalizations.of(context).chkLeftEndorsement,
              onTap: (row) {
                final type = (row['type'] ?? '').toString();
                final status = (row['status'] ?? '').toString();
                final can =
                    type == 'received' &&
                    (status.isEmpty || ['RECEIVED_ON_HAND', 'RETURNED', 'BOUNCED'].contains(status));
                if (can) {
                  _openEndorseDialog(context, row as Map<String, dynamic>);
                } else {
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisActionIsNotAllowedIn);
                }
              },
            ),
            DataTableAction(
              icon: Icons.check_circle,
              label: AppLocalizations.of(context).collect,
              onTap: (row) {
                final type = (row['type'] ?? '').toString();
                final status = (row['status'] ?? '').toString();
                if (type == 'received' && status != 'CLEARED') {
                  _openClearDialog(context, row as Map<String, dynamic>);
                } else {
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisActionCannotBePerformedOn);
                }
              },
            ),
            DataTableAction(
              icon: Icons.payment,
              label: AppLocalizations.of(context).installmentsTablePaid,
              onTap: (row) {
                final type = (row['type'] ?? '').toString();
                final status = (row['status'] ?? '').toString();
                if (type == 'transferred' && status != 'CLEARED') {
                  _openPayDialog(context, row as Map<String, dynamic>);
                } else {
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisActionCannotBePerformedOn);
                }
              },
            ),
            DataTableAction(
              icon: Icons.reply,
              label: AppLocalizations.of(context).oaReturn,
              onTap: (row) => _confirmReturn(context, row as Map<String, dynamic>),
            ),
            DataTableAction(
              icon: Icons.block,
              label: AppLocalizations.of(context).procReturn,
              onTap: (row) {
                final type = (row['type'] ?? '').toString();
                final status = (row['status'] ?? '').toString();
                final canBounceReceived =
                    type == 'received' && (status == 'DEPOSITED' || status == 'CLEARED');
                final canBounceTransferred = type == 'transferred' && status != 'CLEARED';
                if (canBounceReceived || canBounceTransferred) {
                  _confirmBounce(context, row as Map<String, dynamic>);
                } else if (type == 'received') {
                  SnackBarHelper.show(
                    context,
                    message: AppLocalizations.of(context).chkLeftBankReturnIsOnlyAllowedFor,
                  );
                } else {
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisActionIsNotAllowedIn);
                }
              },
            ),
            DataTableAction(
              icon: Icons.account_balance,
              label: AppLocalizations.of(context).dashDeposited,
              onTap: (row) {
                final type = (row['type'] ?? '').toString();
                final status = (row['status'] ?? '').toString();
                if (type == 'received' && (status.isEmpty || status == 'RECEIVED_ON_HAND')) {
                  _confirmDeposit(context, row as Map<String, dynamic>);
                } else {
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisActionIsNotAllowedIn);
                }
              },
            ),
            if (widget.authStore.canWriteSection('checks'))
              DataTableAction(
                icon: Icons.delete,
                label: t.delete,
                onTap: (row) {
                  _confirmDelete(context, row as Map<String, dynamic>);
                },
                isDestructive: true,
              ),
          ],
        ),
      ],
      searchFields: ['check_number', 'sayad_code', 'bank_name', 'branch_name', 'person_name'],
      filterFields: ['type', 'currency', 'issue_date', 'due_date', 'status'],
      defaultPageSize: 20,
      customHeaderActions: [
        // فیلتر شخص
        SizedBox(
          width: 280,
          child: PersonComboboxWidget(
            businessId: widget.businessId,
            selectedPerson: _selectedPerson,
            onChanged: (p) {
              setState(() {
                _selectedPerson = p;
              });
            },
            isRequired: false,
            label: AppLocalizations.of(context).person,
            hintText: AppLocalizations.of(context).crmEntLeftSearchPerson,
          ),
        ),
        if (_advancedAccountingActive) ...[
          const SizedBox(width: 8),
          Tooltip(
            message: AppLocalizations.of(context).chkLeftCheckAveraging,
            child: IconButton(
              onPressed: () {
                context.go('/business/${widget.businessId}/checks/reconciliation');
              },
              icon: const Icon(Icons.calculate),
            ),
          ),
        ],
        const SizedBox(width: 8),
        PermissionButton(
          section: 'checks',
          action: 'add',
          authStore: widget.authStore,
          child: Tooltip(
            message: t.add,
            child: IconButton(onPressed: () => _showCheckFormDialog(context), icon: const Icon(Icons.add)),
          ),
        ),
      ],
      expandBodyHeightToFitRows: true,
      onRowTap: (row) {
        _showCheckDetailsDialog(context, row as Map<String, dynamic>);
      },
    );
  }

  Future<void> _openEndorseDialog(BuildContext context, Map<String, dynamic> row) async {
    Person? selectedPerson;
    await showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (dialogContext, setDialogState) {
          return AlertDialog(
            title: Text(AppLocalizations.of(context).chkLeftEndorseCheckToAPerson),
            content: SizedBox(
              width: 360,
              child: PersonComboboxWidget(
                businessId: widget.businessId,
                showFinancialBalance: true,
                selectedPerson: selectedPerson,
                onChanged: (p) {
                  setDialogState(() {
                    selectedPerson = p;
                  });
                },
                isRequired: true,
                label: AppLocalizations.of(context).chkLeftDestinationPerson,
                hintText: AppLocalizations.of(context).invTxSelectPerson,
              ),
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx), child: Text(AppLocalizations.of(context).cancel)),
              FilledButton(
                onPressed: () async {
                  if (selectedPerson == null) return;
                  if (!context.mounted) return;
                  try {
                    await _checkService.endorse(
                      checkId: row['id'] as int,
                      body: {'target_person_id': selectedPerson!.id},
                    );
                    if (!context.mounted) return;
                    Navigator.pop(ctx);
                    _refresh();
                  } catch (e) {
                    if (!context.mounted) return;
                    Navigator.pop(ctx);
                    SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
                  }
                },
                child: Text(AppLocalizations.of(context).submit),
              ),
            ],
          );
        },
      ),
    );
  }

  Future<void> _openClearDialog(BuildContext context, Map<String, dynamic> row) async {
    BankAccountOption? selected;
    final currencyId = row['currency_id'] as int?;
    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).chkLeftCollectCheckAtBank),
        content: SizedBox(
          width: 420,
          child: BankAccountComboboxWidget(
            businessId: widget.businessId,
            selectedAccountId: null,
            filterCurrencyId: currencyId,
            onChanged: (opt) => selected = opt,
            label: AppLocalizations.of(context).loanFacilityBankAccount,
            hintText: AppLocalizations.of(context).walletSelectBankAccountHint,
            isRequired: true,
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(
            onPressed: () async {
              if (selected == null || (selected!.id).isEmpty) return;
              if (!context.mounted) return;
              try {
                await _checkService.clear(
                  checkId: row['id'] as int,
                  body: {'bank_account_id': int.tryParse(selected!.id) ?? 0},
                );
                if (!context.mounted) return;
                Navigator.pop(ctx);
                _refresh();
              } catch (e) {
                if (!context.mounted) return;
                Navigator.pop(ctx);
                SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
              }
            },
            child: Text(AppLocalizations.of(context).submit),
          ),
        ],
      ),
    );
  }

  Future<void> _openPayDialog(BuildContext context, Map<String, dynamic> row) async {
    BankAccountOption? selected;
    final currencyId = row['currency_id'] as int?;
    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).chkLeftPayPayableCheck),
        content: SizedBox(
          width: 420,
          child: BankAccountComboboxWidget(
            businessId: widget.businessId,
            selectedAccountId: null,
            filterCurrencyId: currencyId,
            onChanged: (opt) => selected = opt,
            label: AppLocalizations.of(context).loanFacilityBankAccount,
            hintText: AppLocalizations.of(context).walletSelectBankAccountHint,
            isRequired: true,
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(
            onPressed: () async {
              if (selected == null || (selected!.id).isEmpty) return;
              if (!context.mounted) return;
              try {
                await _checkService.pay(
                  checkId: row['id'] as int,
                  body: {'bank_account_id': int.tryParse(selected!.id) ?? 0},
                );
                if (!context.mounted) return;
                Navigator.pop(ctx);
                _refresh();
              } catch (e) {
                if (!context.mounted) return;
                Navigator.pop(ctx);
                SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
              }
            },
            child: Text(AppLocalizations.of(context).submit),
          ),
        ],
      ),
    );
  }

  Future<void> _confirmReturn(BuildContext context, Map<String, dynamic> row) async {
    final type = (row['type'] ?? '').toString();
    final status = (row['status'] ?? '').toString();
    final checkId = row['id'] as int;

    if (status == 'CLEARED') {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftAClearedCheckCannotBeReturned);
      return;
    }
    if (status == 'CANCELLED') {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftAVoidedCheckCannotBeReturned);
      return;
    }

    String? returnType;
    String confirmMessage;

    if (type == 'transferred') {
      if (status == 'RETURNED') {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisCheckHasAlreadyBeenReturned);
        return;
      }
      confirmMessage = AppLocalizations.of(context).chkLeftThePayableCheckWillMoveTo;
    } else if (type == 'received') {
      if (status == 'RETURNED') {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftThisCheckHasAlreadyBeenReturned2);
        return;
      }
      if (status == 'ENDORSED') {
        final choice = await showDialog<String>(
          context: context,
          builder: (ctx) {
            var selected = 'from_endorsee';
            return StatefulBuilder(
              builder: (context, setState) => AlertDialog(
                title: Text(AppLocalizations.of(context).chkLeftCheckReturnType),
                content: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      AppLocalizations.of(context).chkLeftTheCheckWasEndorsedToP0('${row['endorsed_to_person_name'] ?? row['current_holder_name'] ?? AppLocalizations.of(context).chkEndorseeFallback}'),
                    ),
                    const SizedBox(height: 16),
                    RadioListTile<String>(
                      title: Text(AppLocalizations.of(context).chkLeftReturnFromEndorsee),
                      subtitle: Text(AppLocalizations.of(context).chkLeftTheCheckStaysInYourHand),
                      value: 'from_endorsee',
                      groupValue: selected,
                      onChanged: (v) => setState(() => selected = v ?? 'from_endorsee'),
                    ),
                    RadioListTile<String>(
                      title: Text(AppLocalizations.of(context).chkLeftReturnToIssuer),
                      subtitle: Text(
                        AppLocalizations.of(context).chkLeftCancelEndorsementAndReturnTheCheck('${row['drawer_person_name'] ?? row['person_name'] ?? AppLocalizations.of(context).chkDrawerFallback}'),
                      ),
                      value: 'to_drawer',
                      groupValue: selected,
                      onChanged: (v) => setState(() => selected = v ?? 'to_drawer'),
                    ),
                  ],
                ),
                actions: [
                  TextButton(onPressed: () => Navigator.pop(ctx), child: Text(AppLocalizations.of(context).cancel)),
                  FilledButton(onPressed: () => Navigator.pop(ctx, selected), child: Text(AppLocalizations.of(context).authContinue)),
                ],
              ),
            );
          },
        );
        if (choice == null || !context.mounted) return;
        returnType = choice;
        confirmMessage = choice == 'from_endorsee'
            ? AppLocalizations.of(context).chkLeftTheCheckWillComeBackTo
            : AppLocalizations.of(context).chkLeftEndorsementWillBeCancelledAndThe;
      } else if (status.isEmpty ||
          status == 'RECEIVED_ON_HAND' ||
          status == 'BOUNCED' ||
          status == 'DEPOSITED') {
        returnType = 'to_drawer';
        final drawer = row['drawer_person_name'] ?? row['person_name'] ?? AppLocalizations.of(context).chkLeftIssuer;
        confirmMessage = status == 'DEPOSITED'
            ? AppLocalizations.of(context).chkLeftTheCheckWillLeaveDepositAnd('${drawer}')
            : AppLocalizations.of(context).chkLeftTheCheckWillBeReturnedTo('${drawer}');
      } else {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftReturnIsNotAllowedInThe);
        return;
      }
    } else {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftInvalidCheckType);
      return;
    }

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).chkLeftConfirmReturn),
        content: Text(confirmMessage),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).no)),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).yes)),
        ],
      ),
    );
    if (ok != true) return;
    if (!context.mounted) return;
    try {
      final body = <String, dynamic>{};
      if (returnType != null) {
        body['return_type'] = returnType;
      }
      if (returnType == 'from_endorsee') {
        final holderId = row['current_holder_id'] ?? row['endorsed_to_person_id'];
        if (holderId != null) {
          body['target_person_id'] = holderId;
        }
      }
      await _checkService.returnCheck(checkId: checkId, body: body);
      _refresh();
      if (context.mounted) {
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).chkLeftReturnWasRecorded);
      }
    } catch (e) {
      if (!context.mounted) return;
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _confirmBounce(BuildContext context, Map<String, dynamic> row) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).chkLeftBounceCheck),
        content: Text(AppLocalizations.of(context).chkLeftAreYouSureYouWantTo),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).no)),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).yes)),
        ],
      ),
    );
    if (ok != true) return;
    if (!context.mounted) return;
    try {
      await _checkService.bounce(checkId: row['id'] as int, body: {});
      _refresh();
    } catch (e) {
      if (!context.mounted) return;
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _confirmDeposit(BuildContext context, Map<String, dynamic> row) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).chkLeftDepositCheckToBank),
        content: Text(AppLocalizations.of(context).chkLeftTheCheckWillMoveToNotes),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).reportTemplateSetDefaultTitle)),
        ],
      ),
    );
    if (ok != true) return;
    if (!context.mounted) return;
    try {
      await _checkService.deposit(checkId: row['id'] as int, body: {});
      _refresh();
    } catch (e) {
      if (!context.mounted) return;
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _confirmDelete(BuildContext context, Map<String, dynamic> row) async {
    final checkNumber = row['check_number']?.toString() ?? AppLocalizations.of(context).taxVatUnknown;
    final status = (row['status'] ?? '').toString();

    // بررسی وضعیت چک
    if (status == 'CLEARED') {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftAClearedCheckCannotBeDeleted);
      return;
    }

    if (status == 'DEPOSITED') {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftADepositedCheckCannotBeDeleted);
      return;
    }

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).chkLeftDeleteCheck),
        content: Text(
          AppLocalizations.of(context).chkLeftAreYouSureYouWantTo2('${checkNumber}'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );

    if (ok != true) return;
    if (!context.mounted) return;

    try {
      await _checkService.delete(row['id'] as int);
      if (!context.mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftCheckDeleted);
      _refresh();
    } catch (e) {
      if (!context.mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).chkLeftErrorDeletingCheckP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  void _showCheckDetailsDialog(BuildContext context, Map<String, dynamic> row) {
    final checkId = row['id'] as int?;
    if (checkId == null) return;

    showDialog(
      context: context,
      builder: (ctx) => CheckDetailsDialog(
        checkId: checkId,
        businessId: widget.businessId,
        authStore: widget.authStore,
        calendarController: widget.calendarController,
        initialData: row,
        onEdit: () {
          Navigator.pop(ctx);
          _showCheckFormDialog(context, checkId: checkId);
        },
      ),
    );
  }

  Future<void> _showCheckFormDialog(BuildContext context, {int? checkId}) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => CheckFormDialog(
        businessId: widget.businessId,
        authStore: widget.authStore,
        checkId: checkId,
        calendarController: widget.calendarController,
        onSuccess: () {
          _refresh();
        },
      ),
    );
    if (result == true) {
      _refresh();
    }
  }
}
