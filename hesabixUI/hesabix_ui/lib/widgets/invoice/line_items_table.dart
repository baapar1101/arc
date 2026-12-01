import 'dart:async' show unawaited;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../models/invoice_line_item.dart';
import '../../utils/number_formatters.dart';
import './product_combobox_widget.dart';
// import './price_list_combobox_widget.dart';
import '../../services/price_list_service.dart';
import '../../core/api_client.dart';
import '../../core/auth_store.dart';
import './warehouse_combobox_widget.dart';
import '../../utils/number_normalizer.dart' show EnglishDigitsFormatter, formatNumberForInput, parseFormattedNumber, parseFormattedDouble, ThousandsSeparatorInputFormatter;
import '../../core/calendar_controller.dart';
import './unique_product_instance_selector_dialog.dart';
import './invoice_line_variant_picker_dialog.dart';
import './invoice_line_lot_picker_dialog.dart';
import './invoice_line_attributes_dialog.dart';
import '../../services/product_service.dart';
import '../../services/warehouse_service.dart';
import '../../models/warehouse_model.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/responsive_helper.dart';
import '../../utils/invoice_line_preferences.dart';
import '../../services/fixed_assets_service.dart';
import '../money/amount_field_words_tooltip.dart';
import '../../constants/frequent_description_scope.dart';
import '../inputs/frequent_description_text_field.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

void _invoiceLineAttrsLog(String message) {
  if (kDebugMode) {
    debugPrint('[InvoiceLineAttrs] $message');
  }
}

class InvoiceLineItemsTable extends StatefulWidget {
  final int businessId;
  final int? selectedCurrencyId; // از تب ارز فاکتور
  /// ارز پایه کسب‌وکار؛ برای تشخیص اینکه قیمت پایه (ریال) قابل استفاده است یا نه.
  final int? defaultCurrencyId;
  /// تعداد اعشار نمایش/ورود مبلغ (از تنظیمات ارز؛ ۰ = مثل ریال).
  final int currencyDecimalPlaces;
  /// واحد پول برای tooltip «مبلغ به حروف» (قیمت واحد، تخفیف مبلغی، مبلغ مالیات).
  final String? currencyUnitLabel;
  final ValueChanged<List<InvoiceLineItem>>? onChanged;
  final String invoiceType; // sales | purchase | sales_return | purchase_return | ...
  final bool postInventory;
  final List<InvoiceLineItem>? initialRows; // برای مقداردهی اولیه (ویرایش فاکتور)
  final AuthStore? authStore;
  final CalendarController? calendarController; // برای فرمت تاریخ در دیالوگ انتخاب instance
  /// وقتی کاربر واقعاً در تب «کالاها» فاکتور است true کنید (مثلاً `tabController.index == 1`).
  final bool lineAddRowShortcutsLayerActive;

  InvoiceLineItemsTable({
    super.key,
    required this.businessId,
    this.selectedCurrencyId,
    this.defaultCurrencyId,
    this.currencyDecimalPlaces = 2,
    this.currencyUnitLabel,
    this.onChanged,
    this.invoiceType = 'sales',
    this.postInventory = true,
    this.initialRows,
    this.authStore,
    this.calendarController,
    this.lineAddRowShortcutsLayerActive = false,
  });

  @override
  State<InvoiceLineItemsTable> createState() => _InvoiceLineItemsTableState();
}

class _InvoiceLineItemsTableState extends State<InvoiceLineItemsTable> {
  static const Duration _lineAddQiWindow = Duration(seconds: 2);
  DateTime? _lineAddQiPendingSince;

  final List<InvoiceLineItem> _rows = <InvoiceLineItem>[];
  final PriceListService _priceListService = PriceListService(apiClient: ApiClient());
  final ProductService _productService = ProductService();
  final WarehouseService _warehouseService = WarehouseService();
  Future<List<Warehouse>>? _warehouseItemsFuture;
  Map<String, dynamic>? _inlinePriceList; // کش لیست قیمت برای آیکون انتخاب قیمت
  final Map<int, Map<String, dynamic>> _productCache = {}; // کش اطلاعات کالاها برای بررسی یونیک بودن
  /// جلوگیری از اسپم لاگ وقتی کش هنوز برای productId پر نشده
  final Set<int> _invoiceLineAttrsNoCacheLogged = {};
  final Set<int> _invoiceLineAttrsLoggedUniquePid = {};
  final Set<int> _invoiceLineAttrsLoggedNoAttrPid = {};
  int? _preferredAddRowCount;
  final FixedAssetsService _fixedAssetsService = FixedAssetsService();
  List<Map<String, dynamic>> _fixedAssetClasses = const [];
  bool _fixedAssetsPluginActive = false;
  /// میان‌بر ثانویهٔ افزودن ردیف (`f2` | `ctrl_shift_n` | `none`)؛ از [InvoiceLinePreferences] بارگذاری می‌شود.
  String _secondaryAddRowShortcut = 'f2';
  /// فوکوس به‌ازای [InvoiceLineItem.lineKey]؛ با جابه‌جایی ردیف نیازی به بازچین‌شدن نیست
  final Map<String, Map<String, FocusNode>> _focusNodesByLineKey = {};
  /// متن شرح ردیف برای [FrequentDescriptionTextField]؛ با lineKey پایدار
  final Map<String, TextEditingController> _descriptionControllersByLineKey = {};

  bool get _allowManualInvoiceUnitPrice =>
      widget.authStore?.canChangeInvoiceUnitPrice() ?? true;

  void _onAuthStoreChanged() {
    if (!mounted) return;
    setState(() {});
    unawaited(_coerceRowsIfUnitPriceLocked());
  }

  /// اگر مجوز تغییر فی نیست، ردیف‌های دستی به قیمت پایه/لیست برگردانده می‌شوند.
  Future<void> _coerceRowsIfUnitPriceLocked() async {
    if (_allowManualInvoiceUnitPrice) return;
    var changed = false;
    for (var i = 0; i < _rows.length; i++) {
      final item = _rows[i];
      if (item.unitPriceSource == 'manual') {
        final priced = await _resolveUnitPrice(item, preferManual: false);
        if (priced.unitPrice != item.unitPrice || priced.unitPriceSource != item.unitPriceSource) {
          _rows[i] = priced;
          changed = true;
        }
      }
    }
    if (changed && mounted) {
      setState(() {});
      _notify();
    }
  }

  void _notify() => widget.onChanged?.call(List<InvoiceLineItem>.from(_rows));

  bool _subtreeHasEditableText(Element root) {
    bool found = false;
    void walk(Element e) {
      if (found) return;
      if (e.widget is EditableText) {
        found = true;
        return;
      }
      e.visitChildren(walk);
    }
    walk(root);
    return found;
  }

  bool _lineAddShortcutTypingContext() {
    final ctx = FocusManager.instance.primaryFocus?.context;
    if (ctx is! Element) return false;
    return _subtreeHasEditableText(ctx);
  }

  /// [HardwareKeyboard.addHandler]: true = رویداد را مصرف کن.
  bool _onLineAddQiHardwareKey(KeyEvent event) {
    if (!mounted ||
        !widget.lineAddRowShortcutsLayerActive ||
        ResponsiveHelper.isMobile(context)) {
      return false;
    }
    final KeyDownEvent? down = switch (event) {
      KeyDownEvent d => d,
      _ => null,
    };
    if (down == null) {
      return false;
    }

    final hw = HardwareKeyboard.instance;
    if (_trySecondaryAddRowShortcut(down, hw)) {
      _lineAddQiPendingSince = null;
      return true;
    }

    if (hw.isControlPressed || hw.isMetaPressed || hw.isAltPressed) {
      _lineAddQiPendingSince = null;
      return false;
    }

    if (_lineAddShortcutTypingContext()) {
      _lineAddQiPendingSince = null;
      return false;
    }

    final lk = event.logicalKey;
    final isQ = lk.keyId == LogicalKeyboardKey.keyQ.keyId;
    final isI = lk.keyId == LogicalKeyboardKey.keyI.keyId;

    if (!isQ && !isI) {
      _lineAddQiPendingSince = null;
      return false;
    }

    if (isQ) {
      _lineAddQiPendingSince = DateTime.now();
      return false;
    }

    assert(isI);
    final pending = _lineAddQiPendingSince;
    if (pending == null) {
      return false;
    }
    if (DateTime.now().difference(pending) > _lineAddQiWindow) {
      _lineAddQiPendingSince = null;
      return false;
    }
    _lineAddQiPendingSince = null;
    unawaited(_addRows(1));
    return true;
  }

  /// میان‌بر ثانویه (قابل ذخیره)؛ حتی داخل فیلدهای متنی هم کار می‌کند.
  bool _trySecondaryAddRowShortcut(KeyDownEvent down, HardwareKeyboard hw) {
    if (_secondaryAddRowShortcut == 'none') {
      return false;
    }
    if (_secondaryAddRowShortcut == 'f2') {
      if (down.logicalKey == LogicalKeyboardKey.f2 &&
          !hw.isControlPressed &&
          !hw.isMetaPressed &&
          !hw.isAltPressed &&
          !hw.isShiftPressed) {
        unawaited(_addRows(1));
        return true;
      }
      return false;
    }
    if (_secondaryAddRowShortcut == 'ctrl_shift_n') {
      if (hw.isControlPressed &&
          hw.isShiftPressed &&
          !hw.isMetaPressed &&
          !hw.isAltPressed &&
          down.logicalKey.keyId == LogicalKeyboardKey.keyN.keyId) {
        unawaited(_addRows(1));
        return true;
      }
      return false;
    }
    return false;
  }

  Future<void> _loadSecondaryAddRowShortcut() async {
    final v = await InvoiceLinePreferences.getSecondaryAddRowShortcut();
    if (mounted) {
      setState(() => _secondaryAddRowShortcut = v);
    }
  }
  
  /// دریافت ارتفاع فیلد بر اساس اندازه صفحه
  double _getFieldHeight(BuildContext context) {
    return ResponsiveHelper.responsiveValue(
      context,
      mobile: 56.0,    // موبایل: 56px (حداقل برای لمس)
      tablet: 52.0,    // تبلت: 52px
      desktop: 48.0,   // دسکتاپ: 48px
    );
  }
  
  /// دریافت padding داخلی فیلدها
  EdgeInsets _getFieldPadding(BuildContext context) {
    return ResponsiveHelper.isMobile(context)
        ? const EdgeInsets.symmetric(horizontal: 16, vertical: 12)
        : const EdgeInsets.symmetric(horizontal: 12, vertical: 10);
  }
  
  /// ایجاد FocusNode برای یک ردیف (بر اساس lineKey پایدار)
  void _ensureFocusNodesForLine(String lineKey) {
    if (!_focusNodesByLineKey.containsKey(lineKey)) {
      _focusNodesByLineKey[lineKey] = {
        'product': FocusNode(),
        'quantity': FocusNode(),
        'warehouse': FocusNode(),
        'unitPrice': FocusNode(),
        'description': FocusNode(),
        'discount': FocusNode(),
        'tax': FocusNode(),
      };
    }
    _bindTaxFieldKeyHandler(lineKey);
  }

  KeyEventResult _onTaxFieldKeyEvent(String lineKey, KeyEvent event) {
    if (event is! KeyDownEvent) {
      return KeyEventResult.ignored;
    }
    if (event.logicalKey != LogicalKeyboardKey.tab) {
      return KeyEventResult.ignored;
    }
    if (HardwareKeyboard.instance.isShiftPressed) {
      return KeyEventResult.ignored;
    }
    final index = _rows.indexWhere((r) => r.lineKey == lineKey);
    if (index < 0 || index != _rows.length - 1) {
      return KeyEventResult.ignored;
    }
    unawaited(_addRows(1));
    return KeyEventResult.handled;
  }

  void _bindTaxFieldKeyHandler(String lineKey) {
    final tax = _focusNodesByLineKey[lineKey]?['tax'];
    if (tax == null) return;
    tax.onKeyEvent = (node, event) => _onTaxFieldKeyEvent(lineKey, event);
  }

  Map<String, FocusNode>? _focusNodesForLine(String lineKey) {
    _ensureFocusNodesForLine(lineKey);
    return _focusNodesByLineKey[lineKey];
  }
  
  /// پاک کردن FocusNode های یک ردیف
  void _disposeFocusNodesForLine(String lineKey) {
    final nodes = _focusNodesByLineKey.remove(lineKey);
    if (nodes != null) {
      for (final node in nodes.values) {
        node.onKeyEvent = null;
        node.dispose();
      }
    }
    _descriptionControllersByLineKey.remove(lineKey)?.dispose();
  }
  
  /// پاک کردن همه FocusNode ها
  void _disposeAllFocusNodes() {
    for (final nodes in _focusNodesByLineKey.values) {
      for (final node in nodes.values) {
        node.onKeyEvent = null;
        node.dispose();
      }
    }
    _focusNodesByLineKey.clear();
    for (final c in _descriptionControllersByLineKey.values) {
      c.dispose();
    }
    _descriptionControllersByLineKey.clear();
  }

  void _syncDescriptionControllerFromModel(String lineKey, String? description) {
    final want = description ?? '';
    final existing = _descriptionControllersByLineKey[lineKey];
    if (existing == null) {
      _descriptionControllersByLineKey[lineKey] = TextEditingController(text: want);
      return;
    }
    if (existing.text == want) return;
    existing.value = TextEditingValue(
      text: want,
      selection: TextSelection.collapsed(offset: want.length),
    );
  }

  void _syncAllDescriptionControllersFromRows() {
    for (final r in _rows) {
      _syncDescriptionControllerFromModel(r.lineKey, r.description);
    }
  }

  TextEditingController _descriptionControllerForLine(InvoiceLineItem item) {
    return _descriptionControllersByLineKey.putIfAbsent(
      item.lineKey,
      () => TextEditingController(text: item.description ?? ''),
    );
  }
  
  /// حرکت به فیلد بعدی
  void _moveToNextField(int index, String currentField) {
    final item = _rows[index];
    final nodes = _focusNodesForLine(item.lineKey);
    if (nodes == null) return;
    
    final fieldOrder = ['product', 'quantity', 'warehouse', 'unitPrice', 'description', 'discount', 'tax'];
    final currentIndex = fieldOrder.indexOf(currentField);
    if (currentIndex >= 0 && currentIndex < fieldOrder.length - 1) {
      final nextField = fieldOrder[currentIndex + 1];
      final nextNode = nodes[nextField];
      if (nextNode != null && mounted) {
        nextNode.requestFocus();
      }
    } else if (currentIndex == fieldOrder.length - 1 && index < _rows.length - 1) {
      final nextItem = _rows[index + 1];
      _ensureFocusNodesForLine(nextItem.lineKey);
      final nextRowNodes = _focusNodesByLineKey[nextItem.lineKey];
      if (nextRowNodes != null) {
        nextRowNodes['product']?.requestFocus();
      }
    } else if (currentIndex == fieldOrder.length - 1 && index == _rows.length - 1) {
      unawaited(_addRows(1));
    }
  }
  
