import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../utils/number_normalizer.dart';
import '../money/amount_field_words_tooltip.dart';
import 'invoice_form_layout.dart';

class CommissionAmountField extends StatefulWidget {
  final double? initialValue;
  final Function(double?) onChanged;
  final bool isRequired;
  final String? label;
  final String? hintText;
  final String? currencyUnit;

  CommissionAmountField({
    super.key,
    this.initialValue,
    required this.onChanged,
    this.isRequired = false,
    this.label,
    this.hintText,
    this.currencyUnit,
  });

  @override
  State<CommissionAmountField> createState() => _CommissionAmountFieldState();
}

class _CommissionAmountFieldState extends State<CommissionAmountField> {
  late TextEditingController _controller;
  String? _errorText;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(
      text: widget.initialValue != null ? formatNumberForInput(widget.initialValue) : '',
    );
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _validateAndUpdate(String value) {
    setState(() {
      _errorText = null;
    });

    if (value.isEmpty) {
      widget.onChanged(null);
      return;
    }

    final doubleValue = parseFormattedDouble(value);
    if (doubleValue == null) {
      setState(() {
        _errorText = appL10n().commAmtPleaseEnterAValidAmount;
      });
      widget.onChanged(null);
      return;
    }

    if (doubleValue < 0) {
      setState(() {
        _errorText = appL10n().invLeftFeeAmountCannotBeNegative;
      });
      widget.onChanged(null);
      return;
    }

    widget.onChanged(doubleValue);
  }

  @override
  Widget build(BuildContext context) {
    return AmountFieldWordsTooltip(
      controller: _controller,
      currencyUnit: (widget.currencyUnit ?? appL10n().taxCurrencyRial),
      child: TextFormField(
        controller: _controller,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [
          const EnglishDigitsFormatter(),
          const ThousandsSeparatorInputFormatter(allowDecimal: true),
        ],
        decoration: InvoiceFormFieldMetrics.mergeDecoration(
          context,
          InputDecoration(
            labelText: (widget.label ?? appL10n().invInfoCommissionAmount),
            hintText: (widget.hintText ?? appL10n().invInfoExample100000),
            errorText: _errorText,
            errorStyle: TextStyle(
              color: Theme.of(context).colorScheme.error,
              fontSize: 12,
            ),
          ),
        ),
        onChanged: _validateAndUpdate,
        validator: (value) {
          if (widget.isRequired && (value == null || value.isEmpty)) {
            return appL10n().walletPayoutsAdminFormRequired;
          }
          return _errorText;
        },
      ),
    );
  }
}
