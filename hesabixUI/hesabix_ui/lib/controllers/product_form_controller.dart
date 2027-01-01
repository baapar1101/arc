import 'dart:ui' show PlatformDispatcher;

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../models/product_form_data.dart';
import '../models/product_measurement.dart';
import '../services/product_service.dart';
import '../services/opening_balance_service.dart';
import '../services/category_service.dart';
import '../services/catalog_spec_field_service.dart';
import '../services/product_attribute_service.dart';
import '../services/tax_service.dart';
import '../services/price_list_service.dart';
import '../services/currency_service.dart';
import '../services/warehouse_service.dart';
import '../services/product_variant_service.dart';
import '../core/api_client.dart';
import '../utils/error_extractor.dart';
import '../utils/product_form_auto_save.dart';
import '../utils/product_form_validator.dart';
import '../utils/number_normalizer.dart';
import '../utils/catalog_business_contact_validator.dart';
import '../services/business_api_service.dart';

/// شناسه کالای موجود را از مقدار خام `id` می‌خواند.
/// اگر فقط نام برای پیش‌پر کردن فرم آمده باشد، `null` برمی‌گردد.
int? parseProductFormId(dynamic raw) {
  if (raw is int) return raw;
  if (raw is num) return raw.toInt();
  if (raw is String) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return null;
    return int.tryParse(trimmed);
  }
  return null;
}

class ProductFormController extends ChangeNotifier {
  AppLocalizations get _l10n =>
      lookupAppLocalizations(PlatformDispatcher.instance.locale);

  final int businessId;
  final ApiClient _apiClient;
  
  late final ProductService _productService;
  late final CategoryService _categoryService;
  late final ProductAttributeService _attributeService;
  late final CatalogSpecFieldService _catalogSpecFieldService;
  late final TaxService _taxService;
  late final PriceListService _priceListService;
  late final CurrencyService _currencyService;
  late final WarehouseService _warehouseService;
  late final OpeningBalanceService _openingBalanceService;

  ProductFormData _formData = ProductFormData();
  ProductMeasurementUnit? _dimensionUnit;
  ProductMeasurementUnit? _weightUnit;
  Map<ProductMeasurement, String?> _originalMeasurements = const {};
  final _measurementInputs = <ProductMeasurement, String>{};
  bool _isLoading = false;
  String? _errorMessage;
  int? _editingProductId;
  int? _lastCreatedProductId;
  String? _originalInventoryMode; // برای تشخیص تغییر از bulk به unique
  Set<int> _originalDimensionIds = <int>{};
  
  // Reference data
  List<Map<String, dynamic>> _categories = [];
  List<Map<String, dynamic>> _attributes = [];
  List<Map<String, dynamic>> _catalogSpecFields = [];
  List<Map<String, dynamic>> _taxTypes = [];
  List<Map<String, dynamic>> _taxUnits = [];
  List<Map<String, dynamic>> _priceLists = [];
  List<Map<String, dynamic>> _currencies = [];
  List<Map<String, dynamic>> _warehouses = [];

  // Draft price items per price list (for multi-currency)
  final List<Map<String, dynamic>> _draftPriceItems = [];
  
  // Image management
  List<int>? _selectedImageBytes;
  String? _selectedImageFilename;
  
  // Auto-save
  final ProductFormAutoSave _autoSave = ProductFormAutoSave();
  bool _autoSaveEnabled = true;

  // Opening balance (تعداد اولیه در سند افتتاحیه)
  Map<String, dynamic>? _obEligibility;
  bool _obEligibilityLoading = false;
  String _openingBalanceQuantity = '';
  String _openingBalanceCostPrice = '';
  String _openingBalanceLotCode = '';
  DateTime? _openingBalanceManufacturingDate;
  DateTime? _openingBalanceExpiryDate;
  double? _obInitialQuantity;
  double? _obInitialCostPrice;
  int? _obInitialWarehouseId;
  String? _obInitialLotCode;
  DateTime? _obInitialManufacturingDate;
  DateTime? _obInitialExpiryDate;
  bool _obInitialHadLine = false;

  ProductFormController({
    required this.businessId,
    ApiClient? apiClient,
  }) : _apiClient = apiClient ?? ApiClient() {
    _initializeServices();
  }

  void _initializeServices() {
    _productService = ProductService(apiClient: _apiClient);
    _categoryService = CategoryService(_apiClient);
    _attributeService = ProductAttributeService(apiClient: _apiClient);
    _catalogSpecFieldService = CatalogSpecFieldService(apiClient: _apiClient);
    _taxService = TaxService(apiClient: _apiClient);
    _priceListService = PriceListService(apiClient: _apiClient);
    _currencyService = CurrencyService(_apiClient);
    _warehouseService = WarehouseService();
    _openingBalanceService = OpeningBalanceService(_apiClient);
  }

