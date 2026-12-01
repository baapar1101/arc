import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';

import '../../../controllers/product_form_controller.dart';
import '../../../core/auth_store.dart';
import '../../../core/calendar_controller.dart';
import '../../../models/product_form_data.dart';
import '../../../widgets/date_input_field.dart';
import '../../../services/product_service.dart';
import '../../../utils/error_extractor.dart';
import '../../../utils/number_normalizer.dart';
import '../../../utils/product_form_validator.dart';
import '../../../widgets/invoice/warehouse_combobox_widget.dart';
import '../../../utils/snackbar_helper.dart';
import '../../../utils/responsive_helper.dart';
import '../../../widgets/multi_currency_gate.dart';
import 'product_suppliers_section.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';


class ProductPricingInventorySection extends StatefulWidget {
  final int businessId;
  final ProductFormData formData;
  final ValueChanged<ProductFormData> onChanged;
  final List<Map<String, dynamic>> priceLists;
  final List<Map<String, dynamic>> currencies;
  final List<Map<String, dynamic>> warehouses;
  final List<Map<String, dynamic>> draftPriceItems;
  final void Function(Map<String, dynamic> item) onAddOrUpdatePriceItem;
  final void Function(Map<String, dynamic> item) onDeletePriceItem;
  final dynamic controller; // ProductFormController
  final int? productId; // برای تشخیص ویرایش
  final AuthStore? authStore;
  final bool isMultiCurrency;

  const ProductPricingInventorySection({
    super.key,
    required this.businessId,
    required this.formData,
    required this.onChanged,
    required this.priceLists,
    required this.currencies,
    required this.warehouses,
    required this.draftPriceItems,
    required this.onAddOrUpdatePriceItem,
    required this.onDeletePriceItem,
    this.controller,
    this.productId,
    this.authStore,
    this.isMultiCurrency = false,
  });

  @override
  State<ProductPricingInventorySection> createState() => _ProductPricingInventorySectionState();
}

class _ProductPricingInventorySectionState extends State<ProductPricingInventorySection> {
  late TextEditingController _salesPriceController;
  late TextEditingController _purchasePriceController;
  late TextEditingController _salesNoteController;
  late TextEditingController _purchaseNoteController;
  late TextEditingController _openingQuantityController;
  late TextEditingController _openingCostPriceController;
  late TextEditingController _openingLotCodeController;
  CalendarController? _calendar;
  ProductFormController? _boundController;
  bool _syncingFxBase = false;
  bool _syncPriceListWithFx = true;

  @override
  void initState() {
    super.initState();
    _salesPriceController = TextEditingController(
      text: formatNumberForInput(widget.formData.baseSalesPrice),
    );
    _purchasePriceController = TextEditingController(
      text: formatNumberForInput(widget.formData.basePurchasePrice),
    );
    _salesNoteController = TextEditingController(text: widget.formData.baseSalesNote ?? '');
    _purchaseNoteController = TextEditingController(text: widget.formData.basePurchaseNote ?? '');
    _openingQuantityController = TextEditingController();
    _openingCostPriceController = TextEditingController();
    _openingLotCodeController = TextEditingController();
    CalendarController.load().then((c) {
      if (mounted) setState(() => _calendar = c);
    });
    _bindController(widget.controller);
  }

  void _bindController(dynamic controller) {
    if (controller is! ProductFormController) return;
    if (identical(_boundController, controller)) return;
    _boundController?.removeListener(_syncOpeningBalanceFromController);
    _boundController = controller;
    controller.addListener(_syncOpeningBalanceFromController);
    _syncOpeningBalanceFromController();
  }

  void _syncOpeningBalanceFromController() {
    final controller = _boundController;
    if (controller == null) return;
    final qty = controller.openingBalanceQuantity;
    final cost = controller.openingBalanceCostPrice;
    if (_openingQuantityController.text != qty) {
      _openingQuantityController.text = qty;
    }
    if (_openingCostPriceController.text != cost) {
      _openingCostPriceController.text = cost;
    }
    if (_openingLotCodeController.text != controller.openingBalanceLotCode) {
      _openingLotCodeController.text = controller.openingBalanceLotCode;
    }
    if (mounted) setState(() {});
  }

