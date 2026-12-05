import 'package:hesabix_ui/theme/glass.dart';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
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
          title: appL10n().whPageWarehouseList,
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
              message: appL10n().addWarehouse,
              child: IconButton(
                onPressed: _showCreateDialog,
                icon: const Icon(Icons.add),
              ),
            ),
          ],
          columns: [
            ActionColumn('actions', appL10n().reportTemplateRowActions, actions: [
              DataTableAction(
                icon: Icons.account_tree_outlined,
                label: appL10n().whPageLocationLayout,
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
                label: appL10n().reportTemplateEdit,
                onTap: (item) {
                  if (item is Warehouse) _showEditDialog(item);
                },
              ),
              DataTableAction(
                icon: Icons.delete_outline,
                label: appL10n().reportTemplateDelete,
                onTap: (item) {
                  if (item is Warehouse) _delete(item);
                },
                isDestructive: true,
              ),
            ]),
            TextColumn('code', appL10n().code,
                formatter: (item) => (item as Warehouse).code,
                width: ColumnWidth.small),
            TextColumn('name', appL10n().firstName,
                formatter: (item) => (item as Warehouse).name,
                width: ColumnWidth.medium),
            TextColumn('description', appL10n().reportTemplateFieldDescription,
                formatter: (item) => (item as Warehouse).description ?? '',
                width: ColumnWidth.large,
                searchable: true),
            TextColumn('warehouse_keeper', appL10n().whFrmWarehouseKeeper,
                formatter: (item) => (item as Warehouse).warehouseKeeper ?? '-',
                width: ColumnWidth.medium,
                searchable: true),
            TextColumn('phone', appL10n().userPhone,
                formatter: (item) => (item as Warehouse).phone ?? '-',
                width: ColumnWidth.small,
                searchable: true),
            TextColumn('address', appL10n().address,
                formatter: (item) => (item as Warehouse).address ?? '-',
                width: ColumnWidth.large,
                searchable: true),
            TextColumn('postal_code', appL10n().postalCode,
                formatter: (item) => (item as Warehouse).postalCode ?? '-',
                width: ColumnWidth.small,
                searchable: true),
            TextColumn('is_default', appL10n().reportTemplateDefaultBadge,
                formatter: (item) => (item as Warehouse).isDefault ? appL10n().yes : appL10n().no,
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
    final ok = await showGlassDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(appL10n().whPageDeleteWarehouse),
        content: Text(appL10n().whPageDeleteP0('${w.name}')),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(appL10n().cancel)),
          FilledButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(appL10n().reportTemplateDelete)),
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




