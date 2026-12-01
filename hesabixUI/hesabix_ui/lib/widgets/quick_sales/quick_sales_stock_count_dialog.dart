import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../../utils/number_normalizer.dart';
import '../../utils/quick_sales_stock_correction.dart';

class QuickSalesStockCountDialog extends StatefulWidget {
  const QuickSalesStockCountDialog({super.key, required this.shortages});

  final List<Map<String, dynamic>> shortages;

  @override
  State<QuickSalesStockCountDialog> createState() =>
      _QuickSalesStockCountDialogState();
}

class _QuickSalesStockCountDialogState
    extends State<QuickSalesStockCountDialog> {
  final _form = GlobalKey<FormState>();
  late final _counts = List<String>.filled(widget.shortages.length, '');
  bool _confirmed = false;

  void _submit() {
    if (!_confirmed || !_form.currentState!.validate()) return;
    _form.currentState!.save();
    Navigator.pop(context, [
      for (final (index, row) in widget.shortages.indexed)
        <String, dynamic>{
          'product_id': row['product_id'],
          'warehouse_id': row['warehouse_id'],
          if (row['variant_id'] != null) 'variant_id': row['variant_id'],
          'quantity': row['shortage_quantity'],
          'physical_count': _counts[index],
        },
    ]);
  }

  String _normalize(String? value) =>
      toEnglishDigits(value?.trim() ?? '').replaceAll('٫', '.');

  @override
  Widget build(BuildContext context) => AlertDialog(
    scrollable: true,
    title: Text(AppLocalizations.of(context).qsCountPhysicalCountToCorrectStock),
    content: SizedBox(
      width: 460,
      child: Form(
        key: _form,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            for (final (index, row) in widget.shortages.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: TextFormField(
                  decoration: InputDecoration(
                    labelText:
                        '${quickSalesShortageLabel(row)} · ${row['warehouse_name'] ?? AppLocalizations.of(context).whDocWarehouse2}',
                    helperText: AppLocalizations.of(context).qsCountCountedQuantityInTheBaseUnit,
                  ),
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  validator: (value) {
                    final count = num.tryParse(_normalize(value));
                    return count == null || !count.isFinite || count < 0
                        ? AppLocalizations.of(context).qsCountEnterTheCountedQuantity
                        : null;
                  },
                  onSaved: (value) => _counts[index] = _normalize(value),
                ),
              ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(
                AppLocalizations.of(context).qsCountIConfirmTheCountAndThere,
              ),
              value: _confirmed,
              onChanged: (value) => setState(() => _confirmed = value == true),
            ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: Text(AppLocalizations.of(context).cancel),
      ),
      FilledButton(
        onPressed: _confirmed ? _submit : null,
        child: Text(AppLocalizations.of(context).qsCountConfirmAndPostTheCorrection),
      ),
    ],
  );
}
