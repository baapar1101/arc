import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';

import 'invoice_form_layout.dart';

class CodeFieldWidget extends StatefulWidget {
  final String? initialValue;
  final ValueChanged<String?> onChanged;
  final String? label;
  final String? hintText;
  final bool isRequired;
  final bool autoGenerateCode;
  /// شماره سند فاکتور: حروف انگلیسی، اعداد، خط تیره و زیرخط (مثل INV-20240410-0001)
  final bool invoiceDocumentCode;
  /// کد محل انبار: همان الگوی کاراکتر فاکتور، پیام‌های اعتبارسنجی متفاوت
  final bool warehouseLocationCode;
  final ValueChanged<bool>? onAutoGenerateChanged;
  /// اگر false باشد، سوئیچ خودکار/دستی نمایش داده نمی‌شود (مثلاً در ویرایش).
  final bool showAutoManualToggle;
  /// سویچ خودکار/دستی داخل suffix فیلد؛ در فرم فاکتور بیرون فیلد نمایش داده می‌شود.
  final bool showInlineAutoToggle;

  const CodeFieldWidget({
    super.key,
    this.initialValue,
    required this.onChanged,
    this.label,
    this.hintText,
    this.isRequired = false,
    this.autoGenerateCode = true,
    this.invoiceDocumentCode = false,
    this.warehouseLocationCode = false,
    this.onAutoGenerateChanged,
    this.showAutoManualToggle = true,
    this.showInlineAutoToggle = false,
  });

  @override
  State<CodeFieldWidget> createState() => _CodeFieldWidgetState();
}

class _CodeFieldWidgetState extends State<CodeFieldWidget> {
  late TextEditingController _controller;
  late bool _autoGenerateCode;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.initialValue ?? '');
    _autoGenerateCode = widget.autoGenerateCode;
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(CodeFieldWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    final newText = widget.initialValue ?? '';
    if (oldWidget.initialValue != widget.initialValue && _controller.text != newText) {
      _controller.text = newText;
    }
    if (oldWidget.autoGenerateCode != widget.autoGenerateCode) {
      _autoGenerateCode = widget.autoGenerateCode;
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    
    final useDocStyleCode = widget.invoiceDocumentCode || widget.warehouseLocationCode;
    final List<TextInputFormatter> formatters = useDocStyleCode
        ? <TextInputFormatter>[
            const EnglishDigitsFormatter(),
            FilteringTextInputFormatter.allow(RegExp(r'[a-zA-Z0-9\-_]')),
          ]
        : const <TextInputFormatter>[];

    return TextFormField(
      controller: _controller,
      readOnly: widget.showAutoManualToggle && _autoGenerateCode,
      inputFormatters: formatters.isEmpty ? null : formatters,
      decoration: InvoiceFormFieldMetrics.mergeDecoration(
        context,
        InputDecoration(
          labelText: widget.label ?? t.code,
          hintText: widget.hintText ?? t.uniqueCodeNumeric,
          suffixIcon: widget.showAutoManualToggle && widget.showInlineAutoToggle
              ? Tooltip(
                  message: _autoGenerateCode
                      ? appL10n().codeFldAutomaticCodeGenerationIsOn
                      : appL10n().codeFldManualCodeEntryIsOn,
                  child: Switch(
                    value: _autoGenerateCode,
                    onChanged: (value) {
                      setState(() {
                        _autoGenerateCode = value;
                        if (_autoGenerateCode) {
                          _controller.clear();
                          widget.onChanged(null);
                        }
                        widget.onAutoGenerateChanged?.call(_autoGenerateCode);
                      });
                    },
                    materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  ),
                )
              : null,
          suffixIconConstraints: widget.showInlineAutoToggle
              ? InvoiceFormFieldMetrics.suffixIconConstraints
              : null,
        ),
      ),
      keyboardType: TextInputType.text,
      onChanged: (value) {
        widget.onChanged(_autoGenerateCode ? null : value.trim().isEmpty ? null : value.trim());
      },
      validator: (value) {
        if (widget.isRequired && !_autoGenerateCode) {
          if (value == null || value.trim().isEmpty) {
            if (widget.warehouseLocationCode) {
              return appL10n().codeFldLocationCodeIsRequired;
            }
            return widget.invoiceDocumentCode ? appL10n().invLeftInvoiceNumberIsRequired : t.personCodeRequired;
          }
          final trimmed = value.trim();
          if (widget.invoiceDocumentCode || widget.warehouseLocationCode) {
            if (!RegExp(r'^[a-zA-Z0-9_-]+$').hasMatch(trimmed)) {
              return appL10n().codeFldOnlyEnglishLettersDigitsHyphenAnd;
            }
          } else {
            if (trimmed.length < 3) {
              return t.codeMinLength;
            }
            if (!RegExp(r'^\d+$').hasMatch(trimmed)) {
              return t.codeMustBeNumeric;
            }
          }
        }
        return null;
      },
    );
  }
}
