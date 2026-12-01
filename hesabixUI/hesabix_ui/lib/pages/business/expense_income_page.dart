import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:uuid/uuid.dart';
import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../widgets/date_input_field.dart';
import '../../widgets/invoice/invoice_transactions_widget.dart';
import '../../widgets/invoice/account_tree_combobox_widget.dart';
import '../../models/invoice_type_model.dart';
import '../../models/invoice_transaction.dart';
import '../../models/account_model.dart';
import '../../models/expense_income_document.dart' as expense;
import '../../utils/number_formatters.dart';
import '../../services/expense_income_service.dart';
import '../../core/api_client.dart';
import '../../utils/number_normalizer.dart';
import '../../widgets/banking/currency_picker_widget.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/responsive_helper.dart';
import '../../constants/frequent_description_scope.dart';
import '../../widgets/inputs/frequent_description_text_field.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class ExpenseIncomePage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController calendarController;
  final ApiClient apiClient;
  const ExpenseIncomePage({super.key, required this.businessId, required this.authStore, required this.calendarController, required this.apiClient});

  @override
  State<ExpenseIncomePage> createState() => _ExpenseIncomePageState();
}

class _ExpenseIncomePageState extends State<ExpenseIncomePage> {
  // uuid reserved for future draft IDs if needed
  DateTime _docDate = DateTime.now();
  String _docType = 'expense';
  int? _currencyId;
  final _descriptionController = TextEditingController();

  final List<_ItemLine> _itemLines = <_ItemLine>[];
  final List<_TxLine> _txLines = <_TxLine>[];

  @override
  void initState() {
    super.initState();
    _currencyId = widget.authStore.currentBusiness?.defaultCurrency?.id;
  }

