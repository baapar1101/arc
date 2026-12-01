import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:uuid/uuid.dart';
import '../../models/invoice_transaction.dart';
import '../../models/person_model.dart';
import '../../models/account_tree_node.dart';
import '../../models/account_model.dart';
import '../../core/date_utils.dart';
import '../../core/calendar_controller.dart';
import '../../core/auth_store.dart';
import '../../utils/number_formatters.dart';
import '../../services/bank_account_service.dart';
import '../../services/cash_register_service.dart';
import '../../services/petty_cash_service.dart';
import '../../services/person_service.dart';
import '../../services/account_service.dart';
import '../../services/currency_service.dart';
import '../../services/business_currency_rate_service.dart';
import '../../services/business_fx_global_rate_service.dart';
import 'person_combobox_widget.dart';
import 'bank_account_combobox_widget.dart';
import 'cash_register_combobox_widget.dart';
import 'petty_cash_combobox_widget.dart';
import 'account_tree_combobox_widget.dart';
import '../document/detail_selector_widget.dart';
import 'check_combobox_widget.dart';
import '../../models/invoice_type_model.dart';
import '../../utils/number_normalizer.dart';
import '../../core/api_client.dart';
import '../../widgets/date_input_field.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/error_extractor.dart';
import '../../utils/invoice_transaction_preferences.dart';
import '../../widgets/money/amount_field_words_tooltip.dart';
import '../../utils/currency_display_utils.dart';
import '../../utils/account_detail_type.dart';

int _moneyDecimalPlacesForCurrency(
  Map<int, Map<String, dynamic>> currencies,
  int? currencyId, {
  int fallback = 2,
}) {
  final currency = currencyId == null ? null : currencies[currencyId];
  if (currency == null) return fallback;
  final places = ((currency['decimal_places'] as num?)?.toInt() ?? fallback)
      .clamp(0, 8)
      .toInt();
  return currency['round_monetary_amounts'] == false ? 8 : places;
}

class InvoiceTransactionsWidget extends StatefulWidget {
  final List<InvoiceTransaction> transactions;
  final ValueChanged<List<InvoiceTransaction>> onChanged;
  final int businessId;
  final CalendarController calendarController;
  final InvoiceType invoiceType;
  final int? selectedCurrencyId;
  final CheckPickerMode checkPickerMode;
  final AuthStore? authStore;
  final num? invoiceTotal; // مبلغ کل فاکتور
  /// نرخ تسعیر فاکتور (پیش‌فرض فیلد fx_rate در پرداخت بین‌ارزی).
  final num? invoiceFxRate;

  /// داخل [SingleChildScrollView] یا محور عمودی بدون ارتفاع محدود؛ لیست به‌اندازهٔ محتوا بلند می‌شود و اسکرول به والد سپرده می‌شود.
  final bool shrinkWrapBody;

  /// حالت فشرده برای دیالوگ‌های پرتراکم (مثلاً دریافت/پرداخت).
  final bool compactMode;

  const InvoiceTransactionsWidget({
    super.key,
    required this.transactions,
    required this.onChanged,
    required this.businessId,
    required this.calendarController,
    required this.invoiceType,
    this.selectedCurrencyId,
    this.checkPickerMode = CheckPickerMode.any,
    this.authStore,
    this.invoiceTotal,
    this.invoiceFxRate,
    this.shrinkWrapBody = false,
    this.compactMode = false,
  });

  @override
  State<InvoiceTransactionsWidget> createState() =>
      _InvoiceTransactionsWidgetState();
}

class _InvoiceTransactionsWidgetState extends State<InvoiceTransactionsWidget> {
  final CurrencyService _currencyService = CurrencyService(ApiClient());
  String? _currencySymbol;
  Map<int, Map<String, dynamic>> _currencyById = {};

  int _decimalPlacesForCurrency(int? currencyId, {int fallback = 2}) =>
      _moneyDecimalPlacesForCurrency(
        _currencyById,
        currencyId,
        fallback: fallback,
      );

  int get _invoiceDecimalPlaces =>
      _decimalPlacesForCurrency(widget.selectedCurrencyId);

  @override
  void initState() {
    super.initState();
    _loadCurrencyInfo();
  }

