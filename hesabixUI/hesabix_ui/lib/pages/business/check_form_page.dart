import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../core/date_utils.dart';
import '../../widgets/invoice/person_combobox_widget.dart';
import '../../widgets/date_input_field.dart';
import '../../widgets/banking/currency_picker_widget.dart';
import '../../services/check_service.dart';
import '../../services/person_service.dart';
import '../../models/person_model.dart';
import '../../utils/number_normalizer.dart';
import '../../utils/number_formatters.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/responsive_helper.dart';
import '../../constants/frequent_description_scope.dart';
import '../../widgets/inputs/frequent_description_text_field.dart';

class CheckFormDialog extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final int? checkId; // null => new, not null => edit
  final CalendarController? calendarController;
  final VoidCallback? onSuccess;

  const CheckFormDialog({
    super.key,
    required this.businessId,
    required this.authStore,
    this.checkId,
    this.calendarController,
    this.onSuccess,
  });

  @override
  State<CheckFormDialog> createState() => _CheckFormDialogState();
}

// Keep the old class name for backward compatibility with routing
class CheckFormPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final int? checkId;
  final CalendarController? calendarController;

  const CheckFormPage({
    super.key,
    required this.businessId,
    required this.authStore,
    this.checkId,
    this.calendarController,
  });

  @override
  State<CheckFormPage> createState() => _CheckFormPageState();
}

class _CheckFormPageState extends State<CheckFormPage> {
  @override
  Widget build(BuildContext context) {
    return CheckFormDialog(
      businessId: widget.businessId,
      authStore: widget.authStore,
      checkId: widget.checkId,
      calendarController: widget.calendarController,
      onSuccess: () => Navigator.of(context).maybePop(),
    );
  }
}

class _CheckFormDialogState extends State<CheckFormDialog> {
  final _service = CheckService();
  final _personService = PersonService();

  String? _type; // 'received' | 'transferred'
  DateTime? _issueDate;
  DateTime? _dueDate;
  int? _currencyId;
  Person? _selectedPerson;
  DateTime? _documentDate;

  final _checkNumberCtrl = TextEditingController();
  final _sayadCtrl = TextEditingController();
  final _bankCtrl = TextEditingController();
  final _branchCtrl = TextEditingController();
  final _amountCtrl = TextEditingController();
  final _docDescCtrl = TextEditingController();

  bool _loading = false;
  bool _isFormattingAmount = false;

  @override
  void initState() {
    super.initState();
    _type = 'received';
    _currencyId = widget.authStore.selectedCurrencyId;
    _issueDate = DateTime.now();
    _dueDate = DateTime.now();
    _documentDate = _issueDate;
    if (widget.checkId != null) {
      _loadData();
    }
    _amountCtrl.addListener(_handleAmountInput);
  }