  @override
  void dispose() {
    _descriptionController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(AppLocalizations.of(context).expenseAndIncome, style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
                        const SizedBox(height: 12),
                        SegmentedButton<String>(
                          segments: [
                            ButtonSegment<String>(value: 'expense', label: Text(AppLocalizations.of(context).documentTypeExpense)),
                            ButtonSegment<String>(value: 'income', label: Text(AppLocalizations.of(context).documentTypeIncome)),
                          ],
                          selected: {_docType},
                          onSelectionChanged: (s) => setState(() => _docType = s.first),
                        ),
                        const SizedBox(height: 12),
                        DateInputField(
                          value: _docDate,
                          calendarController: widget.calendarController,
                          onChanged: (d) => setState(() => _docDate = d ?? DateTime.now()),
                          labelText: AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
                          hintText: AppLocalizations.of(context).selectDate,
                        ),
                        const SizedBox(height: 12),
                        CurrencyPickerWidget(
                          businessId: widget.businessId,
                          selectedCurrencyId: _currencyId,
                          onChanged: (currencyId) => setState(() => _currencyId = currencyId),
                          label: AppLocalizations.of(context).loanFacilitySummaryCurrency,
                          hintText: AppLocalizations.of(context).loanFacilityFieldCurrencyHint,
                        ),
                      ],
                    );
                  } else {
                    return Row(
                      children: [
                        Expanded(
                          child: Text(AppLocalizations.of(context).expenseAndIncome, style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
                        ),
                        SegmentedButton<String>(
                          segments: [
                            ButtonSegment<String>(value: 'expense', label: Text(AppLocalizations.of(context).documentTypeExpense)),
                            ButtonSegment<String>(value: 'income', label: Text(AppLocalizations.of(context).documentTypeIncome)),
                          ],
                          selected: {_docType},
                          onSelectionChanged: (s) => setState(() => _docType = s.first),
                        ),
                        const SizedBox(width: 12),
                        SizedBox(
                          width: 220,
                          child: DateInputField(
                            value: _docDate,
                            calendarController: widget.calendarController,
                            onChanged: (d) => setState(() => _docDate = d ?? DateTime.now()),
                            labelText: AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
                            hintText: AppLocalizations.of(context).selectDate,
                          ),
                        ),
                        const SizedBox(width: 12),
                        SizedBox(
                          width: 220,
                          child: CurrencyPickerWidget(
                            businessId: widget.businessId,
                            selectedCurrencyId: _currencyId,
                            onChanged: (currencyId) => setState(() => _currencyId = currencyId),
                            label: AppLocalizations.of(context).loanFacilitySummaryCurrency,
                            hintText: AppLocalizations.of(context).loanFacilityFieldCurrencyHint,
                          ),
                        ),
                      ],
                    );
                  }
                },
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: FrequentDescriptionTextField(
                businessId: widget.businessId,
                scope: FrequentDescriptionScope.expenseIncome,
                controller: _descriptionController,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).rpDocumentDescription,
                  hintText: AppLocalizations.of(context).rpOptionalDescription,
                  border: OutlineInputBorder(),
                ),
                maxLines: 2,
              ),
            ),
            const Divider(height: 1),
            Expanded(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final isMobile = ResponsiveHelper.isMobile(context);
                  if (isMobile) {
                    // موبایل: Column layout
                    return Column(
                      children: [
                        Expanded(
                          child: _ItemsPanel(
                            businessId: widget.businessId,
                            lines: _itemLines,
                            documentType: _docType,
                            onChanged: (ls) => setState(() {
                              _itemLines
                                ..clear()
                                ..addAll(ls);
                            }),
                          ),
                        ),
                        const Divider(height: 1),
                        Expanded(
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: InvoiceTransactionsWidget(
                              transactions: const <InvoiceTransaction>[],
                              onChanged: (txs) => setState(() {
                                _txLines
                                  ..clear()
                                  ..addAll(txs.map(_TxLine.fromInvoiceTransaction));
                              }),
                              businessId: widget.businessId,
                              calendarController: widget.calendarController,
                              invoiceType: _docType == 'income' ? InvoiceType.sales : InvoiceType.purchase,
                              selectedCurrencyId: _currencyId,
                              authStore: widget.authStore,
                            ),
                          ),
                        ),
                      ],
                    );
                  } else {
                    // دسکتاپ/تبلت: Row layout
                    return Row(
                      children: [
                        // پنل سطرهای حساب (هزینه/درآمد)
                        Expanded(
                          child: _ItemsPanel(
                            businessId: widget.businessId,
                            lines: _itemLines,
                            documentType: _docType,
                            onChanged: (ls) => setState(() {
                              _itemLines
                                ..clear()
                                ..addAll(ls);
                            }),
                          ),
                        ),
                        const VerticalDivider(width: 1),
                        // پنل سطرهای طرف‌حساب (بازاستفاده از ویجت تراکنش‌ها)
                        Expanded(
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: InvoiceTransactionsWidget(
                              transactions: const <InvoiceTransaction>[],
                              onChanged: (txs) => setState(() {
                                _txLines
                                  ..clear()
                                  ..addAll(txs.map(_TxLine.fromInvoiceTransaction));
                              }),
                              businessId: widget.businessId,
                              calendarController: widget.calendarController,
                              invoiceType: _docType == 'income' ? InvoiceType.sales : InvoiceType.purchase,
                              selectedCurrencyId: _currencyId,
                              authStore: widget.authStore,
                            ),
                          ),
                        ),
                      ],
                    );
                  }
                },
              ),
            ),
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Wrap(
                          spacing: 16,
                          runSpacing: 8,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            _chip(context, AppLocalizations.of(context).stV3ItemsTotal, _sumItems()),
                            _chip(context, AppLocalizations.of(context).expIncPersonTotal, _sumTxs()),
                            _chip(context, AppLocalizations.of(context).rpDifference, (_docType == 'income' ? _sumTxs() - _sumItems() : _sumItems() - _sumTxs()), isError: _sumItems() != _sumTxs()),
                          ],
                        ),
                        Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: _buildBalanceActionButtons(),
                        ),
                      ],
                    ),
                  ),
                  TextButton(onPressed: () => Navigator.pop(context), child: Text(AppLocalizations.of(context).cancel)),
                  const SizedBox(width: 8),
                  FilledButton.icon(onPressed: _canSave ? _save : null, icon: const Icon(Icons.save), label: Text(AppLocalizations.of(context).submit)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  static const double _balanceEpsilon = 1e-6;

  double _sumItems() => _itemLines.fold<double>(0, (p, e) => p + e.amount);
  double _sumTxs() => _txLines.fold<double>(0, (p, e) => p + e.amount);
  bool get _canSave => _currencyId != null && _itemLines.isNotEmpty && _txLines.isNotEmpty && _sumItems() == _sumTxs();

  void _onBalanceFavoringItemsColumn() {
    if (_txLines.isEmpty) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).expIncAtLeastOnePersonRowIs,
      );
      return;
    }
    final add = _sumItems() - _sumTxs();
    if (add.abs() < _balanceEpsilon) return;
    final last = _txLines.length - 1;
    final newAmt = _txLines[last].amount + add;
    if (newAmt < -_balanceEpsilon) {
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).expIncFTheLastCounterpartyRowAmountWould,
      );
      return;
    }
    setState(() {
      _txLines[last] = _txLines[last].copyWith(amount: newAmt);
    });
  }

  void _onBalanceFavoringCounterpartiesColumn() {
    if (_itemLines.isEmpty) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).expIncAtLeastOneItemRowIs,
      );
      return;
    }
    final add = _sumTxs() - _sumItems();
    if (add.abs() < _balanceEpsilon) return;
    final last = _itemLines.length - 1;
    final newAmt = _itemLines[last].amount + add;
    if (newAmt < -_balanceEpsilon) {
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).expIncFTheLastItemRowAmountWould,
      );
      return;
    }
    setState(() {
      _itemLines[last] = _itemLines[last].copyWith(amount: newAmt);
    });
  }

  Widget _buildBalanceActionButtons() {
    if ((_sumItems() - _sumTxs()).abs() < _balanceEpsilon) {
      return const SizedBox.shrink();
    }
    if (_itemLines.isEmpty || _txLines.isEmpty) {
      return const SizedBox.shrink();
    }
    final addToTx = _sumItems() - _sumTxs();
    final lastT = _txLines.length - 1;
    final canMatchItems = _txLines[lastT].amount + addToTx >= -_balanceEpsilon;
    final addToItem = _sumTxs() - _sumItems();
    final lastI = _itemLines.length - 1;
    final canMatchTx = _itemLines[lastI].amount + addToItem >= -_balanceEpsilon;
    return Wrap(
      spacing: 8,
      runSpacing: 4,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        OutlinedButton.icon(
          onPressed: canMatchItems ? _onBalanceFavoringItemsColumn : null,
          icon: const Icon(Icons.receipt_long, size: 18),
          label: Text(AppLocalizations.of(context).expIncMatchItems),
        ),
        OutlinedButton.icon(
          onPressed: canMatchTx ? _onBalanceFavoringCounterpartiesColumn : null,
          icon: const Icon(Icons.payments, size: 18),
          label: Text(AppLocalizations.of(context).expIncMatchPerson),
        ),
      ],
    );
  }

  Future<void> _save() async {
    showDialog(context: context, barrierDismissible: false, builder: (_) => const Center(child: CircularProgressIndicator()));
    try {
      final service = ExpenseIncomeService(widget.apiClient);
      final itemLinesData = _itemLines
          .map(
            (line) => expense.ItemLineData(
              accountId: line.account?.id,
              accountName: line.account?.displayName,
              amount: line.amount,
              description: line.description,
            ),
          )
          .toList();
      final counterpartyLinesData = _txLines.map((line) => line.toCounterpartyData()).toList();
      await service.create(
        businessId: widget.businessId,
        documentType: _docType,
        documentDate: _docDate,
        currencyId: _currencyId!,
        description: _descriptionController.text.trim(),
        itemLines: itemLinesData,
        counterpartyLines: counterpartyLinesData,
      );
      if (!mounted) return;
      Navigator.pop(context); // loading
      SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).expIncDocumentPosted);
    } catch (e) {
      if (!mounted) return;
      Navigator.pop(context); // loading
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }
}