  // Getters
  ProductFormData get formData => _formData;
  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  bool get isEditingProduct => _editingProductId != null;
  int? get lastCreatedProductId => _lastCreatedProductId;
  List<Map<String, dynamic>> get categories => _categories;
  List<Map<String, dynamic>> get attributes => _attributes;
  List<Map<String, dynamic>> get catalogSpecFields => _catalogSpecFields;
  List<Map<String, dynamic>> get taxTypes => _taxTypes;
  List<Map<String, dynamic>> get taxUnits => _taxUnits;
  List<Map<String, dynamic>> get priceLists => _priceLists;
  List<Map<String, dynamic>> get currencies => _currencies;
  List<Map<String, dynamic>> get warehouses => _warehouses;
  List<Map<String, dynamic>> get draftPriceItems => List.unmodifiable(_draftPriceItems);

  Map<String, dynamic>? get obEligibility => _obEligibility;
  bool get obEligibilityLoading => _obEligibilityLoading;
  String get openingBalanceQuantity => _openingBalanceQuantity;
  String get openingBalanceCostPrice => _openingBalanceCostPrice;
  String get openingBalanceLotCode => _openingBalanceLotCode;
  DateTime? get openingBalanceManufacturingDate => _openingBalanceManufacturingDate;
  DateTime? get openingBalanceExpiryDate => _openingBalanceExpiryDate;
  bool get obEditable => _obEligibility?['editable'] == true;
  /// نمایش بخش تعداد اولیه — حتی بدون دسترسی ویرایش (فقط‌خواندنی با هشدار).
  bool get showOpeningBalanceSection {
    if (_formData.itemType != 'کالا' || !_formData.trackInventory) return false;
    return _obEligibility != null || _obEligibilityLoading;
  }

  void setOpeningBalanceQuantity(String value) {
    _openingBalanceQuantity = value;
    notifyListeners();
  }

  void setOpeningBalanceCostPrice(String value) {
    _openingBalanceCostPrice = value;
    notifyListeners();
  }

  void setOpeningBalanceLotCode(String value) {
    _openingBalanceLotCode = value;
    notifyListeners();
  }

  void setOpeningBalanceManufacturingDate(DateTime? value) {
    _openingBalanceManufacturingDate = value;
    notifyListeners();
  }

  void setOpeningBalanceExpiryDate(DateTime? value) {
    _openingBalanceExpiryDate = value;
    notifyListeners();
  }

  Future<void> loadOpeningBalanceEligibility({int? productId}) async {
    _obEligibilityLoading = true;
    notifyListeners();
    try {
      final data = await _openingBalanceService.fetchProductLineEligibility(
        businessId: businessId,
        productId: productId ?? _editingProductId,
        warehouseId: _formData.defaultWarehouseId,
      );
      _obEligibility = data;
      _applyOpeningBalanceFromEligibility(data);
    } catch (_) {
      _obEligibility = null;
    } finally {
      _obEligibilityLoading = false;
      notifyListeners();
    }
  }

  void _applyOpeningBalanceFromEligibility(Map<String, dynamic> data) {
    final pob = data['product_opening_balance'];
    _obInitialHadLine = data['has_opening_balance_line'] == true;
    _obInitialQuantity = null;
    _obInitialCostPrice = null;
    _obInitialWarehouseId = null;
    _obInitialLotCode = null;
    _obInitialManufacturingDate = null;
    _obInitialExpiryDate = null;
    if (pob is Map) {
      final qty = (pob['quantity'] as num?)?.toDouble();
      final cost = (pob['cost_price'] as num?)?.toDouble();
      final wh = (pob['warehouse_id'] as num?)?.toInt();
      if (wh != null) {
        _obInitialWarehouseId = wh;
      }
      if (qty != null && qty > 0) {
        _openingBalanceQuantity = formatNumberForInput(qty);
        _obInitialQuantity = qty;
      } else if (_obInitialHadLine) {
        // خط وجود دارد ولی مقدار قابل‌پارس نیست — از ارسال اشتباه clear جلوگیری کن
        _obInitialHadLine = false;
      }
      if (cost != null && cost > 0) {
        _openingBalanceCostPrice = formatNumberForInput(cost);
        _obInitialCostPrice = cost;
      }
      final lotCode = pob['lot_code']?.toString() ?? '';
      _openingBalanceLotCode = lotCode;
      _obInitialLotCode = lotCode.isEmpty ? null : lotCode;
      _openingBalanceManufacturingDate = _parseObDate(pob['manufacturing_date']);
      _obInitialManufacturingDate = _openingBalanceManufacturingDate;
      _openingBalanceExpiryDate = _parseObDate(pob['expiry_date']);
      _obInitialExpiryDate = _openingBalanceExpiryDate;
    } else if (_obInitialHadLine) {
      _obInitialHadLine = false;
    }
    if (!_obInitialHadLine) {
      _openingBalanceQuantity = '';
      _openingBalanceCostPrice = '';
      _openingBalanceLotCode = '';
      _openingBalanceManufacturingDate = null;
      _openingBalanceExpiryDate = null;
      _obInitialWarehouseId = null;
    }
  }

