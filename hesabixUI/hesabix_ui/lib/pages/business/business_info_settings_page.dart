import 'package:flutter/material.dart';
import 'dart:typed_data';

import 'package:dio/dio.dart' as dio;
import 'package:file_picker/file_picker.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/models/account_model.dart';
import 'package:hesabix_ui/models/business_models.dart';
import 'package:hesabix_ui/models/product_measurement.dart';
import 'package:hesabix_ui/services/account_service.dart';
import 'package:hesabix_ui/services/business_api_service.dart';
import 'package:hesabix_ui/services/currency_service.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/errors/api_error.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/responsive_helper.dart';
import '../../widgets/business_subpage_back_leading.dart';
import '../../widgets/invoice/account_tree_combobox_widget.dart';
import '../../widgets/invoice/warehouse_combobox_widget.dart';
import '../../widgets/profile/new_business/new_business_labels.dart';

class BusinessInfoSettingsPage extends StatefulWidget {
  final int businessId;

  const BusinessInfoSettingsPage({super.key, required this.businessId});

  @override
  State<BusinessInfoSettingsPage> createState() => _BusinessInfoSettingsPageState();
}
class _BusinessInfoSettingsPageState extends State<BusinessInfoSettingsPage> {
  final _formKey = GlobalKey<FormState>();

  bool _loading = true;
  bool _saving = false;
  String? _error;

  BusinessResponse? _original;

  final _nameController = TextEditingController();
  final _addressController = TextEditingController();
  final _phoneController = TextEditingController();
  final _mobileController = TextEditingController();
  final _postalCodeController = TextEditingController();
  final _nationalIdController = TextEditingController();
  final _registrationNumberController = TextEditingController();
  final _economicIdController = TextEditingController();
  final _countryController = TextEditingController();
  final _defaultPhoneRegionController = TextEditingController(text: 'IR');
  final _provinceController = TextEditingController();
  final _cityController = TextEditingController();
  final _displayTimezoneController = TextEditingController();

  BusinessType? _businessType;
  BusinessField? _businessField;
  // تنظیمات اعتبار
  bool _checkCreditEnabledByDefault = false;
  final _defaultCreditLimitController = TextEditingController();

  /// نمایش شماره تماس در API عمومی کاتالوگ کالا
  bool _publicCatalogShowContact = false;
  /// نمایش قیمت فروش پایه در API عمومی کاتالوگ
  bool _publicCatalogShowBaseSalesPrice = true;

  // تنظیمات محاسبه سود فاکتور
  String? _invoiceProfitCalculationMethod;
  String? _invoiceProfitCalculationBasis;
  String _invoiceProfitMissingPurchasePricePolicy = 'zero_cost';
  bool _invoiceProfitIncludeOverhead = false;
  String? _invoiceProfitOverheadType;
  final _invoiceProfitOverheadPercentController = TextEditingController();
  String? _invoiceProfitCalculationType;
  bool _recalculatingProfits = false;
  String? _invoiceProfitLedgerRecognitionBasis;
  /// perpetual_mixed | average_purchase_on_shortage
  String _invoiceProfitFifoShortageMode = 'perpetual_mixed';
  bool _backfillingProfitLedger = false;

  // همگام‌سازی قیمت پایه کالا از فاکتور قطعی (ارز کالا = ارز پیش‌فرض کسب‌وکار)
  bool _invoiceSyncUpdateSalesPriceEnabled = false;
  bool _invoiceSyncUpdatePurchasePriceEnabled = false;
  String? _invoiceSyncSalesPriceBasis;
  String? _invoiceSyncPurchasePriceBasis;
  String _invoiceSyncPurchasePriceMultiLinePolicy = 'weighted_average';
  /// none | draft | posted
  String _invoiceWarehouseReleaseMode = 'draft';
  /// direct_inventory | grni_two_step | grni_legacy
  String _invoicePurchaseAccountingMode = 'direct_inventory';
  String _invoiceGlobalDiscountPercentBasis = 'subtotal_after_line_discount';
  String _invoiceGlobalDiscountTaxMode = 'recalculate_tax_proportional';
  final _invoiceGlobalDiscountMaxPercentController = TextEditingController();
  final _invoiceGlobalDiscountMaxAmountController = TextEditingController();

  // سیاست موجودی منفی هنگام قطعی حواله
  bool _allowNegativeInventoryForBulk = false;
  bool _allowNegativeInventoryForUnique = false;
  bool _warehouseTransferRequirePositiveStock = true;
  ProductMeasurementUnit _productDimensionUnit = ProductMeasurementUnit.mm;
  ProductMeasurementUnit _productWeightUnit = ProductMeasurementUnit.g;

  // کالای هزینه‌شده / کالای درآمدشده
  String _geiWorkflowMode = 'simple';
  bool _geiAutoPostInSimpleMode = true;
  Account? _geiDefaultExpenseAccount;
  Account? _geiDefaultIncomeAccount;
  String _geiStockCountMode = 'goods_docs';
  bool _geiAllowManualUnitCost = false;
  bool _geiRequirePerson = false;
  final AccountService _accountService = AccountService();

  /// reject | use_default_warehouse — وقتی ردیف انبارداری بدون انبار و ثبت انبار فعال است
  String _invoiceMissingLineWarehousePolicy = 'reject';
  int? _invoiceDefaultWarehouseId;
  bool _invoiceDefaultWarehouseFillDocumentHeader = true;

  // ارز پیش‌فرض
  int? _selectedDefaultCurrencyId;
  List<Map<String, dynamic>> _currencies = [];
  bool _loadingCurrencies = false;

  // فایل‌های گرافیکی
  Uint8List? _logoBytes;
  Uint8List? _stampBytes;
  bool _uploadingLogo = false;
  bool _uploadingStamp = false;

  late final ApiClient _apiClient;
  late final CurrencyService _currencyService;

  @override
  void initState() {
    super.initState();
    _apiClient = ApiClient();
    _currencyService = CurrencyService(_apiClient);
    _loadData();
  }

  @override
  void dispose() {
    _nameController.dispose();
    _addressController.dispose();
    _phoneController.dispose();
    _mobileController.dispose();
    _postalCodeController.dispose();
    _nationalIdController.dispose();
    _registrationNumberController.dispose();
    _economicIdController.dispose();
    _countryController.dispose();
    _defaultPhoneRegionController.dispose();
    _provinceController.dispose();
    _cityController.dispose();
    _displayTimezoneController.dispose();
    _defaultCreditLimitController.dispose();
    _invoiceProfitOverheadPercentController.dispose();
    _invoiceGlobalDiscountMaxPercentController.dispose();
    _invoiceGlobalDiscountMaxAmountController.dispose();
    super.dispose();
  }

  Future<Account?> _resolveAccountByCode(String? code) async {
    final trimmed = (code ?? '').trim();
    if (trimmed.isEmpty) return null;
    try {
      final res = await _accountService.searchAccounts(
        businessId: widget.businessId,
        searchQuery: trimmed,
        limit: 30,
      );
      final items = (res['items'] as List<dynamic>?) ?? const [];
      for (final raw in items) {
        if (raw is! Map) continue;
        final account = Account.fromJson(Map<String, dynamic>.from(raw));
        if (account.code.trim() == trimmed) return account;
      }
    } catch (_) {
      // اگر جستجو شکست خورد، حداقل کد را برای نمایش نگه می‌داریم
    }
    return Account(code: trimmed, name: trimmed, accountType: '');
  }

