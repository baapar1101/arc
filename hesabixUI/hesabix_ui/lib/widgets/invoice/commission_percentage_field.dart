import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';

import '../../utils/number_normalizer.dart';

import 'invoice_form_layout.dart';

class CommissionPercentageField extends StatefulWidget {
  final double? initialValue;
  final Function(double?) onChanged;
  final bool isRequired;
  final String? label;
  final String? hintText;

  CommissionPercentageField({
    super.key,
    this.initialValue,
    required this.onChanged,
    this.isRequired = false,
    this.label,
    this.hintText,
  });

  @override
  State<CommissionPercentageField> createState() => _CommissionPercentageFieldState();
}

class _CommissionPercentageFieldState extends State<CommissionPercentageField> {
  late TextEditingController _controller;
  String? _errorText;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(
      text: widget.initialValue?.toString() ?? '',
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

    final doubleValue = double.tryParse(value);
    if (doubleValue == null) {
      setState(() {
        _errorText = AppLocalizations.of(context).commPctPleaseEnterAValidNumber;
      });
      widget.onChanged(null);
      return;
    }

    if (doubleValue < 0 || doubleValue > 100) {
      setState(() {
        _errorText = AppLocalizations.of(context).invLeftFeePercentMustBeBetween0;
      });
      widget.onChanged(null);
      return;
    }

    widget.onChanged(doubleValue);
  }

  @override
  Widget build(BuildContext context) {
    return TextFormField(
      controller: _controller,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      inputFormatters: [
        const EnglishDigitsFormatter(),
        FilteringTextInputFormatter.allow(RegExp(r'^\d*\.?\d*')),
      ],
      decoration: InvoiceFormFieldMetrics.mergeDecoration(
        context,
        InputDecoration(
          labelText: (widget.label ?? AppLocalizations.of(context).digipayCommissionPercentLabel),
          hintText: (widget.hintText ?? AppLocalizations.of(context).invInfoExample55),
          suffixText: '%',
          suffixStyle: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: Theme.of(context).colorScheme.primary,
                fontWeight: FontWeight.w500,
              ),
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
          return AppLocalizations.of(context).walletPayoutsAdminFormRequired;
        }
        return _errorText;
      },
    );
  }
}