  DateTime? _parseObDate(dynamic raw) {
    if (raw == null) return null;
    final s = raw.toString().trim();
    if (s.isEmpty) return null;
    return DateTime.tryParse(s.split('T').first);
  }

  DateTime? _dateOnly(DateTime? value) {
    if (value == null) return null;
    return DateTime(value.year, value.month, value.day);
  }

  bool _openingBalanceChanged() {
    if (!obEditable || !showOpeningBalanceSection) return false;
    final rawQty = _openingBalanceQuantity.trim();
    if (!_obInitialHadLine && rawQty.isEmpty) return false;
    if (_obInitialHadLine && rawQty.isEmpty) return true;
    final qty = parseFormattedDouble(rawQty) ??
        double.tryParse(rawQty.replaceAll(',', ''));
    if (qty == null || qty <= 0) return _obInitialHadLine;
    if (!_obInitialHadLine) return true;
    if (_obInitialQuantity == null) return false;

    final rawCost = _openingBalanceCostPrice.trim();
    final cost = rawCost.isEmpty
        ? 0.0
        : (parseFormattedDouble(rawCost) ??
            double.tryParse(rawCost.replaceAll(',', '')) ??
            0.0);
    final initialCost = _obInitialCostPrice ?? 0.0;
    if (qty != _obInitialQuantity || cost != initialCost) return true;
    if (_formData.trackExpiry) {
      if (_openingBalanceLotCode.trim() != (_obInitialLotCode ?? '')) return true;
      if (_dateOnly(_openingBalanceManufacturingDate) !=
          _dateOnly(_obInitialManufacturingDate)) {
        return true;
      }
      if (_dateOnly(_openingBalanceExpiryDate) !=
          _dateOnly(_obInitialExpiryDate)) {
        return true;
      }
    }
    return false;
  }

  int? _resolveOpeningBalanceWarehouseId() {
    return _formData.defaultWarehouseId ?? _obInitialWarehouseId;
  }

  ProductOpeningBalanceInput? buildOpeningBalanceInput() {
    if (!showOpeningBalanceSection) return null;

    final fiscalYearId = (_obEligibility?['fiscal_year_id'] as num?)?.toInt();
    final warehouseId = _resolveOpeningBalanceWarehouseId();

    if (isEditingProduct) {
      if (!obEditable || !_openingBalanceChanged()) return null;
      final rawQty = _openingBalanceQuantity.trim();
      if (rawQty.isEmpty) {
        if (warehouseId == null) {
          throw FormatException(
            _l10n.prodCtrlToRemoveOpeningQuantityTheProduct,
          );
        }
        return ProductOpeningBalanceInput(
          clear: true,
          warehouseId: warehouseId,
          fiscalYearId: fiscalYearId,
        );
      }
      final qty = parseFormattedDouble(rawQty) ??
          double.tryParse(rawQty.replaceAll(',', ''));
      if (qty == null || qty <= 0) {
        throw FormatException(_l10n.prodCtrlOpeningQuantityMustBeGreaterThan);
      }
      final rawCost = _openingBalanceCostPrice.trim();
      final cost = rawCost.isEmpty
          ? 0.0
          : (parseFormattedDouble(rawCost) ??
              double.tryParse(rawCost.replaceAll(',', '')) ??
              0.0);
      if (cost < 0) {
        throw FormatException(_l10n.prodCtrlCostCannotBeNegative);
      }
      if (warehouseId == null) {
        throw FormatException(_l10n.prodCtrlAWarehouseIsRequiredToRecord);
      }
      return ProductOpeningBalanceInput(
        quantity: qty,
        costPrice: cost,
        warehouseId: warehouseId,
        fiscalYearId: fiscalYearId,
        lotCode: _obLotCodeOrNull(),
        manufacturingDate: _obManufacturingDateOrNull(),
        expiryDate: _obExpiryDateOrNull(),
      );
    }

    if (!obEditable) return null;
    final rawQty = _openingBalanceQuantity.trim();
    if (rawQty.isEmpty) return null;
    final qty = parseFormattedDouble(rawQty) ??
        double.tryParse(rawQty.replaceAll(',', ''));
    if (qty == null || qty <= 0) {
      throw FormatException(_l10n.prodCtrlOpeningQuantityMustBeGreaterThan);
    }
    final rawCost = _openingBalanceCostPrice.trim();
    final cost = rawCost.isEmpty
        ? (_formData.basePurchasePrice?.toDouble() ?? 0.0)
        : (parseFormattedDouble(rawCost) ??
            double.tryParse(rawCost.replaceAll(',', '')) ??
            0.0);
    if (cost < 0) {
      throw FormatException(_l10n.prodCtrlCostCannotBeNegative);
    }
    if (warehouseId == null) {
      throw FormatException(_l10n.prodCtrlAWarehouseIsRequiredToRecord);
    }
    return ProductOpeningBalanceInput(
      quantity: qty,
      costPrice: cost,
      warehouseId: warehouseId,
      fiscalYearId: fiscalYearId,
      lotCode: _obLotCodeOrNull(),
      manufacturingDate: _obManufacturingDateOrNull(),
      expiryDate: _obExpiryDateOrNull(),
    );
  }