  Future<void> _loadData() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final resp = await BusinessApiService.getBusiness(widget.businessId);
      _original = resp;
      _nameController.text = resp.name;
      _addressController.text = resp.address ?? '';
      _phoneController.text = resp.phone ?? '';
      _mobileController.text = resp.mobile ?? '';
      _postalCodeController.text = resp.postalCode ?? '';
      _nationalIdController.text = resp.nationalId ?? '';
      _registrationNumberController.text = resp.registrationNumber ?? '';
      _economicIdController.text = resp.economicId ?? '';
      _countryController.text = resp.country ?? '';
      _defaultPhoneRegionController.text = resp.defaultPhoneRegion;
      _provinceController.text = resp.province ?? '';
      _cityController.text = resp.city ?? '';
      _displayTimezoneController.text = resp.displayTimezone ?? '';
      _businessType = _resolveBusinessType(resp.businessType);
      _businessField = _resolveBusinessField(resp.businessField);
      _checkCreditEnabledByDefault = resp.checkCreditEnabledByDefault;
      _defaultCreditLimitController.text = (resp.defaultCreditLimit ?? 0).toStringAsFixed(0);
      _publicCatalogShowContact = resp.publicCatalogShowContact;
      _publicCatalogShowBaseSalesPrice = resp.publicCatalogShowBaseSalesPrice;
      // تنظیمات محاسبه سود
      _invoiceProfitCalculationMethod = resp.invoiceProfitCalculationMethod ?? 'automatic';
      _invoiceProfitCalculationBasis = resp.invoiceProfitCalculationBasis ?? 'purchase_price';
      _invoiceProfitMissingPurchasePricePolicy = resp.invoiceProfitMissingPurchasePricePolicy;
      _invoiceProfitIncludeOverhead = resp.invoiceProfitIncludeOverhead;
      _invoiceProfitOverheadType = resp.invoiceProfitOverheadType ?? 'none';
      _invoiceProfitOverheadPercentController.text = (resp.invoiceProfitOverheadPercent ?? 0).toStringAsFixed(2);
      _invoiceProfitCalculationType = resp.invoiceProfitCalculationType ?? 'gross';
      _invoiceProfitLedgerRecognitionBasis =
          resp.invoiceProfitLedgerRecognitionBasis ?? 'warehouse_document_posting';
      _invoiceProfitFifoShortageMode = resp.invoiceProfitFifoShortageMode;
      _invoiceSyncUpdateSalesPriceEnabled = resp.invoiceSyncUpdateSalesPriceEnabled;
      _invoiceSyncUpdatePurchasePriceEnabled = resp.invoiceSyncUpdatePurchasePriceEnabled;
      _invoiceSyncSalesPriceBasis = resp.invoiceSyncSalesPriceBasis ?? 'net_after_line_discount';
      _invoiceSyncPurchasePriceBasis = resp.invoiceSyncPurchasePriceBasis ?? 'net_after_line_discount';
      _invoiceSyncPurchasePriceMultiLinePolicy = resp.invoiceSyncPurchasePriceMultiLinePolicy;
      _invoiceWarehouseReleaseMode = resp.invoiceWarehouseReleaseMode;
      _invoicePurchaseAccountingMode = resp.invoicePurchaseAccountingMode;
      _invoiceGlobalDiscountPercentBasis = resp.invoiceGlobalDiscountPercentBasis;
      _invoiceGlobalDiscountTaxMode = resp.invoiceGlobalDiscountTaxMode;
      _invoiceGlobalDiscountMaxPercentController.text =
          resp.invoiceGlobalDiscountMaxPercent != null
              ? resp.invoiceGlobalDiscountMaxPercent!.toString()
              : '';
      _invoiceGlobalDiscountMaxAmountController.text =
          resp.invoiceGlobalDiscountMaxAmount != null
              ? resp.invoiceGlobalDiscountMaxAmount!.toStringAsFixed(0)
              : '';
      _allowNegativeInventoryForBulk = resp.allowNegativeInventoryForBulk;
      _productDimensionUnit = ProductMeasurementUnit.dimensionFromCode(
        resp.productDimensionUnit,
      );
      _productWeightUnit = ProductMeasurementUnit.weightFromCode(
        resp.productWeightUnit,
      );
      _allowNegativeInventoryForUnique = resp.allowNegativeInventoryForUnique;
      _warehouseTransferRequirePositiveStock = resp.warehouseTransferRequirePositiveStock;
      _geiWorkflowMode = resp.goodsExpenseIncomeWorkflowMode;
      _geiAutoPostInSimpleMode = resp.goodsExpenseIncomeAutoPostInSimpleMode;
      final geiAccounts = await Future.wait([
        _resolveAccountByCode(resp.goodsExpenseIncomeDefaultExpenseAccountCode),
        _resolveAccountByCode(resp.goodsExpenseIncomeDefaultIncomeAccountCode),
      ]);
      _geiDefaultExpenseAccount = geiAccounts[0];
      _geiDefaultIncomeAccount = geiAccounts[1];
      _geiStockCountMode = resp.goodsExpenseIncomeStockCountMode;
      _geiAllowManualUnitCost = resp.goodsExpenseIncomeAllowManualUnitCost;
      _geiRequirePerson = resp.goodsExpenseIncomeRequirePerson;
      _invoiceMissingLineWarehousePolicy = resp.invoiceMissingLineWarehousePolicy;
      _invoiceDefaultWarehouseId = resp.invoiceDefaultWarehouseId;
      _invoiceDefaultWarehouseFillDocumentHeader = resp.invoiceDefaultWarehouseFillDocumentHeader;

      // بررسی اینکه آیا کسب‌وکار ارز پیش‌فرض دارد یا نه
      if (resp.defaultCurrency == null) {
        // اگر ارز پیش‌فرض ندارد، لیست ارزها را بارگذاری کن
        await _loadCurrencies();
      }