  bool _shouldShowLineAttributesButton(InvoiceLineItem item, {int? rowIndex}) {
    final pid = item.productId;
    if (pid == null) {
      return false;
    }
    final product = _productCache[pid];
    if (product == null) {
      if (!_invoiceLineAttrsNoCacheLogged.contains(pid)) {
        _invoiceLineAttrsNoCacheLogged.add(pid);
        _invoiceLineAttrsLog(
          'showLineAttrs=false row=${rowIndex ?? "?"} productId=$pid reason=not_in_cache '
          'cacheKeys=${_productCache.keys.toList()}',
        );
      }
      return false;
    }
    final mode = product['inventory_mode']?.toString() ?? '';
    if (mode == 'unique') {
      if (!_invoiceLineAttrsLoggedUniquePid.contains(pid)) {
        _invoiceLineAttrsLoggedUniquePid.add(pid);
        _invoiceLineAttrsLog('showLineAttrs=false row=${rowIndex ?? "?"} productId=$pid reason=inventory_unique');
      }
      return false;
    }
    final ids = product['attribute_ids'];
    final ok = ids is List && ids.isNotEmpty;
    if (!ok) {
      if (!_invoiceLineAttrsLoggedNoAttrPid.contains(pid)) {
        _invoiceLineAttrsLoggedNoAttrPid.add(pid);
        _invoiceLineAttrsLog(
          'showLineAttrs=false row=${rowIndex ?? "?"} productId=$pid reason=attribute_ids '
          'raw=$ids (${ids.runtimeType})',
        );
      }
    }
    return ok;
  }

  Map<String, dynamic>? _lineAttributesMap(InvoiceLineItem item) {
    final raw = item.extraInfo?['line_custom_attributes'];
    if (raw is Map<String, dynamic>) return Map<String, dynamic>.from(raw);
    if (raw is Map) return Map<String, dynamic>.from(raw.map((k, v) => MapEntry(k.toString(), v)));
    return null;
  }

  String _lineAttributesSummary(InvoiceLineItem item) {
    final m = _lineAttributesMap(item);
    if (m == null || m.isEmpty) return '';
    return m.entries.map((e) => '${e.key}: ${e.value}').join('، ');
  }

  Future<void> _editLineAttributes(int index, InvoiceLineItem item) async {
    if (item.productId == null) return;
    _invoiceLineAttrsLog('_editLineAttributes row=$index productId=${item.productId}');
    await _loadProductInfo(item.productId!, force: true);
    if (!mounted) return;
    final product = _productCache[item.productId];
    final canShow = _shouldShowLineAttributesButton(item, rowIndex: index);
    if (product == null || !canShow) {
      _invoiceLineAttrsLog(
        '_editLineAttributes aborted row=$index productNull=${product == null} canShow=$canShow',
      );
      SnackBarHelper.show(context, message: AppLocalizations.of(context).lineItmThisProductHasNoRowLevel);
      return;
    }
    final result = await showInvoiceLineAttributesEditor(
      context: context,
      businessId: widget.businessId,
      productId: item.productId!,
      productName: item.productName ?? '',
      productMap: product,
      initialLineAttributes: _lineAttributesMap(item),
      calendarController: widget.calendarController,
    );
    if (!mounted || result == null) return;
    final ei = Map<String, dynamic>.from(item.extraInfo ?? {});
    if (result.isEmpty) {
      ei.remove('line_custom_attributes');
    } else {
      ei['line_custom_attributes'] = result;
    }
    _updateRow(index, item.copyWith(extraInfo: ei.isEmpty ? null : ei));
  }