  String? _obLotCodeOrNull() {
    if (!_formData.trackExpiry) return null;
    final code = _openingBalanceLotCode.trim();
    return code.isEmpty ? null : code;
  }

  DateTime? _obManufacturingDateOrNull() {
    return _formData.trackExpiry ? _openingBalanceManufacturingDate : null;
  }

  DateTime? _obExpiryDateOrNull() {
    return _formData.trackExpiry ? _openingBalanceExpiryDate : null;
  }

  void addOrUpdateDraftPriceItem(Map<String, dynamic> item) {
    final String key = (
      '${item['price_list_id']?.toString() ?? ''}|${item['product_id']?.toString() ?? ''}|${item['unit_id']?.toString() ?? 'null'}|${item['currency_id']?.toString() ?? ''}|${item['tier_name']?.toString() ?? ''}|${item['min_qty']?.toString() ?? '0'}'
    );
    int existingIndex = -1;
    for (int i = 0; i < _draftPriceItems.length; i++) {
      final it = _draftPriceItems[i];
      final itKey = (
        '${it['price_list_id']?.toString() ?? ''}|${it['product_id']?.toString() ?? ''}|${it['unit_id']?.toString() ?? 'null'}|${it['currency_id']?.toString() ?? ''}|${it['tier_name']?.toString() ?? ''}|${it['min_qty']?.toString() ?? '0'}'
      );
      if (itKey == key) {
        existingIndex = i;
        break;
      }
    }
    if (existingIndex >= 0) {
      _draftPriceItems[existingIndex] = item;
    } else {
      _draftPriceItems.add(item);
    }
    notifyListeners();
  }

  void removeDraftPriceItem(Map<String, dynamic> item) {
    _draftPriceItems.remove(item);
    notifyListeners();
  }

  /// عنوان پیشنهادی برای کپی کالا (بدون تکرار پسوند «کپی»).
  static String cloneSuggestedDisplayName(String rawName, {AppLocalizations? l10n}) {
    final t = rawName.trim();
    if (t.isEmpty) return '';
    final suffix = (l10n ?? lookupAppLocalizations(PlatformDispatcher.instance.locale)).prodCtrlCopy;
    if (t.endsWith(suffix)) return t;
    return '$t$suffix';
  }

  // Initialize form with existing product data یا حالت کپی از محصول موجود
  Future<void> initializeWithProduct(
    Map<String, dynamic>? product, {
    int? cloneSourceProductId,
  }) async {
    _setLoading(true);
    try {
      // موازی کردن بارگذاری داده‌های مرجع برای بهبود عملکرد
      await Future.wait([
        _loadReferenceData(),
        _loadPriceListsAndCurrencies(),
        _loadWarehouses(),
        _loadMeasurementUnits(),
      ]);

      if (cloneSourceProductId != null) {
        _editingProductId = null;
        final full = await _productService.getProduct(
          businessId: businessId,
          productId: cloneSourceProductId,
        );
        if (full.isEmpty || full['id'] == null) {
          throw Exception(_l10n.prodCtrlTheSourceProductWasNotFound);
        }
        final parsed = ProductFormData.fromProduct(full);
        _formData = parsed.copyWith(
          autoGenerateCode: true,
          code: null,
          name: cloneSuggestedDisplayName(parsed.name, l10n: _l10n),
          generalBarcodes: null,
          isPublicCatalog: false,
        );
        _originalInventoryMode = _formData.inventoryMode ?? 'bulk';
        await _loadExistingPriceItems(productId: cloneSourceProductId);
        await _autoSave.clearFormData(businessId, null);
      } else if (parseProductFormId(product?['id']) != null) {
        _editingProductId = parseProductFormId(product!['id']);
        Map<String, dynamic> productMap = product;
        // بارگذاری کامل از API (ردیف جدول/جستجو همهٔ فیلدها را ندارد، مثلاً is_public_catalog)
        final full = await _productService.getProduct(
          businessId: businessId,
          productId: _editingProductId!,
        );
        if (full.isNotEmpty && full['id'] != null) {
          productMap = full;
        }
        _formData = ProductFormData.fromProduct(productMap);
        // ذخیره inventory_mode اولیه برای تشخیص تغییر
        _originalInventoryMode = _formData.inventoryMode ?? 'bulk';
        _originalDimensionIds = Set<int>.from(_formData.inventoryDimensionAttributeIds);
        await _loadExistingPriceItems(productId: _editingProductId!);
        // حذف draft ذخیره شده برای این محصول
        await _autoSave.clearFormData(businessId, _editingProductId);
      } else {
        // ساخت کالای جدید؛ اگر product فقط نام داشته باشد همان نام را پیش‌فرض می‌گذاریم.
        _editingProductId = null;
        final presetName = product?['name']?.toString().trim() ?? '';
        final draftData = await _autoSave.loadFormData(businessId, null);
        if (draftData != null) {
          _formData = presetName.isEmpty
              ? draftData
              : draftData.copyWith(name: presetName);
        } else {
          _formData = ProductFormData(
            name: presetName,
            baseSalesPrice: 0,
            basePurchasePrice: 0,
            unitConversionFactor: 1,
            autoGenerateCode: true,
          );
        }
        _originalInventoryMode = 'bulk';
      }

      _originalMeasurements = _formData.physicalMeasurements;
      _measurementInputs.clear();

      // دیگر واحد اصلی را به‌صورت خودکار مقداردهی نکن؛
      // کاربر می‌تواند عنوان واحد را در فرم وارد کند و در صورت تطبیق با لیست، آیدی ست می‌شود
      
      _clearError();
      notifyListeners();
      await loadOpeningBalanceEligibility(productId: _editingProductId);
    } catch (e) {
      _setError(ErrorExtractor.userMessage(e));
    } finally {
      _setLoading(false);
    }
  }