  @override
  void didUpdateWidget(ProductPricingInventorySection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      _bindController(widget.controller);
    }
    // به‌روزرسانی کنترلرها فقط وقتی مقدار واقعاً تغییر کرده (نه از طریق تایپ کاربر)
    // این برای حفظ جداکننده هزارگان بعد از تغییر تب‌ها مهم است
    if (oldWidget.formData.baseSalesPrice != widget.formData.baseSalesPrice) {
      final newSalesPrice = formatNumberForInput(widget.formData.baseSalesPrice);
      if (_salesPriceController.text != newSalesPrice) {
        _salesPriceController.text = newSalesPrice;
      }
    }
    if (oldWidget.formData.basePurchasePrice != widget.formData.basePurchasePrice) {
      final newPurchasePrice = formatNumberForInput(widget.formData.basePurchasePrice);
      if (_purchasePriceController.text != newPurchasePrice) {
        _purchasePriceController.text = newPurchasePrice;
      }
    }
    if (oldWidget.formData.baseSalesNote != widget.formData.baseSalesNote) {
      final newSalesNote = widget.formData.baseSalesNote ?? '';
      if (_salesNoteController.text != newSalesNote) {
        _salesNoteController.text = newSalesNote;
      }
    }
    if (oldWidget.formData.basePurchaseNote != widget.formData.basePurchaseNote) {
      final newPurchaseNote = widget.formData.basePurchaseNote ?? '';
      if (_purchaseNoteController.text != newPurchaseNote) {
        _purchaseNoteController.text = newPurchaseNote;
      }
    }
  }

  @override
  void dispose() {
    _boundController?.removeListener(_syncOpeningBalanceFromController);
    _salesPriceController.dispose();
    _purchasePriceController.dispose();
    _salesNoteController.dispose();
    _purchaseNoteController.dispose();
    _openingQuantityController.dispose();
    _openingCostPriceController.dispose();
    _openingLotCodeController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    // اگر نوع کالا "خدمت" است، بخش کنترل موجودی را نمایش نده
    final isService = widget.formData.itemType == AppLocalizations.of(context).serviceType;
    
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!isService) ...[
          _buildInventorySection(context),
          const SizedBox(height: 24),
        ],
        _buildPricingSection(context),
        const SizedBox(height: 24),
        _buildPerPriceListPricing(context),
        const SizedBox(height: 24),
        ProductSuppliersSection(
          businessId: widget.businessId,
          formData: widget.formData,
          onChanged: _updateFormData,
        ),
      ],
    );
  }


  Widget _buildInventorySection(BuildContext context) {
    final t = AppLocalizations.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // انتخاب حالت موجودی (فله‌ای/یونیک) - همیشه نمایش داده می‌شود
        Card(
          elevation: 1,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  AppLocalizations.of(context).prInvInventoryMode,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),
                SegmentedButton<String>(
                  segments: [
                    ButtonSegment(
                      value: 'bulk',
                      label: Text(AppLocalizations.of(context).prInvBulk),
                      icon: Icon(Icons.inventory_2_outlined),
                    ),
                    ButtonSegment(
                      value: 'unique',
                      label: Text(AppLocalizations.of(context).prInvUnique),
                      icon: Icon(Icons.qr_code_scanner),
                    ),
                  ],
                  selected: {widget.formData.inventoryMode ?? 'bulk'},
                  onSelectionChanged: (Set<String> newSelection) {
                    final mode = newSelection.first;
                    _updateFormData(
                      widget.formData.copyWith(
                        inventoryMode: mode,
                        // اگر به حالت فله‌ای تغییر کرد، track_serial و track_barcode را false کن
                        trackSerial: mode == 'unique' ? widget.formData.trackSerial : false,
                        trackBarcode: mode == 'unique' ? widget.formData.trackBarcode : false,
                      ),
                    );
                  },
                ),
                // گزینه‌های ردیابی برای حالت یونیک
                if (widget.formData.inventoryMode == 'unique') ...[
                  SizedBox(height: 16),
                  SwitchListTile(
                    value: widget.formData.trackSerial,
                    onChanged: (value) => _updateFormData(widget.formData.copyWith(trackSerial: value)),
                    title: Text(AppLocalizations.of(context).prInvSerialNumberTracking),
                    subtitle: Text(AppLocalizations.of(context).prInvEachUnitWillHaveAUnique),
                  ),
                  SwitchListTile(
                    value: widget.formData.trackBarcode,
                    onChanged: (value) => _updateFormData(widget.formData.copyWith(trackBarcode: value)),
                    title: Text(AppLocalizations.of(context).prInvBarcodeTracking),
                    subtitle: Text(AppLocalizations.of(context).prInvEachUnitWillHaveAUnique2),
                  ),
                ],
                // هشدار اگر trackInventory غیرفعال باشد
                if (!widget.formData.trackInventory) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: SemanticColorResolver.info(context).withValues(alpha: 0.12),
                      border: Border.all(color: SemanticColorResolver.info(context).withValues(alpha: 0.35)),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.info_outline, color: SemanticColorResolver.info(context), size: 20),
                        SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            t.inventoryUniqueModeRequiresTrack,
                            style: TextStyle(
                              color: SemanticColorResolver.info(context),
                              fontSize: 13,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                // هشدار تبدیل از bulk به unique
                if (widget.productId != null && widget.controller != null) 
                  _buildConversionWarning(),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        SwitchListTile(
          value: widget.formData.trackInventory,
          onChanged: (value) => _updateFormData(widget.formData.copyWith(trackInventory: value)),
          title: Text(t.inventoryControl),
          subtitle: Text(t.inventoryControlHelpSubtitle),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
          child: Text(
            t.inventoryControlHelpDetail,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.35,
                ),
          ),
        ),
        if (widget.formData.trackInventory) ...[
          const SizedBox(height: 8),
          SwitchListTile(
            value: widget.formData.trackExpiry,
            onChanged: (value) => _updateFormData(widget.formData.copyWith(trackExpiry: value)),
            title: Text(t.productTrackExpiry),
            subtitle: Text(t.productTrackExpiryHelp),
          ),
          if (widget.formData.trackExpiry) ...[
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              value: widget.formData.lotPolicy,
              decoration: InputDecoration(labelText: t.productLotPolicy),
              items: [
                DropdownMenuItem(value: 'optional', child: Text(t.productLotPolicyOptional)),
                DropdownMenuItem(value: 'required', child: Text(t.productLotPolicyRequired)),
              ],
              onChanged: (v) {
                if (v != null) _updateFormData(widget.formData.copyWith(lotPolicy: v));
              },
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: ValueKey('shelfLife_${widget.formData.shelfLifeDays}'),
              initialValue: widget.formData.shelfLifeDays?.toString() ?? '',
              decoration: InputDecoration(
                labelText: t.productShelfLifeDays,
                helperText: t.productShelfLifeDaysHelp,
              ),
              keyboardType: TextInputType.number,
              inputFormatters: [
                const EnglishDigitsFormatter(),
                FilteringTextInputFormatter.digitsOnly,
              ],
              onChanged: (value) => _updateFormData(
                widget.formData.copyWith(shelfLifeDays: int.tryParse(value)),
              ),
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: ValueKey('alertOff_${widget.formData.alertOffsetDays}'),
              initialValue: widget.formData.alertOffsetDays?.toString() ?? '',
              decoration: InputDecoration(labelText: t.productAlertOffsetDays),
              keyboardType: TextInputType.number,
              inputFormatters: [
                const EnglishDigitsFormatter(),
                FilteringTextInputFormatter.digitsOnly,
              ],
              onChanged: (value) => _updateFormData(
                widget.formData.copyWith(alertOffsetDays: int.tryParse(value)),
              ),
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: ValueKey('removalOff_${widget.formData.removalOffsetDays}'),
              initialValue: widget.formData.removalOffsetDays?.toString() ?? '',
              decoration: InputDecoration(labelText: t.productRemovalOffsetDays),
              keyboardType: TextInputType.number,
              inputFormatters: [
                const EnglishDigitsFormatter(),
                FilteringTextInputFormatter.digitsOnly,
              ],
              onChanged: (value) => _updateFormData(
                widget.formData.copyWith(removalOffsetDays: int.tryParse(value)),
              ),
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: ValueKey('bestBeforeOff_${widget.formData.bestBeforeOffsetDays}'),
              initialValue: widget.formData.bestBeforeOffsetDays?.toString() ?? '',
              decoration: InputDecoration(labelText: t.productBestBeforeOffsetDays),
              keyboardType: TextInputType.number,
              inputFormatters: [
                const EnglishDigitsFormatter(),
                FilteringTextInputFormatter.digitsOnly,
              ],
              onChanged: (value) => _updateFormData(
                widget.formData.copyWith(bestBeforeOffsetDays: int.tryParse(value)),
              ),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              value: widget.formData.expiredSalePolicy,
              decoration: InputDecoration(labelText: t.productExpiredSalePolicy),
              items: [
                DropdownMenuItem(value: 'block', child: Text(t.productExpiredSalePolicyBlock)),
                DropdownMenuItem(value: 'manager_confirm', child: Text(t.productExpiredSalePolicyConfirm)),
              ],
              onChanged: (v) {
                if (v != null) _updateFormData(widget.formData.copyWith(expiredSalePolicy: v));
              },
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: ValueKey('minRsl_${widget.formData.minRemainingShelfLifeDays}'),
              initialValue: widget.formData.minRemainingShelfLifeDays.toString(),
              decoration: InputDecoration(labelText: t.productMinRemainingShelfLifeDays),
              keyboardType: TextInputType.number,
              inputFormatters: [
                const EnglishDigitsFormatter(),
                FilteringTextInputFormatter.digitsOnly,
              ],
              onChanged: (value) => _updateFormData(
                widget.formData.copyWith(minRemainingShelfLifeDays: int.tryParse(value) ?? 0),
              ),
            ),
          ],
          const SizedBox(height: 16),
          WarehouseComboboxWidget(
            businessId: widget.businessId,
            selectedWarehouseId: widget.formData.defaultWarehouseId,
            onChanged: (warehouseId) {
              _updateFormData(widget.formData.copyWith(defaultWarehouseId: warehouseId));
            },
            label: AppLocalizations.of(context).prInvDefaultWarehouse,
            hintText: AppLocalizations.of(context).prInvSelectDefaultWarehouse,
            isRequired: false,
            selectDefaultWhenUnset: true,
          ),
          const SizedBox(height: 16),
          Builder(
            builder: (context) {
              final isMobile = ResponsiveHelper.isMobile(context);
              final spacing = ResponsiveHelper.getGridSpacing(context);
              if (isMobile) {
                return Column(
                  children: [
                    TextFormField(
                      key: ValueKey('reorderPoint_${widget.formData.reorderPoint}'),
                      initialValue: widget.formData.reorderPoint?.toString(),
                      decoration: InputDecoration(labelText: t.reorderPointRepeat),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) => ProductFormValidator.validateQuantity(value, t, fieldName: t.reorderPointRepeat),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(reorderPoint: int.tryParse(value))),
                    ),
                    SizedBox(height: spacing),
                    TextFormField(
                      key: ValueKey('minOrderQty_${widget.formData.minOrderQty}'),
                      initialValue: widget.formData.minOrderQty?.toString(),
                      decoration: InputDecoration(labelText: t.minOrderQty),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) => ProductFormValidator.validateQuantity(value, t, fieldName: t.minOrderQty),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(minOrderQty: int.tryParse(value))),
                    ),
                    SizedBox(height: spacing),
                    TextFormField(
                      key: ValueKey('leadTimeDays_${widget.formData.leadTimeDays}'),
                      initialValue: widget.formData.leadTimeDays?.toString(),
                      decoration: InputDecoration(labelText: t.leadTimeDays),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) => ProductFormValidator.validateLeadTime(value, t),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(leadTimeDays: int.tryParse(value))),
                    ),
                  ],
                );
              }
              return Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      key: ValueKey('reorderPoint_${widget.formData.reorderPoint}'),
                      initialValue: widget.formData.reorderPoint?.toString(),
                      decoration: InputDecoration(labelText: t.reorderPointRepeat),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) => ProductFormValidator.validateQuantity(value, t, fieldName: t.reorderPointRepeat),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(reorderPoint: int.tryParse(value))),
                    ),
                  ),
                  SizedBox(width: spacing),
                  Expanded(
                    child: TextFormField(
                      key: ValueKey('minOrderQty_${widget.formData.minOrderQty}'),
                      initialValue: widget.formData.minOrderQty?.toString(),
                      decoration: InputDecoration(labelText: t.minOrderQty),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) => ProductFormValidator.validateQuantity(value, t, fieldName: t.minOrderQty),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(minOrderQty: int.tryParse(value))),
                    ),
                  ),
                  SizedBox(width: spacing),
                  Expanded(
                    child: TextFormField(
                      key: ValueKey('leadTimeDays_${widget.formData.leadTimeDays}'),
                      initialValue: widget.formData.leadTimeDays?.toString(),
                      decoration: InputDecoration(labelText: t.leadTimeDays),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) => ProductFormValidator.validateLeadTime(value, t),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(leadTimeDays: int.tryParse(value))),
                    ),
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 16),
          _buildOpeningBalanceSection(context),
        ],
      ],
    );
  }

  Widget _buildOpeningBalanceSection(BuildContext context) {
    final controller = _boundController;
    if (controller == null || !controller.showOpeningBalanceSection) {
      return const SizedBox.shrink();
    }

    final eligibility = controller.obEligibility;
    final loading = controller.obEligibilityLoading;
    final fyTitle = eligibility?['fiscal_year_title']?.toString();
    final statusMessage = eligibility?['message']?.toString();
    final readonly = !loading && eligibility != null && !controller.obEditable;
    final readonlyWarning = _openingBalanceReadonlyWarning(statusMessage);
    final isMobile = ResponsiveHelper.isMobile(context);
    final spacing = ResponsiveHelper.getGridSpacing(context);

    return Card(
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).prInvOpeningQuantityOpeningBalance,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
            ),
            SizedBox(height: 8),
            if (controller.obEligibilityLoading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 8),
                child: LinearProgressIndicator(),
              ),
            if (fyTitle != null && fyTitle.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(AppLocalizations.of(context).openingBalFiscalYearP0('${fyTitle}')),
              ),
            if (readonly)
              Container(
                width: double.infinity,
                margin: const EdgeInsets.only(bottom: 12),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.warning(context).withValues(alpha: 0.12),
                  border: Border.all(color: SemanticColorResolver.warning(context).withValues(alpha: 0.35)),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      Icons.lock_outline,
                      size: 18,
                      color: SemanticColorResolver.warning(context),
                    ),
                    SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        readonlyWarning,
                        style: TextStyle(
                          color: SemanticColorResolver.warning(context),
                          fontSize: 13,
                          height: 1.35,
                        ),
                      ),
                    ),
                  ],
                ),
              )
            else ...[
              if (statusMessage != null && statusMessage.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(
                    statusMessage,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              Text(
                AppLocalizations.of(context).prInvTheQuantityIsPostedOnThe,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
            const SizedBox(height: 12),
            if (isMobile) ...[
              TextFormField(
                controller: _openingQuantityController,
                readOnly: readonly || loading,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).prInvOpeningQuantity,
                  hintText: AppLocalizations.of(context).prInvForExample100,
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                inputFormatters: [
                  const EnglishDigitsFormatter(),
                  ThousandsSeparatorInputFormatter(),
                ],
                onChanged: (readonly || loading) ? null : controller.setOpeningBalanceQuantity,
              ),
              SizedBox(height: spacing),
              TextFormField(
                controller: _openingCostPriceController,
                readOnly: readonly || loading,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).prInvUnitCost,
                  hintText: AppLocalizations.of(context).prInvToDebitTheInventoryAccount,
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                inputFormatters: [
                  const EnglishDigitsFormatter(),
                  ThousandsSeparatorInputFormatter(),
                ],
                onChanged: (readonly || loading) ? null : controller.setOpeningBalanceCostPrice,
              ),
            ] else
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _openingQuantityController,
                      readOnly: readonly || loading,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).prInvOpeningQuantity,
                        hintText: AppLocalizations.of(context).prInvForExample100,
                      ),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        ThousandsSeparatorInputFormatter(),
                      ],
                      onChanged: (readonly || loading) ? null : controller.setOpeningBalanceQuantity,
                    ),
                  ),
                  SizedBox(width: spacing),
                  Expanded(
                    child: TextFormField(
                      controller: _openingCostPriceController,
                      readOnly: readonly || loading,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).prInvUnitCost,
                        hintText: AppLocalizations.of(context).prInvToDebitTheInventoryAccount,
                      ),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      inputFormatters: [
                        const EnglishDigitsFormatter(),
                        ThousandsSeparatorInputFormatter(),
                      ],
                      onChanged: (readonly || loading) ? null : controller.setOpeningBalanceCostPrice,
                    ),
                  ),
                ],
              ),
            if (widget.formData.trackExpiry) ...[
              SizedBox(height: spacing),
              TextFormField(
                controller: _openingLotCodeController,
                readOnly: readonly || loading,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).openingBalanceLotCode,
                ),
                onChanged: (readonly || loading)
                    ? null
                    : controller.setOpeningBalanceLotCode,
              ),
              if (_calendar != null) ...[
                SizedBox(height: spacing),
                DateInputField(
                  value: controller.openingBalanceManufacturingDate,
                  onChanged: (readonly || loading)
                      ? null
                      : controller.setOpeningBalanceManufacturingDate,
                  labelText: AppLocalizations.of(context).openingBalanceManufacturing,
                  enabled: !(readonly || loading),
                  calendarController: _calendar!,
                ),
                SizedBox(height: spacing),
                DateInputField(
                  value: controller.openingBalanceExpiryDate,
                  onChanged: (readonly || loading)
                      ? null
                      : controller.setOpeningBalanceExpiryDate,
                  labelText: AppLocalizations.of(context).openingBalanceExpiry,
                  enabled: !(readonly || loading),
                  calendarController: _calendar!,
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildPricingSection(BuildContext context) {
    final t = AppLocalizations.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(t.pricing, style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 8),
        TextFormField(
          controller: _salesPriceController,
          decoration: InputDecoration(labelText: t.salesPrice),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          inputFormatters: [
            const EnglishDigitsFormatter(),
            ThousandsSeparatorInputFormatter(),
          ],
          validator: (value) => ProductFormValidator.validatePrice(value, t, fieldName: t.salesPrice),
          onChanged: (value) => _updateFormData(widget.formData.copyWith(baseSalesPrice: num.tryParse(value.replaceAll(',', '')))),
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _salesNoteController,
          decoration: InputDecoration(labelText: t.salesPriceNote),
          maxLines: 2,
          onChanged: (value) => _updateFormData(
            widget.formData.copyWith(
              baseSalesNote: value.trim().isEmpty ? null : value,
            ),
          ),
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _purchasePriceController,
          decoration: InputDecoration(labelText: t.purchasePrice),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          inputFormatters: [
            const EnglishDigitsFormatter(),
            ThousandsSeparatorInputFormatter(),
          ],
          validator: (value) => ProductFormValidator.validatePrice(value, t, fieldName: t.purchasePrice),
          onChanged: (value) => _updateFormData(widget.formData.copyWith(basePurchasePrice: num.tryParse(value.replaceAll(',', '')))),
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _purchaseNoteController,
          decoration: InputDecoration(labelText: t.purchasePriceNote),
          maxLines: 2,
          onChanged: (value) => _updateFormData(
            widget.formData.copyWith(
              basePurchaseNote: value.trim().isEmpty ? null : value,
            ),
          ),
        ),
        if (widget.isMultiCurrency)
          MultiCurrencyGate(
            isMultiCurrency: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(height: 16),
                Text(AppLocalizations.of(context).prInvFxPriceMultiCurrency, style: Theme.of(context).textTheme.titleSmall),
                const SizedBox(height: 8),
                DropdownButtonFormField<int?>(
                  value: widget.formData.priceFxCurrencyId,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).prInvFxPriceCurrency,
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    const DropdownMenuItem<int?>(value: null, child: Text('—')),
                    ...widget.currencies.map((c) {
                      final id = (c['id'] as num?)?.toInt();
                      final label =
                          '${c['code'] ?? ''} ${c['title'] ?? c['symbol'] ?? ''}'.trim();
                      return DropdownMenuItem<int?>(value: id, child: Text(label));
                    }),
                  ],
                  onChanged: (v) => _updateFormData(
                    widget.formData.copyWith(priceFxCurrencyId: v),
                  ),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  initialValue: formatNumberForInput(widget.formData.salesPriceFx),
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).prInvFxSalesPrice),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [
                    const EnglishDigitsFormatter(),
                    ThousandsSeparatorInputFormatter(),
                  ],
                  onChanged: (value) => _updateFormData(
                    widget.formData.copyWith(
                      salesPriceFx: num.tryParse(value.replaceAll(',', '')),
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  initialValue: formatNumberForInput(widget.formData.purchasePriceFx),
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).prInvFxPurchasePrice),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [
                    const EnglishDigitsFormatter(),
                    ThousandsSeparatorInputFormatter(),
                  ],
                  onChanged: (value) => _updateFormData(
                    widget.formData.copyWith(
                      purchasePriceFx: num.tryParse(value.replaceAll(',', '')),
                    ),
                  ),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(AppLocalizations.of(context).prInvAutoUpdateBasePriceFromThe),
                  subtitle: Text(AppLocalizations.of(context).prInvAfterANewRateIsSaved),
                  value: widget.formData.autoUpdateBaseFromFx,
                  onChanged: (v) => _updateFormData(
                    widget.formData.copyWith(autoUpdateBaseFromFx: v),
                  ),
                ),
                if (widget.productId != null) ...[
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(AppLocalizations.of(context).prInvSyncWithTheDefaultPriceList),
                    subtitle: Text(AppLocalizations.of(context).prInvAfterSyncUpdateTheBaseSales),
                    value: _syncPriceListWithFx,
                    onChanged: _syncingFxBase
                        ? null
                        : (v) => setState(() => _syncPriceListWithFx = v ?? true),
                    controlAffinity: ListTileControlAffinity.leading,
                  ),
                  const SizedBox(height: 4),
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: OutlinedButton.icon(
                      onPressed: _syncingFxBase ? null : _syncBasePriceFromFx,
                      icon: _syncingFxBase
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.currency_exchange, size: 18),
                      label: Text(_syncingFxBase
                          ? AppLocalizations.of(context).prInvUpdating
                          : AppLocalizations.of(context).prInvUpdateBasePriceFromTheRate),
                    ),
                  ),
                ],
              ],
            ),
          ),
      ],
    );
  }

  Widget _buildPerPriceListPricing(BuildContext context) {
    final t = AppLocalizations.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(t.pricesInPriceLists, style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 8),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton.icon(
            onPressed: () async {
              if (widget.priceLists.isEmpty) {
                _showNoPriceListsWarning(context);
                return;
              }
              await _openEditorDialog(context);
            },
            icon: const Icon(Icons.add),
            label: Text(t.addPrice),
          ),
        ),
        const SizedBox(height: 12),
        ...widget.draftPriceItems.map((it) {
          final minQty = _toNum(it['min_qty']);
          final isMobile = ResponsiveHelper.isMobile(context);
          final spacing = ResponsiveHelper.getGridSpacing(context);
          return Card(
            margin: EdgeInsets.symmetric(vertical: spacing / 2),
            child: isMobile
                ? Padding(
                    padding: EdgeInsets.all(spacing),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(
                              child: Text(
                                _resolvePriceListTitle(it['price_list_id']),
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                            ),
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  icon: const Icon(Icons.edit),
                                  onPressed: () async {
                                    if (widget.priceLists.isEmpty) {
                                      _showNoPriceListsWarning(context);
                                      return;
                                    }
                                    await _openEditorDialog(context, existing: it);
                                  },
                                ),
                                IconButton(
                                  icon: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
                                  onPressed: () => widget.onDeletePriceItem(it),
                                ),
                              ],
                            ),
                          ],
                        ),
                        SizedBox(height: spacing),
                        Row(
                          children: [
                            Icon(Icons.currency_exchange, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                            const SizedBox(width: 4),
                            Text(_resolveCurrencyTitle(it['currency_id'])),
                          ],
                        ),
                        SizedBox(height: spacing / 2),
                        Row(
                          children: [
                            Icon(Icons.attach_money, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                            const SizedBox(width: 4),
                            Text(
                              _formatPrice(it['price']),
                              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ],
                        ),
                        if (it['tier_name'] != null && (it['tier_name'] as String).isNotEmpty) ...[
                          SizedBox(height: spacing / 2),
                          Row(
                            children: [
                              Icon(Icons.layers, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                              const SizedBox(width: 4),
                              Text(AppLocalizations.of(context).prInvLevelP0('${it['tier_name']}')),
                            ],
                          ),
                        ],
                        if (minQty != null && minQty > 0) ...[
                          SizedBox(height: spacing / 2),
                          Row(
                            children: [
                              Icon(Icons.shopping_cart, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                              const SizedBox(width: 4),
                              Text(AppLocalizations.of(context).prInvMinimumQuantityP0('${minQty.toStringAsFixed(0)}')),
                            ],
                          ),
                        ],
                      ],
                    ),
                  )
                : ListTile(
                    title: Text(_resolvePriceListTitle(it['price_list_id'])),
                    subtitle: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const SizedBox(height: 4),
                        Row(
                          children: [
                            Icon(Icons.currency_exchange, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                            const SizedBox(width: 4),
                            Text(_resolveCurrencyTitle(it['currency_id'])),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Row(
                          children: [
                            Icon(Icons.attach_money, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                            const SizedBox(width: 4),
                            Text(
                              _formatPrice(it['price']),
                              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ],
                        ),
                        if (it['tier_name'] != null && (it['tier_name'] as String).isNotEmpty) ...[
                          const SizedBox(height: 4),
                          Row(
                            children: [
                              Icon(Icons.layers, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                              const SizedBox(width: 4),
                              Text(AppLocalizations.of(context).prInvLevelP0('${it['tier_name']}')),
                            ],
                          ),
                        ],
                        if (minQty != null && minQty > 0) ...[
                          const SizedBox(height: 4),
                          Row(
                            children: [
                              Icon(Icons.shopping_cart, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                              const SizedBox(width: 4),
                              Text(AppLocalizations.of(context).prInvMinimumQuantityP0('${minQty.toStringAsFixed(0)}')),
                            ],
                          ),
                        ],
                      ],
                    ),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          icon: const Icon(Icons.edit),
                          onPressed: () async {
                            if (widget.priceLists.isEmpty) {
                              _showNoPriceListsWarning(context);
                              return;
                            }
                            await _openEditorDialog(context, existing: it);
                          },
                        ),
                        IconButton(
                          icon: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
                          onPressed: () => widget.onDeletePriceItem(it),
                        ),
                      ],
                    ),
                  ),
          );
        }),
      ],
    );
  }

  String _resolvePriceListTitle(dynamic id) {
    if (id == null) return '-';
    final idNum = _toNum(id);
    if (idNum == null) return AppLocalizations.of(context).prInvListP0('${id.toString()}');
    for (final pl in widget.priceLists) {
      final plId = _toNum(pl['id']);
      if (plId != null && plId == idNum) {
        return (pl['name'] ?? '').toString();
      }
    }
    return AppLocalizations.of(context).prInvListP0('${id.toString()}');
  }
  
  String _resolveCurrencyTitle(dynamic id) {
    if (id == null) return '-';
    final idNum = _toNum(id);
    if (idNum == null) return AppLocalizations.of(context).crmEntLeftCurrencyP0('${id.toString()}');
    for (final c in widget.currencies) {
      final cId = _toNum(c['id']);
      if (cId != null && cId == idNum) {
        final title = c['title'] ?? c['name'] ?? '';
        final code = c['code'] ?? '';
        return code.isNotEmpty ? '$title ($code)' : title;
      }
    }
    return AppLocalizations.of(context).crmEntLeftCurrencyP0('${id.toString()}');
  }
  
  String _formatPrice(dynamic price) {
    if (price == null) return '0';
    final numValue = price is num ? price : num.tryParse(price.toString());
    if (numValue == null) return '0';
    // فرمت با جداکننده هزارگان
    final parts = numValue.toString().split('.');
    final integerPart = parts[0];
    final decimalPart = parts.length > 1 ? parts[1] : '';
    
    String formatted = '';
    for (int i = integerPart.length - 1; i >= 0; i--) {
      formatted = integerPart[i] + formatted;
      if ((integerPart.length - i) % 3 == 0 && i > 0) {
        formatted = ',' + formatted;
      }
    }
    
    if (decimalPart.isNotEmpty) {
      formatted += '.$decimalPart';
    }
    
    return formatted;
  }

  void _showNoPriceListsWarning(BuildContext context) {
    final t = AppLocalizations.of(context);
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Row(
          children: [
            Icon(Icons.warning, color: SemanticColorResolver.warning(context)),
            SizedBox(width: 8),
            Text(t.noPriceListsTitle),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(t.noPriceListsMessage),
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: SemanticColorResolver.info(context).withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: SemanticColorResolver.info(context).withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  Icon(Icons.info, color: SemanticColorResolver.info(context), size: 20),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      t.noPriceListsHint,
                      style: TextStyle(
                        color: SemanticColorResolver.info(context),
                        fontSize: 14,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: Text(t.gotIt),
          ),
        ],
      ),
    );
  }

  // Helper function to safely convert dynamic value to num
  num? _toNum(dynamic value) {
    if (value == null) return null;
    if (value is num) return value;
    if (value is String) {
      return num.tryParse(value);
    }
    return null;
  }

  // Helper function to safely convert dynamic value to int
  int? _toInt(dynamic value) {
    final numValue = _toNum(value);
    return numValue?.toInt();
  }

  Future<void> _openEditorDialog(BuildContext context, {Map<String, dynamic>? existing}) async {
    final formKey = GlobalKey<FormState>();
    int? priceListId = _toInt(existing?['price_list_id']);
    int? currencyId = _toInt(existing?['currency_id']);
    
    // Set first price list as default if none provided and price lists exist
    if (priceListId == null && widget.priceLists.isNotEmpty) {
      priceListId = _toInt(widget.priceLists.first['id']);
    }
    
    // Default select business default currency if none provided
    if (currencyId == null && widget.currencies.isNotEmpty) {
      try {
        final def = widget.currencies.firstWhere((c) => (c['is_default'] == true));
        currencyId = _toInt(def['id']) ?? currencyId;
      } catch (_) {
        // If no explicit default flagged, keep null to force selection
      }
    }
    num price = _toNum(existing?['price']) ?? 0;

    final t = AppLocalizations.of(context);
    final isMobile = ResponsiveHelper.isMobile(context);
    await showDialog<bool>(
      context: context,
      builder: (ctx) => Dialog(
        insetPadding: ResponsiveHelper.getDialogPadding(ctx),
        child: Container(
          constraints: ResponsiveHelper.getDialogConstraints(ctx),
          padding: EdgeInsets.all(ResponsiveHelper.getPadding(ctx)),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (isMobile)
                AppBar(
                  title: Text(existing == null ? t.addPriceTitle : t.editPriceTitle),
                  automaticallyImplyLeading: false,
                  leading: IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.of(ctx).pop(false),
                  ),
                )
              else
                Column(
                  children: [
                    Row(
                      children: [
                        Text(
                          existing == null ? t.addPriceTitle : t.editPriceTitle,
                          style: Theme.of(ctx).textTheme.headlineSmall,
                        ),
                        const Spacer(),
                        IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () => Navigator.of(ctx).pop(false),
                        ),
                      ],
                    ),
                    const Divider(),
                  ],
                ),
              SizedBox(height: isMobile ? 8 : 16),
              Flexible(
                child: SingleChildScrollView(
                  child: Form(
                    key: formKey,
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        DropdownButtonFormField<int>(
                          initialValue: priceListId,
                          items: widget.priceLists
                              .map((pl) {
                                final id = _toInt(pl['id']);
                                if (id == null) return null;
                                return DropdownMenuItem<int>(
                                  value: id,
                                  child: Text((pl['name'] ?? '').toString()),
                                );
                              })
                              .whereType<DropdownMenuItem<int>>()
                              .toList(),
                          onChanged: (v) => priceListId = v,
                          decoration: InputDecoration(labelText: t.priceList),
                          validator: (v) => v == null ? t.required : null,
                        ),
                        const SizedBox(height: 12),
                        DropdownButtonFormField<int>(
                          initialValue: currencyId,
                          items: widget.currencies
                              .map((c) {
                                final id = _toInt(c['id']);
                                if (id == null) return null;
                                return DropdownMenuItem<int>(
                                  value: id,
                                  child: Text('${c['title'] ?? c['name']} (${c['code']})'),
                                );
                              })
                              .whereType<DropdownMenuItem<int>>()
                              .toList(),
                          onChanged: (v) => currencyId = v,
                          decoration: InputDecoration(labelText: t.currency),
                          validator: (v) => v == null ? t.required : null,
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          initialValue: price.toString(),
                          decoration: InputDecoration(labelText: t.price),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          inputFormatters: [
                            const EnglishDigitsFormatter(),
                            ThousandsSeparatorInputFormatter(),
                          ],
                          validator: (v) => (num.tryParse((v ?? '').replaceAll(',', '')) == null) ? t.invalid : null,
                          onChanged: (v) => price = num.tryParse((v).replaceAll(',', '')) ?? 0,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const Divider(),
        SizedBox(height: isMobile ? 8 : 16),
        isMobile
            ? Column(
                children: [
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: () {
                        if (!(formKey.currentState?.validate() ?? false)) return;
                        final payload = {
                          'price_list_id': priceListId,
                          'currency_id': currencyId,
                          'price': price,
                        }..removeWhere((k, v) => v == null);
                        widget.onAddOrUpdatePriceItem(payload);
                        Navigator.of(ctx).pop(true);
                      },
                      child: Text(AppLocalizations.of(ctx).save),
                    ),
                  ),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    child: TextButton(
                      onPressed: () => Navigator.of(ctx).pop(false),
                      child: Text(AppLocalizations.of(ctx).cancel),
                    ),
                  ),
                ],
              )
            : Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () => Navigator.of(ctx).pop(false),
                    child: Text(AppLocalizations.of(ctx).cancel),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    onPressed: () {
                      if (!(formKey.currentState?.validate() ?? false)) return;
                      final payload = {
                        'price_list_id': priceListId,
                        'currency_id': currencyId,
                        'price': price,
                      }..removeWhere((k, v) => v == null);
                      widget.onAddOrUpdatePriceItem(payload);
                      Navigator.of(ctx).pop(true);
                    },
                    child: Text(AppLocalizations.of(ctx).save),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _syncBasePriceFromFx() async {
    final productId = widget.productId;
    if (productId == null) return;
    if (widget.formData.priceFxCurrencyId == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).prInvSelectTheFxPriceCurrencyFirst);
      return;
    }
    setState(() => _syncingFxBase = true);
    try {
      final result = await ProductService().syncBasePriceFromFx(
        businessId: widget.businessId,
        productId: productId,
        syncPriceList: _syncPriceListWithFx,
      );
      if (!mounted) return;
      if (result['updated'] == true) {
        final after = result['after'];
        num? sales;
        num? purchase;
        if (after is Map) {
          sales = num.tryParse('${after['base_sales_price'] ?? ''}');
          purchase = num.tryParse('${after['base_purchase_price'] ?? ''}');
        }
        final updated = widget.formData.copyWith(
          baseSalesPrice: sales ?? widget.formData.baseSalesPrice,
          basePurchasePrice: purchase ?? widget.formData.basePurchasePrice,
        );
        _updateFormData(updated);
        if (sales != null) {
          _salesPriceController.text = formatNumberForInput(sales);
        }
        if (purchase != null) {
          _purchasePriceController.text = formatNumberForInput(purchase);
        }
        SnackBarHelper.show(
          context,
          message: '${AppLocalizations.of(context).prInvBasePriceWasUpdatedFromThe}${result['rate'] != null ? ' (${result['rate']})' : ''}',
        );
      } else {
        final reason = result['reason']?.toString() ?? AppLocalizations.of(context).bizInfoNoChange;
        final messages = <String, String>{
          'no_fx_currency': AppLocalizations.of(context).prInvFxPriceCurrencyIsNotSet,
          'no_rate': AppLocalizations.of(context).prInvNoExchangeRateWasFoundFor,
          'fx_currency_is_base': AppLocalizations.of(context).prInvTheFxPriceCurrencyIsThe,
          'auto_update_disabled': AppLocalizations.of(context).prInvAutoUpdateIsDisabled,
          'no_base_currency': AppLocalizations.of(context).prInvTheBusinessBaseCurrencyIsNot,
        };
        SnackBarHelper.show(
          context,
          message: messages[reason] ?? AppLocalizations.of(context).prInvBasePriceDidNotChangeP0('${reason}'),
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
      if (mounted) setState(() => _syncingFxBase = false);
    }
  }

  void _updateFormData(ProductFormData newData) {
    widget.onChanged(newData);
  }

  String _openingBalanceReadonlyWarning(String? statusMessage) {
    if (statusMessage != null && statusMessage.trim().isNotEmpty) {
      return statusMessage.trim();
    }
    return '${AppLocalizations.of(context).prInvOpeningQuantityAndUnitCostCannot}${AppLocalizations.of(context).prInvUseTheOpeningBalancePageTo}';
  }

  Widget _buildConversionWarning() {
    if (widget.productId == null || widget.controller == null) {
      return const SizedBox.shrink();
    }
    
    // استفاده از dynamic برای دسترسی به controller
    final controller = widget.controller;
    final needsConversion = controller?.needsConversion ?? false;
    
    if (!needsConversion) {
      return const SizedBox.shrink();
    }
    
    return FutureBuilder<int?>(
      future: controller?.getCurrentStock(widget.productId!),
      builder: (context, snapshot) {
        final stock = snapshot.data ?? 0;
        
        if (stock <= 0) {
          return const SizedBox.shrink();
        }
        
        return Container(
          margin: const EdgeInsets.only(top: 16),
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: SemanticColorResolver.warning(context).withValues(alpha: 0.12),
            border: Border.all(color: SemanticColorResolver.warning(context).withValues(alpha: 0.35)),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(Icons.warning_amber_rounded, color: SemanticColorResolver.warning(context)),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      AppLocalizations.of(context).prInvConvertToUniqueMode,
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                        color: SemanticColorResolver.warning(context),
                      ),
                    ),
                  ),
                ],
              ),
              SizedBox(height: 12),
              Text(
                AppLocalizations.of(context).prInvThisItemHasP0StockUnits('${stock}'),
                style: TextStyle(color: SemanticColorResolver.warning(context)),
              ),
              const SizedBox(height: 12),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () {
                      // بازگشت به حالت bulk
                      _updateFormData(widget.formData.copyWith(inventoryMode: 'bulk'));
                    },
                    child: Text(AppLocalizations.of(context).cancel),
                  ),
                  const SizedBox(width: 8),
                  FilledButton.icon(
                    onPressed: () async {
                      // تبدیل کالا
                      final success = await controller?.convertProductToUnique(widget.productId!);
                      if (success == true && mounted) {
                        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).prInvTheItemWasConvertedToUnique);
                        // به‌روزرسانی فرم
                        setState(() {});
                      } else if (mounted) {
                        SnackBarHelper.showError(context, message: controller?.errorMessage ?? AppLocalizations.of(context).prInvErrorConvertingTheItem);
                      }
                    },
                    icon: Icon(Icons.transform),
                    label: Text(AppLocalizations.of(context).prInvConvertAndCreateInstances),
                    style: FilledButton.styleFrom(
                      backgroundColor: SemanticColorResolver.warning(context),
                    ),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}
