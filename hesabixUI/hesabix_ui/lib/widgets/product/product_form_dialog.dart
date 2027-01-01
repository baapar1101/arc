import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../core/auth_store.dart';
import '../../controllers/product_form_controller.dart';
import 'sections/product_basic_info_section.dart';
import 'sections/product_pricing_inventory_section.dart';
import 'sections/product_tax_section.dart';
import 'sections/product_supply_network_section.dart';
import 'sections/product_bom_section.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/responsive_helper.dart';
import '../../utils/general_barcode_utils.dart';
import '../../utils/error_extractor.dart';
import '../../services/marketplace_service.dart';
import '../barcode_label/label_print_job_dialog.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class ProductFormDialog extends StatefulWidget {
  final int businessId;
  /// ردیف محصول برای ویرایش؛ با [cloneSourceProductId] هم‌زمان نباید پر شود.
  /// اگر فقط `name` بدون `id` باشد، فرم ساخت کالای جدید با همان نام باز می‌شود.
  final Map<String, dynamic>? product;
  /// اگر مقدار داشته باشد، فرم مانند «افزودن» باز می‌شود و داده از این شناسه بارگذاری می‌شود (کپی).
  final int? cloneSourceProductId;
  final VoidCallback? onSuccess;
  final AuthStore authStore;

  const ProductFormDialog({
    super.key,
    required this.businessId,
    required this.authStore,
    this.product,
    this.cloneSourceProductId,
    this.onSuccess,
  }) : assert(
          product == null || cloneSourceProductId == null,
          'product and cloneSourceProductId cannot both be set',
        );

  @override
  State<ProductFormDialog> createState() => _ProductFormDialogState();
}

class _ProductFormDialogState extends State<ProductFormDialog> {
  final _formKey = GlobalKey<FormState>();
  late final ProductFormController _controller;

  int? get _existingProductId => parseProductFormId(widget.product?['id']);

  bool get _isCloneMode =>
      widget.cloneSourceProductId != null && _existingProductId == null;

  bool get _isEditMode => _existingProductId != null;

  @override
  void initState() {
    super.initState();
    _controller = ProductFormController(businessId: widget.businessId);
    _initializeForm();
  }

  Future<void> _initializeForm() async {
    if (mounted) {
      await _controller.initializeWithProduct(
        widget.product,
        cloneSourceProductId: widget.cloneSourceProductId,
      );
    }
  }

  String _dialogTitle(AppLocalizations t) {
    if (_isEditMode) return t.edit;
    if (_isCloneMode) return t.duplicateProduct;
    return t.addProduct;
  }

