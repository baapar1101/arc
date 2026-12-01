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
import 'package:hesabix_ui/services/bank_account_service.dart';
import 'package:hesabix_ui/widgets/data_table/helpers/data_table_utils.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

class BankAccountsTurnoverReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  
  const BankAccountsTurnoverReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<BankAccountsTurnoverReportPage> createState() => _BankAccountsTurnoverReportPageState();
}

class _BankAccountsTurnoverReportPageState extends State<BankAccountsTurnoverReportPage> {
  // Filters
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedFiscalYearId;
  int? _selectedCurrencyId;
  List<int>? _selectedBankAccountIds;
  
  // Data
  List<Map<String, dynamic>> _fiscalYears = [];
  List<Map<String, dynamic>> _currencies = [];
  List<Map<String, dynamic>> _bankAccounts = [];

  @override
  void initState() {
    super.initState();
    _loadFiscalYears();
    _loadCurrencies();
    _loadBankAccounts();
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

  Future<void> _loadBankAccounts() async {
    try {
      final svc = BankAccountService();
      final response = await svc.list(
        businessId: widget.businessId,
        queryInfo: {'take': 1000, 'skip': 0},
      );
      if (!mounted) return;
      final items = (response['data']?['items'] ?? response['items'] ?? []) as List<dynamic>;
      setState(() {
        _bankAccounts = items.map((e) => Map<String, dynamic>.from(e as Map)).toList();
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

  Map<String, dynamic> _additionalParams() {
    return {
      if (_fromDate != null) 'date_from': _fromDate!.toIso8601String().split('T').first,
      if (_toDate != null) 'date_to': _toDate!.toIso8601String().split('T').first,
      if (_selectedFiscalYearId != null) 'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedCurrencyId != null) 'currency_id': _selectedCurrencyId,
      if (_selectedBankAccountIds != null && _selectedBankAccountIds!.isNotEmpty) 
        'bank_account_ids': _selectedBankAccountIds,
    };
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  String _formatDate(dynamic value) {
    if (value == null) return '';
    return HesabixDateUtils.formatForDisplay(
      value is DateTime ? value : (value is String ? DateTime.tryParse(value) : null),
      widget.calendarController.isJalali,
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/bank-accounts/businesses/${widget.businessId}/reports/bank-accounts-turnover',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.bankAccountsTurnoverReportTable,
      reportModuleKey: 'bank_accounts_turnover',
      reportSubtype: 'list',
      title: t.reportsBankAccountsTurnoverTitle,
      showRowNumbers: true,
      columns: [
        DateColumn(
          'document_date',
          AppLocalizations.of(context).dateLabel,
          formatter: (item) => _formatDate((item as Map<String, dynamic>)['document_date']),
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
          'bank_account_code',
          AppLocalizations.of(context).pnlPerAccountCode,
          formatter: (item) => (item as Map<String, dynamic>)['bank_account_code']?.toString() ?? '',
        ),
        TextColumn(
          'bank_account_name',
          AppLocalizations.of(context).pnlPerAccountName,
          formatter: (item) => (item as Map<String, dynamic>)['bank_account_name']?.toString() ?? '',
        ),
        NumberColumn(
          'deposit',
          AppLocalizations.of(context).smsBankDeposit,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['deposit']),
        ),
        NumberColumn(
          'withdrawal',
          AppLocalizations.of(context).smsBankWithdrawal,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['withdrawal']),
        ),
        NumberColumn(
          'balance',
          AppLocalizations.of(context).installmentsTableRemaining,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['balance']),
        ),
        TextColumn(
          'description',
          AppLocalizations.of(context).reportTemplateFieldDescription,
          formatter: (item) => (item as Map<String, dynamic>)['description']?.toString() ?? '',
        ),
      ],
      searchFields: const ['document_code', 'bank_account_code', 'bank_account_name', 'description'],
      defaultPageSize: 20,
      additionalParams: _additionalParams(),
      showExportButtons: true,
      excelEndpoint: '/api/v1/bank-accounts/businesses/${widget.businessId}/reports/bank-accounts-turnover/export/excel',
      pdfEndpoint: '/api/v1/bank-accounts/businesses/${widget.businessId}/reports/bank-accounts-turnover/export/pdf',
      getExportParams: () => _additionalParams(),
      footerTotals: {
        'deposit': AppLocalizations.of(context).cashPtTotalDeposit,
        'withdrawal': AppLocalizations.of(context).cashPtTotalWithdrawal,
        'balance': AppLocalizations.of(context).workflowFieldCurrentQuantity,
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
        title: Text(t.reportsBankAccountsTurnoverTitle),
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
            margin: const EdgeInsets.all(8),
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Wrap(
                spacing: 12,
                runSpacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  SizedBox(
                    width: 280,
                    child: DropdownButtonFormField<int>(
                      value: _selectedFiscalYearId,
                      decoration: InputDecoration(
                        labelText: t.fiscalYear,
                        border: const OutlineInputBorder(),
                        isDense: true,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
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
                      onChanged: (val) {
                        setState(() {
                          _selectedFiscalYearId = val;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: DropdownButtonFormField<int?>(
                      value: _selectedCurrencyId,
                      decoration: InputDecoration(
                        labelText: t.currency,
                        border: const OutlineInputBorder(),
                        isDense: true,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                      ),
                      items: [
                        const DropdownMenuItem<int?>(
                          value: null,
                          child: Text(AppLocalizations.of(context).pplTxAllCurrenciesBaseEquivalent),
                        ),
                        ..._currencies.map<DropdownMenuItem<int?>>((c) {
                        final id = c['id'] as int?;
                        final code = (c['code'] ?? '').toString();
                        final title = (c['title'] ?? code).toString();
                        return DropdownMenuItem<int?>(
                          value: id,
                          child: Text(
                            '$code - $title',
                            overflow: TextOverflow.ellipsis,
                            maxLines: 1,
                          ),
                        );
                      }),
                      ],
                      menuMaxHeight: 300,
                      onChanged: (val) {
                        setState(() {
                          _selectedCurrencyId = val;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  SizedBox(
                    width: 280,
                    child: DropdownButtonFormField<List<int>>(
                      value: _selectedBankAccountIds?.isEmpty == false ? _selectedBankAccountIds : null,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).bankAccounts,
                        border: const OutlineInputBorder(),
                        isDense: true,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                      ),
                      hint: Text(AppLocalizations.of(context).bankTurnAllAccounts),
                      items: [
                        const DropdownMenuItem<List<int>>(
                          value: null,
                          child: Text(AppLocalizations.of(context).bankTurnAllAccounts),
                        ),
                        ..._bankAccounts.map<DropdownMenuItem<List<int>>>((ba) {
                          final id = ba['id'] as int?;
                          final code = (ba['code'] ?? '').toString();
                          final name = (ba['name'] ?? '').toString();
                          final displayName = code.isNotEmpty ? '$code - $name' : name;
                          return DropdownMenuItem<List<int>>(
                            value: [id!],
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
                          _selectedBankAccountIds = val;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  SizedBox(
                    width: 200,
                    child: DateInputField(
                      labelText: t.dateFrom,
                      value: _fromDate,
                      onChanged: (d) {
                        setState(() => _fromDate = d);
                        _refreshData();
                      },
                      calendarController: widget.calendarController,
                    ),
                  ),
                  SizedBox(
                    width: 200,
                    child: DateInputField(
                      labelText: t.dateTo,
                      value: _toDate,
                      onChanged: (d) {
                        setState(() => _toDate = d);
                        _refreshData();
                      },
                      calendarController: widget.calendarController,
                    ),
                  ),
                  ElevatedButton.icon(
                    onPressed: () {
                      setState(() {
                        _fromDate = null;
                        _toDate = null;
                        _selectedBankAccountIds = null;
                      });
                      _refreshData();
                    },
                    icon: const Icon(Icons.clear),
                    label: Text(t.clear),
                  ),
                ],
              ),
            ),
          ),
          // Table
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(8.0),
              child: DataTableWidget<Map<String, dynamic>>(
                key: ValueKey({
                  _selectedFiscalYearId,
                  _selectedCurrencyId,
                  _selectedBankAccountIds?.toString(),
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

