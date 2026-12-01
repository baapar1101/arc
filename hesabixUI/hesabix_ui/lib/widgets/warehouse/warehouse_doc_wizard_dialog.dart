import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../core/calendar_controller.dart';
import '../../core/date_utils.dart';
import '../../models/warehouse_invoice_source.dart';
import '../../utils/number_formatters.dart';
import '../../utils/responsive_helper.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class WarehouseDocWizardResult {
  final bool isManual;
  final String? sourceKey;
  final String? docType;
  final int? invoiceId;
  final String? invoiceCode;
  final String? sourceLabel;

  const WarehouseDocWizardResult.manual()
    : isManual = true,
      sourceKey = null,
      docType = null,
      invoiceId = null,
      invoiceCode = null,
      sourceLabel = null;

  const WarehouseDocWizardResult.invoice({
    required this.sourceKey,
    required this.docType,
    required this.invoiceId,
    required this.invoiceCode,
    required this.sourceLabel,
  }) : isManual = false;
}

class WarehouseDocSourceOption {
  final String key;
  final String title;
  final String description;
  final IconData icon;
  final String? docType;
  WarehouseDocSourceOption({
    required this.key,
    required this.title,
    required this.description,
    required this.icon,
    this.docType,
  });

  bool get isManual => key == 'manual';
}

List<WarehouseDocSourceOption> _sourceOptions(BuildContext context) => [
  WarehouseDocSourceOption(
    key: 'manual',
    title: AppLocalizations.of(context).whWizManualTransfer,
    description:
        AppLocalizations.of(context).whWizDefineATransferWithoutAnInvoice,
    icon: Icons.edit_note,
  ),
  WarehouseDocSourceOption(
    key: 'sales',
    title: AppLocalizations.of(context).basalamSyncInvoiceTypeSales,
    description: AppLocalizations.of(context).whWizSelectSalesInvoicesWithNoTransfer,
    icon: Icons.shopping_cart_checkout,
    docType: 'issue',
  ),
  WarehouseDocSourceOption(
    key: 'purchase',
    title: AppLocalizations.of(context).fixedAssetsViewInvoice,
    description: AppLocalizations.of(context).whWizReceivePurchasedGoodsIntoTheWarehouse,
    icon: Icons.inventory_2_outlined,
    docType: 'receipt',
  ),
  WarehouseDocSourceOption(
    key: 'sales_return',
    title: AppLocalizations.of(context).invoiceTypeSalesReturn,
    description: AppLocalizations.of(context).whWizReturnGoodsFromTheCustomer,
    icon: Icons.assignment_return,
    docType: 'receipt',
  ),
  WarehouseDocSourceOption(
    key: 'purchase_return',
    title: AppLocalizations.of(context).invoiceTypePurchaseReturn,
    description: AppLocalizations.of(context).whWizSendReturnedGoodsBackToThe,
    icon: Icons.assignment_return_outlined,
    docType: 'issue',
  ),
  WarehouseDocSourceOption(
    key: 'production',
    title: AppLocalizations.of(context).invoiceTypeProduction,
    description: AppLocalizations.of(context).whWizTransferLinkedToAProductionOr,
    icon: Icons.precision_manufacturing,
    docType: 'issue',
  ),
  WarehouseDocSourceOption(
    key: 'waste',
    title: AppLocalizations.of(context).invoiceTypeWaste,
    description: AppLocalizations.of(context).whWizRemoveDefectiveWasteGoodsFromThe,
    icon: Icons.delete_outline,
    docType: 'issue',
  ),
  WarehouseDocSourceOption(
    key: 'direct_consumption',
    title: AppLocalizations.of(context).invoiceTypeDirectConsumption,
    description: AppLocalizations.of(context).whWizGoodsConsumedOnAProjectOr,
    icon: Icons.local_fire_department_outlined,
    docType: 'issue',
  ),
];

class WarehouseDocWizardDialog extends StatefulWidget {
  final int businessId;
  final ApiClient apiClient;
  final CalendarController? calendarController;

  const WarehouseDocWizardDialog({
    super.key,
    required this.businessId,
    required this.apiClient,
    this.calendarController,
  });

  @override
  State<WarehouseDocWizardDialog> createState() =>
      _WarehouseDocWizardDialogState();
}

class _WarehouseDocWizardDialogState extends State<WarehouseDocWizardDialog> {
  int _currentStep = 0;
  WarehouseDocSourceOption? _selectedOption;
  WarehouseInvoiceSource? _selectedInvoice;
  bool _includeCompleted = false;

  @override
  void initState() {
    super.initState();
  }