  IconData _dialogLeadingIcon() {
    if (_isEditMode) return Icons.edit;
    if (_isCloneMode) return Icons.copy_outlined;
    return Icons.add;
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final isMobile = ResponsiveHelper.isMobile(context);
    final padding = ResponsiveHelper.getPadding(context);
    final dialogConstraints = ResponsiveHelper.getDialogConstraints(context);
    
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, child) {
        return Dialog(
          insetPadding: ResponsiveHelper.getDialogPadding(context),
          child: Container(
            constraints: dialogConstraints,
            padding: EdgeInsets.all(padding),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                // Header
                if (isMobile)
                  AppBar(
                    title: Text(_dialogTitle(t)),
                    leading: IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: () => Navigator.of(context).pop(false),
                    ),
                    automaticallyImplyLeading: false,
                  )
                else
                  Column(
                    children: [
                      Row(
                        children: [
                          Icon(
                            _dialogLeadingIcon(),
                            color: Theme.of(context).primaryColor,
                          ),
                          const SizedBox(width: 8),
                          Text(
                            _dialogTitle(t),
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          const Spacer(),
                          IconButton(
                            onPressed: () => Navigator.of(context).pop(false),
                            icon: const Icon(Icons.close),
                          ),
                        ],
                      ),
                      const Divider(),
                    ],
                  ),
                SizedBox(height: isMobile ? 8 : 16),
                // Content
                Expanded(
                  child: _controller.isLoading
                      ? _buildLoadingWidget(t)
                      : _buildFormContent(),
                ),
                // Actions
                const Divider(),
                SizedBox(height: isMobile ? 8 : 16),
                _buildActions(t, isMobile),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildLoadingWidget(AppLocalizations t) {
    return SizedBox(
      height: 300,
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const CircularProgressIndicator(),
          const SizedBox(height: 16),
          Text(
            appL10n().pubShareLoading,
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildFormContent() {
    final isMobile = ResponsiveHelper.isMobile(context);
    return DefaultTabController(
      length: 5,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildTabBar(),
          SizedBox(height: isMobile ? 8 : 12),
          Expanded(
            child: Form(
              key: _formKey,
              autovalidateMode: AutovalidateMode.onUserInteraction,
              child: TabBarView(
                children: [
                  _buildBasicInfoTab(),
                  _buildPricingInventoryTab(),
                  _buildTaxTab(),
                  _buildSupplyNetworkTab(),
                  _buildBomTab(),
                ],
              ),
            ),
          ),
          if (_controller.errorMessage != null) _buildErrorMessage(),
        ],
      ),
    );
  }

  Widget _buildTabBar() {
    final t = appL10n();
    final isMobile = ResponsiveHelper.isMobile(context);
    return TabBar(
      isScrollable: isMobile,
      tabs: [
        Tab(text: t.productGeneralInfo),
        Tab(text: t.pricingAndInventory),
        Tab(text: t.tax),
        Tab(text: appL10n().prodDlgSupplyNetwork),
        Tab(text: appL10n().prodFmProductionFormula),
      ],
    );
  }

  Widget _buildBasicInfoTab() {
    final isMobile = ResponsiveHelper.isMobile(context);
    return SingleChildScrollView(
      padding: EdgeInsets.symmetric(horizontal: isMobile ? 4 : 8, vertical: 8),
      child: ProductBasicInfoSection(
        businessId: widget.businessId,
        formData: _controller.formData,
        onChanged: _controller.updateFormData,
        categories: _controller.categories,
        attributes: _controller.attributes,
        controller: _controller,
        authStore: widget.authStore,
        productId: _existingProductId,
      ),
    );
  }

  Widget _buildPricingInventoryTab() {
    final isMobile = ResponsiveHelper.isMobile(context);
    return SingleChildScrollView(
      padding: EdgeInsets.symmetric(horizontal: isMobile ? 4 : 8, vertical: 8),
      child: ProductPricingInventorySection(
        businessId: widget.businessId,
        formData: _controller.formData,
        onChanged: _controller.updateFormData,
        priceLists: _controller.priceLists,
        currencies: _controller.currencies,
        warehouses: _controller.warehouses,
        draftPriceItems: _controller.draftPriceItems,
        onAddOrUpdatePriceItem: (item) {
          _controller.addOrUpdateDraftPriceItem(item);
          _controller.updateFormData(_controller.formData);
        },
        onDeletePriceItem: (item) {
          _controller.removeDraftPriceItem(item);
          _controller.updateFormData(_controller.formData);
        },
        controller: _controller,
        productId: _existingProductId,
        authStore: widget.authStore,
        isMultiCurrency: widget.authStore.isMultiCurrency,
      ),
    );
  }

  Widget _buildTaxTab() {
    final isMobile = ResponsiveHelper.isMobile(context);
    return SingleChildScrollView(
      padding: EdgeInsets.symmetric(horizontal: isMobile ? 4 : 8, vertical: 8),
      child: ProductTaxSection(
        formData: _controller.formData,
        onChanged: _controller.updateFormData,
        taxTypes: _controller.taxTypes,
        taxUnits: _controller.taxUnits,
      ),
    );
  }

  Widget _buildSupplyNetworkTab() {
    final isMobile = ResponsiveHelper.isMobile(context);
    return SingleChildScrollView(
      padding: EdgeInsets.symmetric(horizontal: isMobile ? 4 : 8, vertical: 8),
      child: ProductSupplyNetworkSection(
        businessId: widget.businessId,
        formData: _controller.formData,
        onChanged: _controller.updateFormData,
        controller: _controller,
        authStore: widget.authStore,
      ),
    );
  }

  Widget _buildBomTab() {
    final isMobile = ResponsiveHelper.isMobile(context);
    final productId = _existingProductId;
    return Padding(
      padding: EdgeInsets.symmetric(horizontal: isMobile ? 4 : 8, vertical: 8),
      child: ProductBomSection(
        businessId: widget.businessId,
        productId: productId,
      ),
    );
  }

  Widget _buildErrorMessage() {
    return Container(
      margin: const EdgeInsets.only(top: 16),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: SemanticColorResolver.negative(context).withValues(alpha: 0.12),
        border: Border.all(color: SemanticColorResolver.negative(context).withValues(alpha: 0.35)),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.error_outline, color: SemanticColorResolver.negative(context), size: 20),
          SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  appL10n().error,
                  style: TextStyle(
                    color: SemanticColorResolver.negative(context),
                    fontWeight: FontWeight.bold,
                    fontSize: 14,
                  ),
                ),
                SizedBox(height: 4),
                Text(
                  _controller.errorMessage!,
                  style: TextStyle(
                    color: SemanticColorResolver.negative(context),
                    fontSize: 13,
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            icon: Icon(Icons.close, size: 18),
            color: SemanticColorResolver.negative(context),
            padding: EdgeInsets.zero,
            constraints: const BoxConstraints(),
            onPressed: () {
              _controller.updateFormData(_controller.formData);
            },
          ),
        ],
      ),
    );
  }

  Widget _buildActions(AppLocalizations t, bool isMobile) {
    final printBtn = _isEditMode
        ? OutlinedButton.icon(
            onPressed: _controller.isLoading ? null : _printWithTemplate,
            icon: const Icon(Icons.qr_code_2_outlined),
            label: Text(t.barcodeLabelPrintFromProductForm),
          )
        : null;

    if (isMobile) {
      return Column(
        children: [
          if (printBtn != null) ...[
            SizedBox(width: double.infinity, child: printBtn),
            const SizedBox(height: 8),
          ],
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _controller.isLoading ? null : _handleSubmit,
              child: _controller.isLoading
                  ? const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : Text(t.save),
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: TextButton(
              onPressed: _controller.isLoading
                  ? null
                  : () {
                      _controller.resetForm();
                      if (mounted) {
                        Navigator.of(context).pop(false);
                      }
                    },
              child: Text(t.cancel),
            ),
          ),
        ],
      );
    }
    return Row(
      children: [
        if (printBtn != null) printBtn,
        const Spacer(),
        TextButton(
          onPressed: _controller.isLoading
              ? null
              : () {
                  _controller.resetForm();
                  if (mounted) {
                    Navigator.of(context).pop(false);
                  }
                },
          child: Text(t.cancel),
        ),
        const SizedBox(width: 8),
        FilledButton(
          onPressed: _controller.isLoading ? null : _handleSubmit,
          child: _controller.isLoading
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Text(t.save),
        ),
      ],
    );
  }

