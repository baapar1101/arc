import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:dio/dio.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/fiscal_year_controller.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/services/business_dashboard_service.dart';
import 'package:hesabix_ui/services/currency_service.dart';
import 'package:hesabix_ui/widgets/data_table/helpers/data_table_utils.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/currency_display_utils.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

class JournalLedgerReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  
  const JournalLedgerReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<JournalLedgerReportPage> createState() => _JournalLedgerReportPageState();
}

class _JournalLedgerReportPageState extends State<JournalLedgerReportPage> {
  // Filters
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedFiscalYearId;
  int? _selectedCurrencyId;
  int? _rialCurrencyId;
  String? _selectedDocumentType;
  bool _includeProforma = false;
  
  // Data
  List<Map<String, dynamic>> _fiscalYears = [];
  List<Map<String, dynamic>> _currencies = [];
  
  // Summary from API response
  Map<String, dynamic>? _summary;
  bool _isExportingElectronic = false;

  // Document types
  final Map<String, String> _documentTypes = {
    'invoice_sales': AppLocalizations.of(context).basalamSyncInvoiceTypeSales,
    'invoice_sales_return': AppLocalizations.of(context).invoiceTypeSalesReturn,
    'invoice_purchase': AppLocalizations.of(context).fixedAssetsViewInvoice,
    'invoice_purchase_return': AppLocalizations.of(context).invoiceTypePurchaseReturn,
    'invoice_production': AppLocalizations.of(context).jrLedProductionInvoice,
    'invoice_direct_consumption': AppLocalizations.of(context).invoiceTypeDirectConsumption,
    'invoice_waste': AppLocalizations.of(context).invoiceTypeWaste,
    'receipt': AppLocalizations.of(context).repairShopReceived,
    'payment': AppLocalizations.of(context).installmentsTablePaid,
    'transfer': AppLocalizations.of(context).transfers,
    'expense_income': AppLocalizations.of(context).jrLedIncomeExpense,
    'opening_balance': AppLocalizations.of(context).openingBalance,
    'manual_document': AppLocalizations.of(context).documentTypeManual,
    'check_endorse': AppLocalizations.of(context).jrLedChequeEndorsement,
    'check_clear': AppLocalizations.of(context).jrLedChequeCollection,
    'check_pay': AppLocalizations.of(context).jrLedChequePayment,
    'check_return': AppLocalizations.of(context).chkLeftBounceCheck,
    'check_bounce': AppLocalizations.of(context).jrLedBouncedCheque,
    'check_deposit': AppLocalizations.of(context).jrLedDepositToAccount,
    'check_delete': AppLocalizations.of(context).chkLeftDeleteCheck,
  };

  @override
  void initState() {
    super.initState();
    _loadFiscalYears();
    _loadCurrencies();
  }

  Future<void> _loadFiscalYears() async {
    try {
      final svc = BusinessDashboardService(ApiClient());
      final items = await svc.listFiscalYears(widget.businessId);
      final defaultFyId = await FiscalYearController.resolveDefaultId(widget.businessId, items);
      if (!mounted) return;
      setState(() {
        _fiscalYears = items;
        _selectedFiscalYearId = defaultFyId;
      });
    } catch (_) {
      // ignore errors
    }
  }

  Future<void> _loadCurrencies() async {
    try {
      final svc = CurrencyService(ApiClient());
      final items = await svc.listBusinessCurrencies(businessId: widget.businessId);
      if (!mounted) return;
      setState(() {
        _currencies = items;
        _rialCurrencyId = _findRialCurrencyId(items);
        // پیش‌فرض: همه ارزها (= مبالغ پایه در بک‌اند)
        _selectedCurrencyId = null;
      });
    } catch (_) {
      // ignore errors
    }
  }