  @override
  void dispose() {
    super.dispose();
  }

  void _selectInvoice(Map<String, dynamic> item) {
    try {
      final invoice = WarehouseInvoiceSource.fromJson(item);
      setState(() {
        _selectedInvoice = invoice;
      });
      debugPrint('Invoice selected: ${invoice.code}, ID: ${invoice.invoiceId}');
    } catch (e) {
      debugPrint('Error parsing invoice: $e');
      debugPrint('Item data: $item');
    }
  }

  void _goToInvoices() {
    if (_selectedOption == null) return;
    if (_selectedOption!.isManual) {
      Navigator.of(context).pop(const WarehouseDocWizardResult.manual());
      return;
    }
    setState(() {
      _currentStep = 1;
      _selectedInvoice = null;
    });
  }

  void _confirmInvoiceSelection() {
    debugPrint('_confirmInvoiceSelection called');
    debugPrint('_selectedOption: ${_selectedOption?.key}');
    debugPrint(
      '_selectedInvoice: ${_selectedInvoice?.code} (ID: ${_selectedInvoice?.invoiceId})',
    );

    if (_selectedOption == null || _selectedInvoice == null) {
      debugPrint('Cannot confirm: _selectedOption or _selectedInvoice is null');
      return;
    }

    final result = WarehouseDocWizardResult.invoice(
      sourceKey: _selectedOption!.key,
      docType:
          _selectedOption!.docType ??
          _selectedInvoice!.warehouseDocTypeHint ??
          'issue',
      invoiceId: _selectedInvoice!.invoiceId,
      invoiceCode: _selectedInvoice!.code,
      sourceLabel: _selectedOption!.title,
    );

    debugPrint(
      'Returning result: invoiceId=${result.invoiceId}, code=${result.invoiceCode}',
    );
    Navigator.of(context).pop(result);
  }

  String _stateLabel(String state) {
    switch (state) {
      case 'draft':
        return AppLocalizations.of(context).whWizHasADraft;
      case 'posted':
        return AppLocalizations.of(context).woocommerceOrderStatusCompleted;
      case 'partial':
        return AppLocalizations.of(context).whWizIncomplete;
      case 'missing':
        return AppLocalizations.of(context).invoiceWarehouseReleaseNone;
      default:
        return state;
    }
  }

  Color _stateColor(BuildContext context, String state) {
    switch (state) {
      case 'draft':
        return SemanticColorResolver.warning(context);
      case 'posted':
        return SemanticColorResolver.positive(context);
      case 'partial':
        return Colors.amber;
      default:
        return Theme.of(context).colorScheme.primary;
    }
  }