  Future<bool> _isBarcodeLabelPluginActive() async {
    try {
      final plugins = await MarketplaceService().listBusinessPlugins(businessId: widget.businessId);
      for (final p in plugins) {
        if (p['plugin_code'] != 'barcode_label_studio') continue;
        if (p['is_active'] == true || p['is_active'] == 1) return true;
        if (p['is_trial'] == true && p['is_expired'] != true) return true;
      }
    } catch (_) {}
    return false;
  }

  Future<void> _printWithTemplate() async {
    final t = appL10n();
    if (!widget.authStore.hasBusinessPermission('barcode_labels', 'print') &&
        !widget.authStore.hasBusinessPermission('barcode_labels', 'view') &&
        !widget.authStore.hasBusinessPermission('products', 'view')) {
      SnackBarHelper.showError(context, message: t.error);
      return;
    }
    if (!await _isBarcodeLabelPluginActive()) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: t.barcodeLabelPluginNotActive);
      return;
    }
    final fd = _controller.formData;
    final productId = _existingProductId;
    final productMap = <String, dynamic>{
      'id': productId,
      'name': fd.name,
      'code': fd.code ?? widget.product?['code'] ?? '',
      'general_barcodes': fd.generalBarcodes ?? widget.product?['general_barcodes'] ?? '',
      'price': fd.baseSalesPrice ?? widget.product?['price'],
      'sale_price': fd.baseSalesPrice ?? widget.product?['sale_price'],
      'buy_price': fd.basePurchasePrice ?? widget.product?['buy_price'],
      'base_sales_price': fd.baseSalesPrice ?? widget.product?['base_sales_price'],
      'base_purchase_price': fd.basePurchasePrice ?? widget.product?['base_purchase_price'],
    };
    final tokens = parseGeneralBarcodeTokens(productMap['general_barcodes']?.toString());
    final rows = <LabelPrintJobRow>[];
    if (tokens.isEmpty) {
      rows.add(LabelPrintJobDialog.fromProductMap(productMap));
    } else {
      for (final tok in tokens) {
        rows.add(LabelPrintJobDialog.fromProductMap(productMap, barcodeOverride: tok));
      }
    }
    if (!mounted) return;
    try {
      await LabelPrintJobDialog.show(
        context,
        businessId: widget.businessId,
        rows: rows,
      );
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _handleSubmit() async {
    final t = appL10n();
    if (!_controller.validateForm(_formKey)) {
      return;
    }

    try {
      bool success;
      int? createdProductId;
      final productId = _existingProductId;
      if (productId != null) {
        success = await _controller.updateProduct(productId);
      } else {
        success = await _controller.submitForm();
        createdProductId = _controller.lastCreatedProductId;
      }

      if (success && mounted) {
        // نمایش پیام موفقیت
        SnackBarHelper.show(
          context,
          message: productId != null
              ? appL10n().prodDlgProductServiceUpdated
              : (_isCloneMode
                  ? t.productDuplicatedSuccessfully
                  : appL10n().prodDlgProductServiceCreated),
        );
        // پاک کردن فرم
        _controller.resetForm();
        // فراخوانی callback
        widget.onSuccess?.call();
        // بستن دیالوگ
        Navigator.of(context).pop(createdProductId ?? true);
      } else if (mounted) {
        SnackBarHelper.showError(
          context,
          message: _controller.errorMessage ?? t.error,
          action: SnackBarAction(
            label: t.retry,
            textColor: Colors.white,
            onPressed: _handleSubmit,
          ),
        );
      }
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    }
  }
}
