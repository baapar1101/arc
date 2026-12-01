import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/widgets/invoice/warehouse_combobox_widget.dart';
import 'package:hesabix_ui/widgets/data_table/helpers/data_table_utils.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

class InterWarehouseTransfersReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  
  const InterWarehouseTransfersReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<InterWarehouseTransfersReportPage> createState() => _InterWarehouseTransfersReportPageState();
}

class _InterWarehouseTransfersReportPageState extends State<InterWarehouseTransfersReportPage> {
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedWarehouseFromId;
  int? _selectedWarehouseToId;
  
  @override
  void initState() {
    super.initState();
    _fromDate = DateTime.now().subtract(const Duration(days: 30));
    _toDate = DateTime.now();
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
      if (_selectedWarehouseFromId != null) 'warehouse_from_ids': [_selectedWarehouseFromId],
      if (_selectedWarehouseToId != null) 'warehouse_to_ids': [_selectedWarehouseToId],
    };
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/warehouse-reports/businesses/${widget.businessId}/inter-warehouse-transfers',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.interWarehouseTransfersReportTable,
      reportModuleKey: 'inter_warehouse_transfers',
      reportSubtype: 'list',
      title: AppLocalizations.of(context).reportsInterWarehouseTransfersTitle,
      showRowNumbers: true,
      enableRowSelection: false,
      showColumnSearch: false,
      showActiveFilters: true,
      showClearFiltersButton: false,
      showExportButtons: true,
      excelEndpoint: '/api/v1/warehouse-reports/businesses/${widget.businessId}/inter-warehouse-transfers/export/excel',
      additionalParams: _additionalParams(),
      columns: [
        TextColumn(
          'code',
          AppLocalizations.of(context).warehouseDocumentCode,
          width: ColumnWidth.medium,
          formatter: (row) => (row as Map<String, dynamic>)['code']?.toString() ?? '',
        ),
        TextColumn(
          'document_date',
          AppLocalizations.of(context).dateLabel,
          width: ColumnWidth.medium,
          formatter: (row) {
            final date = (row as Map<String, dynamic>)['document_date'];
            if (date == null) return '-';
            return date.toString().split('T').first;
          },
        ),
        TextColumn(
          'warehouse_from_name',
          AppLocalizations.of(context).xferRptSourceWarehouse,
          width: ColumnWidth.medium,
          formatter: (row) => (row as Map<String, dynamic>)['warehouse_from_name']?.toString() ?? '-',
        ),
        TextColumn(
          'warehouse_to_name',
          AppLocalizations.of(context).distributionDestWarehouse,
          width: ColumnWidth.medium,
          formatter: (row) => (row as Map<String, dynamic>)['warehouse_to_name']?.toString() ?? '-',
        ),
        NumberColumn(
          'items_count',
          AppLocalizations.of(context).qsPageItemCount,
          formatter: (row) => _formatNumber((row as Map<String, dynamic>)['items_count']),
        ),
        NumberColumn(
          'total_quantity',
          AppLocalizations.of(context).whSumTotalQuantity,
          formatter: (row) => _formatNumber((row as Map<String, dynamic>)['total_quantity']),
        ),
      ],
      defaultPageSize: 50,
      defaultSortBy: 'document_date',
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
        title: Text(AppLocalizations.of(context).reportsInterWarehouseTransfersTitle),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
      ),
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Filters
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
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
                spacing: 12,
                runSpacing: 12,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  SizedBox(
                    width: 160,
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
                    width: 160,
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
                  SizedBox(
                    width: 180,
                    child: WarehouseComboboxWidget(
                      businessId: widget.businessId,
                      selectedWarehouseId: _selectedWarehouseFromId,
                      onChanged: (id) {
                        setState(() {
                          _selectedWarehouseFromId = id;
                        });
                        _refreshData();
                      },
                      label: AppLocalizations.of(context).xferRptSourceWarehouse,
                      hintText: AppLocalizations.of(context).invStockAllWarehouses,
                    ),
                  ),
                  SizedBox(
                    width: 180,
                    child: WarehouseComboboxWidget(
                      businessId: widget.businessId,
                      selectedWarehouseId: _selectedWarehouseToId,
                      onChanged: (id) {
                        setState(() {
                          _selectedWarehouseToId = id;
                        });
                        _refreshData();
                      },
                      label: AppLocalizations.of(context).distributionDestWarehouse,
                      hintText: AppLocalizations.of(context).invStockAllWarehouses,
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
                    _fromDate?.toIso8601String(),
                    _toDate?.toIso8601String(),
                    _selectedWarehouseFromId,
                    _selectedWarehouseToId,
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

