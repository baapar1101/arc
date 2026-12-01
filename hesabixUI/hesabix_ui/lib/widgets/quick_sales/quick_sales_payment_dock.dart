import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

import '../../core/auth_store.dart';
import '../../l10n/app_localizations.dart';
import '../../models/invoice_transaction.dart';
import '../../models/person_model.dart';
import '../../models/quick_sales_payment_button.dart';
import '../../models/quick_sales_change_resolution.dart';
import '../../services/marketplace_service.dart';
import '../../services/person_service.dart';
import '../../services/quick_sales_service.dart';
import '../marketplace/plugin_marketplace_utils.dart';
import 'digipay_payment_dialog.dart';
import '../../utils/date_formatters.dart';
import '../../utils/error_extractor.dart';
import '../../utils/number_formatters.dart';
import '../../utils/number_normalizer.dart';
import '../../utils/snackbar_helper.dart';
import '../invoice/bank_account_combobox_widget.dart';
import '../invoice/cash_register_combobox_widget.dart';
import '../invoice/person_combobox_widget.dart';

class QuickSalesPaymentDock extends StatefulWidget {
  static const double desktopSummaryHeight = 128;

  final int businessId;
  final AuthStore authStore;
  final List<InvoiceTransaction> payments;
  final ValueChanged<List<InvoiceTransaction>> onChanged;
  final num invoiceTotal;
  final num paymentTarget;
  final QuickSalesChangeResolution? changeResolution;
  final Future<QuickSalesChangeResolution?> Function() onConfigureChange;
  final String? defaultCashRegisterId;
  final String currencyUnit;
  final int currencyId;
  final int decimalPlaces;
  final bool enabled;
  final VoidCallback onSave;
  final VoidCallback onSaveAndPrint;
  final QuickSalesService? service;

  /// Inline layout for the mobile checkout tab; the page owns save actions.
  final bool mobile;

  const QuickSalesPaymentDock({
    super.key,
    required this.businessId,
    required this.authStore,
    required this.payments,
    required this.onChanged,
    required this.invoiceTotal,
    required this.paymentTarget,
    required this.changeResolution,
    required this.onConfigureChange,
    required this.defaultCashRegisterId,
    required this.currencyUnit,
    required this.currencyId,
    required this.decimalPlaces,
    required this.enabled,
    required this.onSave,
    required this.onSaveAndPrint,
    this.service,
    this.mobile = false,
  });

  @override
  State<QuickSalesPaymentDock> createState() => _QuickSalesPaymentDockState();
}

class _QuickSalesPaymentDockState extends State<QuickSalesPaymentDock> {
  static const _uuid = Uuid();
  static const double _defaultButtonWidth = 384;
  static const double _minButtonWidth = 300;
  static const double _minListWidth = 360;
  static const double _summaryWidth = 384;
  static const double _expandedHeight = 220;
  static const double _collapsedHeight = 52;
  static const double _handleOverlap = 12;
  static const double _dockHeight = _expandedHeight + _handleOverlap;
  static const int _maxPaymentLines = 50;

  late final QuickSalesService _service;
  final TextEditingController _amountController = TextEditingController();
  final FocusNode _amountFocus = FocusNode();
  final ScrollController _paymentScroll = ScrollController();
  final ScrollController _buttonScroll = ScrollController();
  List<QuickSalesPaymentButtonModel> _buttons = const [];
  Map<String, QuickSalesPaymentButtonModel> _buttonsByShortcut = const {};
  bool _loadingButtons = true;
  bool _digipayActive = false;
  double _buttonWidth = _defaultButtonWidth;
  bool _expanded = false;

  String? get _activeShortcutPlatform => widget.mobile
      ? null
      : kIsWeb
      ? 'web'
      : defaultTargetPlatform == TargetPlatform.windows
      ? 'windows'
      : null;
  bool get _shortcutsEnabled => _activeShortcutPlatform != null;

  num get _epsilon {
    if (widget.decimalPlaces <= 0) return 0.5;
    var value = 1.0;
    for (var i = 0; i < widget.decimalPlaces; i++) {
      value /= 10;
    }
    return value / 2;
  }

  num get _paid =>
      widget.payments.fold<num>(0, (sum, p) => sum + p.settlesAgainstInvoice);
  num get _remaining => (widget.paymentTarget - _paid) > _epsilon
      ? widget.paymentTarget - _paid
      : 0;
  num get _change => (_paid - widget.paymentTarget) > _epsilon
      ? _paid - widget.paymentTarget
      : 0;

  String get _preferenceKey =>
      'quick_sales_payment_dock_buttons_width_v2_${widget.businessId}_${widget.authStore.currentUserId ?? 0}';
  String get _expandedPreferenceKey =>
      'quick_sales_payment_dock_expanded_v1_${widget.businessId}_${widget.authStore.currentUserId ?? 0}';

  @override
  void initState() {
    super.initState();
    _service = widget.service ?? QuickSalesService();
    if (_shortcutsEnabled) {
      HardwareKeyboard.instance.addHandler(_handleShortcutKeyEvent);
    }
    _amountFocus.addListener(() {
      if (_amountFocus.hasFocus) {
        _amountController.selection = TextSelection(
          baseOffset: 0,
          extentOffset: _amountController.text.length,
        );
      }
    });
    _syncAmount();
    unawaited(_loadButtons());
    if (!widget.mobile) {
      unawaited(_loadWidth());
      unawaited(_loadExpanded());
    }
  }