class _ItemsPanel extends StatelessWidget {
  final int businessId;
  final List<_ItemLine> lines;
  final ValueChanged<List<_ItemLine>> onChanged;
  final String documentType; // 'expense' | 'income'
  const _ItemsPanel({required this.businessId, required this.lines, required this.onChanged, required this.documentType});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(child: Text(AppLocalizations.of(context).expIncExpenseIncomeItems)),
              IconButton(
                onPressed: () {
                  final newLines = List<_ItemLine>.from(lines);
                  newLines.add(_ItemLine.empty());
                  onChanged(newLines);
                },
                icon: const Icon(Icons.add),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Expanded(
            child: lines.isEmpty
                ? Center(child: Text(AppLocalizations.of(context).expIncNoItemsYet))
                : ListView.separated(
                    itemCount: lines.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (ctx, i) => _ItemTile(
                      businessId: businessId,
                      documentType: documentType,
                      line: lines[i],
                      onChanged: (l) {
                        final newLines = List<_ItemLine>.from(lines);
                        newLines[i] = l;
                        onChanged(newLines);
                      },
                      onDelete: () {
                        final newLines = List<_ItemLine>.from(lines);
                        newLines.removeAt(i);
                        onChanged(newLines);
                      },
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}

class _ItemTile extends StatefulWidget {
  final int businessId;
  final String documentType; // 'expense' | 'income'
  final _ItemLine line;
  final ValueChanged<_ItemLine> onChanged;
  final VoidCallback onDelete;
  const _ItemTile({required this.businessId, required this.documentType, required this.line, required this.onChanged, required this.onDelete});

  @override
  State<_ItemTile> createState() => _ItemTileState();
}

class _ItemTileState extends State<_ItemTile> {
  final _amountController = TextEditingController();
  final _descController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _amountController.text = widget.line.amount == 0 ? '' : widget.line.amount.toStringAsFixed(0);
    _descController.text = widget.line.description ?? '';
  }

  @override
  void dispose() {
    _amountController.dispose();
    _descController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          children: [
            Row(
              children: [
                Expanded(
                  child: AccountTreeComboboxWidget(
                    businessId: widget.businessId,
                    selectedAccount: widget.line.account,
                    documentTypeFilter: widget.documentType,
                    onChanged: (acc) => widget.onChanged(widget.line.copyWith(account: acc)),
                    label: AppLocalizations.of(context).docDlgAccount2,
                    hintText: AppLocalizations.of(context).expIncSelectExpenseIncomeAccount,
                    isRequired: true,
                  ),
                ),
                const SizedBox(width: 8),
                SizedBox(
                  width: 180,
                  child: TextFormField(
                    controller: _amountController,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).loanFacilityAmount, hintText: '1,000,000'),
                    keyboardType: TextInputType.number,
                    inputFormatters: [
                      EnglishDigitsFormatter(),
                      FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
                    ],
                    onChanged: (v) {
                      final val = double.tryParse(v.replaceAll(',', '')) ?? 0;
                      widget.onChanged(widget.line.copyWith(amount: val));
                    },
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(onPressed: widget.onDelete, icon: const Icon(Icons.delete_outline)),
              ],
            ),
            const SizedBox(height: 8),
            TextFormField(
              controller: _descController,
              decoration: InputDecoration(labelText: AppLocalizations.of(context).reportTemplateFieldDescription),
              onChanged: (v) => widget.onChanged(widget.line.copyWith(description: v.trim().isEmpty ? null : v.trim())),
            ),
          ],
        ),
      ),
    );
  }
}

