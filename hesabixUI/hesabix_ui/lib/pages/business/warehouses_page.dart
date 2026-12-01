import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import '../../services/errors/api_error.dart';
import '../../services/warehouse_service.dart';
import '../../models/warehouse_model.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/data_table/data_table_config.dart';
import '../../widgets/warehouse/warehouse_form_dialog.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../services/list_filter_preferences_service.dart';

class WarehousesPage extends StatefulWidget {
  final int businessId;
  const WarehousesPage({super.key, required this.businessId});

  @override
  State<WarehousesPage> createState() => _WarehousesPageState();
}

class _WarehousesPageState extends State<WarehousesPage> {
  final WarehouseService _service = WarehouseService();
  final GlobalKey _tableKey = GlobalKey();

  void _refreshTable() {
    try {
      final current = _tableKey.currentState as dynamic;
      current?.refresh();
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: DataTableWidget<Warehouse>(
        key: _tableKey,
        fromJson: (m) => Warehouse.fromJson(m),
        config: DataTableConfig<Warehouse>(
          endpoint: '/api/v1/warehouses/business/${widget.businessId}/query',
          title: AppLocalizations.of(context).whPageWarehouseList,
          businessId: widget.businessId,
          persistTableFiltersPageId: ListFilterPageIds.warehousesTable,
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
          searchFields: const ['code', 'name', 'description', 'warehouse_keeper', 'phone', 'address', 'postal_code'],
          customHeaderActions: [
            Tooltip(
              message: AppLocalizations.of(context).addWarehouse,
              child: IconButton(
                onPressed: _showCreateDialog,
                icon: const Icon(Icons.add),
              ),
            ),
          ],
          columns: [
            ActionColumn('actions', AppLocalizations.of(context).reportTemplateRowActions, actions: [
              DataTableAction(
                icon: Icons.account_tree_outlined,
                label: AppLocalizations.of(context).whPageLocationLayout,
                onTap: (item) {
                  if (item is! Warehouse) return;
                  final id = item.id;
                  if (id == null) return;
                  if (!mounted) return;
                  context.push('/business/${widget.businessId}/warehouses/$id/locations');
                },
              ),
              DataTableAction(
                icon: Icons.edit_outlined,
                label: AppLocalizations.of(context).reportTemplateEdit,
                onTap: (item) {
                  if (item is Warehouse) _showEditDialog(item);
                },
              ),
              DataTableAction(
                icon: Icons.delete_outline,
                label: AppLocalizations.of(context).reportTemplateDelete,
                onTap: (item) {
                  if (item is Warehouse) _delete(item);
                },
                isDestructive: true,
              ),
            ]),
            TextColumn('code', AppLocalizations.of(context).code,
                formatter: (item) => (item as Warehouse).code,
                width: ColumnWidth.small),
            TextColumn('name', AppLocalizations.of(context).firstName,
                formatter: (item) => (item as Warehouse).name,
                width: ColumnWidth.medium),
            TextColumn('description', AppLocalizations.of(context).reportTemplateFieldDescription,
                formatter: (item) => (item as Warehouse).description ?? '',
                width: ColumnWidth.large,
                searchable: true),
            TextColumn('warehouse_keeper', AppLocalizations.of(context).whFrmWarehouseKeeper,
                formatter: (item) => (item as Warehouse).warehouseKeeper ?? '-',
                width: ColumnWidth.medium,
                searchable: true),
            TextColumn('phone', AppLocalizations.of(context).userPhone,
                formatter: (item) => (item as Warehouse).phone ?? '-',
                width: ColumnWidth.small,
                searchable: true),
            TextColumn('address', AppLocalizations.of(context).address,
                formatter: (item) => (item as Warehouse).address ?? '-',
                width: ColumnWidth.large,
                searchable: true),
            TextColumn('postal_code', AppLocalizations.of(context).postalCode,
                formatter: (item) => (item as Warehouse).postalCode ?? '-',
                width: ColumnWidth.small,
                searchable: true),
            TextColumn('is_default', AppLocalizations.of(context).reportTemplateDefaultBadge,
                formatter: (item) => (item as Warehouse).isDefault ? AppLocalizations.of(context).yes : AppLocalizations.of(context).no,
                sortable: false,
                searchable: false,
                width: ColumnWidth.small),
          ],
        
        expandBodyHeightToFitRows: true,),
      ),
    );
  }

  Future<void> _showCreateDialog() async {
    final result = await WarehouseFormDialog.show(
      context,
      businessId: widget.businessId,
      onSuccess: () {
        if (mounted) _refreshTable();
      },
    );
    if (result == true && mounted) {
      _refreshTable();
    }
  }

  Future<void> _showEditDialog(Warehouse w) async {
    final result = await WarehouseFormDialog.show(
      context,
      businessId: widget.businessId,
      warehouse: w,
      onSuccess: () {
        if (mounted) _refreshTable();
      },
    );
    if (result == true && mounted) {
      _refreshTable();
    }
  }

  Future<void> _delete(Warehouse w) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(AppLocalizations.of(context).whPageDeleteWarehouse),
        content: Text(AppLocalizations.of(context).whPageDeleteP0('${w.name}')),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(AppLocalizations.of(context).reportTemplateDelete)),
        ],
      ),
    );
    if (ok != true) return;
    try {
      final deleted = await _service.deleteWarehouse(businessId: widget.businessId, warehouseId: w.id!);
      if (!mounted) return;
      if (deleted) {
        _refreshTable();
      }
    } catch (e) {
      if (!mounted) return;
      var msg = ErrorExtractor.forContext(e, context);
      if (e is DioException) {
        final err = e.error;
        if (err is ApiErrorDetails && (err.message?.trim().isNotEmpty ?? false)) {
          msg = err.message!;
        }
      }
      SnackBarHelper.showError(context, message: msg);
    }
  }
}