  Widget _lineAttributesRow(BuildContext context, int index, InvoiceLineItem item) {
    final summary = _lineAttributesSummary(item);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.teal[50],
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: Colors.teal[200]!),
      ),
      child: Row(
        children: [
          Icon(Icons.tune, size: 20, color: Colors.teal[800]),
          const SizedBox(width: 8),
          Expanded(
            child: summary.isEmpty
                ? Text(
                    AppLocalizations.of(context).lineItmProductAttributesOptional,
                    style: TextStyle(fontSize: 13, color: Colors.teal[900], fontStyle: FontStyle.italic),
                  )
                : Text(
                    summary,
                    style: TextStyle(fontSize: 13, color: Colors.teal[900], fontWeight: FontWeight.w500),
                  ),
          ),
          TextButton.icon(
            onPressed: () => _editLineAttributes(index, item),
            icon: const Icon(Icons.edit_outlined, size: 18),
            label: Text(summary.isEmpty ? AppLocalizations.of(context).lineItmSet : AppLocalizations.of(context).reportTemplateEdit),
            style: TextButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              minimumSize: Size.zero,
              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            ),
          ),
        ],
      ),
    );
  }

  /// بررسی اینکه آیا باید قابلیت انتخاب instance نمایش داده شود
  bool _shouldShowInstanceSelector(InvoiceLineItem item) {
    // فقط برای فاکتور فروش و برگشت از خرید
    if (widget.invoiceType != 'sales' && widget.invoiceType != 'purchase_return') {
      return false;
    }
    
    // باید کالا انتخاب شده باشد
    if (item.productId == null) {
      return false;
    }
    
    // بررسی اینکه کالا یونیک است
    final product = _productCache[item.productId];
    if (product == null) return false;
    
    return product['inventory_mode'] == 'unique';
  }

  bool _shouldShowVariantPicker(InvoiceLineItem item) {
    if (item.productId == null) return false;
    final product = _productCache[item.productId];
    if (product == null) return false;
    return (product['variant_mode']?.toString() ?? 'none') == 'inventory';
  }

  bool _shouldShowLotPicker(InvoiceLineItem item) {
    if (item.productId == null) return false;
    final product = _productCache[item.productId];
    if (product == null) return false;
    if (product['track_expiry'] != true) return false;
    if ((product['inventory_mode']?.toString() ?? 'bulk') == 'unique') return false;
    return true;
  }

  bool get _lotPickerInbound {
    final t = widget.invoiceType;
    return t == 'purchase' || t == 'sales_return';
  }

  bool get _canConfirmExpired =>
      widget.authStore?.canConfirmExpiredSale() ?? false;

  bool _productAllowsExpiredConfirm(Map<String, dynamic> product) {
    if (widget.invoiceType == 'waste') return true;
    return _canConfirmExpired &&
        product['expired_sale_policy']?.toString() == 'manager_confirm';
  }

  String _lotAllocationsSummary(InvoiceLineItem item) {
    final t = AppLocalizations.of(context);
    final allocs = lotAllocationsFromExtra(item.extraInfo);
    if (allocs.isEmpty) {
      return _lotPickerInbound ? t.lotPickerInboundPrompt : t.quickSalesFefoSummary;
    }
    return allocs.map((e) {
      final code = e['lot_code']?.toString() ?? '-';
      final exp = e['expiry_date']?.toString() ?? '';
      return exp.isEmpty ? '$code: ${e['quantity']}' : '$code / $exp: ${e['quantity']}';
    }).join('، ');
  }

  Future<void> _selectLotAllocations(int index, InvoiceLineItem item) async {
    if (item.productId == null) return;
    await _loadProductInfo(item.productId!);
    if (!mounted) return;
    if (!_shouldShowLotPicker(item)) return;
    final product = _productCache[item.productId!]!;
    final variantAllocs = allocationsFromExtra(item.extraInfo);
    int? variantId;
    if (variantAllocs.length == 1) {
      variantId = (variantAllocs.first['variant_id'] as num?)?.toInt();
    } else {
      variantId = (item.extraInfo?['variant_id'] as num?)?.toInt();
    }
    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      builder: (context) => InvoiceLineLotPickerDialog(
        businessId: widget.businessId,
        productId: item.productId!,
        productName: item.productName ?? product['name']?.toString() ?? '',
        lineQuantity: item.quantity,
        warehouseId: item.warehouseId,
        variantId: variantId,
        initialAllocations: lotAllocationsFromExtra(item.extraInfo),
        inbound: _lotPickerInbound,
        includeUnsellable: _productAllowsExpiredConfirm(product),
        calendarController: widget.calendarController,
      ),
    );
    if (result == null || !mounted) return;
    final ei = Map<String, dynamic>.from(item.extraInfo ?? {});
    ei['lot_allocations'] = result;
    final today = DateTime.now();
    final pickedExpired = result.any((row) {
      final raw = row['expiry_date']?.toString();
      if (raw == null || raw.isEmpty) return row['status'] == 'expired' || row['status'] == 'blocked';
      final exp = DateTime.tryParse(raw);
      return exp != null && !exp.isAfter(DateTime(today.year, today.month, today.day));
    });
    if (pickedExpired && _productAllowsExpiredConfirm(product)) {
      ei['allow_expired_lot_sale'] = true;
    } else {
      ei.remove('allow_expired_lot_sale');
    }
    _updateRow(index, item.copyWith(extraInfo: ei));
  }

  String _variantAllocationsSummary(InvoiceLineItem item) {
    final t = AppLocalizations.of(context);
    final allocs = allocationsFromExtra(item.extraInfo);
    if (allocs.isEmpty) return t.productVariantRequired;
    return allocs
        .map((e) => '${e['variant_id']}: ${e['quantity']}')
        .join('، ');
  }

  Future<void> _selectVariantAllocations(int index, InvoiceLineItem item) async {
    if (item.productId == null) return;
    await _loadProductInfo(item.productId!);
    if (!mounted) return;
    if (!_shouldShowVariantPicker(item)) return;
    final product = _productCache[item.productId!]!;
    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      builder: (context) => InvoiceLineVariantPickerDialog(
        businessId: widget.businessId,
        productId: item.productId!,
        productName: item.productName ?? product['name']?.toString() ?? '',
        lineQuantity: item.quantity,
        warehouseId: item.warehouseId,
        initialAllocations: allocationsFromExtra(item.extraInfo),
      ),
    );
    if (result == null || !mounted) return;
    final ei = Map<String, dynamic>.from(item.extraInfo ?? {});
    ei['allocations'] = result;
    _updateRow(index, item.copyWith(extraInfo: ei));
  }
  
  /// بارگذاری اطلاعات کالا برای بررسی یونیک بودن و ویژگی‌ها
  Future<void> _loadProductInfo(int productId, {bool force = false}) async {
    if (!force && _productCache.containsKey(productId)) {
      _invoiceLineAttrsLog('loadProduct skip productId=$productId (cached, force=false)');
      return;
    }

    _invoiceLineAttrsLog('loadProduct start productId=$productId force=$force');
    try {
      final product = await _productService.getProduct(
        businessId: widget.businessId,
        productId: productId,
      );
      if (mounted) {
        setState(() {
          _productCache[productId] = product;
          _invoiceLineAttrsNoCacheLogged.remove(productId);
          _invoiceLineAttrsLoggedUniquePid.remove(productId);
          _invoiceLineAttrsLoggedNoAttrPid.remove(productId);
        });
        _invoiceLineAttrsLog(
          'loadProduct ok productId=$productId inventory_mode=${product['inventory_mode']} '
          'attribute_ids=${product['attribute_ids']}',
        );
      }
    } catch (e) {
      _invoiceLineAttrsLog('loadProduct FAIL productId=$productId error=$e');
    }
  }
  
  /// باز کردن دیالوگ انتخاب instance ها
  Future<void> _selectUniqueProductInstances(int index, InvoiceLineItem item) async {
    if (item.productId == null) return;
    
    // بارگذاری اطلاعات کالا
    await _loadProductInfo(item.productId!);
    
    if (!_shouldShowInstanceSelector(item)) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocThisProductIsNotInUnique);
      return;
    }
    
    if (widget.calendarController == null) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).lineItmErrorCalendarcontrollerIsNotAvailable);
      return;
    }
    
    final quantity = item.quantity.toInt();
    
    if (quantity <= 0) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocPleaseEnterTheQuantityFirst);
      return;
    }
    
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => UniqueProductInstanceSelectorDialog(
        businessId: widget.businessId,
        productId: item.productId!,
        productName: item.productName ?? AppLocalizations.of(context).product,
        warehouseId: item.warehouseId,
        selectedInstanceIds: item.selectedInstanceIds,
        requiredQuantity: quantity,
        calendarController: widget.calendarController!,
        forReturn: widget.invoiceType == 'sales_return',
        allowExpiredConfirm: _canConfirmExpired,
        includeUnsellable: widget.invoiceType == 'waste',
      ),
    );
    
    if (result != null && mounted) {
      final selectedIds = ((result['ids'] as List?) ?? const [])
          .map((e) => int.tryParse(e.toString()))
          .whereType<int>()
          .toList();
      final ei = Map<String, dynamic>.from(item.extraInfo ?? {});
      if (result['allow_expired_lot_sale'] == true) {
        ei['allow_expired_lot_sale'] = true;
      } else {
        ei.remove('allow_expired_lot_sale');
      }
      setState(() {
        _rows[index] = item.copyWith(selectedInstanceIds: selectedIds, extraInfo: ei);
      });
      _notify();
    }
  }

  void _updateRow(int index, InvoiceLineItem updated) {
    setState(() {
      _rows[index] = updated;
    });
    _syncDescriptionControllerFromModel(updated.lineKey, updated.description);
    _notify();
  }

  int? _toInt(dynamic value) {
    if (value == null) return null;
    if (value is int) return value;
    if (value is num) return value.toInt();
    return int.tryParse(value.toString());
  }

  num _toNum(dynamic value, {num fallback = 0}) {
    if (value == null) return fallback;
    if (value is num) return value;
    return num.tryParse(value.toString()) ?? fallback;
  }

  int _defaultAddRowCountForDevice(BuildContext context) {
    return ResponsiveHelper.isMobile(context) ? 1 : 3;
  }

  int _currentAddRowCount(BuildContext context) {
    return _preferredAddRowCount ?? _defaultAddRowCountForDevice(context);
  }

  Future<void> _addRows([int count = 1]) async {
    final safeCount = count < 1 ? 1 : count;
    final discountType = await InvoiceLinePreferences.getDefaultDiscountType();
    if (!mounted) return;
    late final InvoiceLineItem firstLine;
    setState(() {
      for (int i = 0; i < safeCount; i++) {
        final newLine = InvoiceLineItem(
          taxRate: _getDefaultTaxRateForInvoiceType(),
          discountType: discountType,
        );
        if (i == 0) {
          firstLine = newLine;
        }
        _rows.add(newLine);
        _ensureFocusNodesForLine(newLine.lineKey);
      }
      WidgetsBinding.instance.addPostFrameCallback((_) {
        final nodes = _focusNodesByLineKey[firstLine.lineKey];
        if (nodes != null && mounted) {
          nodes['product']?.requestFocus();
        }
      });
    });
    _notify();
  }

  Future<void> _addRowsByPreferredCount() async {
    await _addRows(_currentAddRowCount(context));
  }

  Widget _buildAddRowsButton(BuildContext context, {required bool compact}) {
    final t = AppLocalizations.of(context);
    final colorScheme = Theme.of(context).colorScheme;
    final options = <int>[1, 2, 5, 10];
    final addCount = _currentAddRowCount(context);

    final addLabel = compact ? t.add : '${t.add} ($addCount)';
    final baseStyle = compact
        ? ElevatedButton.styleFrom(
            backgroundColor: colorScheme.primary,
            foregroundColor: colorScheme.onPrimary,
            elevation: 4,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          )
        : null;

    final showShortcutHint =
        !ResponsiveHelper.isMobile(context) && widget.lineAddRowShortcutsLayerActive;
    final tooltipMessage = showShortcutHint
        ? '${t.add}\n${t.invoiceLineItemsAddRowKeyboardHint}'
        : t.add;

    return Tooltip(
      message: tooltipMessage,
      child: ElevatedButton.icon(
        onPressed: _addRowsByPreferredCount,
        icon: const Icon(Icons.add),
        label: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(addLabel),
            PopupMenuButton<int>(
              tooltip: AppLocalizations.of(context).lineItmSelectRowCount,
              icon: const Icon(Icons.arrow_drop_down),
              onSelected: (value) {
                setState(() {
                  _preferredAddRowCount = value;
                });
                _addRows(value);
              },
              itemBuilder: (menuContext) => options
                  .map(
                    (value) => PopupMenuItem<int>(
                      value: value,
                      child: Text(AppLocalizations.of(context).lineItmAddP0Rows('${value}')),
                    ),
                  )
                  .toList(),
            ),
          ],
        ),
        style: baseStyle,
      ),
    );
  }

  void _removeRow(int index) {
    setState(() {
      final lineKey = _rows[index].lineKey;
      _disposeFocusNodesForLine(lineKey);
      _rows.removeAt(index);
    });
    _notify();
  }
  
  /// جابجایی ردیف‌ها (برای drag & drop)
  void _reorderRows(int oldIndex, int newIndex) {
    setState(() {
      if (oldIndex < newIndex) {
        newIndex -= 1;
      }
      final item = _rows.removeAt(oldIndex);
      _rows.insert(newIndex, item);
    });
    _notify();
  }

  @override
  void initState() {
    super.initState();
    widget.authStore?.addListener(_onAuthStoreChanged);
    HardwareKeyboard.instance.addHandler(_onLineAddQiHardwareKey);
    unawaited(_loadSecondaryAddRowShortcut());
    if ((widget.initialRows ?? const <InvoiceLineItem>[]).isNotEmpty) {
      _invoiceLineAttrsLog('initState: initialRows count=${widget.initialRows!.length}');
      _rows.clear();
      _rows.addAll(widget.initialRows!);
      // ایجاد focus nodes برای ردیف‌های اولیه
      for (int i = 0; i < _rows.length; i++) {
        _ensureFocusNodesForLine(_rows[i].lineKey);
      }
      // بارگذاری اطلاعات کالاها برای بررسی یونیک بودن
      _loadProductInfosForInitialRows();
      _notify();
    }
    unawaited(_loadFixedAssetClassesIfPurchase());
  }

  bool get _isPurchaseInvoice =>
      widget.invoiceType == 'purchase' || widget.invoiceType == 'invoice_purchase';

  Future<void> _loadFixedAssetClassesIfPurchase() async {
    if (!_isPurchaseInvoice) {
      if (_fixedAssetsPluginActive || _fixedAssetClasses.isNotEmpty) {
        if (mounted) {
          setState(() {
            _fixedAssetsPluginActive = false;
            _fixedAssetClasses = const [];
          });
        }
      }
      return;
    }
    try {
      final items = await _fixedAssetsService.listClasses(businessId: widget.businessId);
      if (!mounted) return;
      setState(() {
        _fixedAssetsPluginActive = true;
        _fixedAssetClasses = items;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _fixedAssetsPluginActive = false;
        _fixedAssetClasses = const [];
      });
    }
  }

  Map<String, dynamic> _lineExtraWith(InvoiceLineItem item, Map<String, dynamic> patch) {
    final extra = Map<String, dynamic>.from(item.extraInfo ?? const {});
    extra.addAll(patch);
    return extra;
  }

  Map<String, dynamic> _lineExtraWithoutCapital(InvoiceLineItem item) {
    final extra = Map<String, dynamic>.from(item.extraInfo ?? const {});
    extra.remove('fixed_asset');
    extra.remove('fixed_asset_class_id');
    extra.remove('fixed_asset_location_id');
    extra.remove('fixed_asset_custodian_person_id');
    extra.remove('fixed_asset_salvage');
    extra.remove('fixed_asset_useful_life_months');
    extra.remove('fixed_asset_declining_annual_rate');
    extra.remove('fixed_asset_name');
    extra.remove('capitalization');
    return extra;
  }

  Map<String, dynamic>? _fixedAssetClassById(int classId) {
    for (final cls in _fixedAssetClasses) {
      if (_toInt(cls['id']) == classId) return cls;
    }
    return null;
  }

  Map<String, dynamic> _capitalExtraForClass(InvoiceLineItem item, int classId) {
    final extra = _lineExtraWith(item, {
      'fixed_asset': true,
      'fixed_asset_class_id': classId,
    });
    extra.remove('fixed_asset_useful_life_months');
    extra.remove('fixed_asset_declining_annual_rate');
    final cls = _fixedAssetClassById(classId);
    final life = _toInt(cls?['default_useful_life_months']);
    if (life != null && life > 0) {
      extra['fixed_asset_useful_life_months'] = life;
    }
    final rateRaw = cls?['default_declining_rate'];
    if (rateRaw != null && rateRaw.toString().trim().isNotEmpty) {
      extra['fixed_asset_declining_annual_rate'] = rateRaw;
    }
    return extra;
  }

  Future<void> _toggleFixedAssetCapital(int index, InvoiceLineItem item, bool enabled) async {
    if (!enabled) {
      _updateRow(index, item.copyWith(extraInfo: _lineExtraWithoutCapital(item)));
      return;
    }
    var classId = item.fixedAssetClassId;
    if (classId == null && _fixedAssetClasses.isNotEmpty) {
      Map<String, dynamic>? preferred;
      for (final cls in _fixedAssetClasses) {
        if (cls['depreciable'] == true) {
          preferred = cls;
          break;
        }
      }
      classId = _toInt((preferred ?? _fixedAssetClasses.first)['id']);
    }
    if (classId == null) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(AppLocalizations.of(context).fixedAssetsNoClasses)),
      );
      return;
    }
    _updateRow(
      index,
      item.copyWith(extraInfo: _capitalExtraForClass(item, classId)),
    );
  }

  void _setFixedAssetClass(int index, InvoiceLineItem item, int? classId) {
    if (classId == null) return;
    _updateRow(
      index,
      item.copyWith(extraInfo: _capitalExtraForClass(item, classId)),
    );
  }

  List<DropdownMenuItem<int>> _fixedAssetClassMenuItems() {
    return _fixedAssetClasses
        .map(
          (cls) => DropdownMenuItem<int>(
            value: _toInt(cls['id']),
            child: Text('${cls['name'] ?? ''} (${cls['code'] ?? ''})'),
          ),
        )
        .where((e) => e.value != null)
        .toList();
  }

  int? _fixedAssetClassDropdownValue(InvoiceLineItem item) {
    final id = item.fixedAssetClassId;
    if (id == null) return null;
    for (final cls in _fixedAssetClasses) {
      if (_toInt(cls['id']) == id) return id;
    }
    return null;
  }

  Widget _buildFixedAssetCapitalControls(int index, InvoiceLineItem item) {
    final t = AppLocalizations.of(context);
    if (!_isPurchaseInvoice || !_fixedAssetsPluginActive) {
      return const SizedBox.shrink();
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: Text(t.invoiceLineFixedAsset),
          subtitle: Text(t.invoiceLineFixedAssetHint),
          value: item.isFixedAssetCapital,
          onChanged: (v) => _toggleFixedAssetCapital(index, item, v),
        ),
        if (item.isFixedAssetCapital)
          DropdownButtonFormField<int>(
            value: _fixedAssetClassDropdownValue(item),
            decoration: InputDecoration(
              labelText: t.fixedAssetsClass,
              border: const OutlineInputBorder(),
            ),
            items: _fixedAssetClassMenuItems(),
            onChanged: (id) => _setFixedAssetClass(index, item, id),
          ),
      ],
    );
  }
  
  @override
  void dispose() {
    widget.authStore?.removeListener(_onAuthStoreChanged);
    HardwareKeyboard.instance.removeHandler(_onLineAddQiHardwareKey);
    _disposeAllFocusNodes();
    super.dispose();
  }
  
  /// بارگذاری اطلاعات کامل کالاها (شامل attribute_ids) برای نمایش یونیک و ویژگی خط.
  /// فی ذخیره‌شدهٔ فاکتور (کپی/ویرایش، منبع manual) حفظ می‌شود.
  Future<void> _loadProductInfosForInitialRows() async {
    final ids = _rows.map((e) => e.productId).whereType<int>().toSet();
    _invoiceLineAttrsLog('loadProductInfosForInitialRows productIds=$ids rowCount=${_rows.length}');
    if (ids.isNotEmpty) {
      try {
        final products = await _productService.getProductsMetadata(
          businessId: widget.businessId,
          productIds: ids.toList(growable: false),
        );
        _productCache.addAll(products);
      } catch (e) {
        _invoiceLineAttrsLog('loadProductsMetadata FAIL productIds=$ids error=$e');
      }
    }
    _hydrateProductMetadataWithoutChangingUnitPrice();
    for (var i = 0; i < _rows.length; i++) {
      final row = _rows[i];
      if (row.extraInfo?['_local_resolve_unit_price'] != true) continue;
      final resolved = await _resolveUnitPrice(row, preferManual: false);
      final cleanedExtraInfo = Map<String, dynamic>.from(
        resolved.extraInfo ?? const <String, dynamic>{},
      )..remove('_local_resolve_unit_price');
      _rows[i] = resolved.copyWith(extraInfo: cleanedExtraInfo);
    }
    if (!mounted) return;
    if (mounted) {
      setState(() {});
      _syncAllDescriptionControllersFromRows();
    }
    _notify();
    _invoiceLineAttrsLog('loadProductInfosForInitialRows done');
  }

  /// واحد، ضریب تبدیل و قیمت پایه را از کالا پر می‌کند؛ [InvoiceLineItem.unitPrice] را عوض نمی‌کند.
  void _hydrateProductMetadataWithoutChangingUnitPrice() {
    for (var i = 0; i < _rows.length; i++) {
      final item = _rows[i];
      final pid = item.productId;
      if (pid == null) continue;
      final p = _productCache[pid];
      if (p == null) continue;
      _rows[i] = item.copyWith(
        productCode: item.productCode ?? p['code']?.toString(),
        productName: item.productName ?? p['name']?.toString(),
        mainUnit: item.mainUnit ?? p['main_unit']?.toString(),
        secondaryUnit: item.secondaryUnit ?? p['secondary_unit']?.toString(),
        unitConversionFactor:
            item.unitConversionFactor ?? _toNum(p['unit_conversion_factor'], fallback: 1),
        baseSalesPriceMainUnit:
            item.baseSalesPriceMainUnit ?? _toNum(p['base_sales_price']),
        basePurchasePriceMainUnit: item.basePurchasePriceMainUnit ??
            (p['base_purchase_price'] != null ? _toNum(p['base_purchase_price']) : null),
        salesPriceFxMainUnit: item.salesPriceFxMainUnit ??
            (p['sales_price_fx'] != null ? _toNum(p['sales_price_fx']) : null),
        purchasePriceFxMainUnit: item.purchasePriceFxMainUnit ??
            (p['purchase_price_fx'] != null ? _toNum(p['purchase_price_fx']) : null),
        priceFxCurrencyId: item.priceFxCurrencyId ?? _toInt(p['price_fx_currency_id']),
        trackInventory: p['track_inventory'] == true,
        warehouseId: item.warehouseId ?? _toInt(p['default_warehouse_id']),
      );
    }
  }

  @override
  void didUpdateWidget(covariant InvoiceLineItemsTable oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.businessId != widget.businessId) {
      _warehouseItemsFuture = null;
      _productCache.clear();
      unawaited(_loadFixedAssetClassesIfPurchase());
    }
    if (oldWidget.invoiceType != widget.invoiceType) {
      unawaited(_loadFixedAssetClassesIfPurchase());
    }
    if (!identical(oldWidget.authStore, widget.authStore)) {
      oldWidget.authStore?.removeListener(_onAuthStoreChanged);
      widget.authStore?.addListener(_onAuthStoreChanged);
    }
    if (!widget.lineAddRowShortcutsLayerActive) {
      _lineAddQiPendingSince = null;
    }
    if (oldWidget.selectedCurrencyId != widget.selectedCurrencyId) {
      // ارز تغییر کرده: قیمت‌های لیست/پایه را دوباره بگیر؛ فی دستی (از جمله کپی فاکتور) حفظ می‌شود.
      _recalculateAllUnitPrices();
      // invalidate inline price list cache if currency changed
      _inlinePriceList = null;
    }

    // اگر والد پس از لود اولیه، ردیف‌های اولیه را فراهم کرد و جدول خالی است، آن‌ها را ست کن
    // یا اگر تعداد ردیف‌های initialRows بیشتر از ردیف‌های فعلی است (ردیف‌های جدید اضافه شده)
    if (widget.initialRows != null && widget.initialRows!.isNotEmpty) {
      if (_rows.isEmpty) {
        _invoiceLineAttrsLog('didUpdateWidget: merge initialRows (was empty) count=${widget.initialRows!.length}');
        // اگر جدول خالی است، همه ردیف‌ها را اضافه کن
        _disposeAllFocusNodes();
        _rows.clear();
        _rows.addAll(widget.initialRows!);
        for (int i = 0; i < _rows.length; i++) {
          _ensureFocusNodesForLine(_rows[i].lineKey);
        }
        _loadProductInfosForInitialRows();
        _notify();
      } else if (widget.initialRows!.length > _rows.length ||
          widget.initialRows!.any(
            (incoming) =>
                incoming.extraInfo?['_local_resolve_unit_price'] == true &&
                !_rows.any((current) => current.lineKey == incoming.lineKey),
          )) {
        _invoiceLineAttrsLog(
          'didUpdateWidget: replace rows initial=${widget.initialRows!.length} current=${_rows.length}',
        );
        // اگر ردیف‌های جدید اضافه شده، همه ردیف‌ها را جایگزین کن
        // (کاربر می‌تواند بعداً ردیف‌ها را ویرایش کند)
        _disposeAllFocusNodes();
        _rows.clear();
        _rows.addAll(widget.initialRows!);
        for (int i = 0; i < _rows.length; i++) {
          _ensureFocusNodesForLine(_rows[i].lineKey);
        }
        _loadProductInfosForInitialRows();
        _notify();
      }
    }

    if (oldWidget.invoiceType != widget.invoiceType) {
      if (_applyInvoiceTypeDescriptionAdjustments()) {
        setState(() {});
        _syncAllDescriptionControllersFromRows();
        _notify();
      }
    }
  }

  // لیست قیمت سراسری حذف شده است؛ انتخاب قیمت از داخل سلول انجام می‌شود

  Future<void> _recalculateAllUnitPrices() async {
    // فقط ردیف‌هایی که منبع‌شان لیست قیمت یا قیمت پایه است؛ فی دستی دست‌نخورده می‌ماند.
    for (int i = 0; i < _rows.length; i++) {
      final it = _rows[i];
      if (it.unitPriceSource == 'manual') continue;
      final updated = await _resolveUnitPrice(it, preferManual: false);
      if (!mounted) return;
      setState(() => _rows[i] = updated);
    }
    _notify();
  }

  Future<InvoiceLineItem> _resolveUnitPrice(InvoiceLineItem item, {bool preferManual = true}) async {
    // اگر کاربر دستی وارد کرده، همان را نگه داریم (در مدل جدید، فیلد همیشه قابل ویرایش است)
    if (preferManual && _allowManualInvoiceUnitPrice && item.unitPriceSource == 'manual') return item;

    // تلاش بر اساس لیست قیمت (در مدل جدید از انتخاب داخل سلول استفاده می‌کنیم،
    // این تابع همچنان fallback قیمت پایه را فراهم می‌کند.)
    final currencyId = widget.selectedCurrencyId;
    final pl = _inlinePriceList; // اگر از پیکر انتخاب قیمت ست شده باشد
    if (pl != null && currencyId != null && item.productId != null) {
      try {
        final items = await _priceListService.listItems(
          businessId: widget.businessId,
          priceListId: (pl['id'] as int),
          productId: item.productId,
          currencyId: currencyId,
        );
        num? priceOnMainUnit;
        for (final pi in items) {
          final unitId = pi['unit_id'] as int?; // ممکن است null باشد (یعنی بر واحد اصلی)
          final price = (pi['price'] as num?) ?? 0;
          if (unitId == null) {
            // قیمت بر اساس واحد اصلی
            priceOnMainUnit = price;
          }
        }
        if (priceOnMainUnit != null) {
          // تبدیل به واحد انتخابی
          final converted = _convertFromMain(priceOnMainUnit, item);
          return item.copyWith(unitPriceSource: 'priceList', unitPrice: converted);
        }
      } catch (_) {
        // ignore
      }
    }

    // اگر ارز فاکتور با ارز قیمت ارزی کالا یکی باشد، قیمت ارزی را اولویت بده
    final fxPrice = _fxPriceOfProduct(item, widget.selectedCurrencyId);
    if (fxPrice != null) {
      final converted = _convertFromMain(fxPrice, item);
      return item.copyWith(unitPriceSource: 'base', unitPrice: converted);
    }

    // قیمت پایه معمولاً به ارز پایه کسب‌وکار است؛ در فاکتور ارزی بدون قیمت FX صفر بگذار
    if (_invoiceUsesForeignCurrency) {
      return item.copyWith(unitPriceSource: 'base', unitPrice: 0);
    }

    // fallback: قیمت پایه محصول بر اساس نوع فاکتور (فرض: روی واحد اصلی؛ معمولاً ارز پایه/ریال)
    final basePrice = _basePriceOfProduct(item);
    final converted = _convertFromMain(basePrice, item);
    return item.copyWith(unitPriceSource: 'base', unitPrice: converted);
  }

  bool get _invoiceUsesForeignCurrency {
    final selected = widget.selectedCurrencyId;
    final def = widget.defaultCurrencyId;
    if (selected == null || def == null) return false;
    return selected != def;
  }

  /// قیمت ارزی تعریف‌شده روی کالا، فقط وقتی ارز فاکتور با ارز قیمت ارزی کالا یکی باشد.
  num? _fxPriceOfProduct(InvoiceLineItem item, int? invoiceCurrencyId) {
    if (invoiceCurrencyId == null) return null;

    int? fxCurrencyId = item.priceFxCurrencyId;
    num? salesFx = item.salesPriceFxMainUnit;
    num? purchaseFx = item.purchasePriceFxMainUnit;

    // اگر روی ردیف نبود، از کش کالا بخوان (مثلاً ردیف‌های لودشده در ویرایش)
    if (fxCurrencyId == null && item.productId != null) {
      final p = _productCache[item.productId!];
      if (p != null) {
        fxCurrencyId = _toInt(p['price_fx_currency_id']);
        if (p['sales_price_fx'] != null) salesFx = _toNum(p['sales_price_fx']);
        if (p['purchase_price_fx'] != null) purchaseFx = _toNum(p['purchase_price_fx']);
      }
    }

    if (fxCurrencyId == null || fxCurrencyId != invoiceCurrencyId) return null;
    if (widget.invoiceType == 'purchase' || widget.invoiceType == 'purchase_return') {
      return purchaseFx;
    }
    return salesFx;
  }

  num _basePriceOfProduct(InvoiceLineItem item) {
    // انتخاب قیمت پایه متناسب با نوع فاکتور: فروش/خرید
    // قیمت‌های پایه فرضاً بر واحد اصلی هستند
    if (widget.invoiceType == 'purchase' || widget.invoiceType == 'purchase_return') {
      final fromItem = item.basePurchasePriceMainUnit;
      if (fromItem != null) return fromItem;
      final pid = item.productId;
      if (pid != null) {
        final p = _productCache[pid];
        if (p != null && p['base_purchase_price'] != null) {
          return _toNum(p['base_purchase_price']);
        }
      }
      return 0;
    }
    final fromItem = item.baseSalesPriceMainUnit;
    if (fromItem != null) return fromItem;
    final pid = item.productId;
    if (pid != null) {
      final p = _productCache[pid];
      if (p != null && p['base_sales_price'] != null) {
        return _toNum(p['base_sales_price']);
      }
    }
    return 0;
  }

  String? _noteForInvoiceType(String invoiceType, {String? salesNote, String? purchaseNote}) {
    final trimmedSales = salesNote?.trim();
    final trimmedPurchase = purchaseNote?.trim();
    if (invoiceType == 'purchase' || invoiceType == 'purchase_return') {
      return (trimmedPurchase != null && trimmedPurchase.isNotEmpty) ? trimmedPurchase : null;
    }
    return (trimmedSales != null && trimmedSales.isNotEmpty) ? trimmedSales : null;
  }

  /// اگر یادداشت فروش/خرید (متناسب با نوع فاکتور) خالی باشد، از [productDescription] تعریف کالا استفاده می‌شود.
  String? _autoDescriptionForProductLine(
    String invoiceType, {
    String? salesNote,
    String? purchaseNote,
    String? productDescription,
  }) {
    final note = _noteForInvoiceType(
      invoiceType,
      salesNote: salesNote,
      purchaseNote: purchaseNote,
    );
    if (note != null) return note;
    return _cleanNote(productDescription);
  }

  String? _cleanNote(dynamic value) {
    if (value == null) return null;
    final text = value.toString().trim();
    return text.isEmpty ? null : text;
  }

  bool _shouldReplaceDescription(String? current, String? previousAuto) {
    final trimmed = current?.trim() ?? '';
    if (trimmed.isEmpty) return true;
    if (previousAuto == null || previousAuto.isEmpty) return false;
    return trimmed == previousAuto;
  }

  /// کلید [TextFormField] شرح: بدون اتکا به متن در حال تایپ (تا فوکوس و متن از بین نرود).
  /// با تغییر کالا یا مقدار خودکار [extraInfo._local_auto_description] دوباره ساخته می‌شود تا [initialValue] اعمال گردد.
  Key _lineDescriptionFormKey(InvoiceLineItem item) {
    final auto = item.extraInfo?['_local_auto_description']?.toString() ?? '';
    return ValueKey<Object>('line_desc_${item.lineKey}_p${item.productId}_a$auto');
  }

  Map<String, dynamic> _mergeExtraInfoWithNotes(
    InvoiceLineItem item, {
    String? salesNote,
    String? purchaseNote,
    String? productDescription,
  }) {
    final metadata = Map<String, dynamic>.from(item.extraInfo ?? const {});
    if (salesNote != null) {
      metadata['_local_sales_note'] = salesNote;
    } else {
      metadata.remove('_local_sales_note');
    }
    if (purchaseNote != null) {
      metadata['_local_purchase_note'] = purchaseNote;
    } else {
      metadata.remove('_local_purchase_note');
    }
    if (productDescription != null) {
      metadata['_local_product_description'] = productDescription;
    } else {
      metadata.remove('_local_product_description');
    }
    return metadata;
  }

  bool _applyInvoiceTypeDescriptionAdjustments() {
    bool changed = false;
    for (var i = 0; i < _rows.length; i++) {
      final item = _rows[i];
      final metadata = Map<String, dynamic>.from(item.extraInfo ?? const {});
      final salesNote = _cleanNote(metadata['_local_sales_note']);
      final purchaseNote = _cleanNote(metadata['_local_purchase_note']);
      final storedProductDesc = _cleanNote(metadata['_local_product_description']);
      final pid = item.productId;
      final cachedDesc = pid != null ? _cleanNote(_productCache[pid]?['description']) : null;
      final productDesc = storedProductDesc ?? cachedDesc;
      final previousAuto = metadata['_local_auto_description']?.toString();
      final newAuto = _autoDescriptionForProductLine(
        widget.invoiceType,
        salesNote: salesNote,
        purchaseNote: purchaseNote,
        productDescription: productDesc,
      );

      bool metadataChanged = false;
      if (newAuto?.isNotEmpty == true) {
        if (previousAuto != newAuto) {
          metadata['_local_auto_description'] = newAuto;
          metadataChanged = true;
        }
      } else if (previousAuto != null) {
        metadata.remove('_local_auto_description');
        metadataChanged = true;
      }

      final currentDesc = item.description?.trim() ?? '';
      final shouldReplace = _shouldReplaceDescription(currentDesc, previousAuto);
      InvoiceLineItem updated = item;
      if (shouldReplace && currentDesc != (newAuto ?? '')) {
        updated = updated.copyWith(description: newAuto ?? '');
        changed = true;
      }
      if (metadataChanged) {
        final cleaned = metadata.isEmpty ? null : metadata;
        updated = updated.copyWith(extraInfo: cleaned);
        changed = true;
      }
      if (!identical(updated, item)) {
        _rows[i] = updated;
      }
    }
    return changed;
  }

  num _convertFromMain(num priceOnMainUnit, InvoiceLineItem item) {
    final rawFactor = item.unitConversionFactor;
    final factor = (rawFactor == null || rawFactor <= 0) ? 1 : rawFactor;
    final isMainSelected = (item.selectedUnit == item.mainUnit) || (item.selectedUnit == null);
    if (isMainSelected) {
      return priceOnMainUnit;
    }
    // قرارداد: 1 main = factor × secondary؛ پس قیمت هر secondary برابر main / factor است.
    return priceOnMainUnit / factor;
  }

  num _defaultTaxRateFromProduct(Map<String, dynamic> p) {
    if (widget.invoiceType == 'purchase' || widget.invoiceType == 'purchase_return') {
      // برای فاکتور خرید و برگشت از خرید: از نرخ مالیات خرید استفاده کن
      final isTaxable = p['is_purchase_taxable'] == true;
      if (!isTaxable) return 0;
      
      final v = p['purchase_tax_rate'];
      final rate = _toNum(v);
      if (rate > 0) return rate;
      // اگر محصول نرخ مالیات خرید نداشته باشد، از نرخ پیش‌فرض استفاده کن
      return _getDefaultTaxRateForInvoiceType();
    }
    
    // برای فاکتور فروش و برگشت از فروش: از نرخ مالیات فروش استفاده کن
    final isTaxable = p['is_sales_taxable'] == true;
    if (!isTaxable) return 0;
    
    final v = p['sales_tax_rate'];
    final rate = _toNum(v);
    if (rate > 0) return rate;
    // اگر محصول نرخ مالیات فروش نداشته باشد، از نرخ پیش‌فرض استفاده کن
    return _getDefaultTaxRateForInvoiceType();
  }

  num _getDefaultTaxRateForInvoiceType() {
    // نرخ پیش‌فرض مالیات بر اساس نوع فاکتور
    switch (widget.invoiceType) {
      case 'sales':
      case 'sales_return':
        return 9; // نرخ پیش‌فرض مالیات بر ارزش افزوده فروش (برای فروش و برگشت از فروش)
      case 'purchase':
      case 'purchase_return':
        return 9; // نرخ پیش‌فرض مالیات بر ارزش افزوده خرید (برای خرید و برگشت از خرید)
      default:
        return 0; // سایر انواع فاکتور بدون مالیات
    }
  }

  String _unitTitle(InvoiceLineItem item, String? unit) {
    if (unit == null) return '';
    return unit;
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final isMobile = ResponsiveHelper.isMobile(context);
    return Stack(
      clipBehavior: Clip.none,
      children: [
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (!isMobile && widget.lineAddRowShortcutsLayerActive)
              Align(
                alignment: AlignmentDirectional.centerEnd,
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Text(
                          t.invoiceLineItemsAddRowKeyboardHint,
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: colorScheme.onSurfaceVariant,
                          ),
                          textAlign: TextAlign.end,
                        ),
                      ),
                      PopupMenuButton<String>(
                        tooltip: t.invoiceLineItemsQuickShortcutMenuTooltip,
                        icon: Icon(
                          Icons.keyboard_outlined,
                          size: 20,
                          color: colorScheme.onSurfaceVariant,
                        ),
                        padding: EdgeInsets.zero,
                        constraints: const BoxConstraints(minWidth: 36, minHeight: 36),
                        onSelected: (v) async {
                          await InvoiceLinePreferences.setSecondaryAddRowShortcut(v);
                          if (mounted) {
                            setState(() => _secondaryAddRowShortcut = v);
                          }
                        },
                        itemBuilder: (ctx) => [
                          CheckedPopupMenuItem<String>(
                            value: 'f2',
                            checked: _secondaryAddRowShortcut == 'f2',
                            child: Text(t.invoiceLineItemsShortcutOptionF2),
                          ),
                          CheckedPopupMenuItem<String>(
                            value: 'ctrl_shift_n',
                            checked: _secondaryAddRowShortcut == 'ctrl_shift_n',
                            child: Text(t.invoiceLineItemsShortcutOptionCtrlShiftN),
                          ),
                          CheckedPopupMenuItem<String>(
                            value: 'none',
                            checked: _secondaryAddRowShortcut == 'none',
                            child: Text(t.invoiceLineItemsShortcutOptionNone),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            Container(
              decoration: BoxDecoration(
                border: Border.all(color: colorScheme.outline.withValues(alpha: 0.5)),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Column(
                children: [
                  // هدر ستون‌ها فقط برای دسکتاپ؛ در موبایل هر فیلد در کارت برچسب دارد
                  if (!isMobile) ...[
                    _buildHeader(context),
                    const Divider(height: 1),
                  ],
                  if (_rows.isEmpty)
                    Padding(
                      padding: const EdgeInsets.all(16),
                      child: Text(
                        t.noRowsAdded,
                        style: theme.textTheme.bodyMedium?.copyWith(color: colorScheme.onSurfaceVariant),
                      ),
                    )
                  else
                    _buildRowsList(context),
                ],
              ),
            ),
            // فضای خالی برای دکمه شناور (فقط زمانی که خطوط وجود دارند)
            if (_rows.isNotEmpty) const SizedBox(height: 80),
          ],
        ),
        // دکمه شناور در پایین (فقط زمانی که خطوط وجود دارند)
        if (_rows.isNotEmpty)
          Positioned(
            bottom: 0,
            right: 0,
            child: Padding(
              padding: const EdgeInsets.all(16.0),
              child: _buildAddRowsButton(context, compact: true),
            ),
          )
        else
          // اگر خطوطی وجود ندارد، دکمه را در بالای جدول نمایش بده
          Positioned(
            top: 0,
            right: 0,
            child: Padding(
              padding: const EdgeInsets.only(top: 0, right: 0),
              child: _buildAddRowsButton(context, compact: false),
            ),
          ),
      ],
    );
  }

  Widget _buildHeader(BuildContext context) {
    final style = Theme.of(context).textTheme.labelLarge;
    final t = AppLocalizations.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
      child: Row(
        children: [
          _h('#', 36, style),
          Expanded(
            flex: 4,
            child: Tooltip(
              message: t.productsAndServices,
              child: Text(t.productsAndServices, style: style),
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            flex: 2,
            child: Tooltip(
              message: t.quantityUnit,
              child: Text(t.quantityUnit, style: style),
            ),
          ),
          const SizedBox(width: 8),
          if (widget.postInventory)
            Expanded(
              flex: 2,
              child: Tooltip(
                message: t.warehouse,
                child: Text(t.warehouse, style: style),
              ),
            ),
          const SizedBox(width: 8),
          Expanded(
            flex: 3,
            child: Tooltip(
              message: t.unitPrice,
              child: Text(t.unitPrice, style: style),
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            flex: 2,
            child: Align(
              alignment: Alignment.centerRight,
              child: Tooltip(
                message: t.totalAmount,
                child: Text(t.totalAmount, style: style, textAlign: TextAlign.end),
              ),
            ),
          ),
          const SizedBox(width: 8),
          const SizedBox(width: 40),
        ],
      ),
    );
  }

  Widget _h(String text, double width, TextStyle? style, {bool alignEnd = false}) {
    return SizedBox(
      width: width,
      child: Tooltip(
        message: text,
        child: Text(text, style: style, textAlign: alignEnd ? TextAlign.end : TextAlign.start),
      ),
    );
  }
  
  /// ساخت لیست ردیف‌ها با قابلیت drag & drop
  Widget _buildRowsList(BuildContext context) {
    final isMobile = ResponsiveHelper.isMobile(context);
    if (widget.postInventory) {
      _warehouseItemsFuture ??= _warehouseService.listWarehouses(businessId: widget.businessId);
    }
    
    // استفاده از ReorderableListView برای هر دو حالت
    return ReorderableListView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      onReorder: _reorderRows,
      itemCount: _rows.length,
      itemBuilder: (context, index) {
        final item = _rows[index];
        return isMobile
            ? _buildMobileRow(context, index, item)
            : _buildDesktopRow(context, index, item);
      },
    );
  }
  
  /// ساخت ردیف برای موبایل (با Card)
  Widget _buildMobileRow(BuildContext context, int index, InvoiceLineItem item) {
    final theme = Theme.of(context);
    final t = AppLocalizations.of(context);
    final fieldHeight = _getFieldHeight(context);
    _ensureFocusNodesForLine(item.lineKey);
    
    return Card(
      key: ValueKey(item.lineKey),
      elevation: 2,
      margin: const EdgeInsets.only(bottom: 12, left: 8, right: 8),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // هدر ردیف: عنوان در Expanded تا دکمه‌ها در یک خط بمانند (بدون رفتن زیر فیلد بعدی)
            Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Icon(
                  Icons.drag_handle,
                  size: 22,
                  color: theme.colorScheme.onSurfaceVariant,
                ),
                SizedBox(width: 6),
                Expanded(
                  child: Text(
                    AppLocalizations.of(context).bomRowP0('${index + 1}'),
                    style: theme.textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: AlignmentDirectional.centerEnd,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (index > 0)
                        IconButton(
                          icon: Icon(Icons.keyboard_arrow_up),
                          onPressed: () => _reorderRows(index, index - 1),
                          tooltip: AppLocalizations.of(context).lineItmMoveUp,
                          iconSize: 20,
                          padding: EdgeInsets.zero,
                          constraints: const BoxConstraints(
                            minWidth: 36,
                            minHeight: 36,
                          ),
                          style: IconButton.styleFrom(
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                            visualDensity: VisualDensity.compact,
                          ),
                        ),
                      if (index < _rows.length - 1)
                        IconButton(
                          icon: const Icon(Icons.keyboard_arrow_down),
                          onPressed: () => _reorderRows(index, index + 1),
                          tooltip: AppLocalizations.of(context).lineItmMoveDown,
                          iconSize: 20,
                          padding: EdgeInsets.zero,
                          constraints: const BoxConstraints(
                            minWidth: 36,
                            minHeight: 36,
                          ),
                          style: IconButton.styleFrom(
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                            visualDensity: VisualDensity.compact,
                          ),
                        ),
                      IconButton(
                        icon: const Icon(Icons.delete_outline),
                        onPressed: () => _removeRow(index),
                        tooltip: AppLocalizations.of(context).reportTemplateDelete,
                        iconSize: 20,
                        color: SemanticColorResolver.negative(context),
                        padding: EdgeInsets.zero,
                        constraints: const BoxConstraints(
                          minWidth: 36,
                          minHeight: 36,
                        ),
                        style: IconButton.styleFrom(
                          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          visualDensity: VisualDensity.compact,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const Divider(height: 24),
            // کالا/خدمت
            Text(
              t.productsAndServices,
              style: theme.textTheme.labelMedium,
            ),
            const SizedBox(height: 4),
            SizedBox(
              height: fieldHeight,
              child: ProductComboboxWidget(
                businessId: widget.businessId,
                authStore: widget.authStore,
                loadPickerDataOnInit: false,
                selectedProduct: item.productId != null
                    ? {
                        'id': item.productId,
                        'code': item.productCode,
                        'name': item.productName,
                        'main_unit': item.mainUnit,
                        'secondary_unit': item.secondaryUnit,
                        'unit_conversion_factor': item.unitConversionFactor,
                      }
                    : null,
                onChanged: (p) async {
                  await _handleProductChange(index, item, p);
                  // فقط پس از انتخاب قطعی کالا (نه هنگام onChanged(null) برای جستجو/ویرایش متن)
                  if (p != null) {
                    WidgetsBinding.instance.addPostFrameCallback((_) {
                      final nodes = _focusNodesForLine(item.lineKey);
                      if (nodes != null && mounted) {
                        nodes['quantity']?.requestFocus();
                      }
                    });
                  }
                },
              ),
            ),
            const SizedBox(height: 12),
            // تعداد و واحد
            Row(
              children: [
                Expanded(
                  flex: 2,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        t.quantityUnit,
                        style: theme.textTheme.labelMedium,
                      ),
                      const SizedBox(height: 4),
                      SizedBox(
                        height: fieldHeight,
                        child: _buildQuantityWithUnitField(
                          item,
                          (qty) {
                            _updateRow(index, item.copyWith(quantity: qty));
                          },
                          (unit) async {
                            final changed = item.copyWith(selectedUnit: unit);
                            final priced = await _resolveUnitPrice(changed, preferManual: item.unitPriceSource == 'manual' && _allowManualInvoiceUnitPrice);
                            setState(() => _rows[index] = priced);
                            _syncDescriptionControllerFromModel(priced.lineKey, priced.description);
                            _notify();
                          },
                          focusNode: _focusNodesForLine(item.lineKey)?['quantity'],
                          onFieldSubmitted: () => _moveToNextField(index, 'quantity'),
                        ),
                      ),
                    ],
                  ),
                ),
                if (widget.postInventory && !item.isFixedAssetCapital) ...[
                  const SizedBox(width: 12),
                  Expanded(
                    flex: 2,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          t.warehouse,
                          style: theme.textTheme.labelMedium,
                        ),
                        const SizedBox(height: 4),
                        WarehouseComboboxWidget(
                          key: ValueKey('inv_wh_${item.lineKey}_${item.productId}_${item.trackInventory}'),
                          businessId: widget.businessId,
                          warehousesFuture: _warehouseItemsFuture,
                          selectedWarehouseId: item.warehouseId,
                          onChanged: (wid) {
                            _updateRow(index, item.copyWith(warehouseId: wid));
                          },
                          label: AppLocalizations.of(context).advancedProductionColWarehouse,
                          hintText: AppLocalizations.of(context).workflowConfigSelectWarehouse,
                          isRequired: item.trackInventory && !item.isFixedAssetCapital,
                          height: fieldHeight,
                          selectDefaultWhenUnset: item.trackInventory && !item.isFixedAssetCapital,
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 12),
            // قیمت واحد
            Text(
              t.unitPrice,
              style: theme.textTheme.labelMedium,
            ),
            const SizedBox(height: 4),
            SizedBox(
              height: fieldHeight,
              // راهنمای فیلد روی آیکون لیست / Semantics است؛ Tooltip بیرونی با
              // AmountFieldWordsTooltip داخل سلول تداخل می‌کرد.
              child: _UnitPriceCell(
                businessId: widget.businessId,
                invoiceType: widget.invoiceType,
                currencyId: widget.selectedCurrencyId,
                currencyDecimalPlaces: widget.currencyDecimalPlaces,
                currencyUnitLabel: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
                item: item,
                allowManualUnitPriceEdit: _allowManualInvoiceUnitPrice,
                onChanged: (src, price) {
                  final validatedPrice = price < 0 ? 0 : price;
                  _updateRow(index, item.copyWith(unitPriceSource: src, unitPrice: validatedPrice));
                },
                resolver: () => _resolveUnitPrice(item, preferManual: _allowManualInvoiceUnitPrice),
                unitTitleResolver: (u) => _unitTitle(item, u),
                focusNode: _focusNodesForLine(item.lineKey)?['unitPrice'],
                onFieldSubmitted: () => _moveToNextField(index, 'unitPrice'),
              ),
            ),
            const SizedBox(height: 12),
            // مبلغ کل
            Container(
              padding: _getFieldPadding(context),
              decoration: BoxDecoration(
                border: Border.all(color: theme.colorScheme.outline.withValues(alpha: 0.3)),
                borderRadius: BorderRadius.circular(4),
                color: theme.colorScheme.surfaceContainerHighest,
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    t.totalAmount,
                    style: theme.textTheme.labelMedium,
                  ),
                  Text(
                    formatWithThousands(item.total, decimalPlaces: widget.currencyDecimalPlaces),
                    style: theme.textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            // شرح
            Text(
              t.lineDescription,
              style: theme.textTheme.labelMedium,
            ),
            const SizedBox(height: 4),
            FrequentDescriptionTextField(
              key: _lineDescriptionFormKey(item),
              businessId: widget.businessId,
              scope: FrequentDescriptionScope.invoiceLine,
              controller: _descriptionControllerForLine(item),
              focusNode: _focusNodesForLine(item.lineKey)?['description'],
              onChanged: (v) {
                _updateRow(index, item.copyWith(description: v));
              },
              onSubmitted: (_) => _moveToNextField(index, 'description'),
              decoration: InputDecoration(
                border: const OutlineInputBorder(),
                contentPadding: _getFieldPadding(context),
                hintText: t.descriptionOptional,
              ),
            ),
            const SizedBox(height: 12),
            // تخفیف: در موبایل تمام عرض (جدا از مالیات)
            Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  t.discountTypeAndValue,
                  style: theme.textTheme.labelMedium,
                ),
                const SizedBox(height: 4),
                SizedBox(
                  height: fieldHeight,
                  child: _DiscountCell(
                    currencyDecimalPlaces: widget.currencyDecimalPlaces,
                    currencyUnitLabel: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
                    value: item.discountValue,
                    type: item.discountType,
                    onChanged: (type, value) {
                      _updateRow(index, item.copyWith(discountType: type, discountValue: value));
                    },
                    focusNode: _focusNodesForLine(item.lineKey)?['discount'],
                    onFieldSubmitted: () => _moveToNextField(index, 'discount'),
                  ),
                ),
                const SizedBox(height: 12),
                _TaxCell(
                  currencyDecimalPlaces: widget.currencyDecimalPlaces,
                  currencyUnitLabel: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
                  rate: item.taxRate,
                  taxAmount: item.taxAmount,
                  onRateChanged: (r) {
                    _updateRow(index, item.copyWith(taxRate: r));
                  },
                  focusNode: _focusNodesForLine(item.lineKey)?['tax'],
                  onFieldSubmitted: () => _moveToNextField(index, 'tax'),
                ),
              ],
            ),
            // سطر سوم: نمایش instance های انتخاب شده (فقط برای کالاهای یونیک)
            if (_shouldShowVariantPicker(item)) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Colors.indigo.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: Colors.indigo.withValues(alpha: 0.3)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.tune, size: 20, color: Colors.indigo),
                    const SizedBox(width: 8),
                    Expanded(child: Text(_variantAllocationsSummary(item))),
                    TextButton.icon(
                      onPressed: () => _selectVariantAllocations(index, item),
                      icon: const Icon(Icons.arrow_forward, size: 18),
                      label: Text(AppLocalizations.of(context).productVariantSelectCombination),
                    ),
                  ],
                ),
              ),
            ],
            if (_shouldShowLotPicker(item)) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Colors.teal.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: Colors.teal.withValues(alpha: 0.3)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.event, size: 20, color: Colors.teal),
                    const SizedBox(width: 8),
                    Expanded(child: Text(_lotAllocationsSummary(item))),
                    TextButton.icon(
                      onPressed: () => _selectLotAllocations(index, item),
                      icon: const Icon(Icons.arrow_forward, size: 18),
                      label: Text(AppLocalizations.of(context).lotAndDates),
                    ),
                  ],
                ),
              ),
            ],
            if (_shouldShowInstanceSelector(item)) ...[
              SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.info(context).withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: SemanticColorResolver.info(context).withValues(alpha: 0.35)!),
                ),
                child: Row(
                  children: [
                    Icon(Icons.qr_code_scanner, size: 20, color: SemanticColorResolver.info(context)),
                    SizedBox(width: 8),
                    Expanded(
                      child: item.selectedInstanceIds != null && item.selectedInstanceIds!.isNotEmpty
                          ? Text(
                              AppLocalizations.of(context).lineItmP0UniqueItemsSelected('${item.selectedInstanceIds!.length}'),
                              style: TextStyle(
                                fontSize: 14,
                                color: SemanticColorResolver.info(context),
                                fontWeight: FontWeight.w500,
                              ),
                            )
                          : Text(
                              AppLocalizations.of(context).lineItmClickToSelectUniqueItems,
                              style: TextStyle(
                                fontSize: 14,
                                color: SemanticColorResolver.info(context),
                                fontStyle: FontStyle.italic,
                              ),
                            ),
                    ),
                    TextButton.icon(
                      onPressed: () => _selectUniqueProductInstances(index, item),
                      icon: const Icon(Icons.arrow_forward, size: 18),
                      label: Text(
                        item.selectedInstanceIds != null && item.selectedInstanceIds!.isNotEmpty
                            ? AppLocalizations.of(context).reportTemplateEdit
                            : AppLocalizations.of(context).loanFacilityFieldContractDateHint,
                      ),
                    ),
                  ],
                ),
              ),
            ],
            if (_shouldShowLineAttributesButton(item, rowIndex: index)) ...[
              const SizedBox(height: 12),
              _lineAttributesRow(context, index, item),
            ],
            if (_isPurchaseInvoice && _fixedAssetsPluginActive) ...[
              const SizedBox(height: 12),
              _buildFixedAssetCapitalControls(index, item),
            ],
          ],
        ),
      ),
    );
  }
  
  /// ساخت ردیف برای دسکتاپ
  Widget _buildDesktopRow(BuildContext context, int index, InvoiceLineItem item) {
    final theme = Theme.of(context);
    final t = AppLocalizations.of(context);
    final fieldHeight = _getFieldHeight(context);
    _ensureFocusNodesForLine(item.lineKey);
    
    return Container(
      key: ValueKey(item.lineKey),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
      child: Column(
        children: [
          // سطر اول: شماره، کالا/خدمت، تعداد+واحد، انبار، قیمت واحد، مبلغ کل، عملیات
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Drag handle و شماره
              SizedBox(
                width: 48,
                child: Row(
                  children: [
                    Icon(Icons.drag_handle, size: 20, color: theme.colorScheme.onSurfaceVariant),
                    const SizedBox(width: 4),
                    Text('${index + 1}', style: theme.textTheme.bodyMedium),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              // کالا/خدمت
              Expanded(
                flex: 4,
                child: SizedBox(
                  height: fieldHeight,
                  child: ProductComboboxWidget(
                    businessId: widget.businessId,
                    authStore: widget.authStore,
                    loadPickerDataOnInit: false,
                    selectedProduct: item.productId != null
                        ? {
                            'id': item.productId,
                            'code': item.productCode,
                            'name': item.productName,
                            'main_unit': item.mainUnit,
                            'secondary_unit': item.secondaryUnit,
                            'unit_conversion_factor': item.unitConversionFactor,
                          }
                        : null,
                    onChanged: (p) async {
                      await _handleProductChange(index, item, p);
                      if (p != null) {
                        WidgetsBinding.instance.addPostFrameCallback((_) {
                          final nodes = _focusNodesForLine(item.lineKey);
                          if (nodes != null && mounted) {
                            nodes['quantity']?.requestFocus();
                          }
                        });
                      }
                    },
                  ),
                ),
              ),
              const SizedBox(width: 8),
              // تعداد+واحد
              Expanded(
                flex: 2,
                child: SizedBox(
                  height: fieldHeight,
                  child: _buildQuantityWithUnitField(
                    item,
                    (qty) {
                      _updateRow(index, item.copyWith(quantity: qty));
                    },
                    (unit) async {
                      final changed = item.copyWith(selectedUnit: unit);
                      final priced = await _resolveUnitPrice(changed, preferManual: item.unitPriceSource == 'manual' && _allowManualInvoiceUnitPrice);
                      setState(() => _rows[index] = priced);
                      _syncDescriptionControllerFromModel(priced.lineKey, priced.description);
                      _notify();
                    },
                    focusNode: _focusNodesForLine(item.lineKey)?['quantity'],
                    onFieldSubmitted: () => _moveToNextField(index, 'quantity'),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              // انبار
              if (widget.postInventory && !item.isFixedAssetCapital)
                Expanded(
                  flex: 2,
                  child: WarehouseComboboxWidget(
                    key: ValueKey('inv_wh_${item.lineKey}_${item.productId}_${item.trackInventory}'),
                    businessId: widget.businessId,
                    warehousesFuture: _warehouseItemsFuture,
                    selectedWarehouseId: item.warehouseId,
                    onChanged: (wid) {
                      _updateRow(index, item.copyWith(warehouseId: wid));
                    },
                    label: AppLocalizations.of(context).advancedProductionColWarehouse,
                    hintText: AppLocalizations.of(context).workflowConfigSelectWarehouse,
                    isRequired: item.trackInventory && !item.isFixedAssetCapital,
                    height: fieldHeight,
                    selectDefaultWhenUnset: item.trackInventory && !item.isFixedAssetCapital,
                  ),
                ),
              if (widget.postInventory) const SizedBox(width: 8),
              // قیمت واحد
              Expanded(
                flex: 3,
                child: SizedBox(
                  height: fieldHeight,
                  // راهنمای فیلد روی آیکون لیست / Semantics است؛ Tooltip بیرونی با
                  // AmountFieldWordsTooltip داخل سلول تداخل می‌کرد.
                  child: _UnitPriceCell(
                    businessId: widget.businessId,
                    invoiceType: widget.invoiceType,
                    currencyId: widget.selectedCurrencyId,
                    currencyDecimalPlaces: widget.currencyDecimalPlaces,
                    currencyUnitLabel: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
                    item: item,
                    allowManualUnitPriceEdit: _allowManualInvoiceUnitPrice,
                    onChanged: (src, price) {
                      final validatedPrice = price < 0 ? 0 : price;
                      _updateRow(index, item.copyWith(unitPriceSource: src, unitPrice: validatedPrice));
                    },
                    resolver: () => _resolveUnitPrice(item, preferManual: _allowManualInvoiceUnitPrice),
                    unitTitleResolver: (u) => _unitTitle(item, u),
                    focusNode: _focusNodesForLine(item.lineKey)?['unitPrice'],
                    onFieldSubmitted: () => _moveToNextField(index, 'unitPrice'),
                  ),
                ),
              ),
              SizedBox(width: 8),
              // مبلغ کل
              Expanded(
                flex: 2,
                child: SizedBox(
                  height: fieldHeight,
                  child: Tooltip(
                    message: t.lineTotalAmount,
                    child: InputDecorator(
                      decoration: InputDecoration(
                        border: const OutlineInputBorder(),
                        contentPadding: _getFieldPadding(context),
                      ),
                      child: Align(
                        alignment: Alignment.centerRight,
                        child: Text(
                          formatWithThousands(item.total, decimalPlaces: widget.currencyDecimalPlaces),
                          style: theme.textTheme.bodyMedium?.copyWith(
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              if (_isPurchaseInvoice && _fixedAssetsPluginActive)
                IconButton(
                  onPressed: () => _toggleFixedAssetCapital(index, item, !item.isFixedAssetCapital),
                  icon: Icon(
                    item.isFixedAssetCapital ? Icons.home_work : Icons.home_work_outlined,
                  ),
                  color: item.isFixedAssetCapital
                      ? Theme.of(context).colorScheme.primary
                      : Theme.of(context).colorScheme.onSurfaceVariant,
                  tooltip: t.invoiceLineFixedAsset,
                  iconSize: 24,
                ),
              // دکمه حذف
              IconButton(
                onPressed: () => _removeRow(index),
                icon: Icon(Icons.delete_outline),
                color: SemanticColorResolver.negative(context),
                tooltip: AppLocalizations.of(context).reportTemplateDelete,
                iconSize: 24,
              ),
            ],
          ),
          if (item.isFixedAssetCapital && _isPurchaseInvoice && _fixedAssetsPluginActive) ...[
            const SizedBox(height: 8),
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 56),
              child: DropdownButtonFormField<int>(
                value: _fixedAssetClassDropdownValue(item),
                decoration: InputDecoration(
                  labelText: t.fixedAssetsClass,
                  border: const OutlineInputBorder(),
                  isDense: true,
                ),
                items: _fixedAssetClassMenuItems(),
                onChanged: (id) => _setFixedAssetClass(index, item, id),
              ),
            ),
          ],
          const SizedBox(height: 8),
          // سطر دوم: شرح، تخفیف، مالیات
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(width: 48),
              // شرح
              Expanded(
                child: FrequentDescriptionTextField(
                  key: _lineDescriptionFormKey(item),
                  businessId: widget.businessId,
                  scope: FrequentDescriptionScope.invoiceLine,
                  controller: _descriptionControllerForLine(item),
                  focusNode: _focusNodesForLine(item.lineKey)?['description'],
                  onChanged: (v) {
                    _updateRow(index, item.copyWith(description: v));
                  },
                  onSubmitted: (_) => _moveToNextField(index, 'description'),
                  decoration: InputDecoration(
                    border: const OutlineInputBorder(),
                    contentPadding: _getFieldPadding(context),
                    hintText: t.descriptionOptional,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              // تخفیف
              SizedBox(
                width: 200,
                child: SizedBox(
                  height: fieldHeight,
                  child: _DiscountCell(
                    currencyDecimalPlaces: widget.currencyDecimalPlaces,
                    currencyUnitLabel: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
                    value: item.discountValue,
                    type: item.discountType,
                    onChanged: (type, value) {
                      _updateRow(index, item.copyWith(discountType: type, discountValue: value));
                    },
                    focusNode: _focusNodesForLine(item.lineKey)?['discount'],
                    onFieldSubmitted: () => _moveToNextField(index, 'discount'),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              // مالیات
              SizedBox(
                width: 200,
                child: SizedBox(
                  height: fieldHeight,
                  child: _TaxCell(
                    currencyDecimalPlaces: widget.currencyDecimalPlaces,
                    currencyUnitLabel: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
                    rate: item.taxRate,
                    taxAmount: item.taxAmount,
                    onRateChanged: (r) {
                      _updateRow(index, item.copyWith(taxRate: r));
                    },
                    focusNode: _focusNodesForLine(item.lineKey)?['tax'],
                    onFieldSubmitted: () => _moveToNextField(index, 'tax'),
                  ),
                ),
              ),
            ],
          ),
          // سطر سوم: نمایش instance های انتخاب شده (فقط برای کالاهای یونیک)
          if (_shouldShowVariantPicker(item)) ...[
            const SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(width: 48),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.indigo.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(4),
                      border: Border.all(color: Colors.indigo.withValues(alpha: 0.3)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.tune, size: 18, color: Colors.indigo),
                        const SizedBox(width: 8),
                        Expanded(child: Text(_variantAllocationsSummary(item))),
                        TextButton.icon(
                          onPressed: () => _selectVariantAllocations(index, item),
                          icon: const Icon(Icons.arrow_forward, size: 18),
                          label: Text(AppLocalizations.of(context).productVariantSelectCombination),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ],
          if (_shouldShowLotPicker(item)) ...[
            const SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(width: 48),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.teal.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(4),
                      border: Border.all(color: Colors.teal.withValues(alpha: 0.3)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.event, size: 18, color: Colors.teal),
                        const SizedBox(width: 8),
                        Expanded(child: Text(_lotAllocationsSummary(item))),
                        TextButton.icon(
                          onPressed: () => _selectLotAllocations(index, item),
                          icon: const Icon(Icons.arrow_forward, size: 18),
                          label: Text(AppLocalizations.of(context).lotAndDates),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ],
          if (_shouldShowInstanceSelector(item)) ...[
            SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(width: 48),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: SemanticColorResolver.info(context).withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(4),
                      border: Border.all(color: SemanticColorResolver.info(context).withValues(alpha: 0.35)!),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.qr_code_scanner, size: 18, color: SemanticColorResolver.info(context)),
                        SizedBox(width: 8),
                        Expanded(
                          child: item.selectedInstanceIds != null && item.selectedInstanceIds!.isNotEmpty
                              ? Text(
                                  AppLocalizations.of(context).lineItmP0UniqueItemsSelected('${item.selectedInstanceIds!.length}'),
                                  style: TextStyle(
                                    fontSize: 13,
                                    color: SemanticColorResolver.info(context),
                                    fontWeight: FontWeight.w500,
                                  ),
                                )
                              : Text(
                                  AppLocalizations.of(context).lineItmClickToSelectUniqueItems,
                                  style: TextStyle(
                                    fontSize: 13,
                                    color: SemanticColorResolver.info(context),
                                    fontStyle: FontStyle.italic,
                                  ),
                                ),
                        ),
                        TextButton.icon(
                          onPressed: () => _selectUniqueProductInstances(index, item),
                          icon: const Icon(Icons.arrow_forward, size: 18),
                          label: Text(
                            item.selectedInstanceIds != null && item.selectedInstanceIds!.isNotEmpty
                                ? AppLocalizations.of(context).reportTemplateEdit
                                : AppLocalizations.of(context).loanFacilityFieldContractDateHint,
                          ),
                          style: TextButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                            minimumSize: Size.zero,
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            if (_shouldShowLineAttributesButton(item, rowIndex: index)) ...[
              const SizedBox(height: 8),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const SizedBox(width: 48),
                  Expanded(child: _lineAttributesRow(context, index, item)),
                ],
              ),
            ],
          ],
        ],
      ),
    );
  }
  
  /// مدیریت تغییر کالا
  Future<void> _handleProductChange(int index, InvoiceLineItem item, Map<String, dynamic>? p) async {
    if (p == null) {
      setState(() {
        final cleanedExtra = Map<String, dynamic>.from(item.extraInfo ?? {});
        cleanedExtra.remove('line_custom_attributes');
        cleanedExtra.removeWhere((key, value) => key.toString().startsWith('_local_'));
        _rows[index] = item.copyWith(
          productId: null,
          productCode: null,
          productName: null,
          mainUnit: null,
          secondaryUnit: null,
          unitConversionFactor: null,
          selectedUnit: null,
          unitPriceSource: 'base',
          unitPrice: 0,
          salesPriceFxMainUnit: null,
          purchasePriceFxMainUnit: null,
          priceFxCurrencyId: null,
          extraInfo: cleanedExtra.isEmpty ? null : cleanedExtra,
        );
      });
      _notify();
      return;
    }
    
    final mainUnit = p['main_unit']?.toString();
    final secondaryUnit = p['secondary_unit']?.toString();
    final taxRate = _defaultTaxRateFromProduct(p);
    final defaultWarehouseId = _toInt(p['default_warehouse_id']);
    final salesNote = _cleanNote(p['base_sales_note']);
    final purchaseNote = _cleanNote(p['base_purchase_note']);
    final productDesc = _cleanNote(p['description']);
    final previousAuto = item.extraInfo?['_local_auto_description']?.toString();
    final autoDescription = _autoDescriptionForProductLine(
      widget.invoiceType,
      salesNote: salesNote,
      purchaseNote: purchaseNote,
      productDescription: productDesc,
    );
    final metadata = _mergeExtraInfoWithNotes(
      item,
      salesNote: salesNote,
      purchaseNote: purchaseNote,
      productDescription: productDesc,
    );
    if (autoDescription?.isNotEmpty == true) {
      metadata['_local_auto_description'] = autoDescription;
    } else {
      metadata.remove('_local_auto_description');
    }
    final shouldReplaceDescription = _shouldReplaceDescription(item.description, previousAuto);

    final productId = _toInt(p['id']);
    if (productId != null && productId != item.productId) {
      metadata.remove('line_custom_attributes');
    }

    // ذخیره اطلاعات کالا در cache برای بررسی یونیک بودن؛ سپس جزئیات کامل (شامل قیمت ارزی) را بگیر
    if (productId != null) {
      _productCache[productId] = Map<String, dynamic>.from(p);
      await _loadProductInfo(productId, force: true);
    }
    final productData = (productId != null ? _productCache[productId] : null) ?? p;

    final updated = item.copyWith(
      productId: productId,
      productCode: productData['code']?.toString(),
      productName: productData['name']?.toString(),
      mainUnit: mainUnit,
      secondaryUnit: secondaryUnit,
      unitConversionFactor: _toNum(productData['unit_conversion_factor'], fallback: 1),
      selectedUnit: mainUnit,
      baseSalesPriceMainUnit: _toNum(productData['base_sales_price']),
      basePurchasePriceMainUnit: productData['base_purchase_price'] != null
          ? _toNum(productData['base_purchase_price'])
          : null,
      salesPriceFxMainUnit: productData['sales_price_fx'] != null
          ? _toNum(productData['sales_price_fx'])
          : null,
      purchasePriceFxMainUnit: productData['purchase_price_fx'] != null
          ? _toNum(productData['purchase_price_fx'])
          : null,
      priceFxCurrencyId: _toInt(productData['price_fx_currency_id']),
      taxRate: taxRate,
      minOrderQty: _toInt(productData['min_order_qty']),
      trackInventory: productData['track_inventory'] == true,
      warehouseId: item.warehouseId ?? defaultWarehouseId,
      extraInfo: metadata.isEmpty ? null : metadata,
      description: shouldReplaceDescription ? (autoDescription ?? '') : item.description,
    );
    final priced = await _resolveUnitPrice(updated, preferManual: false);
    setState(() => _rows[index] = priced);
    _syncDescriptionControllerFromModel(priced.lineKey, priced.description);
    _notify();
    if (productId != null) {
      final cached = _productCache[productId];
      _invoiceLineAttrsLog(
        '_handleProductChange row=$index productId=$productId '
        'cache_attribute_ids=${cached?['attribute_ids']} inventory_mode=${cached?['inventory_mode']}',
      );
    }
  }

  Widget _buildQuantityWithUnitField(
    InvoiceLineItem item,
    ValueChanged<num> onQuantityChanged,
    ValueChanged<String?> onUnitChanged, {
    FocusNode? focusNode,
    VoidCallback? onFieldSubmitted,
  }) {
    return _QuantityWithUnitField(
      item: item,
      onQuantityChanged: onQuantityChanged,
      onUnitChanged: onUnitChanged,
      onShowUnitSelector: () => _showUnitSelectorDialog(item, onUnitChanged),
      focusNode: focusNode,
      onFieldSubmitted: onFieldSubmitted,
    );
  }


  // فوتر جمع‌ها حذف شد؛ جمع‌ها در صفحهٔ والد نمایش داده می‌شوند

  void _showUnitSelectorDialog(InvoiceLineItem item, ValueChanged<String?> onChanged) {
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).selectUnitTitle),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (item.mainUnit?.isNotEmpty == true)
              ListTile(
                leading: Icon(Icons.straighten),
                title: Text(item.mainUnit!),
                subtitle: Text(AppLocalizations.of(context).mainUnitLabel),
                trailing: (item.selectedUnit == item.mainUnit) ? Icon(Icons.check, color: SemanticColorResolver.positive(context)) : null,
                onTap: () {
                  onChanged(item.mainUnit);
                  Navigator.of(context).pop();
                },
              ),
            if (item.secondaryUnit?.isNotEmpty == true)
              ListTile(
                leading: Icon(Icons.inventory_2),
                title: Text(item.secondaryUnit!),
                subtitle: Text(AppLocalizations.of(context).secondaryUnitLabel),
                trailing: (item.selectedUnit == item.secondaryUnit) ? Icon(Icons.check, color: SemanticColorResolver.positive(context)) : null,
                onTap: () {
                  onChanged(item.secondaryUnit);
                  Navigator.of(context).pop();
                },
              ),
            if (item.mainUnit?.isEmpty != false && item.secondaryUnit?.isEmpty != false)
              Padding(
                padding: EdgeInsets.all(16.0),
                child: Text(AppLocalizations.of(context).noUnitsDefined),
              ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: Text(AppLocalizations.of(context).cancel),
          ),
        ],
      ),
    );
  }

  // اعتبارسنجی تعداد مستقیماً داخل ویجت مقداردهی می‌شود؛ نیاز به تابع مجزا نیست
}

class _DiscountCell extends StatefulWidget {
  final int currencyDecimalPlaces;
  final String? currencyUnitLabel;
  final String type; // percent | amount
  final num value;
  final void Function(String type, num value) onChanged;
  final FocusNode? focusNode;
  final VoidCallback? onFieldSubmitted;

  _DiscountCell({
    required this.currencyDecimalPlaces,
    this.currencyUnitLabel,
    required this.type,
    required this.value,
    required this.onChanged,
    this.focusNode,
    this.onFieldSubmitted,
  });

  @override
  State<_DiscountCell> createState() => _DiscountCellState();
}

class _DiscountCellState extends State<_DiscountCell> {
  late String _type;
  late TextEditingController _ctrl;
  num _lastSentValue = 0;

  String _formatDisplayValue(num value, String type) {
    if (type == 'amount') {
      final dp = widget.currencyDecimalPlaces;
      if (dp > 0) {
        return formatNumberForInput(value, decimalPlaces: dp);
      }
      return formatNumberForInput(value);
    }
    return value.toString();
  }

  @override
  void initState() {
    super.initState();
    _type = widget.type;
    _lastSentValue = widget.value;
    _ctrl = TextEditingController(text: _formatDisplayValue(widget.value, widget.type));
  }

  @override
  void didUpdateWidget(covariant _DiscountCell oldWidget) {
    super.didUpdateWidget(oldWidget);
    _type = widget.type;
    // مقدار یا نوع (درصد/مبلغ) از بیرون؛ اگر فقط عدد یکسان باشد و نوع عوض شده باشد هم باید همگام شود
    if (widget.value != _lastSentValue ||
        oldWidget.type != widget.type ||
        oldWidget.currencyDecimalPlaces != widget.currencyDecimalPlaces) {
      _lastSentValue = widget.value;
      _ctrl.text = _formatDisplayValue(widget.value, _type);
    }
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  void _onDiscountChanged(String v) {
    num parsed = parseFormattedNumber(v) ?? 0;
    if (_type == 'percent') {
      parsed = parsed.clamp(0, 100);
      if (parsed != (parseFormattedNumber(v) ?? 0)) {
        _ctrl.text = _formatDisplayValue(parsed, _type);
        _lastSentValue = parsed;
        widget.onChanged(_type, parsed);
        return;
      }
    }
    _lastSentValue = parsed;
    widget.onChanged(_type, parsed);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final t = AppLocalizations.of(context);
    final isMobile = ResponsiveHelper.isMobile(context);
    final fieldHeight = ResponsiveHelper.responsiveValue(
      context,
      mobile: 56.0,
      tablet: 52.0,
      desktop: 48.0,
    );
    final fieldPadding = isMobile
        ? const EdgeInsets.symmetric(horizontal: 16, vertical: 12)
        : const EdgeInsets.symmetric(horizontal: 12, vertical: 10);
    String typeLabel(String tp) => tp == 'percent' ? t.percent : t.amount;
    final field = TextFormField(
      focusNode: widget.focusNode,
      controller: _ctrl,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      inputFormatters: [
        EnglishDigitsFormatter(),
        ThousandsSeparatorInputFormatter(allowDecimal: _type != 'percent'),
        FilteringTextInputFormatter.allow(RegExp(r'[-0-9.,]')),
      ],
      onChanged: _onDiscountChanged,
      onFieldSubmitted: (_) => widget.onFieldSubmitted?.call(),
      textInputAction: TextInputAction.next,
      decoration: InputDecoration(
        border: const OutlineInputBorder(),
        contentPadding: fieldPadding,
        hintText: isMobile ? null : t.discountTypeAndValue,
        suffix: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (_type == 'percent')
              Padding(
                padding: const EdgeInsetsDirectional.only(end: 4),
                child: Text('%', style: theme.textTheme.bodySmall),
              )
            else
              Padding(
                padding: const EdgeInsetsDirectional.only(end: 4),
                child: Text(typeLabel(_type), style: theme.textTheme.bodySmall),
              ),
            PopupMenuButton<String>(
              tooltip: t.discountType,
              padding: EdgeInsets.zero,
              itemBuilder: (c) => [
                PopupMenuItem<String>(
                  value: 'amount',
                  child: Text(t.amount),
                ),
                PopupMenuItem<String>(
                  value: 'percent',
                  child: Text(t.percent),
                ),
              ],
              onSelected: (nv) {
                final parsed = parseFormattedNumber(_ctrl.text) ?? 0;
                final value = nv == 'percent' ? parsed.clamp(0, 100) : parsed;
                setState(() {
                  _type = nv;
                  _lastSentValue = value;
                  _ctrl.text = _formatDisplayValue(value, nv);
                });
                widget.onChanged(nv, value);
                InvoiceLinePreferences.setDefaultDiscountType(nv);
              },
              child: const Icon(Icons.arrow_drop_down, size: 20),
            ),
          ],
        ),
      ),
    );
    // فقط وقتی معادل حروف فعال نیست Tooltip متریال بگذار؛ وگرنه دو حباب روی هم می‌افتند.
    final useWordsTooltip = _type == 'amount';
    final fieldOrWords = useWordsTooltip
        ? AmountFieldWordsTooltip(
            controller: _ctrl,
            currencyUnit: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
            child: field,
          )
        : field;
    return SizedBox(
      height: fieldHeight,
      child: isMobile || useWordsTooltip
          ? fieldOrWords
          : Tooltip(
              message: t.discountTypeAndValue,
              waitDuration: const Duration(milliseconds: 400),
              child: fieldOrWords,
            ),
    );
  }
}

class _TaxCell extends StatefulWidget {
  final int currencyDecimalPlaces;
  final String? currencyUnitLabel;
  final num rate; // editable percent
  final num taxAmount; // readonly
  final ValueChanged<num> onRateChanged;
  final FocusNode? focusNode;
  final VoidCallback? onFieldSubmitted;

  _TaxCell({
    required this.currencyDecimalPlaces,
    this.currencyUnitLabel,
    required this.rate,
    required this.taxAmount,
    required this.onRateChanged,
    this.focusNode,
    this.onFieldSubmitted,
  });

  @override
  State<_TaxCell> createState() => _TaxCellState();
}

class _TaxCellState extends State<_TaxCell> {
  late TextEditingController _controller;
  bool _isUserTyping = false;
  late TextEditingController _amountCtrl;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.rate.toString());
    _amountCtrl = TextEditingController(
      text: formatWithThousands(widget.taxAmount, decimalPlaces: widget.currencyDecimalPlaces),
    );
  }

  @override
  void didUpdateWidget(_TaxCell oldWidget) {
    super.didUpdateWidget(oldWidget);
    // فقط اگر کاربر در حال تایپ نیست، مقدار را به‌روزرسانی کن
    if (oldWidget.rate != widget.rate && !_isUserTyping) {
      _controller.text = widget.rate.toString();
    }
    if (oldWidget.taxAmount != widget.taxAmount ||
        oldWidget.currencyDecimalPlaces != widget.currencyDecimalPlaces) {
      _amountCtrl.text = formatWithThousands(widget.taxAmount, decimalPlaces: widget.currencyDecimalPlaces);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    _amountCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final fieldHeight = ResponsiveHelper.responsiveValue(
      context,
      mobile: 56.0,
      tablet: 52.0,
      desktop: 48.0,
    );
    final isMobile = ResponsiveHelper.isMobile(context);
    final fieldPadding = isMobile
        ? const EdgeInsets.symmetric(horizontal: 16, vertical: 12)
        : const EdgeInsets.symmetric(horizontal: 12, vertical: 10);

    final rateField = TextFormField(
      focusNode: widget.focusNode,
      controller: _controller,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      inputFormatters: [
        EnglishDigitsFormatter(),
        FilteringTextInputFormatter.allow(RegExp(r'[-0-9.,]')),
      ],
      onChanged: (v) {
        _isUserTyping = true;
        widget.onRateChanged(num.tryParse(v) ?? 0);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) {
            _isUserTyping = false;
          }
        });
      },
      onFieldSubmitted: (_) => widget.onFieldSubmitted?.call(),
      textInputAction: TextInputAction.next,
      decoration: InputDecoration(
        border: const OutlineInputBorder(),
        contentPadding: fieldPadding,
        suffixText: '%',
      ),
    );

    final amountField = AmountFieldWordsTooltip(
      controller: _amountCtrl,
      currencyUnit: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
      child: TextFormField(
        controller: _amountCtrl,
        readOnly: true,
        enableInteractiveSelection: false,
        textAlign: TextAlign.right,
        decoration: InputDecoration(
          border: const OutlineInputBorder(),
          contentPadding: fieldPadding,
          hintText: t.workflowFieldTaxAmount,
        ),
      ),
    );

    if (isMobile) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            t.percent,
            style: theme.textTheme.labelMedium,
          ),
          const SizedBox(height: 4),
          SizedBox(height: fieldHeight, child: rateField),
          const SizedBox(height: 12),
          Text(
            t.workflowFieldTaxAmount,
            style: theme.textTheme.labelMedium,
          ),
          const SizedBox(height: 4),
          SizedBox(height: fieldHeight, child: amountField),
        ],
      );
    }

    final taxRateTooltip = '${t.tax} (${t.percent})';

    return Row(
      children: [
        SizedBox(
          width: 70,
          height: fieldHeight,
          child: Tooltip(
            message: taxRateTooltip,
            waitDuration: const Duration(milliseconds: 400),
            child: TextFormField(
              focusNode: widget.focusNode,
              controller: _controller,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              inputFormatters: [
                EnglishDigitsFormatter(),
                FilteringTextInputFormatter.allow(RegExp(r'[-0-9.,]')),
              ],
              onChanged: (v) {
                _isUserTyping = true;
                widget.onRateChanged(num.tryParse(v) ?? 0);
                WidgetsBinding.instance.addPostFrameCallback((_) {
                  if (mounted) {
                    _isUserTyping = false;
                  }
                });
              },
              onFieldSubmitted: (_) => widget.onFieldSubmitted?.call(),
              textInputAction: TextInputAction.next,
              decoration: InputDecoration(
                border: const OutlineInputBorder(),
                contentPadding: fieldPadding,
                hintText: t.percent,
                suffixText: '%',
              ),
            ),
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: SizedBox(
            height: fieldHeight,
            child: amountField,
          ),
        ),
      ],
    );
  }
}

