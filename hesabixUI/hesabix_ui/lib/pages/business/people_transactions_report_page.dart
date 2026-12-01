import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/fiscal_year_controller.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';
import 'package:hesabix_ui/services/business_dashboard_service.dart';
import 'package:hesabix_ui/services/currency_service.dart';
import 'package:hesabix_ui/widgets/data_table/helpers/data_table_utils.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/widgets/invoice/person_combobox_widget.dart';
import 'package:hesabix_ui/models/person_model.dart';
import 'package:hesabix_ui/services/person_service.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

class PeopleTransactionsReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  final int? initialPersonId;
  
  const PeopleTransactionsReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
    this.initialPersonId,
  });

  @override
  State<PeopleTransactionsReportPage> createState() => _PeopleTransactionsReportPageState();
}

class _PeopleTransactionsReportPageState extends State<PeopleTransactionsReportPage> {
  // Filters
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedFiscalYearId;
  int? _selectedCurrencyId;
  Person? _selectedPerson;
  String? _selectedDocumentType;
  /// summary = مبلغ کل فاکتور؛ comprehensive = ریز اقلام خرید/فروش + دریافت/پرداخت
  String _detailLevel = 'comprehensive';
  
  // Fiscal years and currencies
  List<Map<String, dynamic>> _fiscalYears = [];
  List<Map<String, dynamic>> _currencies = [];

  @override
  void initState() {
    super.initState();
    _loadFiscalYears();
    _loadCurrencies();
    _hydrateInitialPerson();
  }

