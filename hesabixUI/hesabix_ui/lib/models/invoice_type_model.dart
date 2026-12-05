import 'package:hesabix_ui/l10n/app_localizations.dart';

enum InvoiceType {
  sales('sales', 'فروش'),
  salesReturn('sales_return', 'برگشت از فروش'),
  purchase('purchase', 'خرید'),
  purchaseReturn('purchase_return', 'برگشت از خرید'),
  waste('waste', 'ضایعات'),
  directConsumption('direct_consumption', 'مصرف مستقیم'),
  production('production', 'تولید');

  const InvoiceType(this.value, this.label);

  final String value;
  /// Stored/API fallback label. Use [localizedLabel] for UI.
  final String label;

  String localizedLabel(AppLocalizations l10n) {
    switch (this) {
      case InvoiceType.sales:
        return l10n.invoiceTypeSales;
      case InvoiceType.salesReturn:
        return l10n.invoiceTypeSalesReturn;
      case InvoiceType.purchase:
        return l10n.invoiceTypePurchase;
      case InvoiceType.purchaseReturn:
        return l10n.invoiceTypePurchaseReturn;
      case InvoiceType.waste:
        return l10n.invoiceTypeWaste;
      case InvoiceType.directConsumption:
        return l10n.invoiceTypeDirectConsumption;
      case InvoiceType.production:
        return l10n.invoiceTypeProduction;
    }
  }

  static InvoiceType? fromValue(String value) {
    for (final type in InvoiceType.values) {
      if (type.value == value) {
        return type;
      }
    }
    return null;
  }

  static List<InvoiceType> get allTypes => InvoiceType.values;
}