class _ItemLine {
  final Account? account;
  final double amount;
  final String? description;
  const _ItemLine({this.account, required this.amount, this.description});
  factory _ItemLine.empty() => const _ItemLine(amount: 0);
  _ItemLine copyWith({Account? account, double? amount, String? description}) => _ItemLine(
        account: account ?? this.account,
        amount: amount ?? this.amount,
        description: description ?? this.description,
      );
}

class _TxLine {
  final String id;
  final DateTime date;
  final String type; // bank|cash_register|petty_cash|check|check_expense|person|account
  final double amount;
  final double? commission;
  final String? description;
  final String? bankId;
  final String? bankName;
  final String? cashRegisterId;
  final String? cashRegisterName;
  final String? pettyCashId;
  final String? pettyCashName;
  final String? checkId;
  final String? checkNumber;
  final String? personId;
  final String? personName;
  final String? accountId;
  final String? accountName;

  _TxLine({
    required this.id,
    required this.date,
    required this.type,
    required this.amount,
    this.commission,
    this.description,
    this.bankId,
    this.bankName,
    this.cashRegisterId,
    this.cashRegisterName,
    this.pettyCashId,
    this.pettyCashName,
    this.checkId,
    this.checkNumber,
    this.personId,
    this.personName,
    this.accountId,
    this.accountName,
  });