  Future<void> _loadMeasurementUnits() async {
    try {
      final business = await BusinessApiService.getBusiness(
        businessId,
        apiClient: _apiClient,
      );
      _dimensionUnit = ProductMeasurementUnit.dimensionFromCode(
        business.productDimensionUnit,
      );
      _weightUnit = ProductMeasurementUnit.weightFromCode(
        business.productWeightUnit,
      );
    } catch (_) {
      _dimensionUnit = null;
      _weightUnit = null;
    }
  }

  ProductMeasurementUnit? measurementUnit(ProductMeasurement field) =>
      field == ProductMeasurement.weight ? _weightUnit : _dimensionUnit;

  String measurementInput(ProductMeasurement field) =>
      _measurementInputs[field] ??
      measurementUnit(field)?.display(_formData.physicalMeasurements[field]) ??
      '';

  bool isMeasurementApproximate(ProductMeasurement field) {
    final display = measurementUnit(field)!.format(_originalMeasurements[field]);
    return display.approximate && (_measurementInputs[field] ?? display.value) == display.value;
  }

  String? _measurementBaseValue(ProductMeasurement field, String input) =>
      measurementUnit(field)!.toBaseValue(input, original: _originalMeasurements[field]);

  String? measurementError(ProductMeasurement field, String input) {
    try {
      _measurementBaseValue(field, input);
      return null;
    } on FormatException catch (error) {
      return error.message;
    }
  }

  void updateMeasurement(ProductMeasurement field, String input) {
    _measurementInputs[field] = input;
    try {
      final value = _measurementBaseValue(field, input);
      updateFormData(_formData.copyWith(physicalMeasurements: {
        ..._formData.physicalMeasurements,
        field: value,
      }));
    } on FormatException {
      // Keep the raw input for validation, including when the user switches tabs.
    }
  }

  Map<String, String?> _measurementPayload({required bool editing}) {
    if (_formData.itemType != 'کالا' || _dimensionUnit == null) return {};
    final values = <String, String?>{};
    for (final field in ProductMeasurement.values) {
      final input = _measurementInputs[field];
      if (editing && input == null) continue;
      final value = input == null
          ? _formData.physicalMeasurements[field]
          : _measurementBaseValue(field, input);
      if (editing ? value == _originalMeasurements[field] : value == null) continue;
      values[field.apiKey] = value;
    }
    return values;
  }

  // Load all reference data (موازی برای بهبود عملکرد)
  Future<void> _loadReferenceData() async {
    try {
      // بارگذاری موازی تمام داده‌های مرجع
      final results = await Future.wait([
        _categoryService.getTree(businessId: businessId).catchError((_) => <Map<String, dynamic>>[]),
        _attributeService.search(businessId: businessId, limit: 100)
            .then((res) => List<Map<String, dynamic>>.from(res['items'] ?? const []))
            .catchError((_) => <Map<String, dynamic>>[]),
        _catalogSpecFieldService.list(businessId: businessId, activeOnly: true)
            .catchError((_) => <Map<String, dynamic>>[]),
        _taxService.getTaxTypes().catchError((_) => <Map<String, dynamic>>[]),
        _taxService.getTaxUnits().catchError((_) => <Map<String, dynamic>>[]),
      ]);
      
      _categories = results[0] as List<Map<String, dynamic>>;
      _attributes = results[1] as List<Map<String, dynamic>>;
      _catalogSpecFields = results[2] as List<Map<String, dynamic>>;
      _taxTypes = results[3] as List<Map<String, dynamic>>;
      _taxUnits = results[4] as List<Map<String, dynamic>>;
    } catch (e) {
      throw Exception(_l10n.prodCtrlErrorLoadingReferenceDataP0('${e}'));
    }
  }