class _UnitPriceCell extends StatefulWidget {
  final int businessId;
  final String invoiceType;
  final int? currencyId;
  final int currencyDecimalPlaces;
  final String? currencyUnitLabel;
  final InvoiceLineItem item;
  final bool allowManualUnitPriceEdit;
  final void Function(String source, num price) onChanged;
  final Future<InvoiceLineItem> Function() resolver;
  final String Function(String? unit) unitTitleResolver;
  final FocusNode? focusNode;
  final VoidCallback? onFieldSubmitted;

  _UnitPriceCell({
    required this.businessId,
    required this.invoiceType,
    required this.currencyId,
    required this.currencyDecimalPlaces,
    this.currencyUnitLabel,
    required this.item,
    this.allowManualUnitPriceEdit = true,
    required this.onChanged,
    required this.resolver,
    required this.unitTitleResolver,
    this.focusNode,
    this.onFieldSubmitted,
  });

  @override
  State<_UnitPriceCell> createState() => _UnitPriceCellState();
}

class _UnitPriceCellState extends State<_UnitPriceCell> {
  late TextEditingController _ctrl;
  final bool _loading = false;
  final PriceListService _pls = PriceListService(apiClient: ApiClient());
  late final FocusNode _internalFocusNode;
  bool _syncingFromModel = false;