  Widget _buildSourceStep({required bool singleColumnCards}) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final isMobile = ResponsiveHelper.isMobile(context);
        final isTablet = ResponsiveHelper.isTablet(context);
        final cardWidth = singleColumnCards
            ? constraints.maxWidth
            : isMobile
            ? (constraints.maxWidth - 24) / 2
            : isTablet
            ? (constraints.maxWidth - 36) / 3
            : 210.0;

        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              AppLocalizations.of(context).whWizFirstChooseWhatThisTransferIs,
              style: Theme.of(context).textTheme.bodyLarge,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: _sourceOptions(context).map((option) {
                final selected = _selectedOption?.key == option.key;
                return GestureDetector(
                  onTap: () => setState(() => _selectedOption = option),
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    width: cardWidth,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(
                        color: selected
                            ? Theme.of(context).colorScheme.primary
                            : Colors.grey.shade300,
                        width: selected ? 2 : 1,
                      ),
                      color: selected
                          ? Theme.of(
                              context,
                            ).colorScheme.primaryContainer.withOpacity(0.4)
                          : Colors.white,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(
                          option.icon,
                          color: Theme.of(context).colorScheme.primary,
                        ),
                        const SizedBox(height: 8),
                        Text(
                          option.title,
                          style: Theme.of(context).textTheme.titleSmall
                              ?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          option.description,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(color: Colors.black87),
                        ),
                      ],
                    ),
                  ),
                );
              }).toList(),
            ),
          ],
        );
      },
    );
  }

  Widget _buildInvoiceSearchTable() {
    final isJalali = widget.calendarController?.isJalali ?? false;
    if (_selectedOption == null || _selectedOption!.isManual) {
      return const SizedBox.shrink();
    }
    return DataTableWidget<Map<String, dynamic>>(
      key: ValueKey('${_selectedOption?.key}_$_includeCompleted'),
      config: DataTableConfig<Map<String, dynamic>>(
        endpoint:
            '/api/v1/warehouse-docs/business/${widget.businessId}/sources/invoices/search',
        title: null,
        showSearch: true,
        showFilters: false,
        showPagination: true,
        showColumnSearch: false,
        showRefreshButton: false,
        showClearFiltersButton: false,
        showBackButton: false,
        showTableIcon: false,
        enableRowSelection: false,
        enableMultiRowSelection: false,
        searchFields: ['code'],
        columns: [
          TextColumn('code', AppLocalizations.of(context).workflowFieldInvoiceCode, width: ColumnWidth.medium),
          TextColumn(
            'person_name',
            AppLocalizations.of(context).fixedAssetsCounterparty,
            width: ColumnWidth.medium,
            formatter: (item) =>
                item['person_name']?.toString() ?? AppLocalizations.of(context).whWizNoCounterparty,
          ),
          DateColumn(
            'document_date',
            AppLocalizations.of(context).dateLabel,
            width: ColumnWidth.medium,
            formatter: (item) {
              final dateStr = item['document_date']?.toString();
              if (dateStr == null || dateStr.isEmpty) return null;
              final date = DateTime.tryParse(dateStr);
              if (date == null) return null;
              return HesabixDateUtils.formatForDisplay(date, isJalali);
            },
          ),
          NumberColumn(
            'net_amount',
            AppLocalizations.of(context).loanFacilityAmount,
            width: ColumnWidth.medium,
            decimalPlaces: 0,
            formatter: (item) {
              final amount = item['net_amount'];
              if (amount == null) return null;
              return formatWithThousands(amount, decimalPlaces: 0);
            },
          ),
          CustomColumn(
            'warehouse_state',
            AppLocalizations.of(context).loanFacilitySummaryStatus,
            width: ColumnWidth.small,
            builder: (item, index) {
              final state = item['warehouse_state']?.toString() ?? 'missing';
              return Chip(
                label: Text(_stateLabel(state)),
                backgroundColor: _stateColor(context, state).withOpacity(0.15),
                labelStyle: TextStyle(
                  color: _stateColor(context, state),
                  fontSize: 12,
                ),
                visualDensity: VisualDensity.compact,
              );
            },
          ),
        ],
        additionalParams: {
          'invoice_type': _selectedOption!.key,
          if (_includeCompleted) 'include_completed': true,
        },
        rowColorBuilder: (item, index) {
          try {
            final invoice = WarehouseInvoiceSource.fromJson(item);
            if (_selectedInvoice?.invoiceId == invoice.invoiceId) {
              return Theme.of(
                context,
              ).colorScheme.primaryContainer.withOpacity(0.3);
            }
          } catch (e) {
            // Ignore parsing errors
          }
          return null;
        },
        onRowTap: (item) {
          _selectInvoice(item);
        },
        onRowDoubleTap: (item) {
          _selectInvoice(item);
          if (_selectedInvoice != null && _selectedOption != null) {
            Future.microtask(() => _confirmInvoiceSelection());
          }
        },
        emptyStateMessage: AppLocalizations.of(context).whWizNoInvoiceMatchesTheFilter,
      ),
      fromJson: (json) => json,
      calendarController: widget.calendarController,
    );
  }

  Widget _buildInvoiceStepHeader() {
    if (_selectedOption == null || _selectedOption!.isManual) {
      return const SizedBox.shrink();
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          AppLocalizations.of(context).whWizSelectRelatedInvoiceP0('${_selectedOption?.title ?? ''}'),
          style: Theme.of(context).textTheme.titleMedium,
        ),
        const SizedBox(height: 12),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(AppLocalizations.of(context).whWizShowInvoicesThatAlreadyHaveA),
          value: _includeCompleted,
          onChanged: (val) {
            setState(() {
              _includeCompleted = val ?? false;
            });
          },
        ),
        const SizedBox(height: 8),
      ],
    );
  }

  Widget _buildBottomActions({required bool isMobile}) {
    final children = <Widget>[
      if (_currentStep == 1)
        TextButton(
          onPressed: () => setState(() {
            _currentStep = 0;
            _selectedInvoice = null;
          }),
          child: Text(AppLocalizations.of(context).undo),
        ),
      TextButton(
        onPressed: () => Navigator.of(context).pop(),
        child: Text(AppLocalizations.of(context).cancel),
      ),
      const SizedBox(width: 8),
      FilledButton(
        onPressed: _currentStep == 0
            ? (_selectedOption == null ? null : _goToInvoices)
            : (_selectedInvoice == null ? null : _confirmInvoiceSelection),
        child: Text(_currentStep == 0 ? AppLocalizations.of(context).authContinue : AppLocalizations.of(context).whWizConfirmAndContinue),
      ),
    ];

    if (isMobile) {
      return SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              FilledButton(
                onPressed: _currentStep == 0
                    ? (_selectedOption == null ? null : _goToInvoices)
                    : (_selectedInvoice == null
                          ? null
                          : _confirmInvoiceSelection),
                child: Text(_currentStep == 0 ? AppLocalizations.of(context).authContinue : AppLocalizations.of(context).whWizConfirmAndContinue),
              ),
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  if (_currentStep == 1)
                    TextButton(
                      onPressed: () => setState(() {
                        _currentStep = 0;
                        _selectedInvoice = null;
                      }),
                      child: Text(AppLocalizations.of(context).undo),
                    )
                  else
                    const SizedBox.shrink(),
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: Text(AppLocalizations.of(context).cancel),
                  ),
                ],
              ),
            ],
          ),
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        border: Border(top: BorderSide(color: Colors.grey.shade300)),
      ),
      child: Row(mainAxisAlignment: MainAxisAlignment.end, children: children),
    );
  }

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    final screenWidth = media.size.width;
    final screenHeight = media.size.height;
    final isMobile = ResponsiveHelper.isMobile(context);
    final isTablet = ResponsiveHelper.isTablet(context);

    final dialogWidth =
        (isMobile
                ? screenWidth * 0.95
                : isTablet
                ? screenWidth * 0.85
                : screenWidth > 1200
                ? 900.0
                : screenWidth * 0.75)
            .toDouble();

    final dialogHeight =
        (_currentStep == 0
                ? (isMobile ? screenHeight * 0.6 : 400.0)
                : (isMobile ? screenHeight * 0.75 : 580.0))
            .toDouble();

    final titleText = _currentStep == 0 ? AppLocalizations.of(context).whWizCreateANewTransfer : AppLocalizations.of(context).installmentsFiltersInvoiceButton;
    final stepLabel = AppLocalizations.of(context).whWizStepP0Of2('${_currentStep + 1}');

    if (isMobile) {
      return PopScope(
        canPop: false,
        child: Dialog.fullscreen(
          child: Scaffold(
            appBar: AppBar(
              leading: IconButton(
                icon: const Icon(Icons.close),
                onPressed: () => Navigator.of(context).pop(),
                tooltip: AppLocalizations.of(context).close,
              ),
              title: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(titleText),
                  Text(
                    stepLabel,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: Theme.of(
                        context,
                      ).colorScheme.onSurface.withOpacity(0.75),
                    ),
                  ),
                ],
              ),
              titleSpacing: 0,
            ),
            body: _currentStep == 0
                ? SingleChildScrollView(
                    padding: const EdgeInsets.all(16),
                    child: _buildSourceStep(singleColumnCards: true),
                  )
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                        child: _buildInvoiceStepHeader(),
                      ),
                      Expanded(
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          child: _buildInvoiceSearchTable(),
                        ),
                      ),
                    ],
                  ),
            bottomNavigationBar: _buildBottomActions(isMobile: true),
          ),
        ),
      );
    }

    return PopScope(
      canPop: false,
      child: Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: Container(
          constraints: BoxConstraints(
            maxWidth: dialogWidth,
            maxHeight: screenHeight * 0.9,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Theme.of(
                    context,
                  ).colorScheme.primaryContainer.withOpacity(0.3),
                  borderRadius: const BorderRadius.only(
                    topLeft: Radius.circular(12),
                    topRight: Radius.circular(12),
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      _currentStep == 0
                          ? Icons.add_circle_outline
                          : Icons.receipt_long,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            titleText,
                            style: Theme.of(context).textTheme.titleLarge
                                ?.copyWith(fontWeight: FontWeight.bold),
                          ),
                          Text(
                            stepLabel,
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(
                                  color: Theme.of(
                                    context,
                                  ).colorScheme.onSurface.withOpacity(0.75),
                                ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: () => Navigator.of(context).pop(),
                      tooltip: AppLocalizations.of(context).close,
                    ),
                  ],
                ),
              ),
              Flexible(
                child: Container(
                  constraints: BoxConstraints(
                    maxHeight: dialogHeight,
                    minHeight: 360,
                  ),
                  padding: const EdgeInsets.all(16),
                  child: _currentStep == 0
                      ? SingleChildScrollView(
                          child: _buildSourceStep(singleColumnCards: false),
                        )
                      : Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            _buildInvoiceStepHeader(),
                            Expanded(child: _buildInvoiceSearchTable()),
                          ],
                        ),
                ),
              ),
              _buildBottomActions(isMobile: false),
            ],
          ),
        ),
      ),
    );
  }
}
