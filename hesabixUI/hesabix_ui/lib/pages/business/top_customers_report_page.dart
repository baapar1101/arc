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
import 'package:hesabix_ui/core/hesabix_back.dart';

class TopCustomersReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  
  const TopCustomersReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<TopCustomersReportPage> createState() => _TopCustomersReportPageState();
}

class _TopCustomersReportPageState extends State<TopCustomersReportPage> {
  // Filters
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedFiscalYearId;
  int? _selectedCurrencyId;
  int? _limit;
  
  // Data
  List<Map<String, dynamic>> _fiscalYears = [];
  List<Map<String, dynamic>> _currencies = [];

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
        // انتخاب ارز پیش‌فرض
        if (items.isNotEmpty) {
          final defaultCurrency = items.firstWhere(
            (c) => c['is_default'] == true,
            orElse: () => items.first,
          );
          _selectedCurrencyId = defaultCurrency['id'] as int?;
        }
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
      if (_limit != null && _limit! > 0) 'limit': _limit,
    };
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/businesses/${widget.businessId}/reports/top-customers',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.topCustomersReportTable,
      reportModuleKey: 'top_customers',
      reportSubtype: 'list',
      title: t.reportsTopCustomersTitle,
      showRowNumbers: true,
      enableRowSelection: false,
      showColumnSearch: false,
      showActiveFilters: true,
      showClearFiltersButton: false,
      showExportButtons: true,
      excelEndpoint: '/api/v1/businesses/${widget.businessId}/reports/top-customers/export/excel',
      pdfEndpoint: '/api/v1/businesses/${widget.businessId}/reports/top-customers/export/pdf',
      additionalParams: _additionalParams(),
      columns: [
        NumberColumn(
          'person_code',
          AppLocalizations.of(context).topCustCustomerCode,
          width: ColumnWidth.small,
          formatter: (row) {
            final code = row['person_code'];
            return code?.toString() ?? '-';
          },
        ),
        TextColumn(
          'person_name',
          AppLocalizations.of(context).workflowFieldCustomerName,
          width: ColumnWidth.large,
          formatter: (row) => row['person_name']?.toString() ?? '-',
        ),
        NumberColumn(
          'invoice_count',
          AppLocalizations.of(context).monthSalesInvoiceCount,
          width: ColumnWidth.small,
          formatter: (row) => _formatNumber(row['invoice_count']),
        ),
        NumberColumn(
          'total_sales',
          AppLocalizations.of(context).pnlPerTotalSales,
          width: ColumnWidth.large,
          formatter: (row) => _formatNumber(row['total_sales']),
        ),
        DateColumn(
          'last_sale_date',
          AppLocalizations.of(context).productCommercialInsightsLastSale,
          width: ColumnWidth.medium,
          formatter: (row) {
            final dateValue = row['last_sale_date'];
            if (dateValue == null) return '-';
            try {
              final dt = dateValue is DateTime ? dateValue : (dateValue is String ? DateTime.tryParse(dateValue) : null);
              if (dt != null) {
                return HesabixDateUtils.formatForDisplay(dt, widget.calendarController.isJalali);
              }
            } catch (_) {}
            return dateValue.toString();
          },
        ),
      ],
      footerTotals: {
        'invoice_count': AppLocalizations.of(context).totalsQuantity,
        'total_sales': AppLocalizations.of(context).pnlPerTotalSales,
      },
      defaultPageSize: 50,
      defaultSortBy: 'total_sales',
      defaultSortDesc: true,
      expandBodyHeightToFitRows: true,
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final theme = Theme.of(context);

    return Scaffold(
      backgroundColor: theme.colorScheme.surface,
      appBar: AppBar(
        title: Text(t.reportsTopCustomersTitle),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
      ),
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Filters
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: theme.colorScheme.surface,
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withOpacity(0.05),
                    blurRadius: 4,
                    offset: const Offset(0, 2),
                  ),
                ],
              ),
              child: Wrap(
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
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(8),
                        ),
                      ),
                      items: [
                        const DropdownMenuItem<int>(
                          value: null,
                          child: Text(AppLocalizations.of(context).monthSalesAllFiscalYears),
                        ),
                        ..._fiscalYears.map((fy) {
                          final id = fy['id'] as int?;
                          final title = (fy['title'] ?? '').toString();
                          return DropdownMenuItem<int>(
                            value: id,
                            child: Text(
                              title,
                              overflow: TextOverflow.ellipsis,
                              maxLines: 1,
                            ),
                          );
                        }),
                      ],
                      onChanged: (value) {
                        setState(() {
                          _selectedFiscalYearId = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Currency
                  SizedBox(
                    width: 200,
                    child: DropdownButtonFormField<int>(
                      value: _selectedCurrencyId,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).currency,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(8),
                        ),
                      ),
                      items: [
                        const DropdownMenuItem<int>(
                          value: null,
                          child: Text(AppLocalizations.of(context).pplTxAllCurrenciesBaseEquivalent),
                        ),
                        ..._currencies.map((curr) {
                          final id = curr['id'] as int?;
                          final code = (curr['code'] ?? '').toString();
                          final title = (curr['title'] ?? '').toString();
                          final displayName = code.isNotEmpty ? '$code - $title' : title;
                          return DropdownMenuItem<int>(
                            value: id,
                            child: Text(
                              displayName,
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
                  
                  // From Date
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
                  
                  // To Date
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
                  
                  // Limit (optional)
                  SizedBox(
                    width: 150,
                    child: TextFormField(
                      initialValue: _limit?.toString(),
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).topCustTopCount,
                        hintText: AppLocalizations.of(context).expiryReportAllStatuses,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(8),
                        ),
                      ),
                      keyboardType: TextInputType.number,
                      onChanged: (value) {
                        setState(() {
                          if (value.isEmpty) {
                            _limit = null;
                          } else {
                            final limit = int.tryParse(value);
                            _limit = limit != null && limit > 0 ? limit : null;
                          }
                        });
                        _refreshData();
                      },
                    ),
                  ),
                ],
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
                    _fromDate?.toIso8601String(),
                    _toDate?.toIso8601String(),
                    _limit,
                  }.toString()),
                  config: _buildTableConfig(t),
                  fromJson: (json) => Map<String, dynamic>.from(json as Map),
                  calendarController: widget.calendarController,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