  /// برای ارز بدون اعشار (مثل ریال) null؛ وگرنه تعداد اعشار ارز.
  int? get _priceFormatDp => widget.currencyDecimalPlaces > 0 ? widget.currencyDecimalPlaces : null;

  bool get _allowDecimal => widget.currencyDecimalPlaces > 0;

  FocusNode get _effectiveFocusNode => widget.focusNode ?? _internalFocusNode;

  @override
  void initState() {
    super.initState();
    _ctrl = TextEditingController(text: formatNumberForInput(widget.item.unitPrice, decimalPlaces: _priceFormatDp));
    _internalFocusNode = FocusNode();
    _effectiveFocusNode.addListener(_onFocusChange);
  }

  void _onFocusChange() {
    if (!_effectiveFocusNode.hasFocus && mounted && widget.allowManualUnitPriceEdit) {
      // هنگام خروج از فیلد، مقدار را مطابق اعشار ارز نرمال کن
      final price = parseFormattedDouble(_ctrl.text) ?? 0;
      final normalized = price < 0 ? 0 : price;
      _syncingFromModel = true;
      _ctrl.text = formatNumberForInput(normalized, decimalPlaces: _priceFormatDp);
      _syncingFromModel = false;
      if (normalized != widget.item.unitPrice || widget.item.unitPriceSource != 'manual') {
        widget.onChanged('manual', normalized);
      }
    }
  }