  // Refresh categories (for use after adding/editing/deleting categories)
  Future<void> refreshCategories() async {
    try {
      _categories = await _categoryService.getTree(businessId: businessId);
      notifyListeners();
    } catch (e) {
      // Silently fail - categories will be refreshed on next form load
    }
  }

  Future<void> refreshCatalogSpecFields() async {
    try {
      _catalogSpecFields = await _catalogSpecFieldService.list(
        businessId: businessId,
        activeOnly: true,
      );
      notifyListeners();
    } catch (e) {
      // Silently fail - templates refresh on next form load
    }
  }

  Future<void> _loadPriceListsAndCurrencies() async {
    try {
      // بارگذاری موازی price lists و currencies
      final results = await Future.wait([
        _priceListService.listPriceLists(businessId: businessId, page: 1, limit: 100)
            .then((res) => List<Map<String, dynamic>>.from(res['items'] ?? const []))
            .catchError((_) => <Map<String, dynamic>>[]),
        _currencyService.listBusinessCurrencies(businessId: businessId)
            .catchError((_) => <Map<String, dynamic>>[]),
      ]);
      
      _priceLists = results[0] as List<Map<String, dynamic>>;
      _currencies = results[1] as List<Map<String, dynamic>>;
    } catch (e) {
      // ignore; optional reference data
    }
  }

  Future<void> _loadWarehouses() async {
    try {
      final warehouses = await _warehouseService.listWarehouses(businessId: businessId);
      _warehouses = warehouses.map((w) => {
        'id': w.id,
        'code': w.code,
        'name': w.name,
        'is_default': w.isDefault,
      }).toList();
    } catch (_) {
      _warehouses = [];
    }
  }

  Future<void> _loadExistingPriceItems({required int productId}) async {
    _draftPriceItems.clear();
    // Iterate over price lists and collect items for this product
    for (final pl in _priceLists) {
      final plId = (pl['id'] as num?)?.toInt();
      if (plId == null) continue;
      try {
        final items = await _priceListService.listItems(
          businessId: businessId,
          priceListId: plId,
          productId: productId,
        );
        for (final it in items) {
          _draftPriceItems.add(Map<String, dynamic>.from(it));
        }
      } catch (_) {
        // skip this price list on error
      }
    }
  }

  // Update form data
  void updateFormData(ProductFormData newData) {
    final warehouseChanged = newData.defaultWarehouseId != _formData.defaultWarehouseId;
    final trackChanged = newData.trackInventory != _formData.trackInventory;
    _formData = newData;
    _clearError();

    // Auto-save (فقط برای فرم جدید)
    if (_autoSaveEnabled && _editingProductId == null) {
      _autoSave.saveFormData(businessId, null, newData);
    }

    notifyListeners();
    if (warehouseChanged || trackChanged) {
      loadOpeningBalanceEligibility(productId: _editingProductId);
    }
  }

  // Validate form
  bool validateForm(GlobalKey<FormState> formKey) {
    final formState = formKey.currentState;
    if (formState == null) return false;
    
    // اعتبارسنجی فرم Flutter
    final isValid = formState.validate();
    
    // اعتبارسنجی اضافی با ProductFormValidator
    final ctx = formKey.currentContext;
    final l10n = ctx == null ? null : AppLocalizations.of(ctx);
    final validationErrors = l10n == null
        ? <String, String>{}
        : ProductFormValidator.validateFormData(_formData, l10n);
    if (validationErrors.isNotEmpty) {
      // نمایش اولین خطا
      final firstError = validationErrors.values.first;
      _setError(firstError);
      return false;
    }
    if (!isValid) return false;

    try {
      _measurementPayload(editing: isEditingProduct);
    } on FormatException catch (error) {
      _setError(error.message);
      return false;
    }

    return true;
  }

  Future<bool> _ensureCatalogBusinessContactReady() async {
    if (!_formData.isPublicCatalog) return true;
    try {
      final business = await BusinessApiService.getBusiness(businessId);
      final message = CatalogBusinessContactValidator.blockingMessage(business, _l10n);
      if (message.isNotEmpty) {
        _setError(message);
        return false;
      }
      return true;
    } catch (e) {
      _setError(
        _l10n.prodCtrlBusinessContactDataCouldNotBe,
      );
      return false;
    }
  }

