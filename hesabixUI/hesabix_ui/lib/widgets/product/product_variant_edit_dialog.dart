import 'package:material_ui/material_ui.dart';

import '../../l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../utils/error_extractor.dart';
import '../../utils/number_normalizer.dart';

class ProductVariantEditDialog extends StatefulWidget {
  const ProductVariantEditDialog({
    super.key,
    required this.variant,
    required this.onSave,
  });

  final Map<String, dynamic> variant;
  final Future<void> Function(Map<String, dynamic> fields) onSave;

  @override
  State<ProductVariantEditDialog> createState() =>
      _ProductVariantEditDialogState();
}

class _ProductVariantEditDialogState extends State<ProductVariantEditDialog> {
  final _formKey = GlobalKey<FormState>();
  final _fields = <String, dynamic>{};
  static final _decimal = RegExp(
    r'^[+-]?(?:[0-9]+(?:\.[0-9]{0,2})?|\.[0-9]{1,2})$',
  );
  static final _signAndLeadingZeros = RegExp(r'^[+-]?0*');
  bool _saving = false;
  String? _error;

  String? _optionalText(String? input) {
    final value = input?.trim() ?? '';
    return value.isEmpty ? null : value;
  }

  String? _priceText(String? input) {
    final value = _optionalText(input);
    return value == null ? null : toEnglishDigits(value).replaceAll('٫', '.');
  }

  String? _validatePrice(String? input) {
    final value = _priceText(input);
    if (value == null) return null;
    // Keep the decimal string exact for the API and the Numeric(18, 2) column.
    final integer = value
        .split('.')
        .first
        .replaceFirst(_signAndLeadingZeros, '');
    if (!_decimal.hasMatch(value) || integer.length > 16) {
      return appL10n().errorInvalidInput;
    }
    return null;
  }

  Future<void> _save() async {
    if (_saving) return;
    final form = _formKey.currentState!;
    if (!form.validate()) return;
    form.save();
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.onSave(Map.of(_fields));
      if (mounted) Navigator.of(context).pop();
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _error = ErrorExtractor.forContext(error, context);
      });
    }
  }

  Widget _field(String key, String label, {bool price = false}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: TextFormField(
        key: ValueKey(key),
        initialValue: widget.variant[key]?.toString() ?? '',
        enabled: !_saving,
        decoration: InputDecoration(labelText: label),
        keyboardType: price
            ? const TextInputType.numberWithOptions(decimal: true, signed: true)
            : null,
        validator: price ? _validatePrice : null,
        onSaved: (value) =>
            _fields[key] = price ? _priceText(value) : _optionalText(value),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final title =
        widget.variant['display_title'] ?? widget.variant['combination_key'];
    return PopScope(
      canPop: !_saving,
      child: AlertDialog(
        title: Text(title == null ? t.edit : '${t.edit} · $title'),
        content: SizedBox(
          width: 420,
          child: SingleChildScrollView(
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                mainAxisSize: MainAxisSize.min,
                children: [
                  _field('code', t.productVariantCode),
                  _field('barcode', t.productVariantBarcode),
                  _field(
                    'purchase_price',
                    t.productVariantPurchasePrice,
                    price: true,
                  ),
                  _field(
                    'sales_price',
                    t.productVariantSalesPrice,
                    price: true,
                  ),
                  if (_error != null)
                    Text(
                      _error!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: _saving ? null : () => Navigator.of(context).pop(),
            child: Text(t.cancel),
          ),
          FilledButton(onPressed: _saving ? null : _save, child: Text(t.save)),
        ],
      ),
    );
  }
}