  @override
  void didUpdateWidget(InvoiceTransactionsWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedCurrencyId != widget.selectedCurrencyId) {
      _loadCurrencyInfo();
    }
  }

  Future<void> _loadCurrencyInfo() async {
    try {
      final currencies = await _currencyService.listBusinessCurrencies(
        businessId: widget.businessId,
      );
      final byId = <int, Map<String, dynamic>>{};
      for (final c in currencies) {
        final id = (c['id'] as num?)?.toInt();
        if (id != null) byId[id] = Map<String, dynamic>.from(c);
      }
      String? symbol;
      if (widget.selectedCurrencyId != null &&
          byId.containsKey(widget.selectedCurrencyId)) {
        final currency = byId[widget.selectedCurrencyId]!;
        symbol =
            currency['symbol']?.toString() ??
            currency['code']?.toString() ??
            AppLocalizations.of(context).invTxRial;
      }
      if (!mounted) return;
      setState(() {
        _currencyById = byId;
        _currencySymbol = symbol;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _currencySymbol = widget.selectedCurrencyId != null ? AppLocalizations.of(context).invTxRial : null;
      });
    }
  }

  String _unitForCurrencyId(int? id, {String? fallback}) {
    fallback ??= AppLocalizations.of(context).invTxRial;
    if (id == null) return fallback;
    final c = _currencyById[id];
    if (c == null) return fallback;
    return currencyUnitLabelFromBusinessCurrencyMap(c, fallback: fallback);
  }

  // مجموع مبالغ تسویه به ارز فاکتور (پرداخت بین‌ارزی از settles_amount استفاده می‌کند)
  num get _totalPaid {
    return widget.transactions.fold<num>(
      0,
      (sum, t) => sum + t.settlesAgainstInvoice,
    );
  }

  // محاسبه مانده فاکتور
  num get _remainingBalance {
    if (widget.invoiceTotal == null) return 0;
    return widget.invoiceTotal! - _totalPaid;
  }

  // محاسبه درصد پرداخت شده
  double get _paidPercentage {
    if (widget.invoiceTotal == null || widget.invoiceTotal == 0) return 0;
    return (_totalPaid / widget.invoiceTotal!) * 100;
  }

  // محاسبه درصد مانده
  double get _remainingPercentage {
    if (widget.invoiceTotal == null || widget.invoiceTotal == 0) return 0;
    return (_remainingBalance / widget.invoiceTotal!) * 100;
  }

  // تعیین رنگ مانده
  Color _getRemainingBalanceColor(ThemeData theme) {
    if (widget.invoiceTotal == null) return theme.colorScheme.onSurface;
    if (_remainingBalance > 0) {
      return theme.colorScheme.error; // قرمز برای مانده مثبت (بدهکار)
    } else if (_remainingBalance < 0) {
      return theme.colorScheme.tertiary; // آبی/سبز برای مانده منفی (بستانکار)
    } else {
      return theme.colorScheme.primary; // سبز برای تسویه کامل
    }
  }

  // بررسی اینکه آیا باید از چیدمان دو ستونه استفاده کنیم
  bool _isDesktop(BuildContext context) {
    final width = MediaQuery.of(context).size.width;
    return width >= 900; // از 900 پیکسل به بالا دو ستونه
  }

  // بررسی اینکه آیا می‌توان تراکنش اضافه کرد
  // اگر invoiceTotal null باشد (مثل حالت دریافت و پرداخت)، همیشه فعال است
  // در غیر این صورت، باید invoiceTotal بیشتر از صفر باشد
  bool get _canAddTransaction {
    if (widget.invoiceTotal == null) {
      return true; // برای حالت دریافت و پرداخت که invoiceTotal ندارند
    }
    return widget.invoiceTotal! > 0;
  }

  /// ماندهٔ مثبت برای پر کردن ردیف خالی (مبلغ صفر) یا باز کردن دیالوگ تراکنش جدید.
  bool get _canFillRemainingBalance {
    if (widget.invoiceTotal == null || widget.invoiceTotal! <= 0) return false;
    return _remainingBalance > 0;
  }

  void _fillRemainingBalance() {
    final total = widget.invoiceTotal;
    if (total == null || total <= 0) return;

    final remainder = total - _totalPaid;
    if (remainder <= 0) {
      if (remainder < 0) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).invTxTransactionsExceedTheInvoiceAmountAdjust,
        );
      } else {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).invTxThereIsNoRemainingAmountTo,
        );
      }
      return;
    }

    final zeroIdx = widget.transactions.indexWhere(
      (t) => t.settlesAgainstInvoice == 0,
    );
    if (zeroIdx >= 0) {
      final t = widget.transactions[zeroIdx];
      final newList = List<InvoiceTransaction>.from(widget.transactions);
      newList[zeroIdx] = t.copyWith(amount: remainder);
      widget.onChanged(newList);
      return;
    }

    _showTransactionDialog(initialAmount: remainder);
  }

  Widget _buildHeaderRow(ThemeData theme) {
    final isDesktop = _isDesktop(context);
    final showFillRemaining =
        widget.invoiceTotal != null && widget.invoiceTotal! > 0;
    final titleStyle = widget.compactMode
        ? theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600)
        : theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold);

    Widget fillRemainingIconButton() {
      if (!showFillRemaining) return const SizedBox.shrink();
      final enabled = _canFillRemainingBalance;
      return IconButton(
        onPressed: enabled ? _fillRemainingBalance : null,
        icon: const Icon(Icons.price_change_outlined),
        tooltip: enabled
            ? AppLocalizations.of(context).invTxFillTheRemainingAmountOnA
            : AppLocalizations.of(context).invTxThereIsNoPositiveRemainingAmount,
        style: IconButton.styleFrom(
          visualDensity: widget.compactMode ? VisualDensity.compact : null,
          foregroundColor: enabled
              ? theme.colorScheme.secondary
              : theme.colorScheme.onSurfaceVariant,
        ),
      );
    }

    return Row(
      children: [
        Icon(
          Icons.receipt_long_outlined,
          color: theme.colorScheme.primary,
          size: widget.compactMode ? 20 : 24,
        ),
        SizedBox(width: widget.compactMode ? 6 : 8),
        Expanded(
          child: Text(
            AppLocalizations.of(context).invTxTransactions,
            style: titleStyle,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
        ),
        fillRemainingIconButton(),
        if (showFillRemaining) const SizedBox(width: 4),
        if (isDesktop)
          ElevatedButton.icon(
            onPressed: _canAddTransaction ? _addTransaction : null,
            icon: const Icon(Icons.add),
            label: Text(AppLocalizations.of(context).invTxAddTransaction),
            style: ElevatedButton.styleFrom(
              backgroundColor: theme.colorScheme.primary,
              foregroundColor: theme.colorScheme.onPrimary,
            ),
          )
        else
          IconButton(
            onPressed: _canAddTransaction ? _addTransaction : null,
            icon: const Icon(Icons.add),
            tooltip: _canAddTransaction
                ? AppLocalizations.of(context).invTxAddTransaction
                : AppLocalizations.of(context).invTxAddItemLinesFirst,
            style: IconButton.styleFrom(
              visualDensity: widget.compactMode ? VisualDensity.compact : null,
              backgroundColor: _canAddTransaction
                  ? theme.colorScheme.primary
                  : theme.colorScheme.surfaceContainerHighest,
              foregroundColor: _canAddTransaction
                  ? theme.colorScheme.onPrimary
                  : theme.colorScheme.onSurfaceVariant,
            ),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDesktop = _isDesktop(context);
    final gap = widget.compactMode ? 10.0 : 16.0;

    if (widget.shrinkWrapBody) {
      return Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildHeaderRow(theme),
          SizedBox(height: gap),
          _buildMobileLayout(theme, shrinkWrap: true),
        ],
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _buildHeaderRow(theme),
        SizedBox(height: gap),

        // محتوای اصلی: دو ستونه در دسکتاپ، یک ستونه در موبایل
        Expanded(
          child: isDesktop
              ? _buildDesktopLayout(theme)
              : _buildMobileLayout(theme),
        ),
      ],
    );
  }

  // چیدمان موبایل: یک ستون
  Widget _buildMobileLayout(ThemeData theme, {bool shrinkWrap = false}) {
    final separatorGap = widget.compactMode ? 8.0 : 12.0;
    final sectionGap = widget.compactMode ? 10.0 : 16.0;
    final listSection = widget.transactions.isEmpty
        ? _buildEmptyState(theme)
        : ListView.separated(
            shrinkWrap: shrinkWrap,
            physics: shrinkWrap ? const NeverScrollableScrollPhysics() : null,
            itemCount: widget.transactions.length,
            separatorBuilder: (context, index) =>
                SizedBox(height: separatorGap),
            itemBuilder: (context, index) {
              final transaction = widget.transactions[index];
              return _buildTransactionCard(transaction, index);
            },
          );

    return Column(
      mainAxisSize: shrinkWrap ? MainAxisSize.min : MainAxisSize.max,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // نمایش مانده فاکتور یا پیام عدم وجود ردیف کالا
        if (widget.invoiceTotal != null && widget.invoiceTotal! > 0) ...[
          _buildBalanceCard(theme),
          SizedBox(height: sectionGap),
        ] else if (widget.invoiceTotal != null &&
            widget.invoiceTotal! == 0) ...[
          _buildNoItemsMessage(theme),
          SizedBox(height: sectionGap),
        ],

        // لیست تراکنش‌ها
        if (shrinkWrap) listSection else Expanded(child: listSection),
      ],
    );
  }

  // چیدمان دسکتاپ: دو ستون
  Widget _buildDesktopLayout(ThemeData theme) {
    final separatorGap = widget.compactMode ? 8.0 : 12.0;
    final sectionGap = widget.compactMode ? 8.0 : 12.0;
    final colGap = widget.compactMode ? 10.0 : 16.0;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // ستون سمت راست: لیست تراکنش‌ها
        Expanded(
          flex: 2,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // هدر لیست تراکنش‌ها
              Row(
                children: [
                  Text(
                    AppLocalizations.of(context).invTxTransactionList,
                    style:
                        (widget.compactMode
                                ? theme.textTheme.titleSmall
                                : theme.textTheme.titleMedium)
                            ?.copyWith(fontWeight: FontWeight.bold),
                  ),
                  const Spacer(),
                  Text(
                    AppLocalizations.of(context).invTxP0Transactions('${widget.transactions.length}'),
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
              SizedBox(height: sectionGap),
              // لیست تراکنش‌ها
              Expanded(
                child: widget.transactions.isEmpty
                    ? _buildEmptyState(theme)
                    : ListView.separated(
                        itemCount: widget.transactions.length,
                        separatorBuilder: (context, index) =>
                            SizedBox(height: separatorGap),
                        itemBuilder: (context, index) {
                          final transaction = widget.transactions[index];
                          return _buildTransactionCard(transaction, index);
                        },
                      ),
              ),
            ],
          ),
        ),

        SizedBox(width: colGap),

        // ستون سمت چپ: کارت مانده فاکتور یا پیام عدم وجود ردیف کالا
        if (widget.invoiceTotal != null && widget.invoiceTotal! > 0)
          Expanded(
            flex: 1,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // هدر کارت مانده
                Text(
                  AppLocalizations.of(context).invTxFinancialSummary,
                  style:
                      (widget.compactMode
                              ? theme.textTheme.titleSmall
                              : theme.textTheme.titleMedium)
                          ?.copyWith(fontWeight: FontWeight.bold),
                ),
                SizedBox(height: sectionGap),
                // کارت مانده (sticky در بالای صفحه)
                Flexible(
                  child: SingleChildScrollView(child: _buildBalanceCard(theme)),
                ),
              ],
            ),
          )
        else if (widget.invoiceTotal != null && widget.invoiceTotal! == 0)
          Expanded(
            flex: 1,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // هدر
                Text(
                  AppLocalizations.of(context).invTxFinancialSummary,
                  style:
                      (widget.compactMode
                              ? theme.textTheme.titleSmall
                              : theme.textTheme.titleMedium)
                          ?.copyWith(fontWeight: FontWeight.bold),
                ),
                SizedBox(height: sectionGap),
                // پیام عدم وجود ردیف کالا
                Flexible(
                  child: SingleChildScrollView(
                    child: _buildNoItemsMessage(theme),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }

  // حالت خالی (بدون تراکنش)
  Widget _buildEmptyState(ThemeData theme) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.receipt_long_outlined,
              size: 48,
              color: theme.colorScheme.outline,
            ),
            const SizedBox(height: 16),
            Text(
              AppLocalizations.of(context).invTxNoTransactionsHaveBeenAdded,
              style: theme.textTheme.titleMedium?.copyWith(
                color: theme.colorScheme.outline,
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(context).invTxTapAddTransactionToAddA,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.outline,
              ),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTransactionCard(InvoiceTransaction transaction, int index) {
    final theme = Theme.of(context);
    final cardPad = widget.compactMode ? 10.0 : 16.0;
    final headerGap = widget.compactMode ? 8.0 : 12.0;
    final iconSize = widget.compactMode ? 18.0 : 20.0;

    return Card(
      child: Padding(
        padding: EdgeInsets.all(cardPad),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // هدر تراکنش
            Row(
              children: [
                Icon(
                  _getTransactionIcon(transaction.type),
                  color: theme.colorScheme.primary,
                  size: iconSize,
                ),
                const SizedBox(width: 8),
                Text(
                  transaction.type.localizedLabel(AppLocalizations.of(context)),
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const Spacer(),
                Text(
                  formatWithThousands(
                    transaction.amount,
                    decimalPlaces: _decimalPlacesForCurrency(
                      transaction.paymentCurrencyId ??
                          widget.selectedCurrencyId,
                    ),
                  ),
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                    color: theme.colorScheme.primary,
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  onPressed: () => _editTransaction(index),
                  icon: const Icon(Icons.edit),
                  tooltip: AppLocalizations.of(context).invTxEdit,
                  visualDensity: widget.compactMode
                      ? VisualDensity.compact
                      : null,
                ),
                IconButton(
                  onPressed: () => _removeTransaction(index),
                  icon: const Icon(Icons.delete),
                  tooltip: AppLocalizations.of(context).invTxDelete,
                  color: theme.colorScheme.error,
                  visualDensity: widget.compactMode
                      ? VisualDensity.compact
                      : null,
                ),
              ],
            ),
            SizedBox(height: headerGap),

            // جزئیات تراکنش
            _buildTransactionDetails(transaction),
          ],
        ),
      ),
    );
  }

  Widget _buildTransactionDetails(InvoiceTransaction transaction) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // نام/عنوان تراکنش
        if (transaction.bankName != null)
          _buildDetailRow(AppLocalizations.of(context).invTxBank2, transaction.bankName!),
        if (transaction.cashRegisterName != null)
          _buildDetailRow(AppLocalizations.of(context).invTxCashRegister2, transaction.cashRegisterName!),
        if (transaction.pettyCashName != null)
          _buildDetailRow(AppLocalizations.of(context).invTxPettyCash2, transaction.pettyCashName!),
        if (transaction.checkNumber != null)
          _buildDetailRow(AppLocalizations.of(context).invTxCheckNumber, transaction.checkNumber!),
        if (transaction.personName != null)
          _buildDetailRow(AppLocalizations.of(context).invTxPerson2, transaction.personName!),
        if (transaction.accountName != null)
          _buildDetailRow(AppLocalizations.of(context).invTxAccount2, transaction.accountName!),

        const SizedBox(height: 8),

        // تاریخ، مبلغ و کارمزد
        Row(
          children: [
            Expanded(
              child: _buildDetailRow(
                AppLocalizations.of(context).invTxDate,
                HesabixDateUtils.formatForDisplay(
                  transaction.transactionDate,
                  widget.calendarController.isJalali == true,
                ),
              ),
            ),
            Expanded(
              child: _buildDetailRow(
                transaction.settlesAmount != null ? AppLocalizations.of(context).invTxPaymentAmount : AppLocalizations.of(context).invTxAmount2,
                transaction.settlesAmount != null
                    ? formatAmountWithCurrencyUnit(
                        transaction.amount,
                        unit: _unitForCurrencyId(
                          transaction.paymentCurrencyId,
                          fallback: '',
                        ),
                        decimalPlaces: _decimalPlacesForCurrency(
                          transaction.paymentCurrencyId,
                        ),
                      )
                    : formatWithThousands(
                        transaction.amount,
                        decimalPlaces: _decimalPlacesForCurrency(
                          widget.selectedCurrencyId,
                        ),
                      ),
              ),
            ),
            if (transaction.commission != null)
              Expanded(
                child: _buildDetailRow(
                  AppLocalizations.of(context).invTxBankFee,
                  formatWithThousands(
                    transaction.commission!,
                    decimalPlaces: _decimalPlacesForCurrency(
                      transaction.paymentCurrencyId ??
                          widget.selectedCurrencyId,
                    ),
                  ),
                ),
              ),
          ],
        ),
        if (transaction.settlesAmount != null) ...[
          const SizedBox(height: 6),
          DecoratedBox(
            decoration: BoxDecoration(
              color: Theme.of(
                context,
              ).colorScheme.secondaryContainer.withValues(alpha: 0.4),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    AppLocalizations.of(context).invTxCrossCurrencySettlement,
                    style: Theme.of(context).textTheme.labelMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    formatCrossCurrencyPaymentDisplay(
                      l10n: AppLocalizations.of(context),
                      settlesAmount: transaction.settlesAmount,
                      invoiceCurrencyUnit: _currencySymbol ?? AppLocalizations.of(context).invTxInvoiceCurrency,
                      paymentAmount: transaction.amount,
                      paymentCurrencyUnit: _unitForCurrencyId(
                        transaction.paymentCurrencyId,
                        fallback: AppLocalizations.of(context).invTxPaymentCurrency,
                      ),
                      fxRate: transaction.fxRate,
                      settlesDecimalPlaces: _invoiceDecimalPlaces,
                      paymentDecimalPlaces: _decimalPlacesForCurrency(
                        transaction.paymentCurrencyId,
                      ),
                      rateDisplayUnit: widget
                          .authStore
                          ?.currentBusiness
                          ?.fxRevaluationPolicy?['rate_display_unit']
                          ?.toString(),
                      baseCurrencyCode: widget
                          .authStore
                          ?.currentBusiness
                          ?.defaultCurrency
                          ?.code,
                    ),
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],

        // توضیحات
        if (transaction.description != null &&
            transaction.description!.isNotEmpty) ...[
          const SizedBox(height: 8),
          _buildDetailRow(AppLocalizations.of(context).invTxNotes, transaction.description!),
        ],
      ],
    );
  }

  Widget _buildDetailRow(String label, String value) {
    final theme = Theme.of(context);

    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 80,
            child: Text(
              label,
              style: theme.textTheme.bodyMedium?.copyWith(
                fontWeight: FontWeight.w500,
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ),
          Expanded(child: Text(value, style: theme.textTheme.bodyMedium)),
        ],
      ),
    );
  }

  IconData _getTransactionIcon(TransactionType type) {
    switch (type) {
      case TransactionType.bank:
        return Icons.account_balance;
      case TransactionType.cashRegister:
        return Icons.point_of_sale;
      case TransactionType.pettyCash:
        return Icons.wallet;
      case TransactionType.check:
        return Icons.receipt;
      case TransactionType.checkExpense:
        return Icons.receipt_long;
      case TransactionType.person:
        return Icons.person;
      case TransactionType.account:
        return Icons.account_balance_wallet;
    }
  }

  void _addTransaction() {
    _showTransactionDialog();
  }

  void _editTransaction(int index) {
    _showTransactionDialog(
      transaction: widget.transactions[index],
      index: index,
    );
  }

  void _removeTransaction(int index) {
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).invTxDeleteTransaction),
        content: Text(AppLocalizations.of(context).invTxDeleteThisTransaction),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(AppLocalizations.of(context).invTxCancel),
          ),
          TextButton(
            onPressed: () {
              Navigator.pop(context);
              _removeTransactionAt(index);
            },
            child: Text(AppLocalizations.of(context).invTxDelete),
          ),
        ],
      ),
    );
  }

  void _removeTransactionAt(int index) {
    final newTransactions = List<InvoiceTransaction>.from(widget.transactions);
    newTransactions.removeAt(index);
    widget.onChanged(newTransactions);
  }

  List<TransactionType> _availableTransactionTypesForInvoice() {
    final showCheckExpense =
        widget.invoiceType == InvoiceType.purchase ||
        widget.invoiceType == InvoiceType.salesReturn;
    final all = TransactionType.allTypes;
    if (showCheckExpense) return all;
    return all.where((t) => t != TransactionType.checkExpense).toList();
  }

  Future<void> _showTransactionDialog({
    InvoiceTransaction? transaction,
    int? index,
    num? initialAmount,
  }) async {
    TransactionType? initialTransactionType;
    if (transaction == null) {
      initialTransactionType =
          await InvoiceTransactionPreferences.resolveInitialTransactionType(
            widget.businessId,
            _availableTransactionTypesForInvoice(),
          );
      if (!mounted) return;
    }

    showDialog(
      context: context,
      builder: (context) => TransactionDialog(
        transaction: transaction,
        initialAmount: initialAmount,
        initialTransactionType: initialTransactionType,
        businessId: widget.businessId,
        calendarController: widget.calendarController,
        invoiceType: widget.invoiceType,
        selectedCurrencyId: widget.selectedCurrencyId,
        currencyUnit: _currencySymbol ?? AppLocalizations.of(context).invTxRial,
        checkPickerMode: widget.checkPickerMode,
        authStore: widget.authStore,
        invoiceFxRate: widget.invoiceFxRate,
        onSave: (newTransaction) {
          if (index != null) {
            // ویرایش تراکنش موجود
            final newTransactions = List<InvoiceTransaction>.from(
              widget.transactions,
            );
            newTransactions[index] = newTransaction;
            widget.onChanged(newTransactions);
          } else {
            // افزودن تراکنش جدید
            final newTransactions = List<InvoiceTransaction>.from(
              widget.transactions,
            );
            newTransactions.add(newTransaction);
            widget.onChanged(newTransactions);
          }
        },
      ),
    );
  }

  Widget _buildBalanceCard(ThemeData theme) {
    final remainingColor = _getRemainingBalanceColor(theme);
    final isFullyPaid = _remainingBalance == 0;
    final isOverPaid = _remainingBalance < 0;
    final hasRemaining = _remainingBalance > 0;
    final isDesktop = _isDesktop(context);

    return Card(
      color: hasRemaining
          ? theme.colorScheme.errorContainer.withOpacity(0.3)
          : isOverPaid
          ? theme.colorScheme.tertiaryContainer.withOpacity(0.3)
          : theme.colorScheme.primaryContainer.withOpacity(0.3),
      child: Padding(
        padding: EdgeInsets.all(isDesktop ? 20 : 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: isDesktop ? MainAxisSize.min : MainAxisSize.max,
          children: [
            Row(
              children: [
                Icon(
                  hasRemaining
                      ? Icons.warning_amber_rounded
                      : isOverPaid
                      ? Icons.info_outline
                      : Icons.check_circle_outline,
                  color: remainingColor,
                  size: isDesktop ? 28 : 24,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    AppLocalizations.of(context).invTxInvoiceRemaining,
                    style: isDesktop
                        ? theme.textTheme.titleLarge?.copyWith(
                            fontWeight: FontWeight.bold,
                          )
                        : theme.textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.bold,
                          ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 20),
            // یک ستون تمام‌عرض در موبایل و دسکتاپ (جلوگیری از فشردگی و به‌هم‌ریختگی)
            _buildBalanceRow(
              theme,
              AppLocalizations.of(context).invTxInvoiceTotal,
              formatWithThousands(
                widget.invoiceTotal!,
                decimalPlaces: _invoiceDecimalPlaces,
              ),
              theme.colorScheme.onSurface,
              isDesktop: isDesktop,
            ),
            SizedBox(height: isDesktop ? 16 : 12),
            _buildBalanceRow(
              theme,
              AppLocalizations.of(context).invTxTransactionsTotal,
              formatWithThousands(
                _totalPaid,
                decimalPlaces: _invoiceDecimalPlaces,
              ),
              theme.colorScheme.onSurface,
              isDesktop: isDesktop,
            ),
            SizedBox(height: isDesktop ? 16 : 12),
            Divider(color: theme.colorScheme.outline.withOpacity(0.2)),
            SizedBox(height: isDesktop ? 16 : 12),
            _buildBalanceRow(
              theme,
              AppLocalizations.of(context).invTxInvoiceBalance,
              formatWithThousands(
                _remainingBalance,
                decimalPlaces: _invoiceDecimalPlaces,
              ),
              remainingColor,
              isBold: true,
              isDesktop: isDesktop,
            ),
            SizedBox(height: isDesktop ? 12 : 8),
            _buildBalanceRow(
              theme,
              AppLocalizations.of(context).invTxBalancePercent,
              '${_remainingPercentage.toStringAsFixed(1)}%',
              remainingColor,
              isBold: true,
              isDesktop: isDesktop,
              showCurrency: false,
            ),
            SizedBox(height: isDesktop ? 12 : 8),
            _buildBalanceRow(
              theme,
              AppLocalizations.of(context).invTxPaidPercent,
              '${_paidPercentage.toStringAsFixed(1)}%',
              theme.colorScheme.onSurface,
              isDesktop: isDesktop,
              showCurrency: false,
            ),
            // هشدار در صورت مانده مثبت
            if (hasRemaining) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: theme.colorScheme.errorContainer.withOpacity(0.5),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: theme.colorScheme.error, width: 1),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.warning_amber_rounded,
                      color: theme.colorScheme.error,
                      size: 20,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).invTxTheInvoiceIsNotFullySettled('${formatWithThousands(_remainingBalance, decimalPlaces: _invoiceDecimalPlaces)}', '${_currencySymbol ?? AppLocalizations.of(context).invTxRial}'),
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.error,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            // اطلاع در صورت پرداخت اضافی
            if (isOverPaid) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: theme.colorScheme.tertiaryContainer.withOpacity(0.5),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: theme.colorScheme.tertiary,
                    width: 1,
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.info_outline,
                      color: theme.colorScheme.tertiary,
                      size: 20,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).invTxPaidAmountExceedsTheInvoiceOverpayment('${formatWithThousands(-_remainingBalance, decimalPlaces: _invoiceDecimalPlaces)}', '${_currencySymbol ?? AppLocalizations.of(context).invTxRial}'),
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.tertiary,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            // پیام تسویه کامل
            if (isFullyPaid) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: theme.colorScheme.primaryContainer.withOpacity(0.5),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: theme.colorScheme.primary,
                    width: 1,
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.check_circle_outline,
                      color: theme.colorScheme.primary,
                      size: 20,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).invTxTheInvoiceIsFullySettled,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.primary,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildBalanceRow(
    ThemeData theme,
    String label,
    String value,
    Color valueColor, {
    bool isBold = false,
    bool isDesktop = false,
    bool showCurrency = true,
  }) {
    final displayValue = showCurrency && _currencySymbol != null
        ? '$value $_currencySymbol'
        : value;

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: isDesktop ? 150 : 130,
          child: Text(
            label,
            style:
                (isDesktop
                        ? theme.textTheme.bodyLarge
                        : theme.textTheme.bodyMedium)
                    ?.copyWith(
                      fontWeight: FontWeight.w500,
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
          ),
        ),
        Expanded(
          child: Text(
            displayValue,
            style:
                (isDesktop
                        ? theme.textTheme.bodyLarge
                        : theme.textTheme.bodyMedium)
                    ?.copyWith(
                      fontWeight: isBold ? FontWeight.bold : FontWeight.normal,
                      color: valueColor,
                      fontSize: isDesktop && isBold ? 18 : null,
                    ),
            textAlign: TextAlign.start,
          ),
        ),
      ],
    );
  }

  // پیام عدم وجود ردیف کالا یا مبلغ صفر
  Widget _buildNoItemsMessage(ThemeData theme) {
    final isDesktop = _isDesktop(context);

    return Card(
      color: theme.colorScheme.surfaceContainerHighest.withOpacity(0.5),
      child: Padding(
        padding: EdgeInsets.all(isDesktop ? 24 : 20),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.inventory_2_outlined,
              size: isDesktop ? 64 : 48,
              color: theme.colorScheme.outline,
            ),
            const SizedBox(height: 16),
            Text(
              AppLocalizations.of(context).invTxInvoiceHasNoItemLines,
              style:
                  (isDesktop
                          ? theme.textTheme.titleLarge
                          : theme.textTheme.titleMedium)
                      ?.copyWith(
                        fontWeight: FontWeight.bold,
                        color: theme.colorScheme.onSurface,
                      ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(context).invTxToAddATransactionFirstAdd,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: theme.colorScheme.primaryContainer.withOpacity(0.3),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(
                  color: theme.colorScheme.primary.withOpacity(0.3),
                  width: 1,
                ),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(
                    Icons.info_outline,
                    color: theme.colorScheme.primary,
                    size: 20,
                  ),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      AppLocalizations.of(context).invTxTheInvoiceTotalMustBeGreater,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.primary,
                      ),
                      textAlign: TextAlign.center,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class TransactionDialog extends StatefulWidget {
  final InvoiceTransaction? transaction;

  /// هنگام افزودن تراکنش جدید، مقدار اولیهٔ فیلد مبلغ (مثلاً ماندهٔ فاکتور).
  final num? initialAmount;

  /// نوع تراکنش پیش‌فرض (قبل از باز شدن دیالوگ resolve شده تا setState میانی فوکوس را نگیرد).
  final TransactionType? initialTransactionType;
  final int businessId;
  final CalendarController calendarController;
  final ValueChanged<InvoiceTransaction> onSave;
  final InvoiceType invoiceType;
  final int? selectedCurrencyId;

  /// واحد پول برای suffix فیلد مبلغ و متن tooltip (مثلاً ریال یا نماد ارز).
  final String currencyUnit;
  final CheckPickerMode checkPickerMode;
  final AuthStore? authStore;

  /// نرخ تسعیر فاکتور برای پیش‌فرض fx_rate.
  final num? invoiceFxRate;

  TransactionDialog({
    super.key,
    this.transaction,
    this.initialAmount,
    this.initialTransactionType,
    required this.businessId,
    required this.calendarController,
    required this.invoiceType,
    this.selectedCurrencyId,
    this.currencyUnit = '',
    required this.onSave,
    this.checkPickerMode = CheckPickerMode.any,
    this.authStore,
    this.invoiceFxRate,
  });

  @override
  State<TransactionDialog> createState() => _TransactionDialogState();
}

class _TransactionDialogState extends State<TransactionDialog> {
  final _formKey = GlobalKey<FormState>();
  final _uuid = const Uuid();

  late TransactionType _selectedType;
  DateTime _transactionDate = DateTime.now();
  final _amountController = TextEditingController();
  final _commissionController = TextEditingController();
  final _descriptionController = TextEditingController();
  final _settlesAmountController = TextEditingController();
  final _fxRateController = TextEditingController();

  /// اگر کاربر مبلغ پرداخت را دستی عوض کرده، همگام خودکار بازنویسی نکند.
  bool _paymentAmountManuallyEdited = false;
  bool _syncingPaymentAmount = false;
  bool _syncingSettlesAmount = false;

  /// کاربر نرخ را دستی عوض کرده؛ resolve خودکار بازنویسی نکند.
  bool _fxRateManuallyEdited = false;
  bool _syncingFxRate = false;
  bool _fxRateLoading = false;
  bool _fxRateRefreshing = false;
  String? _fxRateSourceHint;

  /// نرخ‌های resolve‌شده به پایه (برای محاسبه صحیح فرعی↔فرعی).
  double? _resolvedSettleRateToBase;
  double? _resolvedPayRateToBase;

  // سرویس‌ها
  final BankAccountService _bankService = BankAccountService();
  final CashRegisterService _cashRegisterService = CashRegisterService();
  final PettyCashService _pettyCashService = PettyCashService();
  final PersonService _personService = PersonService();
  final AccountService _accountService = AccountService();
  final ApiClient _apiClient = ApiClient();
  late final CurrencyService _currencyService = CurrencyService(_apiClient);
  late final BusinessCurrencyRateService _rateService =
      BusinessCurrencyRateService(_apiClient);
  late final BusinessFxGlobalRateService _globalFxService =
      BusinessFxGlobalRateService(_apiClient);

  // فیلدهای خاص هر نوع تراکنش
  String? _selectedBankId;
  String? _selectedCashRegisterId;
  String? _selectedPettyCashId;
  String? _selectedCheckId;
  int? _selectedCheckCurrencyId;
  String? _selectedCheckNumber;
  String? _selectedPersonId;
  AccountTreeNode? _selectedAccount;
  Map<String, dynamic>? _selectedDetail;
  int? _selectedPaymentCurrencyId;
  String? _paymentCurrencyUnit;

  // لیست‌های داده
  List<Map<String, dynamic>> _banks = [];
  List<Map<String, dynamic>> _cashRegisters = [];
  List<Map<String, dynamic>> _pettyCashList = [];
  List<Map<String, dynamic>> _persons = [];
  Map<int, Map<String, dynamic>> _currencyById = {};

  bool get _isMultiCurrency => widget.authStore?.isMultiCurrency ?? false;

  int? get _baseCurrencyId =>
      widget.authStore?.currentBusiness?.defaultCurrency?.id;

  bool get _isCrossCurrencyPayment {
    final inv = widget.selectedCurrencyId;
    final pay = _selectedPaymentCurrencyId;
    if (inv == null || pay == null) return false;
    return inv != pay;
  }

  int _decimalPlacesForCurrency(int? currencyId, {int fallback = 8}) =>
      _moneyDecimalPlacesForCurrency(
        _currencyById,
        currencyId,
        fallback: fallback,
      );

  int get _invoiceDecimalPlaces =>
      _decimalPlacesForCurrency(widget.selectedCurrencyId);

  int get _paymentDecimalPlaces => _decimalPlacesForCurrency(
    _selectedPaymentCurrencyId ?? widget.selectedCurrencyId,
  );

  void _formatLoadedAmountFields() {
    final transaction = widget.transaction;
    _syncingPaymentAmount = true;
    _syncingSettlesAmount = true;
    if (transaction != null) {
      _amountController.text = formatWithThousands(
        transaction.amount,
        decimalPlaces: _decimalPlacesForCurrency(
          transaction.paymentCurrencyId ?? widget.selectedCurrencyId,
        ),
      );
      if (transaction.commission != null) {
        _commissionController.text = formatWithThousands(
          transaction.commission!,
          decimalPlaces: _decimalPlacesForCurrency(
            transaction.paymentCurrencyId ?? widget.selectedCurrencyId,
          ),
        );
      }
      if (transaction.settlesAmount != null) {
        _settlesAmountController.text = formatWithThousands(
          transaction.settlesAmount!,
          decimalPlaces: _invoiceDecimalPlaces,
        );
      }
    } else if (widget.initialAmount != null) {
      if (_amountController.text.trim().isNotEmpty &&
          !_paymentAmountManuallyEdited) {
        _amountController.text = formatWithThousands(
          widget.initialAmount!,
          decimalPlaces: _paymentDecimalPlaces,
        );
      }
      if (_settlesAmountController.text.trim().isNotEmpty) {
        _settlesAmountController.text = formatWithThousands(
          widget.initialAmount!,
          decimalPlaces: _invoiceDecimalPlaces,
        );
      }
    }
    _syncingSettlesAmount = false;
    _syncingPaymentAmount = false;
  }

  @override
  void initState() {
    super.initState();
    _selectedType =
        widget.transaction?.type ??
        widget.initialTransactionType ??
        TransactionType.bank;
    _transactionDate = widget.transaction?.transactionDate ?? DateTime.now();
    if (widget.transaction != null) {
      // Until currency precision loads, preserve the full value in the edit field.
      _amountController.text = widget.transaction!.amount.toString();
      _paymentAmountManuallyEdited = true;
    } else {
      _amountController.text = '';
    }
    _commissionController.text = widget.transaction?.commission != null
        ? widget.transaction!.commission!.toString()
        : '';
    _descriptionController.text = widget.transaction?.description ?? '';
    if (widget.transaction?.settlesAmount != null) {
      _settlesAmountController.text = formatWithThousands(
        widget.transaction!.settlesAmount!,
        decimalPlaces: 8,
      );
    }
    if (widget.initialAmount != null && widget.transaction == null) {
      _applyInitialAmountPrefill();
    }
    if (widget.transaction?.fxRate != null) {
      _fxRateController.text = formatFxRateForDisplay(
        widget.transaction!.fxRate,
      );
      _fxRateManuallyEdited = true;
      _fxRateSourceHint = AppLocalizations.of(context).invTxRateStoredOnTheTransaction;
    } else if (widget.invoiceFxRate != null) {
      _fxRateController.text = formatFxRateForDisplay(widget.invoiceFxRate);
      _fxRateSourceHint = AppLocalizations.of(context).invTxDocumentExchangeRate;
    }

    _settlesAmountController.addListener(_onSettlesOrRateChanged);
    _fxRateController.addListener(_onFxRateEdited);
    _amountController.addListener(_onAmountEdited);

    // تنظیم فیلدهای خاص
    _selectedBankId = widget.transaction?.bankId;
    _selectedCashRegisterId = widget.transaction?.cashRegisterId;
    _selectedPettyCashId = widget.transaction?.pettyCashId;
    _selectedCheckId = widget.transaction?.checkId;
    _selectedCheckNumber = widget.transaction?.checkNumber;
    _selectedPersonId = widget.transaction?.personId;
    _selectedPaymentCurrencyId = widget.transaction?.paymentCurrencyId;
    if (widget.transaction?.detailId != null &&
        widget.transaction?.detailType != null) {
      final key = _detailIdKey(widget.transaction!.detailType!);
      if (key != null) {
        _selectedDetail = {
          key:
              int.tryParse(widget.transaction!.detailId!) ??
              widget.transaction!.detailId,
          if (widget.transaction!.detailName != null)
            'detail_name': widget.transaction!.detailName,
        };
      }
    }

    // اگر حساب انتخاب شده است، باید آن را از API دریافت کنیم
    if (widget.transaction?.accountId != null) {
      _loadSelectedAccount();
    }

    // لود کردن داده‌ها از دیتابیس
    _loadData();
  }

  Future<void> _loadSelectedAccount() async {
    try {
      final response = await _accountService.getAccountsTree(
        businessId: widget.businessId,
      );
      final items =
          (response['items'] as List<dynamic>?)
              ?.map(
                (item) =>
                    AccountTreeNode.fromJson(item as Map<String, dynamic>),
              )
              .toList() ??
          [];

      // جستجو برای پیدا کردن حساب انتخاب شده
      final accountId = int.tryParse(widget.transaction?.accountId ?? '');
      if (accountId != null) {
        for (final account in items) {
          final foundAccount = account.getAllAccounts().firstWhere(
            (acc) => acc.id == accountId,
            orElse: () => throw StateError('Account not found'),
          );
          if (foundAccount.id == accountId) {
            setState(() {
              _selectedAccount = foundAccount;
            });
            break;
          }
        }
      }
    } catch (e, stackTrace) {
      if (mounted) {
        debugPrint('Failed to load selected account: $e');
        debugPrint('$stackTrace');
      }
    }
  }

  Future<void> _loadData() async {
    try {
      try {
        final currencies = await _currencyService.listBusinessCurrencies(
          businessId: widget.businessId,
        );
        final map = <int, Map<String, dynamic>>{};
        for (final c in currencies) {
          final id = (c['id'] as num?)?.toInt();
          if (id != null) map[id] = c;
        }
        _currencyById = map;
        _formatLoadedAmountFields();
      } catch (_) {}

      // لود کردن بانک‌ها
      final bankResponse = await _bankService.list(
        businessId: widget.businessId,
        queryInfo: {'take': 100, 'skip': 0},
      );
      _banks =
          (bankResponse['items'] as List<dynamic>?)
              ?.cast<Map<String, dynamic>>() ??
          [];

      // لود کردن صندوق‌ها
      final cashRegisterResponse = await _cashRegisterService.list(
        businessId: widget.businessId,
        queryInfo: {'take': 100, 'skip': 0},
      );
      _cashRegisters =
          (cashRegisterResponse['items'] as List<dynamic>?)
              ?.cast<Map<String, dynamic>>() ??
          [];

      // لود کردن تنخواهگردان‌ها
      final pettyCashResponse = await _pettyCashService.list(
        businessId: widget.businessId,
        queryInfo: {'take': 100, 'skip': 0},
      );
      _pettyCashList =
          (pettyCashResponse['items'] as List<dynamic>?)
              ?.cast<Map<String, dynamic>>() ??
          [];

      // لود کردن اشخاص
      final personResponse = await _personService.getPersons(
        businessId: widget.businessId,
        limit: 100,
      );
      _persons =
          (personResponse['items'] as List<dynamic>?)
              ?.cast<Map<String, dynamic>>() ??
          [];

      if (mounted) {
        setState(() {
          _syncPaymentCurrencyFromSelection();
        });
      }
    } catch (e) {
      // در صورت خطا، لیست‌ها خالی باقی می‌مانند
    }
  }

  /// پر کردن ماندهٔ فاکتور در فیلدهای مناسب با توجه به تک‌/چندارزی بودن.
  void _applyInitialAmountPrefill() {
    final initial = widget.initialAmount;
    if (initial == null || widget.transaction != null) return;

    if (_settlesAmountController.text.trim().isEmpty) {
      _settlesAmountController.text = formatWithThousands(
        initial,
        decimalPlaces: _invoiceDecimalPlaces,
      );
    }

    if (!_isMultiCurrency) {
      if (_amountController.text.trim().isEmpty) {
        _amountController.text = formatWithThousands(
          initial,
          decimalPlaces: _paymentDecimalPlaces,
        );
      }
      return;
    }

    if (!_isCrossCurrencyPayment) {
      if (_amountController.text.trim().isEmpty &&
          !_paymentAmountManuallyEdited) {
        _amountController.text = formatWithThousands(
          initial,
          decimalPlaces: _paymentDecimalPlaces,
        );
      }
      return;
    }
  }

  void _onAmountEdited() {
    if (_syncingPaymentAmount) return;
    _paymentAmountManuallyEdited = true;
  }

  void _onFxRateEdited() {
    if (_syncingFxRate) return;
    _fxRateManuallyEdited = true;
    _fxRateSourceHint = AppLocalizations.of(context).invTxManualRate;
    _onSettlesOrRateChanged();
  }

  void _onSettlesOrRateChanged() {
    if (_syncingSettlesAmount) return;
    if (!_isCrossCurrencyPayment) return;
    if (_paymentAmountManuallyEdited) return;
    _recalcPaymentAmountFromSettles(force: false);
  }

  double? _parseMoneyField(String raw) {
    final t = raw.replaceAll(',', '').trim();
    if (t.isEmpty) return null;
    return double.tryParse(t);
  }

  bool get _paymentIsBase {
    final base = _baseCurrencyId;
    final pay = _selectedPaymentCurrencyId;
    return base != null && pay != null && pay == base;
  }

  bool get _settleIsBase {
    final base = _baseCurrencyId;
    final inv = widget.selectedCurrencyId;
    return base != null && inv != null && inv == base;
  }

  String get _fxRateHelperText {
    if (_paymentIsBase) {
      return AppLocalizations.of(context).invTx1InvoiceCurrencyUnitRateBase;
    }
    if (_settleIsBase) {
      return AppLocalizations.of(context).invTx1PaymentAccountCurrencyUnitRate;
    }
    return AppLocalizations.of(context).invTxCrossRate1InvoiceCurrencyUnit;
  }

  /// مبلغ پرداخت مورد انتظار مطابق بک‌اند: تسویه × (نرخ‌تسویه / نرخ‌پرداخت).
  double? _expectedPaymentAmount() {
    final settles = _parseMoneyField(_settlesAmountController.text);
    if (settles == null || settles <= 0) return null;

    final rate = _parseMoneyField(_fxRateController.text);
    if (rate != null && rate > 0) {
      if (_paymentIsBase) return settles * rate;
      if (_settleIsBase) return settles / rate;
      // فرعی↔فرعی: فیلد نرخ = متقاطع
      return settles * rate;
    }

    final rSettle = _resolvedSettleRateToBase;
    final rPay = _resolvedPayRateToBase;
    if (rSettle != null && rPay != null && rSettle > 0 && rPay > 0) {
      return settles * rSettle / rPay;
    }
    return null;
  }

  void _recalcPaymentAmountFromSettles({bool force = false}) {
    if (!_isCrossCurrencyPayment) return;
    if (!force && _paymentAmountManuallyEdited) return;
    final expected = _expectedPaymentAmount();
    if (expected == null) return;
    _syncingPaymentAmount = true;
    _amountController.text = formatWithThousands(
      expected,
      decimalPlaces: _paymentDecimalPlaces,
    );
    _syncingPaymentAmount = false;
    if (force) _paymentAmountManuallyEdited = false;
    if (mounted) setState(() {});
  }

  String _asOfIso() {
    final d = _transactionDate.toUtc();
    return d.toIso8601String();
  }

  Future<double?> _resolveRateToBase(int currencyId) async {
    final base = _baseCurrencyId;
    if (base != null && currencyId == base) return 1.0;
    try {
      final out = await _rateService.resolve(
        businessId: widget.businessId,
        currencyId: currencyId,
        asOfIso: _asOfIso(),
      );
      final r = out['rate'];
      if (r == null) return null;
      return double.tryParse(r.toString().replaceAll(',', ''));
    } catch (_) {
      return null;
    }
  }

  /// پر کردن نرخ از آخرین سند تسعیر (resolve دفتر نرخ).
  Future<void> _loadFxRateFromLedger({bool force = false}) async {
    if (!_isCrossCurrencyPayment) return;
    if (!force &&
        _fxRateManuallyEdited &&
        _fxRateController.text.trim().isNotEmpty) {
      return;
    }
    if (!force &&
        widget.transaction?.fxRate != null &&
        _fxRateController.text.trim().isNotEmpty) {
      return;
    }

    final inv = widget.selectedCurrencyId;
    final pay = _selectedPaymentCurrencyId;
    if (inv == null || pay == null) return;

    if (mounted) setState(() => _fxRateLoading = true);
    try {
      final rSettle = await _resolveRateToBase(inv);
      final rPay = await _resolveRateToBase(pay);
      if (!mounted) return;

      _resolvedSettleRateToBase = rSettle;
      _resolvedPayRateToBase = rPay;

      double? displayRate;
      String? hint;
      if (rSettle != null && rPay != null && rSettle > 0 && rPay > 0) {
        if (_paymentIsBase) {
          displayRate = rSettle;
          hint = AppLocalizations.of(context).invTxFromTheLatestInvoiceCurrencyExchange;
        } else if (_settleIsBase) {
          displayRate = rPay;
          hint = AppLocalizations.of(context).invTxFromTheLatestPaymentAccountExchange;
        } else {
          displayRate = rSettle / rPay;
          hint = AppLocalizations.of(context).invTxCrossRateFromTheLatestExchange;
        }
      } else if (widget.invoiceFxRate != null) {
        displayRate = widget.invoiceFxRate!.toDouble();
        hint = AppLocalizations.of(context).invTxDocumentExchangeRateNoLedgerRate;
      }

      if (displayRate != null && displayRate > 0) {
        _syncingFxRate = true;
        _fxRateController.text = formatFxRateForDisplay(displayRate);
        _syncingFxRate = false;
        if (force) _fxRateManuallyEdited = false;
        _fxRateSourceHint = hint;
      } else if (_fxRateController.text.trim().isEmpty) {
        _fxRateSourceHint =
            AppLocalizations.of(context).invTxNoRateInTheExchangeLedger;
      }

      _recalcPaymentAmountFromSettles(
        force: force || !_paymentAmountManuallyEdited,
      );
    } finally {
      if (mounted) setState(() => _fxRateLoading = false);
    }
  }

  /// گرفتن آخرین نرخ از اسنپ‌شات مرکزی، ثبت در دفتر تسعیر، و اعمال در فیلد.
  Future<void> _refreshFxRateFromGlobal() async {
    if (!_isCrossCurrencyPayment) return;
    final canAdd =
        widget.authStore?.hasBusinessPermission(
          'currency_revaluation',
          'add',
        ) ??
        false;
    if (!canAdd) {
      if (mounted) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxYouDoNotHavePermissionTo);
      }
      return;
    }

    final inv = widget.selectedCurrencyId;
    final pay = _selectedPaymentCurrencyId;
    final base = _baseCurrencyId;
    if (inv == null || pay == null || base == null) return;

    final foreignIds = <int>{};
    if (inv != base) foreignIds.add(inv);
    if (pay != base) foreignIds.add(pay);
    if (foreignIds.isEmpty) return;

    if (mounted) setState(() => _fxRateRefreshing = true);
    try {
      final latest = await _globalFxService.latest(
        businessId: widget.businessId,
      );
      final globalItems = (latest['items'] as List? ?? const [])
          .map((e) => Map<String, dynamic>.from(e as Map))
          .toList();
      if (globalItems.isEmpty) {
        if (!mounted) return;
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).invTxTheCentralSnapshotIsEmptyFetch,
        );
        return;
      }

      if (latest['stale'] == true && mounted) {
        final age = latest['max_age_hours'];
        final cont = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Text(AppLocalizations.of(context).invTxStaleSnapshot),
            content: Text(
              AppLocalizations.of(context).invTxTheLastCentralFetchWasAbout('${age ?? '—'}'),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: Text(AppLocalizations.of(context).invTxCancel),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: Text(AppLocalizations.of(context).invTxContinue),
              ),
            ],
          ),
        );
        if (cont != true) return;
      }

      final applyItems = <Map<String, dynamic>>[];
      for (final g in globalItems) {
        final cid = (g['business_currency_id'] as num?)?.toInt();
        if (cid == null || !foreignIds.contains(cid)) continue;
        applyItems.add({'currency_id': cid, 'symbol': g['symbol']});
      }
      if (applyItems.isEmpty) {
        if (!mounted) return;
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).invTxTheCentralSnapshotHasNoRate,
        );
        return;
      }

      await _globalFxService.applyFromGlobal(
        businessId: widget.businessId,
        items: applyItems,
        note: AppLocalizations.of(context).invTxFromTheReceiptPaymentTransactionDialog,
      );

      _fxRateManuallyEdited = false;
      await _loadFxRateFromLedger(force: true);
      if (!mounted) return;
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).invTxTheRateFromTheCentralSnapshot,
      );
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    } finally {
      if (mounted) setState(() => _fxRateRefreshing = false);
    }
  }

  void _setPaymentCurrency(int? currencyId) {
    final wasCross = _isCrossCurrencyPayment;
    final prevPay = _selectedPaymentCurrencyId;
    _selectedPaymentCurrencyId = currencyId;
    if (currencyId != null && _currencyById.containsKey(currencyId)) {
      final c = _currencyById[currencyId]!;
      _paymentCurrencyUnit =
          c['symbol']?.toString() ??
          c['code']?.toString() ??
          widget.currencyUnit;
    } else {
      _paymentCurrencyUnit = null;
    }
    if (_isCrossCurrencyPayment) {
      _applyInitialAmountPrefill();
      // ورود به حالت بین‌ارزی یا تغییر ارز حساب → مبلغ پرداخت را از تسویه×نرخ بساز
      final shouldForce =
          !wasCross || prevPay != currencyId || !_paymentAmountManuallyEdited;
      final enteredCross = !wasCross || prevPay != currencyId;
      if (enteredCross) {
        // نرخ را از دفتر تسعیر بگیر (مگر ویرایش دستی قبلی روی همین تراکنش)
        _loadFxRateFromLedger(force: widget.transaction == null);
      } else if (_fxRateController.text.trim().isEmpty &&
          widget.invoiceFxRate != null) {
        _syncingFxRate = true;
        _fxRateController.text = formatFxRateForDisplay(widget.invoiceFxRate);
        _syncingFxRate = false;
      }
      _recalcPaymentAmountFromSettles(
        force: shouldForce || _amountController.text.trim().isEmpty,
      );
    } else {
      _applyInitialAmountPrefill();
    }
  }

  void _syncPaymentCurrencyFromSelection() {
    switch (_selectedType) {
      case TransactionType.bank:
        if (_selectedBankId != null) {
          final bank = _banks.firstWhere(
            (b) => b['id']?.toString() == _selectedBankId,
            orElse: () => <String, dynamic>{},
          );
          _setPaymentCurrency(
            int.tryParse('${bank['currency_id'] ?? bank['currencyId'] ?? ''}'),
          );
        }
        break;
      case TransactionType.cashRegister:
        if (_selectedCashRegisterId != null) {
          final cr = _cashRegisters.firstWhere(
            (c) => c['id']?.toString() == _selectedCashRegisterId,
            orElse: () => <String, dynamic>{},
          );
          _setPaymentCurrency(
            int.tryParse('${cr['currency_id'] ?? cr['currencyId'] ?? ''}'),
          );
        }
        break;
      case TransactionType.pettyCash:
        if (_selectedPettyCashId != null) {
          final pc = _pettyCashList.firstWhere(
            (p) => p['id']?.toString() == _selectedPettyCashId,
            orElse: () => <String, dynamic>{},
          );
          _setPaymentCurrency(
            int.tryParse('${pc['currency_id'] ?? pc['currencyId'] ?? ''}'),
          );
        }
        break;
      case TransactionType.check:
      case TransactionType.checkExpense:
        _setPaymentCurrency(_selectedCheckCurrencyId);
        break;
      default:
        break;
    }
  }

  @override
  void dispose() {
    _settlesAmountController.removeListener(_onSettlesOrRateChanged);
    _fxRateController.removeListener(_onFxRateEdited);
    _amountController.removeListener(_onAmountEdited);
    _amountController.dispose();
    _commissionController.dispose();
    _descriptionController.dispose();
    _settlesAmountController.dispose();
    _fxRateController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Dialog(
      child: Container(
        width: 600,
        constraints: const BoxConstraints(maxHeight: 680),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            // هدر
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: theme.colorScheme.primary,
                borderRadius: const BorderRadius.only(
                  topLeft: Radius.circular(12),
                  topRight: Radius.circular(12),
                ),
              ),
              child: Row(
                children: [
                  Icon(
                    Icons.receipt_long_outlined,
                    color: theme.colorScheme.onPrimary,
                    size: 24,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    widget.transaction != null
                        ? AppLocalizations.of(context).invTxEditTransaction
                        : AppLocalizations.of(context).invTxAddTransaction,
                    style: theme.textTheme.titleLarge?.copyWith(
                      color: theme.colorScheme.onPrimary,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const Spacer(),
                  IconButton(
                    onPressed: () => Navigator.pop(context),
                    icon: const Icon(Icons.close),
                    color: theme.colorScheme.onPrimary,
                  ),
                ],
              ),
            ),

            // فرم
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Form(
                  key: _formKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      // انتخاب نوع تراکنش
                      DropdownButtonFormField<TransactionType>(
                        initialValue: _selectedType,
                        decoration: InputDecoration(
                          labelText: AppLocalizations.of(context).invTxTransactionType,
                          border: OutlineInputBorder(),
                        ),
                        items: _availableTransactionTypes().map((type) {
                          return DropdownMenuItem(
                            value: type,
                            child: Text(type.localizedLabel(AppLocalizations.of(context))),
                          );
                        }).toList(),
                        onChanged: (value) {
                          if (value != null) {
                            setState(() {
                              _selectedType = value;
                            });
                          }
                        },
                      ),
                      const SizedBox(height: 16),

                      // فیلدهای خاص بر اساس نوع تراکنش
                      _buildTypeSpecificFields(),
                      const SizedBox(height: 16),

                      // تاریخ تراکنش
                      DateInputField(
                        value: _transactionDate,
                        onChanged: (date) {
                          if (date != null) {
                            setState(() {
                              _transactionDate = date;
                            });
                          }
                        },
                        labelText: AppLocalizations.of(context).invTxTransactionDate,
                        helpText: AppLocalizations.of(context).invTxSelectTransactionDate,
                        calendarController: widget.calendarController,
                        firstDate: DateTime(2020),
                        lastDate: DateTime(2030),
                        validator: (value) {
                          if (value == null || value.isEmpty) {
                            return AppLocalizations.of(context).invTxTransactionDateIsRequired;
                          }
                          return null;
                        },
                      ),
                      const SizedBox(height: 16),

                      // مبلغ و کارمزد — در حالت بین‌ارزی مبلغ پرداخت داخل باکس پایین است
                      if (!(_isMultiCurrency && _isCrossCurrencyPayment))
                        Row(
                          children: [
                            Expanded(
                              child: _TransactionDialogMoneyField(
                                key: const ValueKey('transaction_amount_field'),
                                controller: _amountController,
                                label: AppLocalizations.of(context).invTxAmount,
                                currencyUnit: widget.currencyUnit,
                                decimalPlaces: _paymentDecimalPlaces,
                                isRequired: true,
                              ),
                            ),
                            const SizedBox(width: 16),
                            Expanded(
                              child: _TransactionDialogMoneyField(
                                key: const ValueKey(
                                  'transaction_commission_field',
                                ),
                                controller: _commissionController,
                                label: AppLocalizations.of(context).invTxFee,
                                currencyUnit: widget.currencyUnit,
                                decimalPlaces: _paymentDecimalPlaces,
                                isRequired: false,
                              ),
                            ),
                          ],
                        ),
                      if (_isMultiCurrency && _isCrossCurrencyPayment) ...[
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: theme.colorScheme.secondaryContainer
                                .withValues(alpha: 0.35),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: theme.colorScheme.outlineVariant,
                            ),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Text(
                                AppLocalizations.of(context).invTxCrossCurrencyPayment,
                                style: theme.textTheme.titleSmall?.copyWith(
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                '${AppLocalizations.of(context).invTxEnterOnlyTheSettlementAmountThe}${AppLocalizations.of(context).invTxAutomaticallyTheRateIsFilledFrom}${AppLocalizations.of(context).invTxAndCanBeEditedIfNeeded}',
                                style: theme.textTheme.bodySmall,
                              ),
                              const SizedBox(height: 12),
                              _TransactionDialogMoneyField(
                                key: const ValueKey(
                                  'transaction_settles_field',
                                ),
                                controller: _settlesAmountController,
                                label: AppLocalizations.of(context).invTxSettlementAmountInvoiceCurrency,
                                currencyUnit: widget.currencyUnit,
                                decimalPlaces: _invoiceDecimalPlaces,
                                isRequired: true,
                              ),
                              const SizedBox(height: 12),
                              TextFormField(
                                controller: _fxRateController,
                                decoration: InputDecoration(
                                  labelText: AppLocalizations.of(context).invTxConversionRate,
                                  border: const OutlineInputBorder(),
                                  helperText: _fxRateSourceHint != null
                                      ? '$_fxRateHelperText\n$_fxRateSourceHint'
                                      : _fxRateHelperText,
                                  helperMaxLines: 3,
                                  suffixIcon:
                                      (_fxRateLoading || _fxRateRefreshing)
                                      ? const Padding(
                                          padding: EdgeInsets.all(12),
                                          child: SizedBox(
                                            width: 18,
                                            height: 18,
                                            child: CircularProgressIndicator(
                                              strokeWidth: 2,
                                            ),
                                          ),
                                        )
                                      : null,
                                ),
                                keyboardType:
                                    const TextInputType.numberWithOptions(
                                      decimal: true,
                                    ),
                                inputFormatters: [
                                  FilteringTextInputFormatter.allow(
                                    RegExp(r'[0-9.,]'),
                                  ),
                                ],
                                validator: (v) {
                                  if (!_isCrossCurrencyPayment) return null;
                                  final t = (v ?? '').trim().replaceAll(
                                    ',',
                                    '',
                                  );
                                  if (t.isEmpty) return AppLocalizations.of(context).invTxConversionRateIsRequired;
                                  final n = double.tryParse(t);
                                  if (n == null || n <= 0) {
                                    return AppLocalizations.of(context).invTxRateIsInvalid;
                                  }
                                  return null;
                                },
                              ),
                              const SizedBox(height: 8),
                              Wrap(
                                spacing: 8,
                                runSpacing: 4,
                                children: [
                                  OutlinedButton.icon(
                                    onPressed:
                                        (_fxRateLoading || _fxRateRefreshing)
                                        ? null
                                        : () => _loadFxRateFromLedger(
                                            force: true,
                                          ),
                                    icon: const Icon(Icons.history, size: 18),
                                    label: Text(AppLocalizations.of(context).invTxLatestRevaluation),
                                  ),
                                  FilledButton.tonalIcon(
                                    onPressed:
                                        (_fxRateLoading || _fxRateRefreshing)
                                        ? null
                                        : _refreshFxRateFromGlobal,
                                    icon: const Icon(
                                      Icons.cloud_download_outlined,
                                      size: 18,
                                    ),
                                    label: Text(AppLocalizations.of(context).invTxCentralSnapshot),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 12),
                              Row(
                                children: [
                                  Expanded(
                                    child: _TransactionDialogMoneyField(
                                      key: const ValueKey(
                                        'transaction_amount_field_cross',
                                      ),
                                      controller: _amountController,
                                      label: _paymentAmountManuallyEdited
                                          ? AppLocalizations.of(context).invTxPaymentAmountManual
                                          : AppLocalizations.of(context).invTxPaymentAmountCalculated,
                                      currencyUnit:
                                          _paymentCurrencyUnit ??
                                          widget.currencyUnit,
                                      decimalPlaces: _paymentDecimalPlaces,
                                      isRequired: true,
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Column(
                                    children: [
                                      IconButton(
                                        tooltip:
                                            AppLocalizations.of(context).invTxResetPaymentAmountFromSettlementX,
                                        onPressed: () =>
                                            _recalcPaymentAmountFromSettles(
                                              force: true,
                                            ),
                                        icon: const Icon(
                                          Icons.calculate_outlined,
                                        ),
                                      ),
                                      if (_paymentAmountManuallyEdited)
                                        Text(
                                          AppLocalizations.of(context).invTxManual,
                                          style: theme.textTheme.labelSmall
                                              ?.copyWith(
                                                color:
                                                    theme.colorScheme.tertiary,
                                              ),
                                        ),
                                    ],
                                  ),
                                ],
                              ),
                              if (_expectedPaymentAmount() != null &&
                                  _paymentAmountManuallyEdited) ...[
                                const SizedBox(height: 8),
                                Text(
                                  '${AppLocalizations.of(context).invTxRatedEquivalent}${formatWithThousands(_expectedPaymentAmount(), decimalPlaces: _paymentDecimalPlaces)} ${_paymentCurrencyUnit ?? ''}',
                                  style: theme.textTheme.bodySmall?.copyWith(
                                    color: theme.colorScheme.onSurfaceVariant,
                                  ),
                                ),
                              ],
                              const SizedBox(height: 12),
                              _TransactionDialogMoneyField(
                                key: const ValueKey(
                                  'transaction_commission_field_cross',
                                ),
                                controller: _commissionController,
                                label: AppLocalizations.of(context).invTxFee,
                                currencyUnit:
                                    _paymentCurrencyUnit ?? widget.currencyUnit,
                                decimalPlaces: _paymentDecimalPlaces,
                                isRequired: false,
                              ),
                            ],
                          ),
                        ),
                      ],
                      const SizedBox(height: 16),

                      // توضیحات
                      TextFormField(
                        controller: _descriptionController,
                        decoration: InputDecoration(
                          labelText: AppLocalizations.of(context).invTxDescription,
                          border: OutlineInputBorder(),
                        ),
                        maxLines: 3,
                      ),
                    ],
                  ),
                ),
              ),
            ),

            // دکمه‌ها
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: theme.colorScheme.surfaceContainerHighest,
                borderRadius: const BorderRadius.only(
                  bottomLeft: Radius.circular(12),
                  bottomRight: Radius.circular(12),
                ),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: Text(AppLocalizations.of(context).invTxCancel),
                  ),
                  const SizedBox(width: 8),
                  ElevatedButton(
                    onPressed: _saveTransaction,
                    child: Text(
                      widget.transaction != null ? AppLocalizations.of(context).invTxSave : AppLocalizations.of(context).invTxAdd,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTypeSpecificFields() {
    switch (_selectedType) {
      case TransactionType.bank:
        return _buildBankFields();
      case TransactionType.cashRegister:
        return _buildCashRegisterFields();
      case TransactionType.pettyCash:
        return _buildPettyCashFields();
      case TransactionType.check:
        return _buildCheckFields();
      case TransactionType.checkExpense:
        return _buildCheckExpenseFields();
      case TransactionType.person:
        return _buildPersonFields();
      case TransactionType.account:
        return _buildAccountFields();
    }
  }

  List<TransactionType> _availableTransactionTypes() {
    // خرج چک فقط برای خرید یا برگشت از فروش نمایش داده شود
    final showCheckExpense =
        widget.invoiceType == InvoiceType.purchase ||
        widget.invoiceType == InvoiceType.salesReturn;
    final all = TransactionType.allTypes;
    if (showCheckExpense) return all;
    return all.where((t) => t != TransactionType.checkExpense).toList();
  }

  Widget _buildBankFields() {
    return BankAccountComboboxWidget(
      businessId: widget.businessId,
      selectedAccountId: _selectedBankId,
      // چندارزی: همه حساب‌ها؛ تک‌ارزی: فقط هم‌ارز فاکتور
      filterCurrencyId: _isMultiCurrency ? null : widget.selectedCurrencyId,
      onChanged: (opt) {
        setState(() {
          _selectedBankId = opt?.id;
          _setPaymentCurrency(opt?.currencyId);
        });
      },
      label: AppLocalizations.of(context).invTxBank,
      hintText: AppLocalizations.of(context).invTxSearchAndSelectBank,
      isRequired: true,
    );
  }

  Widget _buildCashRegisterFields() {
    return CashRegisterComboboxWidget(
      businessId: widget.businessId,
      selectedRegisterId: _selectedCashRegisterId,
      filterCurrencyId: _isMultiCurrency ? null : widget.selectedCurrencyId,
      onChanged: (opt) {
        setState(() {
          _selectedCashRegisterId = opt?.id;
          _setPaymentCurrency(opt?.currencyId);
        });
      },
      label: AppLocalizations.of(context).invTxCashRegister,
      hintText: AppLocalizations.of(context).invTxSearchAndSelectCashRegister,
      isRequired: true,
    );
  }

  Widget _buildPettyCashFields() {
    return PettyCashComboboxWidget(
      businessId: widget.businessId,
      selectedPettyCashId: _selectedPettyCashId,
      filterCurrencyId: _isMultiCurrency ? null : widget.selectedCurrencyId,
      onChanged: (opt) {
        setState(() {
          _selectedPettyCashId = opt?.id;
          _setPaymentCurrency(opt?.currencyId);
        });
      },
      label: AppLocalizations.of(context).invTxPettyCash,
      hintText: AppLocalizations.of(context).invTxSearchAndSelectPettyCash,
      isRequired: true,
    );
  }

  Widget _buildCheckFields({
    CheckPickerMode? pickerMode,
    String? label,
    String? hintText,
  }) {
    label ??= AppLocalizations.of(context).invTxCheque;
    hintText ??= AppLocalizations.of(context).invTxSearchAndSelectACheck;
    return CheckComboboxWidget(
      businessId: widget.businessId,
      selectedCheckId: _selectedCheckId,
      selectedCheckNumber: _selectedCheckNumber,
      filterCurrencyId: _isMultiCurrency ? null : widget.selectedCurrencyId,
      mode: pickerMode ?? widget.checkPickerMode,
      onChanged: _onCheckSelected,
      label: label,
      hintText: hintText,
      authStore: widget.authStore,
      calendarController: widget.calendarController,
    );
  }

  Widget _buildCheckExpenseFields() {
    return _buildCheckFields(
      pickerMode: CheckPickerMode.payment,
      label: AppLocalizations.of(context).invTxChequePayout,
      hintText: AppLocalizations.of(context).invTxSelectPaidOutCheque,
    );
  }

  void _onCheckSelected(CheckOption? option) {
    setState(() {
      _selectedCheckId = option?.id;
      _selectedCheckCurrencyId = option?.currencyId;
      _selectedCheckNumber = option?.number;
      _setPaymentCurrency(option?.currencyId);
    });
  }

  Widget _buildPersonFields() {
    // پیدا کردن شخص انتخاب شده از لیست
    Person? selectedPerson;
    if (_selectedPersonId != null) {
      try {
        final personData = _persons.firstWhere(
          (p) => p['id']?.toString() == _selectedPersonId,
        );
        selectedPerson = Person.fromJson(personData);
      } catch (e) {
        selectedPerson = null;
      }
    }

    return PersonComboboxWidget(
      businessId: widget.businessId,
      showFinancialBalance: true,
      selectedPerson: selectedPerson,
      onChanged: (person) {
        setState(() {
          _selectedPersonId = person?.id?.toString();
        });
      },
      label: AppLocalizations.of(context).invTxPerson,
      hintText: AppLocalizations.of(context).invTxSelectPerson,
      isRequired: true,
    );
  }

  Widget _buildAccountFields() {
    final detailType = _accountDetailType(_selectedAccount?.toAccount());
    final detailIdKey = detailType == null ? null : _detailIdKey(detailType);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AccountTreeComboboxWidget(
          businessId: widget.businessId,
          allowPersonControlParents: true,
          selectedAccount: _selectedAccount?.toAccount(),
          onChanged: (account) {
            setState(() {
              // تبدیل Account به AccountTreeNode - فقط id را نگه می‌داریم
              // برای استفاده کامل، باید از tree اصلی پیدا شود
              if (account != null) {
                _selectedAccount = AccountTreeNode(
                  id: account.id!,
                  code: account.code,
                  name: account.name,
                  accountType: account.accountType,
                  parentId: account.parentId,
                );
              } else {
                _selectedAccount = null;
              }
              _selectedDetail = null;
            });
          },
          label: AppLocalizations.of(context).invTxAccount,
          hintText: AppLocalizations.of(context).invTxSelectAccount,
          isRequired: true,
        ),
        if (detailType != null && detailIdKey != null) ...[
          const SizedBox(height: 12),
          DetailSelectorWidget(
            key: ValueKey(
              'invoice-account-detail-${_selectedAccount?.id}-$detailType',
            ),
            businessId: widget.businessId,
            selectedAccount: _selectedAccount?.toAccount(),
            detailType: detailType,
            selectedDetailId: _selectedDetail?[detailIdKey] is num
                ? (_selectedDetail![detailIdKey] as num).toInt()
                : int.tryParse(_selectedDetail?[detailIdKey]?.toString() ?? ''),
            onChanged: (detail) => setState(() => _selectedDetail = detail),
            label: AppLocalizations.of(context).invTxDetail,
            isRequired: true,
          ),
        ],
      ],
    );
  }

  String? _detailIdKey(String type) => switch (type) {
    'person' => 'person_id',
    'product' => 'product_id',
    'bank_account' => 'bank_account_id',
    'cash_register' => 'cash_register_id',
    'petty_cash' => 'petty_cash_id',
    'check' => 'check_id',
    _ => null,
  };

  String? _accountDetailType(Account? account) {
    if (account == null) return null;
    return accountDetailTypeFor(
      name: account.name,
      accountType: account.accountType,
      code: account.code,
    );
  }

  Future<void> _saveTransaction() async {
    // قبل از validate: مبلغ پرداخت را از تسویه×نرخ همگام کن تا فیلد خالی نماند
    if (_isCrossCurrencyPayment && !_paymentAmountManuallyEdited) {
      _recalcPaymentAmountFromSettles(force: true);
    }
    if (!_formKey.currentState!.validate()) return;

    // اعتبارسنجی انتخاب فیلدهای خاص هر نوع تراکنش
    switch (_selectedType) {
      case TransactionType.person:
        if (_selectedPersonId == null || _selectedPersonId!.isEmpty) {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxSelectingAPersonIsRequired);
          return;
        }
        break;
      case TransactionType.bank:
        if (_selectedBankId == null || _selectedBankId!.isEmpty) {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxSelectingABankIsRequired);
          return;
        }
        break;
      case TransactionType.cashRegister:
        if (_selectedCashRegisterId == null ||
            _selectedCashRegisterId!.isEmpty) {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxSelectingACashRegisterIsRequired);
          return;
        }
        break;
      case TransactionType.pettyCash:
        if (_selectedPettyCashId == null || _selectedPettyCashId!.isEmpty) {
          SnackBarHelper.showError(
            context,
            message: AppLocalizations.of(context).invTxSelectingPettyCashIsRequired,
          );
          return;
        }
        break;
      case TransactionType.check:
      case TransactionType.checkExpense:
        if (_selectedCheckId == null || _selectedCheckId!.isEmpty) {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxSelectingAChequeIsRequired);
          return;
        }
        break;
      case TransactionType.account:
        if (_selectedAccount == null) {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxSelectingAnAccountIsRequired);
          return;
        }
        final detailType = _accountDetailType(_selectedAccount!.toAccount());
        final detailKey = detailType == null ? null : _detailIdKey(detailType);
        if (detailKey != null && _selectedDetail?[detailKey] == null) {
          SnackBarHelper.showError(
            context,
            message: AppLocalizations.of(context).invTxSelectingAnAccountDetailIsRequired,
          );
          return;
        }
        break;
    }

    final amountRaw = _amountController.text.replaceAll(',', '').trim();
    var amount = amountRaw.isEmpty ? 0.0 : (double.tryParse(amountRaw) ?? 0.0);
    if (amountRaw.isEmpty && !(_isMultiCurrency && _isCrossCurrencyPayment)) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxAmountIsRequired);
      return;
    }
    final commission = _commissionController.text.isNotEmpty
        ? double.parse(_commissionController.text.replaceAll(',', ''))
        : null;
    // اعتبارسنجی هم‌خوانی ارز با ارز فاکتور
    final invoiceCurrencyId = widget.selectedCurrencyId;
    if (invoiceCurrencyId != null) {
      int? accountCurrencyId;
      String? mismatchMsg;
      if (_selectedType == TransactionType.bank && _selectedBankId != null) {
        final bank = _banks.firstWhere(
          (b) => b['id']?.toString() == _selectedBankId,
          orElse: () => <String, dynamic>{},
        );
        accountCurrencyId = int.tryParse(
          '${bank['currency_id'] ?? bank['currencyId'] ?? ''}',
        );
        mismatchMsg = AppLocalizations.of(context).invTxSelectedBankCurrencyDoesNotMatch;
      } else if (_selectedType == TransactionType.cashRegister &&
          _selectedCashRegisterId != null) {
        final cr = _cashRegisters.firstWhere(
          (c) => c['id']?.toString() == _selectedCashRegisterId,
          orElse: () => <String, dynamic>{},
        );
        accountCurrencyId = int.tryParse(
          '${cr['currency_id'] ?? cr['currencyId'] ?? ''}',
        );
        mismatchMsg = AppLocalizations.of(context).invTxSelectedCashRegisterCurrencyDoesNot;
      } else if (_selectedType == TransactionType.pettyCash &&
          _selectedPettyCashId != null) {
        final pc = _pettyCashList.firstWhere(
          (p) => p['id']?.toString() == _selectedPettyCashId,
          orElse: () => <String, dynamic>{},
        );
        accountCurrencyId = int.tryParse(
          '${pc['currency_id'] ?? pc['currencyId'] ?? ''}',
        );
        mismatchMsg = AppLocalizations.of(context).invTxSelectedPettyCashCurrencyDoesNot;
      } else if ((_selectedType == TransactionType.check ||
              _selectedType == TransactionType.checkExpense) &&
          _selectedCheckId != null) {
        accountCurrencyId = _selectedCheckCurrencyId;
        mismatchMsg = AppLocalizations.of(context).invTxSelectedCheckCurrencyDoesNotMatch;
      }

      if (accountCurrencyId != null && accountCurrencyId != invoiceCurrencyId) {
        if (!_isMultiCurrency) {
          SnackBarHelper.showError(
            context,
            message: mismatchMsg ?? AppLocalizations.of(context).invTxCurrencyMismatch,
          );
          return;
        }
        // بین‌ارزی: نرخ و مبلغ تسویه الزامی است (فرعی↔فرعی با دو نرخ به پایه پشتیبانی می‌شود)
        if (_fxRateController.text.trim().isEmpty &&
            widget.invoiceFxRate != null) {
          _fxRateController.text = widget.invoiceFxRate.toString();
        }
        _setPaymentCurrency(accountCurrencyId);
      } else if (accountCurrencyId != null) {
        _setPaymentCurrency(accountCurrencyId);
      }
    }

    // قبل از اعتبارسنجی بین‌ارزی، ارز حساب را از انتخاب فعلی دوباره بخوان
    _syncPaymentCurrencyFromSelection();

    num? settlesAmount;
    num? fxRate;
    var allowLargeFxDiff = false;
    // تشخیص بین‌ارزی حتی اگر فلگ MC در کلاینت دیر به‌روز شده باشد
    final payCur = _selectedPaymentCurrencyId;
    final invCur = widget.selectedCurrencyId;
    final isCross = invCur != null && payCur != null && invCur != payCur;
    // فاکتور ارزی با ارز حساب نامشخص: settles را بفرست تا بک‌اند تبدیل کند
    final foreignInvoiceNeedsSettles =
        !isCross &&
        invCur != null &&
        _baseCurrencyId != null &&
        invCur != _baseCurrencyId;

    if (isCross || foreignInvoiceNeedsSettles) {
      // اگر فیلد تسویه خالی است، مبلغ واردشده را تسویهٔ ارزی فاکتور بگیر
      var settlesText = _settlesAmountController.text
          .replaceAll(',', '')
          .trim();
      if (settlesText.isEmpty) {
        settlesText = amountRaw.isNotEmpty ? amountRaw : '';
        if (settlesText.isNotEmpty) {
          _settlesAmountController.text = formatWithThousands(
            double.tryParse(settlesText) ?? 0,
            decimalPlaces: _invoiceDecimalPlaces,
          );
        }
      }
      if (settlesText.isEmpty && widget.initialAmount != null) {
        settlesText = widget.initialAmount!.toString();
        _settlesAmountController.text = formatWithThousands(
          widget.initialAmount!,
          decimalPlaces: _invoiceDecimalPlaces,
        );
      }
      if (settlesText.isEmpty) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).invTxSettlementAmountInTheInvoiceCurrency,
        );
        return;
      }
      settlesAmount = double.tryParse(settlesText);
      if (settlesAmount == null || settlesAmount <= 0) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxSettlementAmountIsInvalid);
        return;
      }
      if (_fxRateController.text.trim().isEmpty &&
          widget.invoiceFxRate != null) {
        _fxRateController.text = formatFxRateForDisplay(widget.invoiceFxRate);
      }
      final rateText = _fxRateController.text.replaceAll(',', '').trim();
      fxRate = double.tryParse(rateText);
      // نرخ خالی: بک‌اند از نرخ فاکتور/دفتر نرخ استفاده می‌کند؛ اینجا settles را می‌فرستیم

      if (isCross && fxRate != null && fxRate > 0) {
        // اگر مبلغ پرداخت هنوز خالی یا برابر عدد تسویه (بدون تبدیل) است، اصلاح کن
        final expected = _expectedPaymentAmount() ?? (settlesAmount * fxRate);
        final looksUnconverted =
            amount > 0 &&
            (amount - settlesAmount).abs() < 0.0001 &&
            (expected - amount).abs() > 0.01;
        if (amount <= 0 || looksUnconverted) {
          amount = expected.toDouble();
          _syncingPaymentAmount = true;
          _amountController.text = formatWithThousands(
            expected,
            decimalPlaces: _paymentDecimalPlaces,
          );
          _syncingPaymentAmount = false;
        } else {
          final fxDiffRatio = expected == 0
              ? 0.0
              : (expected - amount).abs() / expected;
          if (fxDiffRatio > 0.25) {
            final cont = await showDialog<bool>(
              context: context,
              builder: (ctx) => AlertDialog(
                title: Text(AppLocalizations.of(context).invTxUnusualFxDifference),
                content: Text(
                  '${AppLocalizations.of(context).invTxPaymentAmountP0('${formatWithThousands(amount, decimalPlaces: _paymentDecimalPlaces)}')}${AppLocalizations.of(context).invTxVsRatedSettlementEquivalentP0('${formatWithThousands(expected, decimalPlaces: _paymentDecimalPlaces)}')}${AppLocalizations.of(context).invTxDiffersByMoreThan25}${AppLocalizations.of(context).invTxDoYouWantToSaveThis}',
                ),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(ctx, false),
                    child: Text(AppLocalizations.of(context).invTxCancel),
                  ),
                  FilledButton(
                    onPressed: () => Navigator.pop(ctx, true),
                    child: Text(AppLocalizations.of(context).invTxPostWithThisAmount),
                  ),
                ],
              ),
            );
            if (cont != true) return;
            if (!mounted) return;
            allowLargeFxDiff = true;
          }
        }
      } else if (amount <= 0) {
        // بدون نرخ یا ارز حساب نامشخص: حداقل settles را به‌عنوان amount بفرست تا بک‌اند تبدیل کند
        amount = settlesAmount.toDouble();
      }
      if (amount <= 0) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).invTxPaymentAmountIsInvalid);
        return;
      }
    }

    final transaction = InvoiceTransaction(
      id: widget.transaction?.id ?? _uuid.v4(),
      type: _selectedType,
      bankId: _selectedBankId,
      bankName: _getBankName(_selectedBankId),
      cashRegisterId: _selectedCashRegisterId,
      cashRegisterName: _getCashRegisterName(_selectedCashRegisterId),
      pettyCashId: _selectedPettyCashId,
      pettyCashName: _getPettyCashName(_selectedPettyCashId),
      checkId: _selectedCheckId,
      checkNumber: _selectedCheckNumber,
      personId: _selectedPersonId,
      personName: _getPersonName(_selectedPersonId),
      accountId: _selectedAccount?.id.toString(),
      accountName: _selectedAccount?.name,
      detailType: _accountDetailType(_selectedAccount?.toAccount()),
      detailId: (() {
        final type = _accountDetailType(_selectedAccount?.toAccount());
        final key = type == null ? null : _detailIdKey(type);
        return key == null ? null : _selectedDetail?[key]?.toString();
      })(),
      detailName:
          _selectedDetail?['detail_name']?.toString() ??
          _selectedDetail?['person_name']?.toString() ??
          _selectedDetail?['product_name']?.toString() ??
          _selectedDetail?['bank_account_name']?.toString() ??
          _selectedDetail?['cash_register_name']?.toString() ??
          _selectedDetail?['petty_cash_name']?.toString() ??
          _selectedDetail?['check_number']?.toString(),
      transactionDate: _transactionDate,
      amount: amount,
      commission: commission,
      description: _descriptionController.text.trim().isEmpty
          ? null
          : _descriptionController.text.trim(),
      settlesAmount: settlesAmount,
      fxRate: fxRate,
      paymentCurrencyId: isCross ? payCur : null,
      allowLargeFxDiff: allowLargeFxDiff,
    );

    widget.onSave(transaction);
    await InvoiceTransactionPreferences.setLastUsedTransactionType(
      widget.businessId,
      _selectedType,
    );
    if (mounted) Navigator.pop(context);
  }

  String? _getBankName(String? id) {
    if (id == null) return null;
    final bank = _banks.firstWhere(
      (b) => b['id']?.toString() == id,
      orElse: () => <String, dynamic>{},
    );
    return bank['name']?.toString();
  }

  String? _getCashRegisterName(String? id) {
    if (id == null) return null;
    final cashRegister = _cashRegisters.firstWhere(
      (c) => c['id']?.toString() == id,
      orElse: () => <String, dynamic>{},
    );
    return cashRegister['name']?.toString();
  }

  String? _getPettyCashName(String? id) {
    if (id == null) return null;
    final pettyCash = _pettyCashList.firstWhere(
      (p) => p['id']?.toString() == id,
      orElse: () => <String, dynamic>{},
    );
    return pettyCash['name']?.toString();
  }

  String? _getPersonName(String? id) {
    if (id == null) return null;
    final person = _persons.firstWhere(
      (p) => p['id']?.toString() == id,
      orElse: () => <String, dynamic>{},
    );
    return person['alias_name']?.toString() ?? person['name']?.toString();
  }
}