  @override
  void didUpdateWidget(covariant _UnitPriceCell oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.focusNode != widget.focusNode) {
      final oldNode = oldWidget.focusNode ?? _internalFocusNode;
      oldNode.removeListener(_onFocusChange);
      _effectiveFocusNode.addListener(_onFocusChange);
    }
    // حین تایپ متن کنترلر را بازنویسی نکن — باعث حذف نقطه اعشار می‌شود
    if (_effectiveFocusNode.hasFocus || _syncingFromModel) return;
    final lineChanged = oldWidget.item.lineKey != widget.item.lineKey;
    final dpChanged = oldWidget.currencyDecimalPlaces != widget.currencyDecimalPlaces;
    if (lineChanged ||
        oldWidget.item.unitPrice != widget.item.unitPrice ||
        oldWidget.item.unitPriceSource != widget.item.unitPriceSource ||
        dpChanged) {
      _ctrl.text = formatNumberForInput(widget.item.unitPrice, decimalPlaces: _priceFormatDp);
    }
  }

  @override
  void dispose() {
    _effectiveFocusNode.removeListener(_onFocusChange);
    _ctrl.dispose();
    _internalFocusNode.dispose();
    super.dispose();
  }

  // حذف شد: _applySource (مدل جدید نیازی ندارد)

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final locked = !widget.allowManualUnitPriceEdit;
    final fieldHeight = ResponsiveHelper.responsiveValue(
      context,
      mobile: 56.0,
      tablet: 52.0,
      desktop: 48.0,
    );
    final fieldPadding = ResponsiveHelper.isMobile(context)
        ? const EdgeInsets.symmetric(horizontal: 16, vertical: 12)
        : const EdgeInsets.symmetric(horizontal: 12, vertical: 10);

    final fieldHint = locked ? t.unitPriceReadOnlyFieldHint : t.unitPricePickHint;

    return SizedBox(
      height: fieldHeight,
      child: AmountFieldWordsTooltip(
        controller: _ctrl,
        currencyUnit: (widget.currencyUnitLabel ?? AppLocalizations.of(context).taxCurrencyRial),
        child: Semantics(
          hint: fieldHint,
          child: TextFormField(
            controller: _ctrl,
            focusNode: _effectiveFocusNode,
            readOnly: locked,
            showCursor: !locked,
            enableInteractiveSelection: !locked,
            style: locked
                ? theme.textTheme.bodyLarge?.copyWith(color: colorScheme.onSurfaceVariant)
                : theme.textTheme.bodyLarge,
            keyboardType: TextInputType.numberWithOptions(decimal: _allowDecimal),
            inputFormatters: [
              const EnglishDigitsFormatter(),
              ThousandsSeparatorInputFormatter(
                allowDecimal: _allowDecimal,
                maxDecimalPlaces: _allowDecimal ? widget.currencyDecimalPlaces : 0,
              ),
            ],
            onChanged: widget.allowManualUnitPriceEdit
                ? (v) {
                    final price = parseFormattedDouble(v) ?? 0;
                    widget.onChanged('manual', price < 0 ? 0 : price);
                  }
                : null,
            onFieldSubmitted: (_) => widget.onFieldSubmitted?.call(),
            textInputAction: TextInputAction.next,
            decoration: InputDecoration(
              border: const OutlineInputBorder(),
              contentPadding: fieldPadding,
              filled: locked,
              fillColor: locked ? colorScheme.surfaceContainerHighest : null,
              suffixIcon: _loading
                  ? const Padding(
                      padding: EdgeInsets.all(8),
                      child: SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      ),
                    )
                  : IconButton(
                      // راهنمای رفتار فیلد اینجا می‌ماند تا با AmountFieldWordsTooltip تداخل نکند.
                      tooltip: locked ? t.unitPriceReadOnlyFieldHint : t.pricePickFromList,
                      icon: const Icon(Icons.list_alt_outlined),
                      onPressed: () => _openPricePicker(context),
                    ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _openPricePicker(BuildContext context) async {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (ctx) {
        final t = AppLocalizations.of(ctx);
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: FutureBuilder<List<Map<String, dynamic>>>(
              future: _fetchPriceOptions(),
              builder: (context, snapshot) {
                if (snapshot.connectionState == ConnectionState.waiting) {
                  return const SizedBox(height: 200, child: Center(child: CircularProgressIndicator()));
                }
                final options = snapshot.data ?? const <Map<String, dynamic>>[];
                if (options.isEmpty) {
                  return SizedBox(height: 200, child: Center(child: Text(t.noPricesFound)));
                }
                return ConstrainedBox(
                  constraints: const BoxConstraints(maxHeight: 400),
                  child: ListView.separated(
                    itemCount: options.length,
                    separatorBuilder: (separatorContext, separatorIndex) => const Divider(height: 1),
                    itemBuilder: (context, index) {
                      final opt = options[index];
                      final price = (opt['price'] as num?) ?? 0;
                      final label = (opt['label'] as String?) ?? '';
                      return ListTile(
                        leading: const Icon(Icons.sell_outlined),
                        title: Text(formatWithThousands(price, decimalPlaces: widget.currencyDecimalPlaces)),
                        subtitle: label.isNotEmpty ? Text(label) : null,
                        onTap: () {
                          _ctrl.text = formatNumberForInput(price, decimalPlaces: _priceFormatDp);
                          final src = (opt['source'] as String?) ?? 'priceList';
                          widget.onChanged(src, price);
                          Navigator.pop(ctx);
                        },
                      );
                    },
                  ),
                );
              },
            ),
          ),
        );
      },
    );
  }

  Future<List<Map<String, dynamic>>> _fetchPriceOptions() async {
    final List<Map<String, dynamic>> result = <Map<String, dynamic>>[];
    
    // گزینه ۱: قیمت پایه (بر اساس نوع فاکتور و تبدیل واحد)
    if (!context.mounted) return result;
    final ctx = context;
    try {
      final resolved = await widget.resolver();
      if (!ctx.mounted) return result;
      result.add(<String, dynamic>{
        'label': AppLocalizations.of(ctx).baseEstimatedPrice,
        'price': resolved.unitPrice,
        'source': 'base',
      });
    } catch (_) {}

    // گزینه‌های لیست قیمت (در صورت داشتن ارز و محصول)
    final productId = widget.item.productId;
    final currencyId = widget.currencyId;
    
    if (productId != null && currencyId != null) {
      if (!ctx.mounted) return result;
      try {
        final res = await _pls.listPriceLists(businessId: widget.businessId, limit: 50);
        if (!ctx.mounted) return result;
        final lists = (res['items'] as List?)?.cast<dynamic>().map((e) => Map<String, dynamic>.from(e as Map)).toList() ?? const <Map<String, dynamic>>[];
        
        for (final pl in lists) {
          final plId = pl['id'] as int?;
          if (!ctx.mounted) return result;
          final plName = pl['name']?.toString() ?? AppLocalizations.of(ctx).priceListLabel;
          if (plId == null) continue;
          
          try {
            final items = await _pls.listItems(
              businessId: widget.businessId,
              priceListId: plId,
              productId: productId,
              currencyId: currencyId,
            );
            
            for (final pi in items) {
              final priceValue = pi['price'];
              num? price;
              
              // تبدیل قیمت از String به num
              if (priceValue is num) {
                price = priceValue;
              } else if (priceValue is String) {
                price = num.tryParse(priceValue);
              } else {
                price = 0;
              }
              
              if (price == null || price <= 0) continue;
              if (!ctx.mounted) return result;
              final unitLabel = AppLocalizations.of(ctx).mainUnitLabel; // چون unit_id null است، یعنی واحد اصلی
              result.add(<String, dynamic>{
                'label': '$plName - $unitLabel',
                'price': price,
                'source': 'priceList',
              });
            }
          } catch (_) {
            // ignore per list errors
          }
        }
      } catch (_) {
        // ignore
      }
    }
    // مرتب‌سازی: نزدیک‌ترین قیمت به مقدار فعلی در ابتدای لیست
    final current = num.tryParse(_ctrl.text) ?? widget.item.unitPrice;
    result.sort((a, b) {
      final pa = (a['price'] as num?) ?? 0;
      final pb = (b['price'] as num?) ?? 0;
      return (pa - current).abs().compareTo((pb - current).abs());
    });
    return result;
  }

  // حذف شد: _unitLabelFor (با unitTitleResolver جایگزین شده)
}

class _QuantityWithUnitField extends StatefulWidget {
  final InvoiceLineItem item;
  final ValueChanged<num> onQuantityChanged;
  final ValueChanged<String?> onUnitChanged;
  final VoidCallback onShowUnitSelector;
  final FocusNode? focusNode;
  final VoidCallback? onFieldSubmitted;

  const _QuantityWithUnitField({
    required this.item,
    required this.onQuantityChanged,
    required this.onUnitChanged,
    required this.onShowUnitSelector,
    this.focusNode,
    this.onFieldSubmitted,
  });

  @override
  State<_QuantityWithUnitField> createState() => _QuantityWithUnitFieldState();
}

class _QuantityWithUnitFieldState extends State<_QuantityWithUnitField> {
  late TextEditingController _controller;
  String? _currentUnit;
  bool _isUserTyping = false;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController();
    _currentUnit = widget.item.selectedUnit ?? widget.item.mainUnit;
    _syncFromItem(force: true);
  }

  @override
  void didUpdateWidget(_QuantityWithUnitField oldWidget) {
    super.didUpdateWidget(oldWidget);
    final lineChanged = oldWidget.item.lineKey != widget.item.lineKey;
    final productChanged = oldWidget.item.productId != widget.item.productId;
    final qtyChanged = oldWidget.item.quantity != widget.item.quantity;
    final unitChanged = oldWidget.item.selectedUnit != widget.item.selectedUnit;
    if (lineChanged || productChanged || qtyChanged || unitChanged) {
      _currentUnit = widget.item.selectedUnit ?? widget.item.mainUnit;
      if (!_isUserTyping || lineChanged || productChanged) {
        _syncFromItem(force: lineChanged || productChanged);
      }
    }
  }

  /// همگام با مدل؛ پس از جابه‌جایی ردیف یا تغییر کالا باید اعمال شود.
  void _syncFromItem({bool force = false}) {
    if (!force && _isUserTyping) return;
    _controller.text = widget.item.quantity.toString();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final fieldHeight = ResponsiveHelper.responsiveValue(
      context,
      mobile: 56.0,
      tablet: 52.0,
      desktop: 48.0,
    );
    final fieldPadding = ResponsiveHelper.isMobile(context)
        ? const EdgeInsets.symmetric(horizontal: 16, vertical: 12)
        : const EdgeInsets.symmetric(horizontal: 12, vertical: 10);
    
    return SizedBox(
      height: fieldHeight,
      child: TextFormField(
        focusNode: widget.focusNode,
        controller: _controller,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [
          EnglishDigitsFormatter(),
          FilteringTextInputFormatter.allow(RegExp(r'[-0-9.,]')),
        ],
        onChanged: (v) {
          _isUserTyping = true;
          // فقط عدد ورودی کاربر را می‌خوانیم
          final cleaned = v.replaceAll(',', '');
          final q = num.tryParse(cleaned) ?? 0;
          widget.onQuantityChanged(q);
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted) _isUserTyping = false;
          });
        },
        onFieldSubmitted: (_) => widget.onFieldSubmitted?.call(),
        textInputAction: TextInputAction.next,
        decoration: InputDecoration(
          border: const OutlineInputBorder(),
          contentPadding: fieldPadding,
          // نمایش واحد به صورت لیبل غیرقابل ویرایش در کنار دکمه انتخاب
          suffix: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (_currentUnit != null)
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 4),
                  child: Text(
                    _currentUnit!,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              IconButton(
                icon: const Icon(Icons.arrow_drop_down, size: 20),
                onPressed: widget.onShowUnitSelector,
                tooltip: AppLocalizations.of(context).selectUnitTitle,
              ),
            ],
          ),
        ),
      ),
    );
  }
}


