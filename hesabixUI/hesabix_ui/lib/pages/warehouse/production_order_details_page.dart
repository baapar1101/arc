import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

import '../../core/api_client.dart';
import '../../core/auth_store.dart';
import '../../core/business_nav.dart';
import '../../core/calendar_controller.dart';
import '../../core/date_utils.dart' show HesabixDateUtils;
import '../../core/hesabix_back.dart' show hesabixBackAppBarLeading;
import '../../models/production_order_models.dart';
import '../../services/production_order_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/number_formatters.dart' show formatWithThousands;
import '../../utils/snackbar_helper.dart';
import '../../widgets/date_input_field.dart';
import '../../widgets/invoice/invoice_line_lot_picker_dialog.dart';
import '../../widgets/invoice/unique_product_instance_selector_dialog.dart';
import '../../l10n/app_localizations.dart';
import 'production_order_form_dialog.dart';

class ProductionOrderDetailsPage extends StatefulWidget {
  final int businessId;
  final int orderId;

  const ProductionOrderDetailsPage({
    super.key,
    required this.businessId,
    required this.orderId,
  });

  @override
  State<ProductionOrderDetailsPage> createState() =>
      _ProductionOrderDetailsPageState();
}

class _ProductionOrderDetailsPageState
    extends State<ProductionOrderDetailsPage> {
  final _svc = ProductionOrderService();
  CalendarController? get _calendar => ApiClient.getCalendarController();
  AuthStore? get _auth => ApiClient.getAuthStore();
  bool get _canWrite =>
      _auth?.hasBusinessPermission('inventory', 'write') ?? false;

  ProductionOrder? _order;
  Map<String, dynamic>? _costing;
  bool _loading = true;
  bool _acting = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final order = await _svc.getById(
        businessId: widget.businessId,
        orderId: widget.orderId,
      );
      Map<String, dynamic>? costing;
      try {
        costing = await _svc.getCosting(
          businessId: widget.businessId,
          orderId: widget.orderId,
        );
      } catch (_) {
        // Preserve access to the order when costing is unavailable to this user.
      }
      if (!mounted) return;
      setState(() {
        _order = order;
        _costing = costing;
      });
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _refreshCosting() async {
    setState(() => _acting = true);
    try {
      final data = await _svc.refreshCosting(
        businessId: widget.businessId,
        orderId: widget.orderId,
      );
      if (!mounted) return;
      setState(() => _costing = data);
      SnackBarHelper.showSuccess(
        context,
        message: AppLocalizations.of(context).prodOrdActualOrderCostUpdated,
      );
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    } finally {
      if (mounted) setState(() => _acting = false);
    }
  }

  Future<void> _editLots(ProductionOrder order) async {
    final calendar = _calendar ?? await CalendarController.load();
    if (!mounted) return;

    String? iso(DateTime? value) =>
        value?.toIso8601String().split('T').first;

    final materialControllers = <int, TextEditingController>{
      for (final row in order.materials.where((row) => row.id != null))
        row.id!: TextEditingController(text: row.lotCode ?? ''),
    };
    final materialMfg = <int, DateTime?>{
      for (final row in order.materials.where((row) => row.id != null))
        row.id!: HesabixDateUtils.parseApiDate(row.manufacturingDate),
    };
    final materialExp = <int, DateTime?>{
      for (final row in order.materials.where((row) => row.id != null))
        row.id!: HesabixDateUtils.parseApiDate(row.expiryDate),
    };
    final outputControllers = <int, TextEditingController>{
      for (final row in order.outputs.where((row) => row.id != null))
        row.id!: TextEditingController(text: row.lotCode ?? ''),
    };
    final outputMfg = <int, DateTime?>{
      for (final row in order.outputs.where((row) => row.id != null))
        row.id!: HesabixDateUtils.parseApiDate(row.manufacturingDate),
    };
    final outputExp = <int, DateTime?>{
      for (final row in order.outputs.where((row) => row.id != null))
        row.id!: HesabixDateUtils.parseApiDate(row.expiryDate),
    };
    final materialInstanceIds = <int, List<int>>{
      for (final row in order.materials.where((row) => row.id != null))
        row.id!: List<int>.from(row.selectedInstanceIds),
    };
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) {
          Future<void> pickMaterialLot(ProductionOrderMaterial row) async {
            final remaining = row.plannedQuantity - row.issuedQuantity;
            final qty = remaining > 0 ? remaining : row.plannedQuantity;
            if (row.inventoryMode == 'unique') {
              final picked = await showDialog<Map<String, dynamic>>(
                context: ctx,
                builder: (lotCtx) => UniqueProductInstanceSelectorDialog(
                  businessId: widget.businessId,
                  productId: row.productId,
                  productName: row.productName ?? '${row.productId}',
                  warehouseId: row.warehouseId == 0 ? null : row.warehouseId,
                  selectedInstanceIds: materialInstanceIds[row.id],
                  requiredQuantity: qty <= 0 ? 1 : qty.round(),
                  calendarController: calendar,
                ),
              );
              if (picked == null) return;
              final ids = ((picked['ids'] as List?) ?? const [])
                  .map((e) => int.tryParse(e.toString()))
                  .whereType<int>()
                  .toList();
              setLocal(() => materialInstanceIds[row.id!] = ids);
              return;
            }
            final picked = await showDialog<List<Map<String, dynamic>>>(
              context: ctx,
              builder: (lotCtx) => InvoiceLineLotPickerDialog(
                businessId: widget.businessId,
                productId: row.productId,
                productName: row.productName ?? '${row.productId}',
                lineQuantity: qty <= 0 ? 1 : qty,
                warehouseId: row.warehouseId == 0 ? null : row.warehouseId,
                inbound: false,
                includeUnsellable: false,
                calendarController: calendar,
                initialAllocations: [
                  if ((materialControllers[row.id]?.text.trim().isNotEmpty ??
                          false) ||
                      materialMfg[row.id] != null)
                    {
                      'lot_code': materialControllers[row.id]?.text,
                      'manufacturing_date': iso(materialMfg[row.id]),
                      'expiry_date': iso(materialExp[row.id]),
                      'quantity': qty <= 0 ? 1 : qty,
                    },
                ],
              ),
            );
            if (picked == null || picked.isEmpty) return;
            final first = picked.first;
            setLocal(() {
              materialControllers[row.id!]?.text =
                  first['lot_code']?.toString() ?? '';
              materialMfg[row.id!] = HesabixDateUtils.parseApiDate(
                first['manufacturing_date']?.toString(),
              );
              materialExp[row.id!] = HesabixDateUtils.parseApiDate(
                first['expiry_date']?.toString(),
              );
            });
          }

          final t = AppLocalizations.of(ctx);
          return AlertDialog(
            title: Text(t.productionLotsTitle),
            content: SizedBox(
              width: 640,
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      t.productionLotsFefoHelp,
                      style: const TextStyle(fontWeight: FontWeight.bold),
                    ),
                    for (final row in order.materials.where(
                      (row) => row.id != null,
                    ))
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 5),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (row.inventoryMode != 'unique') ...[
                              TextField(
                                controller: materialControllers[row.id],
                                maxLength: 64,
                                decoration: InputDecoration(
                                  labelText:
                                      '${row.productName ?? row.productId} · ${t.lotPickerCode}',
                                  counterText: '',
                                ),
                              ),
                              DateInputField(
                                calendarController: calendar,
                                value: materialMfg[row.id],
                                labelText: t.expiryColManufacturing,
                                onChanged: (v) =>
                                    setLocal(() => materialMfg[row.id!] = v),
                              ),
                              DateInputField(
                                calendarController: calendar,
                                value: materialExp[row.id],
                                labelText: t.expiryDate,
                                onChanged: (v) =>
                                    setLocal(() => materialExp[row.id!] = v),
                              ),
                            ] else
                              Text(
                                '${row.productName ?? row.productId} · ${t.uniqueUnitsSelected((materialInstanceIds[row.id] ?? const []).length)}',
                              ),
                            TextButton.icon(
                              onPressed: () => pickMaterialLot(row),
                              icon: Icon(
                                row.inventoryMode == 'unique'
                                    ? Icons.qr_code_2
                                    : Icons.inventory_2_outlined,
                              ),
                              label: Text(
                                row.inventoryMode == 'unique'
                                    ? t.productionPickUniqueUnits
                                    : t.productionPickFefo,
                              ),
                            ),
                          ],
                        ),
                      ),
                    const SizedBox(height: 12),
                    Text(
                      t.productionOutputsTitle,
                      style: const TextStyle(fontWeight: FontWeight.bold),
                    ),
                    for (final row in order.outputs.where(
                      (row) => row.id != null,
                    ))
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 5),
                        child: Column(
                          children: [
                            TextField(
                              controller: outputControllers[row.id],
                              maxLength: 64,
                              decoration: InputDecoration(
                                labelText:
                                    '${row.productName ?? row.productId} · ${t.lotPickerCode}',
                                counterText: '',
                              ),
                            ),
                            DateInputField(
                              calendarController: calendar,
                              value: outputMfg[row.id],
                              labelText: t.expiryColManufacturing,
                              onChanged: (v) =>
                                  setLocal(() => outputMfg[row.id!] = v),
                            ),
                            DateInputField(
                              calendarController: calendar,
                              value: outputExp[row.id],
                              labelText: t.expiryDate,
                              onChanged: (v) =>
                                  setLocal(() => outputExp[row.id!] = v),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: Text(t.cancel),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: Text(t.save),
              ),
            ],
          );
        },
      ),
    );
    if (result == true && mounted) {
      setState(() => _acting = true);
      try {
        final updated = await _svc.updateLots(
          businessId: widget.businessId,
          orderId: order.id,
          version: order.version,
          materials: materialControllers.entries
              .map(
                (entry) => <String, dynamic>{
                  'id': entry.key,
                  'lot_code': entry.value.text.trim(),
                  'manufacturing_date': iso(materialMfg[entry.key]),
                  'expiry_date': iso(materialExp[entry.key]),
                  if (materialInstanceIds[entry.key] != null)
                    'selected_instance_ids': materialInstanceIds[entry.key],
                },
              )
              .toList(),
          outputs: outputControllers.entries
              .map(
                (entry) => <String, dynamic>{
                  'id': entry.key,
                  'lot_code': entry.value.text.trim(),
                  'manufacturing_date': iso(outputMfg[entry.key]),
                  'expiry_date': iso(outputExp[entry.key]),
                },
              )
              .toList(),
        );
        if (mounted) {
          setState(() => _order = updated);
          SnackBarHelper.showSuccess(
            context,
            message: AppLocalizations.of(context).productionLotsSaved,
          );
        }
      } catch (e) {
        if (mounted) {
          SnackBarHelper.showError(
            context,
            message: ErrorExtractor.forContext(e, context),
          );
        }
      } finally {
        if (mounted) setState(() => _acting = false);
      }
    }
    for (final controller in materialControllers.values) {
      controller.dispose();
    }
    for (final controller in outputControllers.values) {
      controller.dispose();
    }
  }

  Color? _statusColor(String status) {
    switch (status) {
      case 'draft':
        return Colors.blueGrey;
      case 'released':
        return Colors.indigo;
      case 'in_progress':
        return SemanticColorResolver.warning(context);
      case 'completed':
        return SemanticColorResolver.positive(context);
      case 'cancelled':
        return SemanticColorResolver.negative(context);
      default:
        return null;
    }
  }

  Future<void> _runAction(
    Future<ProductionOrder> Function() op,
    String success,
  ) async {
    setState(() => _acting = true);
    try {
      final updated = await op();
      if (!mounted) return;
      setState(() => _order = updated);
      SnackBarHelper.showSuccess(context, message: success);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    } finally {
      if (mounted) setState(() => _acting = false);
    }
  }

  Future<void> _confirmCancel() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).repairShopCancelOrder),
        content: Text(
          AppLocalizations.of(context).prodOrdCancelThisOrderMaterialReservationWill
          AppLocalizations.of(context).prodOrdIfMaterialsWereIssuedVoidThe,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: SemanticColorResolver.negative(context),
            ),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(AppLocalizations.of(context).repairShopCancelOrder),
          ),
        ],
      ),
    );
    if (ok != true || _order == null) return;
    await _runAction(
      () => _svc.cancel(
        businessId: widget.businessId,
        orderId: _order!.id,
        version: _order!.version,
      ),
      AppLocalizations.of(context).repairShopOrderCancelled,
    );
  }

  Future<void> _completeOrder(ProductionOrder order) async {
    final shortfalls = order.outputs
        .where((o) => o.producedQuantity < o.plannedQuantity)
        .toList();
    String? reason;
    if (shortfalls.isNotEmpty) {
      final controller = TextEditingController();
      reason = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(AppLocalizations.of(context).prodOrdCloseOrderWithProductionShortfall),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                AppLocalizations.of(context).prodOrdThisOrderProducedLessThanPlanned,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: controller,
                maxLength: 2000,
                maxLines: 3,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).prodOrdOrderCloseReason,
                  border: OutlineInputBorder(),
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: Text(AppLocalizations.of(context).cancel),
            ),
            FilledButton(
              onPressed: () {
                if (controller.text.trim().isEmpty) return;
                Navigator.pop(ctx, controller.text.trim());
              },
              child: Text(AppLocalizations.of(context).prodOrdContinueAndClose),
            ),
          ],
        ),
      );
      controller.dispose();
      if (reason == null || reason.trim().isEmpty) return;
    }
    await _runAction(
      () => _svc.complete(
        businessId: widget.businessId,
        orderId: order.id,
        version: order.version,
        closeReason: reason,
      ),
      shortfalls.isEmpty ? AppLocalizations.of(context).prodOrdOrderCompleted : AppLocalizations.of(context).prodOrdOrderClosedWithTheRecordedReason,
    );
  }

  Future<void> _edit() async {
    final order = _order;
    if (order == null || !order.isDraft) return;
    final result = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => ProductionOrderFormDialog(
        businessId: widget.businessId,
        order: order,
      ),
    );
    if (result == true) _load();
  }

  Widget _infoTile(String label, String value) {
    return ListTile(
      dense: true,
      title: Text(label, style: Theme.of(context).textTheme.bodySmall),
      subtitle: Text(value, style: Theme.of(context).textTheme.titleSmall),
    );
  }

  String _costText(dynamic value) =>
      formatWithThousands(double.tryParse(value?.toString() ?? '0') ?? 0);

  @override
  Widget build(BuildContext context) {
    final order = _order;
    final isJalali = _calendar?.isJalali ?? true;
    return Scaffold(
      appBar: AppBar(
        title: Text(order == null ? AppLocalizations.of(context).invLeftProductionOrder : AppLocalizations.of(context).prodOrdOrderP0('${order.code}')),
        leading: hesabixBackAppBarLeading(
          context,
          businessId: widget.businessId,
        ),
        actions: [
          IconButton(
            onPressed: _loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
          if (_canWrite && order?.isDraft == true)
            IconButton(
              onPressed: _acting ? null : _edit,
              icon: const Icon(Icons.edit),
            ),
        ],
      ),
      body: _loading && order == null
          ? const Center(child: CircularProgressIndicator())
          : order == null
          ? Center(child: Text(AppLocalizations.of(context).repairShopOrderNotFound))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Chip(
                              label: Text(
                                productionOrderStatusLabel(order.status, AppLocalizations.of(context)),
                              ),
                              backgroundColor: _statusColor(
                                order.status,
                              )?.withValues(alpha: 0.12),
                              labelStyle: TextStyle(
                                color: _statusColor(order.status),
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            Text(AppLocalizations.of(context).prodOrdPriorityP0('${order.priority}')),
                            Text(AppLocalizations.of(context).prodOrdVersionP0('${order.version}')),
                          ],
                        ),
                        const Divider(),
                        Wrap(
                          children: [
                            SizedBox(
                              width: 260,
                              child: _infoTile(
                                AppLocalizations.of(context).product,
                                '${order.productName ?? '-'} (${order.productCode ?? order.productId})',
                              ),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(AppLocalizations.of(context).prodOrdFormula, 'BOM #${order.bomId}'),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(
                                AppLocalizations.of(context).prodOrdPlannedQuantity,
                                formatWithThousands(order.plannedQuantity),
                              ),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(
                                AppLocalizations.of(context).prodOrdProducedQuantity,
                                formatWithThousands(order.producedQuantity),
                              ),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(
                                AppLocalizations.of(context).prodOrdMaterialsWarehouse,
                                '#${order.warehouseId}',
                              ),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(
                                AppLocalizations.of(context).prodOrdFinishedGoodsWarehouse,
                                '#${order.outputWarehouseId}',
                              ),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(
                                AppLocalizations.of(context).advancedProductionColStart,
                                HesabixDateUtils.formatApiDateForDisplay(
                                  order.plannedStartDate,
                                  isJalali,
                                  fallback: '-',
                                ),
                              ),
                            ),
                            SizedBox(
                              width: 200,
                              child: _infoTile(
                                AppLocalizations.of(context).prodOrdDueDate,
                                HesabixDateUtils.formatApiDateForDisplay(
                                  order.dueDate,
                                  isJalali,
                                  fallback: '-',
                                ),
                              ),
                            ),
                          ],
                        ),
                        if ((order.notes ?? '').isNotEmpty) ...[
                          const Divider(),
                          Text(order.notes!),
                        ],
                        if (order.closedShort &&
                            (order.closeReason ?? '').isNotEmpty) ...[
                          const Divider(),
                          Text(AppLocalizations.of(context).prodOrdClosedWithShortfallP0('${order.closeReason}')),
                        ],
                      ],
                    ),
                  ),
                ),
                if (_canWrite) ...[
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      if (order.isDraft)
                        FilledButton.icon(
                          onPressed: _acting
                              ? null
                              : () => _runAction(
                                  () => _svc.release(
                                    businessId: widget.businessId,
                                    orderId: order.id,
                                    version: order.version,
                                  ),
                                  AppLocalizations.of(context).prodOrdMaterialsReservedAndTheOrderWas,
                                ),
                          icon: const Icon(Icons.lock_open),
                          label: Text(AppLocalizations.of(context).prodOrdReleaseAndReserveMaterials),
                        ),
                      if (order.isReleased)
                        FilledButton.icon(
                          onPressed: _acting
                              ? null
                              : () => _runAction(
                                  () => _svc.start(
                                    businessId: widget.businessId,
                                    orderId: order.id,
                                    version: order.version,
                                  ),
                                  AppLocalizations.of(context).prodOrdOrderStarted,
                                ),
                          icon: const Icon(Icons.play_arrow),
                          label: Text(AppLocalizations.of(context).prodOrdStartRun),
                        ),
                      if (order.isInProgress)
                        FilledButton.icon(
                          onPressed: _acting
                              ? null
                              : () => _completeOrder(order),
                          icon: const Icon(Icons.check_circle),
                          label: Text(AppLocalizations.of(context).prodOrdComplete),
                        ),
                      if (order.isDraft ||
                          order.isReleased ||
                          order.isInProgress)
                        OutlinedButton.icon(
                          onPressed: _acting ? null : _confirmCancel,
                          icon: const Icon(Icons.cancel_outlined),
                          label: Text(AppLocalizations.of(context).aiVoiceAdminCancel),
                        ),
                      if (order.isInProgress)
                        OutlinedButton.icon(
                          onPressed: () {
                            context.go(
                              context.businessPanelUrl(
                                widget.businessId,
                                'invoice/new?production_order_id=${order.id}',
                              ),
                            );
                          },
                          icon: const Icon(Icons.receipt_long),
                          label: Text(AppLocalizations.of(context).prodOrdIssueProductionInvoice),
                        ),
                    ],
                  ),
                ],
                if (_costing != null) ...[
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          AppLocalizations.of(context).fixedAssetsCost,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                      if (_canWrite &&
                          (order.isInProgress || order.isCompleted))
                        TextButton.icon(
                          onPressed: _acting ? null : _refreshCosting,
                          icon: const Icon(Icons.sync),
                          label: Text(AppLocalizations.of(context).prodOrdRecalculate),
                        ),
                    ],
                  ),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Wrap(
                        spacing: 20,
                        runSpacing: 12,
                        children: [
                          _infoTile(
                            AppLocalizations.of(context).advancedProductionStandardMaterials,
                            _costText(
                              (_costing!['standard']
                                  as Map?)?['materials_cost'],
                            ),
                          ),
                          _infoTile(
                            AppLocalizations.of(context).advancedProductionStandardOperations,
                            _costText(
                              (_costing!['standard']
                                  as Map?)?['operations_cost'],
                            ),
                          ),
                          _infoTile(
                            AppLocalizations.of(context).prodOrdTotalStandard,
                            _costText(
                              (_costing!['standard'] as Map?)?['total_cost'],
                            ),
                          ),
                          _infoTile(
                            AppLocalizations.of(context).advancedProductionActualMaterials,
                            _costText(
                              (_costing!['actual'] as Map?)?['materials_cost'],
                            ),
                          ),
                          _infoTile(
                            AppLocalizations.of(context).advancedProductionActualOperations,
                            _costText(
                              (_costing!['actual'] as Map?)?['operations_cost'],
                            ),
                          ),
                          _infoTile(
                            AppLocalizations.of(context).prodOrdTotalActual,
                            _costText(
                              (_costing!['actual'] as Map?)?['total_cost'],
                            ),
                          ),
                          _infoTile(
                            AppLocalizations.of(context).prodOrdTotalVariance,
                            _costText(
                              (_costing!['variance'] as Map?)?['total_cost'],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).prodOrdConsumedMaterials,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    if (_canWrite && !order.isCompleted && !order.isCancelled)
                      TextButton.icon(
                        onPressed: _acting ? null : () => _editLots(order),
                        icon: const Icon(Icons.qr_code_2),
                        label: Text(AppLocalizations.of(context).productionEditLots),
                      ),
                  ],
                ),
                const SizedBox(height: 8),
                Card(
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: DataTable(
                      columns: [
                        const DataColumn(label: Text('#')),
                        DataColumn(label: Text(AppLocalizations.of(context).product)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColPlanned)),
                        DataColumn(label: Text(AppLocalizations.of(context).prodOrdReserve)),
                        DataColumn(label: Text(AppLocalizations.of(context).dashLeftIssued)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColStandard)),
                        DataColumn(label: Text(AppLocalizations.of(context).lotPickerCode)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColWarehouse)),
                        DataColumn(label: Text(AppLocalizations.of(context).prodOrdBomPath)),
                      ],
                      rows: order.materials
                          .map(
                            (m) => DataRow(
                              cells: [
                                DataCell(Text('${m.lineNo}')),
                                DataCell(
                                  Text(
                                    '${m.productName ?? m.productId}${m.isOptional ? AppLocalizations.of(context).prodOptionalSuffix : ''}',
                                  ),
                                ),
                                DataCell(
                                  Text(formatWithThousands(m.plannedQuantity)),
                                ),
                                DataCell(
                                  Text(formatWithThousands(m.reservedQuantity)),
                                ),
                                DataCell(
                                  Text(formatWithThousands(m.issuedQuantity)),
                                ),
                                DataCell(Text(_costText(m.standardTotalCost))),
                                DataCell(Text(m.lotCode ?? '-')),
                                DataCell(Text('#${m.warehouseId}')),
                                DataCell(Text(m.bomPath ?? '-')),
                              ],
                            ),
                          )
                          .toList(),
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                Text(
                  AppLocalizations.of(context).productionOutputsTitle,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 8),
                Card(
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: DataTable(
                      columns: [
                        const DataColumn(label: Text('#')),
                        DataColumn(label: Text(AppLocalizations.of(context).product)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColPlanned)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColProduced)),
                        DataColumn(label: Text(AppLocalizations.of(context).invoiceTypeWaste)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColStandard)),
                        DataColumn(label: Text(AppLocalizations.of(context).advancedProductionColActual)),
                        DataColumn(label: Text(AppLocalizations.of(context).lotPickerCode)),
                      ],
                      rows: order.outputs
                          .map(
                            (o) => DataRow(
                              cells: [
                                DataCell(Text('${o.lineNo}')),
                                DataCell(
                                  Text(o.productName ?? '#${o.productId}'),
                                ),
                                DataCell(
                                  Text(formatWithThousands(o.plannedQuantity)),
                                ),
                                DataCell(
                                  Text(formatWithThousands(o.producedQuantity)),
                                ),
                                DataCell(
                                  Text(formatWithThousands(o.scrapQuantity)),
                                ),
                                DataCell(Text(_costText(o.standardTotalCost))),
                                DataCell(Text(_costText(o.actualTotalCost))),
                                DataCell(Text(o.lotCode ?? '-')),
                              ],
                            ),
                          )
                          .toList(),
                    ),
                  ),
                ),
              ],
            ),
    );
  }
}
