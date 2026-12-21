import 'dart:async';
import 'dart:convert';

import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../widgets/permission/access_denied_page.dart';
import '../../widgets/invoice/invoice_info_form.dart';
import '../../widgets/invoice/commission_type_selector.dart';
import '../../widgets/invoice/line_items_table.dart';
import '../../widgets/invoice/invoice_transactions_widget.dart';
import '../../widgets/invoice/invoice_fx_dual_totals_banner.dart';
import '../../widgets/invoice/product_bundle_picker_dialog.dart';
import '../../utils/number_formatters.dart';
import '../../models/invoice_type_model.dart';
import '../../models/customer_model.dart';
import '../../models/person_model.dart';
import '../../models/invoice_line_item.dart';
import '../../models/invoice_transaction.dart';
import '../../services/invoice_service.dart';
import '../../services/receipt_payment_service.dart';
import '../../core/api_client.dart';
import '../../services/person_service.dart';
import '../../utils/responsive_helper.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'invoices_list_page.dart';
import '../../utils/invoice_global_discount_calculator.dart';
import '../../services/business_api_service.dart';
import '../../services/currency_service.dart';
import '../../services/business_currency_rate_service.dart';
import '../../utils/currency_display_utils.dart';
import '../../utils/invoice_payment_tx_from_receipt.dart';
import '../../utils/number_normalizer.dart';
import '../../widgets/invoice/invoice_installments_editor.dart';
import '../../widgets/invoice/keep_alive_tab_child.dart';
import '../../widgets/invoice/invoice_adjustments_form.dart';
import '../../utils/invoice_form_auto_save.dart';
import '../../models/account_model.dart';
import '../../services/account_service.dart';
import 'business_shell_side_nav_scope.dart';
import '../../widgets/business_subpage_back_leading.dart';
import '../../widgets/task/entity_linked_tasks_card.dart';
import '../../widgets/barcode_label/label_print_from_invoice.dart';


class EditInvoicePage extends StatefulWidget {
  final int businessId;
  final int invoiceId;
  final AuthStore authStore;
  final CalendarController calendarController;

  const EditInvoicePage({
    super.key,
    required this.businessId,
    required this.invoiceId,
    required this.authStore,
    required this.calendarController,
  });

  @override
  State<EditInvoicePage> createState() => _EditInvoicePageState();
}

class _EditInvoicePageState extends State<EditInvoicePage> with SingleTickerProviderStateMixin {
  late TabController _tabController;

  bool _loading = true;
  bool _isSaving = false;
  String? _loadError;
  Timer? _invoiceDraftAutoSaveTimer;
  String? _lastInvoiceDraftSnapshot;
  bool _invoiceDraftClearedAfterSave = false;
  bool _invoiceDraftRestorePromptDone = false;

  // Header state
  InvoiceType? _selectedInvoiceType;
  String? _invoiceNumber;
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
  final TextEditingController _invoiceTitleController = TextEditingController();
  final TextEditingController _loyaltyPointsController = TextEditingController();
  final TextEditingController _clubVoucherCodeController = TextEditingController();
  bool _isProforma = false; // وضعیت پیش‌فاکتور (قابل تغییر)
  bool _persistedIsProforma = false;
  List<Map<String, dynamic>> _crmDeals = [];
  /// none | draft | posted
  String _invoiceWarehouseReleaseMode = 'draft';

  // قیود مالیاتی / مودیان (از API)
  bool _taxTypeChangeAllowed = true;
  String? _taxTypeChangeBlockReason;
  bool _taxHeaderLocked = false;
  bool _isInTaxWorkspace = false;
  String? _taxStatus;
  String? _taxTrackingCode;

  List<InvoiceType>? get _taxAllowedInvoiceTypes {
    if (_isInTaxWorkspace && _taxTypeChangeAllowed && !_taxHeaderLocked) {
      return const [InvoiceType.sales, InvoiceType.salesReturn];
    }
    return null;
  }

  // طرف حساب (فروش/برگشت فروش: مشتری؛ خرید/برگشت خرید: تامین‌کننده)
  Customer? _selectedCustomer;
  Person? _selectedSupplier;
  Person? _selectedSeller;
  CommissionType? _commissionType;
  double? _commissionPercentage;
  double? _commissionAmount;
  /// وقتی بازاریاب از سند خوانده شد (یا کاربر آن را عوض کرد). اگر بارگذاری شخص شکست بخورد false می‌ماند تا ذخیره، seller_id قبلی را پاک نکند.
  bool _sellerCommissionHydrated = false;

  // Lines
  List<InvoiceLineItem> _lineItems = <InvoiceLineItem>[];
  num _sumSubtotal = 0;
  num _sumDiscount = 0;
  num _sumTax = 0;
  num _sumTotal = 0;
  InvoiceGlobalDiscountPolicy _globalDiscountPolicy = const InvoiceGlobalDiscountPolicy();
  String _globalDiscountType = 'percent';
  late final TextEditingController _globalDiscountValueController;

  // تراکنش‌های پرداخت
  List<InvoiceTransaction> _transactions = [];

  List<InvoiceAdjustmentFormRow> _adjustmentRows = <InvoiceAdjustmentFormRow>[];

  // For preserving and merging extra_info
  Map<String, dynamic> _originalExtraInfo = <String, dynamic>{};

  /// در زمان بارگذاری سند، آیا طرح اقساط داشت (برای پر کردن اولیهٔ ویرایشگر)
  bool _documentHadInstallmentPlanAtLoad = false;
  Map<String, dynamic>? _initialInstallmentPlanCopy;

  /// فروش اقساطی فعال (مثل صفحهٔ افزودن؛ حتی اگر بار اول بدون طرح بوده باشد)
  bool _useInstallments = false;
  final GlobalKey<InvoiceInstallmentsEditorState> _installmentsEditorKey =
      GlobalKey<InvoiceInstallmentsEditorState>();
  VoidCallback? _restoreDesktopRailAfterQuit;

  bool get _canPickFxRate =>
      widget.authStore.hasBusinessPermission('currency_revaluation', 'view');

  bool get _showInvoiceFxField {
    if (!_canPickFxRate) return false;
    final b = _defaultBusinessCurrencyId;
    final c = _selectedCurrencyId;
    if (b == null || c == null) return false;
    return c != b;
  }

  double? get _previewFxRate {
    if (!_showInvoiceFxField || !widget.authStore.isMultiCurrency) return null;
    if (_manualFxRateId != null) {
      for (final row in _fxRateRows) {
        if ((row['id'] as num?)?.toInt() == _manualFxRateId) {
          return parseJsonDoubleOrNull(row['rate']);
        }
      }
    }
    // نرخ ذخیره‌شده روی سند
    final fx = _originalExtraInfo['fx'];
    if (fx is Map && fx['skipped'] != true && fx['rate'] != null) {
      return parseJsonDoubleOrNull(fx['rate']);
    }
    if (_fxRateRows.isEmpty) return null;
    return parseJsonDoubleOrNull(_fxRateRows.first['rate']);
  }