  void _refreshData() {
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _fetchSummary() async {
    try {
      final api = ApiClient();
      final requestData = <String, dynamic>{
        'take': 1,
        'skip': 0,
        ..._additionalParams(),
      };
      
      final res = await api.post<Map<String, dynamic>>(
        '/api/v1/businesses/${widget.businessId}/reports/journal-ledger',
        data: requestData,
      );
      
      final body = res.data;
      if (body is Map<String, dynamic> && body['data'] is Map<String, dynamic>) {
        final data = body['data'] as Map<String, dynamic>;
        final summary = data['summary'] as Map<String, dynamic>?;
        if (summary != null && mounted) {
          setState(() {
            _summary = summary;
          });
        }
      }
    } catch (_) {
      // Ignore errors
    }
  }

  Map<String, dynamic> _additionalParams() {
    return {
      if (_fromDate != null) 'date_from': _fromDate!.toIso8601String().split('T').first,
      if (_toDate != null) 'date_to': _toDate!.toIso8601String().split('T').first,
      if (_selectedFiscalYearId != null) 'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedCurrencyId != null) 'currency_id': _selectedCurrencyId,
      if (_selectedDocumentType != null) 'document_type': _selectedDocumentType,
      'include_proforma': _includeProforma,
    };
  }

  int? _findRialCurrencyId(List<Map<String, dynamic>> currencies) {
    for (final currency in currencies) {
      final code = (currency['code'] ?? currency['name'] ?? '').toString().toUpperCase();
      if (code == 'IRR' || code == 'RIAL') {
        final id = currency['id'];
        if (id is int) return id;
      }
    }
    return null;
  }

  Future<void> _exportElectronicBooks() async {
    if (_isExportingElectronic) return;

    final rialCurrencyId = _rialCurrencyId;
    if (rialCurrencyId == null) {
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).jrLedTheIrrCurrencyIdForThe,
      );
      return;
    }

    setState(() => _isExportingElectronic = true);
    final t = AppLocalizations.of(context);