      // بارگذاری پیش‌نمایش لوگو و مهر در صورت وجود
      await _loadBrandingImages(resp);
    } catch (e) {
      _error = mounted ? ErrorExtractor.forContext(e, context) : ErrorExtractor.userMessage(e);
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
        });
      }
    }
  }

  BusinessType? _resolveBusinessType(String value) {
    for (final t in BusinessType.values) {
      if (t.displayName == value) return t;
    }
    return null;
  }

  BusinessField? _resolveBusinessField(String value) {
    for (final f in BusinessField.values) {
      if (f.displayName == value) return f;
    }
    return null;
  }

  Future<void> _loadCurrencies() async {
    setState(() {
      _loadingCurrencies = true;
    });
    try {
      final currencies = await _currencyService.listCurrencies();
      setState(() {
        _currencies = currencies;
        _loadingCurrencies = false;
      });
    } catch (e) {
      setState(() {
        _loadingCurrencies = false;
      });
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).bizInfoErrorLoadingCurrenciesP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  Map<String, dynamic> _buildUpdatePayload() {
    final orig = _original!;
    final payload = <String, dynamic>{};

    if (_nameController.text.trim() != orig.name) payload['name'] = _nameController.text.trim();
    if (_businessType != null && _businessType!.displayName != orig.businessType) {
      payload['business_type'] = _businessType!.displayName;
    }
    if (_businessField != null && _businessField!.displayName != orig.businessField) {
      payload['business_field'] = _businessField!.displayName;
    }
    final addr = _addressController.text.trim();
    if ((orig.address ?? '') != addr) payload['address'] = addr.isEmpty ? null : addr;
    final phone = _phoneController.text.trim();
    if ((orig.phone ?? '') != phone) payload['phone'] = phone.isEmpty ? null : phone;
    final mobile = _mobileController.text.trim();
    if ((orig.mobile ?? '') != mobile) payload['mobile'] = mobile.isEmpty ? null : mobile;
    final postal = _postalCodeController.text.trim();
    if ((orig.postalCode ?? '') != postal) payload['postal_code'] = postal.isEmpty ? null : postal;
    final nid = _nationalIdController.text.trim();
    if ((orig.nationalId ?? '') != nid) payload['national_id'] = nid.isEmpty ? null : nid;
    final reg = _registrationNumberController.text.trim();
    if ((orig.registrationNumber ?? '') != reg) payload['registration_number'] = reg.isEmpty ? null : reg;
    final eco = _economicIdController.text.trim();
    if ((orig.economicId ?? '') != eco) payload['economic_id'] = eco.isEmpty ? null : eco;
    final country = _countryController.text.trim();
    if ((orig.country ?? '') != country) payload['country'] = country.isEmpty ? null : country;
    final phoneRegion = _defaultPhoneRegionController.text.trim().toUpperCase();
    if (orig.defaultPhoneRegion != phoneRegion) {
      payload['default_phone_region'] = phoneRegion;
    }
    final province = _provinceController.text.trim();
    if ((orig.province ?? '') != province) payload['province'] = province.isEmpty ? null : province;
    final city = _cityController.text.trim();
    if ((orig.city ?? '') != city) payload['city'] = city.isEmpty ? null : city;
    final displayTz = _displayTimezoneController.text.trim();
    if ((orig.displayTimezone ?? '') != displayTz) {
      payload['display_timezone'] = displayTz.isEmpty ? null : displayTz;
    }
    // تنظیمات اعتبار
    final defaultCreditLimitStr = _defaultCreditLimitController.text.trim();
    final parsedLimit = double.tryParse(defaultCreditLimitStr.replaceAll(',', ''));
    if ((orig.defaultCreditLimit ?? 0) != (parsedLimit ?? 0)) {
      payload['default_credit_limit'] = parsedLimit;
    }
    if (orig.checkCreditEnabledByDefault != _checkCreditEnabledByDefault) {
      payload['check_credit_enabled_by_default'] = _checkCreditEnabledByDefault;
    }
    if (orig.publicCatalogShowContact != _publicCatalogShowContact) {
      payload['public_catalog_show_contact'] = _publicCatalogShowContact;
    }
    if (orig.publicCatalogShowBaseSalesPrice != _publicCatalogShowBaseSalesPrice) {
      payload['public_catalog_show_base_sales_price'] = _publicCatalogShowBaseSalesPrice;
    }
    // تنظیمات محاسبه سود
    if (_invoiceProfitCalculationMethod != null && _invoiceProfitCalculationMethod != orig.invoiceProfitCalculationMethod) {
      payload['invoice_profit_calculation_method'] = _invoiceProfitCalculationMethod;
    }
    if (_invoiceProfitCalculationBasis != null && _invoiceProfitCalculationBasis != orig.invoiceProfitCalculationBasis) {
      payload['invoice_profit_calculation_basis'] = _invoiceProfitCalculationBasis;
    }
    if (_invoiceProfitMissingPurchasePricePolicy != orig.invoiceProfitMissingPurchasePricePolicy) {
      payload['invoice_profit_missing_purchase_price_policy'] = _invoiceProfitMissingPurchasePricePolicy;
    }
    if (_invoiceProfitIncludeOverhead != orig.invoiceProfitIncludeOverhead) {
      payload['invoice_profit_include_overhead'] = _invoiceProfitIncludeOverhead;
    }
    if (_invoiceProfitOverheadType != null && _invoiceProfitOverheadType != orig.invoiceProfitOverheadType) {
      payload['invoice_profit_overhead_type'] = _invoiceProfitOverheadType;
    }
    final overheadPercentStr = _invoiceProfitOverheadPercentController.text.trim();
    final parsedOverheadPercent = double.tryParse(overheadPercentStr.replaceAll(',', ''));
    if (parsedOverheadPercent != null && parsedOverheadPercent != (orig.invoiceProfitOverheadPercent ?? 0)) {
      payload['invoice_profit_overhead_percent'] = parsedOverheadPercent;
    }
    if (_invoiceProfitCalculationType != null && _invoiceProfitCalculationType != orig.invoiceProfitCalculationType) {
      payload['invoice_profit_calculation_type'] = _invoiceProfitCalculationType;
    }
    final origLedgerBasis =
        orig.invoiceProfitLedgerRecognitionBasis ?? 'warehouse_document_posting';
    if (_invoiceProfitLedgerRecognitionBasis != null &&
        _invoiceProfitLedgerRecognitionBasis != origLedgerBasis) {
      payload['invoice_profit_ledger_recognition_basis'] = _invoiceProfitLedgerRecognitionBasis;
    }
    if (_invoiceProfitFifoShortageMode != orig.invoiceProfitFifoShortageMode) {
      payload['invoice_profit_fifo_shortage_mode'] = _invoiceProfitFifoShortageMode;
    }
    if (_invoiceSyncUpdateSalesPriceEnabled != orig.invoiceSyncUpdateSalesPriceEnabled) {
      payload['invoice_sync_update_sales_price_enabled'] = _invoiceSyncUpdateSalesPriceEnabled;
    }
    if (_invoiceSyncUpdatePurchasePriceEnabled != orig.invoiceSyncUpdatePurchasePriceEnabled) {
      payload['invoice_sync_update_purchase_price_enabled'] = _invoiceSyncUpdatePurchasePriceEnabled;
    }
    if (_invoiceSyncSalesPriceBasis != null && _invoiceSyncSalesPriceBasis != orig.invoiceSyncSalesPriceBasis) {
      payload['invoice_sync_sales_price_basis'] = _invoiceSyncSalesPriceBasis;
    }
    if (_invoiceSyncPurchasePriceBasis != null && _invoiceSyncPurchasePriceBasis != orig.invoiceSyncPurchasePriceBasis) {
      payload['invoice_sync_purchase_price_basis'] = _invoiceSyncPurchasePriceBasis;
    }
    if (_invoiceSyncPurchasePriceMultiLinePolicy != orig.invoiceSyncPurchasePriceMultiLinePolicy) {
      payload['invoice_sync_purchase_price_multi_line_policy'] = _invoiceSyncPurchasePriceMultiLinePolicy;
    }
    if (_invoiceWarehouseReleaseMode != orig.invoiceWarehouseReleaseMode) {
      payload['invoice_warehouse_release_mode'] = _invoiceWarehouseReleaseMode;
    }
    if (_invoicePurchaseAccountingMode != orig.invoicePurchaseAccountingMode) {
      payload['invoice_purchase_accounting_mode'] = _invoicePurchaseAccountingMode;
    }
    if (_invoiceGlobalDiscountPercentBasis != orig.invoiceGlobalDiscountPercentBasis) {
      payload['invoice_global_discount_percent_basis'] = _invoiceGlobalDiscountPercentBasis;
    }
    if (_invoiceGlobalDiscountTaxMode != orig.invoiceGlobalDiscountTaxMode) {
      payload['invoice_global_discount_tax_mode'] = _invoiceGlobalDiscountTaxMode;
    }
    final maxPctStr = _invoiceGlobalDiscountMaxPercentController.text.trim();
    final maxPctParsed = double.tryParse(maxPctStr.replaceAll(',', ''));
    final origPct = orig.invoiceGlobalDiscountMaxPercent;
    if ((maxPctParsed ?? -1) != (origPct ?? -1)) {
      payload['invoice_global_discount_max_percent'] = maxPctParsed;
    }
    final maxAmtStr = _invoiceGlobalDiscountMaxAmountController.text.trim();
    final maxAmtParsed = double.tryParse(maxAmtStr.replaceAll(',', ''));
    final origAmt = orig.invoiceGlobalDiscountMaxAmount;
    if ((maxAmtParsed ?? -1) != (origAmt ?? -1)) {
      payload['invoice_global_discount_max_amount'] = maxAmtParsed;
    }
    if (_allowNegativeInventoryForBulk != orig.allowNegativeInventoryForBulk) {
      payload['allow_negative_inventory_for_bulk'] = _allowNegativeInventoryForBulk;
    }
    if (_productDimensionUnit.code != orig.productDimensionUnit) {
      payload['product_dimension_unit'] = _productDimensionUnit.code;
    }
    if (_productWeightUnit.code != orig.productWeightUnit) {
      payload['product_weight_unit'] = _productWeightUnit.code;
    }
    if (_allowNegativeInventoryForUnique != orig.allowNegativeInventoryForUnique) {
      payload['allow_negative_inventory_for_unique'] = _allowNegativeInventoryForUnique;
    }
    if (_warehouseTransferRequirePositiveStock != orig.warehouseTransferRequirePositiveStock) {
      payload['warehouse_transfer_require_positive_stock'] = _warehouseTransferRequirePositiveStock;
    }
    if (_geiWorkflowMode != orig.goodsExpenseIncomeWorkflowMode) {
      payload['goods_expense_income_workflow_mode'] = _geiWorkflowMode;
    }
    if (_geiAutoPostInSimpleMode != orig.goodsExpenseIncomeAutoPostInSimpleMode) {
      payload['goods_expense_income_auto_post_in_simple_mode'] = _geiAutoPostInSimpleMode;
    }
    final geiExp = (_geiDefaultExpenseAccount?.code ?? '').trim();
    if (geiExp.isNotEmpty && geiExp != orig.goodsExpenseIncomeDefaultExpenseAccountCode) {
      payload['goods_expense_income_default_expense_account_code'] = geiExp;
    }
    final geiInc = (_geiDefaultIncomeAccount?.code ?? '').trim();
    if (geiInc.isNotEmpty && geiInc != orig.goodsExpenseIncomeDefaultIncomeAccountCode) {
      payload['goods_expense_income_default_income_account_code'] = geiInc;
    }
    if (_geiStockCountMode != orig.goodsExpenseIncomeStockCountMode) {
      payload['goods_expense_income_stock_count_mode'] = _geiStockCountMode;
    }
    if (_geiAllowManualUnitCost != orig.goodsExpenseIncomeAllowManualUnitCost) {
      payload['goods_expense_income_allow_manual_unit_cost'] = _geiAllowManualUnitCost;
    }
    if (_geiRequirePerson != orig.goodsExpenseIncomeRequirePerson) {
      payload['goods_expense_income_require_person'] = _geiRequirePerson;
    }
    if (_invoiceMissingLineWarehousePolicy != orig.invoiceMissingLineWarehousePolicy) {
      payload['invoice_missing_line_warehouse_policy'] = _invoiceMissingLineWarehousePolicy;
    }
    if ((_invoiceDefaultWarehouseId ?? -1) != (orig.invoiceDefaultWarehouseId ?? -1)) {
      payload['invoice_default_warehouse_id'] = _invoiceDefaultWarehouseId;
    }
    if (_invoiceDefaultWarehouseFillDocumentHeader != orig.invoiceDefaultWarehouseFillDocumentHeader) {
      payload['invoice_default_warehouse_fill_document_header'] =
          _invoiceDefaultWarehouseFillDocumentHeader;
    }

    // ارز پیش‌فرض (فقط اگر کسب‌وکار ارز پیش‌فرض ندارد)
    if (orig.defaultCurrency == null && _selectedDefaultCurrencyId != null) {
      payload['default_currency_id'] = _selectedDefaultCurrencyId;
    }

    return payload;
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    if (_original == null) return;
    final payload = _buildUpdatePayload();
    if (payload.isEmpty) {
      if (mounted) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).bizInfoNoChange);
      }
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final resp = await _apiClient.put('/api/v1/businesses/${widget.businessId}', data: payload);
      if (resp.data['success'] == true) {
        if (mounted) {
          SnackBarHelper.show(context, message: AppLocalizations.of(context).bizInfoSavedSuccessfully);
          context.go('/business/${widget.businessId}/settings');
        }
      } else {
        throw Exception(resp.data['message'] ?? AppLocalizations.of(context).bizInfoErrorSavingChanges);
      }
    } catch (e) {
      final msg = ErrorExtractor.forContext(e, context);
      setState(() {
        _error = msg;
      });
      if (mounted) {
        SnackBarHelper.showError(context, message: msg);
      }
    } finally {
      if (mounted) {
        setState(() {
          _saving = false;
        });
      }
    }
  }

  Future<void> _loadBrandingImages(BusinessResponse resp) async {
    _logoBytes = null;
    _stampBytes = null;
    try {
      if (resp.logoFileId != null && resp.logoFileId!.isNotEmpty) {
        final res = await _apiClient.get<List<int>>(
          '/api/v1/businesses/${widget.businessId}/logo',
          options: dio.Options(responseType: dio.ResponseType.bytes),
        );
        final data = res.data;
        if (data != null && data.isNotEmpty) {
          _logoBytes = Uint8List.fromList(data);
        }
      }
    } catch (_) {
      _logoBytes = null;
    }
    try {
      if (resp.stampFileId != null && resp.stampFileId!.isNotEmpty) {
        final res = await _apiClient.get<List<int>>(
          '/api/v1/businesses/${widget.businessId}/stamp',
          options: dio.Options(responseType: dio.ResponseType.bytes),
        );
        final data = res.data;
        if (data != null && data.isNotEmpty) {
          _stampBytes = Uint8List.fromList(data);
        }
      }
    } catch (_) {
      _stampBytes = null;
    }
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _pickAndUploadLogo() async {
    if (_uploadingLogo) return;
    setState(() {
      _uploadingLogo = true;
    });
    try {
      final res = await FilePicker.platform.pickFiles(type: FileType.image, withData: true);
      final f = res?.files.isNotEmpty == true ? res!.files.first : null;
      if (f == null || f.bytes == null) return;
      final bytes = f.bytes!;
      await BusinessApiService.uploadLogo(
        businessId: widget.businessId,
        filename: f.name,
        bytes: bytes,
      );
      _logoBytes = Uint8List.fromList(bytes);
      if (mounted) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).bizInfoLogoSavedSuccessfully);
      }
    } on dio.DioException catch (e) {
      if (mounted) {
        await _handleUploadError(e);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
      }
    } finally {
      if (mounted) {
        setState(() {
          _uploadingLogo = false;
        });
      }
    }
  }

  Future<void> _pickAndUploadStamp() async {
    if (_uploadingStamp) return;
    setState(() {
      _uploadingStamp = true;
    });
    try {
      final res = await FilePicker.platform.pickFiles(type: FileType.image, withData: true);
      final f = res?.files.isNotEmpty == true ? res!.files.first : null;
      if (f == null || f.bytes == null) return;
      final bytes = f.bytes!;
      await BusinessApiService.uploadStamp(
        businessId: widget.businessId,
        filename: f.name,
        bytes: bytes,
      );
      _stampBytes = Uint8List.fromList(bytes);
      if (mounted) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).bizInfoStampSignatureSavedSuccessfully);
      }
    } on dio.DioException catch (e) {
      if (mounted) {
        await _handleUploadError(e);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
      }
    } finally {
      if (mounted) {
        setState(() {
          _uploadingStamp = false;
        });
      }
    }
  }

  /// خطای ساختاریافتهٔ API (بعد از interceptor) یا `response.data['error']`.
  Map<String, dynamic>? _uploadErrorPayload(dio.DioException e) {
    final inner = e.error;
    if (inner is ApiErrorDetails && inner.details != null) {
      return Map<String, dynamic>.from(inner.details!);
    }
    final r = e.response?.data;
    if (r is Map) {
      final err = r['error'];
      if (err is Map) {
        return Map<String, dynamic>.from(err);
      }
    }
    return null;
  }

  Future<void> _handleUploadError(dio.DioException e) async {
    final err = _uploadErrorPayload(e);
    if (err != null) {
      final code = err['code'] as String?;
      if (code == 'STORAGE_LIMIT_EXCEEDED') {
        if (mounted) {
          await _showStorageLimitDialog(err);
        }
        return;
      }
      if (code == 'NO_ACTIVE_STORAGE_PLAN') {
        if (mounted) {
          await _showNoStoragePlanDialog(err);
        }
        return;
      }
      if (code == 'FILE_SIZE_EXCEEDED') {
        if (mounted) {
          final msg = err['message'] as String? ?? AppLocalizations.of(context).bizInfoTheFileIsTooLarge;
          SnackBarHelper.showError(context, message: msg);
        }
        return;
      }
      final otherMsg = err['message'] as String?;
      if (otherMsg != null && otherMsg.isNotEmpty) {
        if (mounted) {
          SnackBarHelper.showError(context, message: otherMsg);
        }
        return;
      }
    }

    var errorMessage = ErrorExtractor.forContext(e, context);
    final response = e.response;
    if (response?.data is Map) {
      final data = response!.data as Map<String, dynamic>;
      if (data.containsKey('message') && data['message'] is String) {
        errorMessage = data['message'] as String;
      } else if (data.containsKey('error') && data['error'] is Map) {
        final errorMap = data['error'] as Map;
        if (errorMap.containsKey('message') && errorMap['message'] is String) {
          errorMessage = errorMap['message'] as String;
        }
      }
    }
    if (mounted) {
      SnackBarHelper.showError(context, message: errorMessage);
    }
  }

  Future<void> _showNoStoragePlanDialog(Map<String, dynamic> error) async {
    final msg = error['message'] as String? ??
        AppLocalizations.of(context).bizInfoThisBusinessHasNoActiveStorage;
    final theme = Theme.of(context);
    final stateContext = context;
    await showDialog<void>(
      context: stateContext,
      builder: (dialogContext) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: theme.colorScheme.errorContainer.withValues(alpha: 0.4),
                shape: BoxShape.circle,
              ),
              child: Icon(
                Icons.cloud_off_outlined,
                color: theme.colorScheme.error,
                size: 28,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                AppLocalizations.of(context).bizInfoStoragePlan,
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 18),
              ),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Text(
            msg,
            style: theme.textTheme.bodyLarge?.copyWith(
              height: 1.6,
              color: theme.colorScheme.onSurface,
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: Text(AppLocalizations.of(context).bizInfoClose),
          ),
          FilledButton.icon(
            onPressed: () {
              Navigator.pop(dialogContext);
              if (stateContext.mounted) {
                stateContext.go('/business/${widget.businessId}/storage-files');
              }
            },
            icon: const Icon(Icons.storage_outlined),
            label: Text(AppLocalizations.of(context).bizInfoManageStorageAndPlans),
          ),
        ],
      ),
    );
  }

  Future<void> _showStorageLimitDialog(Map<String, dynamic> error) async {
    final totalLimit = (error['total_limit_gb'] as num?)?.toDouble() ?? 0.0;
    final currentUsage = (error['current_usage_gb'] as num?)?.toDouble() ?? 0.0;
    final available = (error['available_gb'] as num?)?.toDouble() ?? 0.0;
    final overUsage = (error['over_usage_gb'] as num?)?.toDouble() ?? 0.0;
    final required = (error['required_gb'] as num?)?.toDouble() ?? 0.0;
    
    final theme = Theme.of(context);
    
    await showDialog(
      context: context,
      builder: (context) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                const Color(0xFFFF9800).withValues(alpha: 0.15),
                const Color(0xFFFF9800).withValues(alpha: 0.05),
              ],
            ),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFF9800).withValues(alpha: 0.2),
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  Icons.warning_amber_rounded,
                  color: Color(0xFFFF9800),
                  size: 32,
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Text(
                  AppLocalizations.of(context).bizInfoStorageLimit,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 20,
                  ),
                ),
              ),
            ],
          ),
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                error['message'] as String? ?? AppLocalizations.of(context).bizInfoTheFileExceedsTheStorageLimit,
                style: theme.textTheme.bodyLarge?.copyWith(
                  height: 1.6,
                  color: theme.colorScheme.onSurface,
                ),
              ),
              const SizedBox(height: 24),
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [
                      theme.colorScheme.primaryContainer.withValues(alpha: 0.3),
                      theme.colorScheme.primaryContainer.withValues(alpha: 0.1),
                    ],
                  ),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(
                    color: theme.colorScheme.primary.withValues(alpha: 0.2),
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _buildInfoRow(AppLocalizations.of(context).storageFilesTotalLimit, '${totalLimit.toStringAsFixed(3)} GB', theme),
                    const SizedBox(height: 12),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesUsed, '${currentUsage.toStringAsFixed(3)} GB', theme),
                    const SizedBox(height: 12),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesAvailable, '${available.toStringAsFixed(3)} GB', theme),
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 16),
                      child: Divider(),
                    ),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesRequiredSize, '${required.toStringAsFixed(3)} GB', theme, isHighlight: true),
                    const SizedBox(height: 12),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesExtraSize, '${overUsage.toStringAsFixed(3)} GB', theme, isHighlight: true, isError: true),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.lightbulb_outline_rounded,
                      color: theme.colorScheme.primary,
                      size: 24,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).bizInfoUpgradeYourStoragePlanToUpload,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.onSurface.withValues(alpha: 0.8),
                          height: 1.5,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            style: TextButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
            ),
            child: Text(AppLocalizations.of(context).bizInfoGotIt),
          ),
        ],
      ),
    );
  }

  Widget _buildInfoRow(String label, String value, ThemeData theme, {bool isHighlight = false, bool isError = false}) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Row(
          children: [
            Container(
              width: 8,
              height: 8,
              decoration: BoxDecoration(
                color: isError
                    ? const Color(0xFFEF5350)
                    : isHighlight
                        ? theme.colorScheme.primary
                        : theme.colorScheme.onSurface.withValues(alpha: 0.4),
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 10),
            Text(
              label,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.8),
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ),
        Text(
          value,
          style: theme.textTheme.bodyLarge?.copyWith(
            fontWeight: isHighlight ? FontWeight.w700 : FontWeight.w600,
            color: isError
                ? const Color(0xFFEF5350)
                : isHighlight
                    ? theme.colorScheme.primary
                    : theme.colorScheme.onSurface,
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;

    if (_loading) {
      return Scaffold(
        appBar: AppBar(
          title: Text(t.businessSettings),
          leading: businessSubpageBackLeading(context, widget.businessId),
        ),
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    if (_error != null) {
      return Scaffold(
        appBar: AppBar(
          title: Text(t.businessSettings),
          leading: businessSubpageBackLeading(context, widget.businessId),
        ),
        body: Center(child: Text(_error!)),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(t.businessSettings),
        leading: businessSubpageBackLeading(context, widget.businessId),
        actions: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
            child: FilledButton.icon(
              onPressed: _saving ? null : _save,
              icon: _saving ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.save),
              label: Text(t.save),
            ),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildSectionTitle(t.generalSettings, cs),
              const SizedBox(height: 8),
              _buildTextField(controller: _nameController, label: t.businessName, required: true),
              const SizedBox(height: 12),
              LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    return Column(
                      children: [
                        _buildBusinessTypeDropdown(t),
                        const SizedBox(height: 12),
                        _buildBusinessFieldDropdown(t),
                      ],
                    );
                  } else {
                    return Row(
                      children: [
                        Expanded(child: _buildBusinessTypeDropdown(t)),
                        const SizedBox(width: 12),
                        Expanded(child: _buildBusinessFieldDropdown(t)),
                      ],
                    );
                  }
                },
              ),

              const SizedBox(height: 24),
              _buildSectionTitle(t.businessContactInfo, cs),
              const SizedBox(height: 8),
              _buildTextField(controller: _addressController, label: t.address, maxLines: 2),
              const SizedBox(height: 12),
              LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    return Column(
                      children: [
                        _buildTextField(controller: _phoneController, label: t.phone),
                        const SizedBox(height: 12),
                        _buildTextField(controller: _mobileController, label: t.mobile),
                      ],
                    );
                  } else {
                    return Row(
                      children: [
                        Expanded(child: _buildTextField(controller: _phoneController, label: t.phone)),
                        const SizedBox(width: 12),
                        Expanded(child: _buildTextField(controller: _mobileController, label: t.mobile)),
                      ],
                    );
                  }
                },
              ),
              const SizedBox(height: 12),
              _buildTextField(controller: _postalCodeController, label: t.postalCode),
              const SizedBox(height: 8),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(t.publicCatalogShowContactTitle),
                subtitle: Text(t.publicCatalogShowContactSubtitle),
                value: _publicCatalogShowContact,
                onChanged: (v) {
                  setState(() => _publicCatalogShowContact = v);
                },
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(t.publicCatalogShowBaseSalesPriceTitle),
                subtitle: Text(t.publicCatalogShowBaseSalesPriceSubtitle),
                value: _publicCatalogShowBaseSalesPrice,
                onChanged: (v) {
                  setState(() => _publicCatalogShowBaseSalesPrice = v);
                },
              ),

              const SizedBox(height: 24),
              _buildSectionTitle(t.businessLegalInfo, cs),
              const SizedBox(height: 8),
              LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    return Column(
                      children: [
                        _buildTextField(controller: _nationalIdController, label: t.nationalId),
                        const SizedBox(height: 12),
                        _buildTextField(controller: _registrationNumberController, label: t.registrationNumber),
                      ],
                    );
                  } else {
                    return Row(
                      children: [
                        Expanded(child: _buildTextField(controller: _nationalIdController, label: t.nationalId)),
                        const SizedBox(width: 12),
                        Expanded(child: _buildTextField(controller: _registrationNumberController, label: t.registrationNumber)),
                      ],
                    );
                  }
                },
              ),
              const SizedBox(height: 12),
              _buildTextField(controller: _economicIdController, label: t.economicId),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).bizInfoBusinessLogoAndStamp, cs),
              const SizedBox(height: 8),
              LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    return Column(
                      children: [
                        _buildLogoCard(cs),
                        const SizedBox(height: 12),
                        _buildStampCard(cs),
                      ],
                    );
                  } else {
                    return Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(child: _buildLogoCard(cs)),
                        const SizedBox(width: 12),
                        Expanded(child: _buildStampCard(cs)),
                      ],
                    );
                  }
                },
              ),

              const SizedBox(height: 24),
              _buildSectionTitle(t.businessGeographicInfo, cs),
              const SizedBox(height: 8),
              LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    return Column(
                      children: [
                        _buildTextField(controller: _countryController, label: t.country),
                        const SizedBox(height: 12),
                        _buildTextField(controller: _provinceController, label: t.province),
                      ],
                    );
                  } else {
                    return Row(
                      children: [
                        Expanded(child: _buildTextField(controller: _countryController, label: t.country)),
                        const SizedBox(width: 12),
                        Expanded(child: _buildTextField(controller: _provinceController, label: t.province)),
                      ],
                    );
                  }
                },
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _defaultPhoneRegionController,
                textCapitalization: TextCapitalization.characters,
                maxLength: 2,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoDefaultRegionForLocalNumbers,
                  hintText: 'IR',
                  helperText: AppLocalizations.of(context).bizInfoTwoLetterCountryCodeSuchAs,
                  counterText: '',
                ),
                validator: (value) {
                  final region = (value ?? '').trim();
                  if (!RegExp(r'^[A-Za-z]{2}$').hasMatch(region)) {
                    return AppLocalizations.of(context).bizInfEnterAValidTwoLetterCountry;
                  }
                  return null;
                },
              ),
              const SizedBox(height: 12),
              _buildTextField(controller: _cityController, label: t.city),
              const SizedBox(height: 12),
              _buildTextField(
                controller: _displayTimezoneController,
                label: AppLocalizations.of(context).bizInfoDisplayTimeZone,
                hint: 'Asia/Tehran',
                helperText: AppLocalizations.of(context).bizInfoEmptySystemDefaultIanaFormatFor,
              ),
              
              // بخش ارز پیش‌فرض (فقط برای کسب‌وکارهایی که ارز پیش‌فرض ندارند)
              if (_original?.defaultCurrency == null) ...[
                const SizedBox(height: 24),
                _buildSectionTitle(AppLocalizations.of(context).defaultCurrency, cs),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: cs.surfaceContainerHighest.withValues(alpha: 0.3),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: cs.primary.withValues(alpha: 0.3),
                      width: 1.5,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.info_outline, color: cs.primary, size: 20),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              AppLocalizations.of(context).bizInfoThisBusinessHasNoDefaultCurrency,
                              style: TextStyle(
                                color: cs.onSurface,
                                fontSize: 13,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      if (_loadingCurrencies)
                        const Center(child: CircularProgressIndicator())
                      else
                        DropdownButtonFormField<int>(
                          value: _selectedDefaultCurrencyId,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).bizInfoDefaultCurrency,
                            border: OutlineInputBorder(),
                            helperText: AppLocalizations.of(context).bizInfoThisCurrencyIsUsedByDefault,
                          ),
                          items: _currencies.map((currency) {
                            return DropdownMenuItem<int>(
                              value: currency['id'] as int,
                              child: Text('${currency['title']} (${currency['code']})'),
                            );
                          }).toList(),
                          onChanged: (value) {
                            setState(() {
                              _selectedDefaultCurrencyId = value;
                            });
                          },
                          validator: (value) {
                            if (value == null) {
                              return AppLocalizations.of(context).bizInfPleaseSelectTheDefaultCurrency;
                            }
                            return null;
                          },
                        ),
                    ],
                  ),
                ),
              ],
              
              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).bizInfCustomerCreditSettings, cs),
              const SizedBox(height: 8),
              SwitchListTile(
                title: Text(AppLocalizations.of(context).bizInfoCustomerCreditCheckDefault),
                subtitle: Text(AppLocalizations.of(context).bizInfoWhenEnabledCustomerCreditIsChecked),
                value: _checkCreditEnabledByDefault,
                onChanged: (v) => setState(() => _checkCreditEnabledByDefault = v),
              ),
              const SizedBox(height: 8),
              TextFormField(
                controller: _defaultCreditLimitController,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoDefaultCreditLimitRial,
                  border: OutlineInputBorder(),
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
              ),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).bizInfInvoiceProfitCalculationSettings, cs),
              const SizedBox(height: 8),
              _buildProfitCalculationSettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).bizInfUpdateProductPriceFromInvoice, cs),
              const SizedBox(height: 8),
              _buildInvoicePriceSyncSettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).businessSettingsInvoiceGlobalDiscountTitle, cs),
              const SizedBox(height: 8),
              _buildInvoiceGlobalDiscountBusinessSettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).invoiceWarehouseReleaseBusinessTitle, cs),
              const SizedBox(height: 8),
              _buildInvoiceWarehouseReleaseSettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).invoicePurchaseAccountingBusinessTitle, cs),
              const SizedBox(height: 8),
              _buildInvoicePurchaseAccountingSettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).invoiceMissingLineWarehousePolicySectionTitle, cs),
              const SizedBox(height: 8),
              _buildInvoiceMissingLineWarehousePolicySettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).inventoryNegativePolicySectionTitle, cs),
              const SizedBox(height: 8),
              _buildInventoryNegativePolicySettings(cs),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).bizInfProductPhysicalSpecificationUnits, cs),
              const SizedBox(height: 8),
              _measurementUnitDropdown(
                AppLocalizations.of(context).bizInfProductDimensionUnit,
                _productDimensionUnit,
                ProductMeasurementUnit.dimensionUnits,
                (unit) => setState(() => _productDimensionUnit = unit),
              ),
              const SizedBox(height: 12),
              _measurementUnitDropdown(
                AppLocalizations.of(context).bizInfProductWeightUnit,
                _productWeightUnit,
                ProductMeasurementUnit.weightUnits,
                (unit) => setState(() => _productWeightUnit = unit),
              ),

              const SizedBox(height: 24),
              _buildSectionTitle(AppLocalizations.of(context).geiListExpensedIncomeGoods, cs),
              const SizedBox(height: 8),
              _buildGoodsExpenseIncomeSettings(cs),

            ],
          ),
        ),
      ),
    );
  }

  Widget _buildProfitCalculationSettings(ColorScheme cs) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // روش محاسبه
            DropdownButtonFormField<String>(
              value: _invoiceProfitCalculationMethod,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).bizInfoProfitCalculationMethod,
                helperText: AppLocalizations.of(context).bizInfoChooseHowInvoiceProfitIsCalculated,
                border: OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(value: 'automatic', child: Text(AppLocalizations.of(context).bizInfoAutomatic)),
                DropdownMenuItem(value: 'manual', child: Text(AppLocalizations.of(context).bizInfoManual)),
                DropdownMenuItem(value: 'disabled', child: Text(AppLocalizations.of(context).bizInfoDisabled)),
              ],
              onChanged: (value) {
                setState(() {
                  _invoiceProfitCalculationMethod = value;
                });
              },
            ),
            const SizedBox(height: 16),
            // مبنای محاسبه (فقط اگر روش automatic باشد)
            if (_invoiceProfitCalculationMethod == 'automatic') ...[
              DropdownButtonFormField<String>(
                value: _invoiceProfitCalculationBasis,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoCostBasis,
                  helperText: AppLocalizations.of(context).bizInfoChooseTheCostBasisUsedFor,
                  border: OutlineInputBorder(),
                ),
                items: [
                  DropdownMenuItem(
                    value: 'purchase_price',
                    child: Text(AppLocalizations.of(context).bizInfoProductPurchasePrice),
                  ),
                  DropdownMenuItem(
                    value: 'cost_price',
                    child: Text(AppLocalizations.of(context).bizInfoCostFromWarehouse),
                  ),
                  DropdownMenuItem(
                    value: 'actual_cost',
                    child: Text(AppLocalizations.of(context).bizInfoActualCost),
                  ),
                  DropdownMenuItem(
                    value: 'average_cost',
                    child: Text(AppLocalizations.of(context).bizInfoAveragePurchasePrice),
                  ),
                  DropdownMenuItem(
                    value: 'fifo',
                    child: Text(AppLocalizations.of(context).bizInfoFifoFirstInFirstOut),
                  ),
                  DropdownMenuItem(
                    value: 'fifo_jbfn',
                    child: Text(AppLocalizations.of(context).bizInfoFifoJbfnShortageFromLaterPurchases),
                  ),
                  DropdownMenuItem(
                    value: 'lifo',
                    child: Text(AppLocalizations.of(context).bizInfoLifoLastInFirstOut),
                  ),
                  DropdownMenuItem(
                    value: 'weighted_average',
                    child: Text(AppLocalizations.of(context).bizInfoWeightedAverageOfPurchasesUntilDocument),
                  ),
                  DropdownMenuItem(
                    value: 'moving_weighted_average',
                    child: Text(AppLocalizations.of(context).bizInfoMovingWeightedAveragePerpetualWma),
                  ),
                  DropdownMenuItem(
                    value: 'standard_cost',
                    child: Text(AppLocalizations.of(context).bizInfoStandardCost),
                  ),
                ],
                onChanged: (value) {
                  setState(() {
                    _invoiceProfitCalculationBasis = value;
                  });
                },
              ),
              if (_invoiceProfitCalculationBasis == 'fifo' ||
                  _invoiceProfitCalculationBasis == 'fifo_jbfn' ||
                  _invoiceProfitCalculationBasis == 'lifo' ||
                  _invoiceProfitCalculationBasis == 'moving_weighted_average') ...[
                const SizedBox(height: 16),
                DropdownButtonFormField<String>(
                  value: _invoiceProfitFifoShortageMode,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).bizInfoShortagePolicyFifoLifoWmaFifo,
                    helperText:
                        AppLocalizations.of(context).bizInfoOnShortageLastWeightedLayerCost,
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    DropdownMenuItem(
                      value: 'perpetual_mixed',
                      child: Text(AppLocalizations.of(context).bizInfoLayersLastLayerPricePreviousDefault),
                    ),
                    DropdownMenuItem(
                      value: 'average_purchase_on_shortage',
                      child: Text(AppLocalizations.of(context).bizInfoAveragePurchaseForTheUnlayeredPortion),
                    ),
                  ],
                  onChanged: (value) {
                    if (value == null) return;
                    setState(() {
                      _invoiceProfitFifoShortageMode = value;
                    });
                  },
                ),
              ],
              if (_invoiceProfitCalculationBasis == 'purchase_price') ...[
                const SizedBox(height: 16),
                DropdownButtonFormField<String>(
                  initialValue: _invoiceProfitMissingPurchasePricePolicy,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).bizInfoMissingPurchasePriceBehavior,
                    helperText: AppLocalizations.of(context).bizInfoWhatShouldHappenIfTheProduct,
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    DropdownMenuItem(
                      value: 'block_calculation',
                      child: Text(AppLocalizations.of(context).bizInfoBlockPostingCalculationUntilAPurchase),
                    ),
                    DropdownMenuItem(
                      value: 'use_line_cost_price',
                      child: Text(AppLocalizations.of(context).bizInfoUseTheBaseCostOnThe),
                    ),
                    DropdownMenuItem(
                      value: 'zero_cost',
                      child: Text(AppLocalizations.of(context).bizInfoCalculateWithZeroCostPreviousCompatible),
                    ),
                  ],
                  onChanged: (value) {
                    if (value == null) return;
                    setState(() => _invoiceProfitMissingPurchasePricePolicy = value);
                  },
                ),
              ],
              const SizedBox(height: 16),
              // نوع محاسبه سود
              DropdownButtonFormField<String>(
                value: _invoiceProfitCalculationType,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoProfitCalculationType,
                  helperText: AppLocalizations.of(context).bizInfoChooseTheProfitType,
                  border: OutlineInputBorder(),
                ),
                items: [
                  DropdownMenuItem(
                    value: 'gross',
                    child: Text(AppLocalizations.of(context).bizInfoGrossProfitWithoutExpenses),
                  ),
                  DropdownMenuItem(
                    value: 'net',
                    child: Text(AppLocalizations.of(context).bizInfoNetProfitWithExpenses),
                  ),
                  DropdownMenuItem(
                    value: 'both',
                    child: Text(AppLocalizations.of(context).bizInfoBothGrossAndNet),
                  ),
                ],
                onChanged: (value) {
                  setState(() {
                    _invoiceProfitCalculationType = value;
                  });
                },
              ),
              const SizedBox(height: 16),
              DropdownButtonFormField<String>(
                value: _invoiceProfitLedgerRecognitionBasis,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoRecognizePostedCostLedger,
                  helperText:
                      AppLocalizations.of(context).bizInfoTheAnalyticalGrossProfitIsAlways,
                  border: OutlineInputBorder(),
                ),
                items: [
                  DropdownMenuItem(
                    value: 'warehouse_document_posting',
                    child: Text(AppLocalizations.of(context).bizInfoWhenTheRelatedWarehouseTransferIs),
                  ),
                  DropdownMenuItem(
                    value: 'sales_invoice_document',
                    child: Text(AppLocalizations.of(context).bizInfoWhenTheInvoiceIsPostedWithout),
                  ),
                ],
                onChanged: (value) {
                  setState(() {
                    _invoiceProfitLedgerRecognitionBasis = value;
                  });
                },
              ),
              // شامل کردن هزینه‌های سربار
              if (_invoiceProfitCalculationType != null && _invoiceProfitCalculationType != 'gross') ...[
                const SizedBox(height: 16),
                SwitchListTile(
                  title: Text(AppLocalizations.of(context).bizInfoIncludeOverheadCosts),
                  subtitle: Text(AppLocalizations.of(context).bizInfoShouldOverheadCostsBeIncludedIn),
                  value: _invoiceProfitIncludeOverhead,
                  onChanged: (value) {
                    setState(() {
                      _invoiceProfitIncludeOverhead = value;
                    });
                  },
                ),
              ],
              // نوع هزینه‌های سربار
              if (_invoiceProfitCalculationType != null && 
                  _invoiceProfitCalculationType != 'gross' && 
                  _invoiceProfitIncludeOverhead) ...[
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  value: _invoiceProfitOverheadType,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).bizInfoOverheadCostType,
                    helperText: AppLocalizations.of(context).bizInfoChooseTheOverheadCostType,
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    DropdownMenuItem(
                      value: 'none',
                      child: Text(AppLocalizations.of(context).bizInfoNoOverhead),
                    ),
                    DropdownMenuItem(
                      value: 'production_overhead',
                      child: Text(AppLocalizations.of(context).bizInfoProductionOverheadOnly),
                    ),
                    DropdownMenuItem(
                      value: 'all_overhead',
                      child: Text(AppLocalizations.of(context).bizInfoAllOverheadCosts),
                    ),
                    DropdownMenuItem(
                      value: 'custom_percent',
                      child: Text(AppLocalizations.of(context).bizInfoCustomPercent),
                    ),
                  ],
                  onChanged: (value) {
                    setState(() {
                      _invoiceProfitOverheadType = value;
                    });
                  },
                ),
                // درصد سفارشی
                if (_invoiceProfitOverheadType == 'custom_percent') ...[
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _invoiceProfitOverheadPercentController,
                    decoration: InputDecoration(
                      labelText: AppLocalizations.of(context).bizInfoOverheadCostPercent,
                      helperText: AppLocalizations.of(context).bizInfoOverheadPercentOfTotalCost0,
                      suffixText: '%',
                      border: OutlineInputBorder(),
                    ),
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    validator: (value) {
                      if (_invoiceProfitOverheadType == 'custom_percent' && 
                          (value == null || value.isEmpty)) {
                        return AppLocalizations.of(context).bizInfPleaseEnterThePercentage;
                      }
                      final percent = double.tryParse(value ?? '');
                      if (percent != null && (percent < 0 || percent > 100)) {
                        return AppLocalizations.of(context).bizInfPercentageMustBeBetween0And;
                      }
                      return null;
                    },
                  ),
                ],
              ],
              // دکمه به‌روزرسانی سود فاکتورها
              if (_invoiceProfitCalculationMethod != null && _invoiceProfitCalculationMethod != 'disabled') ...[
                const SizedBox(height: 24),
                const Divider(),
                const SizedBox(height: 16),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: cs.surfaceContainerHighest.withValues(alpha: 0.3),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: cs.primary.withValues(alpha: 0.3),
                      width: 1.5,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.info_outline, color: cs.primary, size: 20),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              AppLocalizations.of(context).bizInfoUpdateInvoiceProfit,
                              style: TextStyle(
                                fontWeight: FontWeight.w600,
                                fontSize: 14,
                                color: cs.onSurface,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Text(
                        AppLocalizations.of(context).bizInfoAfterChangingProfitSettingsYouCan,
                        style: TextStyle(
                          color: cs.onSurfaceVariant,
                          fontSize: 12,
                        ),
                      ),
                      const SizedBox(height: 12),
                      FilledButton.icon(
                        onPressed: _recalculatingProfits ? null : _recalculateAllProfits,
                        icon: _recalculatingProfits
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.refresh),
                        label: Text(_recalculatingProfits ? AppLocalizations.of(context).bizInfoUpdating : AppLocalizations.of(context).bizInfoUpdateProfitOnAllInvoices),
                        style: FilledButton.styleFrom(
                          minimumSize: const Size(double.infinity, 48),
                        ),
                      ),
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        onPressed: _backfillingProfitLedger ? null : _backfillProfitLedgerForOldDocuments,
                        icon: _backfillingProfitLedger
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.savings_outlined),
                        label: Text(
                          _backfillingProfitLedger
                              ? AppLocalizations.of(context).bizInfoPostingLedgerValues
                              : AppLocalizations.of(context).bizInfoPostLedgerCostForPreviousDocuments,
                        ),
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size(double.infinity, 48),
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        '${AppLocalizations.of(context).bizInfoTheButtonAboveStoresLedgerValues}${AppLocalizations.of(context).bizInfoBasedOnTheSelectedCostBasis}',
                        style: TextStyle(
                          color: cs.onSurfaceVariant,
                          fontSize: 11,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }

  List<DropdownMenuItem<String>> _invoiceSyncBasisItems(BuildContext context) {
    final t = AppLocalizations.of(context);
    return [
      DropdownMenuItem(
        value: 'unit_price',
        child: Text(t.bizInfoInvoiceUnitPriceBeforeLineDiscount),
      ),
      DropdownMenuItem(
        value: 'net_after_line_discount',
        child: Text(t.bizInfoAverageAfterLineDiscountExcludingTax),
      ),
      DropdownMenuItem(
        value: 'net_with_tax',
        child: Text(t.bizInfoAverageIncludingTaxLineTotalQuantity),
      ),
      DropdownMenuItem(
        value: 'cost_price',
        child: Text(t.bizInfoLineCostPurchaseOnSalesThe),
      ),
    ];
  }

  Widget _measurementUnitDropdown(
    String label,
    ProductMeasurementUnit selected,
    List<ProductMeasurementUnit> units,
    ValueChanged<ProductMeasurementUnit> onChanged,
  ) {
    return DropdownButtonFormField<ProductMeasurementUnit>(
      initialValue: selected,
      decoration: InputDecoration(labelText: label),
      items: [
        for (final unit in units)
          DropdownMenuItem(value: unit, child: Text(unit.localizedLabel(AppLocalizations.of(context)))),
      ],
      onChanged: _saving ? null : (unit) {
        if (unit != null) onChanged(unit);
      },
    );
  }

  Widget _buildInventoryNegativePolicySettings(ColorScheme cs) {
    final t = AppLocalizations.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.inventoryNegativePolicyIntro,
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13, height: 1.4),
            ),
            const SizedBox(height: 14),
            SwitchListTile(
              title: Text(t.inventoryNegativePolicyBulkTitle),
              subtitle: Text(t.inventoryNegativePolicyBulkSubtitle),
              value: _allowNegativeInventoryForBulk,
              onChanged: (v) => setState(() => _allowNegativeInventoryForBulk = v),
            ),
            SwitchListTile(
              title: Text(t.inventoryNegativePolicyUniqueTitle),
              subtitle: Text(t.inventoryNegativePolicyUniqueSubtitle),
              value: _allowNegativeInventoryForUnique,
              onChanged: (v) => setState(() => _allowNegativeInventoryForUnique = v),
            ),
            SwitchListTile(
              title: Text(t.inventoryNegativePolicyTransferTitle),
              subtitle: Text(t.inventoryNegativePolicyTransferSubtitle),
              value: _warehouseTransferRequirePositiveStock,
              onChanged: (v) => setState(() => _warehouseTransferRequirePositiveStock = v),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildGoodsExpenseIncomeSettings(ColorScheme cs) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).bizInfoChooseSimpleForSmallOrganizationsOr,
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13, height: 1.4),
            ),
            const SizedBox(height: 14),
            Text(AppLocalizations.of(context).bizInfoWorkflow, style: TextStyle(color: cs.onSurface, fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            SegmentedButton<String>(
              segments: [
                ButtonSegment(value: 'simple', label: Text(AppLocalizations.of(context).bizInfoSimple)),
                ButtonSegment(value: 'two_step', label: Text(AppLocalizations.of(context).bizInfoTwoStep)),
              ],
              selected: {_geiWorkflowMode},
              onSelectionChanged: (s) => setState(() => _geiWorkflowMode = s.first),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(AppLocalizations.of(context).bizInfoAutoPostInSimpleMode),
              subtitle: Text(AppLocalizations.of(context).bizInfoIfTheUserCanPostThe),
              value: _geiAutoPostInSimpleMode,
              onChanged: _geiWorkflowMode == 'simple'
                  ? (v) => setState(() => _geiAutoPostInSimpleMode = v)
                  : null,
            ),
            const SizedBox(height: 8),
            AccountTreeComboboxWidget(
              businessId: widget.businessId,
              selectedAccount: _geiDefaultExpenseAccount,
              label: AppLocalizations.of(context).bizInfoDefaultAccountForGoodsIssuedAs,
              hintText: AppLocalizations.of(context).bizInfoSelectFromTheAccountTree,
              isRequired: true,
              dense: true,
              onChanged: (account) => setState(() => _geiDefaultExpenseAccount = account),
            ),
            const SizedBox(height: 12),
            AccountTreeComboboxWidget(
              businessId: widget.businessId,
              selectedAccount: _geiDefaultIncomeAccount,
              label: AppLocalizations.of(context).bizInfoDefaultAccountForGoodsReceivedAs,
              hintText: AppLocalizations.of(context).bizInfoSelectFromTheAccountTree,
              isRequired: true,
              dense: true,
              documentTypeFilter: 'income',
              onChanged: (account) => setState(() => _geiDefaultIncomeAccount = account),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              value: _geiStockCountMode,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).bizInfoStockCountOutput,
                border: OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(
                  value: 'goods_docs',
                  child: Text(AppLocalizations.of(context).bizInfoGoodsExpenseIncomeDocumentsWithFinancial),
                ),
                DropdownMenuItem(
                  value: 'physical_adjustment',
                  child: Text(AppLocalizations.of(context).bizInfoPhysicalAdjustmentTransferOnly),
                ),
                DropdownMenuItem(
                  value: 'ask',
                  child: Text(AppLocalizations.of(context).bizInfoAskTheUserWhenSaving),
                ),
              ],
              onChanged: (v) {
                if (v == null) return;
                setState(() => _geiStockCountMode = v);
              },
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(AppLocalizations.of(context).bizInfoAllowManualUnitCostChanges),
              subtitle: Text(AppLocalizations.of(context).bizInfoRequiresTheSeparateChangeUnitCost),
              value: _geiAllowManualUnitCost,
              onChanged: (v) => setState(() => _geiAllowManualUnitCost = v),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(AppLocalizations.of(context).bizInfoRequireSelectingAPerson),
              value: _geiRequirePerson,
              onChanged: (v) => setState(() => _geiRequirePerson = v),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInvoiceGlobalDiscountBusinessSettings(ColorScheme cs) {
    final t = AppLocalizations.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            DropdownButtonFormField<String>(
              value: _invoiceGlobalDiscountPercentBasis,
              decoration: InputDecoration(
                labelText: t.businessSettingsInvoiceGlobalDiscountBasisLabel,
                border: const OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(
                  value: 'subtotal_after_line_discount',
                  child: Text(t.businessSettingsInvoiceGlobalDiscountBasisSubtotalAfterLines),
                ),
                DropdownMenuItem(
                  value: 'gross_before_line_discount',
                  child: Text(t.businessSettingsInvoiceGlobalDiscountBasisGrossBeforeLines),
                ),
                DropdownMenuItem(
                  value: 'total_after_lines_including_tax',
                  child: Text(t.businessSettingsInvoiceGlobalDiscountBasisTotalWithTax),
                ),
              ],
              onChanged: (v) {
                if (v == null) return;
                setState(() => _invoiceGlobalDiscountPercentBasis = v);
              },
            ),
            const SizedBox(height: 16),
            DropdownButtonFormField<String>(
              value: _invoiceGlobalDiscountTaxMode,
              decoration: InputDecoration(
                labelText: t.businessSettingsInvoiceGlobalDiscountTaxModeLabel,
                border: const OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(
                  value: 'recalculate_tax_proportional',
                  child: Text(t.businessSettingsInvoiceGlobalDiscountTaxModeRecalculate),
                ),
                DropdownMenuItem(
                  value: 'keep_line_taxes',
                  child: Text(t.businessSettingsInvoiceGlobalDiscountTaxModeKeep),
                ),
              ],
              onChanged: (v) {
                if (v == null) return;
                setState(() => _invoiceGlobalDiscountTaxMode = v);
              },
            ),
            const SizedBox(height: 16),
            TextFormField(
              controller: _invoiceGlobalDiscountMaxPercentController,
              decoration: InputDecoration(
                labelText: t.businessSettingsInvoiceGlobalDiscountMaxPercent,
                border: const OutlineInputBorder(),
              ),
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _invoiceGlobalDiscountMaxAmountController,
              decoration: InputDecoration(
                labelText: t.businessSettingsInvoiceGlobalDiscountMaxAmount,
                border: const OutlineInputBorder(),
              ),
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInvoiceWarehouseReleaseSettings(ColorScheme cs) {
    final t = AppLocalizations.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.invoiceWarehouseReleaseBusinessSubtitle,
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13),
            ),
            const SizedBox(height: 8),
            Text(
              t.invoiceWarehouseReleaseStockHint,
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13, height: 1.35),
            ),
            const SizedBox(height: 16),
            SegmentedButton<String>(
              segments: <ButtonSegment<String>>[
                ButtonSegment<String>(
                  value: 'none',
                  label: Text(t.invoiceWarehouseReleaseNone),
                ),
                ButtonSegment<String>(
                  value: 'draft',
                  label: Text(t.invoiceWarehouseReleaseDraft),
                ),
                ButtonSegment<String>(
                  value: 'posted',
                  label: Text(t.invoiceWarehouseReleasePosted),
                ),
              ],
              selected: <String>{_invoiceWarehouseReleaseMode},
              onSelectionChanged: (Set<String> next) {
                setState(() {
                  _invoiceWarehouseReleaseMode = next.first;
                });
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInvoicePurchaseAccountingSettings(ColorScheme cs) {
    final t = AppLocalizations.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.invoicePurchaseAccountingBusinessSubtitle,
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13),
            ),
            const SizedBox(height: 16),
            SegmentedButton<String>(
              segments: <ButtonSegment<String>>[
                ButtonSegment<String>(
                  value: 'direct_inventory',
                  label: Text(t.invoicePurchaseAccountingDirect),
                ),
                ButtonSegment<String>(
                  value: 'grni_two_step',
                  label: Text(t.invoicePurchaseAccountingGrni),
                ),
              ],
              selected: <String>{_invoicePurchaseAccountingMode == 'grni_two_step' ? 'grni_two_step' : 'direct_inventory'},
              onSelectionChanged: (Set<String> next) {
                setState(() {
                  _invoicePurchaseAccountingMode = next.first;
                });
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInvoiceMissingLineWarehousePolicySettings(ColorScheme cs) {
    final t = AppLocalizations.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.invoiceMissingLineWarehousePolicySectionSubtitle,
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13, height: 1.35),
            ),
            const SizedBox(height: 16),
            SegmentedButton<String>(
              segments: <ButtonSegment<String>>[
                ButtonSegment<String>(
                  value: 'reject',
                  label: Text(t.invoiceMissingLineWarehousePolicyReject),
                ),
                ButtonSegment<String>(
                  value: 'use_default_warehouse',
                  label: Text(t.invoiceMissingLineWarehousePolicyUseDefault),
                ),
              ],
              selected: <String>{_invoiceMissingLineWarehousePolicy},
              onSelectionChanged: (Set<String> next) {
                setState(() {
                  _invoiceMissingLineWarehousePolicy = next.first;
                });
              },
            ),
            if (_invoiceMissingLineWarehousePolicy == 'use_default_warehouse') ...[
              const SizedBox(height: 16),
              WarehouseComboboxWidget(
                businessId: widget.businessId,
                selectedWarehouseId: _invoiceDefaultWarehouseId,
                label: t.invoiceDefaultWarehouseForMissingLinesLabel,
                hintText: t.invoiceDefaultWarehouseForMissingLinesLabel,
                selectDefaultWhenUnset: false,
                onChanged: (id) => setState(() => _invoiceDefaultWarehouseId = id),
              ),
              const SizedBox(height: 4),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(t.invoiceDefaultWarehouseFillHeaderTitle),
                subtitle: Text(
                  t.invoiceDefaultWarehouseFillHeaderSubtitle,
                  style: TextStyle(fontSize: 12, color: cs.onSurfaceVariant),
                ),
                value: _invoiceDefaultWarehouseFillDocumentHeader,
                onChanged: (v) => setState(() => _invoiceDefaultWarehouseFillDocumentHeader = v),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildInvoicePriceSyncSettings(ColorScheme cs) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${AppLocalizations.of(context).bizInfoWhenAPostedInvoiceNotA}${AppLocalizations.of(context).bizInfoTheseValuesAreAlwaysStoredIn}${AppLocalizations.of(context).bizInfoSyncIsNotPerformedForThatInvoice}',
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13),
            ),
            const SizedBox(height: 16),
            SwitchListTile(
              title: Text(AppLocalizations.of(context).bizInfoUpdateSalePriceFromSalesInvoices),
              subtitle: Text(AppLocalizations.of(context).bizInfoPostedSalesInvoicesOnly),
              value: _invoiceSyncUpdateSalesPriceEnabled,
              onChanged: (v) => setState(() => _invoiceSyncUpdateSalesPriceEnabled = v),
            ),
            if (_invoiceSyncUpdateSalesPriceEnabled) ...[
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                value: _invoiceSyncSalesPriceBasis,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoSalePriceBasis,
                  border: OutlineInputBorder(),
                ),
                items: _invoiceSyncBasisItems(context),
                onChanged: (value) => setState(() => _invoiceSyncSalesPriceBasis = value),
              ),
            ],
            const SizedBox(height: 8),
            SwitchListTile(
              title: Text(AppLocalizations.of(context).bizInfoUpdatePurchasePriceFromPurchaseInvoices),
              subtitle: Text(AppLocalizations.of(context).bizInfoPostedPurchaseInvoicesOnly),
              value: _invoiceSyncUpdatePurchasePriceEnabled,
              onChanged: (v) => setState(() => _invoiceSyncUpdatePurchasePriceEnabled = v),
            ),
            if (_invoiceSyncUpdatePurchasePriceEnabled) ...[
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                value: _invoiceSyncPurchasePriceBasis,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoPurchasePriceBasis,
                  border: OutlineInputBorder(),
                ),
                items: _invoiceSyncBasisItems(context),
                onChanged: (value) => setState(() => _invoiceSyncPurchasePriceBasis = value),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _invoiceSyncPurchasePriceMultiLinePolicy,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).bizInfoPolicyForMultiplePurchaseLinesOf,
                  helperText: AppLocalizations.of(context).bizInfoIfAProductHasSeveralPrices,
                  border: OutlineInputBorder(),
                ),
                items: [
                  DropdownMenuItem(
                    value: 'weighted_average',
                    child: Text(AppLocalizations.of(context).bizInfoQuantityWeightedAverage),
                  ),
                  DropdownMenuItem(
                    value: 'last_line',
                    child: Text(AppLocalizations.of(context).bizInfoLastEnteredLine),
                  ),
                  DropdownMenuItem(
                    value: 'highest_price',
                    child: Text(AppLocalizations.of(context).bizInfoHighestPrice),
                  ),
                  DropdownMenuItem(
                    value: 'lowest_price',
                    child: Text(AppLocalizations.of(context).bizInfoLowestPrice),
                  ),
                ],
                onChanged: (value) {
                  if (value == null) return;
                  setState(() => _invoiceSyncPurchasePriceMultiLinePolicy = value);
                },
              ),
            ],
          ],
        ),
      ),
    );
  }

  Future<void> _backfillProfitLedgerForOldDocuments() async {
    if (_backfillingProfitLedger) return;

    setState(() {
      _backfillingProfitLedger = true;
    });

    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/invoices/business/${widget.businessId}/backfill-profit-ledger',
        data: <String, dynamic>{
          'use_background': false,
        },
      );

      final data = response.data?['data'] as Map<String, dynamic>?;

      if (!mounted) return;

      if (data != null && data['job_id'] != null) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).bizInfoPostingLedgerValuesStartedInThe,
          duration: const Duration(seconds: 5),
        );
      } else {
        final processed = data?['processed'] as int? ?? 0;
        final skipped = data?['skipped'] as int? ?? 0;
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).bizInfoPostingFinishedP0InvoicesProcessedP1('${processed}', '${skipped}'),
          duration: const Duration(seconds: 5),
        );
      }
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).bizInfoErrorPostingLedgerCostP0('${ErrorExtractor.forContext(e, context)}'),
      );
    } finally {
      if (mounted) {
        setState(() {
          _backfillingProfitLedger = false;
        });
      }
    }
  }

  Future<void> _recalculateAllProfits() async {
    if (_recalculatingProfits) return;
    
    setState(() {
      _recalculatingProfits = true;
    });

    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/invoices/business/${widget.businessId}/recalculate-all-profits',
      );

      final data = response.data?['data'] as Map<String, dynamic>?;
      
      if (!mounted) return;

      if (data != null && data['job_id'] != null) {
        // Background job شروع شده
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).bizInfoUpdatingInvoiceProfitStartedInThe,
          duration: const Duration(seconds: 5),
        );
      } else {
        // به صورت sync انجام شد
        final processed = data?['processed'] as int? ?? 0;
        final skipped = data?['skipped'] as int? ?? 0;
        final total = data?['total'] as int? ?? 0;
        
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).bizInfoProfitUpdateFinishedP0OfP1('${processed}', '${total}', '${skipped > 0 ? AppLocalizations.of(context).bizInfoSkippedInvoicesP0('$skipped') : ''}'),
          duration: const Duration(seconds: 4),
        );
      }
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).bizInfoErrorUpdatingInvoiceProfitP0('${ErrorExtractor.forContext(e, context)}'),
      );
    } finally {
      if (mounted) {
        setState(() {
          _recalculatingProfits = false;
        });
      }
    }
  }

  Widget _buildSectionTitle(String title, ColorScheme cs) {
    return Text(title, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: cs.onSurface));
  }

  Widget _buildLogoCard(ColorScheme cs) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.image_outlined, color: cs.primary),
                const SizedBox(width: 8),
                Text(AppLocalizations.of(context).bizInfoLogo, style: TextStyle(fontWeight: FontWeight.w600)),
              ],
            ),
            const SizedBox(height: 8),
            Container(
              height: 120,
              width: double.infinity,
              decoration: BoxDecoration(
                border: Border.all(color: cs.outlineVariant),
                borderRadius: BorderRadius.circular(8),
                color: cs.surfaceContainerHighest.withValues(alpha: 0.2),
              ),
              alignment: Alignment.center,
              child: _logoBytes != null
                  ? Image.memory(
                      _logoBytes!,
                      fit: BoxFit.contain,
                    )
                  : Text(
                      AppLocalizations.of(context).bizInfoNoLogoIsRecorded,
                      style: TextStyle(color: cs.onSurfaceVariant),
                    ),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: OutlinedButton.icon(
                onPressed: _uploadingLogo ? null : _pickAndUploadLogo,
                icon: _uploadingLogo
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.upload_file),
                label: Text(AppLocalizations.of(context).bizInfoChooseAndUploadLogo),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildStampCard(ColorScheme cs) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.verified_outlined, color: cs.primary),
                const SizedBox(width: 8),
                Text(AppLocalizations.of(context).bizInfoCompanyStampSignature, style: TextStyle(fontWeight: FontWeight.w600)),
              ],
            ),
            const SizedBox(height: 8),
            Container(
              height: 120,
              width: double.infinity,
              decoration: BoxDecoration(
                border: Border.all(color: cs.outlineVariant),
                borderRadius: BorderRadius.circular(8),
                color: cs.surfaceContainerHighest.withValues(alpha: 0.2),
              ),
              alignment: Alignment.center,
              child: _stampBytes != null
                  ? Image.memory(
                      _stampBytes!,
                      fit: BoxFit.contain,
                    )
                  : Text(
                      AppLocalizations.of(context).bizInfoNoStampSignatureIsRecorded,
                      style: TextStyle(color: cs.onSurfaceVariant),
                    ),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: OutlinedButton.icon(
                onPressed: _uploadingStamp ? null : _pickAndUploadStamp,
                icon: _uploadingStamp
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.upload_file),
                label: Text(AppLocalizations.of(context).bizInfoChooseAndUploadStampSignature),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTextField({
    required TextEditingController controller,
    required String label,
    bool required = false,
    int maxLines = 1,
    String? hint,
    String? helperText,
  }) {
    return TextFormField(
      controller: controller,
      maxLines: maxLines,
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        helperText: helperText,
      ),
      validator: (val) {
        if (required && (val == null || val.trim().isEmpty)) {
          return label;
        }
        return null;
      },
    );
  }

  Widget _buildBusinessTypeDropdown(AppLocalizations t) {
    return DropdownButtonFormField<BusinessType>(
      initialValue: _businessType,
      decoration: InputDecoration(labelText: t.businessType),
      items: BusinessType.values
          .map((e) => DropdownMenuItem(value: e, child: Text(localizedBusinessType(t, e))))
          .toList(),
      onChanged: (val) => setState(() => _businessType = val),
      validator: (val) => val == null ? t.businessType : null,
    );
  }

  Widget _buildBusinessFieldDropdown(AppLocalizations t) {
    return DropdownButtonFormField<BusinessField>(
      initialValue: _businessField,
      decoration: InputDecoration(labelText: t.businessField),
      items: BusinessField.values
          .map((e) => DropdownMenuItem(value: e, child: Text(localizedBusinessField(t, e))))
          .toList(),
      onChanged: (val) => setState(() => _businessField = val),
      validator: (val) => val == null ? t.businessField : null,
    );
  }
}
