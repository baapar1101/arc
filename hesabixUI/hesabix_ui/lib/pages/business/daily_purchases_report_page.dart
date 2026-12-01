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

class DailyPurchasesReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;

  const DailyPurchasesReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<DailyPurchasesReportPage> createState() =>
      _DailyPurchasesReportPageState();
}

class _DailyPurchasesReportPageState extends State<DailyPurchasesReportPage> {
  // Filters
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedFiscalYearId;
  int? _selectedCurrencyId;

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
      final items = await svc.listBusinessCurrencies(
        businessId: widget.businessId,
      );
      if (!mounted) return;
      setState(() {
        _currencies = items;
        // انتخاب ارز پیش‌فرض
        // قرارداد چندارزی: null = همه ارزها → معادل پایه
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

  Map<String, dynamic> _additionalParams() {
    return {
      if (_fromDate != null)
        'date_from': _fromDate!.toIso8601String().split('T').first,
      if (_toDate != null)
        'date_to': _toDate!.toIso8601String().split('T').first,
      if (_selectedFiscalYearId != null)
        'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedCurrencyId != null) 'currency_id': _selectedCurrencyId,
    };
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num
        ? value.toDouble()
        : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  String _formatDate(dynamic value) {
    if (value == null) return '';
    if (value is String) {
      try {
        final dt = DateTime.parse(value);
        return HesabixDateUtils.formatForDisplay(
          dt,
          widget.calendarController.isJalali,
        );
      } catch (_) {
        return value;
      }
    }
    return HesabixDateUtils.formatForDisplay(
      value is DateTime ? value : null,
      widget.calendarController.isJalali,
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint:
          '/api/v1/businesses/${widget.businessId}/reports/daily-purchases',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.dailyPurchasesReportTable,
      reportModuleKey: 'daily_purchases',
      reportSubtype: 'list',
      title: t.reportsDailyPurchasesTitle,
      showRowNumbers: true,
      enableRowSelection: false,
      showColumnSearch: false,
      showActiveFilters: true,
      showClearFiltersButton: false,
      showExportButtons: true,
      additionalParams: _additionalParams(),
      columns: [
        DateColumn(
          'date',
          AppLocalizations.of(context).dateLabel,
          width: ColumnWidth.medium,
          formatter: (row) => _formatDate(row['date']),
        ),
        NumberColumn(
          'invoice_count',
          AppLocalizations.of(context).monthSalesInvoiceCount,
          width: ColumnWidth.small,
          formatter: (row) => _formatNumber(row['invoice_count']),
        ),
        NumberColumn(
          'total_gross',
          AppLocalizations.of(context).installmentsSummaryTotal,
          width: ColumnWidth.medium,
          formatter: (row) => _formatNumber(row['total_gross']),
        ),
        NumberColumn(
          'total_discount',
          AppLocalizations.of(context).invoiceSummaryDiscount,
          width: ColumnWidth.medium,
          formatter: (row) => _formatNumber(row['total_discount']),
        ),
        NumberColumn(
          'total_tax',
          AppLocalizations.of(context).payrollTaxTotal,
          width: ColumnWidth.medium,
          formatter: (row) => _formatNumber(row['total_tax']),
        ),
        NumberColumn(
          'total_net',
          AppLocalizations.of(context).monthSalesNetTotal,
          width: ColumnWidth.medium,
          formatter: (row) => _formatNumber(row['total_net']),
        ),
      ],
      footerTotals: {
        'invoice_count': AppLocalizations.of(context).totalsQuantity,
        'total_gross': AppLocalizations.of(context).installmentsSummaryTotal,
        'total_discount': AppLocalizations.of(context).invoiceSummaryDiscount,
        'total_tax': AppLocalizations.of(context).payrollTaxTotal,
        'total_net': AppLocalizations.of(context).monthSalesNetTotal,
      },
      defaultPageSize: 50,
      defaultSortBy: 'date',
      defaultSortDesc: true,
      excelEndpoint:
          '/api/v1/businesses/${widget.businessId}/reports/daily-purchases/export/excel',
      pdfEndpoint:
          '/api/v1/businesses/${widget.businessId}/reports/daily-purchases/export/pdf',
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
        title: Text(t.reportsDailyPurchasesTitle),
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
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 16,
                        ),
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
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 16,
                        ),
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
                          final displayName = code.isNotEmpty
                              ? '$code - $title'
                              : title;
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
                ],
              ),
            ),

            // Data Table
            Expanded(
              child: Padding(
                padding: const EdgeInsets.all(8.0),
                child: DataTableWidget<Map<String, dynamic>>(
                  key: ValueKey(
                    {
                      _selectedFiscalYearId,
                      _selectedCurrencyId,
                      _fromDate?.toIso8601String(),
                      _toDate?.toIso8601String(),
                    }.toString(),
                  ),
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