  @override
  void didUpdateWidget(covariant QuickSalesPaymentDock oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.paymentTarget != widget.paymentTarget ||
        oldWidget.payments != widget.payments) {
      _syncAmount();
    }
  }

  @override
  void dispose() {
    if (_shortcutsEnabled) {
      HardwareKeyboard.instance.removeHandler(_handleShortcutKeyEvent);
    }
    _amountController.dispose();
    _amountFocus.dispose();
    _paymentScroll.dispose();
    _buttonScroll.dispose();
    super.dispose();
  }

  void _syncAmount() {
    final next = formatNumberForInput(
      _remaining,
      decimalPlaces: widget.decimalPlaces,
    );
    if (_amountController.text == next) return;
    _amountController.value = TextEditingValue(
      text: next,
      selection: TextSelection.collapsed(offset: next.length),
    );
  }

  bool _handleShortcutKeyEvent(KeyEvent event) {
    if (event is! KeyDownEvent || !widget.enabled || _loadingButtons) {
      return false;
    }
    final route = ModalRoute.of(context);
    if (route != null && !route.isCurrent) return false;
    if (kIsWeb && _hasEditableTextFocus()) return false;
    final key = event.logicalKey.keyLabel.trim().toUpperCase();
    if (key.isEmpty) return false;
    final keyboard = HardwareKeyboard.instance;
    final parts = <String>[
      if (keyboard.isControlPressed || keyboard.isMetaPressed) 'CTRL',
      if (keyboard.isAltPressed) 'ALT',
      if (keyboard.isShiftPressed) 'SHIFT',
      key,
    ];
    final shortcut = parts.join('+');
    final button = _buttonsByShortcut[shortcut];
    if (button == null) return false;
    _addPayment(button);
    return true;
  }

  bool _hasEditableTextFocus() {
    final focusContext = FocusManager.instance.primaryFocus?.context;
    if (focusContext == null) return false;
    if (focusContext.widget is EditableText) return true;
    return focusContext.findAncestorWidgetOfExactType<EditableText>() != null;
  }

  void _replaceButtons(List<QuickSalesPaymentButtonModel> rows) {
    _buttons = rows;
    final platform = _activeShortcutPlatform;
    _buttonsByShortcut = {
      for (final button in rows)
        if (platform != null &&
            (button.shortcutForPlatform(platform) ?? '').trim().isNotEmpty)
          button
                  .shortcutForPlatform(platform)!
                  .replaceAll(' ', '')
                  .toUpperCase():
              button,
    };
  }

  bool get _canUseDigipay {
    if (!_digipayActive || !widget.enabled) return false;
    if (widget.authStore.currentBusiness?.isOwner == true) return true;
    return widget.authStore.hasBusinessPermission('digipay', 'operate');
  }

  Future<void> _loadButtons() async {
    try {
      final rows = await _service.listPaymentButtons(
        businessId: widget.businessId,
      );
      var digipayActive = false;
      try {
        final plugins = await MarketplaceService().listBusinessPlugins(
          businessId: widget.businessId,
        );
        final row = plugins.cast<Map>().firstWhere(
          (p) => p['plugin_code'] == 'digipay_credit',
          orElse: () => <String, dynamic>{},
        );
        digipayActive = marketplacePluginLicenseActive(row);
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _replaceButtons(rows);
        _digipayActive = digipayActive;
        _loadingButtons = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loadingButtons = false);
      SnackBarHelper.show(
        context,
        message: ErrorExtractor.forContext(e, context),
        isError: true,
      );
    }
  }

  Future<void> _openDigipay() async {
    if (!_canUseDigipay) return;
    if (widget.payments.length >= _maxPaymentLines) return;
    final tx = await showDigipayPaymentDialog(
      context: context,
      businessId: widget.businessId,
      authStore: widget.authStore,
      remainingAmount: _remaining > 0 ? _remaining : widget.paymentTarget,
      decimalPlaces: widget.decimalPlaces,
      currencyUnit: widget.currencyUnit,
    );
    if (tx == null || !mounted) return;
    widget.onChanged([...widget.payments, tx]);
  }

  Future<void> _loadWidth() async {
    final prefs = await SharedPreferences.getInstance();
    final value = prefs.getDouble(_preferenceKey);
    if (mounted && value != null) setState(() => _buttonWidth = value);
  }

  Future<void> _saveWidth() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setDouble(_preferenceKey, _buttonWidth);
  }

  Future<void> _loadExpanded() async {
    final prefs = await SharedPreferences.getInstance();
    final value = prefs.getBool(_expandedPreferenceKey);
    if (mounted && value != null) setState(() => _expanded = value);
  }

  Future<void> _setExpanded(bool value) async {
    if (_expanded == value) return;
    setState(() => _expanded = value);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_expandedPreferenceKey, value);
  }

  String _format(num value) =>
      formatWithThousands(value, decimalPlaces: widget.decimalPlaces);

  String _formatPaymentDate(DateTime value) =>
      DateFormatters.formatServerDateTime(value.toIso8601String());

  void _addPayment(QuickSalesPaymentButtonModel button) {
    if (!widget.enabled) return;
    if (button.targetCurrencyId != null &&
        button.targetCurrencyId != widget.currencyId) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).qsDockThisButtonCurrencyDoesNotMatch,
        isError: true,
      );
      return;
    }
    if (widget.payments.length >= _maxPaymentLines) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).qsDockAMaximumOf50PaymentRows,
        isError: true,
      );
      return;
    }
    final amount = parseFormattedNumber(_amountController.text) ?? 0;
    if (amount <= _epsilon) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).qsDockEnterThePaymentAmount,
        isError: true,
      );
      _amountFocus.requestFocus();
      return;
    }
    final tx = switch (button.targetType) {
      QuickSalesPaymentTargetType.cashRegister => InvoiceTransaction(
        id: _uuid.v4(),
        type: TransactionType.cashRegister,
        cashRegisterId: button.targetId.toString(),
        cashRegisterName: button.targetName,
        transactionDate: DateTime.now(),
        amount: amount,
      ),
      QuickSalesPaymentTargetType.bank => InvoiceTransaction(
        id: _uuid.v4(),
        type: TransactionType.bank,
        bankId: button.targetId.toString(),
        bankName: button.targetName,
        transactionDate: DateTime.now(),
        amount: amount,
      ),
      QuickSalesPaymentTargetType.person => InvoiceTransaction(
        id: _uuid.v4(),
        type: TransactionType.person,
        personId: button.targetId.toString(),
        personName: button.targetName,
        transactionDate: DateTime.now(),
        amount: amount,
      ),
    };
    widget.onChanged([...widget.payments, tx]);
  }

  void _removePayment(String id) {
    widget.onChanged(widget.payments.where((p) => p.id != id).toList());
  }

  void _updatePaymentAmount(InvoiceTransaction payment, String raw) {
    final amount = parseFormattedNumber(raw) ?? 0;
    if (amount <= _epsilon) {
      _removePayment(payment.id);
      return;
    }
    widget.onChanged([
      for (final row in widget.payments)
        if (row.id == payment.id) row.copyWith(amount: amount) else row,
    ]);
  }

  String _paymentTitle(InvoiceTransaction payment) => switch (payment.type) {
    TransactionType.cashRegister =>
      AppLocalizations.of(context).qsDockReceivedAtP0('${payment.cashRegisterName ?? AppLocalizations.of(context).expIncSvcCashRegister}'),
    TransactionType.bank => AppLocalizations.of(context).qsDockReceivedAtP0('${payment.bankName ?? AppLocalizations.of(context).expIncSvcBank}'),
    TransactionType.person => AppLocalizations.of(context).qsDockReceivedWithP0('${payment.personName ?? AppLocalizations.of(context).expIncSvcPerson}'),
    TransactionType.check => AppLocalizations.of(context).qsDockReceivedByCheckP0('${payment.checkNumber ?? ''}'),
    _ => payment.type.localizedLabel(AppLocalizations.of(context)),
  };

  IconData _paymentIcon(TransactionType type) => switch (type) {
    TransactionType.cashRegister => Icons.payments_outlined,
    TransactionType.bank => Icons.account_balance,
    TransactionType.person => Icons.person_outline,
    TransactionType.check => Icons.receipt_long,
    _ => Icons.account_balance_wallet_outlined,
  };

  Color _paymentColor(TransactionType type, ColorScheme cs) => switch (type) {
    TransactionType.cashRegister => Colors.teal,
    TransactionType.bank => cs.primary,
    TransactionType.person => cs.secondary,
    TransactionType.check || TransactionType.checkExpense => Colors.orange,
    TransactionType.pettyCash => Colors.indigo,
    TransactionType.account => cs.tertiary,
  };

  IconData _buttonIcon(QuickSalesPaymentTargetType type) => switch (type) {
    QuickSalesPaymentTargetType.cashRegister => Icons.payments_outlined,
    QuickSalesPaymentTargetType.bank => Icons.account_balance,
    QuickSalesPaymentTargetType.person => Icons.person_outline,
  };

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    if (widget.mobile) return _buildMobile(cs);
    return LayoutBuilder(
      builder: (context, constraints) {
        if (constraints.maxWidth < 1050) {
          return Material(
            elevation: 6,
            color: cs.surface,
            child: SizedBox(height: 260, child: _buildCompact(cs)),
          );
        }
        final maxButtons =
            (constraints.maxWidth - _summaryWidth - _minListWidth - 12)
                .clamp(_minButtonWidth, constraints.maxWidth * .62)
                .toDouble();
        final buttonWidth = _buttonWidth
            .clamp(_minButtonWidth, maxButtons)
            .toDouble();
        return SizedBox(
          height: _dockHeight,
          child: Stack(
            clipBehavior: Clip.none,
            children: [
              Positioned(
                left: 0,
                bottom: 0,
                width: _summaryWidth,
                height: QuickSalesPaymentDock.desktopSummaryHeight,
                child: Material(
                  key: const ValueKey('quick-sales-payment-summary'),
                  elevation: 6,
                  color: cs.surfaceContainerLow,
                  shape: Border(
                    top: BorderSide(color: cs.outlineVariant),
                    right: BorderSide(color: cs.outlineVariant),
                  ),
                  child: _buildSummary(cs),
                ),
              ),
              AnimatedPositioned(
                duration: const Duration(milliseconds: 220),
                curve: Curves.easeOutCubic,
                left: _summaryWidth,
                right: 0,
                bottom: _expanded ? 0 : -(_expandedHeight - _collapsedHeight),
                height: _dockHeight,
                child: Stack(
                  children: [
                    Positioned(
                      top: _handleOverlap,
                      left: 0,
                      right: 0,
                      height: _expandedHeight,
                      child: Material(
                        elevation: 6,
                        color: cs.surface,
                        shape: Border(
                          top: BorderSide(color: cs.outlineVariant),
                        ),
                        child: Stack(
                          children: [
                            if (_expanded)
                              Positioned.fill(
                                child: Row(
                                  textDirection: TextDirection.rtl,
                                  crossAxisAlignment:
                                      CrossAxisAlignment.stretch,
                                  children: [
                                    SizedBox(
                                      width: buttonWidth,
                                      child: ColoredBox(
                                        color: cs.surfaceContainerLow,
                                        child: _buildAmountAndButtons(cs),
                                      ),
                                    ),
                                    _ResizeHandle(
                                      onReset: () {
                                        setState(
                                          () =>
                                              _buttonWidth = _defaultButtonWidth
                                                  .clamp(
                                                    _minButtonWidth,
                                                    maxButtons,
                                                  )
                                                  .toDouble(),
                                        );
                                        unawaited(_saveWidth());
                                      },
                                      onDrag: (dx) {
                                        setState(() {
                                          _buttonWidth = (_buttonWidth - dx)
                                              .clamp(
                                                _minButtonWidth,
                                                maxButtons,
                                              )
                                              .toDouble();
                                        });
                                      },
                                      onDragEnd: () => unawaited(_saveWidth()),
                                      onNudge: (dx) {
                                        setState(() {
                                          _buttonWidth = (_buttonWidth + dx)
                                              .clamp(
                                                _minButtonWidth,
                                                maxButtons,
                                              )
                                              .toDouble();
                                        });
                                        unawaited(_saveWidth());
                                      },
                                    ),
                                    Expanded(child: _buildPaymentList(cs)),
                                  ],
                                ),
                              )
                            else
                              Positioned(
                                top: 0,
                                left: 0,
                                right: 0,
                                height: _collapsedHeight,
                                child: _buildCollapsedBar(cs),
                              ),
                          ],
                        ),
                      ),
                    ),
                    Align(
                      alignment: Alignment.topCenter,
                      child: _DockExpansionHandle(
                        expanded: _expanded,
                        onPressed: () => unawaited(_setExpanded(!_expanded)),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildCollapsedBar(ColorScheme cs) {
    return InkWell(
      onTap: () => unawaited(_setExpanded(true)),
      child: Padding(
        padding: const EdgeInsetsDirectional.fromSTEB(18, 8, 18, 4),
        child: Row(
          textDirection: TextDirection.rtl,
          children: [
            Icon(Icons.account_balance_wallet_outlined, color: cs.primary),
            const SizedBox(width: 8),
            Text(
              AppLocalizations.of(context).qsDockPaymentsP0('${widget.payments.length}'),
              style: TextStyle(color: cs.primary, fontWeight: FontWeight.w700),
            ),
            const Spacer(),
            Text(
              AppLocalizations.of(context).qsDockTotalP0P1('${_format(_paid)}', '${widget.currencyUnit}'),
              style: TextStyle(
                color: cs.onSurfaceVariant,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildMobile(ColorScheme cs) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Card(
          margin: EdgeInsets.zero,
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _SummaryValue(
                  label: AppLocalizations.of(context).qsDockSettleable,
                  value: _format(widget.paymentTarget),
                ),
                _SummaryValue(label: AppLocalizations.of(context).quickSalesPayPaidLabel, value: _format(_paid)),
                _SummaryValue(label: AppLocalizations.of(context).installmentsTableRemaining, value: _format(_remaining)),
              ],
            ),
          ),
        ),
        SizedBox(height: 300, child: _buildAmountAndButtons(cs)),
        if (widget.payments.isEmpty)
          Padding(
            padding: EdgeInsets.all(12),
            child: Text(AppLocalizations.of(context).qsDockNoPaymentHasBeenRecordedYet),
          ),
        for (final payment in widget.payments)
          Card(
            key: ValueKey('mobile-payment-${payment.id}'),
            margin: const EdgeInsets.only(bottom: 8),
            child: Padding(
              padding: const EdgeInsets.all(10),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Icon(
                        _paymentIcon(payment.type),
                        color: _paymentColor(payment.type, cs),
                      ),
                      const SizedBox(width: 8),
                      Expanded(child: Text(_paymentTitle(payment))),
                      IconButton(
                        tooltip: AppLocalizations.of(context).loanFacilityDeletePayment,
                        color: cs.error,
                        onPressed: widget.enabled
                            ? () => _removePayment(payment.id)
                            : null,
                        icon: const Icon(Icons.delete_outline),
                      ),
                    ],
                  ),
                  Text(_formatPaymentDate(payment.transactionDate)),
                  const SizedBox(height: 8),
                  TextFormField(
                    key: ValueKey('payment-${payment.id}'),
                    initialValue: formatNumberForInput(
                      payment.amount,
                      decimalPlaces: widget.decimalPlaces,
                    ),
                    enabled: widget.enabled,
                    textDirection: TextDirection.ltr,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    inputFormatters: [
                      const EnglishDigitsFormatter(),
                      ThousandsSeparatorInputFormatter(
                        allowDecimal: widget.decimalPlaces > 0,
                      ),
                    ],
                    decoration: InputDecoration(
                      labelText: AppLocalizations.of(context).loanFacilityAmount,
                      suffixText: widget.currencyUnit,
                      border: const OutlineInputBorder(),
                    ),
                    onChanged: (raw) {
                      final amount = parseFormattedNumber(raw);
                      if (amount != null && amount > _epsilon) {
                        _updatePaymentAmount(payment, raw);
                      }
                    },
                    onFieldSubmitted: (raw) =>
                        _updatePaymentAmount(payment, raw),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Widget _buildCompact(ColorScheme cs) {
    return Column(
      children: [
        Expanded(
          child: Row(
            textDirection: TextDirection.rtl,
            children: [
              Expanded(child: _buildAmountAndButtons(cs)),
              Expanded(child: _buildPaymentList(cs)),
            ],
          ),
        ),
        SizedBox(height: 76, child: _buildSummary(cs, horizontal: true)),
      ],
    );
  }

  Widget _buildSummary(ColorScheme cs, {bool horizontal = false}) {
    final figures = [
      _SummaryValue(label: AppLocalizations.of(context).installmentsSummaryTotal, value: _format(widget.invoiceTotal)),
      _SummaryValue(label: AppLocalizations.of(context).quickSalesPayPaidLabel, value: _format(_paid)),
    ];
    final actions = [
      OutlinedButton.icon(
        onPressed: widget.enabled ? widget.onSave : null,
        icon: const Icon(Icons.save_outlined),
        label: Text(AppLocalizations.of(context).submit),
      ),
      FilledButton.icon(
        onPressed: widget.enabled ? widget.onSaveAndPrint : null,
        icon: const Icon(Icons.print_outlined),
        label: Text(AppLocalizations.of(context).qsSubmitAndPrint),
      ),
    ];
    if (horizontal) {
      return Padding(
        padding: const EdgeInsets.all(8),
        child: Row(
          children: [
            ...figures.map((e) => Expanded(child: e)),
            ...actions.map(
              (e) => Padding(
                padding: const EdgeInsetsDirectional.only(start: 8),
                child: e,
              ),
            ),
          ],
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.all(8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ...figures,
          const SizedBox(height: 4),
          Row(
            children: [
              Expanded(child: actions.first),
              const SizedBox(width: 8),
              Expanded(flex: 2, child: actions.last),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildPaymentList(ColorScheme cs) {
    if (widget.payments.isEmpty) {
      return Center(
        child: Text(
          AppLocalizations.of(context).qsDockNoPaymentHasBeenRecordedYet,
          style: TextStyle(color: cs.onSurfaceVariant),
        ),
      );
    }
    return Scrollbar(
      controller: _paymentScroll,
      thumbVisibility: true,
      child: ListView.separated(
        controller: _paymentScroll,
        padding: const EdgeInsets.all(10),
        itemCount: widget.payments.length,
        separatorBuilder: (context, index) =>
            Divider(height: 1, color: cs.outlineVariant),
        itemBuilder: (context, index) {
          final payment = widget.payments[index];
          final paymentColor = _paymentColor(payment.type, cs);
          return SizedBox(
            height: 58,
            child: Row(
              children: [
                Container(
                  width: 38,
                  height: 38,
                  decoration: BoxDecoration(
                    color: paymentColor.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(9),
                  ),
                  alignment: Alignment.center,
                  child: Icon(
                    _paymentIcon(payment.type),
                    color: paymentColor,
                    size: 21,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _paymentTitle(payment),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 2),
                      Row(
                        children: [
                          Icon(
                            Icons.schedule_outlined,
                            size: 14,
                            color: cs.onSurfaceVariant,
                          ),
                          const SizedBox(width: 4),
                          Flexible(
                            child: Text(
                              _formatPaymentDate(payment.transactionDate),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: Theme.of(context).textTheme.labelSmall
                                  ?.copyWith(color: cs.onSurfaceVariant),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                SizedBox(
                  width: 145,
                  child: TextFormField(
                    key: ValueKey('payment-${payment.id}'),
                    initialValue: formatNumberForInput(
                      payment.amount,
                      decimalPlaces: widget.decimalPlaces,
                    ),
                    enabled: widget.enabled,
                    textDirection: TextDirection.ltr,
                    textAlign: TextAlign.end,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    inputFormatters: [
                      const EnglishDigitsFormatter(),
                      ThousandsSeparatorInputFormatter(
                        allowDecimal: widget.decimalPlaces > 0,
                      ),
                    ],
                    decoration: InputDecoration(
                      isDense: true,
                      suffixText: widget.currencyUnit,
                      border: const OutlineInputBorder(),
                    ),
                    onChanged: (value) {
                      final amount = parseFormattedNumber(value);
                      if (amount != null && amount > _epsilon) {
                        _updatePaymentAmount(payment, value);
                      }
                    },
                    onFieldSubmitted: (value) =>
                        _updatePaymentAmount(payment, value),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  tooltip: AppLocalizations.of(context).loanFacilityDeletePayment,
                  onPressed: widget.enabled
                      ? () => _removePayment(payment.id)
                      : null,
                  style: IconButton.styleFrom(
                    foregroundColor: cs.error,
                    backgroundColor: cs.errorContainer,
                    disabledForegroundColor: cs.onSurface.withValues(alpha: .3),
                    disabledBackgroundColor: cs.surfaceContainerHighest,
                  ),
                  icon: const Icon(Icons.delete_outline),
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildAmountAndButtons(ColorScheme cs) {
    return Padding(
      padding: const EdgeInsets.all(10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            controller: _amountController,
            focusNode: _amountFocus,
            enabled: widget.enabled,
            textDirection: TextDirection.ltr,
            textAlign: TextAlign.end,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: [
              const EnglishDigitsFormatter(),
              ThousandsSeparatorInputFormatter(
                allowDecimal: widget.decimalPlaces > 0,
              ),
            ],
            decoration: InputDecoration(
              labelText: AppLocalizations.of(context).workflowFieldPaymentAmount,
              suffixText: widget.currencyUnit,
              isDense: true,
              border: const OutlineInputBorder(),
            ),
          ),
          if (_change > 0 && !widget.mobile)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: InkWell(
                onTap: widget.enabled
                    ? () => unawaited(widget.onConfigureChange())
                    : null,
                borderRadius: BorderRadius.circular(7),
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: cs.errorContainer,
                    borderRadius: BorderRadius.circular(7),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          widget.changeResolution == null
                              ? AppLocalizations.of(context).qsDockAllocateP0P1('${_format(_change)}', '${widget.currencyUnit}')
                              : AppLocalizations.of(context).qsRefundP0CreditP1('${_format(widget.changeResolution!.returnedAmount)}', '${_format(widget.changeResolution!.creditAmount)}'),
                          textAlign: TextAlign.center,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: cs.onErrorContainer,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      Icon(
                        widget.changeResolution == null
                            ? Icons.rule_folder_outlined
                            : Icons.edit_outlined,
                        size: 18,
                        color: cs.onErrorContainer,
                      ),
                    ],
                  ),
                ),
              ),
            ),
          const SizedBox(height: 8),
          Expanded(
            child: _loadingButtons
                ? const Center(child: CircularProgressIndicator())
                : Scrollbar(
                    controller: _buttonScroll,
                    thumbVisibility: _buttons.length > 6,
                    child: GridView.builder(
                      controller: _buttonScroll,
                      gridDelegate: widget.mobile
                          ? const SliverGridDelegateWithFixedCrossAxisCount(
                              crossAxisCount: 2,
                              mainAxisExtent: 84,
                              crossAxisSpacing: 8,
                              mainAxisSpacing: 8,
                            )
                          : const SliverGridDelegateWithMaxCrossAxisExtent(
                              maxCrossAxisExtent: 122,
                              mainAxisExtent: 66,
                              crossAxisSpacing: 8,
                              mainAxisSpacing: 8,
                            ),
                      itemCount: _buttons.length + 1 + (_canUseDigipay ? 1 : 0),
                      itemBuilder: (context, index) {
                        if (_canUseDigipay && index == _buttons.length) {
                          final t = AppLocalizations.of(context);
                          return FilledButton.tonalIcon(
                            onPressed: widget.enabled ? _openDigipay : null,
                            icon: const Icon(Icons.credit_score_outlined),
                            label: Text(
                              t.digipayPayButton,
                              textAlign: TextAlign.center,
                            ),
                          );
                        }
                        if (index == _buttons.length + (_canUseDigipay ? 1 : 0)) {
                          return OutlinedButton.icon(
                            onPressed: widget.enabled
                                ? () => _openEditor()
                                : null,
                            icon: const Icon(Icons.add),
                            label: Text(
                              AppLocalizations.of(context).qsDockDefineButton,
                              textAlign: TextAlign.center,
                            ),
                            style: OutlinedButton.styleFrom(
                              side: BorderSide(
                                color: cs.primary,
                                style: BorderStyle.solid,
                              ),
                            ),
                          );
                        }
                        final button = _buttons[index];
                        final canReorder =
                            !button.isSystem &&
                            (widget.authStore.hasBusinessPermission(
                                  'settings',
                                  'business',
                                ) ||
                                _buttons.every((row) => row.isPersonal));
                        return _PaymentTargetTile(
                          button: button,
                          icon: _buttonIcon(button.targetType),
                          enabled: widget.enabled,
                          onPressed: () => _addPayment(button),
                          onEdit: button.isSystem
                              ? null
                              : () => _openEditor(existing: button),
                          onShortcut: widget.mobile
                              ? null
                              : () => _openShortcutEditor(button),
                          showShortcut: !widget.mobile,
                          onDelete: button.isSystem
                              ? null
                              : () => _deleteButton(button),
                          onMoveBefore: canReorder && index > 0
                              ? () => _moveButton(index, -1)
                              : null,
                          onMoveAfter: canReorder && index < _buttons.length - 1
                              ? () => _moveButton(index, 1)
                              : null,
                        );
                      },
                    ),
                  ),
          ),
        ],
      ),
    );
  }

  Future<void> _deleteButton(QuickSalesPaymentButtonModel button) async {
    final numericId = button.id is num
        ? (button.id as num).toInt()
        : int.tryParse('${button.id}');
    if (numericId == null) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).qsDockDeletePaymentButton),
        content: Text(AppLocalizations.of(context).qsDockDeleteTheP0Button('${button.label}')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      await _service.deletePaymentButton(
        businessId: widget.businessId,
        buttonId: numericId,
      );
      await _loadButtons();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: ErrorExtractor.forContext(e, context),
          isError: true,
        );
      }
    }
  }

  Future<void> _moveButton(int index, int offset) async {
    final destination = index + offset;
    if (index < 0 ||
        index >= _buttons.length ||
        destination < 0 ||
        destination >= _buttons.length) {
      return;
    }
    final next = List<QuickSalesPaymentButtonModel>.from(_buttons);
    final moved = next.removeAt(index);
    next.insert(destination, moved);
    final ids = <int>[];
    for (final button in next) {
      final id = button.id is num
          ? (button.id as num).toInt()
          : int.tryParse('${button.id}');
      if (id == null) return;
      ids.add(id);
    }
    setState(() => _replaceButtons(next));
    try {
      final saved = await _service.reorderPaymentButtons(
        businessId: widget.businessId,
        buttonIds: ids,
      );
      if (mounted) setState(() => _replaceButtons(saved));
    } catch (e) {
      if (!mounted) return;
      await _loadButtons();
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: ErrorExtractor.forContext(e, context),
          isError: true,
        );
      }
    }
  }

  Future<void> _openEditor({QuickSalesPaymentButtonModel? existing}) async {
    Person? selectedPerson;
    if (existing?.targetType == QuickSalesPaymentTargetType.person) {
      try {
        selectedPerson = await PersonService().getPerson(existing!.targetId);
      } catch (_) {}
    }
    if (!mounted) return;
    final changed = await showDialog<bool>(
      context: context,
      builder: (context) => _PaymentButtonEditorDialog(
        businessId: widget.businessId,
        service: _service,
        existing: existing,
        initialPerson: selectedPerson,
        canManageShared: widget.authStore.hasBusinessPermission(
          'settings',
          'business',
        ),
      ),
    );
    if (changed == true) await _loadButtons();
  }

  Future<void> _openShortcutEditor(QuickSalesPaymentButtonModel button) async {
    final changed = await showDialog<bool>(
      context: context,
      builder: (context) => _PaymentShortcutDialog(
        businessId: widget.businessId,
        service: _service,
        button: button,
      ),
    );
    if (changed == true) await _loadButtons();
  }
}

class _DockExpansionHandle extends StatelessWidget {
  final bool expanded;
  final VoidCallback onPressed;

  const _DockExpansionHandle({required this.expanded, required this.onPressed});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Semantics(
      button: true,
      label: expanded ? AppLocalizations.of(context).qsDockCollapsePaymentSection : AppLocalizations.of(context).qsDockExpandPaymentSection,
      child: Material(
        color: cs.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: BorderSide(color: cs.outlineVariant),
        ),
        child: InkWell(
          key: const ValueKey('quick-sales-payment-dock-toggle'),
          onTap: onPressed,
          borderRadius: BorderRadius.circular(10),
          child: SizedBox(
            width: 54,
            height: 24,
            child: Icon(
              expanded ? Icons.keyboard_arrow_down : Icons.keyboard_arrow_up,
              size: 22,
              color: cs.onSurfaceVariant,
            ),
          ),
        ),
      ),
    );
  }
}

class _ResizeHandle extends StatelessWidget {
  final ValueChanged<double> onDrag;
  final ValueChanged<double> onNudge;
  final VoidCallback onDragEnd;
  final VoidCallback onReset;

  const _ResizeHandle({
    required this.onDrag,
    required this.onNudge,
    required this.onDragEnd,
    required this.onReset,
  });

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Focus(
      onKeyEvent: (node, event) {
        if (event is! KeyDownEvent) return KeyEventResult.ignored;
        if (event.logicalKey == LogicalKeyboardKey.arrowLeft) {
          onNudge(24);
          return KeyEventResult.handled;
        }
        if (event.logicalKey == LogicalKeyboardKey.arrowRight) {
          onNudge(-24);
          return KeyEventResult.handled;
        }
        return KeyEventResult.ignored;
      },
      child: MouseRegion(
        cursor: SystemMouseCursors.resizeLeftRight,
        child: GestureDetector(
          onDoubleTap: onReset,
          onHorizontalDragUpdate: (details) => onDrag(details.delta.dx),
          onHorizontalDragEnd: (_) => onDragEnd(),
          child: Semantics(
            label: AppLocalizations.of(context).qsDockResizeButtonsAndPaymentList,
            hint: AppLocalizations.of(context).qsDockYouCanAlsoChangeItWith,
            child: Container(
              width: 12,
              color: Colors.transparent,
              alignment: Alignment.center,
              child: Container(
                width: 3,
                height: 54,
                decoration: BoxDecoration(
                  color: cs.outlineVariant,
                  borderRadius: BorderRadius.circular(3),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _SummaryValue extends StatelessWidget {
  final String label;
  final String value;
  const _SummaryValue({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: TextStyle(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
          Text(value, style: const TextStyle(fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

class _PaymentTargetTile extends StatelessWidget {
  final bool showShortcut;
  final QuickSalesPaymentButtonModel button;
  final IconData icon;
  final bool enabled;
  final VoidCallback onPressed;
  final VoidCallback? onEdit;
  final VoidCallback? onShortcut;
  final VoidCallback? onDelete;
  final VoidCallback? onMoveBefore;
  final VoidCallback? onMoveAfter;

  const _PaymentTargetTile({
    required this.button,
    required this.icon,
    required this.enabled,
    required this.onPressed,
    this.onEdit,
    this.onShortcut,
    this.onDelete,
    this.onMoveBefore,
    this.onMoveAfter,
    this.showShortcut = true,
  });

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Positioned.fill(
          child: OutlinedButton(
            onPressed: enabled ? onPressed : null,
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(icon, size: 20),
                const SizedBox(height: 3),
                Text(
                  button.label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                if (showShortcut &&
                    button.shortcutForPlatform(kIsWeb ? 'web' : 'windows') !=
                        null)
                  Text(
                    '${kIsWeb ? AppLocalizations.of(context).qsDockWeb : AppLocalizations.of(context).qsDockWindows}: ${button.shortcutForPlatform(kIsWeb ? 'web' : 'windows')!}',
                    style: Theme.of(context).textTheme.labelSmall,
                  ),
                if (showShortcut &&
                    button.shortcutProfile(kIsWeb ? 'web' : 'windows').conflict)
                  Text(
                    AppLocalizations.of(context).qsDockShortcutConflict,
                    style: Theme.of(context).textTheme.labelSmall?.copyWith(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
              ],
            ),
          ),
        ),
        if (onEdit != null ||
            onShortcut != null ||
            onDelete != null ||
            onMoveBefore != null ||
            onMoveAfter != null)
          PositionedDirectional(
            top: 0,
            end: 0,
            child: PopupMenuButton<String>(
              enabled: enabled,
              padding: EdgeInsets.zero,
              iconSize: 17,
              tooltip: AppLocalizations.of(context).qsDockManageButton,
              onSelected: (value) {
                switch (value) {
                  case 'edit':
                    onEdit?.call();
                    break;
                  case 'shortcut':
                    onShortcut?.call();
                    break;
                  case 'delete':
                    onDelete?.call();
                    break;
                  case 'before':
                    onMoveBefore?.call();
                    break;
                  case 'after':
                    onMoveAfter?.call();
                    break;
                }
              },
              itemBuilder: (_) => [
                if (onEdit != null)
                  PopupMenuItem(value: 'edit', child: Text(AppLocalizations.of(context).reportTemplateEdit)),
                if (onShortcut != null)
                  PopupMenuItem(
                    value: 'shortcut',
                    child: Text(AppLocalizations.of(context).qsDockPersonalShortcuts),
                  ),
                if (onMoveBefore != null)
                  PopupMenuItem(
                    value: 'before',
                    child: Text(AppLocalizations.of(context).qsDockMoveEarlier),
                  ),
                if (onMoveAfter != null)
                  PopupMenuItem(
                    value: 'after',
                    child: Text(AppLocalizations.of(context).qsDockMoveLater),
                  ),
                if (onDelete != null)
                  PopupMenuItem(value: 'delete', child: Text(AppLocalizations.of(context).reportTemplateDelete)),
              ],
            ),
          ),
      ],
    );
  }
}

class _PaymentButtonEditorDialog extends StatefulWidget {
  final int businessId;
  final QuickSalesService service;
  final QuickSalesPaymentButtonModel? existing;
  final Person? initialPerson;
  final bool canManageShared;

  const _PaymentButtonEditorDialog({
    required this.businessId,
    required this.service,
    required this.existing,
    required this.initialPerson,
    required this.canManageShared,
  });

  @override
  State<_PaymentButtonEditorDialog> createState() =>
      _PaymentButtonEditorDialogState();
}

class _PaymentButtonEditorDialogState
    extends State<_PaymentButtonEditorDialog> {
  late QuickSalesPaymentTargetType _type;
  late final TextEditingController _labelController;
  String? _cashId;
  String? _bankId;
  Person? _person;
  bool _shared = false;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final existing = widget.existing;
    _type = existing?.targetType ?? QuickSalesPaymentTargetType.cashRegister;
    _labelController = TextEditingController(
      text: existing?.targetType == QuickSalesPaymentTargetType.person
          ? ''
          : existing?.label ?? '',
    );
    _shared = existing?.scope == 'business';
    if (existing?.targetType == QuickSalesPaymentTargetType.cashRegister) {
      _cashId = existing!.targetId.toString();
    }
    if (existing?.targetType == QuickSalesPaymentTargetType.bank) {
      _bankId = existing!.targetId.toString();
    }
    _person = widget.initialPerson;
  }

  @override
  void dispose() {
    _labelController.dispose();
    super.dispose();
  }

  int? get _targetId => switch (_type) {
    QuickSalesPaymentTargetType.cashRegister => int.tryParse(_cashId ?? ''),
    QuickSalesPaymentTargetType.bank => int.tryParse(_bankId ?? ''),
    QuickSalesPaymentTargetType.person => _person?.id,
  };

  Future<void> _save() async {
    if (_targetId == null) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).qsDockSelectAPaymentDestination,
        isError: true,
      );
      return;
    }
    setState(() => _saving = true);
    final payload = <String, dynamic>{
      'scope': _shared ? 'business' : 'user',
      'target_type': QuickSalesPaymentButtonModel.targetTypeValue(_type),
      'target_id': _targetId,
      if (_type != QuickSalesPaymentTargetType.person)
        'label': _labelController.text.trim(),
    };
    try {
      final existingId = widget.existing?.id;
      final numericId = existingId is num
          ? existingId.toInt()
          : int.tryParse('$existingId');
      if (numericId == null) {
        await widget.service.createPaymentButton(
          businessId: widget.businessId,
          payload: payload,
        );
      } else {
        await widget.service.updatePaymentButton(
          businessId: widget.businessId,
          buttonId: numericId,
          payload: payload,
        );
      }
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      SnackBarHelper.show(
        context,
        message: ErrorExtractor.forContext(e, context),
        isError: true,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(
        widget.existing == null ? AppLocalizations.of(context).qsDockDefinePaymentButton : AppLocalizations.of(context).qsDockEditPaymentButton,
      ),
      content: SizedBox(
        width: 480,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<QuickSalesPaymentTargetType>(
                initialValue: _type,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).qsDockDestinationType,
                  border: OutlineInputBorder(),
                ),
                items: [
                  DropdownMenuItem(
                    value: QuickSalesPaymentTargetType.cashRegister,
                    child: Text(AppLocalizations.of(context).cashBox),
                  ),
                  DropdownMenuItem(
                    value: QuickSalesPaymentTargetType.bank,
                    child: Text(AppLocalizations.of(context).accountTypeBank),
                  ),
                  DropdownMenuItem(
                    value: QuickSalesPaymentTargetType.person,
                    child: Text(AppLocalizations.of(context).person),
                  ),
                ],
                onChanged: _saving
                    ? null
                    : (value) => setState(() => _type = value!),
              ),
              const SizedBox(height: 12),
              if (_type == QuickSalesPaymentTargetType.cashRegister)
                CashRegisterComboboxWidget(
                  businessId: widget.businessId,
                  selectedRegisterId: _cashId,
                  dense: true,
                  isRequired: true,
                  onChanged: (value) => setState(() => _cashId = value?.id),
                )
              else if (_type == QuickSalesPaymentTargetType.bank)
                BankAccountComboboxWidget(
                  businessId: widget.businessId,
                  selectedAccountId: _bankId,
                  dense: true,
                  isRequired: true,
                  onChanged: (value) => setState(() => _bankId = value?.id),
                )
              else
                PersonComboboxWidget(
                  businessId: widget.businessId,
                  selectedPerson: _person,
                  dense: true,
                  isRequired: true,
                  onChanged: (value) => setState(() => _person = value),
                ),
              if (_type != QuickSalesPaymentTargetType.person) ...[
                const SizedBox(height: 12),
                TextField(
                  controller: _labelController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).qsDockButtonTitleOptional,
                    border: OutlineInputBorder(),
                  ),
                ),
              ],
              if (widget.canManageShared)
                SwitchListTile.adaptive(
                  key: const ValueKey('quick-sales-payment-shared-switch'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(AppLocalizations.of(context).qsDockShowForAllUsers),
                  subtitle: Text(
                    _shared
                        ? AppLocalizations.of(context).qsDockThisButtonIsShownToEvery
                        : AppLocalizations.of(context).qsDockThisButtonIsShownOnlyTo,
                  ),
                  value: _shared,
                  onChanged: _saving
                      ? null
                      : (value) => setState(() => _shared = value),
                ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context, false),
          child: Text(AppLocalizations.of(context).cancel),
        ),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Text(AppLocalizations.of(context).save),
        ),
      ],
    );
  }
}

class _PaymentShortcutDialog extends StatefulWidget {
  final int businessId;
  final QuickSalesService service;
  final QuickSalesPaymentButtonModel button;

  const _PaymentShortcutDialog({
    required this.businessId,
    required this.service,
    required this.button,
  });

  @override
  State<_PaymentShortcutDialog> createState() => _PaymentShortcutDialogState();
}

class _PaymentShortcutDialogState extends State<_PaymentShortcutDialog> {
  late final Map<String, TextEditingController> _controllers;
  late final Map<String, String> _modes;
  String _platform = kIsWeb ? 'web' : 'windows';
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _controllers = {
      for (final platform in const ['windows', 'web'])
        platform: TextEditingController(
          text: widget.button.shortcutProfile(platform).userShortcut ?? '',
        ),
    };
    _modes = {
      for (final platform in const ['windows', 'web'])
        platform: _initialMode(widget.button.shortcutProfile(platform)),
    };
  }

  String _initialMode(QuickSalesShortcutProfile profile) =>
      profile.userShortcutDisabled
      ? 'disabled'
      : profile.userShortcut != null
      ? 'custom'
      : 'inherit';

  @override
  void dispose() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      await widget.service.updatePaymentButtonShortcuts(
        businessId: widget.businessId,
        buttonId: widget.button.id,
        platforms: {
          for (final platform in const ['windows', 'web'])
            platform: {
              'mode': _modes[platform]!,
              'shortcut': _modes[platform] == 'custom'
                  ? _controllers[platform]!.text.trim()
                  : null,
            },
        },
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      SnackBarHelper.show(
        context,
        message: ErrorExtractor.forContext(e, context),
        isError: true,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final profile = widget.button.shortcutProfile(_platform);
    final mode = _modes[_platform]!;
    return AlertDialog(
      title: Text(AppLocalizations.of(context).qsDockPersonalShortcutsP0('${widget.button.label}')),
      content: SizedBox(
        width: 470,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SegmentedButton<String>(
              segments: [
                ButtonSegment(
                  value: 'windows',
                  icon: Icon(Icons.desktop_windows_outlined),
                  label: Text(AppLocalizations.of(context).qsDockWindows),
                ),
                ButtonSegment(
                  value: 'web',
                  icon: Icon(Icons.language_outlined),
                  label: Text(AppLocalizations.of(context).qsDockWeb),
                ),
              ],
              selected: {_platform},
              onSelectionChanged: _saving
                  ? null
                  : (value) => setState(() => _platform = value.first),
            ),
            const SizedBox(height: 12),
            if (profile.defaultShortcut != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Text(
                  AppLocalizations.of(context).qsDockBusinessDefaultP0('${profile.defaultShortcut}'),
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
            RadioGroup<String>(
              groupValue: mode,
              onChanged: (value) {
                if (!_saving) {
                  setState(() => _modes[_platform] = value ?? 'inherit');
                }
              },
              child: Column(
                children: [
                  RadioListTile<String>(
                    value: 'inherit',
                    title: Text(
                      profile.defaultShortcut == null
                          ? AppLocalizations.of(context).qsDockUseTheBusinessDefaultNoShortcut
                          : AppLocalizations.of(context).qsDockUseTheBusinessDefault,
                    ),
                    contentPadding: EdgeInsets.zero,
                  ),
                  RadioListTile<String>(
                    value: 'custom',
                    title: Text(AppLocalizations.of(context).qsDockMyPersonalShortcut),
                    contentPadding: EdgeInsets.zero,
                  ),
                  RadioListTile<String>(
                    value: 'disabled',
                    title: Text(AppLocalizations.of(context).qsDockNoShortcutForMe),
                    contentPadding: EdgeInsets.zero,
                  ),
                ],
              ),
            ),
            if (mode == 'custom') ...[
              const SizedBox(height: 8),
              _ShortcutRecorderField(
                controller: _controllers[_platform]!,
                enabled: !_saving,
                platform: _platform,
              ),
            ],
            if (_platform == 'web') ...[
              const SizedBox(height: 8),
              Text(
                AppLocalizations.of(context).qsDockAWebShortcutMustIncludeCtrl,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context, false),
          child: Text(AppLocalizations.of(context).cancel),
        ),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Text(AppLocalizations.of(context).save),
        ),
      ],
    );
  }
}

class _ShortcutRecorderField extends StatefulWidget {
  final TextEditingController controller;
  final bool enabled;
  final String platform;

  const _ShortcutRecorderField({
    required this.controller,
    required this.enabled,
    this.platform = 'windows',
  });

  @override
  State<_ShortcutRecorderField> createState() => _ShortcutRecorderFieldState();
}

class _ShortcutRecorderFieldState extends State<_ShortcutRecorderField> {
  final FocusNode _focusNode = FocusNode();
  bool _manualEntry = false;

  @override
  void dispose() {
    _focusNode.dispose();
    super.dispose();
  }

  bool _isModifier(LogicalKeyboardKey key) =>
      key == LogicalKeyboardKey.controlLeft ||
      key == LogicalKeyboardKey.controlRight ||
      key == LogicalKeyboardKey.metaLeft ||
      key == LogicalKeyboardKey.metaRight ||
      key == LogicalKeyboardKey.altLeft ||
      key == LogicalKeyboardKey.altRight ||
      key == LogicalKeyboardKey.shiftLeft ||
      key == LogicalKeyboardKey.shiftRight;

  KeyEventResult _record(KeyEvent event) {
    if (_manualEntry || !widget.enabled || event is! KeyDownEvent) {
      return KeyEventResult.ignored;
    }
    final key = event.logicalKey;
    if (_isModifier(key)) return KeyEventResult.handled;
    if (key == LogicalKeyboardKey.escape) {
      _focusNode.unfocus();
      return KeyEventResult.handled;
    }
    if (key == LogicalKeyboardKey.backspace ||
        key == LogicalKeyboardKey.delete) {
      setState(widget.controller.clear);
      return KeyEventResult.handled;
    }
    final keyLabel = key.keyLabel.trim().toUpperCase();
    if (keyLabel.isEmpty) return KeyEventResult.ignored;
    final keyboard = HardwareKeyboard.instance;
    final parts = <String>[
      if (keyboard.isControlPressed || keyboard.isMetaPressed) 'CTRL',
      if (keyboard.isAltPressed) 'ALT',
      if (keyboard.isShiftPressed) 'SHIFT',
      keyLabel,
    ];
    final value = parts.join('+');
    setState(() {
      widget.controller.value = TextEditingValue(
        text: value,
        selection: TextSelection.collapsed(offset: value.length),
      );
    });
    return KeyEventResult.handled;
  }

  void _toggleMode() {
    setState(() => _manualEntry = !_manualEntry);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && widget.enabled) _focusNode.requestFocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final isWeb = widget.platform == 'web';
    return Focus(
      onKeyEvent: (_, event) => _record(event),
      child: TextField(
        controller: widget.controller,
        focusNode: _focusNode,
        enabled: widget.enabled,
        readOnly: !_manualEntry,
        textDirection: TextDirection.ltr,
        textCapitalization: TextCapitalization.characters,
        decoration: InputDecoration(
          labelText: AppLocalizations.of(context).qsDockShortcutKeyP0Optional('${isWeb ? AppLocalizations.of(context).qsDockWeb : AppLocalizations.of(context).qsDockWindows}'),
          hintText: _manualEntry
              ? (isWeb ? AppLocalizations.of(context).qsDockForExampleAlt1 : AppLocalizations.of(context).qsDockForExampleF12OrAltR)
              : AppLocalizations.of(context).qsDockClickHereAndPressTheKeys,
          helperText: _manualEntry
              ? AppLocalizations.of(context).qsDockManualEntryIsOn
              : AppLocalizations.of(context).qsDockPressBackspaceToClear,
          helperMaxLines: 2,
          border: const OutlineInputBorder(),
          prefixIcon: const Icon(Icons.keyboard_outlined),
          suffixIcon: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (widget.controller.text.isNotEmpty)
                IconButton(
                  tooltip: AppLocalizations.of(context).qsDockClearShortcut,
                  onPressed: widget.enabled
                      ? () => setState(widget.controller.clear)
                      : null,
                  icon: const Icon(Icons.clear),
                ),
              TextButton(
                onPressed: widget.enabled ? _toggleMode : null,
                child: Text(_manualEntry ? AppLocalizations.of(context).qsDockCaptureKey : AppLocalizations.of(context).oaCustomParty),
              ),
            ],
          ),
        ),
        onChanged: (_) => setState(() {}),
        onTap: () {
          if (!_manualEntry) {
            widget.controller.selection = TextSelection(
              baseOffset: 0,
              extentOffset: widget.controller.text.length,
            );
          }
        },
      ),
    );
  }
}
