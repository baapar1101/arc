import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';

import '../../core/auth_store.dart';
import '../../models/product_bundle.dart';
import '../../services/product_bundle_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/data_table/data_table_config.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/permission/permission_widgets.dart';
import '../../widgets/product/product_bundle_form_dialog.dart';

class ProductBundlesPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const ProductBundlesPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<ProductBundlesPage> createState() => _ProductBundlesPageState();
}

class _ProductBundlesPageState extends State<ProductBundlesPage> {
  final ProductBundleService _service = ProductBundleService();
  final GlobalKey _tableKey = GlobalKey();

  @override
  Widget build(BuildContext context) {
    if (!widget.authStore.hasBusinessPermission('products', 'view')) {
      return const AccessDeniedPage();
    }
    return Scaffold(
      body: SingleChildScrollView(
        child: DataTableWidget<ProductBundle>(
          key: _tableKey,
          config: _config(),
          fromJson: ProductBundle.fromJson,
        ),
      ),
    );
  }

  DataTableConfig<ProductBundle> _config() {
    return DataTableConfig<ProductBundle>(
      endpoint: '/api/v1/product-bundles/business/${widget.businessId}/search',
      businessId: widget.businessId,
      title: AppLocalizations.of(context).productBundlesMenu,
      showBackButton: true,
      onBack: () {
        if (context.canPop()) context.pop();
      },
      showTableIcon: false,
      columns: [
        TextColumn(
          'name',
          AppLocalizations.of(context).bunPageBundleName,
          width: ColumnWidth.large,
          formatter: (item) => item.name,
        ),
        TextColumn(
          'description',
          AppLocalizations.of(context).reportTemplateFieldDescription,
          width: ColumnWidth.extraLarge,
          formatter: (item) => item.description?.trim().isNotEmpty == true
              ? item.description
              : '—',
        ),
        NumberColumn(
          'items_count',
          AppLocalizations.of(context).qsPageItemCount,
          formatter: (item) => item.itemsCount.toString(),
        ),
        TextColumn(
          'is_active',
          AppLocalizations.of(context).loanFacilitySummaryStatus,
          sortable: true,
          searchable: false,
          formatter: (item) => item.isActive ? AppLocalizations.of(context).isActive : AppLocalizations.of(context).authChannelUnavailable,
        ),
        DateColumn(
          'updated_at',
          AppLocalizations.of(context).bunPageLastChange,
          formatter: (item) => item.updatedAtDisplay ?? '—',
        ),
        ActionColumn(
          'actions',
          AppLocalizations.of(context).reportTemplateRowActions,
          actions: [
            DataTableAction(
              icon: Icons.edit_outlined,
              label: AppLocalizations.of(context).reportTemplateEdit,
              enabled: (_) =>
                  widget.authStore.hasBusinessPermission('products', 'edit'),
              onTap: (item) => _edit(item as ProductBundle),
            ),
            DataTableAction(
              icon: Icons.delete_outline,
              label: AppLocalizations.of(context).reportTemplateDelete,
              isDestructive: true,
              enabled: (_) =>
                  widget.authStore.hasBusinessPermission('products', 'delete'),
              onTap: (item) => _delete(item as ProductBundle),
            ),
          ],
        ),
      ],
      searchFields: const ['name', 'description'],
      filterFields: const ['is_active'],
      defaultPageSize: 20,
      expandBodyHeightToFitRows: true,
      customHeaderActions: [
        PermissionButton(
          section: 'products',
          action: 'add',
          authStore: widget.authStore,
          child: Tooltip(
            message: AppLocalizations.of(context).bunPageNewBundle,
            child: IconButton(onPressed: _create, icon: const Icon(Icons.add)),
          ),
        ),
      ],
    );
  }

  Future<void> _create() async {
    final changed = await showProductBundleFormDialog(
      context: context,
      businessId: widget.businessId,
      authStore: widget.authStore,
    );
    if (changed == true) {
      _refresh();
      if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).bunPageBundleCreated);
    }
  }

  Future<void> _edit(ProductBundle row) async {
    try {
      final bundle = await _service.getOne(
        businessId: widget.businessId,
        bundleId: row.id,
      );
      if (!mounted) return;
      final changed = await showProductBundleFormDialog(
        context: context,
        businessId: widget.businessId,
        authStore: widget.authStore,
        bundle: bundle,
      );
      if (changed == true) {
        _refresh();
        if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).bunPageBundleUpdated);
      }
    } catch (error) {
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: ErrorExtractor.forContext(error, context),
          isError: true,
        );
      }
    }
  }

  Future<void> _delete(ProductBundle row) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(AppLocalizations.of(context).bunPageDeleteBundle),
        content: Text(
          AppLocalizations.of(context).bunPageDeleteBundleP0PreviousInvoicesAre('${row.name}'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await _service.delete(businessId: widget.businessId, bundleId: row.id);
      _refresh();
      if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).bunPageBundleDeleted);
    } catch (error) {
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: ErrorExtractor.forContext(error, context),
          isError: true,
        );
      }
    }
  }

  void _refresh() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final state = _tableKey.currentState;
      if (mounted && state != null) {
        // ignore: avoid_dynamic_calls
        (state as dynamic).refresh();
      }
    });
  }
}