  expense.CounterpartyLineData toCounterpartyData() {
    final mappedType = expense.TransactionType.fromValue(type) ?? expense.TransactionType.person;
    int? parseId(String? value) => value == null || value.isEmpty ? null : int.tryParse(value);
    return expense.CounterpartyLineData(
      transactionType: mappedType,
      amount: amount,
      transactionDate: date,
      description: description,
      commission: commission,
      bankAccountId: parseId(bankId),
      bankAccountName: bankName,
      cashRegisterId: parseId(cashRegisterId),
      cashRegisterName: cashRegisterName,
      pettyCashId: parseId(pettyCashId),
      pettyCashName: pettyCashName,
      checkId: parseId(checkId),
      checkNumber: checkNumber,
      personId: parseId(personId),
      personName: personName,
      accountId: parseId(accountId),
      accountName: accountName,
    );
  }

  factory _TxLine.fromInvoiceTransaction(InvoiceTransaction tx) => _TxLine(
        id: tx.id.isNotEmpty ? tx.id : const Uuid().v4(),
        date: tx.transactionDate,
        type: tx.type.value,
        amount: tx.amount.toDouble(),
        commission: tx.commission?.toDouble(),
        description: tx.description,
        bankId: tx.bankId,
        bankName: tx.bankName,
        cashRegisterId: tx.cashRegisterId,
        cashRegisterName: tx.cashRegisterName,
        pettyCashId: tx.pettyCashId,
        pettyCashName: tx.pettyCashName,
        checkId: tx.checkId,
        checkNumber: tx.checkNumber,
        personId: tx.personId,
        personName: tx.personName,
        accountId: tx.accountId,
        accountName: tx.accountName,
      );

  _TxLine copyWith({
    String? id,
    DateTime? date,
    String? type,
    double? amount,
    double? commission,
    String? description,
    String? bankId,
    String? bankName,
    String? cashRegisterId,
    String? cashRegisterName,
    String? pettyCashId,
    String? pettyCashName,
    String? checkId,
    String? checkNumber,
    String? personId,
    String? personName,
    String? accountId,
    String? accountName,
  }) {
    return _TxLine(
      id: id ?? this.id,
      date: date ?? this.date,
      type: type ?? this.type,
      amount: amount ?? this.amount,
      commission: commission ?? this.commission,
      description: description ?? this.description,
      bankId: bankId ?? this.bankId,
      bankName: bankName ?? this.bankName,
      cashRegisterId: cashRegisterId ?? this.cashRegisterId,
      cashRegisterName: cashRegisterName ?? this.cashRegisterName,
      pettyCashId: pettyCashId ?? this.pettyCashId,
      pettyCashName: pettyCashName ?? this.pettyCashName,
      checkId: checkId ?? this.checkId,
      checkNumber: checkNumber ?? this.checkNumber,
      personId: personId ?? this.personId,
      personName: personName ?? this.personName,
      accountId: accountId ?? this.accountId,
      accountName: accountName ?? this.accountName,
    );
  }
}

Widget _chip(BuildContext context, String label, double value, {bool isError = false}) {
  return Chip(
    label: Text('$label: ${formatWithThousands(value)}'),
    backgroundColor: isError ? SemanticColorResolver.negative(context).withValues(alpha: 0.18) : Colors.grey.shade200,
  );
}