/// فیلد مبلغ/کارمزد با State جدا تا بازسازی فرم دیالوگ فوکوس را نگیرد.
class _TransactionDialogMoneyField extends StatefulWidget {
  final TextEditingController controller;
  final String label;
  final String currencyUnit;
  final int decimalPlaces;
  final bool isRequired;

  const _TransactionDialogMoneyField({
    super.key,
    required this.controller,
    required this.label,
    required this.currencyUnit,
    required this.decimalPlaces,
    this.isRequired = true,
  });

  @override
  State<_TransactionDialogMoneyField> createState() =>
      _TransactionDialogMoneyFieldState();
}

class _TransactionDialogMoneyFieldState
    extends State<_TransactionDialogMoneyField> {
  @override
  Widget build(BuildContext context) {
    return AmountFieldWordsTooltip(
      controller: widget.controller,
      currencyUnit: widget.currencyUnit,
      child: TextFormField(
        controller: widget.controller,
        decoration: InputDecoration(
          labelText: widget.label,
          border: const OutlineInputBorder(),
          suffixText: widget.currencyUnit,
        ),
        keyboardType: TextInputType.numberWithOptions(
          decimal: widget.decimalPlaces > 0,
        ),
        inputFormatters: [
          EnglishDigitsFormatter(),
          FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
          ThousandsSeparatorInputFormatter(
            allowDecimal: true,
            maxDecimalPlaces: widget.decimalPlaces,
          ),
        ],
        validator: widget.isRequired
            ? (value) {
                if (value == null || value.isEmpty) {
                  return AppLocalizations.of(context).invTxAmountIsRequired2;
                }
                final cleanValue = value.replaceAll(',', '');
                if (double.tryParse(cleanValue) == null) {
                  return AppLocalizations.of(context).invTxAmountMustBeANumber;
                }
                return null;
              }
            : null,
      ),
    );
  }
}