    try {
      final api = ApiClient();
      final response = await api.post<List<int>>(
        '/api/v1/businesses/${widget.businessId}/reports/journal-ledger/export/electronic-books',
        data: {
          ..._additionalParams(),
          'currency_id': rialCurrencyId,
          'format': 'auto',
        },
        options: Options(
          responseType: ResponseType.bytes,
          headers: {
            'X-Calendar-Type': widget.calendarController.isJalali ? 'jalali' : 'gregorian',
          },
        ),
      );

      final data = response.data;
      if (data == null || data.isEmpty) {
        throw Exception(AppLocalizations.of(context).glRepEmptyServerResponse);
      }

      final exportFormat = response.headers.value('x-export-format')?.toLowerCase() ?? 'xlsx';
      final extension = exportFormat == 'csv' ? 'csv' : 'xlsx';

      final result = await BytesExportService.exportResponse(
        response: response,
        fallbackBaseName:
            'electronic_journal_ledger_${DateTime.now().millisecondsSinceEpoch}',
        fallbackExt: extension,
      );

      if (!mounted) return;
      BytesExportService.showFeedback(context, result);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: '${t.exportError}: ${ErrorExtractor.forContext(e, context)}',
      );
    } finally {
      if (mounted) {
        setState(() => _isExportingElectronic = false);
      }
    }
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  String get _baseCurrencyUnit {
    Map<String, dynamic>? def;
    for (final c in _currencies) {
      if (c['is_default'] == true) {
        def = c;
        break;
      }
    }
    def ??= _currencies.isNotEmpty ? _currencies.first : null;
    if (def == null) return AppLocalizations.of(context).taxCurrencyRial;
    return currencyUnitLabelFromBusinessCurrencyMap(def);
  }

  String _formatLedgerAmount(Map<String, dynamic> m, String amountKey, String nativeKey) {
    final amountsInBase = m['amounts_in_base'] == true || _selectedCurrencyId == null;
    final unit = (m['document_currency_symbol'] ?? m['document_currency_code'] ?? '')
        .toString();
    final dp = (m['document_currency_decimal_places'] as num?)?.toInt() ?? 2;
    return formatReportLedgerAmount(
      amount: m[amountKey],
      amountsInBase: amountsInBase,
      nativeAmount: m[nativeKey],
      documentCurrencyUnit: unit,
      baseUnit: _baseCurrencyUnit,
      baseDecimalPlaces: 0,
      nativeDecimalPlaces: dp,
    );
  }

  String _formatAccount(dynamic code, dynamic name) {
    if (code == null && name == null) return '-';
    if (code == null) return name?.toString() ?? '-';
    if (name == null) return code.toString();
    return '${code} - ${name}';
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/businesses/${widget.businessId}/reports/journal-ledger',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.journalLedgerReportTable,
      reportModuleKey: 'journal_ledger',
      reportSubtype: 'list',
      title: t.reportsJournalLedgerTitle,
      showRowNumbers: true,
      columns: [
        DateColumn(
          'document_date',
          AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            final date = m['document_date'];
            if (date == null) return '';
            DateTime? dateObj;
            if (date is DateTime) {
              dateObj = date;
            } else if (date is String) {
              dateObj = DateTime.tryParse(date);
            }
            if (dateObj == null) return date.toString();
            return HesabixDateUtils.formatForDisplay(
              dateObj,
              widget.calendarController.isJalali,
            );
          },
        ),
        TextColumn(
          'document_type_name',
          AppLocalizations.of(context).documentType,
          formatter: (item) => (item as Map<String, dynamic>)['document_type_name']?.toString() ?? '',
        ),
        TextColumn(
          'document_code',
          AppLocalizations.of(context).docDetailsDocumentNumber,
          formatter: (item) => (item as Map<String, dynamic>)['document_code']?.toString() ?? '',
        ),
        TextColumn(
          'description',
          AppLocalizations.of(context).workflowFieldDocDescription,
          formatter: (item) => (item as Map<String, dynamic>)['description']?.toString() ?? '',
        ),
        TextColumn(
          'general_account_code',
          AppLocalizations.of(context).jrLedGeneralLedgerAccountCode,
          formatter: (item) => (item as Map<String, dynamic>)['general_account_code']?.toString() ?? '',
        ),
        TextColumn(
          'general_account_name',
          AppLocalizations.of(context).jrLedGeneralLedgerAccountTitle,
          formatter: (item) => (item as Map<String, dynamic>)['general_account_name']?.toString() ?? '',
        ),
        TextColumn(
          'subsidiary_account_code',
          AppLocalizations.of(context).jrLedSubsidiaryAccountCode,
          formatter: (item) => (item as Map<String, dynamic>)['subsidiary_account_code']?.toString() ?? '',
        ),
        TextColumn(
          'subsidiary_account_name',
          AppLocalizations.of(context).jrLedSubsidiaryAccountTitle,
          formatter: (item) => (item as Map<String, dynamic>)['subsidiary_account_name']?.toString() ?? '',
        ),
        TextColumn(
          'debit_account',
          t.debitAccount,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return _formatAccount(m['debit_account_code'], m['debit_account_name']);
          },
        ),
        NumberColumn(
          'debit_amount',
          AppLocalizations.of(context).jrLedDebitAmount,
          formatter: (item) => _formatLedgerAmount(
            item as Map<String, dynamic>,
            'debit_amount',
            'native_debit_amount',
          ),
        ),
        TextColumn(
          'credit_account',
          t.creditAccount,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return _formatAccount(m['credit_account_code'], m['credit_account_name']);
          },
        ),
        NumberColumn(
          'credit_amount',
          AppLocalizations.of(context).jrLedCreditAmount,
          formatter: (item) => _formatLedgerAmount(
            item as Map<String, dynamic>,
            'credit_amount',
            'native_credit_amount',
          ),
        ),
        TextColumn(
          'person_name',
          AppLocalizations.of(context).fixedAssetsCounterparty,
          formatter: (item) => (item as Map<String, dynamic>)['person_name']?.toString() ?? '',
        ),
      ],
      searchFields: const ['document_code', 'description', 'general_account_code', 'general_account_name', 'subsidiary_account_code', 'subsidiary_account_name', 'debit_account_name', 'credit_account_name', 'person_name'],
      defaultPageSize: 50,
      additionalParams: _additionalParams(),
      showExportButtons: true,
      customHeaderActions: [
        Tooltip(
          message: AppLocalizations.of(context).jrLedExportInTheTaxAuthorityElectronic,
          child: FilledButton.tonalIcon(
            onPressed: _isExportingElectronic ? null : _exportElectronicBooks,
            icon: _isExportingElectronic
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.upload_file_outlined),
            label: Text(AppLocalizations.of(context).jrLedElectronicLedger),
          ),
        ),
      ],
      excelEndpoint: '/api/v1/businesses/${widget.businessId}/reports/journal-ledger/export/excel',
      pdfEndpoint: '/api/v1/businesses/${widget.businessId}/reports/journal-ledger/export/pdf',
      getExportParams: () => _additionalParams(),
      footerTotals: {
        'debit_amount': AppLocalizations.of(context).totalsDebit,
        'credit_amount': AppLocalizations.of(context).totalsCredit,
      },
      defaultSortBy: 'document_date',
      defaultSortDesc: false,
      expandBodyHeightToFitRows: true,
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;
    
    return Scaffold(
      backgroundColor: cs.surface,
      appBar: AppBar(
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        title: Text(t.reportsJournalLedgerTitle),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: t.refresh,
            onPressed: _refreshData,
          ),
        ],
      ),
      body: LayoutBuilder(
        builder: (context, constraints) {
          return Column(
            children: [
              // Scrollable filters and summary section
              SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // Filters
                    Card(
                        margin: const EdgeInsets.all(16),
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Wrap(
                                spacing: 16,
                                runSpacing: 16,
                                children: [
                                  // Fiscal Year
                                  SizedBox(
                                    width: 280,
                                    child: DropdownButtonFormField<int>(
                                      value: _selectedFiscalYearId,
                                      decoration: InputDecoration(
                                        labelText: AppLocalizations.of(context).installmentsFiltersFiscalYear,
                                        border: const OutlineInputBorder(),
                                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                                      ),
                                      items: _fiscalYears.map((fy) {
                                        return DropdownMenuItem<int>(
                                          value: fy['id'] as int?,
                                          child: Text(
                                            fy['title']?.toString() ?? '',
                                            overflow: TextOverflow.ellipsis,
                                            maxLines: 1,
                                          ),
                                        );
                                      }).toList(),
                                      onChanged: (value) {
                                        setState(() {
                                          _selectedFiscalYearId = value;
                                        });
                                        _refreshData();
                                      },
                                    ),
                                  ),
                                  
                                  // Date From
                                  SizedBox(
                                    width: 180,
                                    child: DateInputField(
                                      value: _fromDate,
                                      calendarController: widget.calendarController,
                                      onChanged: (date) {
                                        setState(() {
                                          _fromDate = date;
                                        });
                                        _refreshData();
                                      },
                                    ),
                                  ),
                                  
                                  // Date To
                                  SizedBox(
                                    width: 180,
                                    child: DateInputField(
                                      value: _toDate,
                                      calendarController: widget.calendarController,
                                      onChanged: (date) {
                                        setState(() {
                                          _toDate = date;
                                        });
                                        _refreshData();
                                      },
                                    ),
                                  ),
                                  
                                  // Currency — فقط چندارزی
                                  if (_currencies.length > 1)
                                  SizedBox(
                                    width: 220,
                                    child: DropdownButtonFormField<int?>(
                                      value: _selectedCurrencyId,
                                      decoration: InputDecoration(
                                        labelText: AppLocalizations.of(context).loanFacilitySummaryCurrency,
                                        border: const OutlineInputBorder(),
                                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                                      ),
                                      items: [
                                        DropdownMenuItem<int?>(
                                          value: null,
                                          child: Text(AppLocalizations.of(context).pplTxAllCurrenciesBaseEquivalent),
                                        ),
                                        ..._currencies.map<DropdownMenuItem<int?>>((c) {
                                          final id = c['id'] as int?;
                                          final code = (c['code'] ?? '').toString();
                                          final name = (c['title'] ?? c['name'] ?? '').toString();
                                          final displayName = code.isNotEmpty ? '$code - $name' : name;
                                          return DropdownMenuItem<int?>(
                                            key: ValueKey('currency_$id'),
                                            value: id,
                                            child: Text(
                                              displayName,
                                              overflow: TextOverflow.ellipsis,
                                              maxLines: 1,
                                            ),
                                          );
                                        }).toList(),
                                      ],
                                      onChanged: (val) {
                                        setState(() {
                                          _selectedCurrencyId = val;
                                        });
                                        _refreshData();
                                      },
                                    ),
                                  ),
                                  
                                  // Document Type
                                  SizedBox(
                                    width: 200,
                                    child: DropdownButtonFormField<String>(
                                      value: _selectedDocumentType,
                                      decoration: InputDecoration(
                                        labelText: AppLocalizations.of(context).documentType,
                                        border: const OutlineInputBorder(),
                                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                                      ),
                                      items: [
                                        DropdownMenuItem<String>(
                                          value: null,
                                          child: Text(AppLocalizations.of(context).allTypes),
                                        ),
                                        ..._documentTypes.entries.map((entry) {
                                          return DropdownMenuItem<String>(
                                            value: entry.key,
                                            child: Text(entry.value),
                                          );
                                        }),
                                      ],
                                      onChanged: (value) {
                                        setState(() {
                                          _selectedDocumentType = value;
                                        });
                                        _refreshData();
                                      },
                                    ),
                                  ),
                                  
                                  // Include Proforma
                                  SizedBox(
                                    width: 200,
                                    child: CheckboxListTile(
                                      title: Text(AppLocalizations.of(context).glRepIncludeDraftDocuments),
                                      value: _includeProforma,
                                      onChanged: (value) {
                                        setState(() {
                                          _includeProforma = value ?? false;
                                        });
                                        _refreshData();
                                      },
                                      contentPadding: EdgeInsets.zero,
                                      dense: true,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                      
                      // Balance Validation Warning
                      if (_summary != null && _summary!['balance_valid'] == false)
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                          child: Card(
                            color: cs.errorContainer,
                            child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Row(
                                children: [
                                  Icon(Icons.warning, color: cs.onErrorContainer),
                                  const SizedBox(width: 12),
                                  Expanded(
                                    child: Text(
                                      AppLocalizations.of(context).jrLedNotInBalanceDifferenceP0('${_formatNumber(_summary!['balance_diff'])}'),
                                      style: TextStyle(
                                        color: cs.onErrorContainer,
                                        fontWeight: FontWeight.bold,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      
                      // Summary Cards
                      if (_summary != null)
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          child: Row(
                            children: [
                              Expanded(
                                child: Card(
                                  child: Padding(
                                    padding: const EdgeInsets.all(16),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          AppLocalizations.of(context).totalsDebit,
                                          style: TextStyle(
                                            fontSize: 12,
                                            color: cs.onSurface.withOpacity(0.7),
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          _formatNumber(_summary!['total_debit']),
                                          style: const TextStyle(
                                            fontSize: 18,
                                            fontWeight: FontWeight.bold,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: Card(
                                  child: Padding(
                                    padding: const EdgeInsets.all(16),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          AppLocalizations.of(context).totalsCredit,
                                          style: TextStyle(
                                            fontSize: 12,
                                            color: cs.onSurface.withOpacity(0.7),
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          _formatNumber(_summary!['total_credit']),
                                          style: const TextStyle(
                                            fontSize: 18,
                                            fontWeight: FontWeight.bold,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: Card(
                                  color: _summary!['balance_valid'] == true 
                                      ? cs.primaryContainer 
                                      : cs.errorContainer,
                                  child: Padding(
                                    padding: const EdgeInsets.all(16),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          AppLocalizations.of(context).jrLedBalanceStatus,
                                          style: TextStyle(
                                            fontSize: 12,
                                            color: (_summary!['balance_valid'] == true 
                                                ? cs.onPrimaryContainer 
                                                : cs.onErrorContainer).withOpacity(0.7),
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          _summary!['balance_valid'] == true ? AppLocalizations.of(context).woocommerceControlConnectionOk : AppLocalizations.of(context).jrLedNotInBalance,
                                          style: TextStyle(
                                            fontSize: 18,
                                            fontWeight: FontWeight.bold,
                                            color: _summary!['balance_valid'] == true 
                                                ? cs.onPrimaryContainer 
                                                : cs.onErrorContainer,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                  ],
                ),
              ),
              
              // Data Table - takes remaining space with minimum height for 10 rows
              Expanded(
                child: LayoutBuilder(
                  builder: (context, tableConstraints) {
                    // Calculate minimum height for 10 rows
                    // Each row is 38px (dense mode) + header 40px + footer ~60px + padding ~32px = ~510px
                    final minHeight = 510.0;
                    final availableHeight = tableConstraints.maxHeight;
                    // Use available height if it's more than minimum, otherwise use minimum
                    final tableHeight = availableHeight > minHeight ? availableHeight : minHeight;
                    
                    return SizedBox(
                      height: tableHeight,
                      child: DataTableWidget<Map<String, dynamic>>(
                        key: ValueKey(
                          'journal_ledger_${_selectedFiscalYearId}_${_selectedCurrencyId}_${_selectedDocumentType}_${_includeProforma}_${_fromDate?.toIso8601String()}_${_toDate?.toIso8601String()}',
                        ),
                        config: _buildTableConfig(t),
                        fromJson: (json) => Map<String, dynamic>.from(json),
                        calendarController: widget.calendarController,
                        onRefresh: _fetchSummary,
                      ),
                    );
                  },
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}