  // Submit form (create new product only). For editing, call updateProduct.
  Future<bool> submitForm() async {
    if (!_formData.name.trim().isNotEmpty) {
      _setError(_l10n.repairShopProductNameRequired);
      return false;
    }

    if (!await _ensureCatalogBusinessContactReady()) {
      return false;
    }

    _setLoading(true);
    try {
      ProductOpeningBalanceInput? openingBalanceInput;
      try {
        openingBalanceInput = buildOpeningBalanceInput();
      } catch (e) {
        _setError(e is FormatException ? e.message : ErrorExtractor.userMessage(e));
        return false;
      }

      final payload = _formData.toPayload()
        ..addAll(_measurementPayload(editing: false));
      if (openingBalanceInput != null) {
        payload['opening_balance'] = openingBalanceInput.toJson();
      }
      // Check duplicate code if provided
      if (!_formData.autoGenerateCode) {
        final trimmedCode = _formData.code?.trim();
        if (trimmedCode != null && trimmedCode.isNotEmpty) {
          final exists = await _productService.codeExists(
            businessId: businessId,
            code: trimmedCode,
            excludeProductId: _editingProductId,
          );
          if (exists) {
            _setError(_l10n.prodCtrlThisProductServiceCodeIsAlready);
            return false;
          }
        }
      }

      // Always create in submitForm; editing handled by updateProduct
      final created = await _productService.createProduct(
        businessId: businessId,
        payload: payload,
        imageBytes: _selectedImageBytes,
        imageFilename: _selectedImageFilename,
      );
      final newId = (created['id'] as num?)?.toInt();
      _lastCreatedProductId = newId;
      if (newId != null) {
        await _saveDraftPriceItems(productId: newId);
        await _syncInventoryDimensions(newId);
      }
      
      // پاک کردن عکس انتخابی بعد از آپلود موفق
      _selectedImageBytes = null;
      _selectedImageFilename = null;
      
      // حذف draft ذخیره شده
      await _autoSave.clearFormData(businessId, null);
      
      _clearError();
      return true;
    } catch (e) {
      _setError(ErrorExtractor.userMessage(e));
      return false;
    } finally {
      _setLoading(false);
    }
  }

  // Update existing product
  Future<bool> updateProduct(int productId) async {
    if (!_formData.name.trim().isNotEmpty) {
      _setError(_l10n.repairShopProductNameRequired);
      return false;
    }

    if (!await _ensureCatalogBusinessContactReady()) {
      return false;
    }

    _setLoading(true);
    try {
      // بررسی تغییر از bulk به unique
      final oldMode = _originalInventoryMode ?? 'bulk';
      final newMode = _formData.inventoryMode ?? 'bulk';
      final convertingToUnique = (oldMode != 'unique' && newMode == 'unique');
      
      if (convertingToUnique && _formData.trackInventory) {
        // بررسی موجودی فعلی
        try {
          final stockReport = await _warehouseService.getWarehouseStockReport(
            businessId: businessId,
            productIds: [productId],
          );
          final items = stockReport['items'] as List<dynamic>? ?? [];
          final totalStock = items.fold<int>(0, (sum, item) {
            final qty = (item as Map<String, dynamic>)['quantity'] as num? ?? 0;
            return sum + qty.toInt();
          });
          
          if (totalStock > 0) {
            // موجودی دارد - باید از endpoint تبدیل استفاده شود
            // این خطا را throw می‌کنیم تا در UI نمایش داده شود
            throw Exception('CONVERSION_REQUIRES_INSTANCES:$totalStock');
          }
        } catch (e) {
          if (e.toString().contains('CONVERSION_REQUIRES_INSTANCES')) {
            // این خطا را propagate می‌کنیم
            rethrow;
          }
          // خطاهای دیگر را ignore می‌کنیم و ادامه می‌دهیم
        }
      }
      
      ProductOpeningBalanceInput? openingBalanceInput;
      try {
        openingBalanceInput = buildOpeningBalanceInput();
      } catch (e) {
        _setError(e is FormatException ? e.message : ErrorExtractor.userMessage(e));
        return false;
      }

      final payload = _formData.toPayload()
        ..addAll(_measurementPayload(editing: true));
      if (openingBalanceInput != null) {
        payload['opening_balance'] = openingBalanceInput.toJson();
      }
      // Pre-check duplicate code before sending
      if (!_formData.autoGenerateCode) {
        final trimmedCode = _formData.code?.trim();
        if (trimmedCode != null && trimmedCode.isNotEmpty) {
          final exists = await _productService.codeExists(
            businessId: businessId,
            code: trimmedCode,
            excludeProductId: productId,
          );
          if (exists) {
            _setError(_l10n.prodCtrlThisProductServiceCodeIsAlready);
            return false;
          }
        }
      }
      await _productService.updateProduct(
        businessId: businessId,
        productId: productId,
        payload: payload,
        imageBytes: _selectedImageBytes,
        imageFilename: _selectedImageFilename,
      );
      await _saveDraftPriceItems(productId: productId);
      await _syncInventoryDimensions(productId);
      
      // پاک کردن عکس انتخابی بعد از آپلود موفق
      _selectedImageBytes = null;
      _selectedImageFilename = null;
      
      // به‌روزرسانی originalInventoryMode
      _originalInventoryMode = _formData.inventoryMode ?? 'bulk';
      
      // حذف draft ذخیره شده
      await _autoSave.clearFormData(businessId, productId);
      
      _clearError();
      return true;
    } catch (e) {
      _setError(ErrorExtractor.userMessage(e));
      return false;
    } finally {
      _setLoading(false);
    }
  }
  
