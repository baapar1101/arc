import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'dart:math' as math;
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/web/web_utils.dart' as web_utils;
import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../widgets/permission/access_denied_page.dart';
import '../../widgets/invoice/invoice_info_form.dart';
import '../../widgets/invoice/commission_type_selector.dart';
import '../../widgets/date_input_field.dart';
import '../../models/invoice_type_model.dart';
import '../../models/customer_model.dart';
import '../../models/person_model.dart';
import '../../widgets/invoice/line_items_table.dart';
import '../../widgets/invoice/invoice_transactions_widget.dart';
import '../../widgets/invoice/bom_explosion_widget.dart';
import '../../widgets/invoice/product_bundle_picker_dialog.dart';
import '../../services/bom_service.dart';
import '../../services/production_order_service.dart';
import '../../models/production_order_models.dart';
import '../../widgets/invoice/warehouse_combobox_widget.dart';
import '../../widgets/invoice/invoice_fx_dual_totals_banner.dart';
import '../../utils/number_formatters.dart';
import '../../utils/number_normalizer.dart';
import '../../utils/currency_display_utils.dart';
import '../../services/currency_service.dart';
import '../../core/api_client.dart';
import '../../constants/invoice_print_paper.dart';
import '../../utils/responsive_helper.dart';
import '../../services/business_api_service.dart';
import '../../services/person_service.dart';
import '../../services/report_template_service.dart';
import '../../models/invoice_transaction.dart';
import '../../models/account_model.dart';
import '../../models/invoice_line_item.dart';
import '../../utils/invoice_line_preferences.dart';
import '../../utils/production_invoice_price.dart';
import '../../utils/invoice_global_discount_calculator.dart';
import '../../services/invoice_service.dart';
import '../../services/document_numbering_api_service.dart';
import '../../services/business_currency_rate_service.dart';
import '../../services/credit_api_service.dart';
import '../../models/credit_models.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'invoices_list_page.dart';
import '../../widgets/invoice/invoice_adjustments_form.dart';
import '../../services/account_service.dart';
import '../../utils/invoice_form_prefill.dart';
import '../../utils/invoice_form_auto_save.dart';
import '../../utils/invoice_adjustments_account_filter.dart';
import 'business_shell_side_nav_scope.dart';
import '../../widgets/business_subpage_back_leading.dart';
import '../../widgets/barcode_label/label_print_from_invoice.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class NewInvoicePage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController calendarController;

  /// پر کردن فرم با دادهٔ این فاکتور؛ ذخیره، سند تازه می‌سازد.
  final int? copyFromInvoiceId;

  /// پیش‌انتخاب مشتری (مثلاً از ویزیت میدانی).
  final int? initialPersonId;

  /// پیش‌انتخاب سفارش تولید در حال اجرا برای فاکتور تولید.
  final int? initialProductionOrderId;

  const NewInvoicePage({
    super.key,
    required this.businessId,
    required this.authStore,
    required this.calendarController,
    this.copyFromInvoiceId,
    this.initialPersonId,
    this.initialProductionOrderId,
  });

  @override
  State<NewInvoicePage> createState() => _NewInvoicePageState();
}

