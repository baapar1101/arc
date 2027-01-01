import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../utils/quick_sales_stock_correction.dart';

/// Scrollable on phones, including when a sale contains many shortage lines.
class QuickSalesStockShortageDialog extends StatelessWidget {
  final List<Map<String, dynamic>> shortages;
  final String? saleLabel;
  final bool workflowEnabled;
  final bool canOverride;
  final bool canCorrect;
  final bool correctionAlreadyApplied;
  final VoidCallback onCancel;
  final VoidCallback onPark;
  final VoidCallback onCorrect;
  final VoidCallback onOverride;

  const QuickSalesStockShortageDialog({
    super.key,
    required this.shortages,
    this.saleLabel,
    required this.workflowEnabled,
    required this.canOverride,
    required this.canCorrect,
    this.correctionAlreadyApplied = false,
    required this.onCancel,
    required this.onPark,
    required this.onCorrect,
    required this.onOverride,
  });

  bool get _hasUnique => shortages.any(
    (item) =>
        item['inventory_mode']?.toString().trim().toLowerCase() == 'unique',
  );

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      scrollable: true,
      title: Text(appL10n().qsShortStockShortage),
      content: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 560),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (saleLabel != null)
              Text(
                appL10n().qsShortSaleP0('${saleLabel}'),
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
            Text(appL10n().qsShortSystemStockForTheProductsBelow),
            const SizedBox(height: 12),
            for (final item in shortages)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(quickSalesShortageLabel(item)),
                subtitle: Text(
                  appL10n().qsShortP0StockP1NeededP2Shortage('${item['warehouse_name'] ?? appL10n().warehouse}', '${item['available_quantity'] ?? 0}', '${item['requested_quantity'] ?? 0}', '${item['shortage_quantity'] ?? '—'}'),
                ),
              ),
            if (!workflowEnabled)
              Text(
                appL10n().qsShortTheStockShortageWorkflowIsNot,
              ),
            if (_hasUnique)
              Text(
                appL10n().qsShortNegativeStockIsNotAllowedFor,
              ),
            if (workflowEnabled && !canOverride && !_hasUnique)
              Text(
                appL10n().qsShortPostingNegativeStockRequiresTheNegative,
              ),
            if (workflowEnabled && !canCorrect)
              Text(
                appL10n().qsShortStockCorrectionNeedsPermissionToCreate,
              ),
            if (correctionAlreadyApplied)
              Text(
                appL10n().qsShortStockCorrectionForThisSaleIs,
              ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: onCancel, child: Text(appL10n().cancel)),
        TextButton(onPressed: onPark, child: Text(appL10n().qsShortParkSale)),
        if (workflowEnabled && canCorrect && !correctionAlreadyApplied)
          OutlinedButton(
            onPressed: onCorrect,
            child: Text(appL10n().qsAdjustInventory),
          ),
        if (workflowEnabled && canOverride && !_hasUnique)
          FilledButton(
            onPressed: onOverride,
            child: Text(appL10n().qsShortPostWithNegativeStock),
          ),
      ],
    );
  }
}
