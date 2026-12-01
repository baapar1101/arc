import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/data_table/data_table_config.dart';
import '../../models/warehouse_document_model.dart';
import '../../l10n/app_localizations.dart';
import '../../core/calendar_controller.dart';
import '../../core/api_client.dart';
import '../../services/list_filter_preferences_service.dart';

class StockCountReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController? calendarController;
  
  const StockCountReportPage({
    super.key,
    required this.businessId,
    this.calendarController,
  });

  @override
  State<StockCountReportPage> createState() => _StockCountReportPageState();
}

class _StockCountReportPageState extends State<StockCountReportPage> {
  final GlobalKey _tableKey = GlobalKey();
  CalendarController? _calendarController;

  @override
  void initState() {
    super.initState();
    _calendarController = widget.calendarController ?? ApiClient.getCalendarController();
    if (_calendarController == null) {
      CalendarController.load().then((c) {
        if (mounted) {
          setState(() => _calendarController = c);
          c.addListener(_refreshTable);
        }
      });
    } else {
      _calendarController!.addListener(_refreshTable);
    }
  }

  @override
  void dispose() {
    _calendarController?.removeListener(_refreshTable);
    super.dispose();
  }

  void _refreshTable() {
    try {
      final current = _tableKey.currentState as dynamic;
      current?.refresh();
    } catch (_) {}
  }

  String _getStockCountCode(Map<String, dynamic> doc) {
    final extraInfo = doc['extra_info'] as Map<String, dynamic>?;
    return extraInfo?['stock_count_code'] as String? ?? '-';
  }

  String _getStockCountDate(Map<String, dynamic> doc) {
    final extraInfo = doc['extra_info'] as Map<String, dynamic>?;
    final dateStr = extraInfo?['stock_count_date'] as String?;
    if (dateStr != null) {
      try {
        final date = DateTime.parse(dateStr);
        return '${date.year}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';
      } catch (_) {
        return dateStr;
      }
    }
    return '-';
  }

  String _getNotes(Map<String, dynamic> doc) {
    final extraInfo = doc['extra_info'] as Map<String, dynamic>?;
    return extraInfo?['notes'] as String? ?? '-';
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    
    if (_calendarController == null) {
      return const Scaffold(
        body: Center(child: CircularProgressIndicator()),
      );
    }

    return Scaffold(
      body: DataTableWidget<WarehouseDocument>(
        key: _tableKey,
        calendarController: _calendarController,
        fromJson: (m) => WarehouseDocument.fromJson(m),
        config: DataTableConfig<WarehouseDocument>(
          endpoint: '/api/v1/warehouse-docs/business/${widget.businessId}/search',
          businessId: widget.businessId,
          persistTableFiltersPageId: ListFilterPageIds.stockCountReportTable,
          title: AppLocalizations.of(context).stkCntStockCountReport,
          showBackButton: true,
          onBack: () {
            if (!mounted) return;
            if (context.canPop()) {
              context.pop();
            }
          },
          showTableIcon: false,
          showSearch: true,
          showPagination: true,
          showRowNumbers: true,
          enableSorting: true,
          defaultSortBy: 'document_date',
          defaultSortDesc: true,
          searchFields: const ['code'],
          filterFields: const ['status', 'document_date'],
          dateRangeField: 'document_date',
          enableDateRangeFilter: true,
          showFiltersButton: true,
          enableRowSelection: false,
          additionalParams: {
            'doc_type': ['adjustment'],
          },
          columns: [
            ActionColumn('actions', AppLocalizations.of(context).reportTemplateRowActions, actions: [
              DataTableAction(
                icon: Icons.visibility,
                label: AppLocalizations.of(context).view,
                onTap: (item) {
                  if (item is WarehouseDocument && item.id != null) {
                    context.go('/business/${widget.businessId}/warehouse-docs/${item.id}');
                  }
                },
              ),
            ]),
            TextColumn(
              'code',
              AppLocalizations.of(context).warehouseDocumentCode,
              formatter: (item) => (item as WarehouseDocument).code,
              width: ColumnWidth.small,
            ),
            TextColumn(
              'stock_count_code',
              AppLocalizations.of(context).stCntStockCountCode,
              formatter: (item) {
                final doc = (item as WarehouseDocument).toJson();
                return _getStockCountCode(doc);
              },
              width: ColumnWidth.medium,
            ),
            TextColumn(
              'stock_count_date',
              AppLocalizations.of(context).stkCntStockCountDate,
              formatter: (item) {
                final doc = (item as WarehouseDocument).toJson();
                return _getStockCountDate(doc);
              },
              width: ColumnWidth.small,
            ),
            TextColumn(
              'document_date',
              AppLocalizations.of(context).warehouseDocumentDate,
              formatter: (item) {
                final doc = item as WarehouseDocument;
                if (doc.documentDate != null) {
                  final date = doc.documentDate!;
                  return '${date.year}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';
                }
                return '-';
              },
              width: ColumnWidth.small,
            ),
            TextColumn(
              'status',
              AppLocalizations.of(context).loanFacilitySummaryStatus,
              formatter: (item) {
                final status = (item as WarehouseDocument).status;
                switch (status) {
                  case 'draft':
                    return AppLocalizations.of(context).reportTemplateStatusDraft;
                  case 'posted':
                    return AppLocalizations.of(context).statusPosted;
                  case 'cancelled':
                    return AppLocalizations.of(context).statusCanceled;
                  default:
                    return status;
                }
              },
              width: ColumnWidth.small,
              filterType: ColumnFilterType.multiSelect,
              filterOptions: [
                FilterOption(value: 'draft', label: AppLocalizations.of(context).reportTemplateStatusDraft),
                FilterOption(value: 'posted', label: AppLocalizations.of(context).statusPosted),
                FilterOption(value: 'cancelled', label: AppLocalizations.of(context).statusCanceled),
              ],
            ),
            TextColumn(
              'total_quantity',
              AppLocalizations.of(context).stkCntTotalCount,
              formatter: (item) {
                final qty = (item as WarehouseDocument).totalQuantity;
                if (qty != null) {
                  return qty.toStringAsFixed(2);
                }
                return '-';
              },
              width: ColumnWidth.small,
            ),
            TextColumn(
              'notes',
              AppLocalizations.of(context).loanFacilityFieldNotes,
              formatter: (item) {
                final doc = (item as WarehouseDocument).toJson();
                final notes = _getNotes(doc);
                return notes.length > 50 ? '${notes.substring(0, 50)}...' : notes;
              },
              width: ColumnWidth.large,
            ),
          ],
        
        expandBodyHeightToFitRows: true,),
      ),
    );
  }
}