  @override
  void dispose() {
    _checkNumberCtrl.dispose();
    _sayadCtrl.dispose();
    _bankCtrl.dispose();
    _branchCtrl.dispose();
    _amountCtrl.removeListener(_handleAmountInput);
    _amountCtrl.dispose();
    _docDescCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadData() async {
    setState(() => _loading = true);
    try {
      final data = await _service.getById(widget.checkId!);
      final personId = data['person_id'] as int?;

      // بارگذاری شخص اگر person_id وجود داشته باشد
      Person? loadedPerson;
      if (personId != null) {
        try {
          loadedPerson = await _personService.getPerson(personId);
        } catch (e) {
          // اگر شخص پیدا نشد، ادامه می‌دهیم بدون شخص
        }
      }

      if (!mounted) return;
      setState(() {
        _type = (data['type'] as String?) ?? 'received';
        _checkNumberCtrl.text = (data['check_number'] ?? '') as String;
        _sayadCtrl.text = (data['sayad_code'] ?? '') as String;
        _bankCtrl.text = (data['bank_name'] ?? '') as String;
        _branchCtrl.text = (data['branch_name'] ?? '') as String;
        final amount = data['amount'];
        _amountCtrl.text = amount == null ? '' : amount.toString();
        _formatAmountControllerValue();
        _issueDate = HesabixDateUtils.parseApiDate(data['issue_date'], rawValue: data['issue_date_raw']) ?? _issueDate;
        _dueDate = HesabixDateUtils.parseApiDate(data['due_date'], rawValue: data['due_date_raw']) ?? _dueDate;
        _currencyId = (data['currency_id'] is int) ? data['currency_id'] as int : _currencyId;
        _selectedPerson = loadedPerson;
      });
    } catch (e) {
      if (mounted) {
        _showError(AppLocalizations.of(context).chkDetErrorLoadingCheckDetailsP0('${ErrorExtractor.forContext(e, context)}'));
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _handleAmountInput() {
    if (_isFormattingAmount) return;
    _formatAmountControllerValue();
  }

  void _formatAmountControllerValue() {
    final raw = _amountCtrl.text.replaceAll(',', '').trim();
    if (raw.isEmpty) {
      _amountCtrl.value = TextEditingValue(text: '', selection: const TextSelection.collapsed(offset: 0));
      return;
    }

    final normalized = toEnglishDigits(raw);
    final value = num.tryParse(normalized);
    if (value == null) return;

    final formatted = formatWithThousands(value);
    if (formatted == _amountCtrl.text) return;

    _isFormattingAmount = true;
    _amountCtrl.value = TextEditingValue(
      text: formatted,
      selection: TextSelection.collapsed(offset: formatted.length),
    );
    _isFormattingAmount = false;
  }

  String? _validate() {
    if (_type != 'received' && _type != 'transferred') return AppLocalizations.of(context).chkFormChequeTypeIsRequired;
    if (_selectedPerson == null) {
      return _type == 'received' ? AppLocalizations.of(context).chkFormAPersonIsRequiredForA : AppLocalizations.of(context).chkFormAPayeeIsRequiredForA;
    }
    if ((_checkNumberCtrl.text.trim()).isEmpty) return AppLocalizations.of(context).chkFormChequeNumberIsRequired;
    final sayadText = _sayadCtrl.text.trim();
    if (sayadText.isNotEmpty) {
      if (sayadText.length != 16) return AppLocalizations.of(context).chkFormSayadIdMustBe16Digits;
      if (!RegExp(r'^\d+$').hasMatch(sayadText)) return AppLocalizations.of(context).chkFormSayadIdMustBeNumeric;
    }
    if (_issueDate == null) return AppLocalizations.of(context).chkFormIssueDateIsRequired;
    if (_dueDate == null) return AppLocalizations.of(context).chkFormDueDateIsRequired;
    if (_issueDate != null && _dueDate != null && _dueDate!.isBefore(_issueDate!)) {
      return AppLocalizations.of(context).chkFormDueDateCannotBeBeforeIssue;
    }
    final amount = num.tryParse(_amountCtrl.text.replaceAll(',', '').trim());
    if (amount == null || amount <= 0) return AppLocalizations.of(context).chkFormAmountMustBeGreaterThanZero;
    if (_currencyId == null) return AppLocalizations.of(context).chkFormCurrencyIsRequired;
    return null;
  }

  Future<void> _save() async {
    final error = _validate();
    if (error != null) {
      _showError(error);
      return;
    }
    setState(() => _loading = true);
    try {
      final payload = <String, dynamic>{
        'type': _type,
        'person_id': _selectedPerson!.id, // همیشه باید مقدار داشته باشد (توسط اعتبارسنجی بررسی شده)
        'issue_date': HesabixDateUtils.formatForApiDate(_issueDate!),
        'due_date': HesabixDateUtils.formatForApiDate(_dueDate!),
        'check_number': _checkNumberCtrl.text.trim(),
        if (_sayadCtrl.text.trim().isNotEmpty) 'sayad_code': _sayadCtrl.text.trim(),
        if (_bankCtrl.text.trim().isNotEmpty) 'bank_name': _bankCtrl.text.trim(),
        if (_branchCtrl.text.trim().isNotEmpty) 'branch_name': _branchCtrl.text.trim(),
        'amount': num.tryParse(_amountCtrl.text.replaceAll(',', '').trim()),
        'currency_id': _currencyId,
        // ثبت سند همیشه انجام می‌شود
        'document_date': HesabixDateUtils.formatForApiDate((_documentDate ?? _issueDate)!),
        if (_docDescCtrl.text.trim().isNotEmpty) 'document_description': _docDescCtrl.text.trim(),
      };

      if (widget.checkId == null) {
        await _service.create(businessId: widget.businessId, payload: payload);
      } else {
        await _service.update(id: widget.checkId!, payload: payload);
      }

      if (!mounted) return;
      SnackBarHelper.show(context, message: widget.checkId == null ? AppLocalizations.of(context).chkFormChequeSaved : AppLocalizations.of(context).chkFormChequeUpdated);
      Navigator.of(context).pop(true);
      widget.onSuccess?.call();
    } catch (e) {
      if (mounted) {
        final t = AppLocalizations.of(context);
        _showError(_buildSaveErrorMessage(error: e, t: t));
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _buildSaveErrorMessage({required Object error, required AppLocalizations t}) {
    final extractedMessage = ErrorExtractor.userMessage(error, t);
    if (_isDuplicateSayadCodeError(error, extractedMessage)) {
      return t.checkFormDuplicateSayadCode;
    }
    return extractedMessage;
  }

  bool _isDuplicateSayadCodeError(Object error, String extractedMessage) {
    final rawError = error.toString().toLowerCase();
    final extracted = extractedMessage.toLowerCase();

    final looksLikeDuplicate =
        rawError.contains('duplicate') ||
        rawError.contains('unique constraint') ||
        rawError.contains('duplicate key') ||
        extracted.contains('duplicate') ||
        extracted.contains('unique constraint');
    final mentionsSayad =
        rawError.contains('sayad') ||
        rawError.contains('sayad_code') ||
        extracted.contains('sayad') ||
        extracted.contains(AppLocalizations.of(context).chkLeftSayadId);

    return looksLikeDuplicate && mentionsSayad;
  }

  void _showError(String message) {
    SnackBarHelper.showError(context, message: message);
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final isEdit = widget.checkId != null;

    if (!widget.authStore.canWriteSection('checks')) {
      return AlertDialog(
        title: Text(t.accessDenied),
        content: Text(t.checkFormNeedsChecksWritePermission),
        actions: [TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(t.cancel))],
      );
    }

    // ثبت چک جدید در سرور همیشه سند حسابداری می‌سازد؛ ویرایش فقط مجوز چک را می‌خواهد.
    if (widget.checkId == null && !widget.authStore.canCreateOrEditAccountingDocuments()) {
      return AlertDialog(
        title: Text(t.accessDenied),
        content: Text(t.checkFormNeedsAccountingDocumentsPermission),
        actions: [TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(t.cancel))],
      );
    }

    final isMobile = ResponsiveHelper.isMobile(context);
    return AlertDialog(
      title: Row(
        children: [
          Expanded(child: Text(isEdit ? t.edit : t.add)),
          if (_loading)
            const Padding(
              padding: EdgeInsets.only(left: 12),
              child: SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
            ),
        ],
      ),
      content: SizedBox(
        width: isMobile ? double.infinity : 600,
        child: IgnorePointer(
          ignoring: _loading,
          child: AbsorbPointer(
            absorbing: _loading,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_loading) const LinearProgressIndicator(),
                  const SizedBox(height: 8),

                  // نوع چک
                  DropdownButtonFormField<String>(
                    initialValue: _type,
                    items: [
                      DropdownMenuItem(value: 'received', child: Text(AppLocalizations.of(context).chkLeftReceivable)),
                      DropdownMenuItem(value: 'transferred', child: Text(AppLocalizations.of(context).chkFormPayableIssued)),
                    ],
                    onChanged: (val) => setState(() => _type = val),
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).chkFormChequeType, border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 12),

                  // شخص (برای دریافتی و واگذار شده)
                  PersonComboboxWidget(
                    businessId: widget.businessId,
                    showFinancialBalance: true,
                    selectedPerson: _selectedPerson,
                    onChanged: (p) => setState(() => _selectedPerson = p),
                    isRequired: true,
                    label: _type == 'received' ? AppLocalizations.of(context).chkFormPersonIssuerOfReceivedCheque : AppLocalizations.of(context).chkFormPersonPayeeOfPayableCheque,
                    hintText: _type == 'received'
                        ? AppLocalizations.of(context).repairShopPersonHint
                        : AppLocalizations.of(context).chkFormSearchAndSelectThePersonThe,
                  ),
                  const SizedBox(height: 12),

                  // تاریخ‌ها
                  LayoutBuilder(
                    builder: (context, constraints) {
                      final isMobile = ResponsiveHelper.isMobile(context);
                      if (isMobile) {
                        return Column(
                          children: [
                            widget.calendarController != null
                                ? DateInputField(
                                    value: _issueDate,
                                    labelText: AppLocalizations.of(context).chkFormIssueDate,
                                    hintText: AppLocalizations.of(context).chkFormSelectIssueDate,
                                    calendarController: widget.calendarController!,
                                    onChanged: (d) => setState(() => _issueDate = d),
                                  )
                                : const SizedBox.shrink(),
                            const SizedBox(height: 12),
                            widget.calendarController != null
                                ? DateInputField(
                                    value: _dueDate,
                                    labelText: AppLocalizations.of(context).chkFormDueDate,
                                    hintText: AppLocalizations.of(context).chkFormSelectDueDate,
                                    calendarController: widget.calendarController!,
                                    onChanged: (d) => setState(() => _dueDate = d),
                                  )
                                : const SizedBox.shrink(),
                          ],
                        );
                      } else {
                        return Row(
                          children: [
                            Expanded(
                              child: widget.calendarController != null
                                  ? DateInputField(
                                      value: _issueDate,
                                      labelText: AppLocalizations.of(context).chkFormIssueDate,
                                      hintText: AppLocalizations.of(context).chkFormSelectIssueDate,
                                      calendarController: widget.calendarController!,
                                      onChanged: (d) => setState(() => _issueDate = d),
                                    )
                                  : const SizedBox.shrink(),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: widget.calendarController != null
                                  ? DateInputField(
                                      value: _dueDate,
                                      labelText: AppLocalizations.of(context).chkFormDueDate,
                                      hintText: AppLocalizations.of(context).chkFormSelectDueDate,
                                      calendarController: widget.calendarController!,
                                      onChanged: (d) => setState(() => _dueDate = d),
                                    )
                                  : const SizedBox.shrink(),
                            ),
                          ],
                        );
                      }
                    },
                  ),
                  const SizedBox(height: 12),

                  // شماره چک و شناسه صیاد
                  LayoutBuilder(
                    builder: (context, constraints) {
                      final isMobile = ResponsiveHelper.isMobile(context);
                      if (isMobile) {
                        return Column(
                          children: [
                            TextFormField(
                              controller: _checkNumberCtrl,
                              decoration: InputDecoration(labelText: AppLocalizations.of(context).chkFormChequeNumber, border: OutlineInputBorder()),
                            ),
                            const SizedBox(height: 12),
                            TextFormField(
                              controller: _sayadCtrl,
                              decoration: InputDecoration(labelText: AppLocalizations.of(context).chkLeftSayadId, border: OutlineInputBorder()),
                            ),
                          ],
                        );
                      } else {
                        return Row(
                          children: [
                            Expanded(
                              child: TextFormField(
                                controller: _checkNumberCtrl,
                                decoration: InputDecoration(
                                  labelText: AppLocalizations.of(context).chkFormChequeNumber,
                                  border: OutlineInputBorder(),
                                ),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: TextFormField(
                                controller: _sayadCtrl,
                                decoration: InputDecoration(
                                  labelText: AppLocalizations.of(context).chkLeftSayadId,
                                  border: OutlineInputBorder(),
                                ),
                              ),
                            ),
                          ],
                        );
                      }
                    },
                  ),
                  const SizedBox(height: 12),

                  // بانک و شعبه
                  LayoutBuilder(
                    builder: (context, constraints) {
                      final isMobile = ResponsiveHelper.isMobile(context);
                      if (isMobile) {
                        return Column(
                          children: [
                            TextFormField(
                              controller: _bankCtrl,
                              decoration: InputDecoration(
                                labelText: AppLocalizations.of(context).chkFormIssuingBank,
                                border: OutlineInputBorder(),
                              ),
                            ),
                            const SizedBox(height: 12),
                            TextFormField(
                              controller: _branchCtrl,
                              decoration: InputDecoration(labelText: AppLocalizations.of(context).chkLeftBranch, border: OutlineInputBorder()),
                            ),
                          ],
                        );
                      } else {
                        return Row(
                          children: [
                            Expanded(
                              child: TextFormField(
                                controller: _bankCtrl,
                                decoration: InputDecoration(
                                  labelText: AppLocalizations.of(context).chkFormIssuingBank,
                                  border: OutlineInputBorder(),
                                ),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: TextFormField(
                                controller: _branchCtrl,
                                decoration: InputDecoration(labelText: AppLocalizations.of(context).chkLeftBranch, border: OutlineInputBorder()),
                              ),
                            ),
                          ],
                        );
                      }
                    },
                  ),
                  const SizedBox(height: 12),

                  // مبلغ و ارز
                  LayoutBuilder(
                    builder: (context, constraints) {
                      final isMobile = ResponsiveHelper.isMobile(context);
                      if (isMobile) {
                        return Column(
                          children: [
                            TextFormField(
                              controller: _amountCtrl,
                              keyboardType: TextInputType.number,
                              inputFormatters: [
                                EnglishDigitsFormatter(),
                                FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
                              ],
                              decoration: InputDecoration(labelText: AppLocalizations.of(context).docDlgAmount, border: OutlineInputBorder()),
                            ),
                            const SizedBox(height: 12),
                            CurrencyPickerWidget(
                              businessId: widget.businessId,
                              selectedCurrencyId: _currencyId,
                              onChanged: (id) => setState(() => _currencyId = id),
                              label: AppLocalizations.of(context).currency,
                              hintText: AppLocalizations.of(context).chkFormSelectCurrency,
                            ),
                          ],
                        );
                      } else {
                        return Row(
                          children: [
                            Expanded(
                              child: TextFormField(
                                controller: _amountCtrl,
                                keyboardType: TextInputType.number,
                                inputFormatters: [
                                  EnglishDigitsFormatter(),
                                  FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
                                ],
                                decoration: InputDecoration(labelText: AppLocalizations.of(context).docDlgAmount, border: OutlineInputBorder()),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: CurrencyPickerWidget(
                                businessId: widget.businessId,
                                selectedCurrencyId: _currencyId,
                                onChanged: (id) => setState(() => _currencyId = id),
                                label: AppLocalizations.of(context).currency,
                                hintText: AppLocalizations.of(context).chkFormSelectCurrency,
                              ),
                            ),
                          ],
                        );
                      }
                    },
                  ),

                  const SizedBox(height: 16),
                  if (widget.authStore.canCreateOrEditAccountingDocuments()) ...[
                    LayoutBuilder(
                      builder: (context, constraints) {
                        final isMobile = ResponsiveHelper.isMobile(context);
                        if (isMobile) {
                          return Column(
                            children: [
                              widget.calendarController != null
                                  ? DateInputField(
                                      value: _documentDate,
                                      labelText: AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
                                      hintText: AppLocalizations.of(context).chkFormSelectDocumentDate,
                                      calendarController: widget.calendarController!,
                                      onChanged: (d) => setState(() => _documentDate = d),
                                    )
                                  : const SizedBox.shrink(),
                              const SizedBox(height: 12),
                              FrequentDescriptionTextField(
                                businessId: widget.businessId,
                                scope: FrequentDescriptionScope.check,
                                controller: _docDescCtrl,
                                decoration: InputDecoration(labelText: AppLocalizations.of(context).workflowFieldDescDocDescription, border: OutlineInputBorder()),
                              ),
                            ],
                          );
                        } else {
                          return Row(
                            children: [
                              Expanded(
                                child: widget.calendarController != null
                                    ? DateInputField(
                                        value: _documentDate,
                                        labelText: AppLocalizations.of(context).yearEndSplitBasisDocumentDate,
                                        hintText: AppLocalizations.of(context).chkFormSelectDocumentDate,
                                        calendarController: widget.calendarController!,
                                        onChanged: (d) => setState(() => _documentDate = d),
                                      )
                                    : const SizedBox.shrink(),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: FrequentDescriptionTextField(
                                  businessId: widget.businessId,
                                  scope: FrequentDescriptionScope.check,
                                  controller: _docDescCtrl,
                                  decoration: InputDecoration(labelText: AppLocalizations.of(context).workflowFieldDescDocDescription, border: OutlineInputBorder()),
                                ),
                              ),
                            ],
                          );
                        }
                      },
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
      actions: [
        OutlinedButton(onPressed: _loading ? null : () => Navigator.of(context).pop(), child: Text(t.cancel)),
        FilledButton.icon(onPressed: _loading ? null : _save, icon: const Icon(Icons.save), label: Text(t.save)),
      ],
    );
  }
}