class _NewInvoicePageState extends State<NewInvoicePage>
    with SingleTickerProviderStateMixin {
  // تنظیمات انبار / حواله (none | draft | posted)
  String _invoiceWarehouseReleaseMode = 'draft';
  bool _warehouseReleaseModeFromLocal = false;
  int?
  _documentWarehouseId; // انبار کلی در سطح سند (برای استفاده در حواله‌های انبار)
  VoidCallback? _restoreDesktopRailAfterQuit;

  bool get _postInventory => _invoiceWarehouseReleaseMode != 'none';
  late TabController _tabController;
  // نادیده گرفتن اعتبار مشتری برای این فاکتور
  bool _ignoreCreditCheck = false;

  InvoiceType? _selectedInvoiceType;
  bool _isDraft = false;
  bool _isSaving = false;
  Timer? _invoiceDraftAutoSaveTimer;
  String? _lastInvoiceDraftSnapshot;
  bool _invoiceDraftClearedAfterSave = false;
  bool _invoiceDraftRestorePromptDone = false;
  String? _invoiceNumber;
  bool _autoGenerateInvoiceNumber = true;
  String? _codeReservationId;
  bool _loadingReservedCode = false;
  String? _reserveCodeError;
  int _reservationSyncGeneration = 0;
  Customer? _selectedCustomer;
  Person? _selectedSeller;
  Person? _selectedSupplier; // برای فاکتورهای خرید
  double? _customerBalance;
  String? _customerStatus;
  Map<String, dynamic>?
  _customerCreditInfo; // credit_limit, effective_credit_limit, credit_check_enabled
  double? _commissionPercentage;
  double? _commissionAmount;
  CommissionType? _commissionType;
  DateTime? _invoiceDate;
  DateTime? _dueDate;
  int? _selectedCurrencyId;
  int? _defaultBusinessCurrencyId;
  int? _manualFxRateId;
  List<Map<String, dynamic>> _fxRateRows = [];
  bool _loadingFxRates = false;
  List<Map<String, dynamic>>? _businessCurrenciesCache;
  int _invoiceCurrencyDecimalPlaces = 2;
  bool _invoiceCurrencyRoundMonetary = true;
  String _invoiceCurrencyUnitLabel = '';
  int? _selectedProjectId;
  List<int> _selectedTagIds = [];
  String? _invoiceTitle;
  String? _invoiceReference;
  final TextEditingController _invoiceTitleController = TextEditingController();
  // جمع‌های محاسباتی ردیف‌ها
  num _sumSubtotal = 0;
  num _sumDiscount = 0;
  num _sumTax = 0;
  num _sumTotal = 0;
  InvoiceGlobalDiscountPolicy _globalDiscountPolicy =
      const InvoiceGlobalDiscountPolicy();
  String _globalDiscountType = 'percent';
  final TextEditingController _globalDiscountValueController =
      TextEditingController();
  final TextEditingController _loyaltyPointsController = TextEditingController();
  final TextEditingController _clubVoucherCodeController = TextEditingController();

  // تنظیمات چاپ و ارسال
  bool _printAfterSave = false;
  String? _selectedPaperSize;
  bool _showStampOnPrint = true;

  /// فقط اگر در تنظیمات چاپ کسب‌وکار برای این نوع سند فعال باشد
  bool _businessPrintAllowsShareQr = false;
  bool _showShareQrOnPrint = false;
  String? _selectedPrintTemplate;
  String? _selectedPaperOrientation = 'landscape';
  bool _sendToTaxFolder = false;
  bool _hasUserCustomizedSettings = false;
  Map<String, dynamic>? _businessPrintSettingsDefault;
  Map<String, Map<String, dynamic>> _businessPrintSettingsPerType = {};
  List<Map<String, dynamic>> _availablePrintTemplates = const [];
  List<Map<String, dynamic>> _availableReceiptPrintTemplates = const [];
  bool _isLoadingPrintTemplates = false;

  // تراکنش‌های فاکتور
  List<InvoiceTransaction> _transactions = [];
  // اضافات و کسورات (فقط فروش/خرید)
  List<InvoiceAdjustmentFormRow> _adjustmentRows = <InvoiceAdjustmentFormRow>[];
  Map<String, dynamic>? _adjustmentsAccountFilterRules;

  // ردیف‌های فاکتور برای ساخت payload
  List<InvoiceLineItem> _lineItems = <InvoiceLineItem>[];
  // لیست شناسه فرمول‌های تولید استفاده شده در این فاکتور
  Set<int> _bomIds = <int>{};
  // هزینه عملیات/سربار تولید
  double? _productionOperationsTotal;
  // سفارش تولید اختیاری برای کنترل رزرو/مصرف
  int? _productionOrderId;
  List<ProductionOrder> _productionOrderOptions = const [];
  ProductionOrder? _linkedProductionOrder;
  bool _loadingProductionOrders = false;

  // فروش اقساطی (MVP)
  bool _useInstallments = false;
  int? _numInstallments;
  double? _downPayment;
  double? _interestRate; // درصد کل دوره
  DateTime? _firstInstallmentDueDate;
  String _installmentPeriod = 'monthly'; // monthly | days
  int? _installmentPeriodDays; // در صورت انتخاب days
  // برنامه اقساط دستی
  List<Map<String, dynamic>> _installmentRows = <Map<String, dynamic>>[];
  // پلن‌های اقساط
  List<InstallmentPlan> _installmentPlans = <InstallmentPlan>[];
  InstallmentPlan? _selectedInstallmentPlan;

  /// بارگذاری اول دادهٔ کپی از فاکتور دیگر (API)
  bool _copyFromLoading = false;
  String? _copyFromErrorMessage;

  // Controller های فیلدهای اقساطی برای جلوگیری از از دست رفتن فوکوس
  late final TextEditingController _numInstallmentsController;
  late final TextEditingController _downPaymentController;
  late final TextEditingController _interestRateController;
  late final TextEditingController _installmentPeriodDaysController;
  // Controller های فیلدهای جدول اقساط دستی (key: index)
  final Map<int, TextEditingController> _installmentPrincipalControllers = {};
  final Map<int, TextEditingController> _installmentInterestControllers = {};
  final Map<int, TextEditingController> _installmentTotalControllers = {};

  // خلاصه محاسبات اقساط
  double get _installmentsPrincipalTotal {
    double sum = 0;
    for (final r in _installmentRows) {
      sum += (r['principal'] as num?)?.toDouble() ?? 0.0;
    }
    return sum;
  }

  double get _installmentsInterestTotal {
    double sum = 0;
    for (final r in _installmentRows) {
      sum += (r['interest'] as num?)?.toDouble() ?? 0.0;
    }
    return sum;
  }

  double get _installmentsTotal {
    double sum = 0;
    for (final r in _installmentRows) {
      sum += (r['total'] as num?)?.toDouble() ?? 0.0;
    }
    return sum;
  }

  bool get _invoiceTypeSupportsAdjustments =>
      _selectedInvoiceType == InvoiceType.sales ||
      _selectedInvoiceType == InvoiceType.purchase;

  bool _adjustmentsTabVisibleForType(InvoiceType? type) =>
      type == InvoiceType.sales || type == InvoiceType.purchase;

  num get _adjustmentsNetSum => sumSignedAdjustmentsNet(_adjustmentRows);

  num get _adjustmentsTaxSum => sumSignedAdjustmentsTax(_adjustmentRows);

  num get _invoiceGrandTotal => invoiceAdjustmentsRound2(
    _sumTotal + _adjustmentsNetSum + _adjustmentsTaxSum,
  );

  bool get _isSalesOrReturn =>
      _selectedInvoiceType == InvoiceType.sales ||
      _selectedInvoiceType == InvoiceType.salesReturn;

  bool get _isCreditLimitExceededApprox {
    if (!_isSalesOrReturn) return false;
    if (_customerCreditInfo == null || _customerBalance == null) return false;
    final effectiveLimit =
        (_customerCreditInfo!['effective_credit_limit'] as num?)?.toDouble();
    if (effectiveLimit == null) return false;
    // بدهی فعلی (تراز منفی یعنی بدهکار)
    double currentDebt = 0;
    final bal = _customerBalance!;
    if (bal < 0) {
      currentDebt = -bal;
    }
    // مبلغ فاکتور با اضافات/کسورات و مالیات آن‌ها
    final totalWithTax = _invoiceGrandTotal.toDouble();
    // پرداخت‌های برنامه‌ریزی‌شده
    double plannedPaid = 0;
    for (final p in _transactions) {
      plannedPaid += (p.amount).toDouble();
    }
    double invoiceEffect = totalWithTax - plannedPaid;
    if (invoiceEffect < 0) invoiceEffect = 0;
    final newDebt = currentDebt + invoiceEffect;
    return newDebt > effectiveLimit + 0.01;
  }

  bool get _canPickFxRate =>
      widget.authStore.hasBusinessPermission('currency_revaluation', 'view');

  bool get _showInvoiceFxField {
    if (!_canPickFxRate) return false;
    final b = _defaultBusinessCurrencyId;
    final c = _selectedCurrencyId;
    if (b == null || c == null) return false;
    return c != b;
  }

  /// پیش‌نمایش نرخ برای جمع دوگانه (انتخاب‌شده یا آخرین نرخ لیست).
  double? get _previewFxRate {
    if (!_showInvoiceFxField || !widget.authStore.isMultiCurrency) return null;
    if (_manualFxRateId != null) {
      for (final row in _fxRateRows) {
        if ((row['id'] as num?)?.toInt() == _manualFxRateId) {
          return parseJsonDoubleOrNull(row['rate']);
        }
      }
    }
    if (_fxRateRows.isEmpty) return null;
    return parseJsonDoubleOrNull(_fxRateRows.first['rate']);
  }

  String get _baseCurrencyUnitLabel {
    final defId = _defaultBusinessCurrencyId;
    return currencyUnitLabelForBusinessCurrencyIdOrNull(
          defId,
          _businessCurrenciesCache,
        ) ??
        appL10n().invLeftBase;
  }

  int get _baseCurrencyDecimalPlaces {
    final defId = _defaultBusinessCurrencyId;
    final cache = _businessCurrenciesCache;
    if (defId == null || cache == null) return 0;
    for (final raw in cache) {
      final c = Map<String, dynamic>.from(raw as Map);
      if ((c['id'] as num?)?.toInt() == defId) {
        return (c['decimal_places'] as num?)?.toInt() ?? 0;
      }
    }
    return 0;
  }

  bool _canAccessInvoiceType(InvoiceType? type, {String action = 'add'}) {
    if (type == null) return false;
    return widget.authStore.canAccessInvoiceType(
      'invoice_${type.value}',
      action: action,
    );
  }

  @override
  void initState() {
    super.initState();
    _copyFromLoading = widget.copyFromInvoiceId != null;
    _tabController = TabController(
      length: _getTabCountForType(InvoiceType.sales),
      vsync: this,
    );
    _attachTabListener();
    // تنظیم نوع فاکتور پیش‌فرض
    _selectedInvoiceType =
        _canAccessInvoiceType(InvoiceType.sales, action: 'add')
        ? InvoiceType.sales
        : InvoiceType.values.firstWhere(
            (e) => _canAccessInvoiceType(e, action: 'add'),
            orElse: () => InvoiceType.sales,
          );
    // تنظیم ارز پیش‌فرض از AuthStore
    _selectedCurrencyId = widget.authStore.selectedCurrencyId;
    _loadBusinessCurrenciesAndMeta();
    // تنظیم تاریخ‌های پیش‌فرض
    _invoiceDate = DateTime.now();
    _dueDate = DateTime.now();
    // افزودن یک ردیف پیش‌فرض کالا (در حالت کپی از API پر می‌شود)
    _lineItems = widget.copyFromInvoiceId != null
        ? <InvoiceLineItem>[]
        : <InvoiceLineItem>[
            InvoiceLineItem(
              quantity: 1,
              unitPrice: 0,
              unitPriceSource: 'manual',
              discountValue: 0,
              taxRate: 0,
            ),
          ];
    // مقداردهی اولیه Controller های اقساطی
    _numInstallmentsController = TextEditingController();
    _downPaymentController = TextEditingController();
    _interestRateController = TextEditingController();
    _installmentPeriodDaysController = TextEditingController();
    _globalDiscountValueController.addListener(() {
      if (mounted) setState(_recalculateTotalsFromLines);
    });
    // بارگذاری پلن‌های فعال اقساط
    _loadInstallmentPlans();
    _loadLocalSettingsForCurrentType();
    // بارگذاری تنظیمات چاپ کسب‌وکار
    _loadPrintSettings();
    _loadPrintTemplates();
    _loadAdjustmentsAccountFilterRules();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final shellScope = BusinessShellSideNavScope.readMaybeOf(context);
      if (shellScope?.canControlDesktopRail ?? false) {
        shellScope!.setRailVisible(false);
        final scope = shellScope;
        _restoreDesktopRailAfterQuit = () => scope.setRailVisible(true);
      }
    });
    _startInvoiceDraftAutoSave();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      if (widget.copyFromInvoiceId != null) {
        await _loadInvoiceCopyFrom(widget.copyFromInvoiceId!);
        _invoiceDraftRestorePromptDone = true;
      } else if (widget.initialProductionOrderId != null) {
        await _applyInitialProductionOrder(widget.initialProductionOrderId!);
        _invoiceDraftRestorePromptDone = true;
      } else if (widget.initialPersonId != null) {
        await _loadInitialPerson(widget.initialPersonId!);
        _invoiceDraftRestorePromptDone = true;
      } else {
        await _promptRestoreInvoiceDraftIfNeeded();
      }
      await _applySavedInvoiceLineDiscountType();
      if (mounted) {
        await _syncReservedInvoiceCode();
      }
    });
  }

  String get _invoiceDraftStorageKey =>
      InvoiceFormAutoSave.newInvoiceKey(widget.businessId);

  void _startInvoiceDraftAutoSave() {
    _invoiceDraftAutoSaveTimer?.cancel();
    _invoiceDraftAutoSaveTimer = Timer.periodic(
      InvoiceFormAutoSave.autoSaveInterval,
      (_) async {
        if (!mounted || _isSaving || _copyFromLoading) return;
        await _persistInvoiceDraftIfChanged();
      },
    );
  }

  Map<String, dynamic> _buildInvoiceDraftPayload() {
    return <String, dynamic>{
      'v': InvoiceFormAutoSave.schemaVersion,
      'saved_at': DateTime.now().toIso8601String(),
      'invoice_type': _selectedInvoiceType?.value,
      'is_proforma': _isDraft,
      'auto_generate_number': _autoGenerateInvoiceNumber,
      'invoice_number': _autoGenerateInvoiceNumber ? null : _invoiceNumber,
      'customer': _selectedCustomer?.toJson(),
      'seller': _selectedSeller?.toJson(),
      'supplier': _selectedSupplier?.toJson(),
      'invoice_date': _invoiceDate?.toIso8601String(),
      'due_date': _dueDate?.toIso8601String(),
      'currency_id': _selectedCurrencyId,
      'fx_rate_id': _manualFxRateId,
      'project_id': _selectedProjectId,
      'tag_ids': _selectedTagIds,
      'title': _invoiceTitleController.text,
      'reference': _invoiceReference,
      'commission_type': _commissionType?.name,
      'commission_percentage': _commissionPercentage,
      'commission_amount': _commissionAmount,
      'ignore_credit': _ignoreCreditCheck,
      'warehouse_release_mode': _invoiceWarehouseReleaseMode,
      'document_warehouse_id': _documentWarehouseId,
      'global_discount_type': _globalDiscountType,
      'global_discount_value': _globalDiscountValueController.text,
      'loyalty_points': _loyaltyPointsController.text,
      'club_voucher': _clubVoucherCodeController.text,
      'lines': _lineItems.map(InvoiceFormAutoSave.lineToDraft).toList(),
      'transactions': _transactions.map((t) => t.toJson()).toList(),
      'adjustments':
          _adjustmentRows.map(InvoiceFormAutoSave.adjustmentToDraft).toList(),
      'use_installments': _useInstallments,
      'num_installments': _numInstallmentsController.text,
      'down_payment': _downPaymentController.text,
      'interest_rate': _interestRateController.text,
      'first_installment_due_date':
          _firstInstallmentDueDate?.toIso8601String(),
      'installment_period': _installmentPeriod,
      'installment_period_days': _installmentPeriodDaysController.text,
      'installment_rows': _installmentRows,
      'bom_ids': _bomIds.toList(),
      'production_order_id': _productionOrderId,
      'production_operations_total': _productionOperationsTotal,
    };
  }

  Future<void> _persistInvoiceDraftIfChanged() async {
    if (_invoiceDraftClearedAfterSave || !_invoiceDraftRestorePromptDone) return;
    try {
      final payload = _buildInvoiceDraftPayload();
      if (!InvoiceFormAutoSave.hasMeaningfulContent(payload)) return;
      final snapshot = jsonEncode(payload);
      if (snapshot == _lastInvoiceDraftSnapshot) return;
      await InvoiceFormAutoSave.persist(_invoiceDraftStorageKey, payload);
      _lastInvoiceDraftSnapshot = snapshot;
    } catch (_) {}
  }

  Future<void> _clearInvoiceDraft() async {
    await InvoiceFormAutoSave.clear(_invoiceDraftStorageKey);
    _lastInvoiceDraftSnapshot = null;
  }

  Future<void> _promptRestoreInvoiceDraftIfNeeded() async {
    if (_invoiceDraftRestorePromptDone || !mounted) return;
    try {
      final choice = await InvoiceFormAutoSave.promptRestoreIfNeeded(
        context: context,
        storageKey: _invoiceDraftStorageKey,
      );
      if (!mounted || choice != true) return;
      final decoded = await InvoiceFormAutoSave.load(_invoiceDraftStorageKey);
      if (decoded == null || !mounted) return;
      _applyInvoiceDraft(decoded);
    } finally {
      _invoiceDraftRestorePromptDone = true;
    }
  }

  void _applyInvoiceDraft(Map<String, dynamic> decoded) {
    final type = InvoiceType.fromValue(
      (decoded['invoice_type'] ?? '').toString(),
    );
    final customer = InvoiceFormAutoSave.customerFromDraft(decoded['customer']);
    final seller = InvoiceFormAutoSave.personFromDraft(decoded['seller']);
    final supplier = InvoiceFormAutoSave.personFromDraft(decoded['supplier']);
    final lines = InvoiceFormAutoSave.linesFromDraft(decoded['lines']);
    final txs = InvoiceFormAutoSave.transactionsFromDraft(
      decoded['transactions'],
    );
    disposeInvoiceAdjustmentRows(_adjustmentRows);
    final adjustments = InvoiceFormAutoSave.adjustmentsFromDraft(
      decoded['adjustments'],
    );
    final restoredLines = lines.isEmpty
        ? <InvoiceLineItem>[
            InvoiceLineItem(
              quantity: 1,
              unitPrice: 0,
              unitPriceSource: 'manual',
              discountValue: 0,
              taxRate: 0,
            ),
          ]
        : lines;
    CommissionType? commissionType;
    final rawCommission = decoded['commission_type']?.toString();
    if (rawCommission == 'percentage') {
      commissionType = CommissionType.percentage;
    } else if (rawCommission == 'amount') {
      commissionType = CommissionType.amount;
    }
    final tagIds = <int>[];
    final rawTags = decoded['tag_ids'];
    if (rawTags is List) {
      for (final t in rawTags) {
        final id = t is int ? t : int.tryParse(t.toString());
        if (id != null) tagIds.add(id);
      }
    }
    final bomIds = <int>{};
    final rawBoms = decoded['bom_ids'];
    if (rawBoms is List) {
      for (final b in rawBoms) {
        final id = b is int ? b : int.tryParse(b.toString());
        if (id != null) bomIds.add(id);
      }
    }
    final instRows = <Map<String, dynamic>>[];
    final rawInst = decoded['installment_rows'];
    if (rawInst is List) {
      for (final r in rawInst) {
        if (r is Map) instRows.add(Map<String, dynamic>.from(r));
      }
    }
    setState(() {
      if (type != null && _canAccessInvoiceType(type, action: 'add')) {
        _selectedInvoiceType = type;
      }
      _isDraft = decoded['is_proforma'] == true;
      _autoGenerateInvoiceNumber = decoded['auto_generate_number'] != false;
      if (_autoGenerateInvoiceNumber == false) {
        _invoiceNumber = decoded['invoice_number']?.toString();
      }
      _selectedCustomer = customer;
      _selectedSeller = seller;
      _selectedSupplier = supplier;
      _invoiceDate =
          InvoiceFormAutoSave.dateFromDraft(decoded['invoice_date']) ??
          _invoiceDate;
      _dueDate =
          InvoiceFormAutoSave.dateFromDraft(decoded['due_date']) ?? _dueDate;
      final cur = decoded['currency_id'];
      if (cur != null) {
        _selectedCurrencyId = cur is int ? cur : int.tryParse(cur.toString());
      }
      final fx = decoded['fx_rate_id'];
      if (fx != null) {
        _manualFxRateId = fx is int ? fx : int.tryParse(fx.toString());
      }
      final pid = decoded['project_id'];
      if (pid != null) {
        _selectedProjectId = pid is int ? pid : int.tryParse(pid.toString());
      }
      _selectedTagIds = tagIds;
      _invoiceTitle = decoded['title']?.toString();
      _invoiceTitleController.text = _invoiceTitle ?? '';
      _invoiceReference = decoded['reference']?.toString();
      _commissionType = commissionType;
      final cp = decoded['commission_percentage'];
      if (cp is num) _commissionPercentage = cp.toDouble();
      final ca = decoded['commission_amount'];
      if (ca is num) _commissionAmount = ca.toDouble();
      _ignoreCreditCheck = decoded['ignore_credit'] == true;
      final whMode = decoded['warehouse_release_mode']?.toString();
      if (whMode == 'none' || whMode == 'draft' || whMode == 'posted') {
        _invoiceWarehouseReleaseMode = whMode!;
      }
      final whId = decoded['document_warehouse_id'];
      if (whId != null) {
        _documentWarehouseId = whId is int
            ? whId
            : int.tryParse(whId.toString());
      }
      final gdt = decoded['global_discount_type']?.toString();
      if (gdt == 'percent' || gdt == 'amount') _globalDiscountType = gdt!;
      _globalDiscountValueController.text =
          decoded['global_discount_value']?.toString() ?? '';
      _loyaltyPointsController.text =
          decoded['loyalty_points']?.toString() ?? '';
      _clubVoucherCodeController.text =
          decoded['club_voucher']?.toString() ?? '';
      _lineItems = restoredLines;
      _transactions = txs;
      _adjustmentRows = adjustments;
      _useInstallments = decoded['use_installments'] == true;
      _numInstallmentsController.text =
          decoded['num_installments']?.toString() ?? '';
      _numInstallments = int.tryParse(
        _numInstallmentsController.text.replaceAll(',', '').trim(),
      );
      _downPaymentController.text = decoded['down_payment']?.toString() ?? '';
      _downPayment = double.tryParse(
        _downPaymentController.text.replaceAll(',', '').trim(),
      );
      _interestRateController.text = decoded['interest_rate']?.toString() ?? '';
      _interestRate = double.tryParse(
        _interestRateController.text.replaceAll(',', '').trim(),
      );
      _firstInstallmentDueDate = InvoiceFormAutoSave.dateFromDraft(
        decoded['first_installment_due_date'],
      );
      final period = decoded['installment_period']?.toString();
      if (period == 'monthly' || period == 'days') {
        _installmentPeriod = period!;
      }
      _installmentPeriodDaysController.text =
          decoded['installment_period_days']?.toString() ?? '';
      _installmentPeriodDays = int.tryParse(
        _installmentPeriodDaysController.text.replaceAll(',', '').trim(),
      );
      _installmentRows = instRows;
      _bomIds = bomIds;
      final po = decoded['production_order_id'];
      if (po != null) {
        _productionOrderId = po is int ? po : int.tryParse(po.toString());
      }
      final pot = decoded['production_operations_total'];
      if (pot is num) _productionOperationsTotal = pot.toDouble();
      _recalculateTotalsFromLines();
    });
    _adjustTabBarLengthAfterPrefill();
    _loadCustomerBalance();
    try {
      _lastInvoiceDraftSnapshot = jsonEncode(_buildInvoiceDraftPayload());
    } catch (_) {}
  }

  Future<void> _loadProductionOrderOptions() async {
    if (_selectedInvoiceType != InvoiceType.production) return;
    setState(() => _loadingProductionOrders = true);
    try {
      final items = await ProductionOrderService().listOrders(
        businessId: widget.businessId,
        status: 'in_progress',
        take: 100,
      );
      if (!mounted) return;
      setState(() {
        _productionOrderOptions = items;
        if (_productionOrderId != null) {
          _linkedProductionOrder = items.cast<ProductionOrder?>().firstWhere(
            (o) => o?.id == _productionOrderId,
            orElse: () => _linkedProductionOrder,
          );
        }
      });
    } catch (_) {
      // انتخاب دستی سفارش اختیاری است؛ خطا را بی‌صدا رد می‌کنیم.
    } finally {
      if (mounted) setState(() => _loadingProductionOrders = false);
    }
  }

  Future<void> _applyInitialProductionOrder(int orderId) async {
    if (!_canAccessInvoiceType(InvoiceType.production, action: 'add')) return;
    try {
      final order = await ProductionOrderService().getById(
        businessId: widget.businessId,
        orderId: orderId,
      );
      if (!mounted) return;
      if (!order.isInProgress) {
        SnackBarHelper.showError(
          context,
          message: appL10n().invLeftOnlyAnInProgressOrderCan,
        );
        return;
      }
      setState(() {
        _selectedInvoiceType = InvoiceType.production;
        _productionOrderId = order.id;
        _linkedProductionOrder = order;
        _bomIds
          ..clear()
          ..add(order.bomId);
        // The invoice-level warehouse is the output warehouse. Component
        // rows carry their own planned material warehouse.
        _documentWarehouseId = order.outputWarehouseId;
        _lineItems = <InvoiceLineItem>[];
        _productionOperationsTotal = null;
      });
      _tabController.dispose();
      _tabController = TabController(
        length: _getTabCountForType(InvoiceType.production),
        vsync: this,
      );
      _attachTabListener();
      await _loadProductionOrderOptions();
      _loadLocalSettingsForCurrentType();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    }
  }

  Future<void> _selectProductionOrder(int? orderId) async {
    if (orderId == null) {
      setState(() {
        _productionOrderId = null;
        _linkedProductionOrder = null;
        _bomIds.clear();
        _lineItems = <InvoiceLineItem>[];
        _productionOperationsTotal = null;
      });
      return;
    }
    try {
      final order = await ProductionOrderService().getById(
        businessId: widget.businessId,
        orderId: orderId,
      );
      if (!mounted) return;
      if (!order.isInProgress) {
        SnackBarHelper.showError(
          context,
          message: appL10n().invLeftOnlyAnInProgressOrderCan,
        );
        return;
      }
      if (_productionOrderId == order.id) return;
      setState(() {
        _productionOrderId = order.id;
        _linkedProductionOrder = order;
        _bomIds
          ..clear()
          ..add(order.bomId);
        _documentWarehouseId = order.outputWarehouseId;
        _lineItems = <InvoiceLineItem>[];
        _productionOperationsTotal = null;
      });
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    }
  }

  Future<void> _loadInitialPerson(int personId) async {
    try {
      final person = await PersonService().getPerson(personId);
      if (!mounted || person.id == null) return;
      setState(() {
        _selectedCustomer = Customer(
          id: person.id!,
          name: person.aliasName,
          code: person.code?.toString(),
          phone: person.mobile ?? person.phone,
          email: person.email,
          address: person.address,
          isActive: person.isActive,
        );
        _selectedInvoiceType = InvoiceType.sales;
      });
      await _loadCustomerBalance();
      await _loadCustomerCreditIfNeeded();
    } catch (_) {
      // کاربر می‌تواند دستی انتخاب کند.
    }
  }

  DateTime _dateOnly(DateTime d) => DateTime(d.year, d.month, d.day);

  DateTime? _parseInvoiceIsoDay(dynamic v) {
    if (v == null) return null;
    final s = v.toString();
    if (s.length < 10) return null;
    return DateTime.tryParse(s.substring(0, 10));
  }

  void _disposeAdjustmentRows() {
    disposeInvoiceAdjustmentRows(_adjustmentRows);
    _adjustmentRows = [];
  }

  Future<void> _hydrateAdjustmentRowsFromExtra(Map<String, dynamic> ei) async {
    _disposeAdjustmentRows();
    final invType = _selectedInvoiceType;
    if (invType != InvoiceType.sales && invType != InvoiceType.purchase) {
      if (mounted) setState(() {});
      return;
    }
    final raw = ei['invoice_adjustments'];
    if (raw is! List || raw.isEmpty) {
      if (mounted) setState(() {});
      return;
    }
    final svc = AccountService();
    final newRows = <InvoiceAdjustmentFormRow>[];
    for (final e in raw) {
      if (e is! Map) continue;
      final m = Map<String, dynamic>.from(e);
      final aid = (m['account_id'] as num?)?.toInt();
      Account? acc;
      if (aid != null) {
        try {
          final j = await svc.getAccount(
            businessId: widget.businessId,
            accountId: aid,
          );
          acc = Account.fromJson(j);
        } catch (_) {}
      }
      newRows.add(InvoiceAdjustmentFormRow.fromSavedMap(m, account: acc));
    }
    if (!mounted) return;
    setState(() => _adjustmentRows = newRows);
  }

  void _disposeInstallmentRowControllersFully() {
    for (final c in _installmentPrincipalControllers.values) {
      c.dispose();
    }
    for (final c in _installmentInterestControllers.values) {
      c.dispose();
    }
    for (final c in _installmentTotalControllers.values) {
      c.dispose();
    }
    _installmentPrincipalControllers.clear();
    _installmentInterestControllers.clear();
    _installmentTotalControllers.clear();
  }

  void _adjustTabBarLengthAfterPrefill() {
    final newLen = _getTabCountForType(_selectedInvoiceType);
    final prevIdx = _tabController.index;
    if (newLen != _tabController.length) {
      _tabController.dispose();
      _tabController = TabController(
        length: newLen,
        vsync: this,
        initialIndex: prevIdx.clamp(0, newLen - 1),
      );
      _attachTabListener();
    }
  }

  /// باز کردن فاکتور مبدأ فقط برای خواندن؛ تراکنش پرداخت کپی نمی‌شود؛ اقساط به‌صورت طرح تازه ارسال می‌شود؛ نمونهٔ یونیک کالا منتقل نمی‌شود.
  Future<void> _loadInvoiceCopyFrom(int sourceInvoiceId) async {
    setState(() {
      _copyFromLoading = true;
      _copyFromErrorMessage = null;
    });

    void showErr(String msg) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: msg);
      setState(() {
        _copyFromErrorMessage = msg;
        _copyFromLoading = false;
        _transactions = [];
        _lineItems = [
          InvoiceLineItem(
            quantity: 1,
            unitPrice: 0,
            unitPriceSource: 'manual',
            discountValue: 0,
            taxRate: 0,
          ),
        ];
      });
    }

    try {
      final data = await InvoiceService(
        apiClient: ApiClient(),
      ).getInvoice(businessId: widget.businessId, invoiceId: sourceInvoiceId);
      final item = Map<String, dynamic>.from(data['item'] ?? const {});
      final String docType = (item['document_type']?.toString() ?? '');
      final String typeValue = docType.startsWith('invoice_')
          ? docType.substring('invoice_'.length)
          : docType;
      final invType = InvoiceType.fromValue(typeValue) ?? InvoiceType.sales;
      final ei = Map<String, dynamic>.from(item['extra_info'] ?? const {});

      final invoiceDateToday = DateTime(
        DateTime.now().year,
        DateTime.now().month,
        DateTime.now().day,
      );
      final oldDocDate = _parseInvoiceIsoDay(item['document_date']);

      DateTime dueOut = invoiceDateToday;
      final dueRaw = ei['due_date'];
      if (oldDocDate != null && dueRaw != null) {
        final parsedDue = _parseInvoiceIsoDay(dueRaw);
        if (parsedDue != null) {
          dueOut = invoiceDateToday.add(
            parsedDue.difference(_dateOnly(oldDocDate)),
          );
        }
      } else {
        final fb = _parseInvoiceIsoDay(dueRaw);
        if (fb != null) dueOut = fb;
      }

      final linesRaw = List<dynamic>.from(item['product_lines'] ?? const []);
      var mappedLines = invoiceLineItemsFromProductLinesForCopy(linesRaw);
      if (mappedLines.isEmpty) {
        mappedLines = [
          InvoiceLineItem(
            quantity: 1,
            unitPrice: 0,
            unitPriceSource: 'manual',
            discountValue: 0,
            taxRate: 0,
          ),
        ];
      }

      final postOk = ei['post_inventory'];
      final autop = ei['auto_post_warehouse'];
      final pinv = postOk is bool ? postOk : true;
      final autoPostResolved = autop is bool ? autop : false;
      final warehouseMode = pinv
          ? (autoPostResolved ? 'posted' : 'draft')
          : 'none';

      int? fxRateIdExtra;
      final fxx = ei['fx'];
      if (fxx is Map && fxx['mode']?.toString() == 'selected') {
        final rrid = fxx['rate_row_id'];
        if (rrid != null) {
          fxRateIdExtra = rrid is num
              ? rrid.toInt()
              : int.tryParse(rrid.toString());
        }
      }

      Customer? cust;
      Person? supplier;
      Person? seller;

      final personId = (ei['person_id'] as num?)?.toInt();
      if (personId != null) {
        try {
          final ps = PersonService(apiClient: ApiClient());
          final person = await ps.getPerson(personId);
          if (invType == InvoiceType.sales ||
              invType == InvoiceType.salesReturn) {
            cust = Customer(
              id: person.id!,
              name: person.displayName,
              code: person.code?.toString(),
              phone: person.mobile ?? person.phone,
              email: person.email,
              address: person.address,
              isActive: person.isActive,
              createdAt: person.createdAt,
            );
          } else if (invType == InvoiceType.purchase ||
              invType == InvoiceType.purchaseReturn) {
            supplier = person;
          }
        } catch (_) {}
      }

      final sellerRaw = ei['seller_id'];
      final sellerId = sellerRaw == null
          ? null
          : (sellerRaw is num
                ? sellerRaw.toInt()
                : int.tryParse(sellerRaw.toString()));
      if ((invType == InvoiceType.sales ||
              invType == InvoiceType.salesReturn) &&
          sellerId != null) {
        try {
          seller = await PersonService(
            apiClient: ApiClient(),
          ).getPerson(sellerId);
        } catch (_) {}
      }

      CommissionType? commType = _commissionType;
      double? commPct = _commissionPercentage;
      double? commAmt = _commissionAmount;
      final commission = ei['commission'];
      if (commission is Map) {
        final cm = Map<String, dynamic>.from(commission as Map);
        final ts = cm['type']?.toString();
        final val = cm['value'];
        if (ts == 'percentage') {
          commType = CommissionType.percentage;
          commPct = (val as num?)?.toDouble();
        } else if (ts == 'amount') {
          commType = CommissionType.amount;
          commAmt = (val as num?)?.toDouble();
        }
      }

      final gdBusiness = InvoiceGlobalDiscountPolicy.fromBusiness(
        await BusinessApiService.getBusiness(widget.businessId),
      );

      String gdText = '';
      var gdTyp = _globalDiscountType;
      final gd = ei['global_discount'];
      if (gd is Map) {
        final gm = Map<String, dynamic>.from(gd as Map);
        final tt = gm['type']?.toString() ?? 'amount';
        if (tt == 'percent' || tt == 'amount') gdTyp = tt;
        final gv = gm['value'];
        if (gv != null) gdText = gv.toString();
      }

      final hydrateInstall =
          installmentPlanPresentInExtra(ei) &&
          (invType == InvoiceType.sales || invType == InvoiceType.salesReturn);

      _disposeInstallmentRowControllersFully();
      var useInstallmentsLoad = hydrateInstall;

      double? dp;
      int? ni;
      double? ir;
      var ipHydr = _installmentPeriod;
      var ipdHydr = _installmentPeriodDays ?? 30;
      DateTime? firstDueHydr;
      var instalRowsOut = <Map<String, dynamic>>[];

      if (hydrateInstall) {
        final rp = ei['installment_plan'];
        if (rp is Map<String, dynamic>) {
          final planSnap = Map<String, dynamic>.from(rp);
          dp = (planSnap['down_payment'] as num?)?.toDouble() ?? 0.0;
          ni = (planSnap['num_installments'] as num?)?.toInt();
          ir = (planSnap['interest_rate'] as num?)?.toDouble();
          if (ir == null &&
              planSnap['interest_total'] != null &&
              ((ni ?? 0) > 0)) {
            final pt = (planSnap['principal_total'] as num?)?.toDouble();
            if (pt != null && pt > 0) {
              final it = (planSnap['interest_total'] as num?)?.toDouble() ?? 0;
              ir = (it / pt) * 100.0;
            }
          }
          final pd0 = planSnap['period_days'];
          if (pd0 != null) {
            ipHydr = 'days';
            ipdHydr = (pd0 as num).toInt();
          } else {
            final per = planSnap['period']?.toString().toLowerCase();
            ipHydr = per == 'days' ? 'days' : 'monthly';
            final ipdex = planSnap['period_days'];
            ipdHydr =
                (ipdex is num
                    ? ipdex.toInt()
                    : int.tryParse(ipdex?.toString() ?? '')) ??
                (_installmentPeriodDays ?? 30);
          }

          DateTime baseFirstDue = invoiceDateToday;
          final fd = planSnap['first_due_date']?.toString();
          if (fd != null && fd.length >= 10 && oldDocDate != null) {
            final oldFirst = DateTime.tryParse(
              fd.length >= 10 ? fd.substring(0, 10) : fd,
            );
            if (oldFirst != null) {
              baseFirstDue = invoiceDateToday.add(
                oldFirst.difference(_dateOnly(oldDocDate)),
              );
            }
          }
          firstDueHydr = baseFirstDue;

          final sch = planSnap['schedule'];
          final rows = <Map<String, dynamic>>[];
          if (sch is List) {
            for (var i = 0; i < sch.length; i++) {
              final it0 = sch[i];
              if (it0 is! Map) continue;
              final m = Map<String, dynamic>.from(it0 as Map);
              DateTime? due;
              final ds = m['due_date']?.toString();
              if (ds != null && ds.length >= 10) {
                due = DateTime.tryParse(ds.substring(0, 10));
              }
              if (due != null && oldDocDate != null) {
                final delta = _dateOnly(due).difference(_dateOnly(oldDocDate));
                due = invoiceDateToday.add(delta);
              }
              rows.add({
                'seq': (m['seq'] as num?)?.toInt() ?? (i + 1),
                'due_date': due ?? firstDueHydr ?? invoiceDateToday,
                'principal': (m['principal'] as num?)?.toDouble() ?? 0.0,
                'interest': (m['interest'] as num?)?.toDouble() ?? 0.0,
                'total':
                    (m['total'] as num?)?.toDouble() ??
                    (((m['principal'] as num?)?.toDouble() ?? 0) +
                        ((m['interest'] as num?)?.toDouble() ?? 0)),
                'paid_amount': 0.0,
              });
            }
          }
          instalRowsOut = rows;
          ni ??= rows.isNotEmpty ? rows.length : ni;
        } else {
          useInstallmentsLoad = false;
        }
      } else {
        useInstallmentsLoad = false;
      }

      List<int> tagIds = [];
      final tl = item['tags'];
      if (tl is List) {
        for (final el in tl) {
          if (el is Map && el['id'] != null) {
            tagIds.add((el['id'] as num).toInt());
          }
        }
      }

      final bomSrc = ei['bom_ids'];
      final bomResolved = <int>{};
      if (bomSrc is List) {
        for (final e in bomSrc) {
          final id = e is num ? e.toInt() : int.tryParse(e.toString());
          if (id != null && id > 0) bomResolved.add(id);
        }
      }
      double? prodOp = (ei['production_operations_total'] as num?)?.toDouble();
      final prodOrderRaw = ei['production_order_id'];
      final prodOrderId = prodOrderRaw == null
          ? null
          : (prodOrderRaw is num
                ? prodOrderRaw.toInt()
                : int.tryParse(prodOrderRaw.toString()));

      if (!mounted) return;

      setState(() {
        _copyFromLoading = false;
        _transactions = [];

        _globalDiscountPolicy = gdBusiness;

        _selectedInvoiceType = invType;
        _isDraft = item['is_proforma'] == true;
        _invoiceDate = invoiceDateToday;
        _dueDate = dueOut;
        _selectedCurrencyId =
            (item['currency_id'] as num?)?.toInt() ?? _selectedCurrencyId;
        _selectedProjectId = (item['project_id'] as num?)?.toInt();
        _selectedTagIds = tagIds;
        _invoiceTitle =
            item['description']?.toString().trim().isNotEmpty == true
            ? item['description'].toString()
            : null;
        _invoiceTitleController.text = _invoiceTitle ?? '';

        _invoiceWarehouseReleaseMode = warehouseMode;
        final wid = ei['warehouse_id'];
        _documentWarehouseId = wid == null
            ? null
            : (wid is num ? wid.toInt() : int.tryParse(wid.toString()));

        _manualFxRateId = fxRateIdExtra;

        _lineItems = mappedLines;

        _globalDiscountType = gdTyp == 'percent' || gdTyp == 'amount'
            ? gdTyp
            : 'percent';
        _globalDiscountValueController.text = gdText;

        _bomIds.clear();
        _bomIds.addAll(bomResolved);
        _productionOperationsTotal = prodOp;
        _productionOrderId = prodOrderId;
        _linkedProductionOrder = null;

        _useInstallments = useInstallmentsLoad;
        if (_useInstallments && hydrateInstall) {
          _downPayment = dp;
          _numInstallments = ni;
          _interestRate = ir;
          _installmentPeriod = ipHydr;
          _installmentPeriodDays = ipdHydr;
          _firstInstallmentDueDate = firstDueHydr ?? invoiceDateToday;
          _installmentRows = instalRowsOut;
          _numInstallmentsController.text = formatNumberForInput(
            _numInstallments,
            decimalPlaces: 0,
          );
          _downPaymentController.text = formatNumberForInput(_downPayment);
          _interestRateController.text = formatNumberForInput(_interestRate);
          _installmentPeriodDaysController.text = formatNumberForInput(
            ipdHydr,
            decimalPlaces: 0,
          );
          for (int idx = 0; idx < _installmentRows.length; idx++) {
            final principal =
                (_installmentRows[idx]['principal'] as num?)?.toDouble() ?? 0.0;
            final interest =
                (_installmentRows[idx]['interest'] as num?)?.toDouble() ?? 0.0;
            final total =
                (_installmentRows[idx]['total'] as num?)?.toDouble() ?? 0.0;
            _getInstallmentController(
              _installmentPrincipalControllers,
              idx,
              principal,
              updateIfChanged: false,
            );
            _getInstallmentController(
              _installmentInterestControllers,
              idx,
              interest,
              updateIfChanged: false,
            );
            _getInstallmentController(
              _installmentTotalControllers,
              idx,
              total,
              updateIfChanged: false,
            );
          }
        } else {
          _downPayment = null;
          _numInstallments = null;
          _interestRate = null;
          _firstInstallmentDueDate = null;
          _installmentRows = [];
          _numInstallmentsController.clear();
          _downPaymentController.clear();
          _interestRateController.clear();
          _installmentPeriodDaysController.text = formatNumberForInput(
            _installmentPeriodDays ?? 30,
            decimalPlaces: 0,
          );
        }

        _commissionType = commType;
        _commissionPercentage = commPct;
        _commissionAmount = commAmt;
        _selectedCustomer = cust;
        _selectedSupplier = supplier;
        _selectedSeller = seller;

        _recalculateTotalsFromLines();
      });

      _adjustTabBarLengthAfterPrefill();
      await _hydrateAdjustmentRowsFromExtra(ei);
      await _reloadFxRates();
      if (_selectedCustomer != null) {
        await _loadCustomerBalance();
        await _loadCustomerCreditIfNeeded();
      }
      if (mounted) {
        setState(_applyCurrencyMetaFromCache);
      }
      if (invType == InvoiceType.production) {
        await _loadProductionOrderOptions();
        if (_productionOrderId != null) {
          await _selectProductionOrder(_productionOrderId);
        }
      }
    } catch (e) {
      if (!mounted) return;
      showErr(ErrorExtractor.forContext(e, context));
    }
  }

  /// آخرین نوع تخفیف ذخیره‌شده (درصدی/مقداری) را روی ردیف‌های اولیه اعمال می‌کند.
  Future<void> _applySavedInvoiceLineDiscountType() async {
    final dt = await InvoiceLinePreferences.getDefaultDiscountType();
    if (!mounted) return;
    if (widget.copyFromInvoiceId != null) return;
    setState(() {
      if (_lineItems.isEmpty) return;
      _lineItems[0] = _lineItems[0].copyWith(discountType: dt);
    });
  }

  void _attachTabListener() {
    _tabController.addListener(() {
      try {
        final isSettingsSelected =
            _tabController.index == (_tabController.length - 1);
        if (isSettingsSelected) {
          // بارگذاری تازه پلن‌ها هنگام ورود به تب تنظیمات
          _loadInstallmentPlans();
        }
      } catch (_) {}
    });
  }

  Future<void> _loadInstallmentPlans() async {
    try {
      final items = await CreditApiService.listInstallmentPlans(
        widget.businessId,
        onlyActive: true,
      );
      setState(() {
        _installmentPlans = items;
      });
    } catch (_) {}
  }

  Future<void> _loadPrintTemplates() async {
    setState(() {
      _isLoadingPrintTemplates = true;
    });
    try {
      final service = ReportTemplateService(ApiClient());
      final results = await Future.wait([
        service.listTemplates(
          businessId: widget.businessId,
          moduleKey: 'invoices',
          subtype: 'detail',
          status: 'published',
        ),
        service.listTemplates(
          businessId: widget.businessId,
          moduleKey: 'invoices',
          subtype: 'receipt',
          status: 'published',
        ),
      ]);
      if (!mounted) return;
      setState(() {
        _availablePrintTemplates = results[0];
        _availableReceiptPrintTemplates = results[1];
        _syncPrintTemplateWithPaperSize();
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          _availablePrintTemplates = const [];
          _availableReceiptPrintTemplates = const [];
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoadingPrintTemplates = false;
        });
      }
    }
  }

  List<Map<String, dynamic>> get _printTemplatesForCurrentPaper =>
      isInvoiceReceiptPaper(_selectedPaperSize)
      ? _availableReceiptPrintTemplates
      : _availablePrintTemplates;

  void _syncPrintTemplateWithPaperSize() {
    final ids = _printTemplatesForCurrentPaper
        .map((tpl) => tpl['id']?.toString())
        .whereType<String>()
        .toSet();
    if (_selectedPrintTemplate != null &&
        !ids.contains(_selectedPrintTemplate)) {
      _selectedPrintTemplate = null;
    }
    if (isInvoiceReceiptPaper(_selectedPaperSize)) {
      _selectedPaperOrientation = 'portrait';
    }
  }

  Future<void> _loadPrintSettings() async {
    try {
      final data = await BusinessApiService.getPrintSettings(widget.businessId);
      final defaultSettings = (data['default'] as Map?)
          ?.cast<String, dynamic>();
      final perTypeRaw = (data['per_type'] as Map?)?.cast<String, dynamic>();
      final perType = <String, Map<String, dynamic>>{};
      perTypeRaw?.forEach((key, value) {
        if (value is Map) {
          perType[key] = value.cast<String, dynamic>();
        }
      });
      if (!mounted) return;
      setState(() {
        _businessPrintSettingsDefault = defaultSettings;
        _businessPrintSettingsPerType = perType;
      });
      _applyPrintSettingsForCurrentType();
    } catch (e) {
      if (mounted) {
        _showError(
          appL10n().invLeftErrorLoadingPrintSettingsP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    } finally {
      // no-op
    }
  }

  void _applyPrintSettingsForCurrentType() {
    if (_hasUserCustomizedSettings) {
      return;
    }
    final selectedType = _selectedInvoiceType;
    Map<String, dynamic>? target;
    if (selectedType != null) {
      final key = _convertInvoiceTypeToApi(selectedType);
      target = _businessPrintSettingsPerType[key];
    }
    target ??= _businessPrintSettingsDefault;
    if (target == null) {
      return;
    }
    final showStamp = target['show_stamp'];
    if (showStamp is bool) {
      setState(() {
        _showStampOnPrint = showStamp;
      });
    }
    final sqr = target['show_share_qr'];
    if (sqr is bool) {
      setState(() {
        _businessPrintAllowsShareQr = sqr;
        if (!_hasUserCustomizedSettings) {
          _showShareQrOnPrint = sqr;
        }
      });
    } else {
      setState(() {
        _businessPrintAllowsShareQr = false;
        if (!_hasUserCustomizedSettings) {
          _showShareQrOnPrint = false;
        }
      });
    }
    _loadLocalSettingsForCurrentType();
  }

  void _loadLocalSettingsForCurrentType() {
    _warehouseReleaseModeFromLocal = false;
    void scheduleBusinessDefault() {
      if (!_warehouseReleaseModeFromLocal) {
        Future.microtask(() => _loadBusinessInvoiceWarehouseDefaults());
      }
    }

    if (!kIsWeb) {
      scheduleBusinessDefault();
      return;
    }
    final key = _currentSettingsStorageKey();
    if (key == null) {
      scheduleBusinessDefault();
      return;
    }
    final raw = web_utils.getLocalStorageValue(key);
    if (raw == null || raw.isEmpty) {
      scheduleBusinessDefault();
      return;
    }
    try {
      final Map<String, dynamic> data = jsonDecode(raw);
      setState(() {
        final savedPrintAfterSave = _parseBool(data['print_after_save']);
        if (savedPrintAfterSave != null) {
          _printAfterSave = savedPrintAfterSave;
        }
        _selectedPaperSize = data['paper_size']?.toString();
        _selectedPrintTemplate = data['print_template']?.toString();
        final orientation = data['orientation']?.toString();
        if (orientation != null && orientation.isNotEmpty) {
          _selectedPaperOrientation = orientation;
        }
        if (isInvoiceReceiptPaper(_selectedPaperSize)) {
          _selectedPaperOrientation = 'portrait';
        }
        final showStamp = _parseBool(data['show_stamp']);
        if (showStamp != null) {
          _showStampOnPrint = showStamp;
        }
        final showSq = _parseBool(data['show_share_qr']);
        if (showSq != null) {
          _showShareQrOnPrint = showSq;
        }
        final sendTax = _parseBool(data['send_to_tax_folder']);
        if (sendTax != null) {
          _sendToTaxFolder = sendTax;
        }
        final modeRaw = data['invoice_warehouse_release_mode']
            ?.toString()
            .trim()
            .toLowerCase();
        if (modeRaw != null &&
            (modeRaw == 'none' || modeRaw == 'draft' || modeRaw == 'posted')) {
          _invoiceWarehouseReleaseMode = modeRaw;
          _warehouseReleaseModeFromLocal = true;
        } else {
          final postInventory = _parseBool(data['post_inventory']);
          if (postInventory != null) {
            _warehouseReleaseModeFromLocal = true;
            _invoiceWarehouseReleaseMode = postInventory ? 'draft' : 'none';
          }
        }
        final documentWarehouseId = data['document_warehouse_id'];
        if (documentWarehouseId != null) {
          _documentWarehouseId = (documentWarehouseId is num)
              ? documentWarehouseId.toInt()
              : int.tryParse(documentWarehouseId.toString());
        }
        final ignoreCredit = _parseBool(data['ignore_credit_check']);
        if (ignoreCredit != null) {
          _ignoreCreditCheck = ignoreCredit;
        }
        final useInstallments = _parseBool(data['use_installments']);
        if (useInstallments != null) {
          _useInstallments = useInstallments;
        }
      });
      _hasUserCustomizedSettings = true;
      scheduleBusinessDefault();
    } catch (_) {
      scheduleBusinessDefault();
    }
  }

  Future<void> _loadBusinessInvoiceWarehouseDefaults() async {
    if (_warehouseReleaseModeFromLocal) return;
    try {
      final b = await BusinessApiService.getBusiness(widget.businessId);
      if (!mounted) return;
      setState(() {
        _invoiceWarehouseReleaseMode = b.invoiceWarehouseReleaseMode;
        _globalDiscountPolicy = InvoiceGlobalDiscountPolicy.fromBusiness(b);
        _recalculateTotalsFromLines();
      });
    } catch (_) {
      // نادیده گرفتن؛ پیش‌فرض draft روی UI باقی می‌ماند
    }
  }

  void _saveLocalSettings() {
    if (!kIsWeb) return;
    final key = _currentSettingsStorageKey();
    if (key == null) return;
    final data = jsonEncode({
      'print_after_save': _printAfterSave,
      'paper_size': _selectedPaperSize,
      'print_template': _selectedPrintTemplate,
      'orientation': _selectedPaperOrientation,
      'show_stamp': _showStampOnPrint,
      'show_share_qr': _showShareQrOnPrint,
      'send_to_tax_folder': _sendToTaxFolder,
      'invoice_warehouse_release_mode': _invoiceWarehouseReleaseMode,
      'document_warehouse_id': _documentWarehouseId,
      'ignore_credit_check': _ignoreCreditCheck,
      'use_installments': _useInstallments,
    });
    web_utils.setLocalStorageValue(key, data);
  }

  bool? _parseBool(dynamic value) {
    if (value is bool) return value;
    if (value is num) return value != 0;
    if (value is String) {
      final normalized = value.trim().toLowerCase();
      if (normalized.isEmpty) return null;
      if (normalized == 'true' ||
          normalized == '1' ||
          normalized == 'yes' ||
          normalized == 'on') {
        return true;
      }
      if (normalized == 'false' ||
          normalized == '0' ||
          normalized == 'no' ||
          normalized == 'off') {
        return false;
      }
    }
    return null;
  }

  String? _currentSettingsStorageKey() {
    final type = _selectedInvoiceType;
    if (type == null) {
      return null;
    }
    return 'invoice_settings_${widget.businessId}_${type.value}';
  }

  Future<void> _loadCustomerCreditIfNeeded() async {
    if (_selectedCustomer == null) return;
    try {
      final data = await CreditApiService.getPersonCredit(
        widget.businessId,
        _selectedCustomer!.id,
      );
      setState(() {
        _customerCreditInfo = data;
      });
    } catch (_) {
      // در صورت خطا، فقط نادیده بگیر
    }
  }

  // متد helper برای ایجاد یا دریافت Controller برای فیلدهای جدول اقساط
  TextEditingController _getInstallmentController(
    Map<int, TextEditingController> controllers,
    int index,
    double value, {
    bool updateIfChanged = true,
  }) {
    if (!controllers.containsKey(index)) {
      controllers[index] = TextEditingController(
        text: formatNumberForInput(value, decimalPlaces: 0),
      );
    } else if (updateIfChanged) {
      // به‌روزرسانی مقدار Controller اگر تغییر کرده باشد
      final currentText = formatNumberForInput(value, decimalPlaces: 0);
      final controller = controllers[index]!;
      // فقط اگر مقدار واقعاً تغییر کرده باشد، به‌روز کن
      // توجه: این ممکن است مقدار تایپ شده توسط کاربر را بازنویسی کند
      // بنابراین فقط در autoDistribute استفاده می‌شود (updateIfChanged: false)
      if (controller.text != currentText) {
        controller.text = currentText;
      }
    }
    return controllers[index]!;
  }

  // پاک کردن Controller های اضافی وقتی ردیف‌ها حذف می‌شوند
  void _cleanupInstallmentControllers() {
    final maxIndex = _installmentRows.length - 1;
    // حذف Controller های مربوط به ردیف‌های حذف شده
    _installmentPrincipalControllers.removeWhere((key, _) => key > maxIndex);
    _installmentInterestControllers.removeWhere((key, _) => key > maxIndex);
    _installmentTotalControllers.removeWhere((key, _) => key > maxIndex);
  }

  Widget _buildInstallmentsTab() {
    // ابزارها: تولید خودکار، افزودن/حذف ردیف
    void autoDistribute() {
      final n = _numInstallments ?? 0;
      if (n <= 0) return;
      final start = _firstInstallmentDueDate ?? _invoiceDate ?? DateTime.now();
      final periodDays = (_installmentPeriod == 'monthly')
          ? 30
          : (_installmentPeriodDays ?? 30);
      // محاسبه اصل با لحاظ پیش‌پرداخت (مبلغ نهایی فاکتور شامل اضافات/کسورات)
      final totalNet = _invoiceGrandTotal.toDouble();
      final principalTarget = (totalNet - (_downPayment ?? 0)).clamp(
        0,
        double.infinity,
      );
      final principalTotal = principalTarget;

      final method = _selectedInstallmentPlan?.method ?? 'flat';
      final rate = (_interestRate ?? 0.0);

      final rows = <Map<String, dynamic>>[];

      if (method == 'amortized' && rate > 0) {
        // قسط ثابت بر اساس نرخ سود هر دوره (rate درصد به‌ازای هر قسط)
        final i = rate / 100.0;
        final nDouble = n.toDouble();
        double installmentAmount;
        if (i == 0) {
          installmentAmount = principalTotal / nDouble;
        } else {
          final powFactor = math.pow(1 + i, nDouble) as double;
          installmentAmount = principalTotal * i * powFactor / (powFactor - 1);
        }
        double remainingPrincipal = principalTotal.toDouble();
        for (int k = 0; k < n; k++) {
          final due = start.add(Duration(days: periodDays * k));
          double interest = remainingPrincipal * i;
          double principalPay = installmentAmount - interest;
          if (k == n - 1) {
            // آخرین قسط: تسویه باقیمانده برای جلوگیری از خطای اعشاری
            principalPay = remainingPrincipal;
            interest = installmentAmount - principalPay;
          }
          if (principalPay < 0) principalPay = 0;
          remainingPrincipal -= principalPay;
          // رند کردن به مبلغ بدون اعشار
          final principalInt = principalPay.round();
          final interestInt = interest.round();
          rows.add({
            'seq': k + 1,
            'due_date': due,
            'principal': principalInt.toDouble(),
            'interest': interestInt.toDouble(),
            'total': (principalInt + interestInt).toDouble(),
          });
        }
        setState(() {
          _installmentRows = rows;
          // به‌روزرسانی Controller ها بعد از تغییر ردیف‌ها
          for (int idx = 0; idx < rows.length; idx++) {
            final principal = rows[idx]['principal'] as double? ?? 0.0;
            final interest = rows[idx]['interest'] as double? ?? 0.0;
            final total = rows[idx]['total'] as double? ?? 0.0;
            _getInstallmentController(
              _installmentPrincipalControllers,
              idx,
              principal,
              updateIfChanged: false,
            );
            _getInstallmentController(
              _installmentInterestControllers,
              idx,
              interest,
              updateIfChanged: false,
            );
            _getInstallmentController(
              _installmentTotalControllers,
              idx,
              total,
              updateIfChanged: false,
            );
          }
          _cleanupInstallmentControllers();
        });
      } else {
        // روش ساده flat: تقسیم مساوی اصل و سود کل
        final principalTotalRounded = principalTotal
            .round(); // کل اصل بدون اعشار
        final basePrincipal = principalTotalRounded ~/ n;
        int remainderPrincipal = principalTotalRounded - (basePrincipal * n);
        final interestTotal = ((principalTotal * (rate / 100.0))).round();
        final baseInterest = interestTotal ~/ n;
        int remainderInterest = interestTotal - (baseInterest * n);
        for (int i = 0; i < n; i++) {
          final due = start.add(Duration(days: periodDays * i));
          final principal = basePrincipal + (remainderPrincipal > 0 ? 1 : 0);
          if (remainderPrincipal > 0) remainderPrincipal -= 1;
          final interest = baseInterest + (remainderInterest > 0 ? 1 : 0);
          if (remainderInterest > 0) remainderInterest -= 1;
          rows.add({
            'seq': i + 1,
            'due_date': due,
            'principal': principal.toDouble(),
            'interest': interest.toDouble(),
            'total': (principal + interest).toDouble(),
          });
        }
        setState(() {
          _installmentRows = rows;
          // به‌روزرسانی Controller ها بعد از تغییر ردیف‌ها
          for (int idx = 0; idx < rows.length; idx++) {
            final principal = rows[idx]['principal'] as double? ?? 0.0;
            final interest = rows[idx]['interest'] as double? ?? 0.0;
            final total = rows[idx]['total'] as double? ?? 0.0;
            _getInstallmentController(
              _installmentPrincipalControllers,
              idx,
              principal,
              updateIfChanged: false,
            );
            _getInstallmentController(
              _installmentInterestControllers,
              idx,
              interest,
              updateIfChanged: false,
            );
            _getInstallmentController(
              _installmentTotalControllers,
              idx,
              total,
              updateIfChanged: false,
            );
          }
          _cleanupInstallmentControllers();
        });
      }
    }

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // انتخاب پلن اقساط و اعمال خودکار
          Row(
            children: [
              Expanded(
                child: DropdownButtonFormField<InstallmentPlan>(
                  value: _selectedInstallmentPlan,
                  items: _installmentPlans.map((p) {
                    return DropdownMenuItem(
                      value: p,
                      child: Text(
                        '${p.name} • ${p.numInstallments} ${appL10n().installmentsCount} / ${p.periodDays} ${appL10n().installmentDaysLength}',
                      ),
                    );
                  }).toList(),
                  onChanged: (v) {
                    setState(() {
                      _selectedInstallmentPlan = v;
                      final plan = v;
                      if (plan != null) {
                        _useInstallments = true;
                        _numInstallments = plan.numInstallments;
                        _installmentPeriod = 'days';
                        _installmentPeriodDays = plan.periodDays;
                        _interestRate = plan.interestRate ?? 0.0;
                        final dpPercent = plan.downPaymentPercent ?? 0.0;
                        _downPayment =
                            (_invoiceGrandTotal.toDouble() * dpPercent / 100.0);
                        // به‌روزرسانی Controller ها
                        _numInstallmentsController.text = formatNumberForInput(
                          _numInstallments,
                          decimalPlaces: 0,
                        );
                        _downPaymentController.text = formatNumberForInput(
                          _downPayment,
                        );
                        _interestRateController.text = formatNumberForInput(
                          _interestRate,
                        );
                        _installmentPeriodDaysController.text =
                            formatNumberForInput(
                              _installmentPeriodDays,
                              decimalPlaces: 0,
                            );
                      }
                    });
                    autoDistribute();
                  },
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(
                      context,
                    ).selectInstallmentPlan,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton.icon(
                onPressed: () {
                  final plan = _selectedInstallmentPlan;
                  if (plan == null) return;
                  setState(() {
                    _useInstallments = true;
                    _numInstallments = plan.numInstallments;
                    _installmentPeriod = 'days';
                    _installmentPeriodDays = plan.periodDays;
                    _interestRate = plan.interestRate ?? 0.0;
                    // محاسبه پیش‌پرداخت از درصد پلن بر اساس جمع کنونی
                    final dpPercent = plan.downPaymentPercent ?? 0.0;
                    _downPayment =
                        (_invoiceGrandTotal.toDouble() * dpPercent / 100.0);
                    _firstInstallmentDueDate = _invoiceDate ?? DateTime.now();
                    // به‌روزرسانی Controller ها
                    _numInstallmentsController.text = formatNumberForInput(
                      _numInstallments,
                      decimalPlaces: 0,
                    );
                    _downPaymentController.text = formatNumberForInput(
                      _downPayment,
                    );
                    _interestRateController.text = formatNumberForInput(
                      _interestRate,
                    );
                    _installmentPeriodDaysController.text =
                        formatNumberForInput(
                          _installmentPeriodDays,
                          decimalPlaces: 0,
                        );
                  });
                  autoDistribute();
                },
                icon: const Icon(Icons.playlist_add_check),
                label: Text(appL10n().applyPlan),
              ),
            ],
          ),
          const SizedBox(height: 12),
          // تنظیمات پلن و پارامترها (تجمیع‌شده)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                children: [
                  // تعداد اقساط و پیش‌پرداخت
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _numInstallmentsController,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(
                              context,
                            ).installmentsCount,
                            border: const OutlineInputBorder(),
                          ),
                          keyboardType: TextInputType.number,
                          inputFormatters: const [
                            EnglishDigitsFormatter(),
                            ThousandsSeparatorInputFormatter(
                              allowDecimal: false,
                            ),
                          ],
                          onChanged: (v) {
                            final n = parseFormattedInt(v);
                            _numInstallments = n;
                            // بدون setState برای جلوگیری از rebuild
                          },
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: TextFormField(
                          controller: _downPaymentController,
                          decoration: InputDecoration(
                            labelText: appL10n().downPayment,
                            border: const OutlineInputBorder(),
                          ),
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                          inputFormatters: const [
                            EnglishDigitsFormatter(),
                            ThousandsSeparatorInputFormatter(
                              allowDecimal: true,
                            ),
                          ],
                          onChanged: (v) {
                            final d = parseFormattedDouble(v);
                            _downPayment = d;
                            // بدون setState برای جلوگیری از rebuild
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  // نرخ سود و دوره‌بندی
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _interestRateController,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(
                              context,
                            ).interestRatePercent,
                            border: const OutlineInputBorder(),
                          ),
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                          inputFormatters: const [
                            EnglishDigitsFormatter(),
                            ThousandsSeparatorInputFormatter(
                              allowDecimal: true,
                            ),
                          ],
                          onChanged: (v) {
                            final r = parseFormattedDouble(v);
                            _interestRate = r;
                            // بدون setState برای جلوگیری از rebuild
                          },
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          value: _installmentPeriod,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(
                              context,
                            ).installmentsPeriod,
                            border: const OutlineInputBorder(),
                          ),
                          items: [
                            DropdownMenuItem(
                              value: 'monthly',
                              child: Text(
                                AppLocalizations.of(
                                  context,
                                ).installmentsMonthly,
                              ),
                            ),
                            DropdownMenuItem(
                              value: 'days',
                              child: Text(
                                AppLocalizations.of(
                                  context,
                                ).installmentsDaysBased,
                              ),
                            ),
                          ],
                          onChanged: (v) {
                            setState(() {
                              _installmentPeriod = v ?? 'monthly';
                            });
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  if (_installmentPeriod == 'days')
                    TextFormField(
                      controller: _installmentPeriodDaysController,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(
                          context,
                        ).installmentDaysLength,
                        border: const OutlineInputBorder(),
                      ),
                      keyboardType: TextInputType.number,
                      inputFormatters: const [
                        EnglishDigitsFormatter(),
                        ThousandsSeparatorInputFormatter(allowDecimal: false),
                      ],
                      onChanged: (v) {
                        final d = parseFormattedInt(v);
                        _installmentPeriodDays = d;
                        // بدون setState برای جلوگیری از rebuild
                      },
                    ),
                  if (_installmentPeriod == 'days') const SizedBox(height: 12),
                  // تاریخ سررسید اولین قسط
                  Align(
                    alignment: Alignment.centerLeft,
                    child: SizedBox(
                      width: 320,
                      child: DateInputField(
                        labelText: AppLocalizations.of(
                          context,
                        ).firstInstallmentDueDate,
                        value:
                            _firstInstallmentDueDate ??
                            _invoiceDate ??
                            DateTime.now(),
                        onChanged: (d) {
                          setState(() => _firstInstallmentDueDate = d);
                        },
                        calendarController: widget.calendarController,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          if (_selectedCustomer != null) ...[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    const Icon(Icons.person),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(appL10n().rpCustomerP0('${_selectedCustomer!.name}')),
                          if (_customerCreditInfo != null) ...[
                            const SizedBox(height: 4),
                            Builder(
                              builder: (context) {
                                final effectiveLimit =
                                    (_customerCreditInfo!['effective_credit_limit']
                                            as num?)
                                        ?.toDouble();
                                final used = (_customerBalance ?? 0) < 0
                                    ? -_customerBalance!
                                    : 0;
                                final remaining = effectiveLimit != null
                                    ? (effectiveLimit - used)
                                    : null;
                                final creditEnabled =
                                    _customerCreditInfo!['credit_check_enabled'];
                                final enabledText = (creditEnabled == null)
                                    ? appL10n().invLeftFollowSystemSettings
                                    : (creditEnabled == true
                                          ? appL10n().invLeftCreditControlOn
                                          : appL10n().invLeftCreditControlOff);
                                final limitExceeded =
                                    _isCreditLimitExceededApprox;
                                return Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    if (effectiveLimit != null)
                                      Text(
                                        appL10n().invLeftEffectiveCreditLimitP0('${effectiveLimit.toStringAsFixed(0)}'),
                                      ),
                                    if (remaining != null)
                                      Text(
                                        appL10n().invLeftApproximateRemainingCreditP0('${remaining.toStringAsFixed(0)}'),
                                      ),
                                    Text(
                                      enabledText,
                                      style: Theme.of(
                                        context,
                                      ).textTheme.bodySmall,
                                    ),
                                    if (limitExceeded && !_ignoreCreditCheck)
                                      Padding(
                                        padding: const EdgeInsets.only(top: 4),
                                        child: Text(
                                          appL10n().invLeftSavingThisInvoiceWillLikelyExceed,
                                          style: Theme.of(context)
                                              .textTheme
                                              .bodySmall
                                              ?.copyWith(
                                                color:
                                                    SemanticColorResolver.negative(
                                                      context,
                                                    ),
                                              ),
                                        ),
                                      ),
                                    if (limitExceeded && _ignoreCreditCheck)
                                      Padding(
                                        padding: const EdgeInsets.only(top: 4),
                                        child: Text(
                                          appL10n().invLeftWarningThisInvoiceWillBeSaved,
                                          style: Theme.of(context)
                                              .textTheme
                                              .bodySmall
                                              ?.copyWith(
                                                color:
                                                    SemanticColorResolver.warning(
                                                      context,
                                                    ),
                                              ),
                                        ),
                                      ),
                                  ],
                                );
                              },
                            ),
                          ],
                        ],
                      ),
                    ),
                    if (_customerBalance != null)
                      Text(appL10n().invLeftBalanceP0('${_customerBalance!.toStringAsFixed(0)}')),
                    const SizedBox(width: 8),
                    if (_customerStatus != null)
                      Chip(label: Text(_customerStatus!)),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],
          Row(
            children: [
              ElevatedButton.icon(
                onPressed: autoDistribute,
                icon: const Icon(Icons.auto_fix_high),
                label: Text(appL10n().invLeftAutoGenerateInstallments),
              ),
              const SizedBox(width: 8),
              ElevatedButton.icon(
                onPressed: () {
                  setState(() {
                    final idx = _installmentRows.length + 1;
                    final newIndex = _installmentRows.length;
                    _installmentRows.add({
                      'seq': idx,
                      'due_date':
                          _firstInstallmentDueDate ??
                          _invoiceDate ??
                          DateTime.now(),
                      'principal': 0.0,
                      'interest': 0.0,
                      'total': 0.0,
                    });
                    // ایجاد Controller های جدید برای ردیف اضافه شده
                    _getInstallmentController(
                      _installmentPrincipalControllers,
                      newIndex,
                      0.0,
                    );
                    _getInstallmentController(
                      _installmentInterestControllers,
                      newIndex,
                      0.0,
                    );
                    _getInstallmentController(
                      _installmentTotalControllers,
                      newIndex,
                      0.0,
                    );
                  });
                },
                icon: const Icon(Icons.add),
                label: Text(appL10n().invLeftAddInstallment),
              ),
              const SizedBox(width: 8),
              OutlinedButton.icon(
                onPressed: () {
                  // تراز اختلاف
                  final n = _installmentRows.length;
                  if (n == 0) return;
                  final totalNet = _invoiceGrandTotal.toDouble();
                  final principalTarget = (totalNet - (_downPayment ?? 0))
                      .clamp(0, double.infinity);
                  double sumPrincipal = 0;
                  for (final r in _installmentRows) {
                    sumPrincipal += (r['principal'] as num?)?.toDouble() ?? 0.0;
                  }
                  double remaining = sumPrincipal - principalTarget;
                  for (
                    int idx = n - 1;
                    idx >= 0 && remaining.abs() > 0.0001;
                    idx--
                  ) {
                    final current =
                        (_installmentRows[idx]['principal'] as num?)
                            ?.toDouble() ??
                        0.0;
                    double newPrincipal;
                    if (remaining > 0) {
                      final canReduce = current;
                      final reduce = remaining > canReduce
                          ? canReduce
                          : remaining;
                      newPrincipal = (current - reduce).clamp(
                        0,
                        double.infinity,
                      );
                      remaining -= reduce;
                    } else {
                      newPrincipal = current + (-remaining);
                      remaining = 0;
                    }
                    _installmentRows[idx]['principal'] = newPrincipal;
                    _installmentRows[idx]['total'] =
                        newPrincipal +
                        ((_installmentRows[idx]['interest'] as num?)
                                ?.toDouble() ??
                            0.0);
                  }
                  setState(() {});
                  SnackBarHelper.show(
                    context,
                    message: appL10n().invLeftInstallmentPrincipalDifferenceBalanced,
                  );
                },
                icon: const Icon(Icons.tune),
                label: Text(appL10n().invLeftBalancePrincipalDifference),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                children: [
                  Row(
                    children: [
                      SizedBox(
                        width: 50,
                        child: Text(appL10n().rowNumber, textAlign: TextAlign.center),
                      ),
                      Expanded(child: Text(appL10n().installmentsTableDueDate)),
                      Expanded(child: Text(appL10n().installmentsTablePrincipal)),
                      Expanded(child: Text(appL10n().installmentsTableInterest)),
                      Expanded(child: Text(appL10n().woocommerceStatsTotalLabel)),
                      SizedBox(width: 40),
                    ],
                  ),
                  const Divider(),
                  ..._installmentRows.asMap().entries.map((entry) {
                    final i = entry.key;
                    final r = entry.value;
                    final seq = (r['seq'] as int?) ?? (i + 1);
                    final due = (r['due_date'] as DateTime?) ?? DateTime.now();
                    final principal =
                        (r['principal'] as num?)?.toDouble() ?? 0.0;
                    final interest = (r['interest'] as num?)?.toDouble() ?? 0.0;
                    final total =
                        (r['total'] as num?)?.toDouble() ??
                        (principal + interest);
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          SizedBox(
                            width: 50,
                            child: Center(
                              child: Text(
                                '#$seq',
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ),
                          ),
                          Expanded(
                            child: DateInputField(
                              value: due,
                              calendarController: widget.calendarController,
                              labelText: appL10n().dateLabel,
                              isDense: true,
                              onChanged: (d) {
                                setState(
                                  () => _installmentRows[i]['due_date'] =
                                      d ?? due,
                                );
                              },
                            ),
                          ),
                          Expanded(
                            child: TextFormField(
                              controller: _getInstallmentController(
                                _installmentPrincipalControllers,
                                i,
                                principal,
                              ),
                              keyboardType: TextInputType.number,
                              inputFormatters: const [
                                EnglishDigitsFormatter(),
                                ThousandsSeparatorInputFormatter(
                                  allowDecimal: false,
                                ),
                              ],
                              onChanged: (v) {
                                final pInt = parseFormattedInt(v) ?? 0;
                                final p = pInt.toDouble();
                                _installmentRows[i]['principal'] = p;
                                _installmentRows[i]['total'] =
                                    p +
                                    ((_installmentRows[i]['interest'] as num?)
                                            ?.toDouble() ??
                                        0.0);
                                // به‌روزرسانی Controller جمع
                                final newTotal =
                                    _installmentRows[i]['total'] as double? ??
                                    0.0;
                                _getInstallmentController(
                                  _installmentTotalControllers,
                                  i,
                                  newTotal,
                                );
                                // بدون setState برای جلوگیری از rebuild
                              },
                              decoration: const InputDecoration(
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                            ),
                          ),
                          Expanded(
                            child: TextFormField(
                              controller: _getInstallmentController(
                                _installmentInterestControllers,
                                i,
                                interest,
                              ),
                              keyboardType: TextInputType.number,
                              inputFormatters: const [
                                EnglishDigitsFormatter(),
                                ThousandsSeparatorInputFormatter(
                                  allowDecimal: false,
                                ),
                              ],
                              onChanged: (v) {
                                final sInt = parseFormattedInt(v) ?? 0;
                                final s = sInt.toDouble(); // سود بدون اعشار
                                _installmentRows[i]['interest'] = s;
                                _installmentRows[i]['total'] =
                                    s +
                                    ((_installmentRows[i]['principal'] as num?)
                                            ?.toDouble() ??
                                        0.0);
                                // به‌روزرسانی Controller جمع
                                final newTotal =
                                    _installmentRows[i]['total'] as double? ??
                                    0.0;
                                _getInstallmentController(
                                  _installmentTotalControllers,
                                  i,
                                  newTotal,
                                );
                                // بدون setState برای جلوگیری از rebuild
                              },
                              decoration: const InputDecoration(
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                            ),
                          ),
                          Expanded(
                            child: TextFormField(
                              controller: _getInstallmentController(
                                _installmentTotalControllers,
                                i,
                                total,
                              ),
                              keyboardType: TextInputType.number,
                              inputFormatters: const [
                                EnglishDigitsFormatter(),
                                ThousandsSeparatorInputFormatter(
                                  allowDecimal: false,
                                ),
                              ],
                              onChanged: (v) {
                                final totInt = parseFormattedInt(v) ?? 0;
                                final tot = totInt.toDouble();
                                _installmentRows[i]['total'] = tot;
                                // بدون setState برای جلوگیری از rebuild
                              },
                              decoration: const InputDecoration(
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                            ),
                          ),
                          IconButton(
                            onPressed: () {
                              setState(() {
                                // Dispose و حذف Controller های ردیف حذف شده
                                _installmentPrincipalControllers[i]?.dispose();
                                _installmentInterestControllers[i]?.dispose();
                                _installmentTotalControllers[i]?.dispose();
                                _installmentPrincipalControllers.remove(i);
                                _installmentInterestControllers.remove(i);
                                _installmentTotalControllers.remove(i);

                                // حذف ردیف
                                _installmentRows.removeAt(i);

                                // بازسازی Controller ها برای ردیف‌های باقی‌مانده با index جدید
                                // ابتدا همه Controller های بعدی را dispose کن
                                for (
                                  int idx = i;
                                  idx < _installmentRows.length + 10;
                                  idx++
                                ) {
                                  if (_installmentPrincipalControllers
                                      .containsKey(idx)) {
                                    _installmentPrincipalControllers[idx]
                                        ?.dispose();
                                    _installmentInterestControllers[idx]
                                        ?.dispose();
                                    _installmentTotalControllers[idx]
                                        ?.dispose();
                                    _installmentPrincipalControllers.remove(
                                      idx,
                                    );
                                    _installmentInterestControllers.remove(idx);
                                    _installmentTotalControllers.remove(idx);
                                  }
                                }

                                // حالا Controller های جدید برای ردیف‌های باقی‌مانده بساز
                                for (
                                  int idx = 0;
                                  idx < _installmentRows.length;
                                  idx++
                                ) {
                                  final principal =
                                      (_installmentRows[idx]['principal']
                                              as num?)
                                          ?.toDouble() ??
                                      0.0;
                                  final interest =
                                      (_installmentRows[idx]['interest']
                                              as num?)
                                          ?.toDouble() ??
                                      0.0;
                                  final total =
                                      (_installmentRows[idx]['total'] as num?)
                                          ?.toDouble() ??
                                      0.0;
                                  _getInstallmentController(
                                    _installmentPrincipalControllers,
                                    idx,
                                    principal,
                                    updateIfChanged: false,
                                  );
                                  _getInstallmentController(
                                    _installmentInterestControllers,
                                    idx,
                                    interest,
                                    updateIfChanged: false,
                                  );
                                  _getInstallmentController(
                                    _installmentTotalControllers,
                                    idx,
                                    total,
                                    updateIfChanged: false,
                                  );
                                }
                              });
                            },
                            icon: const Icon(Icons.delete_outline),
                            tooltip: appL10n().reportTemplateDelete,
                          ),
                        ],
                      ),
                    );
                  }),
                  const Divider(),
                  // خلاصه اقساط
                  Builder(
                    builder: (context) {
                      final sumPrincipal = _installmentsPrincipalTotal;
                      final sumInterest = _installmentsInterestTotal;
                      final sumTotal = _installmentsTotal;
                      final targetPrincipal =
                          (_invoiceGrandTotal.toDouble() - (_downPayment ?? 0))
                              .clamp(0, double.infinity);
                      final diff = sumPrincipal - targetPrincipal;
                      final diffColor = diff.abs() <= 1
                          ? SemanticColorResolver.positive(context)
                          : SemanticColorResolver.warning(context);
                      return Align(
                        alignment: Alignment.centerRight,
                        child: Wrap(
                          spacing: 12,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Chip(
                              label: Text(
                                appL10n().invLeftPrincipalTotalP0('${formatWithThousands(sumPrincipal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                              ),
                            ),
                            Chip(
                              label: Text(
                                appL10n().invLeftInterestTotalP0('${formatWithThousands(sumInterest, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                              ),
                            ),
                            Chip(
                              label: Text(
                                appL10n().invLeftInstallmentsTotalP0('${formatWithThousands(sumTotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                              ),
                            ),
                            Chip(
                              label: Text(
                                appL10n().invLeftPrincipalDifferenceP0('${formatWithThousands(diff, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                              ),
                              backgroundColor: diffColor.withValues(
                                alpha: 0.12,
                              ),
                              labelStyle: TextStyle(color: diffColor),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _applyCurrencyMetaFromCache() {
    final id = _selectedCurrencyId;
    var dp = 2;
    var rm = true;
    final cache = _businessCurrenciesCache;
    var unitLabel = currencyUnitLabelForBusinessCurrencyIdOrNull(id, cache);
    if (id != null && cache != null) {
      for (final raw in cache) {
        final c = Map<String, dynamic>.from(raw as Map);
        if ((c['id'] as num?)?.toInt() == id) {
          dp = (c['decimal_places'] as num?)?.toInt() ?? 2;
          rm = c['round_monetary_amounts'] != false;
          break;
        }
      }
    }
    _invoiceCurrencyDecimalPlaces = dp;
    _invoiceCurrencyRoundMonetary = rm;
    _invoiceCurrencyUnitLabel = unitLabel ?? appL10n().taxCurrencyRial;
  }

  Future<void> _loadBusinessCurrenciesAndMeta() async {
    try {
      final currencyService = CurrencyService(ApiClient());
      final currencies = await currencyService.listBusinessCurrencies(
        businessId: widget.businessId,
      );
      if (!mounted) return;
      int? defId;
      for (final raw in currencies) {
        final c = Map<String, dynamic>.from(raw as Map);
        if (c['is_default'] == true) {
          defId = (c['id'] as num?)?.toInt();
          break;
        }
      }
      setState(() {
        _businessCurrenciesCache = currencies;
        _defaultBusinessCurrencyId = defId;
        if (_selectedCurrencyId == null && currencies.isNotEmpty) {
          final defaultCurrency = currencies.firstWhere(
            (c) => c['is_default'] == true,
            orElse: () => currencies.first,
          );
          _selectedCurrencyId = defaultCurrency['id'] as int;
        }
        _applyCurrencyMetaFromCache();
      });
      await _reloadFxRates();
    } catch (_) {}
  }

  Future<void> _loadAdjustmentsAccountFilterRules() async {
    try {
      final raw = await BusinessApiService.getBusinessRaw(widget.businessId);
      final rules = extractInvoiceAdjustmentAccountFilterRules(raw);
      if (!mounted) return;
      setState(() {
        _adjustmentsAccountFilterRules = rules;
      });
    } catch (_) {
      // در صورت خطا از نگاشت پیش‌فرض داخلی استفاده می‌کنیم.
    }
  }

  Future<void> _reloadFxRates() async {
    if (!mounted) return;
    if (!_canPickFxRate) {
      setState(() {
        _fxRateRows = [];
        _loadingFxRates = false;
      });
      return;
    }
    final def = _defaultBusinessCurrencyId;
    final cur = _selectedCurrencyId;
    if (def == null || cur == null || cur == def) {
      setState(() {
        _fxRateRows = [];
        _manualFxRateId = null;
        _loadingFxRates = false;
      });
      return;
    }
    setState(() {
      _loadingFxRates = true;
    });
    try {
      final svc = BusinessCurrencyRateService(ApiClient());
      final res = await svc.list(
        businessId: widget.businessId,
        take: 100,
        currencyId: cur,
      );
      final items = (res['items'] as List<dynamic>?) ?? const [];
      if (!mounted) return;
      setState(() {
        _fxRateRows = items
            .map((e) => Map<String, dynamic>.from(e as Map))
            .toList();
        _loadingFxRates = false;
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          _fxRateRows = [];
          _loadingFxRates = false;
        });
      }
    }
  }

  /// تب تراکنش‌ها همان منطق [ _shouldShowTransactionsTab ] ولی برای آرگومان [type].
  bool _transactionsTabVisibleForType(InvoiceType? type) {
    if (_isDraft) return false;
    if (type == InvoiceType.waste ||
        type == InvoiceType.directConsumption ||
        type == InvoiceType.production) {
      return false;
    }
    return true;
  }

  bool _installmentsTabVisibleForType(InvoiceType? type) {
    return _useInstallments &&
        (type == InvoiceType.sales || type == InvoiceType.salesReturn);
  }

  /// اندیس تب اقساط (قبل از تب تنظیمات) در صورت نمایش؛ وگرنه null.
  int? _installmentsTabIndexForType(InvoiceType? type) {
    if (!_installmentsTabVisibleForType(type)) return null;
    return _getTabCountForType(type) - 2;
  }

  // محاسبه تعداد تب‌ها بر اساس نوع فاکتور (هم‌تراز با ترتیب TabBar / TabBarView)
  int _getTabCountForType(InvoiceType? type) {
    if (type == InvoiceType.waste ||
        type == InvoiceType.directConsumption ||
        type == InvoiceType.production) {
      return 3; // اطلاعات فاکتور، کالاها و خدمات، تنظیمات
    }
    var n = 3; // اطلاعات، کالاها، تنظیمات
    if (_transactionsTabVisibleForType(type))
      n += 1; // تراکنش‌ها بین کالاها و اقساط/تنظیمات
    if (_adjustmentsTabVisibleForType(type))
      n += 1; // اضافات/کسورات قبل از اقساط/تنظیمات
    if (_installmentsTabVisibleForType(type)) n += 1; // اقساط قبل از تنظیمات
    return n;
  }

  /// نگاشت اندیس تب هنگام افزودن/حذف تب اقساط در ایندکس [installmentsSlot].
  int _mapTabIndexAfterInstallmentsToggle({
    required int oldIndex,
    required int oldLength,
    required int newLength,
    required bool addedInstallments,
    required int installmentsSlot,
  }) {
    if (oldLength == newLength) {
      return oldIndex.clamp(0, newLength - 1);
    }
    if (addedInstallments && newLength == oldLength + 1) {
      if (oldIndex >= installmentsSlot) return oldIndex + 1;
      return oldIndex;
    }
    if (!addedInstallments && oldLength == newLength + 1) {
      if (oldIndex > installmentsSlot) return oldIndex - 1;
      return oldIndex;
    }
    return oldIndex.clamp(0, newLength - 1);
  }

  int _installmentsSlotForType(InvoiceType? type) {
    return 2 +
        (_transactionsTabVisibleForType(type) ? 1 : 0) +
        (_adjustmentsTabVisibleForType(type) ? 1 : 0);
  }

  // بررسی اینکه آیا تب تراکنش‌ها باید نمایش داده شود
  bool get _shouldShowTransactionsTab {
    // اگر پیش‌فاکتور است، تب تراکنش‌ها نمایش داده نمی‌شود
    if (_isDraft) return false;
    return _selectedInvoiceType != InvoiceType.waste &&
        _selectedInvoiceType != InvoiceType.directConsumption &&
        _selectedInvoiceType != InvoiceType.production;
  }

  void _recalculateTotalsFromLines() {
    final type = _selectedInvoiceType?.value;
    final raw = _globalDiscountValueController.text.replaceAll(',', '').trim();
    num gv = 0;
    if (raw.isNotEmpty) {
      gv = num.tryParse(raw) ?? 0;
    }
    if (!invoiceTypeSupportsGlobalDiscount(type) || gv <= 0) {
      _sumSubtotal = _lineItems.fold<num>(0, (acc, e) => acc + e.subtotal);
      _sumDiscount = _lineItems.fold<num>(
        0,
        (acc, e) => acc + e.discountAmount,
      );
      _sumTax = _lineItems.fold<num>(0, (acc, e) => acc + e.taxAmount);
      _sumTotal = _lineItems.fold<num>(0, (acc, e) => acc + e.total);
      return;
    }
    if (_globalDiscountType == 'percent' && gv > 100) {
      gv = 100;
    }
    final r = computeInvoiceTotalsWithGlobalDiscount(
      lines: _lineItems,
      globalType: _globalDiscountType,
      globalValue: gv,
      policy: _globalDiscountPolicy,
      decimalPlaces: _invoiceCurrencyDecimalPlaces,
      roundMonetaryAmounts: _invoiceCurrencyRoundMonetary,
    );
    _sumSubtotal = r.sumSubtotal;
    _sumDiscount = r.sumLineDiscount + r.globalDiscountAmount;
    _sumTax = r.sumTax;
    _sumTotal = r.sumTotal;
  }

  @override
  void dispose() {
    _invoiceDraftAutoSaveTimer?.cancel();
    if (!_invoiceDraftClearedAfterSave) {
      unawaited(_persistInvoiceDraftIfChanged());
    }
    final reservationId = _codeReservationId;
    if (reservationId != null) {
      DocumentNumberingApiService.cancelReservation(
        businessId: widget.businessId,
        reservationId: reservationId,
      ).catchError((_) {});
    }
    _restoreDesktopRailAfterQuit?.call();
    disposeInvoiceAdjustmentRows(_adjustmentRows);
    _adjustmentRows = [];
    _tabController.dispose();
    _globalDiscountValueController.dispose();
    _loyaltyPointsController.dispose();
    _clubVoucherCodeController.dispose();
    _invoiceTitleController.dispose();
    // Dispose کردن Controller های اقساطی
    _numInstallmentsController.dispose();
    _downPaymentController.dispose();
    _interestRateController.dispose();
    _installmentPeriodDaysController.dispose();
    // Dispose کردن Controller های جدول اقساط دستی
    for (final controller in _installmentPrincipalControllers.values) {
      controller.dispose();
    }
    for (final controller in _installmentInterestControllers.values) {
      controller.dispose();
    }
    for (final controller in _installmentTotalControllers.values) {
      controller.dispose();
    }
    _installmentPrincipalControllers.clear();
    _installmentInterestControllers.clear();
    _installmentTotalControllers.clear();
    super.dispose();
  }

  Future<void> _loadCustomerBalance() async {
    try {
      if (_selectedCustomer == null) return;
      final svc = PersonService(apiClient: ApiClient());
      final p = await svc.getPerson(_selectedCustomer!.id);
      setState(() {
        _customerBalance = p.balance;
        _customerStatus = p.status;
      });
    } catch (_) {
      // ignore failures silently
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();

    if (!widget.authStore.canWriteSection('invoices')) {
      return AccessDeniedPage(message: t.accessDenied);
    }
    if (!_canAccessInvoiceType(_selectedInvoiceType, action: 'add')) {
      return AccessDeniedPage(message: t.accessDenied);
    }

    if (_copyFromLoading && widget.copyFromInvoiceId != null) {
      return Scaffold(
        appBar: AppBar(
          title: Text(t.invoiceCopyOpenNew),
          leading: hesabixBackAppBarLeading(
            context,
            businessId: widget.businessId,
          ),
        ),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const CircularProgressIndicator(),
              const SizedBox(height: 16),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 24),
                child: Text(t.invoiceCopyLoading, textAlign: TextAlign.center),
              ),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(t.addInvoice),
        toolbarHeight: 56,
        leading: hesabixBackAppBarLeading(
          context,
          businessId: widget.businessId,
        ),
        actions: [
          if (_selectedInvoiceType == InvoiceType.purchase)
            IconButton(
              tooltip: t.barcodeLabelPrintFromInvoice,
              onPressed: _isSaving
                  ? null
                  : () => showBarcodePrintFromInvoiceLines(
                      context: context,
                      businessId: widget.businessId,
                      authStore: widget.authStore,
                      lines: _lineItems,
                    ),
              icon: const Icon(Icons.qr_code_2),
            ),
          Tooltip(
            message: t.saveInvoice,
            child: IconButton(
              onPressed: (_isSaving || _isAutoInvoiceNumberBlocked)
                  ? null
                  : _saveInvoice,
              icon: _isSaving
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.save),
              tooltip: t.saveInvoice,
            ),
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          tabs: [
            Tab(icon: const Icon(Icons.info_outline), text: t.invoiceInfoTab),
            Tab(
              icon: const Icon(Icons.inventory_2_outlined),
              text: t.productsServicesTab,
            ),
            if (_shouldShowTransactionsTab)
              Tab(
                icon: const Icon(Icons.receipt_long_outlined),
                text: t.transactionsTab,
              ),
            if (_adjustmentsTabVisibleForType(_selectedInvoiceType))
              Tab(icon: Icon(Icons.tune), text: appL10n().invLeftAdditionsAndDeductions),
            if (_useInstallments &&
                (_selectedInvoiceType == InvoiceType.sales ||
                    _selectedInvoiceType == InvoiceType.salesReturn))
              Tab(icon: Icon(Icons.payments_outlined), text: appL10n().loanFacilityScheduleSection),
            Tab(icon: const Icon(Icons.settings_outlined), text: t.settingsTab),
          ],
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: TabBarView(
              controller: _tabController,
              children: [
                // تب اطلاعات فاکتور
                _buildInvoiceInfoTab(),
                // تب کالاها و خدمات
                _buildProductsTab(),
                // تب تراکنش‌ها (فقط اگر باید نمایش داده شود)
                if (_shouldShowTransactionsTab) _buildTransactionsTab(),
                if (_adjustmentsTabVisibleForType(_selectedInvoiceType))
                  _buildAdjustmentsTab(),
                // تب اقساط (در صورت فعال بودن)
                if (_useInstallments &&
                    (_selectedInvoiceType == InvoiceType.sales ||
                        _selectedInvoiceType == InvoiceType.salesReturn))
                  _buildInstallmentsTab(),
                // تب تنظیمات
                _buildSettingsTab(),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _handleDraftToggle(bool isDraft) {
    setState(() {
      _isDraft = isDraft;
      if (isDraft && _transactions.isNotEmpty) {
        _transactions = [];
      }
      if (isDraft && _useInstallments) {
        _useInstallments = false;
        _hasUserCustomizedSettings = true;
        _numInstallments = null;
        _downPayment = null;
        _interestRate = null;
        _firstInstallmentDueDate = null;
        _installmentRows = [];
      }
      final newTabCount = _getTabCountForType(_selectedInvoiceType);
      final prevIdx = _tabController.index;
      if (newTabCount != _tabController.length) {
        _tabController.dispose();
        _tabController = TabController(
          length: newTabCount,
          vsync: this,
          initialIndex: prevIdx.clamp(0, newTabCount - 1),
        );
        _attachTabListener();
      }
    });
    _saveLocalSettings();
  }

  void _handleSellerSelection(Person? seller) {
    setState(() {
      _selectedSeller = seller;
      if (seller != null) {
        final isSales = _selectedInvoiceType == InvoiceType.sales;
        final isSalesReturn = _selectedInvoiceType == InvoiceType.salesReturn;
        final percent = isSales
            ? seller.commissionSalePercent
            : (isSalesReturn ? seller.commissionSalesReturnPercent : null);
        final amount = isSales
            ? seller.commissionSalesAmount
            : (isSalesReturn ? seller.commissionSalesReturnAmount : null);
        if (percent != null) {
          _commissionType = CommissionType.percentage;
          _commissionPercentage = percent;
          _commissionAmount = null;
        } else if (amount != null) {
          _commissionType = CommissionType.amount;
          _commissionAmount = amount;
          _commissionPercentage = null;
        }
      } else {
        _commissionType = null;
        _commissionPercentage = null;
        _commissionAmount = null;
      }
    });
  }

  Widget _buildInvoiceInfoTab() {
    return SingleChildScrollView(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      child: Center(
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxWidth: ResponsiveHelper.isDesktop(context)
                ? 1600
                : double.infinity,
          ),
          child: InvoiceInfoForm(
            businessId: widget.businessId,
            authStore: widget.authStore,
            calendarController: widget.calendarController,
            selectedInvoiceType: _selectedInvoiceType,
            onInvoiceTypeChanged: _handleInvoiceTypeChange,
            isDraft: _isDraft,
            onDraftChanged: _handleDraftToggle,
            invoiceNumber: _invoiceNumber,
            onInvoiceNumberChanged: (number) {
              setState(() => _invoiceNumber = number);
            },
            autoGenerateInvoiceNumber: _autoGenerateInvoiceNumber,
            onAutoGenerateInvoiceNumberChanged: (auto) {
              setState(() => _autoGenerateInvoiceNumber = auto);
              if (auto) {
                unawaited(_syncReservedInvoiceCode());
              } else {
                unawaited(_cancelActiveReservation());
                setState(() {
                  _invoiceNumber = null;
                  _reserveCodeError = null;
                });
              }
            },
            invoiceNumberLoading: _loadingReservedCode,
            invoiceNumberReserveError: _reserveCodeError,
            onRetryReserveInvoiceNumber: _syncReservedInvoiceCode,
            invoiceDate: _invoiceDate,
            onInvoiceDateChanged: (date) {
              setState(() => _invoiceDate = date);
              unawaited(_syncReservedInvoiceCode());
            },
            dueDate: _dueDate,
            onDueDateChanged: (date) {
              setState(() => _dueDate = date);
            },
            selectedCustomer: _selectedCustomer,
            onCustomerChanged: (customer) {
              setState(() {
                _selectedCustomer = customer;
                _customerBalance = null;
                _customerStatus = null;
                _customerCreditInfo = null;
              });
              _loadCustomerBalance();
              _loadCustomerCreditIfNeeded();
            },
            selectedSupplier: _selectedSupplier,
            onSupplierChanged: (person) {
              setState(() => _selectedSupplier = person);
            },
            selectedCurrencyId: _selectedCurrencyId,
            onCurrencyChanged: (currencyId) {
              setState(() {
                _selectedCurrencyId = currencyId;
                _manualFxRateId = null;
                _applyCurrencyMetaFromCache();
              });
              _reloadFxRates();
            },
            currencyUnitLabel: _invoiceCurrencyUnitLabel,
            showFxRateField: _showInvoiceFxField,
            loadingFxRates: _loadingFxRates,
            manualFxRateId: _manualFxRateId,
            fxRateRows: _fxRateRows,
            onFxRateChanged: (v) => setState(() => _manualFxRateId = v),
            selectedProjectId: _selectedProjectId,
            onProjectChanged: (projectId) {
              setState(() => _selectedProjectId = projectId);
            },
            selectedTagIds: _selectedTagIds,
            onTagsChanged: (v) => setState(() => _selectedTagIds = v),
            selectedSeller: _selectedSeller,
            onSellerChanged: _handleSellerSelection,
            commissionType: _commissionType,
            onCommissionTypeChanged: (type) {
              setState(() {
                _commissionType = type;
                if (type == CommissionType.percentage) {
                  _commissionAmount = null;
                } else if (type == CommissionType.amount) {
                  _commissionPercentage = null;
                }
              });
            },
            commissionPercentage: _commissionPercentage,
            onCommissionPercentageChanged: (percentage) {
              setState(() => _commissionPercentage = percentage);
            },
            commissionAmount: _commissionAmount,
            onCommissionAmountChanged: (amount) {
              setState(() => _commissionAmount = amount);
            },
            invoiceReference: _invoiceReference,
            onInvoiceReferenceChanged: (value) {
              setState(() => _invoiceReference = value);
            },
            invoiceTitleController: _invoiceTitleController,
            onInvoiceTitleChanged: (value) {
              setState(() {
                _invoiceTitle = value.trim().isEmpty ? null : value.trim();
              });
            },
            loyaltyPointsController: _loyaltyPointsController,
            voucherCodeController: _clubVoucherCodeController,
          ),
        ),
      ),
    );
  }

  Future<String?> _validateBomOutputs() async {
    if (_selectedInvoiceType != InvoiceType.production || _bomIds.isEmpty) {
      return null; // اعتبارسنجی BOM فقط برای فاکتور تولید لازم است
    }

    // جمع‌آوری product_id های موجود در ردیف‌های فاکتور با movement='in'
    final outputProductIdsInInvoice = <int>{};
    for (final line in _lineItems) {
      final movement = line.extraInfo?['movement']?.toString();
      if (movement == 'in' && line.productId != null) {
        outputProductIdsInInvoice.add(line.productId!);
      }
    }

    final bomService = BomService();

    // بررسی برای هر فرمول تولید
    for (final bomId in _bomIds) {
      try {
        final bom = await bomService.getById(
          businessId: widget.businessId,
          bomId: bomId,
        );

        if (bom.outputs.isEmpty) {
          // اگر فرمول خروجی ندارد، هشدار می‌دهیم اما خطا نمی‌دهیم
          continue;
        }

        // بررسی اینکه product_id فرمول در خروجی‌ها باشد (هشدار)
        final bomProductInOutputs = bom.outputs.any(
          (output) => output.outputProductId == bom.productId,
        );
        if (!bomProductInOutputs) {
          // این یک هشدار است، نه خطا - در لاگ ثبت می‌شود
          debugPrint(
            '${appL10n().invLeftWarningBomProductP0ProductId('${bom.name}', '${bom.productId}')}${appL10n().invLeftIsNotDefinedInTheBom}',
          );
        }

        // بررسی اینکه همه خروجی‌های فرمول در فاکتور وجود داشته باشند
        final missingOutputs = <String>[];
        for (final output in bom.outputs) {
          if (!outputProductIdsInInvoice.contains(output.outputProductId)) {
            final productName =
                output.outputProductName ??
                output.outputProductCode ??
                appL10n().invLeftProductP0('${output.outputProductId}');
            missingOutputs.add(productName);
          }
        }

        if (missingOutputs.isNotEmpty) {
          final missingNames = missingOutputs.join('، ');
          return '${appL10n().invLeftBomOutputsOfP0VersionP1('${bom.name}', '${bom.version}')}${appL10n().invLeftMissingFromTheInvoiceP0('${missingNames}')}${appL10n().invLeftPleaseIncludeAllBomOutputsOn}';
        }
      } catch (e) {
        // در صورت خطا در دریافت فرمول، ادامه می‌دهیم (اعتبارسنجی در بک‌اند انجام می‌شود)
        debugPrint(appL10n().invLeftErrorLoadingBomP0P1('${bomId}', '${e}'));
      }
    }

    return null; // همه چیز درست است
  }

  Future<void> _saveInvoice() async {
    if (_isSaving) return;
    setState(() => _isSaving = true);
    final t = appL10n();
    try {
      // اعتبارسنجی BOM outputs (async)
      if (_selectedInvoiceType == InvoiceType.production) {
        final bomValidation = await _validateBomOutputs();
        if (bomValidation != null) {
          _showError(bomValidation);
          return;
        }
      }

      final validation = _validateAndBuildPayload(t);
      if (validation is String) {
        _showError(validation);
        return;
      }
      final payload = validation as Map<String, dynamic>;

      // بررسی مبلغ صفر فاکتور
      if (_invoiceGrandTotal == 0) {
        final confirmed = await _showZeroAmountWarning();
        if (!confirmed) {
          return; // کاربر انصراف داد
        }
      }

      try {
        final service = InvoiceService(apiClient: ApiClient());
        final result = await service.createInvoice(
          businessId: widget.businessId,
          payload: payload,
        );
        final invoiceId = (result['id'] as num?)?.toInt();
        final invoiceCode = result['code']?.toString();

        _codeReservationId = null;
        _invoiceDraftClearedAfterSave = true;
        await _clearInvoiceDraft();

        if (!mounted) {
          return;
        }

        SnackBarHelper.show(context, message: t.invoiceCreatedSuccess);

        if (_printAfterSave) {
          if (invoiceId == null) {
            _showError(appL10n().invLeftInvoiceIdIsNotAvailableFor);
          } else {
            await _printInvoiceAfterSave(
              service: service,
              invoiceId: invoiceId,
              invoiceCode: invoiceCode,
            );
          }
        }

        // هدایت به لیست فاکتورها بعد از ثبت موفق (pop اگر از لیست push شده تا جدول به‌روز شود)
        if (mounted) {
          InvoicesListPage.popOrGoToInvoiceList(context, widget.businessId);
        }
      } catch (e) {
        _showError(
          t.saveInvoiceErrorWithMessage(ErrorExtractor.forContext(e, context)),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isSaving = false);
      }
    }
  }

  Future<void> _printInvoiceAfterSave({
    required InvoiceService service,
    required int invoiceId,
    String? invoiceCode,
  }) async {
    try {
      final query = <String, dynamic>{};
      final paperSize = _selectedPaperSize;
      if (paperSize != null && paperSize.isNotEmpty) {
        query['paper_size'] = paperSize;
      }
      final orientation = invoicePrintOrientationForPaper(
        paperSize,
        _selectedPaperOrientation,
      );
      if (orientation.isNotEmpty) {
        query['orientation'] = orientation;
      }
      final templateId = int.tryParse(_selectedPrintTemplate ?? '');
      if (templateId != null) {
        query['template_id'] = templateId;
      }
      query['show_stamp'] = _showStampOnPrint ? 'true' : 'false';
      if (_businessPrintAllowsShareQr) {
        query['show_share_qr'] = _showShareQrOnPrint ? 'true' : 'false';
      }

      final bytes = await service.downloadInvoicePdf(
        businessId: widget.businessId,
        invoiceId: invoiceId,
        query: query.isEmpty ? null : query,
      );
      final result = await _saveInvoicePdf(
        bytes,
        invoiceCode ?? 'invoice_$invoiceId',
      );
      if (!mounted) return;
      BytesExportService.showFeedback(context, result);
    } catch (e) {
      if (!mounted) return;
      _showError(appL10n().qsErrorPrintingInvoiceP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<BytesExportResult> _saveInvoicePdf(
    List<int> bytes,
    String filename,
  ) async {
    final trimmed = filename.trim();
    final safeName = trimmed.isEmpty ? 'invoice.pdf' : trimmed;
    final finalName = safeName.toLowerCase().endsWith('.pdf')
        ? safeName
        : '$safeName.pdf';
    return BytesExportService.export(
      bytes: bytes,
      filename: finalName,
      mimeType: 'application/pdf',
    );
  }

  String _convertInvoiceTypeToApi(InvoiceType type) {
    return 'invoice_${type.value}';
  }

  bool get _isAutoInvoiceNumberBlocked =>
      _autoGenerateInvoiceNumber &&
      (_loadingReservedCode ||
          _codeReservationId == null ||
          _reserveCodeError != null);

  String? _invoiceDateIso() {
    final d = _invoiceDate;
    if (d == null) return null;
    return d.toIso8601String().split('T').first;
  }

  Future<void> _cancelActiveReservation({bool clearState = false}) async {
    final reservationId = _codeReservationId;
    if (reservationId == null) {
      if (clearState && mounted) {
        setState(() {
          _codeReservationId = null;
          _invoiceNumber = null;
        });
      }
      return;
    }
    try {
      await DocumentNumberingApiService.cancelReservation(
        businessId: widget.businessId,
        reservationId: reservationId,
      );
    } catch (_) {
      // لغو رزرو هنگام خروج یا تعویض شماره؛ خطا را نادیده می‌گیریم.
    }
    if (!mounted) return;
    if (clearState) {
      setState(() {
        _codeReservationId = null;
        _invoiceNumber = null;
      });
    } else {
      _codeReservationId = null;
    }
  }

  Future<void> _syncReservedInvoiceCode() async {
    if (!_autoGenerateInvoiceNumber) return;
    final type = _selectedInvoiceType;
    final dateIso = _invoiceDateIso();
    if (type == null || dateIso == null) return;

    final generation = ++_reservationSyncGeneration;
    if (mounted) {
      setState(() {
        _loadingReservedCode = true;
        _reserveCodeError = null;
      });
    }

    await _cancelActiveReservation();

    if (!mounted || generation != _reservationSyncGeneration) return;

    try {
      final result = await DocumentNumberingApiService.reserveDocumentCode(
        businessId: widget.businessId,
        documentType: _convertInvoiceTypeToApi(type),
        documentDate: dateIso,
      );
      if (!mounted || generation != _reservationSyncGeneration) {
        final staleId = result['reservation_id']?.toString();
        if (staleId != null && staleId.isNotEmpty) {
          await DocumentNumberingApiService.cancelReservation(
            businessId: widget.businessId,
            reservationId: staleId,
          ).catchError((_) {});
        }
        return;
      }
      setState(() {
        _codeReservationId = result['reservation_id']?.toString();
        _invoiceNumber = result['code']?.toString();
        _loadingReservedCode = false;
        _reserveCodeError = null;
      });
    } catch (e) {
      if (!mounted || generation != _reservationSyncGeneration) return;
      setState(() {
        _loadingReservedCode = false;
        _reserveCodeError = ErrorExtractor.forContext(e, context);
        _codeReservationId = null;
        _invoiceNumber = null;
      });
    }
  }

  /// نمایش هشدار برای فاکتور با مبلغ صفر
  Future<bool> _showZeroAmountWarning() async {
    final theme = Theme.of(context);
    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        icon: Icon(
          Icons.warning_amber_rounded,
          color: theme.colorScheme.error,
          size: 48,
        ),
        title: Text(appL10n().invLeftWarningInvoiceAmountIsZero),
        content: Text(
          '${appL10n().invLeftTheInvoiceTotalIsZeroThis}${appL10n().invLeftFreeOrSampleItem}${appL10n().invLeft100Discount}${appL10n().invLeftPromotionalItem}${appL10n().invLeftAreYouSureYouWantTo}${appL10n().invLeftNoteAZeroAmountInvoiceAppears}',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(appL10n().cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            style: FilledButton.styleFrom(
              backgroundColor: theme.colorScheme.error,
            ),
            child: Text(appL10n().invLeftYesSave),
          ),
        ],
      ),
    );
    return result ?? false;
  }

  dynamic _validateAndBuildPayload(AppLocalizations t) {
    // اعتبارسنجی‌های پایه
    if (_selectedInvoiceType == null) {
      return appL10n().invLeftInvoiceTypeIsRequired;
    }
    if (_invoiceDate == null) {
      return appL10n().invLeftInvoiceDateIsRequired;
    }
    if (_selectedCurrencyId == null) {
      return appL10n().invLeftInvoiceCurrencyIsRequired;
    }
    String? manualInvoiceCode;
    if (!_autoGenerateInvoiceNumber) {
      final raw = _invoiceNumber?.trim();
      if (raw == null || raw.isEmpty) {
        return appL10n().invLeftInvoiceNumberIsRequired;
      }
      if (!RegExp(r'^[a-zA-Z0-9_-]+$').hasMatch(raw)) {
        return appL10n().invLeftInvoiceNumberMayOnlyContainEnglish;
      }
      manualInvoiceCode = raw;
    } else {
      if (_loadingReservedCode) {
        return appL10n().invLeftInvoiceNumberIsBeingPrepared;
      }
      final reservationId = _codeReservationId?.trim();
      if (reservationId == null || reservationId.isEmpty) {
        return _reserveCodeError ?? appL10n().invLeftInvoiceNumberIsNotReadyYet;
      }
    }
    if (_lineItems.isEmpty) {
      return appL10n().invLeftEnterAtLeastOneProductService;
    }

    // اعتبارسنجی ویژه برای فاکتور تولید
    if (_selectedInvoiceType == InvoiceType.production) {
      // بررسی اینکه حداقل یک فرمول منفجر شده باشد
      if (_bomIds.isEmpty) {
        return appL10n().invLeftForAProductionInvoiceYouMust;
      }

      // بررسی وجود movement در تمام ردیف‌ها
      int hasOutCount = 0;
      int hasInCount = 0;
      for (int i = 0; i < _lineItems.length; i++) {
        final r = _lineItems[i];
        final movement = r.extraInfo?['movement']?.toString();

        if (movement == null || (movement != 'in' && movement != 'out')) {
          return appL10n().invLeftRowP0MustHaveAMovement('${i + 1}');
        }

        if (movement == 'out') {
          hasOutCount++;
        } else if (movement == 'in') {
          hasInCount++;
        }
      }

      // بررسی وجود حداقل یک ردیف با movement: "out" (مواد اولیه)
      if (hasOutCount == 0) {
        return appL10n().invLeftAProductionInvoiceMustHaveAt;
      }

      // بررسی وجود حداقل یک ردیف با movement: "in" (محصول نهایی)
      if (hasInCount == 0) {
        return appL10n().invLeftAProductionInvoiceMustHaveAt2;
      }
    }

    // اعتبارسنجی ردیف‌ها
    for (int i = 0; i < _lineItems.length; i++) {
      final r = _lineItems[i];
      if (r.productId == null) {
        return appL10n().invLeftProductOnRowP0IsNot('${i + 1}');
      }
      if ((r.quantity) <= 0) {
        return appL10n().invLeftQuantityOnRowP0MustBe('${i + 1}');
      }
      if (r.unitPrice < 0) {
        return appL10n().invLeftUnitPriceOnRowP0Cannot('${i + 1}');
      }
      if (r.discountType == 'percent' &&
          (r.discountValue < 0 || r.discountValue > 100)) {
        return appL10n().invLeftDiscountPercentOnRowP0Must('${i + 1}');
      }
      if (r.taxRate < 0 || r.taxRate > 100) {
        return appL10n().invLeftTaxPercentOnRowP0Must('${i + 1}');
      }
      // الزام انبار در حالت ثبت اسناد انبار و کالاهای تحت کنترل موجودی.
      // سطر سرمایه‌ای اموال حواله/کاردکس ندارد؛ فیلد انبار هم مخفی می‌شود.
      if (_postInventory && r.trackInventory && !r.isFixedAssetCapital) {
        final isOut =
            _selectedInvoiceType == InvoiceType.sales ||
            _selectedInvoiceType == InvoiceType.purchaseReturn ||
            _selectedInvoiceType == InvoiceType.directConsumption ||
            _selectedInvoiceType == InvoiceType.waste ||
            (_selectedInvoiceType == InvoiceType.production &&
                (r.extraInfo?['movement']?.toString() == 'out'));
        final isIn =
            _selectedInvoiceType == InvoiceType.purchase ||
            _selectedInvoiceType == InvoiceType.salesReturn ||
            (_selectedInvoiceType == InvoiceType.production &&
                (r.extraInfo?['movement']?.toString() == 'in'));
        if ((isOut || isIn) && r.warehouseId == null) {
          return appL10n().invLeftWarehouseOnRowP0IsRequired('${i + 1}');
        }
      }
    }

    final invTypeVal = _selectedInvoiceType?.value;
    if (invoiceTypeSupportsGlobalDiscount(invTypeVal)) {
      final graw = _globalDiscountValueController.text
          .replaceAll(',', '')
          .trim();
      if (graw.isNotEmpty) {
        final gv = num.tryParse(graw);
        if (gv == null) return t.invoiceGlobalDiscountValueInvalid;
        if (_globalDiscountType == 'percent' && (gv < 0 || gv > 100)) {
          return t.invoiceGlobalDiscountPercentInvalid;
        }
        if (_globalDiscountType == 'amount' && gv < 0) {
          return t.invoiceGlobalDiscountAmountInvalid;
        }
      }
    }

    final isSalesOrReturn =
        _selectedInvoiceType == InvoiceType.sales ||
        _selectedInvoiceType == InvoiceType.salesReturn;
    final isPurchaseOrReturn =
        _selectedInvoiceType == InvoiceType.purchase ||
        _selectedInvoiceType == InvoiceType.purchaseReturn;

    final adjValidationMsg = validateAdjustmentRows(
      _adjustmentRows,
      invoiceTypeSupportsAdjustments: _invoiceTypeSupportsAdjustments,
      invoiceTypeValue: _selectedInvoiceType?.value,
      accountFilterRules: _adjustmentsAccountFilterRules,
    );
    if (adjValidationMsg != null) return adjValidationMsg;

    if (isSalesOrReturn && _selectedCustomer == null) {
      return appL10n().invLeftACounterpartyIsRequired;
    }

    if (isPurchaseOrReturn && _selectedSupplier == null) {
      return appL10n().invLeftASupplierIsRequired;
    }

    if (isSalesOrReturn && _selectedSeller != null && _commissionType != null) {
      if (_commissionType == CommissionType.percentage) {
        final p = _commissionPercentage ?? 0;
        if (p < 0 || p > 100) return appL10n().invLeftFeePercentMustBeBetween0;
      } else if (_commissionType == CommissionType.amount) {
        final a = _commissionAmount ?? 0;
        if (a < 0) return appL10n().invLeftFeeAmountCannotBeNegative;
      }
    }

    // ساخت extra_info با person_id و totals
    final extraInfo = <String, dynamic>{
      'totals': {
        'gross': _sumSubtotal,
        'discount': _sumDiscount,
        'tax': _sumTax,
        'net': _sumTotal,
        'adjustments_net': _adjustmentsNetSum,
        'adjustments_tax': _adjustmentsTaxSum,
      },
    };
    extraInfo['post_inventory'] = _invoiceWarehouseReleaseMode != 'none';
    extraInfo['auto_post_warehouse'] = _invoiceWarehouseReleaseMode == 'posted';
    if (widget.copyFromInvoiceId != null) {
      extraInfo['copy_from_invoice_id'] = widget.copyFromInvoiceId;
      if (_selectedInvoiceType == InvoiceType.salesReturn) {
        extraInfo['returned_from_invoice_id'] = widget.copyFromInvoiceId;
      }
    }
    // انبار کلی در سطح سند (برای استفاده در حواله‌های انبار)
    if (_documentWarehouseId != null) {
      extraInfo['warehouse_id'] = _documentWarehouseId;
    }
    // نادیده گرفتن اعتبار مشتری (فقط در فروش معنادار است؛ اما در payload همیشه ارسال می‌شود)
    extraInfo['ignore_credit_check'] = _ignoreCreditCheck;
    if (invoiceTypeSupportsGlobalDiscount(_selectedInvoiceType?.value)) {
      final graw = _globalDiscountValueController.text
          .replaceAll(',', '')
          .trim();
      if (graw.isNotEmpty) {
        final gv = num.tryParse(graw) ?? 0;
        if (gv > 0) {
          extraInfo['global_discount'] = {
            'type': _globalDiscountType,
            'value': gv.toDouble(),
          };
        }
      }
    }
    // تاریخ سررسید سند (YYYY-MM-DD در extra_info)
    final dueForDoc = _dueDate ?? _invoiceDate;
    if (dueForDoc != null) {
      extraInfo['due_date'] = dueForDoc.toIso8601String().split('T').first;
    }

    // افزودن person_id بر اساس نوع فاکتور
    if (isSalesOrReturn && _selectedCustomer != null) {
      extraInfo['person_id'] = _selectedCustomer!.id;
    } else if (isPurchaseOrReturn && _selectedSupplier != null) {
      extraInfo['person_id'] = _selectedSupplier!.id;
    }

    if (_invoiceTypeSupportsAdjustments) {
      final adjPayload = buildAdjustmentsPayloadList(_adjustmentRows);
      if (adjPayload.isNotEmpty) {
        extraInfo['invoice_adjustments'] = adjPayload;
      } else {
        extraInfo.remove('invoice_adjustments');
      }
    } else {
      extraInfo.remove('invoice_adjustments');
    }

    // افزودن اطلاعات فروشنده و کارمزد (اختیاری)
    if (isSalesOrReturn && _selectedSeller != null) {
      extraInfo['seller_id'] = _selectedSeller!.id;
      if (_commissionType != null) {
        extraInfo['commission'] = {
          'type': _commissionType == CommissionType.percentage
              ? 'percentage'
              : 'amount',
          if (_commissionType == CommissionType.percentage &&
              _commissionPercentage != null)
            'value': _commissionPercentage,
          if (_commissionType == CommissionType.amount &&
              _commissionAmount != null)
            'value': _commissionAmount,
        };
      }
    }
    // افزودن طرح اقساط (در صورت فعال بودن)
    if (isSalesOrReturn && _useInstallments) {
      if ((_numInstallments ?? 0) <= 0) {
        return t.invalidInstallmentsCount;
      }
      // اگر برنامه اقساط دستی است، مجموع اصل اقساط باید با (جمع فاکتور - پیش‌پرداخت) برابر باشد
      if (_installmentRows.isNotEmpty) {
        final totalNet = _invoiceGrandTotal.toDouble();
        final principalTarget = (totalNet - (_downPayment ?? 0)).clamp(
          0,
          double.infinity,
        );
        double sumPrincipal = 0;
        for (final r in _installmentRows) {
          sumPrincipal += (r['principal'] as num?)?.toDouble() ?? 0.0;
        }
        // تلورانس 1 ریال
        if ((sumPrincipal - principalTarget).abs() > 1) {
          return appL10n().invLeftInstallmentPrincipalP0DoesNotMatch('${sumPrincipal.toStringAsFixed(0)}', '${principalTarget.toStringAsFixed(0)}');
        }
      }
      final due0 = (_firstInstallmentDueDate ?? _invoiceDate ?? DateTime.now())
          .toIso8601String()
          .split('T')
          .first;
      final plan = <String, dynamic>{
        'down_payment': _downPayment ?? 0,
        'num_installments': _numInstallments,
        'first_due_date': due0,
        if (_installmentPeriod == 'monthly') 'period': 'monthly',
        if (_installmentPeriod == 'days')
          'period_days': _installmentPeriodDays ?? 30,
        if (_interestRate != null && _installmentRows.isEmpty)
          'interest_rate': _interestRate,
        'method': 'flat',
      };
      // اگر برنامه دستی تعریف شده، اضافه کن
      if (_installmentRows.isNotEmpty) {
        final rows = <Map<String, dynamic>>[];
        double interestTotal = 0;
        for (var i = 0; i < _installmentRows.length; i++) {
          final r = _installmentRows[i];
          final dueDate =
              (r['due_date'] as DateTime? ??
                      _firstInstallmentDueDate ??
                      _invoiceDate ??
                      DateTime.now())
                  .toIso8601String()
                  .split('T')
                  .first;
          final principal = (r['principal'] as num?)?.toDouble() ?? 0.0;
          final interest = (r['interest'] as num?)?.toDouble() ?? 0.0;
          final total =
              (r['total'] as num?)?.toDouble() ?? (principal + interest);
          interestTotal += interest;
          rows.add({
            'seq': (r['seq'] as int?) ?? (i + 1),
            'due_date': dueDate,
            'principal': principal,
            'interest': interest,
            'total': total,
          });
        }
        plan['schedule'] = rows;
        plan['interest_total'] = interestTotal;
      }
      extraInfo['installment_plan'] = plan;
    }

    // افزودن bom_ids برای فاکتور تولید
    if (_selectedInvoiceType == InvoiceType.production && _bomIds.isNotEmpty) {
      extraInfo['bom_ids'] = _bomIds.toList();
    }

    if (_selectedInvoiceType == InvoiceType.production &&
        _productionOrderId != null) {
      extraInfo['production_order_id'] = _productionOrderId;
    }

    // افزودن هزینه عملیات/سربار تولید
    if (_selectedInvoiceType == InvoiceType.production &&
        _productionOperationsTotal != null &&
        _productionOperationsTotal! > 0) {
      extraInfo['production_operations_total'] = _productionOperationsTotal;
    }

    // ساخت payload
    final payload = <String, dynamic>{
      'invoice_type': _convertInvoiceTypeToApi(_selectedInvoiceType!),
      'document_date': _invoiceDate!.toIso8601String().split(
        'T',
      )[0], // فقط تاریخ بدون زمان
      'currency_id': _selectedCurrencyId,
      'is_proforma': _isDraft,
      'extra_info': extraInfo,
      if (manualInvoiceCode != null) 'code': manualInvoiceCode,
      if (_autoGenerateInvoiceNumber && _codeReservationId != null)
        'code_reservation_id': _codeReservationId,
      if (_invoiceTitle != null && _invoiceTitle!.isNotEmpty)
        'description': _invoiceTitle,
      if (_selectedProjectId != null) 'project_id': _selectedProjectId,
      if (_selectedTagIds.isNotEmpty) 'tag_ids': _selectedTagIds,
      if (_showInvoiceFxField && _manualFxRateId != null)
        'fx_rate_id': _manualFxRateId,
      'lines': _lineItems.map((e) => _serializeLineItem(e)).toList(),
      if (_loyaltyPointsController.text.trim().isNotEmpty)
        'loyalty_redemption_points': double.tryParse(_loyaltyPointsController.text.replaceAll(',', '').trim()) ?? 0,
      if (_clubVoucherCodeController.text.trim().isNotEmpty)
        'customer_club_voucher_code': _clubVoucherCodeController.text.trim().toUpperCase(),
    };

    // تراکنش‌ها فقط برای فاکتور قطعی (هم‌راستا با بک‌اند و edit_invoice_page)
    if (!_isDraft && _transactions.isNotEmpty) {
      final baseCur = _defaultBusinessCurrencyId;
      payload['payments'] = _transactions
          .map(
            (t) => t.toPaymentPayload(
              invoiceCurrencyId: _selectedCurrencyId,
              baseCurrencyId: baseCur,
              invoiceFxRate: _previewFxRate,
            ),
          )
          .toList();
    }

    return payload;
  }

  Map<String, dynamic> _serializeLineItem(InvoiceLineItem e) {
    // تعیین movement بر اساس نوع فاکتور یا از extra_info
    String? movement;

    // اول از extra_info استفاده می‌کنیم (اگر از BOM آمده باشد)
    if (e.extraInfo != null && e.extraInfo!['movement'] != null) {
      movement = e.extraInfo!['movement'].toString();
    } else {
      // در غیر این صورت از نوع فاکتور تعیین می‌کنیم
      if (_selectedInvoiceType == InvoiceType.sales ||
          _selectedInvoiceType == InvoiceType.purchaseReturn ||
          _selectedInvoiceType == InvoiceType.directConsumption ||
          _selectedInvoiceType == InvoiceType.waste) {
        movement = 'out';
      } else if (_selectedInvoiceType == InvoiceType.purchase ||
          _selectedInvoiceType == InvoiceType.salesReturn) {
        movement = 'in';
      }
    }
    // برای production، movement باید در extra_info تعیین شده باشد

    // محاسبه مقادیر
    final lineDiscount = e.discountAmount;
    final taxAmount = e.taxAmount;
    final serializedUnitPrice = _selectedInvoiceType == InvoiceType.production
        ? productionDisplayUnitPrice({
            ...?e.extraInfo,
            'unit_price': e.unitPrice,
          })
        : e.unitPrice;
    final lineTotal = serializedUnitPrice == e.unitPrice
        ? e.total
        : productionDisplayLineTotal(
            extraInfo: {
              ...?e.extraInfo,
              'line_discount': lineDiscount,
              'tax_amount': taxAmount,
              'line_total': 0,
            },
            quantity: e.quantity,
            unitPrice: serializedUnitPrice,
          );

    // extra_info مبدأ (کپی فاکتور) ممکن است unit_price قدیمی داشته باشد؛
    // مثل صفحه ویرایش، مقادیر زندهٔ فرم باید آخر نوشته شوند.
    final extraInfo = <String, dynamic>{};
    if (e.extraInfo != null) {
      extraInfo.addAll(_stripLocalExtraInfo(e.extraInfo!));
    }
    extraInfo.addAll({
      'unit_price': serializedUnitPrice,
      'line_discount': lineDiscount,
      'tax_amount': taxAmount,
      'line_total': lineTotal,
      'unit': e.selectedUnit ?? e.mainUnit,
      'unit_price_source': e.unitPriceSource,
      'discount_type': e.discountType,
      'discount_value': e.discountValue,
      'tax_rate': e.taxRate,
    });

    if (movement != null) {
      extraInfo['movement'] = movement;
    }

    if (e.warehouseId != null) {
      extraInfo['warehouse_id'] = e.warehouseId;
    }

    // اضافه کردن selected_instance_ids به extra_info برای کالاهای یونیک
    if (e.selectedInstanceIds != null && e.selectedInstanceIds!.isNotEmpty) {
      extraInfo['selected_instance_ids'] = e.selectedInstanceIds;
    } else if (_selectedInvoiceType == InvoiceType.salesReturn) {
      final returned = extraInfo['returned_from_instance_ids'];
      if (returned is List && returned.isNotEmpty) {
        extraInfo['selected_instance_ids'] = returned;
      }
    }

    final allocations = extraInfo['allocations'];
    final lotAllocations = extraInfo['lot_allocations'];
    return <String, dynamic>{
      'product_id': e.productId,
      'quantity': e.quantity,
      if ((e.description ?? '').isNotEmpty) 'description': e.description,
      if (allocations is List && allocations.isNotEmpty) 'allocations': allocations,
      if (lotAllocations is List && lotAllocations.isNotEmpty) 'lot_allocations': lotAllocations,
      'extra_info': extraInfo,
    };
  }

  Map<String, dynamic> _stripLocalExtraInfo(Map<String, dynamic> source) {
    final sanitized = <String, dynamic>{};
    source.forEach((key, value) {
      if (key.toString().startsWith('_local_')) {
        return;
      }
      sanitized[key] = value;
    });
    return sanitized;
  }

  InvoiceLineItem _hydrateSalesReturnSourceLots(InvoiceLineItem item) {
    if (item.selectedInstanceIds != null && item.selectedInstanceIds!.isNotEmpty) {
      return item;
    }
    final returned = item.extraInfo?['returned_from_instance_ids'];
    if (returned is! List || returned.isEmpty) return item;
    final ids = returned
        .map((e) => e is int ? e : int.tryParse(e.toString()))
        .whereType<int>()
        .toList();
    if (ids.isEmpty) return item;
    return item.copyWith(selectedInstanceIds: ids);
  }

  void _showError(String message) {
    SnackBarHelper.showError(context, message: message);
  }

  /// مدیریت تغییر نوع فاکتور و پاک کردن ردیف‌های BOM
  void _handleInvoiceTypeChange(InvoiceType? newType) {
    // اگر نوع جدید null باشد، کاری نکن
    if (newType == null) return;
    if (!_canAccessInvoiceType(newType, action: 'add')) {
      _showError(appL10n().invLeftYouDoNotHaveAccessTo);
      return;
    }

    final oldType = _selectedInvoiceType;
    final hasBomLines = _lineItems.any(
      (item) =>
          item.extraInfo?['bom_id'] != null ||
          item.extraInfo?['movement'] == 'out' ||
          item.extraInfo?['movement'] == 'in',
    );
    var insertedDefaultLineAfterProductionClear = false;

    setState(() {
      _selectedInvoiceType = newType;
      if (newType == InvoiceType.salesReturn && oldType == InvoiceType.sales) {
        _lineItems = [
          for (final item in _lineItems) _hydrateSalesReturnSourceLots(item),
        ];
      }
      _hasUserCustomizedSettings = false;
      if (!invoiceTypeSupportsGlobalDiscount(newType.value)) {
        _globalDiscountValueController.clear();
      }

      // اگر نوع فاکتور از تولید به نوع دیگری تغییر می‌کند
      if (oldType == InvoiceType.production &&
          newType != InvoiceType.production) {
        // پاک کردن bom_ids
        _bomIds.clear();

        // پاک کردن هزینه عملیات/سربار تولید
        _productionOperationsTotal = null;
        _productionOrderId = null;
        _linkedProductionOrder = null;
        _productionOrderOptions = const [];

        // پاک کردن ردیف‌هایی که از BOM آمده‌اند یا movement دارند
        _lineItems.removeWhere((item) {
          final extraInfo = item.extraInfo;
          if (extraInfo == null) return false;

          // حذف ردیف‌هایی که bom_id دارند
          if (extraInfo['bom_id'] != null) return true;

          // حذف ردیف‌هایی که movement دارند (مخصوص فاکتور تولید)
          final movement = extraInfo['movement'];
          if (movement == 'out' || movement == 'in') return true;

          return false;
        });

        _recalculateTotalsFromLines();

        // اگر هیچ ردیفی باقی نماند، یک ردیف پیش‌فرض اضافه کن
        if (_lineItems.isEmpty) {
          insertedDefaultLineAfterProductionClear = true;
          _lineItems = [
            InvoiceLineItem(
              quantity: 1,
              unitPrice: 0,
              unitPriceSource: 'manual',
              discountValue: 0,
              taxRate: 0,
            ),
          ];
        }
      } else if (newType != InvoiceType.production) {
        // اگر نوع جدید تولید نیست، bom_ids را پاک کن (برای اطمینان)
        _bomIds.clear();
        _productionOperationsTotal = null;
        _productionOrderId = null;
        _linkedProductionOrder = null;
        _productionOrderOptions = const [];
      }

      // پاک کردن انتخاب‌های قبلی هنگام تغییر نوع فاکتور
      if (newType == InvoiceType.purchase ||
          newType == InvoiceType.purchaseReturn) {
        _selectedCustomer = null;
        _selectedSeller = null;
      } else if (newType == InvoiceType.sales ||
          newType == InvoiceType.salesReturn) {
        _selectedSupplier = null;
      } else {
        _selectedCustomer = null;
        _selectedSupplier = null;
        _selectedSeller = null;
      }

      if (newType != InvoiceType.sales && newType != InvoiceType.purchase) {
        disposeInvoiceAdjustmentRows(_adjustmentRows);
        _adjustmentRows = [];
      }

      // به‌روزرسانی TabController اگر تعداد تب‌ها تغییر کرده
      final newTabCount = _getTabCountForType(newType);
      final prevTabIndex = _tabController.index;
      if (newTabCount != _tabController.length) {
        _tabController.dispose();
        _tabController = TabController(
          length: newTabCount,
          vsync: this,
          initialIndex: prevTabIndex.clamp(0, newTabCount - 1),
        );
        _attachTabListener();
      }
    });

    if (insertedDefaultLineAfterProductionClear) {
      InvoiceLinePreferences.getDefaultDiscountType().then((dt) {
        if (!mounted) return;
        setState(() {
          if (_lineItems.length == 1) {
            _lineItems[0] = _lineItems[0].copyWith(discountType: dt);
          }
        });
      });
    }

    // نمایش هشدار به کاربر در صورت وجود ردیف‌های BOM
    if (hasBomLines && newType != InvoiceType.production) {
      SnackBarHelper.showInfo(
        context,
        message:
            appL10n().invLeftBomRelatedRowsWereRemovedBecause,
      );
    }

    _applyPrintSettingsForCurrentType();
    unawaited(_syncReservedInvoiceCode());
    if (newType == InvoiceType.production) {
      unawaited(_loadProductionOrderOptions());
    }
  }

  Widget _buildProductsTab() {
    final t = appL10n();
    final showGlobalDisc = invoiceTypeSupportsGlobalDiscount(
      _selectedInvoiceType?.value,
    );
    final lineDiscOnly = _lineItems.fold<num>(
      0,
      (acc, e) => acc + e.discountAmount,
    );
    final filledProductLines = _lineItems
        .where((e) => e.productId != null)
        .toList();
    final summaryTotalQuantity = filledProductLines.fold<num>(
      0,
      (a, e) => a + e.quantity,
    );
    final summaryTotalQtyStr = summaryTotalQuantity.remainder(1) == 0
        ? summaryTotalQuantity.truncate().toString()
        : summaryTotalQuantity.toString();
    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1600),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (_selectedInvoiceType?.value == 'sales') ...[
                Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: OutlinedButton.icon(
                    onPressed: _addProductBundleRows,
                    icon: const Icon(Icons.inventory_2_outlined),
                    label: Text(appL10n().invLeftImportBundle),
                  ),
                ),
                const SizedBox(height: 12),
              ],
              // ویجت انفجار فرمول (فقط برای فاکتور تولید)
              if (_selectedInvoiceType == InvoiceType.production) ...[
                Card(
                  margin: const EdgeInsets.only(bottom: 16),
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          appL10n().invLeftLinkToProductionOrderOptional,
                          style: Theme.of(context).textTheme.titleMedium
                              ?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          appL10n().invLeftIfAnInProgressOrderIs,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(
                                color: Theme.of(
                                  context,
                                ).colorScheme.onSurfaceVariant,
                              ),
                        ),
                        const SizedBox(height: 12),
                        if (_loadingProductionOrders)
                          const LinearProgressIndicator()
                        else
                          DropdownButtonFormField<int?>(
                            value: _productionOrderId,
                            decoration: InputDecoration(
                              labelText: appL10n().invLeftProductionOrder,
                              border: OutlineInputBorder(),
                            ),
                            items: [
                              DropdownMenuItem<int?>(
                                value: null,
                                child: Text(appL10n().invLeftNoOrderLegacyPath),
                              ),
                              ..._productionOrderOptions.map(
                                (o) => DropdownMenuItem<int?>(
                                  value: o.id,
                                  child: Text(
                                    '${o.code} — ${o.productName ?? o.productId} ' +
                                    '(${formatWithThousands(o.producedQuantity)}/${formatWithThousands(o.plannedQuantity)})',
                                  ),
                                ),
                              ),
                              if (_productionOrderId != null &&
                                  !_productionOrderOptions.any(
                                    (o) => o.id == _productionOrderId,
                                  ))
                                DropdownMenuItem<int?>(
                                  value: _productionOrderId,
                                  child: Text(
                                    _linkedProductionOrder?.code ??
                                        appL10n().invLeftOrderP0('${_productionOrderId}'),
                                  ),
                                ),
                            ],
                            onChanged: (id) =>
                                unawaited(_selectProductionOrder(id)),
                          ),
                        if (_linkedProductionOrder != null) ...[
                          const SizedBox(height: 8),
                          Text(
                            appL10n().invLeftBomP0MaterialWarehouseP1Product('${_linkedProductionOrder!.bomId}', '${_linkedProductionOrder!.warehouseId}', '${_linkedProductionOrder!.outputWarehouseId}'),
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                BomExplosionWidget(
                  key: ValueKey(
                    'production-bom-${_productionOrderId ?? "legacy"}',
                  ),
                  businessId: widget.businessId,
                  productionOrder: _linkedProductionOrder,
                  productionOperationsTotal: _productionOperationsTotal,
                  onExploded: (newItems, bomId) {
                    setState(() {
                      // سفارش متصل یک مجموعه خط مصرف/خروجی واحد دارد؛ انفجار مجدد باید آن را جایگزین کند.
                      final keptLines = _lineItems
                          .where((item) => item.productId != null)
                          .toList();
                      _lineItems = _productionOrderId == null
                          ? [...keptLines, ...newItems]
                          : newItems;
                      // افزودن bom_id به لیست
                      _bomIds.add(bomId);
                      _recalculateTotalsFromLines();
                    });
                  },
                ),
                // نمایش هشدار در صورت عدم وجود انفجار فرمول
                if (_bomIds.isEmpty && _lineItems.isEmpty)
                  Container(
                    margin: const EdgeInsets.only(bottom: 16),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Theme.of(context).colorScheme.errorContainer,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: Theme.of(context).colorScheme.error,
                        width: 1,
                      ),
                    ),
                    child: Row(
                      children: [
                        Icon(
                          Icons.warning_amber_rounded,
                          color: Theme.of(context).colorScheme.error,
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            appL10n().invLeftForAProductionInvoiceYouMust,
                            style: TextStyle(
                              color: Theme.of(
                                context,
                              ).colorScheme.onErrorContainer,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 16),
              ],
              AnimatedBuilder(
                animation: _tabController,
                builder: (context, _) {
                  return InvoiceLineItemsTable(
                    businessId: widget.businessId,
                    authStore: widget.authStore,
                    selectedCurrencyId: _selectedCurrencyId,
                    defaultCurrencyId: _defaultBusinessCurrencyId,
                    currencyDecimalPlaces: _invoiceCurrencyDecimalPlaces,
                    currencyUnitLabel: _invoiceCurrencyUnitLabel,
                    invoiceType: (_selectedInvoiceType?.value ?? 'sales'),
                    postInventory: _postInventory,
                    initialRows: _lineItems,
                    calendarController: widget.calendarController,
                    lineAddRowShortcutsLayerActive: _tabController.index == 1,
                    onChanged: (rows) {
                      setState(() {
                        // بررسی bom_id های موجود در ردیف‌های جدید
                        final bomIdsInRows = <int>{};
                        for (final row in rows) {
                          final bomId = row.extraInfo?['bom_id'];
                          if (bomId is int) {
                            bomIdsInRows.add(bomId);
                          }
                        }

                        // حذف bom_id هایی که دیگر در ردیف‌ها نیستند
                        _bomIds.removeWhere(
                          (bomId) => !bomIdsInRows.contains(bomId),
                        );

                        _lineItems = rows;
                        _recalculateTotalsFromLines();
                      });
                    },
                  );
                },
              ),
              if (showGlobalDisc) ...[
                const SizedBox(height: 16),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          t.invoiceGlobalDiscountSection,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 12),
                        SegmentedButton<String>(
                          segments: [
                            ButtonSegment<String>(
                              value: 'percent',
                              label: Text(t.invoiceGlobalDiscountTypePercent),
                            ),
                            ButtonSegment<String>(
                              value: 'amount',
                              label: Text(t.invoiceGlobalDiscountTypeAmount),
                            ),
                          ],
                          selected: {_globalDiscountType},
                          onSelectionChanged: (s) {
                            setState(() {
                              _globalDiscountType = s.first;
                              _recalculateTotalsFromLines();
                            });
                          },
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _globalDiscountValueController,
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                          decoration: InputDecoration(
                            labelText: t.invoiceGlobalDiscountValueLabel,
                            border: const OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          t.invoiceGlobalDiscountLineDiscountHint(
                            formatWithThousands(
                              lineDiscOnly,
                              decimalPlaces: _invoiceCurrencyDecimalPlaces,
                            ),
                          ),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        if (_sumDiscount > lineDiscOnly)
                          Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text(
                              t.invoiceGlobalDiscountAmountComputedHint(
                                formatWithThousands(
                                  _sumDiscount - lineDiscOnly,
                                  decimalPlaces: _invoiceCurrencyDecimalPlaces,
                                ),
                              ),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ],
              const SizedBox(height: 12),
              // نوار خلاصه جمع‌ها در والد (برای همگام‌سازی با سایر بخش‌ها)
              Align(
                alignment: Alignment.centerLeft,
                child: Wrap(
                  spacing: 16,
                  runSpacing: 8,
                  children: [
                    Text(
                      t.invoiceSummaryLinesAndQuantity(
                        filledProductLines.length.toString(),
                        summaryTotalQtyStr,
                      ),
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    Text(
                      '${t.invoiceSummarySubtotal}: ${formatWithThousands(_sumSubtotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}',
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    Text(
                      '${t.invoiceSummaryDiscount}: ${formatWithThousands(_sumDiscount, decimalPlaces: _invoiceCurrencyDecimalPlaces)}',
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    Text(
                      '${t.invoiceSummaryTax}: ${formatWithThousands(_sumTax, decimalPlaces: _invoiceCurrencyDecimalPlaces)}',
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    Text(
                      appL10n().invLeftTotalAfterRowsP0('${formatWithThousands(_sumTotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                      style: Theme.of(
                        context,
                      ).textTheme.bodySmall?.copyWith(color: Colors.grey[700]),
                    ),
                    if (_adjustmentsNetSum != 0 || _adjustmentsTaxSum != 0) ...[
                      Text(
                        appL10n().invLeftNetAdditionsDeductionsP0('${formatWithThousands(_adjustmentsNetSum, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      Text(
                        appL10n().invLeftTaxOnAdditionsDeductionsP0('${formatWithThousands(_adjustmentsTaxSum, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'),
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ],
                    Text(
                      '${t.invoiceSummaryTotal}: ${formatWithThousands(_invoiceGrandTotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}',
                      style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    if (widget.authStore.isMultiCurrency &&
                        _showInvoiceFxField &&
                        _previewFxRate != null &&
                        _previewFxRate! > 0)
                      InvoiceFxDualTotalsBanner(
                        isMultiCurrency: true,
                        showDual: true,
                        foreignPayable: _invoiceGrandTotal.toDouble(),
                        basePayable:
                            _invoiceGrandTotal.toDouble() * _previewFxRate!,
                        rate: _previewFxRate!,
                        foreignCurrencyLabel: _invoiceCurrencyUnitLabel,
                        baseCurrencyLabel: _baseCurrencyUnitLabel,
                        foreignDecimalPlaces: _invoiceCurrencyDecimalPlaces,
                        baseDecimalPlaces: _baseCurrencyDecimalPlaces,
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _addProductBundleRows() async {
    final rows = await showProductBundlePickerDialog(
      context: context,
      businessId: widget.businessId,
    );
    if (!mounted || rows == null || rows.isEmpty) return;
    setState(() {
      _lineItems = [
        ..._lineItems.where((item) => item.productId != null),
        ...rows,
      ];
      _recalculateTotalsFromLines();
    });
  }

  Widget _buildAdjustmentsTab() {
    return InvoiceAdjustmentsTabContent(
      businessId: widget.businessId,
      rows: _adjustmentRows,
      decimalPlaces: _invoiceCurrencyDecimalPlaces,
      invoiceTypeValue: _selectedInvoiceType?.value,
      accountFilterRules: _adjustmentsAccountFilterRules,
      onChanged: () {
        if (mounted) setState(() {});
      },
    );
  }

  Widget _buildTransactionsTab() {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1200),
          child: InvoiceTransactionsWidget(
            transactions: _transactions,
            businessId: widget.businessId,
            calendarController: widget.calendarController,
            invoiceType: _selectedInvoiceType ?? InvoiceType.sales,
            selectedCurrencyId: _selectedCurrencyId,
            authStore: widget.authStore,
            invoiceTotal: _invoiceGrandTotal,
            invoiceFxRate: _previewFxRate,
            onChanged: (transactions) {
              setState(() {
                _transactions = transactions;
              });
            },
          ),
        ),
      ),
    );
  }

  Widget _buildSettingsTab() {
    final theme = Theme.of(context);
    final t = appL10n();

    // بررسی اینکه آیا فاکتور فروش یا برگشت از فروش است و پیش‌نویس نیست
    final isSalesOrReturn =
        _selectedInvoiceType == InvoiceType.sales ||
        _selectedInvoiceType == InvoiceType.salesReturn;
    final showTaxFolderOption = isSalesOrReturn && !_isDraft;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 800),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // عنوان بخش
              Text(
                appL10n().invLeftInvoiceSettings,
                style: theme.textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 24),

              // فروش اقساطی
              if (isSalesOrReturn) ...[
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SwitchListTile(
                          title: Text(
                            appL10n().installmentsTitle,
                          ),
                          subtitle: Text(
                            appL10n().installmentsSubtitle,
                          ),
                          value: _useInstallments,
                          // غیرفعال در حالت پیش‌فاکتور (onChanged: null باعث غیرفعال شدن می‌شود)
                          onChanged: _isDraft
                              ? null
                              : (value) {
                                  final oldLen = _tabController.length;
                                  final oldIdx = _tabController.index;
                                  final slot = _installmentsSlotForType(
                                    _selectedInvoiceType,
                                  );
                                  setState(() {
                                    _useInstallments = value;
                                    _firstInstallmentDueDate ??=
                                        _invoiceDate ?? DateTime.now();
                                    _hasUserCustomizedSettings = true;
                                    final newTabCount = _getTabCountForType(
                                      _selectedInvoiceType,
                                    );
                                    if (newTabCount != oldLen) {
                                      final newIdx =
                                          _mapTabIndexAfterInstallmentsToggle(
                                            oldIndex: oldIdx,
                                            oldLength: oldLen,
                                            newLength: newTabCount,
                                            addedInstallments: value,
                                            installmentsSlot: slot,
                                          );
                                      _tabController.dispose();
                                      _tabController = TabController(
                                        length: newTabCount,
                                        vsync: this,
                                        initialIndex: newIdx.clamp(
                                          0,
                                          newTabCount - 1,
                                        ),
                                      );
                                      _attachTabListener();
                                    }
                                    if (value == true) {
                                      _loadInstallmentPlans();
                                      final installmentsTabIndex =
                                          _installmentsTabIndexForType(
                                            _selectedInvoiceType,
                                          );
                                      if (installmentsTabIndex != null) {
                                        WidgetsBinding.instance
                                            .addPostFrameCallback((_) {
                                              if (!mounted) return;
                                              if (installmentsTabIndex >= 0 &&
                                                  installmentsTabIndex <
                                                      _tabController.length) {
                                                _tabController.animateTo(
                                                  installmentsTabIndex,
                                                );
                                              }
                                            });
                                      }
                                    }
                                  });
                                  _saveLocalSettings();
                                },
                        ),
                        // سایر تنظیمات اقساط به تب «اقساط» منتقل شد
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 24),
              ],

              // تنظیمات انبار
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        t.invoiceWarehouseReleaseSectionTitle,
                        style: theme.textTheme.titleMedium,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        t.invoiceWarehouseReleaseSectionSubtitle,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: Colors.grey[600],
                        ),
                      ),
                      const SizedBox(height: 12),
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
                            _warehouseReleaseModeFromLocal = true;
                            _hasUserCustomizedSettings = true;
                          });
                          _saveLocalSettings();
                        },
                      ),
                      // فیلد انتخاب انبار کلی در سطح سند (برای استفاده در حواله‌های انبار)
                      if (_postInventory) ...[
                        const SizedBox(height: 8),
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          child: WarehouseComboboxWidget(
                            businessId: widget.businessId,
                            selectedWarehouseId: _documentWarehouseId,
                            onChanged: (id) {
                              setState(() {
                                _documentWarehouseId = id;
                              });
                            },
                            label: appL10n().invLeftDocumentLevelWarehouse,
                            hintText: appL10n().invLeftSelectWarehouseOptional,
                            isRequired: false,
                            selectDefaultWhenUnset: true,
                          ),
                        ),
                        Padding(
                          padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
                          child: Text(
                            appL10n().invLeftThisWarehouseIsUsedAtWarehouse,
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(color: Colors.grey[600]),
                          ),
                        ),
                      ],
                      const Divider(),
                      // نادیده گرفتن اعتبار مشتری (فقط برای فاکتور فروش)
                      if (_selectedInvoiceType == InvoiceType.sales)
                        SwitchListTile(
                          title: Text(appL10n().invLeftIgnoreCustomerCredit),
                          subtitle: Text(
                            appL10n().invLeftWhenEnabledTheCreditLimitIs,
                          ),
                          value: _ignoreCreditCheck,
                          onChanged: (value) {
                            setState(() {
                              _ignoreCreditCheck = value;
                              _hasUserCustomizedSettings = true;
                            });
                            _saveLocalSettings();
                          },
                        ),
                    ],
                  ),
                ),
              ),

              // هزینه عملیات/سربار تولید (فقط برای فاکتور تولید)
              if (_selectedInvoiceType == InvoiceType.production) ...[
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          appL10n().invLeftProductionOverheadOperatingCost,
                          style: theme.textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(height: 8),
                        TextFormField(
                          initialValue: _productionOperationsTotal?.toString(),
                          decoration: InputDecoration(
                            labelText: appL10n().invLeftOperatingCostAmountIrr,
                            hintText: appL10n().invLeftExample50000,
                            prefixIcon: const Icon(Icons.attach_money),
                            border: const OutlineInputBorder(),
                            helperText:
                                appL10n().invLeftOperatingAndOverheadCostAddedTo,
                          ),
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                          onChanged: (value) {
                            setState(() {
                              _productionOperationsTotal = double.tryParse(
                                value,
                              );
                            });
                          },
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 24),
              ],

              const SizedBox(height: 24),

              // چاپ فاکتور بعد از صدور
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SwitchListTile(
                        title: Text(appL10n().invLeftPrintInvoiceAfterIssue),
                        subtitle: Text(
                          appL10n().invLeftPrintTheInvoiceImmediatelyAfterSave,
                        ),
                        value: _printAfterSave,
                        onChanged: (value) {
                          setState(() {
                            _printAfterSave = value;
                            _hasUserCustomizedSettings = true;
                          });
                          _saveLocalSettings();
                        },
                      ),

                      // تنظیمات چاپ (فقط اگر چاپ فعال باشد)
                      if (_printAfterSave) ...[
                        const Divider(),
                        const SizedBox(height: 16),

                        // انتخاب سایز کاغذ
                        DropdownButtonFormField<String>(
                          value:
                              (_selectedPaperSize != null &&
                                  kInvoicePrintPaperOptions.any(
                                    (o) => o.value == _selectedPaperSize,
                                  ))
                              ? _selectedPaperSize
                              : 'A4',
                          decoration: InputDecoration(
                            labelText: appL10n().labelPdfPaperSize,
                            border: OutlineInputBorder(),
                          ),
                          items: [
                            ...kInvoicePrintPaperOptions.map(
                              (o) => DropdownMenuItem(
                                value: o.value,
                                child: Text(o.localizedLabel(appL10n())),
                              ),
                            ),
                          ],
                          onChanged: (value) {
                            setState(() {
                              _selectedPaperSize = value;
                              _hasUserCustomizedSettings = true;
                              _syncPrintTemplateWithPaperSize();
                            });
                            _saveLocalSettings();
                          },
                        ),
                        const SizedBox(height: 16),

                        DropdownButtonFormField<String>(
                          value: invoicePrintOrientationForPaper(
                            _selectedPaperSize,
                            _selectedPaperOrientation,
                          ),
                          decoration: InputDecoration(
                            labelText: appL10n().invLeftPrintOrientation,
                            border: const OutlineInputBorder(),
                            helperText:
                                isInvoiceReceiptPaper(_selectedPaperSize)
                                ? appL10n().invLeftReceiptPrintersAlwaysPrintPortrait
                                : null,
                          ),
                          items: [
                            DropdownMenuItem(
                              value: 'portrait',
                              child: Text(appL10n().invLeftPortrait),
                            ),
                            DropdownMenuItem(
                              value: 'landscape',
                              child: Text(appL10n().labelPdfLandscape),
                            ),
                          ],
                          onChanged: isInvoiceReceiptPaper(_selectedPaperSize)
                              ? null
                              : (value) {
                                  setState(() {
                                    _selectedPaperOrientation = value;
                                    _hasUserCustomizedSettings = true;
                                  });
                                  _saveLocalSettings();
                                },
                        ),
                        const SizedBox(height: 16),

                        // فاکتور رسمی
                        SwitchListTile(
                          title: Text(appL10n().invLeftShowStampAndSignature),
                          subtitle: Text(
                            appL10n().invLeftWhenOffStampAndSignatureAre,
                          ),
                          value: _showStampOnPrint,
                          onChanged: (value) {
                            setState(() {
                              _showStampOnPrint = value;
                              _hasUserCustomizedSettings = true;
                            });
                            _saveLocalSettings();
                          },
                        ),
                        if (_businessPrintAllowsShareQr) ...[
                          const SizedBox(height: 4),
                          SwitchListTile(
                            title: Text(appL10n().invLeftQrForOnlineViewValidation),
                            subtitle: Text(
                              appL10n().invLeftAddAQrCodeAtThe,
                            ),
                            value: _showShareQrOnPrint,
                            onChanged: (value) {
                              setState(() {
                                _showShareQrOnPrint = value;
                                _hasUserCustomizedSettings = true;
                              });
                              _saveLocalSettings();
                            },
                          ),
                        ],
                        const SizedBox(height: 16),

                        // انتخاب قالب چاپ
                        if (_isLoadingPrintTemplates) ...[
                          const Center(child: CircularProgressIndicator()),
                        ] else ...[
                          DropdownButtonFormField<String?>(
                            value: _selectedPrintTemplate,
                            decoration: InputDecoration(
                              labelText: t.printTemplate,
                              border: const OutlineInputBorder(),
                            ),
                            items: [
                              DropdownMenuItem<String?>(
                                value: null,
                                child: Text(t.noCustomTemplate),
                              ),
                              ..._printTemplatesForCurrentPaper.map(
                                (tpl) => DropdownMenuItem<String?>(
                                  value: tpl['id']?.toString(),
                                  child: Text(
                                    tpl['name']?.toString() ??
                                        'Template ${tpl['id']}',
                                  ),
                                ),
                              ),
                            ],
                            onChanged: (value) {
                              setState(() {
                                _selectedPrintTemplate = value;
                                _hasUserCustomizedSettings = true;
                              });
                              _saveLocalSettings();
                            },
                          ),
                        ],
                      ],
                    ],
                  ),
                ),
              ),

              const SizedBox(height: 24),

              // ارسال به کارپوشه مودیان
              if (showTaxFolderOption) ...[
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SwitchListTile(
                          title: Text(appL10n().invLeftSendToTaxInbox),
                          subtitle: Text(
                            appL10n().invLeftSendTheInvoiceToTheTax,
                          ),
                          value: _sendToTaxFolder,
                          onChanged: (value) {
                            setState(() {
                              _sendToTaxFolder = value;
                              _hasUserCustomizedSettings = true;
                            });
                            _saveLocalSettings();
                          },
                        ),
                      ],
                    ),
                  ),
                ),
              ],

              const SizedBox(height: 24),

              // اطلاعات اضافی
              Card(
                color: theme.colorScheme.surfaceContainerHighest,
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            Icons.info_outline,
                            color: theme.colorScheme.primary,
                            size: 20,
                          ),
                          const SizedBox(width: 8),
                          Text(
                            appL10n().serviceLogsLegendInfo,
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w600,
                              color: theme.colorScheme.primary,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Text(
                        '${appL10n().invLeftPrintSettingsApplyOnlyToFinal}${appL10n().invLeftTaxInboxSendIsOnlyAvailable}${appL10n().invLeftDraftInvoicesAreNotSentTo}',
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