  // تبدیل کالا از bulk به unique
  Future<bool> convertProductToUnique(int productId) async {
    _setLoading(true);
    try {
      final result = await _warehouseService.convertProductToUnique(
        businessId: businessId,
        productId: productId,
        autoGenerateSerial: true,
        serialPrefix: _formData.code,
        createForExistingStock: true,
        trackSerial: _formData.trackSerial,
        trackBarcode: _formData.trackBarcode,
      );
      
      // به‌روزرسانی formData با مقادیر جدید
      _formData = _formData.copyWith(
        inventoryMode: 'unique',
        trackSerial: result['track_serial'] ?? _formData.trackSerial,
        trackBarcode: result['track_barcode'] ?? _formData.trackBarcode,
      );
      _originalInventoryMode = 'unique';
      
      _clearError();
      notifyListeners();
      return true;
    } catch (e) {
      _setError(ErrorExtractor.userMessage(e));
      return false;
    } finally {
      _setLoading(false);
    }
  }
  
  // بررسی اینکه آیا تبدیل نیاز است یا نه
  bool get needsConversion {
    if (_editingProductId == null) return false;
    final oldMode = _originalInventoryMode ?? 'bulk';
    final newMode = _formData.inventoryMode ?? 'bulk';
    return (oldMode != 'unique' && newMode == 'unique' && _formData.trackInventory);
  }
  
  // دریافت موجودی فعلی (برای نمایش در UI)
  Future<int?> getCurrentStock(int productId) async {
    try {
      final stockReport = await _warehouseService.getWarehouseStockReport(
        businessId: businessId,
        productIds: [productId],
      );
      final items = stockReport['items'] as List<dynamic>? ?? [];
      final totalStock = items.fold<int>(0, (sum, item) {
        final qty = (item as Map<String, dynamic>)['quantity'] as num? ?? 0;
        return sum + qty.toInt();
      });
      return totalStock;
    } catch (_) {
      return null;
    }
  }
  
  
  // مدیریت عکس
  void setProductImage(List<int> imageBytes, String filename) {
    _selectedImageBytes = imageBytes;
    _selectedImageFilename = filename;
    notifyListeners();
  }
  
  void clearProductImage() {
    _selectedImageBytes = null;
    _selectedImageFilename = null;
    _formData = _formData.copyWith(imageFileId: null, imageUrl: null);
    notifyListeners();
  }
  
  bool get hasSelectedImage => _selectedImageBytes != null && _selectedImageBytes!.isNotEmpty;
  List<int>? get selectedImageBytes => _selectedImageBytes;
  String? get selectedImageFilename => _selectedImageFilename;

  Future<void> _saveDraftPriceItems({required int productId}) async {
    Object? firstError;
    for (final it in _draftPriceItems) {
      final plId = (it['price_list_id'] as num?)?.toInt();
      if (plId == null) continue;
      final payload = {
        'product_id': productId,
        'unit_id': it['unit_id'],
        'currency_id': it['currency_id'],
        'tier_name': it['tier_name'],
        'min_qty': it['min_qty'],
        'price': it['price'],
      }..removeWhere((k, v) => v == null);
      try {
        await _priceListService.upsertItem(
          businessId: businessId,
          priceListId: plId,
          payload: payload,
        );
      } catch (e) {
        firstError ??= e;
      }
    }
    if (firstError != null) {
      throw firstError;
    }
  }

  Future<void> _syncInventoryDimensions(int productId) async {
    if ((_formData.inventoryMode ?? 'bulk') == 'unique') return;
    final ids = _formData.inventoryDimensionAttributeIds.toList()..sort();
    final original = _originalDimensionIds.toList()..sort();
    if (ids.isEmpty && original.isEmpty) return;
    if (ids.length == original.length &&
        ids.asMap().entries.every((e) => e.value == original[e.key])) {
      return;
    }
    final svc = ProductVariantService(apiClient: _apiClient);
    await svc.replaceDimensions(
      businessId: businessId,
      productId: productId,
      dimensions: [
        for (var i = 0; i < ids.length; i++)
          {
            'attribute_id': ids[i],
            'is_required': true,
            'sort_order': i + 1,
          },
      ],
    );
    _originalDimensionIds = ids.toSet();
  }

  // Reset form
  void resetForm() {
    _formData = ProductFormData();
    _originalMeasurements = const {};
    _measurementInputs.clear();
    _clearError();
    // حذف draft ذخیره شده
    _autoSave.clearFormData(businessId, _editingProductId);
    notifyListeners();
  }
  
  // فعال/غیرفعال کردن auto-save
  void setAutoSaveEnabled(bool enabled) {
    _autoSaveEnabled = enabled;
  }
  
  bool get autoSaveEnabled => _autoSaveEnabled;

  void _setLoading(bool loading) {
    _isLoading = loading;
    notifyListeners();
  }

  void _setError(String error) {
    _errorMessage = error;
    notifyListeners();
  }

  void _clearError() {
    _errorMessage = null;
  }

}