  String get _baseCurrencyUnitLabel {
    final defId = _defaultBusinessCurrencyId;
    return currencyUnitLabelForBusinessCurrencyIdOrNull(defId, _businessCurrenciesCache) ??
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

  bool get _invoiceTypeSupportsAdjustments =>
      _selectedInvoiceType == InvoiceType.sales ||
      _selectedInvoiceType == InvoiceType.purchase;

  bool _adjustmentsTabVisibleForType(InvoiceType? type) =>
      type == InvoiceType.sales || type == InvoiceType.purchase;

  num get _adjustmentsNetSum => sumSignedAdjustmentsNet(_adjustmentRows);

  num get _adjustmentsTaxSum => sumSignedAdjustmentsTax(_adjustmentRows);

  num get _invoiceGrandTotal =>
      invoiceAdjustmentsRound2(_sumTotal + _adjustmentsNetSum + _adjustmentsTaxSum);

  Future<void> _hydrateAdjustmentRowsFromExtra(Map<String, dynamic> ei) async {
    disposeInvoiceAdjustmentRows(_adjustmentRows);
    _adjustmentRows = [];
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
          final j = await svc.getAccount(businessId: widget.businessId, accountId: aid);
          acc = Account.fromJson(j);
        } catch (_) {}
      }
      newRows.add(InvoiceAdjustmentFormRow.fromSavedMap(m, account: acc));
    }
    if (!mounted) return;
    setState(() => _adjustmentRows = newRows);
  }

  @override
  void initState() {
    super.initState();
    _globalDiscountValueController = TextEditingController();
    _globalDiscountValueController.addListener(() {
      if (mounted) setState(_recalculateTotals);
    });
    _tabController = TabController(length: _getTabCount(), vsync: this);
    _loadInvoice();
    _startInvoiceDraftAutoSave();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final shellScope = BusinessShellSideNavScope.readMaybeOf(context);
      if (shellScope?.canControlDesktopRail ?? false) {
        shellScope!.setRailVisible(false);
        final scope = shellScope;
        _restoreDesktopRailAfterQuit = () => scope.setRailVisible(true);
      }
    });
  }

  bool _extraInfoHasInstallmentPlan(Map<String, dynamic> extra) {
    final p = extra['installment_plan'];
    if (p is! Map) return false;
    final sch = p['schedule'];
    if (sch is List && sch.isNotEmpty) return true;
    final n = p['num_installments'];
    if (n is int && n > 0) return true;
    if (n is num && n.toInt() > 0) return true;
    return false;
  }

  /// تب اقساط: فروش/برگشت از فروش قطعی وقتی کاربر فروش اقساطی را فعال کرده باشد
  bool get _shouldShowInstallmentsTab {
    if (_isProforma) return false;
    if (_selectedInvoiceType != InvoiceType.sales && _selectedInvoiceType != InvoiceType.salesReturn) {
      return false;
    }
    return _useInstallments;
  }

  Map<String, dynamic>? get _installmentPlanForEditor =>
      _documentHadInstallmentPlanAtLoad ? _initialInstallmentPlanCopy : null;

  int _installmentsSlotIndex() =>
      2 +
      (_shouldShowTransactionsTab ? 1 : 0) +
      (_adjustmentsTabVisibleForType(_selectedInvoiceType) ? 1 : 0);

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

  void _syncTabControllerLength() {
    final newTabCount = _getTabCount();
    if (newTabCount == _tabController.length) return;
    final prevIdx = _tabController.index;
    _tabController.dispose();
    _tabController = TabController(
      length: newTabCount,
      vsync: this,
      initialIndex: prevIdx.clamp(0, newTabCount - 1),
    );
  }

  void _onUseInstallmentsChanged(bool value) {
    final oldIdx = _tabController.index;
    final oldLen = _tabController.length;
    final slot = _installmentsSlotIndex();
    setState(() {
      _useInstallments = value;
      final newLen = _getTabCount();
      if (newLen != oldLen) {
        final newIdx = _mapTabIndexAfterInstallmentsToggle(
          oldIndex: oldIdx,
          oldLength: oldLen,
          newLength: newLen,
          addedInstallments: value,
          installmentsSlot: slot,
        );
        _tabController.dispose();
        _tabController = TabController(
          length: newLen,
          vsync: this,
          initialIndex: newIdx.clamp(0, newLen - 1),
        );
      }
    });
    if (value) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        final instIdx = _installmentsSlotIndex();
        if (instIdx >= 0 && instIdx < _tabController.length) {
          _tabController.animateTo(instIdx);
        }
      });
    }
  }

  void _handleInvoiceTypeChanged(InvoiceType? type) {
    if (type != null &&
        !widget.authStore.canAccessInvoiceType('invoice_${type.value}', action: 'edit')) {
      SnackBarHelper.showError(
        context,
        message: appL10n().invLeftYouDoNotHaveAccessTo,
      );
      return;
    }
    setState(() {
      _selectedInvoiceType = type;
      if (type != null && !invoiceTypeSupportsGlobalDiscount(type.value)) {
        _globalDiscountValueController.clear();
      }
      if (type != InvoiceType.sales && type != InvoiceType.purchase) {
        disposeInvoiceAdjustmentRows(_adjustmentRows);
        _adjustmentRows = [];
      }
      if (_isProforma ||
          (type != InvoiceType.sales && type != InvoiceType.salesReturn)) {
        _useInstallments = false;
      }
      if (type != InvoiceType.sales && type != InvoiceType.salesReturn) {
        _selectedSeller = null;
        _commissionType = null;
        _commissionPercentage = null;
        _commissionAmount = null;
        _sellerCommissionHydrated = true;
      }
      _syncTabControllerLength();
      _recalculateTotals();
    });
  }

  void _handleDraftChanged(bool isDraft) {
    setState(() {
      _isProforma = isDraft;
      if (isDraft && _transactions.isNotEmpty) {
        _transactions = [];
      }
      if (isDraft) {
        _useInstallments = false;
      }
      _syncTabControllerLength();
    });
  }

  // محاسبه تعداد تب‌ها بر اساس نوع فاکتور
  int _getTabCount() {
    if (_selectedInvoiceType == InvoiceType.waste ||
        _selectedInvoiceType == InvoiceType.directConsumption ||
        _selectedInvoiceType == InvoiceType.production) {
      return 3; // اطلاعات، کالاها، تنظیمات
    }
    var n = 3; // اطلاعات، کالاها، تنظیمات
    if (_shouldShowTransactionsTab) n += 1;
    if (_adjustmentsTabVisibleForType(_selectedInvoiceType)) n += 1;
    if (_shouldShowInstallmentsTab) n += 1;
    return n;
  }

  bool get _isSalesOrReturnInvoice =>
      _selectedInvoiceType == InvoiceType.sales ||
      _selectedInvoiceType == InvoiceType.salesReturn;

  Future<void> _hydrateSellerCommission() async {
    _selectedSeller = null;
    _commissionType = null;
    _commissionPercentage = null;
    _commissionAmount = null;
    _sellerCommissionHydrated = false;

    if (!_isSalesOrReturnInvoice) {
      _sellerCommissionHydrated = true;
      return;
    }

    final sellerRaw = _originalExtraInfo['seller_id'];
    final sellerId = sellerRaw == null
        ? null
        : (sellerRaw is num
            ? sellerRaw.toInt()
            : int.tryParse(sellerRaw.toString()));
    if (sellerId != null) {
      try {
        _selectedSeller = await PersonService(apiClient: ApiClient()).getPerson(sellerId);
      } catch (_) {
        return;
      }
    }

    final commission = _originalExtraInfo['commission'];
    if (commission is Map) {
      final ts = commission['type']?.toString().toLowerCase();
      final rawVal = commission['value'];
      final val = rawVal is num
          ? rawVal.toDouble()
          : double.tryParse(rawVal?.toString() ?? '');
      if (ts == 'percentage' || ts == 'percent') {
        _commissionType = CommissionType.percentage;
        _commissionPercentage = val;
      } else if (ts == 'amount') {
        _commissionType = CommissionType.amount;
        _commissionAmount = val;
      }
    }
    if (_selectedSeller != null && _commissionType == null) {
      final seller = _selectedSeller!;
      final percent = _selectedInvoiceType == InvoiceType.salesReturn
          ? seller.commissionSalesReturnPercent
          : seller.commissionSalePercent;
      final amount = _selectedInvoiceType == InvoiceType.salesReturn
          ? seller.commissionSalesReturnAmount
          : seller.commissionSalesAmount;
      if (percent != null) {
        _commissionType = CommissionType.percentage;
        _commissionPercentage = percent;
      } else if (amount != null) {
        _commissionType = CommissionType.amount;
        _commissionAmount = amount;
      }
    }
    _sellerCommissionHydrated = true;
  }

  void _handleSellerSelection(Person? seller) {
    setState(() {
      _sellerCommissionHydrated = true;
      _selectedSeller = seller;
      if (seller != null) {
        final percent = _selectedInvoiceType == InvoiceType.salesReturn
            ? seller.commissionSalesReturnPercent
            : seller.commissionSalePercent;
        final amount = _selectedInvoiceType == InvoiceType.salesReturn
            ? seller.commissionSalesReturnAmount
            : seller.commissionSalesAmount;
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

  void _writeSellerCommission(Map<String, dynamic> extra) {
    // به‌روزرسانی فاکتور extra_info را merge می‌کند؛ حذف کلید مقدار قبلی را نگه می‌دارد.
    // برای پاک کردن باید null ارسال شود.
    if (!_isSalesOrReturnInvoice) {
      extra['seller_id'] = null;
      extra['commission'] = null;
      return;
    }
    if (_selectedSeller == null) {
      if (_sellerCommissionHydrated) {
        extra['seller_id'] = null;
        extra['commission'] = null;
      }
      return;
    }
    extra['seller_id'] = _selectedSeller!.id;
    if (_commissionType != null) {
      extra['commission'] = {
        'type': _commissionType == CommissionType.percentage ? 'percentage' : 'amount',
        if (_commissionType == CommissionType.percentage && _commissionPercentage != null)
          'value': _commissionPercentage,
        if (_commissionType == CommissionType.amount && _commissionAmount != null)
          'value': _commissionAmount,
      };
    } else {
      extra['commission'] = null;
    }
  }

  // بررسی اینکه آیا تب تراکنش‌ها باید نمایش داده شود
  bool get _shouldShowTransactionsTab {
    if (_isProforma) return false;
    return _selectedInvoiceType != InvoiceType.waste && 
           _selectedInvoiceType != InvoiceType.directConsumption && 
           _selectedInvoiceType != InvoiceType.production;
  }

  String get _invoiceDraftStorageKey =>
      InvoiceFormAutoSave.editInvoiceKey(widget.businessId, widget.invoiceId);

  void _startInvoiceDraftAutoSave() {
    _invoiceDraftAutoSaveTimer?.cancel();
    _invoiceDraftAutoSaveTimer = Timer.periodic(
      InvoiceFormAutoSave.autoSaveInterval,
      (_) async {
        if (!mounted || _isSaving || _loading) return;
        await _persistInvoiceDraftIfChanged();
      },
    );
  }

  Map<String, dynamic> _buildInvoiceDraftPayload() {
    return <String, dynamic>{
      'v': InvoiceFormAutoSave.schemaVersion,
      'saved_at': DateTime.now().toIso8601String(),
      'invoice_type': _selectedInvoiceType?.value,
      'is_proforma': _isProforma,
      'invoice_number': _invoiceNumber,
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
      'commission_type': _commissionType?.name,
      'commission_percentage': _commissionPercentage,
      'commission_amount': _commissionAmount,
      'warehouse_release_mode': _invoiceWarehouseReleaseMode,
      'global_discount_type': _globalDiscountType,
      'global_discount_value': _globalDiscountValueController.text,
      'loyalty_points': _loyaltyPointsController.text,
      'club_voucher': _clubVoucherCodeController.text,
      'lines': _lineItems.map(InvoiceFormAutoSave.lineToDraft).toList(),
      'transactions': _transactions.map((t) => t.toJson()).toList(),
      'adjustments':
          _adjustmentRows.map(InvoiceFormAutoSave.adjustmentToDraft).toList(),
      'use_installments': _useInstallments,
    };
  }

  Future<void> _persistInvoiceDraftIfChanged() async {
    if (_invoiceDraftClearedAfterSave ||
        _loading ||
        !_invoiceDraftRestorePromptDone) return;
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
      if (!mounted) return;
      if (choice != true) {
        try {
          _lastInvoiceDraftSnapshot = jsonEncode(_buildInvoiceDraftPayload());
        } catch (_) {}
        return;
      }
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
    setState(() {
      if (type != null) _selectedInvoiceType = type;
      _isProforma = decoded['is_proforma'] == true;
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
      _commissionType = commissionType;
      final cp = decoded['commission_percentage'];
      if (cp is num) _commissionPercentage = cp.toDouble();
      final ca = decoded['commission_amount'];
      if (ca is num) _commissionAmount = ca.toDouble();
      final whMode = decoded['warehouse_release_mode']?.toString();
      if (whMode == 'none' || whMode == 'draft' || whMode == 'posted') {
        _invoiceWarehouseReleaseMode = whMode!;
      }
      final gdt = decoded['global_discount_type']?.toString();
      if (gdt == 'percent' || gdt == 'amount') _globalDiscountType = gdt!;
      _globalDiscountValueController.text =
          decoded['global_discount_value']?.toString() ?? '';
      _loyaltyPointsController.text =
          decoded['loyalty_points']?.toString() ?? '';
      _clubVoucherCodeController.text =
          decoded['club_voucher']?.toString() ?? '';
      if (lines.isNotEmpty) _lineItems = lines;
      _transactions = txs;
      _adjustmentRows = adjustments;
      _useInstallments = decoded['use_installments'] == true;
      _sellerCommissionHydrated = seller != null || _sellerCommissionHydrated;
      _recalculateTotals();
    });
    try {
      _lastInvoiceDraftSnapshot = jsonEncode(_buildInvoiceDraftPayload());
    } catch (_) {}
  }

  @override
  void dispose() {
    _invoiceDraftAutoSaveTimer?.cancel();
    if (!_invoiceDraftClearedAfterSave && !_loading) {
      unawaited(_persistInvoiceDraftIfChanged());
    }
    _restoreDesktopRailAfterQuit?.call();
    disposeInvoiceAdjustmentRows(_adjustmentRows);
    _adjustmentRows = [];
    _tabController.dispose();
    _globalDiscountValueController.dispose();
    _invoiceTitleController.dispose();
    _loyaltyPointsController.dispose();
    _clubVoucherCodeController.dispose();
    super.dispose();
  }

  DateTime? _parseDueDateFromExtra(dynamic v) {
    if (v == null) return null;
    final s = v.toString();
    if (s.isEmpty) return null;
    final head = s.length >= 10 ? s.substring(0, 10) : s;
    return DateTime.tryParse(head);
  }

  Future<void> _loadInvoice() async {
    setState(() {
      _loading = true;
      _loadError = null;
    });
    try {
      final service = InvoiceService(apiClient: ApiClient());
      final data = await service.getInvoice(businessId: widget.businessId, invoiceId: widget.invoiceId);
      final item = Map<String, dynamic>.from(data['item'] ?? const {});

      final String docType = (item['document_type']?.toString() ?? '');
      final String typeValue = docType.startsWith('invoice_') ? docType.substring('invoice_'.length) : docType;
      _selectedInvoiceType = InvoiceType.fromValue(typeValue) ?? InvoiceType.sales;

      _taxTypeChangeAllowed = item['tax_type_change_allowed'] != false;
      _taxTypeChangeBlockReason = item['tax_type_change_block_reason']?.toString();
      if (_taxTypeChangeBlockReason != null && _taxTypeChangeBlockReason!.trim().isEmpty) {
        _taxTypeChangeBlockReason = null;
      }
      _taxHeaderLocked = item['tax_header_locked'] == true;
      _isInTaxWorkspace = item['is_in_tax_workspace'] == true;
      _taxStatus = item['tax_status']?.toString();
      _taxTrackingCode = item['tax_tracking_code']?.toString();

      _invoiceNumber = item['code']?.toString();
      _isProforma = item['is_proforma'] == true;
      _persistedIsProforma = _isProforma;
      _invoiceDate = DateTime.tryParse(item['document_date']?.toString() ?? '') ?? DateTime.now();
      _selectedCurrencyId = (item['currency_id'] as num?)?.toInt();
      _selectedProjectId = (item['project_id'] as num?)?.toInt();
      final tagList = item['tags'];
      if (tagList is List) {
        _selectedTagIds = tagList
            .whereType<Map<String, dynamic>>()
            .map((m) => (m['id'] as num).toInt())
            .toList();
      } else {
        _selectedTagIds = [];
      }
      _invoiceTitle = item['description']?.toString();
      final crmDeals = item['crm_deals'];
      _crmDeals = crmDeals is List
          ? crmDeals.whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList()
          : <Map<String, dynamic>>[];

      // extra_info
      _originalExtraInfo = Map<String, dynamic>.from(item['extra_info'] ?? const {});
      final clubInfo = _originalExtraInfo['customer_club'];
      if (clubInfo is Map) {
        _loyaltyPointsController.text = (clubInfo['redeem_points_requested'] ?? '').toString();
        _clubVoucherCodeController.text = (clubInfo['voucher_code'] ?? '').toString();
      }
      _manualFxRateId = null;
      final fxx0 = _originalExtraInfo['fx'];
      if (fxx0 is Map && fxx0['mode']?.toString() == 'selected') {
        final rrid = fxx0['rate_row_id'];
        if (rrid != null) {
          _manualFxRateId = (rrid as num).toInt();
        }
      }
      _documentHadInstallmentPlanAtLoad = _extraInfoHasInstallmentPlan(_originalExtraInfo);
      if (_documentHadInstallmentPlanAtLoad && _originalExtraInfo['installment_plan'] is Map) {
        _initialInstallmentPlanCopy =
            Map<String, dynamic>.from(_originalExtraInfo['installment_plan'] as Map);
      } else {
        _initialInstallmentPlanCopy = null;
      }
      _useInstallments = _documentHadInstallmentPlanAtLoad;
      final pi = _originalExtraInfo['post_inventory'];
      final ap = _originalExtraInfo['auto_post_warehouse'];
      final postOn = (pi is bool) ? pi : true;
      final autoPost = (ap is bool) ? ap : false;
      if (!postOn) {
        _invoiceWarehouseReleaseMode = 'none';
      } else if (autoPost) {
        _invoiceWarehouseReleaseMode = 'posted';
      } else {
        _invoiceWarehouseReleaseMode = 'draft';
      }
      _dueDate = _parseDueDateFromExtra(_originalExtraInfo['due_date']);
      
      // بارگذاری تراکنش‌های پرداخت موجود
      await _loadPaymentTransactions();

      // lines
      final List<dynamic> lines = List<dynamic>.from(item['product_lines'] ?? const []);
      num _toNum(dynamic v, {num fallback = 0}) {
        if (v == null) return fallback;
        if (v is num) return v;
        return num.tryParse(v.toString()) ?? fallback;
      }
      int? _toInt(dynamic v) {
        if (v == null) return null;
        if (v is int) return v;
        if (v is num) return v.toInt();
        return int.tryParse(v.toString());
      }

      _lineItems = lines.map<InvoiceLineItem>((raw) {
        final Map<String, dynamic> r = Map<String, dynamic>.from(raw as Map);
        final Map<String, dynamic> info = Map<String, dynamic>.from(r['extra_info'] ?? const {});

        final num qty = _toNum(r['quantity']);
        final num unitPrice = _toNum(info['unit_price']);
        final num lineDiscount = _toNum(info['line_discount']);
        final num taxAmount = _toNum(info['tax_amount']);
        final String discountType = (info['discount_type']?.toString() ?? (info['discount_value'] != null ? 'amount' : 'amount'));
        final num discountValue = _toNum(info['discount_value'], fallback: lineDiscount);

        // اگر tax_rate موجود نبود، از نسبت tax_amount به مبلغ مشمول مالیات تخمین بزن
        num taxRate = _toNum(info['tax_rate']);
        if (taxRate <= 0) {
          final taxable = (qty * unitPrice) - discountValue;
          if (taxAmount > 0 && taxable > 0) {
            taxRate = (taxAmount / taxable) * 100;
          }
        }

        // بارگذاری selected_instance_ids از extra_info
        List<int>? selectedInstanceIds;
        if (info['selected_instance_ids'] != null) {
          final ids = info['selected_instance_ids'];
          if (ids is List) {
            selectedInstanceIds = ids
                .map((id) => _toInt(id))
                .where((id) => id != null)
                .cast<int>()
                .toList();
          }
        }

        return InvoiceLineItem(
          productId: _toInt(r['product_id']),
          productName: r['product_name']?.toString(),
          selectedUnit: info['unit']?.toString(),
          quantity: qty,
          unitPriceSource: 'manual',
          unitPrice: unitPrice,
          discountType: discountType,
          discountValue: discountValue,
          taxRate: taxRate,
          description: r['description']?.toString(),
          trackInventory: false,
          warehouseId: _toInt(info['warehouse_id']),
          selectedInstanceIds: selectedInstanceIds,
          extraInfo: info.isNotEmpty ? Map<String, dynamic>.from(info) : null,
        );
      }).toList();

      try {
        final b = await BusinessApiService.getBusiness(widget.businessId);
        if (mounted) {
          _globalDiscountPolicy = InvoiceGlobalDiscountPolicy.fromBusiness(b);
        }
      } catch (_) {}

      try {
        final cs = CurrencyService(ApiClient());
        final curList = await cs.listBusinessCurrencies(businessId: widget.businessId);
        if (mounted) {
          int? defId;
          for (final raw in curList) {
            final c = Map<String, dynamic>.from(raw as Map);
            if (c['is_default'] == true) {
              defId = (c['id'] as num?)?.toInt();
              break;
            }
          }
          _businessCurrenciesCache = curList;
          _defaultBusinessCurrencyId = defId;
          _applyCurrencyMetaFromCache();
        }
      } catch (_) {}

      final gd = _originalExtraInfo['global_discount'];
      if (gd is Map) {
        final tt = gd['type']?.toString() ?? 'amount';
        if (tt == 'percent' || tt == 'amount') {
          _globalDiscountType = tt;
        }
        final v = gd['value'];
        if (v != null) {
          _globalDiscountValueController.text = v.toString();
        }
      }

      _recalculateTotals();

      // تلاش برای مقداردهی اولیه طرف حساب بر اساس person_id (از سرویس اشخاص)
      try {
        final pid = (_originalExtraInfo['person_id'] as num?)?.toInt();
        if (pid != null) {
          final ps = PersonService(apiClient: ApiClient());
          final person = await ps.getPerson(pid);
          if (_selectedInvoiceType == InvoiceType.sales || _selectedInvoiceType == InvoiceType.salesReturn) {
            _selectedCustomer = Customer(
              id: person.id!,
              name: person.displayName,
              code: person.code?.toString(),
              phone: person.mobile ?? person.phone,
              email: person.email,
              address: person.address,
              isActive: person.isActive,
              createdAt: person.createdAt,
            );
          } else if (_selectedInvoiceType == InvoiceType.purchase || _selectedInvoiceType == InvoiceType.purchaseReturn) {
            _selectedSupplier = person;
          }
        }
      } catch (_) {}

      await _hydrateSellerCommission();

      // به‌روزرسانی TabController بر اساس تعداد تب‌ها
      final newTabCount = _getTabCount();
      if (newTabCount != _tabController.length) {
        final prevIdx = _tabController.index;
        _tabController.dispose();
        _tabController = TabController(
          length: newTabCount,
          vsync: this,
          initialIndex: prevIdx.clamp(0, newTabCount - 1),
        );
      }

      await _hydrateAdjustmentRowsFromExtra(_originalExtraInfo);

      await _reloadFxRates();
      if (mounted) {
        setState(() {
          _invoiceTitleController.text = _invoiceTitle ?? '';
          _loading = false;
        });
        await _promptRestoreInvoiceDraftIfNeeded();
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loadError = ErrorExtractor.forContext(e, context);
          _loading = false;
        });
      }
    }
  }

  /// بارگذاری تراکنش‌های پرداخت موجود از اسناد دریافت/پرداخت مرتبط
  Future<void> _loadPaymentTransactions() async {
    if (_isProforma) return; // پیش‌فاکتورها تراکنش ندارند
    
    try {
      final receiptPaymentService = ReceiptPaymentService(ApiClient());
      final links = _originalExtraInfo['links'] as Map<String, dynamic>?;
      final paymentDocs = await receiptPaymentService.listPaymentDocumentsForInvoice(
        businessId: widget.businessId,
        invoiceId: widget.invoiceId,
        invoiceLinks: links,
      );

      final List<InvoiceTransaction> transactions = [];
      for (final doc in paymentDocs) {
        transactions.addAll(invoiceTransactionsFromReceiptPaymentDoc(doc));
      }
      
      transactions.sort((a, b) => a.transactionDate.compareTo(b.transactionDate));

      if (mounted) {
        setState(() {
          _transactions = transactions;
        });
      }
    } catch (e) {
    }
  }

  void _applyCurrencyMetaFromCache() {
    final id = _selectedCurrencyId;
    var dp = 2;
    var rm = true;
    final cache = _businessCurrenciesCache;
    final unitLabel = currencyUnitLabelForBusinessCurrencyIdOrNull(id, cache);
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
        _fxRateRows = items.map((e) => Map<String, dynamic>.from(e as Map)).toList();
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

  void _recalculateTotals() {
    final type = _selectedInvoiceType?.value;
    final raw = _globalDiscountValueController.text.replaceAll(',', '').trim();
    num gv = 0;
    if (raw.isNotEmpty) {
      gv = num.tryParse(raw) ?? 0;
    }
    if (!invoiceTypeSupportsGlobalDiscount(type) || gv <= 0) {
      _sumSubtotal = _lineItems.fold<num>(0, (acc, e) => acc + e.subtotal);
      _sumDiscount = _lineItems.fold<num>(0, (acc, e) => acc + e.discountAmount);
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
  Widget build(BuildContext context) {
    final t = appL10n();

    if (!widget.authStore.canWriteSection('invoices')) {
      return AccessDeniedPage(message: t.accessDenied);
    }
    if (_selectedInvoiceType != null &&
        !widget.authStore.canAccessInvoiceType(
          'invoice_${_selectedInvoiceType!.value}',
          action: 'edit',
        )) {
      return AccessDeniedPage(message: t.accessDenied);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(t.editInvoiceTitle),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (_selectedInvoiceType == InvoiceType.purchase)
            IconButton(
              tooltip: t.barcodeLabelPrintFromInvoice,
              onPressed: (_loading || _isSaving)
                  ? null
                  : () => showBarcodePrintFromInvoiceLines(
                      context: context,
                      businessId: widget.businessId,
                      authStore: widget.authStore,
                      lines: _lineItems,
                    ),
              icon: const Icon(Icons.qr_code_2),
            ),
          IconButton(
            tooltip: t.saveChangesTooltip,
            onPressed: (_loading || _isSaving) ? null : _saveChanges,
            icon: _isSaving
                ? const SizedBox(
                    width: 22,
                    height: 22,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.save),
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          tabs: [
            Tab(icon: const Icon(Icons.info_outline), text: t.invoiceInfoTab),
            Tab(icon: const Icon(Icons.inventory_2_outlined), text: t.invoiceProductsTab),
            if (_shouldShowTransactionsTab)
              Tab(icon: const Icon(Icons.receipt_long_outlined), text: t.invoiceTransactionsTab),
            if (_adjustmentsTabVisibleForType(_selectedInvoiceType))
              Tab(icon: Icon(Icons.tune), text: appL10n().invLeftAdditionsAndDeductions),
            if (_shouldShowInstallmentsTab)
              Tab(icon: const Icon(Icons.payments_outlined), text: t.invoiceInstallmentsTab),
            Tab(icon: const Icon(Icons.settings_outlined), text: t.invoiceSettingsTab),
          ],
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _loadError != null
              ? Center(child: Text(_loadError!))
              : TabBarView(
                  controller: _tabController,
                  children: [
                    _buildInvoiceInfoTab(),
                    _buildProductsTab(),
                    if (_shouldShowTransactionsTab) _buildTransactionsTab(),
                    if (_adjustmentsTabVisibleForType(_selectedInvoiceType)) _buildAdjustmentsTab(),
                    if (_shouldShowInstallmentsTab)
                      KeepAliveTabChild(
                        child: InvoiceInstallmentsEditor(
                          key: _installmentsEditorKey,
                          businessId: widget.businessId,
                          calendarController: widget.calendarController,
                          sumTotal: _invoiceGrandTotal,
                          invoiceDate: _invoiceDate,
                          initialInstallmentPlan: _installmentPlanForEditor,
                        ),
                      ),
                    _buildSettingsTab(),
                  ],
                ),
    );
  }

  Widget _buildCrmDealLinks() {
    if (_crmDeals.isEmpty) return const SizedBox.shrink();
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Material(
        color: cs.secondaryContainer,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(appL10n().oaLinkDeal, style: Theme.of(context).textTheme.labelLarge),
              for (final deal in _crmDeals)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: const Icon(Icons.trending_up),
                  title: Text(
                    [
                      deal['code']?.toString() ?? '',
                      deal['title']?.toString() ?? '',
                    ].where((part) => part.isNotEmpty).join(' — '),
                    overflow: TextOverflow.ellipsis,
                  ),
                  trailing: const Icon(Icons.chevron_left),
                  onTap: (deal['id'] as num?) == null
                      ? null
                      : () => context.go('/business/${widget.businessId}/crm/deals/${(deal['id'] as num).toInt()}'),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTaxConstraintBanner() {
    final reason = _taxTypeChangeBlockReason?.trim();
    final inWorkspaceHint = _isInTaxWorkspace &&
        !_taxHeaderLocked &&
        _taxTypeChangeAllowed &&
        reason == null;
    if ((reason == null || reason.isEmpty) && !inWorkspaceHint) {
      return const SizedBox.shrink();
    }

    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final isError = _taxHeaderLocked;
    final bg = isError
        ? colorScheme.errorContainer.withValues(alpha: 0.35)
        : colorScheme.primaryContainer.withValues(alpha: 0.35);
    final fg = isError ? colorScheme.onErrorContainer : colorScheme.onPrimaryContainer;
    final icon = isError ? Icons.lock_outline : Icons.info_outline;

    final lines = <String>[];
    if (reason != null && reason.isNotEmpty) {
      lines.add(reason);
    } else if (inWorkspaceHint) {
      lines.add(
        '${appL10n().editInvThisInvoiceIsInTheTax}${appL10n().editInvLeaveTheTaxInboxBeforeChanging}',
      );
    }
    if (_taxTrackingCode != null && _taxTrackingCode!.trim().isNotEmpty) {
      lines.add(appL10n().editInvTaxTrackingCodeP0('${_taxTrackingCode!.trim()}'));
    } else if (_taxStatus != null && _taxStatus!.trim().isNotEmpty) {
      lines.add(appL10n().editInvTaxStatusP0('${_taxStatus!.trim()}'));
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Material(
        color: bg,
        borderRadius: BorderRadius.circular(8),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, color: fg, size: 22),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  lines.join('\n'),
                  style: theme.textTheme.bodyMedium?.copyWith(color: fg, height: 1.45),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildInvoiceInfoTab() {
    return SingleChildScrollView(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1600),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              InvoiceInfoForm(
            header: Column(children: [_buildTaxConstraintBanner(), if (_crmDeals.isNotEmpty) _buildCrmDealLinks()]),
            businessId: widget.businessId,
            authStore: widget.authStore,
            calendarController: widget.calendarController,
            selectedInvoiceType: _selectedInvoiceType,
            onInvoiceTypeChanged: _handleInvoiceTypeChanged,
            isDraft: _isProforma,
            onDraftChanged: _handleDraftChanged,
            enableDraftToggle: !_taxHeaderLocked,
            enableTypeChange: _taxTypeChangeAllowed,
            allowedInvoiceTypes: _taxAllowedInvoiceTypes,
            invoiceNumber: _invoiceNumber,
            onInvoiceNumberChanged: (number) {
              setState(() => _invoiceNumber = number);
            },
            autoGenerateInvoiceNumber: false,
            onAutoGenerateInvoiceNumberChanged: (_) {},
            showAutoGenerateToggle: false,
            invoiceDate: _invoiceDate,
            onInvoiceDateChanged: (date) {
              setState(() => _invoiceDate = date);
            },
            dueDate: _dueDate ?? _invoiceDate,
            onDueDateChanged: (date) {
              setState(() => _dueDate = date);
            },
            selectedCustomer: _selectedCustomer,
            onCustomerChanged: (c) => setState(() => _selectedCustomer = c),
            selectedSupplier: _selectedSupplier,
            onSupplierChanged: (p) => setState(() => _selectedSupplier = p),
            selectedCurrencyId: _selectedCurrencyId,
            onCurrencyChanged: (currencyId) {
              setState(() {
                _selectedCurrencyId = currencyId;
                _manualFxRateId = null;
                _applyCurrencyMetaFromCache();
                _recalculateTotals();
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
            invoiceReference: null,
            onInvoiceReferenceChanged: (_) {},
            invoiceTitleController: _invoiceTitleController,
            onInvoiceTitleChanged: (value) {
              setState(() {
                _invoiceTitle = value.trim().isEmpty ? null : value.trim();
              });
            },
            loyaltyPointsController: _loyaltyPointsController,
            voucherCodeController: _clubVoucherCodeController,
              ),
              const SizedBox(height: 12),
              EntityLinkedTasksCard(
                businessId: widget.businessId,
                entityType:
                    _persistedIsProforma ? 'quote' : 'invoice',
                entityId: widget.invoiceId.toString(),
                canWrite:
                    widget.authStore.hasProjectPermission('task_create'),
                title: _persistedIsProforma
                    ? 'کارهای مرتبط با پیش‌فاکتور'
                    : 'کارهای مرتبط با فاکتور',
                relationshipType: 'billing',
              ),
            ],
          ),
        ),
      ),
    );
  }


  Widget _buildProductsTab() {
    final t = appL10n();
    final showGlobalDisc = invoiceTypeSupportsGlobalDiscount(_selectedInvoiceType?.value);
    final lineDiscOnly = _lineItems.fold<num>(0, (acc, e) => acc + e.discountAmount);
    final filledProductLines = _lineItems.where((e) => e.productId != null).toList();
    final summaryTotalQuantity =
        filledProductLines.fold<num>(0, (a, e) => a + e.quantity);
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
                    postInventory: _invoiceWarehouseReleaseMode != 'none',
                    initialRows: _lineItems,
                    calendarController: widget.calendarController,
                    lineAddRowShortcutsLayerActive: _tabController.index == 1,
                    onChanged: (rows) {
                      setState(() {
                        _lineItems = rows;
                        _recalculateTotals();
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
                        Text(t.invoiceGlobalDiscountSection, style: Theme.of(context).textTheme.titleMedium),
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
                              _recalculateTotals();
                            });
                          },
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _globalDiscountValueController,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(
                            labelText: t.invoiceGlobalDiscountValueLabel,
                            border: const OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          t.invoiceGlobalDiscountLineDiscountHint(
                            formatWithThousands(lineDiscOnly, decimalPlaces: _invoiceCurrencyDecimalPlaces),
                          ),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        if (_sumDiscount > lineDiscOnly)
                          Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text(
                              t.invoiceGlobalDiscountAmountComputedHint(
                                formatWithThousands(_sumDiscount - lineDiscOnly, decimalPlaces: _invoiceCurrencyDecimalPlaces),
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
                    Text('${t.invoiceSummarySubtotal}: ${formatWithThousands(_sumSubtotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}', style: Theme.of(context).textTheme.bodyLarge),
                    Text('${t.invoiceSummaryDiscount}: ${formatWithThousands(_sumDiscount, decimalPlaces: _invoiceCurrencyDecimalPlaces)}', style: Theme.of(context).textTheme.bodyLarge),
                    Text('${t.invoiceSummaryTax}: ${formatWithThousands(_sumTax, decimalPlaces: _invoiceCurrencyDecimalPlaces)}', style: Theme.of(context).textTheme.bodyLarge),
                    Text(appL10n().invLeftTotalAfterRowsP0('${formatWithThousands(_sumTotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'), style: Theme.of(context).textTheme.bodySmall?.copyWith(color: Colors.grey[700])),
                    if (_adjustmentsNetSum != 0 || _adjustmentsTaxSum != 0) ...[
                      Text(appL10n().invLeftNetAdditionsDeductionsP0('${formatWithThousands(_adjustmentsNetSum, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'), style: Theme.of(context).textTheme.bodyMedium),
                      Text(appL10n().invLeftTaxOnAdditionsDeductionsP0('${formatWithThousands(_adjustmentsTaxSum, decimalPlaces: _invoiceCurrencyDecimalPlaces)}'), style: Theme.of(context).textTheme.bodyMedium),
                    ],
                    Text('${t.invoiceSummaryTotal}: ${formatWithThousands(_invoiceGrandTotal, decimalPlaces: _invoiceCurrencyDecimalPlaces)}', style: Theme.of(context).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600)),
                    if (widget.authStore.isMultiCurrency &&
                        _showInvoiceFxField &&
                        _previewFxRate != null &&
                        _previewFxRate! > 0)
                      InvoiceFxDualTotalsBanner(
                        isMultiCurrency: true,
                        showDual: true,
                        foreignPayable: _invoiceGrandTotal.toDouble(),
                        basePayable: _invoiceGrandTotal.toDouble() * _previewFxRate!,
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
      _recalculateTotals();
    });
  }

  Widget _buildAdjustmentsTab() {
    return InvoiceAdjustmentsTabContent(
      businessId: widget.businessId,
      rows: _adjustmentRows,
      decimalPlaces: _invoiceCurrencyDecimalPlaces,
      onChanged: () {
        if (mounted) setState(() {});
      },
    );
  }

  Widget _buildTransactionsTab() {
    if (!_shouldShowTransactionsTab) {
      return Center(child: Text(appL10n().editInvTransactionsAreNotAvailableForThis));
    }
    
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1600),
          child: InvoiceTransactionsWidget(
            transactions: _transactions,
            onChanged: (transactions) {
              setState(() {
                _transactions = transactions;
              });
            },
            businessId: widget.businessId,
            calendarController: widget.calendarController,
            invoiceType: _selectedInvoiceType ?? InvoiceType.sales,
            selectedCurrencyId: _selectedCurrencyId,
            authStore: widget.authStore,
            invoiceTotal: _invoiceGrandTotal,
            invoiceFxRate: _previewFxRate,
          ),
        ),
      ),
    );
  }

  Widget _buildSettingsTab() {
    final t = appL10n();
    final isSalesOrReturn =
        _selectedInvoiceType == InvoiceType.sales || _selectedInvoiceType == InvoiceType.salesReturn;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 800),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (isSalesOrReturn) ...[
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: SwitchListTile(
                      title: Text(t.installmentsTitle),
                      subtitle: Text(t.installmentsSubtitle),
                      value: _useInstallments,
                      onChanged: _isProforma ? null : (value) => _onUseInstallmentsChanged(value),
                    ),
                  ),
                ),
                const SizedBox(height: 24),
              ],
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        t.invoiceWarehouseReleaseSectionTitle,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        t.invoiceWarehouseReleaseSectionSubtitle,
                        style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant, fontSize: 13),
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
                          });
                        },
                      ),
                      const SizedBox(height: 8),
                      Text(
                        '${appL10n().editInvNoteSavingTheInvoiceReplacesPrevious}${appL10n().editInvDraftNotesAreDeletedAndA}',
                        style: TextStyle(fontSize: 13),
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

  /// `TabBarView` ممکن است تب اقساط را تا قبل از بازدید نسازد؛ برای اعتبارسنجی/ذخیره باید ویرایشگر وجود داشته باشد.
  Future<void> _ensureInstallmentsEditorBuilt() async {
    if (!_shouldShowInstallmentsTab) return;
    if (_installmentsEditorKey.currentState != null) return;
    final instIdx = _installmentsSlotIndex();
    if (instIdx < 0 || instIdx >= _tabController.length) return;
    // TabController.animateTo در این نسخه void است (نه Future).
    _tabController.animateTo(instIdx);
    if (!mounted) return;
    await Future<void>.delayed(const Duration(milliseconds: 80));
  }

  Future<void> _saveChanges() async {
    if (_isSaving) return;
    setState(() => _isSaving = true);
    try {
      await _ensureInstallmentsEditorBuilt();
      if (!mounted) return;
      final payloadOrError = _validateAndBuildPayload();
      if (payloadOrError is String) {
        if (!mounted) return;
        SnackBarHelper.show(context, message: payloadOrError);
        return;
      }
      final payload = payloadOrError as Map<String, dynamic>;

      // بررسی مبلغ صفر فاکتور
      if (_invoiceGrandTotal == 0) {
        final confirmed = await _showZeroAmountWarning();
        if (!confirmed) {
          return; // کاربر انصراف داد
        }
      }

      try {
        final service = InvoiceService(apiClient: ApiClient());
        await service.updateInvoice(
          businessId: widget.businessId,
          invoiceId: widget.invoiceId,
          payload: payload,
        );
        _invoiceDraftClearedAfterSave = true;
        await _clearInvoiceDraft();
        if (!mounted) return;
        SnackBarHelper.show(context, message: appL10n().editInvInvoiceChangesSaved);
        if (mounted) {
          InvoicesListPage.popOrGoToInvoiceList(context, widget.businessId);
        }
      } catch (e) {
        if (!mounted) return;
        SnackBarHelper.show(
          context,
          message:
              appL10n().bomErrorSavingChangesP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isSaving = false);
      }
    }
  }

  /// نمایش هشدار برای فاکتور با مبلغ صفر
  Future<bool> _showZeroAmountWarning() async {
    final theme = Theme.of(context);
    final result = await showGlassDialog<bool>(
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

  dynamic _validateAndBuildPayload() {
    if (_selectedInvoiceType == null) {
      return appL10n().editInvInvalidInvoiceType;
    }
    if (_invoiceDate == null) {
      return appL10n().invLeftInvoiceDateIsRequired;
    }
    if (_selectedCurrencyId == null) {
      return appL10n().invLeftInvoiceCurrencyIsRequired;
    }
    if (_lineItems.isEmpty) {
      return appL10n().invLeftEnterAtLeastOneProductService;
    }

    final t = appL10n();
    final invTypeVal0 = _selectedInvoiceType?.value;
    if (invoiceTypeSupportsGlobalDiscount(invTypeVal0)) {
      final graw = _globalDiscountValueController.text.replaceAll(',', '').trim();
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

    final codeTrimmed = (_invoiceNumber ?? '').trim();
    if (codeTrimmed.isEmpty) {
      return appL10n().invLeftInvoiceNumberIsRequired;
    }
    if (!RegExp(r'^[a-zA-Z0-9_-]+$').hasMatch(codeTrimmed)) {
      return appL10n().invLeftInvoiceNumberMayOnlyContainEnglish;
    }

    // ساخت extra_info با حفظ اطلاعات قبلی
    final mergedExtra = <String, dynamic>{..._originalExtraInfo};
    mergedExtra['post_inventory'] = _invoiceWarehouseReleaseMode != 'none';
    mergedExtra['auto_post_warehouse'] = _invoiceWarehouseReleaseMode == 'posted';
    mergedExtra['totals'] = {
      'gross': _sumSubtotal,
      'discount': _sumDiscount,
      'tax': _sumTax,
      'net': _sumTotal,
      'adjustments_net': _adjustmentsNetSum,
      'adjustments_tax': _adjustmentsTaxSum,
    };
    if (invoiceTypeSupportsGlobalDiscount(_selectedInvoiceType?.value)) {
      final graw = _globalDiscountValueController.text.replaceAll(',', '').trim();
      if (graw.isNotEmpty) {
        final gv = num.tryParse(graw) ?? 0;
        if (gv > 0) {
          mergedExtra['global_discount'] = {
            'type': _globalDiscountType,
            'value': gv.toDouble(),
          };
        } else {
          mergedExtra.remove('global_discount');
        }
      } else {
        mergedExtra.remove('global_discount');
      }
    } else {
      mergedExtra.remove('global_discount');
    }
    final dueForSave = _dueDate ?? _invoiceDate;
    if (dueForSave != null) {
      mergedExtra['due_date'] = dueForSave.toIso8601String().split('T').first;
    }

    final canKeepInstallments = !_isProforma &&
        (_selectedInvoiceType == InvoiceType.sales ||
            _selectedInvoiceType == InvoiceType.salesReturn) &&
        _useInstallments;
    if (!canKeepInstallments) {
      mergedExtra.remove('installment_plan');
    } else {
      final st = _installmentsEditorKey.currentState;
      if (st == null) {
        return appL10n().editInvToSaveTheInstallmentPlanOpen;
      }
      final instErr = st.validate();
      if (instErr != null) {
        return instErr;
      }
      mergedExtra['installment_plan'] = st.buildPlanMap();
    }

    final isSalesOrReturn =
        _selectedInvoiceType == InvoiceType.sales || _selectedInvoiceType == InvoiceType.salesReturn;
    final isPurchaseOrReturn = _selectedInvoiceType == InvoiceType.purchase ||
        _selectedInvoiceType == InvoiceType.purchaseReturn;

    final adjValidationMsg = validateAdjustmentRows(
      _adjustmentRows,
      invoiceTypeSupportsAdjustments: _invoiceTypeSupportsAdjustments,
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

    // هم‌راستا با new_invoice_page: person_id باید از انتخاب فعلی در extra_info برود
    if (isSalesOrReturn && _selectedCustomer != null) {
      mergedExtra['person_id'] = _selectedCustomer!.id;
    } else if (isPurchaseOrReturn && _selectedSupplier != null) {
      mergedExtra['person_id'] = _selectedSupplier!.id;
    }
    _writeSellerCommission(mergedExtra);
	final clubInfo = Map<String, dynamic>.from(mergedExtra['customer_club'] is Map ? mergedExtra['customer_club'] as Map : const {});
	if (_loyaltyPointsController.text.trim().isEmpty) {
		clubInfo.remove('redeem_points_requested');
		clubInfo.remove('redeem_discount_amount');
	} else {
		clubInfo['redeem_points_requested'] = double.tryParse(_loyaltyPointsController.text.replaceAll(',', '').trim()) ?? 0;
	}
	if (_clubVoucherCodeController.text.trim().isEmpty) {
		clubInfo.remove('voucher_code');
		clubInfo.remove('voucher_id');
		clubInfo.remove('voucher_discount_amount');
	} else {
		clubInfo['voucher_code'] = _clubVoucherCodeController.text.trim().toUpperCase();
	}
	if (clubInfo.isEmpty) {
		mergedExtra.remove('customer_club');
	} else {
		mergedExtra['customer_club'] = clubInfo;
	}

    if (_invoiceTypeSupportsAdjustments) {
      final adjPayload = buildAdjustmentsPayloadList(_adjustmentRows);
      if (adjPayload.isNotEmpty) {
        mergedExtra['invoice_adjustments'] = adjPayload;
      } else {
        mergedExtra.remove('invoice_adjustments');
      }
    } else {
      mergedExtra.remove('invoice_adjustments');
    }

    String _convertInvoiceTypeToApi(InvoiceType type) => 'invoice_${type.value}';

    final payload = <String, dynamic>{
      'invoice_type': _convertInvoiceTypeToApi(_selectedInvoiceType!), // جهت سازگاری حساب‌ها
      'code': codeTrimmed,
      'document_date': _invoiceDate!.toIso8601String().split('T')[0],
      'currency_id': _selectedCurrencyId,
      'is_proforma': _isProforma, // ارسال وضعیت پیش‌فاکتور
      'extra_info': mergedExtra,
      if ((_invoiceTitle ?? '').isNotEmpty) 'description': _invoiceTitle,
      if (_selectedProjectId != null) 'project_id': _selectedProjectId,
      'tag_ids': _selectedTagIds,
      if (_showInvoiceFxField && _manualFxRateId != null) 'fx_rate_id': _manualFxRateId,
      'lines': _lineItems.map((e) => _serializeLineItem(e)).toList(),
      if (_loyaltyPointsController.text.trim().isNotEmpty)
        'loyalty_redemption_points': double.tryParse(_loyaltyPointsController.text.replaceAll(',', '').trim()) ?? 0,
      if (_clubVoucherCodeController.text.trim().isNotEmpty)
        'customer_club_voucher_code': _clubVoucherCodeController.text.trim().toUpperCase(),
    };
    
    // تراکنش‌های پرداخت برای فاکتور قطعی؛ همیشه آرایه بفرست تا حذف همهٔ تراکنش‌ها در سرور اعمال شود
    if (!_isProforma) {
      payload['payments'] = _transactions
          .map(
            (t) => t.toPaymentPayload(
              invoiceCurrencyId: _selectedCurrencyId,
              baseCurrencyId: _defaultBusinessCurrencyId,
              invoiceFxRate: _previewFxRate,
            ),
          )
          .toList();
    }

    return payload;
  }

  Map<String, dynamic> _serializeLineItem(InvoiceLineItem e) {
    String? movement;
    if (_selectedInvoiceType == InvoiceType.sales ||
        _selectedInvoiceType == InvoiceType.purchaseReturn ||
        _selectedInvoiceType == InvoiceType.directConsumption ||
        _selectedInvoiceType == InvoiceType.waste) {
      movement = 'out';
    } else if (_selectedInvoiceType == InvoiceType.purchase ||
        _selectedInvoiceType == InvoiceType.salesReturn) {
      movement = 'in';
    }

    final lineDiscount = e.discountAmount;
    final taxAmount = e.taxAmount;
    final lineTotal = e.total;

    final extraInfoMap = <String, dynamic>{};
    if (e.extraInfo != null) {
      for (final entry in e.extraInfo!.entries) {
        final k = entry.key.toString();
        if (k.startsWith('_local_')) continue;
        extraInfoMap[k] = entry.value;
      }
    }
    extraInfoMap.addAll({
      'unit_price': e.unitPrice,
      'line_discount': lineDiscount,
      'tax_amount': taxAmount,
      'line_total': lineTotal,
      if (movement != null) 'movement': movement,
      'unit': e.selectedUnit ?? e.mainUnit,
      'unit_price_source': e.unitPriceSource,
      'discount_type': e.discountType,
      'discount_value': e.discountValue,
      'tax_rate': e.taxRate,
    });

    if (e.warehouseId != null) {
      extraInfoMap['warehouse_id'] = e.warehouseId;
    }

    if (e.selectedInstanceIds != null && e.selectedInstanceIds!.isNotEmpty) {
      extraInfoMap['selected_instance_ids'] = e.selectedInstanceIds;
    } else if (_selectedInvoiceType == InvoiceType.salesReturn) {
      final returned = extraInfoMap['returned_from_instance_ids'];
      if (returned is List && returned.isNotEmpty) {
        extraInfoMap['selected_instance_ids'] = returned;
      }
    }

    final allocations = extraInfoMap['allocations'];
    final lotAllocations = extraInfoMap['lot_allocations'];
    return <String, dynamic>{
      'product_id': e.productId,
      'quantity': e.quantity,
      if ((e.description ?? '').isNotEmpty) 'description': e.description,
      if (allocations is List && allocations.isNotEmpty) 'allocations': allocations,
      if (lotAllocations is List && lotAllocations.isNotEmpty) 'lot_allocations': lotAllocations,
      'extra_info': extraInfoMap,
    };
  }
}