  Future<void> _hydrateInitialPerson() async {
    final id = widget.initialPersonId;
    if (id == null) return;
    try {
      final person = await PersonService().getPerson(id);
      if (!mounted) return;
      setState(() {
        _selectedPerson = person;
      });
    } catch (_) {
      // ignore
    }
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
        // قرارداد چندارزی: null = همه ارزها → معادل پایه
        _selectedCurrencyId = null;
      });
    } catch (_) {
      // ignore errors
    }
  }


  void _refreshData() {
    // با تغییر key در DataTableWidget، خودکار rebuild می‌شود و config جدید با additionalParams جدید استفاده می‌شود
    if (mounted) {
      setState(() {});
    }
  }

  Map<String, dynamic> _additionalParams() {
    return {
      if (_fromDate != null) 'date_from': _fromDate!.toIso8601String().split('T').first,
      if (_toDate != null) 'date_to': _toDate!.toIso8601String().split('T').first,
      if (_selectedFiscalYearId != null) 'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedCurrencyId != null) 'currency_id': _selectedCurrencyId,
      if (_selectedPerson != null) 'person_ids': [_selectedPerson!.id],
      if (_selectedDocumentType != null) 'document_type': _selectedDocumentType,
      'detail_level': _detailLevel,
    };
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  String _formatOptionalNumber(dynamic value) {
    if (value == null) return '';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString());
    if (n == null) return '';
    return DataTableUtils.formatNumber(n);
  }

  String _formatDate(dynamic value) {
    if (value == null) return '';
    return HesabixDateUtils.formatApiDateForDisplay(
      value,
      widget.calendarController.isJalali,
      fallback: '',
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    final isComprehensive = _detailLevel == 'comprehensive';
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/persons/businesses/${widget.businessId}/reports/people-transactions',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.peopleTransactionsReportTable,
      reportModuleKey: 'people_transactions',
      reportSubtype: 'list',
      title: t.reportsPeopleTransactionsTitle,
      showRowNumbers: true,
      columns: [
        DateColumn(
          'document_date',
          AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return HesabixDateUtils.formatApiDateForDisplay(
              m['document_date'] ?? m['document_date_formatted'],
              widget.calendarController.isJalali,
              rawValue: m['document_date_raw'],
              fallback: '',
            );
          },
        ),
        TextColumn(
          'document_code',
          AppLocalizations.of(context).productCommercialInsightsDocumentCode,
          formatter: (item) => (item as Map<String, dynamic>)['document_code']?.toString() ?? '',
        ),
        TextColumn(
          'person_name',
          AppLocalizations.of(context).pplTxPersonName,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return m['person_name']?.toString() ?? 
                   m['display_name']?.toString() ?? 
                   m['alias_name']?.toString() ?? 
                   '${m['first_name'] ?? ''} ${m['last_name'] ?? ''}'.trim();
          },
        ),
        TextColumn(
          'document_type_name',
          AppLocalizations.of(context).documentType,
          formatter: (item) => (item as Map<String, dynamic>)['document_type_name']?.toString() ?? '',
        ),
        if (isComprehensive)
          TextColumn(
            'product_name',
            AppLocalizations.of(context).productsAndServices,
            formatter: (item) {
              final m = item as Map<String, dynamic>;
              final name = m['product_name']?.toString();
              final code = m['product_code']?.toString();
              if (name == null || name.isEmpty) return '';
              if (code != null && code.isNotEmpty) return '$code — $name';
              return name;
            },
          ),
        if (isComprehensive)
          NumberColumn(
            'quantity',
            AppLocalizations.of(context).quantity,
            formatter: (item) => _formatOptionalNumber((item as Map<String, dynamic>)['quantity']),
          ),
        if (isComprehensive)
          NumberColumn(
            'unit_price',
            AppLocalizations.of(context).docDetailsUnitPrice,
            formatter: (item) => _formatOptionalNumber((item as Map<String, dynamic>)['unit_price']),
          ),
        NumberColumn(
          'debit',
          AppLocalizations.of(context).debit,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['debit']),
        ),
        NumberColumn(
          'credit',
          AppLocalizations.of(context).credit,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['credit']),
        ),
        NumberColumn(
          'running_balance',
          AppLocalizations.of(context).pplTxRunningBalance,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['running_balance']),
        ),
        TextColumn(
          'description',
          AppLocalizations.of(context).reportTemplateFieldDescription,
          formatter: (item) => (item as Map<String, dynamic>)['description']?.toString() ?? '',
        ),
      ],
      searchFields: const ['document_code', 'person_name', 'description', 'product_name'],
      defaultPageSize: 20,
      additionalParams: _additionalParams(),
      showExportButtons: true,
      excelEndpoint: '/api/v1/persons/businesses/${widget.businessId}/reports/people-transactions/export/excel',
      pdfEndpoint: '/api/v1/persons/businesses/${widget.businessId}/reports/people-transactions/export/pdf',
      getExportParams: () => _additionalParams(),
      footerTotals: {
        'debit': AppLocalizations.of(context).totalsDebit,
        'credit': AppLocalizations.of(context).totalsCredit,
      },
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
        title: Text(t.reportsPeopleTransactionsTitle),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: t.refresh,
            onPressed: _refreshData,
          ),
        ],
      ),
      body: Column(
        children: [
          // Filters
          Card(
            margin: const EdgeInsets.all(16),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Wrap(
                spacing: 16,
                runSpacing: 16,
                crossAxisAlignment: WrapCrossAlignment.center,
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
                  
                  // Date Range
                  SizedBox(
                    width: 200,
                    child: DateInputField(
                      labelText: AppLocalizations.of(context).dateFrom,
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
                  
                  SizedBox(
                    width: 200,
                    child: DateInputField(
                      labelText: AppLocalizations.of(context).dateTo,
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
                  
                  // Currency
                  SizedBox(
                    width: 200,
                    child: DropdownButtonFormField<int?>(
                      value: _selectedCurrencyId,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).currency,
                        border: const OutlineInputBorder(),
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                      ),
                      items: [
                        DropdownMenuItem<int?>(
                          value: null,
                          child: Text(AppLocalizations.of(context).pplTxAllCurrenciesBaseEquivalent),
                        ),
                        ..._currencies.map((curr) {
                        final code = curr['code']?.toString() ?? '';
                        final name = curr['name']?.toString() ?? '';
                        final displayText = code.isNotEmpty ? '$code - $name' : name;
                        return DropdownMenuItem<int?>(
                          value: curr['id'] as int?,
                          child: Text(
                            displayText,
                            overflow: TextOverflow.ellipsis,
                            maxLines: 1,
                          ),
                        );
                      }),
                      ],
                      onChanged: (value) {
                        setState(() {
                          _selectedCurrencyId = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Person - استفاده از PersonComboboxWidget
                  SizedBox(
                    width: 280,
                    child: PersonComboboxWidget(
                      businessId: widget.businessId,
                      selectedPerson: _selectedPerson,
                      onChanged: (person) {
                        setState(() {
                          _selectedPerson = person;
                        });
                        _refreshData();
                      },
                      label: AppLocalizations.of(context).person,
                      hintText: AppLocalizations.of(context).documentAllPersons,
                      searchHint: AppLocalizations.of(context).documentSearchPersons,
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
                          child: Text(AppLocalizations.of(context).expiryReportAllStatuses),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_sales',
                          child: Text(AppLocalizations.of(context).sales),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_sales_return',
                          child: Text(AppLocalizations.of(context).invoiceTypeSalesReturn),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_purchase',
                          child: Text(AppLocalizations.of(context).buy),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_purchase_return',
                          child: Text(AppLocalizations.of(context).invoiceTypePurchaseReturn),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_direct_consumption',
                          child: Text(AppLocalizations.of(context).invoiceTypeDirectConsumption),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_production',
                          child: Text(AppLocalizations.of(context).invoiceTypeProduction),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice_waste',
                          child: Text(AppLocalizations.of(context).invoiceTypeWaste),
                        ),
                        DropdownMenuItem<String>(
                          value: 'inventory_transfer',
                          child: Text(AppLocalizations.of(context).pplTxBalanceTransfer),
                        ),
                        DropdownMenuItem<String>(
                          value: 'production',
                          child: Text(AppLocalizations.of(context).invoiceTypeProduction),
                        ),
                        DropdownMenuItem<String>(
                          value: 'opening_balance',
                          child: Text(AppLocalizations.of(context).documentTypeOpeningBalance),
                        ),
                        DropdownMenuItem<String>(
                          value: 'expense',
                          child: Text(AppLocalizations.of(context).documentTypeExpense),
                        ),
                        DropdownMenuItem<String>(
                          value: 'income',
                          child: Text(AppLocalizations.of(context).documentTypeIncome),
                        ),
                        DropdownMenuItem<String>(
                          value: 'receipt',
                          child: Text(AppLocalizations.of(context).repairShopReceived),
                        ),
                        DropdownMenuItem<String>(
                          value: 'payment',
                          child: Text(AppLocalizations.of(context).installmentsTablePaid),
                        ),
                        DropdownMenuItem<String>(
                          value: 'transfer',
                          child: Text(AppLocalizations.of(context).transfers),
                        ),
                        DropdownMenuItem<String>(
                          value: 'manual',
                          child: Text(AppLocalizations.of(context).documentTypeManual),
                        ),
                        DropdownMenuItem<String>(
                          value: 'invoice',
                          child: Text(AppLocalizations.of(context).invoice),
                        ),
                        DropdownMenuItem<String>(
                          value: 'check',
                          child: Text(AppLocalizations.of(context).checks),
                        ),
                      ],
                      onChanged: (value) {
                        setState(() {
                          _selectedDocumentType = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),

                  SizedBox(
                    width: 260,
                    child: DropdownButtonFormField<String>(
                      value: _detailLevel,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).pplTxDetailLevel,
                        border: OutlineInputBorder(),
                        contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                      ),
                      items: [
                        DropdownMenuItem<String>(
                          value: 'comprehensive',
                          child: Text(AppLocalizations.of(context).pplTxFullLedgerLineItems),
                        ),
                        DropdownMenuItem<String>(
                          value: 'summary',
                          child: Text(AppLocalizations.of(context).pplTxSummaryDocumentTotal),
                        ),
                      ],
                      onChanged: (value) {
                        if (value == null) return;
                        setState(() {
                          _detailLevel = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                ],
              ),
            ),
          ),
          
          // Data Table
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(8.0),
              child: DataTableWidget<Map<String, dynamic>>(
                key: ValueKey({
                  _selectedFiscalYearId,
                  _selectedCurrencyId,
                  _selectedPerson?.id,
                  _selectedDocumentType,
                  _detailLevel,
                  _fromDate?.toIso8601String(),
                  _toDate?.toIso8601String(),
                }.toString()),
                config: _buildTableConfig(t),
                fromJson: (json) => Map<String, dynamic>.from(json as Map),
                calendarController: widget.calendarController,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
